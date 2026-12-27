"use client";
import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  BriefcaseBusiness,
  Check,
  Copy,
  Download,
  ExternalLink,
  FileText,
  X,
} from "lucide-react";
import { label } from "@/lib/api";
import {
  cvFileUrl,
  downloadVaultFile,
  formatFileSize,
  jobFileUrl,
  type SavedCV,
  type SavedJob,
} from "@/lib/profile-library";
import { dateTime } from "@/app/(workspace)/practice/types";

export type DocumentPreviewTarget =
  | { kind: "cv"; cv: SavedCV }
  | { kind: "job"; job: SavedJob };

export function DocumentViewerModal({
  target,
  onClose,
  showPracticeLink = true,
}: {
  target: DocumentPreviewTarget | null;
  onClose: () => void;
  showPracticeLink?: boolean;
}) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [blobUrl, setBlobUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [viewMode, setViewMode] = useState<"pdf" | "text">("pdf");
  const [copied, setCopied] = useState(false);

  const isPdf =
    target !== null &&
    (target.kind === "cv"
      ? target.cv.format === "pdf" && target.cv.has_file
      : target.job.format === "pdf" && target.job.has_file);

  const fileEndpoint =
    target === null
      ? null
      : target.kind === "cv"
        ? cvFileUrl(target.cv.cv_id)
        : jobFileUrl(target.job.job_id);

  const filename =
    target === null
      ? ""
      : target.kind === "cv"
        ? (target.cv.filename ?? `${target.cv.title}.pdf`)
        : target.job.filename;

  const textBody =
    target === null
      ? ""
      : target.kind === "cv"
        ? target.cv.content_text
        : target.job.jd_text;

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (target) {
      if (!dialog.open) dialog.showModal();
    } else if (dialog.open) {
      dialog.close();
    }
  }, [target]);

  useEffect(() => {
    setCopied(false);
    setError("");
    setViewMode(isPdf ? "pdf" : "text");
    if (!target || !isPdf || !fileEndpoint) {
      setBlobUrl(null);
      setLoading(false);
      return;
    }

    let alive = true;
    let createdUrl: string | null = null;
    setLoading(true);
    setBlobUrl(null);

    fetch(fileEndpoint, { cache: "no-store" })
      .then(async (res) => {
        if (!res.ok) {
          const payload = await res.json().catch(() => null);
          throw new Error(payload?.detail ?? "Không thể tải tệp PDF để xem.");
        }
        return res.blob();
      })
      .then((blob) => {
        if (!alive) return;
        const pdfBlob =
          blob.type === "application/pdf"
            ? blob
            : new Blob([blob], { type: "application/pdf" });
        createdUrl = URL.createObjectURL(pdfBlob);
        setBlobUrl(createdUrl);
      })
      .catch((err) => {
        if (alive) {
          setError(
            err instanceof Error ? err.message : "Không thể tải tệp PDF.",
          );
        }
      })
      .finally(() => {
        if (alive) setLoading(false);
      });

    return () => {
      alive = false;
      if (createdUrl) URL.revokeObjectURL(createdUrl);
    };
  }, [target, isPdf, fileEndpoint]);

  if (!target) return null;

  async function handleCopy() {
    if (!textBody) return;
    try {
      await navigator.clipboard.writeText(textBody);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      setError("Trình duyệt không cho phép sao chép tự động.");
    }
  }

  async function handleDownload() {
    if (!fileEndpoint) return;
    try {
      setError("");
      await downloadVaultFile(fileEndpoint, filename);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Không thể tải tệp xuống.",
      );
    }
  }

  const practiceHref =
    target.kind === "cv"
      ? `/practice?mode=profile&cv_id=${encodeURIComponent(target.cv.cv_id)}`
      : `/practice?mode=profile&job_id=${encodeURIComponent(target.job.job_id)}&role=${target.job.role}&level=${target.job.target_level}`;

  return (
    <dialog
      ref={dialogRef}
      className="vault-viewer-dialog"
      aria-labelledby="vault-viewer-title"
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onClick={(e) => {
        if (e.target === dialogRef.current) onClose();
      }}
    >
      <div className="vault-viewer-shell">
        <header className="vault-viewer-head">
          <div className="flex items-start gap-3 min-w-0">
            <span
              className={`vault-icon-badge shrink-0 ${target.kind === "cv" ? "pdf" : "jd"}`}
              aria-hidden
            >
              {target.kind === "cv" ? (
                <FileText size={18} />
              ) : (
                <BriefcaseBusiness size={18} />
              )}
            </span>
            <div className="min-w-0">
              <div className="flex items-center gap-2 flex-wrap">
                <h2 id="vault-viewer-title" className="truncate">
                  {target.kind === "cv" ? target.cv.title : target.job.title}
                </h2>
                <span
                  className={`vault-format-badge ${isPdf ? "pdf" : "txt"}`}
                >
                  {target.kind === "cv"
                    ? target.cv.format.toUpperCase()
                    : target.job.format.toUpperCase()}
                </span>
                {target.kind === "job" && (
                  <>
                    <span className="tag">{label(target.job.role)}</span>
                    <span className="pill">
                      {label(target.job.target_level)}
                    </span>
                  </>
                )}
              </div>
              <p className="muted text-xs mt-1 truncate">
                {target.kind === "job" && target.job.company
                  ? `${target.job.company} · `
                  : ""}
                {filename} ·{" "}
                {formatFileSize(
                  target.kind === "cv"
                    ? target.cv.size_bytes
                    : target.job.size_bytes,
                )}{" "}
                · Lưu{" "}
                {dateTime(
                  target.kind === "cv"
                    ? target.cv.updated_at
                    : target.job.updated_at,
                )}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0 flex-wrap">
            {isPdf && (
              <div className="vault-seg-sm" role="tablist" aria-label="Chế độ xem">
                <button
                  type="button"
                  role="tab"
                  aria-selected={viewMode === "pdf"}
                  className={viewMode === "pdf" ? "active" : ""}
                  onClick={() => setViewMode("pdf")}
                >
                  Bản PDF
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={viewMode === "text"}
                  className={viewMode === "text" ? "active" : ""}
                  onClick={() => setViewMode("text")}
                >
                  Văn bản
                </button>
              </div>
            )}
            {viewMode === "text" && (
              <button
                type="button"
                className="secondary vault-btn-sm"
                onClick={handleCopy}
              >
                {copied ? <Check size={14} /> : <Copy size={14} />}
                {copied ? "Đã sao chép" : "Sao chép"}
              </button>
            )}
            {isPdf && blobUrl && (
              <a
                href={blobUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="secondary vault-btn-sm"
              >
                <ExternalLink size={14} />
                Mở tab mới
              </a>
            )}
            {((target.kind === "cv" && target.cv.has_file) ||
              (target.kind === "job" && target.job.has_file)) && (
              <button
                type="button"
                className="secondary vault-btn-sm"
                onClick={handleDownload}
              >
                <Download size={14} />
                Tải xuống
              </button>
            )}
            <button
              type="button"
              className="icon"
              aria-label="Đóng trình xem"
              onClick={onClose}
            >
              <X size={19} />
            </button>
          </div>
        </header>

        <div className="vault-viewer-body">
          {error && <p role="alert">{error}</p>}

          {isPdf && viewMode === "pdf" ? (
            loading ? (
              <div className="vault-viewer-state">
                <p className="muted">Đang tải bản xem trước PDF…</p>
              </div>
            ) : blobUrl ? (
              <iframe
                src={`${blobUrl}#navpanes=0&view=FitH`}
                title={`Xem PDF ${target.kind === "cv" ? target.cv.title : target.job.title}`}
                className="vault-pdf-frame"
              />
            ) : (
              <div className="vault-viewer-state stack">
                <p className="muted">
                  Không thể hiển thị PDF trực tiếp trong trình duyệt này.
                </p>
                <button
                  type="button"
                  className="secondary"
                  onClick={() => setViewMode("text")}
                >
                  Xem nội dung văn bản trích xuất
                </button>
              </div>
            )
          ) : (
            <div className="vault-text-sheet">{textBody}</div>
          )}
        </div>

        {showPracticeLink && (
          <footer className="vault-viewer-foot">
            <span className="muted text-xs">
              Tệp này có thể chọn trực tiếp trong Phỏng vấn thử AI (chế độ Theo
              JD và CV).
            </span>
            <Link
              href={practiceHref}
              onClick={onClose}
              className="primary vault-btn-sm"
            >
              Dùng cho Phỏng vấn thử AI
              <ArrowRight size={14} />
            </Link>
          </footer>
        )}
      </div>
    </dialog>
  );
}
