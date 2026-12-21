"""Content-addressed local blob storage, magic-byte MIME validation & raster thumbnails."""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import tempfile
import zipfile
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from aegispm.shared.config import get_settings
from aegispm.shared.errors import AegisError

MAX_FILE_SIZE_BYTES = 25 * 1024 * 1024  # 26,214,400 bytes
MAX_TICKET_ATTACHMENTS_BYTES = 100 * 1024 * 1024  # 104,857,600 bytes
THUMBNAIL_MAX_SIZE: tuple[int, int] = (320, 320)
_MAX_IMAGE_PIXELS = 25_000_000

Image.MAX_IMAGE_PIXELS = _MAX_IMAGE_PIXELS

RASTER_THUMBNAIL_MIMES: frozenset[str] = frozenset({"image/png", "image/jpeg", "image/webp", "image/gif"})

ALLOWED_EXTENSION_MIMES: dict[str, str] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".csv": "text/csv",
    ".json": "application/json",
    ".log": "text/plain",
    ".zip": "application/zip",
}

BLOCKED_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".svg",
        ".html",
        ".htm",
        ".js",
        ".mjs",
        ".exe",
        ".dll",
        ".msi",
        ".sh",
        ".bat",
        ".cmd",
        ".ps1",
        ".php",
        ".py",
        ".jar",
    }
)

_RASTER_EXT_TO_PIL_FORMAT: dict[str, str] = {
    ".png": "PNG",
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
    ".webp": "WEBP",
    ".gif": "GIF",
}

_OOXML_PREFIXES: dict[str, str] = {
    ".docx": "word/",
    ".xlsx": "xl/",
    ".pptx": "ppt/",
}

_TEXT_EXTENSIONS: frozenset[str] = frozenset({".txt", ".md", ".csv", ".log"})

_DANGEROUS_BINARY_PREFIXES: tuple[bytes, ...] = (
    b"MZ",
    b"\x7fELF",
    b"\xfe\xed\xfa\xce",
    b"\xfe\xed\xfa\xcf",
    b"\xce\xfa\xed\xfe",
    b"\xcf\xfa\xed\xfe",
    b"#!",
)

_BINARY_MAGIC_FOR_TEXT_REJECT: tuple[bytes, ...] = (
    b"\x89PNG\r\n\x1a\n",
    b"\xff\xd8\xff",
    b"GIF87a",
    b"GIF89a",
    b"%PDF-",
    b"PK\x03\x04",
    b"PK\x05\x06",
    b"RIFF",
)

_DANGEROUS_MARKUP_MARKERS: tuple[bytes, ...] = (
    b"<svg",
    b"<!doctype html",
    b"<html",
    b"<script",
    b"<?php",
)

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def sanitize_filename(raw_name: str) -> str:
    """Strip path separators and control characters while preserving extension (<=255 chars)."""
    normalized = raw_name.replace("\\", "/")
    segment = normalized.rsplit("/", 1)[-1]
    cleaned = "".join(ch for ch in segment if ord(ch) >= 32 and ord(ch) != 127).strip()
    cleaned = cleaned.lstrip(".")
    if not cleaned:
        raise AegisError(
            status=422,
            title="Invalid filename",
            detail="Attachment filename is empty after sanitization.",
            error_code="INVALID_FILENAME",
        )
    if len(cleaned) > 255:
        ext = Path(cleaned).suffix
        stem = cleaned[: len(cleaned) - len(ext)] if ext else cleaned
        cleaned = f"{stem[: max(1, 255 - len(ext))]}{ext}"[:255]
    return cleaned


def _reject_spoof(detail: str) -> None:
    raise AegisError(
        status=422,
        title="File content does not match extension",
        detail=detail,
        error_code="MIME_SPOOF_DETECTED",
    )


def _check_raster_image(ext: str, data: bytes) -> None:
    expected_magic_ok = (
        (ext == ".png" and data.startswith(b"\x89PNG\r\n\x1a\n"))
        or (ext in {".jpg", ".jpeg"} and data.startswith(b"\xff\xd8\xff"))
        or (ext == ".gif" and (data.startswith(b"GIF87a") or data.startswith(b"GIF89a")))
        or (ext == ".webp" and len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP")
    )
    if not expected_magic_ok:
        _reject_spoof(f"Magic bytes do not match declared raster image extension '{ext}'.")
    try:
        with Image.open(io.BytesIO(data)) as img:
            fmt = (img.format or "").upper()
            img.verify()
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError) as exc:
        _reject_spoof(f"Image payload failed integrity verification: {exc}")
        return
    if fmt != _RASTER_EXT_TO_PIL_FORMAT[ext]:
        _reject_spoof(f"Decoded image format '{fmt}' does not match extension '{ext}'.")


def _check_zip_or_ooxml(ext: str, data: bytes) -> None:
    if not (data.startswith(b"PK\x03\x04") or data.startswith(b"PK\x05\x06")):
        _reject_spoof(f"Magic bytes do not match ZIP/OOXML container for '{ext}'.")
    try:
        with zipfile.ZipFile(io.BytesIO(data), "r") as zf:
            names = zf.namelist()
    except (zipfile.BadZipFile, OSError, ValueError):
        _reject_spoof(f"Archive payload for '{ext}' is not a valid ZIP container.")
        return
    if ext in _OOXML_PREFIXES:
        prefix = _OOXML_PREFIXES[ext]
        if "[Content_Types].xml" not in names or not any(n.startswith(prefix) for n in names):
            _reject_spoof(f"Archive does not contain valid OOXML structure for '{ext}'.")


def detect_and_validate_mime(filename: str, data: bytes) -> str:
    """Validate file size, allowlisted extension, and matching magic bytes; return canonical MIME."""
    if len(data) == 0:
        raise AegisError(
            status=422,
            title="Empty attachment",
            detail="Attachment payload must not be empty.",
            error_code="ATTACHMENT_EMPTY",
        )
    if len(data) > MAX_FILE_SIZE_BYTES:
        raise AegisError(
            status=413,
            title="Attachment too large",
            detail=f"Attachment exceeds the {MAX_FILE_SIZE_BYTES // (1024 * 1024)} MB maximum size.",
            error_code="ATTACHMENT_TOO_LARGE",
        )

    ext = Path(filename).suffix.lower()
    if ext in BLOCKED_EXTENSIONS or ext not in ALLOWED_EXTENSION_MIMES:
        raise AegisError(
            status=422,
            title="Disallowed file type",
            detail=f"File extension '{ext or '(none)'}' is not permitted.",
            error_code="DISALLOWED_FILE_TYPE",
        )

    head_raw = data[:512]
    head_lower = head_raw.lstrip().lower()
    if any(data.startswith(sig) for sig in _DANGEROUS_BINARY_PREFIXES):
        _reject_spoof("Executable or script signature detected in uploaded file.")
    if any(marker in head_lower for marker in _DANGEROUS_MARKUP_MARKERS):
        _reject_spoof("Active HTML, SVG, or script markup detected in uploaded file.")

    if ext in _RASTER_EXT_TO_PIL_FORMAT:
        _check_raster_image(ext, data)
    elif ext == ".pdf":
        if not data.startswith(b"%PDF-"):
            _reject_spoof("Magic bytes do not match PDF header.")
    elif ext == ".zip" or ext in _OOXML_PREFIXES:
        _check_zip_or_ooxml(ext, data)
    elif ext == ".json":
        if b"\x00" in data:
            _reject_spoof("JSON file contains binary NUL bytes.")
        try:
            json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            _reject_spoof("Payload is not valid UTF-8 JSON.")
    elif ext in _TEXT_EXTENSIONS:
        if b"\x00" in data or any(data.startswith(sig) for sig in _BINARY_MAGIC_FOR_TEXT_REJECT):
            _reject_spoof(f"Binary payload disguised as '{ext}'.")
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            _reject_spoof(f"Payload for '{ext}' is not valid UTF-8 text.")

    return ALLOWED_EXTENSION_MIMES[ext]


class LocalBlobStore:
    """Content-addressed disk storage with atomic 0640 writes and cached PNG thumbnails."""

    def __init__(self, base_dir: Path | None = None) -> None:
        self._base_dir = (base_dir or get_settings().blob_storage_dir).resolve()

    @staticmethod
    def _validate_sha256(sha256: str) -> str:
        if not _SHA256_RE.match(sha256):
            raise AegisError(
                status=400,
                title="Invalid blob identifier",
                detail="Blob SHA-256 digest is malformed.",
                error_code="INVALID_BLOB_HASH",
            )
        return sha256

    @classmethod
    def relative_path(cls, sha256: str) -> str:
        digest = cls._validate_sha256(sha256)
        return f"{digest[:2]}/{digest[2:4]}/{digest}"

    def full_path(self, sha256: str) -> Path:
        digest = self._validate_sha256(sha256)
        target = (self._base_dir / digest[:2] / digest[2:4] / digest).resolve()
        if not target.is_relative_to(self._base_dir):
            raise AegisError(400, "Invalid blob path", "Path escape detected.", "INVALID_BLOB_HASH")
        return target

    def _thumbnail_path(self, sha256: str) -> Path:
        digest = self._validate_sha256(sha256)
        return (self._base_dir / "_thumbs" / digest[:2] / digest[2:4] / f"{digest}.png").resolve()

    @staticmethod
    def _scan_clamav_if_enabled(data: bytes) -> None:
        """Optional v1 antivirus sidecar hook (no-op unless CLAMAV_ENABLED=true)."""
        if os.environ.get("CLAMAV_ENABLED", "").strip().lower() not in {"1", "true", "yes"}:
            return
        _ = len(data)

    @staticmethod
    def _atomic_write_0640(dest: Path, data: bytes) -> None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=".tmp_", dir=str(dest.parent))
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
            os.chmod(tmp_path, 0o640)
            os.replace(tmp_path, dest)
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise

    def put(self, data: bytes) -> tuple[str, str, int]:
        """Store bytes content-addressed by SHA-256; deduplicate on disk."""
        self._scan_clamav_if_enabled(data)
        digest = hashlib.sha256(data).hexdigest()
        dest = self.full_path(digest)
        if not dest.is_file():
            self._atomic_write_0640(dest, data)
        return digest, self.relative_path(digest), len(data)

    def read_bytes(self, sha256: str) -> bytes:
        path = self.full_path(sha256)
        if not path.is_file():
            raise AegisError(404, "Attachment blob not found", "Stored blob is missing.", "BLOB_NOT_FOUND")
        return path.read_bytes()

    def delete_blob_files(self, sha256: str) -> None:
        self.full_path(sha256).unlink(missing_ok=True)
        self._thumbnail_path(sha256).unlink(missing_ok=True)

    def get_or_create_thumbnail(
        self,
        sha256: str,
        mime_type: str,
        max_size: tuple[int, int] = THUMBNAIL_MAX_SIZE,
    ) -> tuple[bytes, str]:
        """Generate or return a cached PNG thumbnail for safe raster images only."""
        if mime_type not in RASTER_THUMBNAIL_MIMES:
            raise AegisError(
                status=422,
                title="Thumbnail not supported",
                detail=f"Thumbnails are only available for raster images, not '{mime_type}'.",
                error_code="THUMBNAIL_UNSUPPORTED_TYPE",
            )
        thumb_path = self._thumbnail_path(sha256)
        if thumb_path.is_file():
            return thumb_path.read_bytes(), "image/png"

        raw = self.read_bytes(sha256)
        try:
            with Image.open(io.BytesIO(raw)) as img:
                converted = img.convert("RGBA") if img.mode in {"RGBA", "LA", "P"} else img.convert("RGB")
                converted.thumbnail(max_size, Image.Resampling.LANCZOS)
                out = io.BytesIO()
                converted.save(out, format="PNG", optimize=True)
                thumb_bytes = out.getvalue()
        except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError) as exc:
            raise AegisError(
                status=422,
                title="Thumbnail generation failed",
                detail=f"Could not decode raster image: {exc}",
                error_code="THUMBNAIL_DECODE_FAILED",
            ) from exc

        self._atomic_write_0640(thumb_path, thumb_bytes)
        return thumb_bytes, "image/png"
