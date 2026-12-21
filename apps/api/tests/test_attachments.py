"""Tests for TASK-021: Secure File Attachments (BlobStore, Magic-Byte MIME, Dedup & Thumbnails)."""

from __future__ import annotations

import hashlib
import io
import stat
import sys
import uuid
import zipfile
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select

from aegispm.attachments import service as attachment_service
from aegispm.attachments.blob_store import (
    MAX_FILE_SIZE_BYTES,
    MAX_TICKET_ATTACHMENTS_BYTES,
    sanitize_filename,
)
from aegispm.attachments.models import FileBlob
from aegispm.identity.models import User
from aegispm.identity.service import ensure_org_and_admin, ensure_user
from aegispm.projects.service import create_project
from aegispm.rbac.models import ProjectMembership
from aegispm.shared.config import get_settings
from aegispm.shared.db import get_session_factory
from aegispm.shared.rate_limit import login_ip_limiter
from tests.conftest import run_async


@pytest.fixture()
def blob_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[Path, None, None]:
    target = tmp_path / "blobs"
    target.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("BLOB_STORAGE_DIR", str(target))
    get_settings.cache_clear()
    yield target
    get_settings.cache_clear()


def _make_image_bytes(fmt: str, size: tuple[int, int] = (640, 480)) -> bytes:
    seed = uuid.uuid4().bytes
    mode = "RGBA" if fmt in {"PNG", "WEBP"} else "RGB"
    color = (seed[0], seed[1], seed[2], 255) if mode == "RGBA" else (seed[0], seed[1], seed[2])
    img = Image.new(mode, size, color=color)
    # Paint a few unique pixels so repeated runs never collide with prior test DB blobs
    for i in range(4):
        px = (
            (seed[i + 3], seed[i + 7], seed[i + 11], 255)
            if mode == "RGBA"
            else (seed[i + 3], seed[i + 7], seed[i + 11])
        )
        img.putpixel((i, i), px)
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


def _make_docx_bytes() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types/>')
        zf.writestr("word/document.xml", '<?xml version="1.0"?><document/>')
    return buf.getvalue()


def _seed_attachment_workspace() -> dict[str, str]:
    suffix = uuid.uuid4().hex[:4].upper()
    pw = "AttachStrongPass!2026"
    key_a = f"AA{suffix}"
    key_b = f"AB{suffix}"

    emails = {
        "contrib": f"adev.{suffix.lower()}@office.local",
        "viewer": f"aview.{suffix.lower()}@office.local",
        "outsider": f"aout.{suffix.lower()}@office.local",
    }
    ids: dict[str, str] = {
        "pw": pw,
        "key_a": key_a,
        "key_b": key_b,
        **{f"email_{k}": v for k, v in emails.items()},
    }

    async def _seed() -> None:
        async with get_session_factory()() as s:
            res = await ensure_org_and_admin(
                s,
                org_name="Test Org",
                org_slug="office-engineering",
                timezone="UTC",
                admin_email="admin.auth@office.local",
                admin_name="Auth Admin",
                admin_password=pw,
            )
            for k, em in emails.items():
                await ensure_user(
                    s,
                    org_id=res.org_id,
                    email=em,
                    display_name=f"Attach {k}",
                    global_role="ORG_MEMBER",
                    status="ACTIVE",
                    password=pw,
                )
            await s.flush()

            users: dict[str, User] = {}
            for k, em in emails.items():
                u = await s.scalar(select(User).where(User.email == em.lower()))
                assert u is not None
                users[k] = u

            proj_a = await create_project(
                s,
                org_id=res.org_id,
                creator_id=res.admin_user_id,
                key=key_a,
                name="Attach Alpha",
                description="Primary attachment test project",
                template_type="SOFTWARE_SCRUM",
            )
            proj_b = await create_project(
                s,
                org_id=res.org_id,
                creator_id=res.admin_user_id,
                key=key_b,
                name="Attach Beta",
                description="Isolated attachment project",
                template_type="SOFTWARE_SCRUM",
            )
            memberships = [
                (proj_a.id, users["contrib"].id, "CONTRIBUTOR"),
                (proj_a.id, users["viewer"].id, "VIEWER"),
                (proj_b.id, users["outsider"].id, "PROJECT_ADMIN"),
            ]
            for pid, uid, role in memberships:
                s.add(ProjectMembership(project_id=pid, user_id=uid, role=role))
            await s.commit()

    run_async(_seed())
    return ids


def _login(client: TestClient, email: str, password: str) -> str:
    login_ip_limiter.reset()
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return str(resp.json()["csrf_token"])


def _create_ticket(client: TestClient, csrf: str, project_key: str, title: str) -> str:
    resp = client.post(
        f"/api/v1/projects/{project_key}/tickets",
        json={"title": title},
        headers={"X-CSRF-Token": csrf},
    )
    assert resp.status_code == 201, resp.text
    return str(resp.json()["key"])


def test_valid_uploads_sanitization_deduplication_download_and_thumbnails(
    client: TestClient,
    blob_dir: Path,
) -> None:
    env = _seed_attachment_workspace()
    csrf = _login(client, env["email_contrib"], env["pw"])
    ticket_key = _create_ticket(client, csrf, env["key_a"], "Attachment upload ticket")

    png_bytes = _make_image_bytes("PNG", (800, 600))
    jpeg_bytes = _make_image_bytes("JPEG", (640, 480))
    webp_bytes = _make_image_bytes("WEBP", (500, 500))
    gif_bytes = _make_image_bytes("GIF", (400, 400))
    pdf_bytes = b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\n%%EOF\n"
    txt_bytes = b"Release checklist line 1\nRelease checklist line 2\n"
    docx_bytes = _make_docx_bytes()

    # Direct unit check for path separators and control character stripping
    assert sanitize_filename("../../evil\x00dir/screen\x07shot.png") == "screenshot.png"
    assert sanitize_filename("..\\..\\windows\\path\\notes.txt") == "notes.txt"

    # Path traversal stripped from stored original_filename over HTTP
    r_png = client.post(
        f"/api/v1/tickets/{ticket_key}/attachments",
        files={"file": ("../../evil/screenshot.png", png_bytes, "image/png")},
        headers={"X-CSRF-Token": csrf},
    )
    assert r_png.status_code == 201, r_png.text
    png_meta = r_png.json()
    expected_sha = hashlib.sha256(png_bytes).hexdigest()
    assert png_meta["original_filename"] == "screenshot.png"
    assert png_meta["mime_type"] == "image/png"
    assert png_meta["sha256"] == expected_sha
    assert png_meta["is_image"] is True
    assert png_meta["thumbnail_url"] == f"/api/v1/attachments/{png_meta['id']}/thumbnail"

    # Stored on disk strictly at <blob_dir>/<sha[:2]>/<sha[2:4]>/<sha>
    disk_path = blob_dir / expected_sha[:2] / expected_sha[2:4] / expected_sha
    assert disk_path.is_file()
    assert disk_path.read_bytes() == png_bytes
    if sys.platform != "win32":
        assert stat.S_IMODE(disk_path.stat().st_mode) == 0o640

    # Deduplication: uploading identical PNG bytes increments ref_count to 2 with 1 blob on disk
    r_png_dup = client.post(
        f"/api/v1/tickets/{ticket_key}/attachments",
        files={"file": ("copy.png", png_bytes, "image/png")},
        headers={"X-CSRF-Token": csrf},
    )
    assert r_png_dup.status_code == 201, r_png_dup.text
    dup_meta = r_png_dup.json()
    assert dup_meta["id"] != png_meta["id"]
    assert dup_meta["sha256"] == expected_sha

    async def _get_ref_count(sha: str) -> int:
        async with get_session_factory()() as s:
            blob = await s.get(FileBlob, sha)
            assert blob is not None
            return int(blob.ref_count)

    assert run_async(_get_ref_count(expected_sha)) == 2

    # Other valid allowlisted formats
    for fname, payload, expected_mime in [
        ("photo.jpg", jpeg_bytes, "image/jpeg"),
        ("banner.webp", webp_bytes, "image/webp"),
        ("anim.gif", gif_bytes, "image/gif"),
        ("spec.pdf", pdf_bytes, "application/pdf"),
        ("notes.txt", txt_bytes, "text/plain"),
        (
            "design.docx",
            docx_bytes,
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ),
    ]:
        r = client.post(
            f"/api/v1/tickets/{ticket_key}/attachments",
            files={"file": (fname, payload, "application/octet-stream")},
            headers={"X-CSRF-Token": csrf},
        )
        assert r.status_code == 201, f"{fname}: {r.text}"
        assert r.json()["mime_type"] == expected_mime

    # List endpoint returns all 8 attachments
    r_list = client.get(f"/api/v1/tickets/{ticket_key}/attachments")
    assert r_list.status_code == 200
    items = r_list.json()["items"]
    assert len(items) == 8

    # Authenticated download enforces Content-Disposition: attachment & nosniff
    r_dl = client.get(f"/api/v1/attachments/{png_meta['id']}/download")
    assert r_dl.status_code == 200
    assert r_dl.content == png_bytes
    assert r_dl.headers["x-content-type-options"] == "nosniff"
    assert r_dl.headers["content-disposition"].startswith("attachment;")
    assert "screenshot.png" in r_dl.headers["content-disposition"]

    # Raster thumbnail returns resized PNG with nosniff
    r_thumb = client.get(f"/api/v1/attachments/{png_meta['id']}/thumbnail")
    assert r_thumb.status_code == 200, r_thumb.text
    assert r_thumb.headers["content-type"] == "image/png"
    assert r_thumb.headers["x-content-type-options"] == "nosniff"
    with Image.open(io.BytesIO(r_thumb.content)) as thumb_img:
        assert thumb_img.format == "PNG"
        assert thumb_img.width <= 320 and thumb_img.height <= 320

    # Non-raster thumbnail request (PDF) rejected with 422
    pdf_item = next(item for item in items if item["original_filename"] == "spec.pdf")
    assert pdf_item["is_image"] is False
    assert pdf_item["thumbnail_url"] is None
    r_pdf_thumb = client.get(f"/api/v1/attachments/{pdf_item['id']}/thumbnail")
    assert r_pdf_thumb.status_code == 422
    assert r_pdf_thumb.json()["error_code"] == "THUMBNAIL_UNSUPPORTED_TYPE"

    # Deleting one duplicate decrements ref_count to 1 and keeps blob on disk for the remaining ref
    r_del1 = client.delete(
        f"/api/v1/attachments/{png_meta['id']}",
        headers={"X-CSRF-Token": csrf},
    )
    assert r_del1.status_code == 204
    assert run_async(_get_ref_count(expected_sha)) == 1
    assert disk_path.is_file()
    assert client.get(f"/api/v1/attachments/{png_meta['id']}/download").status_code == 404

    # Deleting second duplicate decrements ref_count to 0 and removes unreferenced disk file
    r_del2 = client.delete(
        f"/api/v1/attachments/{dup_meta['id']}",
        headers={"X-CSRF-Token": csrf},
    )
    assert r_del2.status_code == 204
    assert run_async(_get_ref_count(expected_sha)) == 0
    assert not disk_path.exists()


def test_blocked_extensions_and_spoofed_magic_bytes_rejected_422(
    client: TestClient,
    blob_dir: Path,
) -> None:
    _ = blob_dir
    env = _seed_attachment_workspace()
    csrf = _login(client, env["email_contrib"], env["pw"])
    ticket_key = _create_ticket(client, csrf, env["key_a"], "Security upload validation")

    rejected_cases = [
        ("vector.svg", b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'),
        ("page.html", b"<!doctype html><html><body>xss</body></html>"),
        ("payload.exe", b"MZ\x90\x00\x03\x00\x00\x00"),
        ("script.js", b"console.log('xss');"),
        ("tool.py", b"print('hi')"),
        ("fake.png", b"<!doctype html><html>not a png</html>"),
        ("fake_header.png", b"\x89PNG\r\n\x1a\nnot_real_png_data"),
        ("fake.pdf", b"This is plain text pretending to be a PDF"),
        ("fake.txt", b"MZ\x90\x00executable_disguised_as_text"),
        ("xss.txt", b"<script>alert(1)</script>"),
        ("bad.json", b"{not valid json"),
        ("empty.txt", b""),
    ]
    for fname, payload in rejected_cases:
        resp = client.post(
            f"/api/v1/tickets/{ticket_key}/attachments",
            files={"file": (fname, payload, "application/octet-stream")},
            headers={"X-CSRF-Token": csrf},
        )
        assert resp.status_code == 422, f"Expected 422 for {fname}, got {resp.status_code}: {resp.text}"


def test_file_size_limit_and_per_ticket_cap(
    client: TestClient,
    blob_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _ = blob_dir
    assert MAX_FILE_SIZE_BYTES == 25 * 1024 * 1024
    assert MAX_TICKET_ATTACHMENTS_BYTES == 100 * 1024 * 1024

    env = _seed_attachment_workspace()
    csrf = _login(client, env["email_contrib"], env["pw"])
    ticket_key = _create_ticket(client, csrf, env["key_a"], "Quota check ticket")

    # Single file > 25 MB rejected with 413
    oversized = b"A" * (MAX_FILE_SIZE_BYTES + 1)
    r_big = client.post(
        f"/api/v1/tickets/{ticket_key}/attachments",
        files={"file": ("huge.txt", oversized, "text/plain")},
        headers={"X-CSRF-Token": csrf},
    )
    assert r_big.status_code == 413
    assert r_big.json()["error_code"] == "ATTACHMENT_TOO_LARGE"

    # Per-ticket cumulative cap (100 MB default, patched to 1000 bytes for fast verification)
    monkeypatch.setattr(attachment_service, "MAX_TICKET_ATTACHMENTS_BYTES", 1000)
    r_ok = client.post(
        f"/api/v1/tickets/{ticket_key}/attachments",
        files={"file": ("part1.txt", b"x" * 600, "text/plain")},
        headers={"X-CSRF-Token": csrf},
    )
    assert r_ok.status_code == 201, r_ok.text

    r_cap = client.post(
        f"/api/v1/tickets/{ticket_key}/attachments",
        files={"file": ("part2.txt", b"y" * 500, "text/plain")},
        headers={"X-CSRF-Token": csrf},
    )
    assert r_cap.status_code == 422
    assert r_cap.json()["error_code"] == "TICKET_ATTACHMENT_CAP_EXCEEDED"


def test_attachment_rbac_and_cross_project_isolation(
    client: TestClient,
    blob_dir: Path,
) -> None:
    _ = blob_dir
    env = _seed_attachment_workspace()
    contrib_csrf = _login(client, env["email_contrib"], env["pw"])
    ticket_key = _create_ticket(client, contrib_csrf, env["key_a"], "RBAC protected ticket")

    png_bytes = _make_image_bytes("PNG", (200, 200))
    r_up = client.post(
        f"/api/v1/tickets/{ticket_key}/attachments",
        files={"file": ("secret.png", png_bytes, "image/png")},
        headers={"X-CSRF-Token": contrib_csrf},
    )
    assert r_up.status_code == 201
    att_id = r_up.json()["id"]

    # VIEWER can list, download, and fetch thumbnail, but gets 403 on upload and delete
    viewer_csrf = _login(client, env["email_viewer"], env["pw"])
    assert client.get(f"/api/v1/tickets/{ticket_key}/attachments").status_code == 200
    assert client.get(f"/api/v1/attachments/{att_id}/download").status_code == 200
    assert client.get(f"/api/v1/attachments/{att_id}/thumbnail").status_code == 200
    assert (
        client.post(
            f"/api/v1/tickets/{ticket_key}/attachments",
            files={"file": ("nope.txt", b"hello", "text/plain")},
            headers={"X-CSRF-Token": viewer_csrf},
        ).status_code
        == 403
    )
    assert (
        client.delete(
            f"/api/v1/attachments/{att_id}",
            headers={"X-CSRF-Token": viewer_csrf},
        ).status_code
        == 403
    )

    # Non-member (outsider) gets 404 on every endpoint (no existence leak)
    outsider_csrf = _login(client, env["email_outsider"], env["pw"])
    assert client.get(f"/api/v1/tickets/{ticket_key}/attachments").status_code == 404
    assert client.get(f"/api/v1/attachments/{att_id}/download").status_code == 404
    assert client.get(f"/api/v1/attachments/{att_id}/thumbnail").status_code == 404
    assert (
        client.post(
            f"/api/v1/tickets/{ticket_key}/attachments",
            files={"file": ("nope.txt", b"hello", "text/plain")},
            headers={"X-CSRF-Token": outsider_csrf},
        ).status_code
        == 404
    )
    assert (
        client.delete(
            f"/api/v1/attachments/{att_id}",
            headers={"X-CSRF-Token": outsider_csrf},
        ).status_code
        == 404
    )

    # Unauthenticated gets 401
    client.cookies.clear()
    assert client.get(f"/api/v1/attachments/{att_id}/download").status_code == 401
    assert client.get(f"/api/v1/attachments/{att_id}/thumbnail").status_code == 401
