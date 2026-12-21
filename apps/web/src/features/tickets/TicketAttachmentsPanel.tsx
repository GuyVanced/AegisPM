import { Download, FileText, Paperclip, Trash2, Upload } from "lucide-react";
import { ChangeEvent, DragEvent, useState } from "react";
import { AttachmentRead, formatBytes } from "./ticketDetailTypes";

export interface TicketAttachmentsPanelProps {
  attachments: AttachmentRead[];
  canUpload: boolean;
  isUploading: boolean;
  isDeleting: boolean;
  onUpload: (file: File) => void;
  onDelete: (attachmentId: string) => void;
}

export function TicketAttachmentsPanel({
  attachments,
  canUpload,
  isUploading,
  isDeleting,
  onUpload,
  onDelete,
}: TicketAttachmentsPanelProps) {
  const [dragging, setDragging] = useState(false);

  const handleFileInput = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      onUpload(file);
      e.target.value = "";
    }
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragging(false);
    if (!canUpload || isUploading) return;
    const file = e.dataTransfer.files?.[0];
    if (file) onUpload(file);
  };

  return (
    <section className="bg-surface-1 border border-border-hairline rounded-md p-4 space-y-3">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 text-xs font-semibold text-ink-primary">
          <Paperclip className="w-4 h-4 text-ink-muted" strokeWidth={1.75} />
          <span>Attachments ({attachments.length})</span>
        </div>
        {canUpload && (
          <label className="h-7 px-2.5 rounded border border-border-strong bg-surface-2 hover:bg-surface-3 text-xs font-medium text-ink-primary inline-flex items-center gap-1.5 cursor-pointer">
            <Upload className="w-3.5 h-3.5" strokeWidth={1.75} />
            <span>{isUploading ? "Uploading..." : "Upload File"}</span>
            <input
              type="file"
              aria-label="Upload attachment"
              disabled={isUploading}
              onChange={handleFileInput}
              className="sr-only"
            />
          </label>
        )}
      </div>

      {canUpload && (
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={handleDrop}
          className={`rounded border border-dashed p-3 text-center text-xs ${
            dragging
              ? "border-accent-primary bg-surface-2 text-ink-primary"
              : "border-border-strong bg-surface-canvas text-ink-muted"
          }`}
        >
          Drop a file here or click Upload File (max 25 MB, verified by server MIME inspection)
        </div>
      )}

      {attachments.length === 0 ? (
        <p className="text-xs text-ink-muted">No files attached to this ticket.</p>
      ) : (
        <ul className="divide-y divide-border-hairline border border-border-hairline rounded">
          {attachments.map((att) => (
            <li key={att.id} className="flex items-center justify-between gap-3 px-3 py-2 text-xs">
              <div className="flex items-center gap-2.5 min-w-0">
                {att.is_image && att.thumbnail_url ? (
                  <img
                    src={att.thumbnail_url}
                    alt={att.original_filename}
                    className="w-10 h-10 rounded object-cover border border-border-hairline shrink-0"
                  />
                ) : (
                  <div className="w-10 h-10 rounded bg-surface-2 border border-border-hairline flex items-center justify-center shrink-0">
                    <FileText className="w-4 h-4 text-ink-muted" strokeWidth={1.75} />
                  </div>
                )}
                <div className="min-w-0">
                  <div className="font-medium text-ink-primary truncate">{att.original_filename}</div>
                  <div className="text-[11px] font-mono text-ink-muted">
                    {att.mime_type} · {formatBytes(att.size_bytes)}
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-1.5 shrink-0">
                <a
                  href={att.download_url}
                  target="_blank"
                  rel="noreferrer"
                  aria-label={`Download ${att.original_filename}`}
                  className="h-7 px-2 rounded border border-border-strong bg-surface-2 text-ink-primary hover:bg-surface-3 inline-flex items-center gap-1"
                >
                  <Download className="w-3.5 h-3.5" strokeWidth={1.75} />
                  <span>Download</span>
                </a>
                {canUpload && (
                  <button
                    type="button"
                    aria-label={`Delete ${att.original_filename}`}
                    disabled={isDeleting}
                    onClick={() => onDelete(att.id)}
                    className="p-1.5 rounded text-ink-muted hover:text-signal-danger hover:bg-surface-2 disabled:opacity-50"
                  >
                    <Trash2 className="w-3.5 h-3.5" strokeWidth={1.75} />
                  </button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
