"use client";
import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type DragEvent,
  type FormEvent,
} from "react";
import Link from "next/link";
import {
  ArrowRight,
  BriefcaseBusiness,
  Download,
  Eye,
  FileText,
  FolderOpen,
  Plus,
  ShieldCheck,
  Sparkles,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import { api, label, message } from "@/lib/api";
import {
  cvFileUrl,
  downloadVaultFile,
  encodeFileBase64,
  formatFileSize,
  jobFileUrl,
  stemFromFilename,
  type LibraryView,
  type SavedCV,
  type SavedJob,
} from "@/lib/profile-library";
import {
  DocumentViewerModal,
  type DocumentPreviewTarget,
} from "@/components/document-viewer";
import { usePracticeGoal } from "@/lib/workspace";
import { ProfileForm } from "@/components/practice-profile";
import { Results } from "./results";
import { dateTime } from "../practice/types";

const MAX_FILE_BYTES = 5 * 1024 * 1024;

function LibraryTab({
  library,
  reload,
}: {
  library?: LibraryView;
  reload: () => Promise<void>;
}) {
  const goal = usePracticeGoal();
  const [cvTitle, setCvTitle] = useState("");
  const [cvFile, setCvFile] = useState<File | null>(null);
  const [cvDragging, setCvDragging] = useState(false);
  const cvInputRef = useRef<HTMLInputElement>(null);

  const [jobTitle, setJobTitle] = useState("");
  const [company, setCompany] = useState("");
  const [jobRole, setJobRole] = useState<"backend" | "frontend">(goal.target_role);
  const [jobLevel, setJobLevel] = useState<"intern" | "junior">(goal.target_level);
  const [jdMode, setJdMode] = useState<"text" | "file">("text");
  const [jdText, setJdText] = useState("");
  const [jdFile, setJdFile] = useState<File | null>(null);
  const [jdDragging, setJdDragging] = useState(false);
  const jdInputRef = useRef<HTMLInputElement>(null);

  const [preview, setPreview] = useState<DocumentPreviewTarget | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  function selectCvFile(file: File | null) {
    setError("");
    if (!file) {
      setCvFile(null);
      return;
    }
    const lower = file.name.toLowerCase();
    if (!lower.endsWith(".pdf")) {
      setError("Kho CV chỉ hỗ trợ lưu tệp PDF để hiển thị bản gốc.");
      return;
    }
    if (!file.size || file.size > MAX_FILE_BYTES) {
      setError("Tệp CV PDF không hợp lệ hoặc vượt quá 5 MB.");
      return;
    }
    setCvFile(file);
    if (!cvTitle.trim()) {
      setCvTitle(stemFromFilename(file.name));
    }
  }

  function selectJdFile(file: File | null) {
    setError("");
    if (!file) {
      setJdFile(null);
      return;
    }
    const lower = file.name.toLowerCase();
    if (!lower.endsWith(".pdf") && !lower.endsWith(".txt")) {
      setError("Tệp JD chỉ hỗ trợ định dạng PDF hoặc TXT.");
      return;
    }
    if (!file.size || file.size > MAX_FILE_BYTES) {
      setError("Tệp JD không hợp lệ hoặc vượt quá 5 MB.");
      return;
    }
    setJdFile(file);
    if (!jobTitle.trim()) {
      setJobTitle(stemFromFilename(file.name));
    }
  }

  function onCvDrop(e: DragEvent<HTMLLabelElement>) {
    e.preventDefault();
    setCvDragging(false);
    if (busy) return;
    selectCvFile(e.dataTransfer.files?.[0] ?? null);
  }

  function onJdDrop(e: DragEvent<HTMLLabelElement>) {
    e.preventDefault();
    setJdDragging(false);
    if (busy) return;
    selectJdFile(e.dataTransfer.files?.[0] ?? null);
  }

  async function addCV(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!cvFile) {
      setError("Vui lòng chọn tệp CV dạng PDF để lưu.");
      return;
    }
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const cv_b64 = await encodeFileBase64(cvFile);
      await api("profiles/cvs", "POST", {
        title: cvTitle.trim() || stemFromFilename(cvFile.name) || cvFile.name,
        filename: cvFile.name,
        format: "pdf",
        cv_b64,
      });
      setCvTitle("");
      setCvFile(null);
      if (cvInputRef.current) cvInputRef.current.value = "";
      setNotice("Đã lưu tệp CV PDF vào kho cá nhân.");
      await reload();
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  async function addJob(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const trimmedTitle = jobTitle.trim();
    if (!trimmedTitle) {
      setError("Vui lòng nhập tên vị trí cho JD.");
      return;
    }
    if (jdMode === "file" && !jdFile) {
      setError("Vui lòng chọn tệp JD dạng PDF hoặc TXT.");
      return;
    }
    if (jdMode === "text" && !jdText.trim()) {
      setError("Vui lòng dán nội dung mô tả công việc (JD).");
      return;
    }

    setBusy(true);
    setError("");
    setNotice("");
    try {
      if (jdMode === "file" && jdFile) {
        const isPdf = jdFile.name.toLowerCase().endsWith(".pdf");
        const file_b64 = await encodeFileBase64(jdFile);
        await api("profiles/jobs", "POST", {
          title: trimmedTitle,
          company: company.trim(),
          role: jobRole,
          target_level: jobLevel,
          format: isPdf ? "pdf" : "txt",
          filename: jdFile.name,
          file_b64,
        });
      } else {
        await api("profiles/jobs", "POST", {
          title: trimmedTitle,
          company: company.trim(),
          role: jobRole,
          target_level: jobLevel,
          format: "txt",
          jd_text: jdText.trim(),
        });
      }
      setJobTitle("");
      setCompany("");
      setJdText("");
      setJdFile(null);
      if (jdInputRef.current) jdInputRef.current.value = "";
      setNotice("Đã lưu tệp JD vào kho cá nhân.");
      await reload();
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  async function deleteCV(cv: SavedCV) {
    if (!confirm(`Xóa tệp CV "${cv.title}" khỏi kho lưu trữ?`)) return;
    setError("");
    setNotice("");
    try {
      await api(`profiles/cvs/${encodeURIComponent(cv.cv_id)}`, "DELETE");
      if (preview?.kind === "cv" && preview.cv.cv_id === cv.cv_id) {
        setPreview(null);
      }
      await reload();
    } catch (err) {
      setError(message(err));
    }
  }

  async function deleteJob(job: SavedJob) {
    if (!confirm(`Xóa tệp JD "${job.title}" khỏi kho lưu trữ?`)) return;
    setError("");
    setNotice("");
    try {
      await api(`profiles/jobs/${encodeURIComponent(job.job_id)}`, "DELETE");
      if (preview?.kind === "job" && preview.job.job_id === job.job_id) {
        setPreview(null);
      }
      await reload();
    } catch (err) {
      setError(message(err));
    }
  }

  async function handleDownload(url: string, filename: string) {
    setError("");
    try {
      await downloadVaultFile(url, filename);
    } catch (err) {
      setError(message(err));
    }
  }

  const cvs = library?.cvs ?? [];
  const jobs = library?.jobs ?? [];

  return (
    <div className="stack">
      {notice && (
        <p className="notice !mb-0" role="status">
          {notice}
        </p>
      )}
      {error && <p role="alert">{error}</p>}

      <div className="grid lg:grid-cols-2 gap-5 items-stretch">
        <form
          className="panel flex flex-col gap-4"
          onSubmit={addCV}
          aria-label="Tải lên tệp CV PDF"
        >
          <div className="vault-card-head">
            <span className="vault-icon-badge pdf" aria-hidden>
              <FileText size={18} />
            </span>
            <div>
              <h2>Lưu tệp CV (PDF)</h2>
              <p className="muted text-xs mt-0.5">
                Lưu bản CV PDF để xem trực tiếp và chọn nhanh khi phỏng vấn thử
                AI.
              </p>
            </div>
          </div>

          <label>
            Tên gợi nhớ CV
            <input
              value={cvTitle}
              onChange={(e) => setCvTitle(e.target.value)}
              placeholder="Ví dụ: CV Backend Intern Q2/2026"
              maxLength={160}
            />
          </label>

          <div className="flex flex-col gap-2 flex-1">
            <span className="text-sm font-semibold">Tệp CV định dạng PDF</span>
            <label
              htmlFor="vault-cv-file"
              className={`vault-dropzone flex-1 ${cvDragging ? "dragging" : ""}`}
              onDragOver={(e) => {
                e.preventDefault();
                if (!busy) setCvDragging(true);
              }}
              onDragLeave={() => setCvDragging(false)}
              onDrop={onCvDrop}
            >
              <input
                ref={cvInputRef}
                id="vault-cv-file"
                type="file"
                className="vault-file-input"
                accept=".pdf,application/pdf"
                disabled={busy}
                onChange={(e) => selectCvFile(e.target.files?.[0] ?? null)}
              />
              {cvFile ? (
                <div className="vault-dropzone-picked">
                  <span className="vault-format-badge pdf">PDF</span>
                  <div className="min-w-0 text-left flex-1">
                    <strong className="block truncate text-sm">
                      {cvFile.name}
                    </strong>
                    <span className="muted text-xs">
                      {formatFileSize(cvFile.size)} · Nhấn để đổi tệp PDF
                    </span>
                  </div>
                  <button
                    type="button"
                    className="icon"
                    aria-label="Bỏ tệp CV đã chọn"
                    onClick={(e) => {
                      e.preventDefault();
                      setCvFile(null);
                      if (cvInputRef.current) cvInputRef.current.value = "";
                    }}
                  >
                    <X size={16} />
                  </button>
                </div>
              ) : (
                <>
                  <span className="vault-dropzone-icon" aria-hidden>
                    <Upload size={20} />
                  </span>
                  <strong className="text-sm">
                    Kéo thả hoặc nhấn để chọn tệp PDF
                  </strong>
                  <span className="muted text-xs">
                    Chỉ nhận PDF có lớp văn bản · Tối đa 5 MB, 20 trang
                  </span>
                </>
              )}
            </label>
          </div>

          <div className="vault-info-strip">
            <ShieldCheck
              size={16}
              className="text-indigo-600 shrink-0 mt-0.5"
              aria-hidden
            />
            <span>
              Lưu riêng theo tài khoản của bạn (tự động xóa sau{" "}
              {library?.retention_days ?? 90} ngày) và có thể xóa bất cứ lúc
              nào.
            </span>
          </div>

          <button
            type="submit"
            className="primary w-full mt-auto"
            disabled={busy || !cvFile}
          >
            <Upload size={15} />
            {busy ? "Đang lưu…" : "Lưu tệp CV"}
          </button>
        </form>

        <form
          className="panel flex flex-col gap-4"
          onSubmit={addJob}
          aria-label="Lưu tệp JD mục tiêu"
        >
          <div className="vault-card-head">
            <span className="vault-icon-badge jd" aria-hidden>
              <BriefcaseBusiness size={18} />
            </span>
            <div>
              <h2>Lưu tệp JD mục tiêu</h2>
              <p className="muted text-xs mt-0.5">
                Lưu mô tả công việc dạng văn bản hoặc tệp PDF/TXT để xem lại và
                dùng cho phỏng vấn thử AI.
              </p>
            </div>
          </div>

          <div className="grid sm:grid-cols-2 gap-3">
            <label>
              Tên vị trí
              <input
                required
                value={jobTitle}
                onChange={(e) => setJobTitle(e.target.value)}
                placeholder="Ví dụ: Backend Intern"
                maxLength={160}
              />
            </label>
            <label>
              Công ty
              <input
                value={company}
                onChange={(e) => setCompany(e.target.value)}
                placeholder="Ví dụ: TechCorp"
                maxLength={120}
              />
            </label>
          </div>

          <div className="grid sm:grid-cols-2 gap-3">
            <label>
              Chuyên môn
              <select
                value={jobRole}
                onChange={(e) =>
                  setJobRole(e.target.value as "backend" | "frontend")
                }
              >
                <option value="backend">Backend</option>
                <option value="frontend">Frontend</option>
              </select>
            </label>
            <label>
              Cấp bậc
              <select
                value={jobLevel}
                onChange={(e) =>
                  setJobLevel(e.target.value as "intern" | "junior")
                }
              >
                <option value="intern">Intern</option>
                <option value="junior">Junior</option>
              </select>
            </label>
          </div>

          <div className="flex flex-col gap-2 flex-1">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <span className="text-sm font-semibold">Nội dung JD</span>
              <div
                className="vault-seg-sm"
                role="tablist"
                aria-label="Cách nhập JD"
              >
                <button
                  type="button"
                  role="tab"
                  aria-selected={jdMode === "text"}
                  className={jdMode === "text" ? "active" : ""}
                  onClick={() => setJdMode("text")}
                >
                  Dán văn bản
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={jdMode === "file"}
                  className={jdMode === "file" ? "active" : ""}
                  onClick={() => setJdMode("file")}
                >
                  Tải tệp PDF / TXT
                </button>
              </div>
            </div>

            {jdMode === "text" ? (
              <div className="flex flex-col gap-1 flex-1">
                <textarea
                  aria-label="Nội dung JD"
                  required
                  rows={5}
                  maxLength={20000}
                  value={jdText}
                  onChange={(e) => setJdText(e.target.value)}
                  placeholder="Dán mô tả công việc, yêu cầu kỹ năng, trách nhiệm của vị trí cần ứng tuyển…"
                  className="vault-textarea flex-1 min-h-36"
                />
                <span className="muted text-xs text-right">
                  {jdText.length.toLocaleString("vi-VN")} / 20.000 ký tự · Lưu
                  thành tệp .TXT
                </span>
              </div>
            ) : (
              <label
                htmlFor="vault-jd-file"
                className={`vault-dropzone flex-1 ${jdDragging ? "dragging" : ""}`}
                onDragOver={(e) => {
                  e.preventDefault();
                  if (!busy) setJdDragging(true);
                }}
                onDragLeave={() => setJdDragging(false)}
                onDrop={onJdDrop}
              >
                <input
                  ref={jdInputRef}
                  id="vault-jd-file"
                  type="file"
                  className="vault-file-input"
                  accept=".pdf,.txt,application/pdf,text/plain"
                  disabled={busy}
                  onChange={(e) => selectJdFile(e.target.files?.[0] ?? null)}
                />
                {jdFile ? (
                  <div className="vault-dropzone-picked">
                    <span
                      className={`vault-format-badge ${jdFile.name.toLowerCase().endsWith(".pdf") ? "pdf" : "txt"}`}
                    >
                      {jdFile.name.toLowerCase().endsWith(".pdf")
                        ? "PDF"
                        : "TXT"}
                    </span>
                    <div className="min-w-0 text-left flex-1">
                      <strong className="block truncate text-sm">
                        {jdFile.name}
                      </strong>
                      <span className="muted text-xs">
                        {formatFileSize(jdFile.size)} · Nhấn để đổi tệp
                      </span>
                    </div>
                    <button
                      type="button"
                      className="icon"
                      aria-label="Bỏ tệp JD đã chọn"
                      onClick={(e) => {
                        e.preventDefault();
                        setJdFile(null);
                        if (jdInputRef.current) jdInputRef.current.value = "";
                      }}
                    >
                      <X size={16} />
                    </button>
                  </div>
                ) : (
                  <>
                    <span className="vault-dropzone-icon" aria-hidden>
                      <Upload size={20} />
                    </span>
                    <strong className="text-sm">
                      Kéo thả hoặc nhấn để chọn tệp JD
                    </strong>
                    <span className="muted text-xs">
                      Hỗ trợ PDF có văn bản hoặc TXT (UTF-8) · Tối đa 5 MB
                    </span>
                  </>
                )}
              </label>
            )}
          </div>

          <button
            type="submit"
            className="primary w-full mt-auto"
            disabled={busy || (jdMode === "file" && !jdFile)}
          >
            <Plus size={15} />
            {busy ? "Đang lưu…" : "Lưu tệp JD"}
          </button>
        </form>
      </div>

      <section className="panel stack">
        <div className="vault-section-head">
          <div className="vault-card-head">
            <span className="vault-icon-badge pdf" aria-hidden>
              <FileText size={18} />
            </span>
            <div>
              <h2>Kho CV đã lưu ({cvs.length})</h2>
              <p className="muted text-xs mt-0.5">
                Xem trực tiếp bản PDF gốc, tải xuống hoặc dùng ngay cho buổi
                phỏng vấn thử AI.
              </p>
            </div>
          </div>
        </div>

        {!cvs.length ? (
          <div className="vault-empty">
            <FileText size={26} className="mx-auto text-indigo-400 mb-2" />
            <p className="font-medium text-slate-700">
              Chưa có tệp CV PDF nào được lưu
            </p>
            <p className="muted text-xs mt-1">
              Tải lên CV PDF ở biểu mẫu phía trên để xem trực tiếp và sử dụng
              cho phỏng vấn thử AI.
            </p>
          </div>
        ) : (
          <div className="grid md:grid-cols-2 gap-4">
            {cvs.map((cv) => {
              const canViewPdf = cv.format === "pdf" && cv.has_file;
              return (
                <article key={cv.cv_id} className="vault-file-card">
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex items-start gap-3 min-w-0">
                      <span
                        className={`vault-format-badge shrink-0 mt-0.5 ${cv.format === "pdf" ? "pdf" : "txt"}`}
                      >
                        {cv.format.toUpperCase()}
                      </span>
                      <div className="min-w-0">
                        <h3 className="text-sm font-semibold truncate">
                          {cv.title}
                        </h3>
                        <p className="muted text-xs mt-0.5 truncate">
                          {cv.filename ?? "CV văn bản"} ·{" "}
                          {cv.size_bytes > 0
                            ? formatFileSize(cv.size_bytes)
                            : `${cv.char_count.toLocaleString("vi-VN")} ký tự`}{" "}
                          · {dateTime(cv.updated_at)}
                        </p>
                      </div>
                    </div>
                  </div>

                  <div className="vault-card-actions">
                    <button
                      type="button"
                      className="secondary vault-btn-sm"
                      onClick={() => setPreview({ kind: "cv", cv })}
                    >
                      <Eye size={14} />
                      {canViewPdf ? "Xem PDF" : "Xem nội dung"}
                    </button>
                    {cv.has_file && (
                      <Link
                        href={`/practice?mode=profile&cv_id=${encodeURIComponent(cv.cv_id)}`}
                        className="vault-link-btn"
                      >
                        Phỏng vấn thử
                        <ArrowRight size={13} />
                      </Link>
                    )}
                    <div className="flex items-center gap-1 ml-auto">
                      {cv.has_file && (
                        <button
                          type="button"
                          className="icon"
                          aria-label={`Tải xuống CV ${cv.title}`}
                          title="Tải xuống"
                          onClick={() =>
                            handleDownload(
                              cvFileUrl(cv.cv_id),
                              cv.filename ?? `${cv.title}.pdf`,
                            )
                          }
                        >
                          <Download size={15} />
                        </button>
                      )}
                      <button
                        type="button"
                        className="icon text-red-700"
                        aria-label={`Xóa CV ${cv.title}`}
                        title="Xóa CV"
                        onClick={() => deleteCV(cv)}
                      >
                        <Trash2 size={15} />
                      </button>
                    </div>
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </section>

      <section className="panel stack">
        <div className="vault-section-head">
          <div className="vault-card-head">
            <span className="vault-icon-badge jd" aria-hidden>
              <BriefcaseBusiness size={18} />
            </span>
            <div>
              <h2>Kho JD đã lưu ({jobs.length})</h2>
              <p className="muted text-xs mt-0.5">
                Mở xem đầy đủ mô tả công việc (JD) và chọn nhanh khi luyện phỏng
                vấn thử AI.
              </p>
            </div>
          </div>
        </div>

        {!jobs.length ? (
          <div className="vault-empty">
            <BriefcaseBusiness
              size={26}
              className="mx-auto text-indigo-400 mb-2"
            />
            <p className="font-medium text-slate-700">
              Chưa có tệp JD nào được lưu
            </p>
            <p className="muted text-xs mt-1">
              Dán nội dung hoặc tải lên tệp JD (PDF/TXT) ở trên để lưu lại và
              dùng cho phỏng vấn thử AI.
            </p>
          </div>
        ) : (
          <div className="grid md:grid-cols-2 gap-4">
            {jobs.map((job) => (
              <article key={job.job_id} className="vault-file-card">
                <div className="flex items-start gap-3 min-w-0">
                  <span
                    className={`vault-format-badge shrink-0 mt-0.5 ${job.format === "pdf" ? "pdf" : "txt"}`}
                  >
                    {job.format.toUpperCase()}
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2 flex-wrap">
                      <h3 className="text-sm font-semibold">{job.title}</h3>
                      {job.company && (
                        <span className="muted text-xs">· {job.company}</span>
                      )}
                    </div>
                    <div className="flex items-center gap-1.5 flex-wrap mt-1.5">
                      <span className="tag !py-0.5 !px-2 text-[11px]">
                        {label(job.role)}
                      </span>
                      <span className="pill !py-0.5 !px-2 text-[11px]">
                        {label(job.target_level)}
                      </span>
                      <span className="muted text-xs">
                        · {formatFileSize(job.size_bytes)} ·{" "}
                        {dateTime(job.updated_at)}
                      </span>
                    </div>
                  </div>
                </div>

                <div className="vault-card-snippet">
                  <p>{job.jd_text}</p>
                </div>

                <div className="vault-card-actions">
                  <button
                    type="button"
                    className="secondary vault-btn-sm"
                    onClick={() => setPreview({ kind: "job", job })}
                  >
                    <Eye size={14} />
                    Xem JD
                  </button>
                  <Link
                    href={`/practice?mode=profile&job_id=${encodeURIComponent(job.job_id)}&role=${job.role}&level=${job.target_level}`}
                    className="vault-link-btn"
                  >
                    Phỏng vấn thử
                    <ArrowRight size={13} />
                  </Link>
                  <div className="flex items-center gap-1 ml-auto">
                    <button
                      type="button"
                      className="icon"
                      aria-label={`Tải xuống JD ${job.title}`}
                      title="Tải xuống"
                      onClick={() =>
                        handleDownload(jobFileUrl(job.job_id), job.filename)
                      }
                    >
                      <Download size={15} />
                    </button>
                    <button
                      type="button"
                      className="icon text-red-700"
                      aria-label={`Xóa JD ${job.title}`}
                      title="Xóa JD"
                      onClick={() => deleteJob(job)}
                    >
                      <Trash2 size={15} />
                    </button>
                  </div>
                </div>
              </article>
            ))}
          </div>
        )}
      </section>

      <DocumentViewerModal
        target={preview}
        onClose={() => setPreview(null)}
      />
    </div>
  );
}

export default function Profiles() {
  const [tab, setTab] = useState<"analyze" | "library">("analyze");
  const [library, setLibrary] = useState<LibraryView>();

  const loadLibrary = useCallback(async () => {
    try {
      const res = await fetch("/api/profiles/library", { cache: "no-store" });
      if (res.ok) setLibrary((await res.json()) as LibraryView);
    } catch {
      // Optional load when mocked without library endpoint
    }
  }, []);

  useEffect(() => {
    void loadLibrary();
  }, [loadLibrary]);

  return (
    <>
      <div className="heading flex-wrap">
        <div>
          <h1>Hồ sơ & Mục tiêu</h1>
          <p>
            Lưu trữ tệp CV PDF và mô tả công việc (JD) để xem lại trực tiếp, đối
            chiếu năng lực và sử dụng cho phỏng vấn thử AI.
          </p>
        </div>
      </div>

      <div className="portal-tabs" role="tablist" aria-label="Mục hồ sơ">
        <button
          type="button"
          role="tab"
          aria-selected={tab === "analyze"}
          className={tab === "analyze" ? "portal-tab active" : "portal-tab"}
          onClick={() => setTab("analyze")}
        >
          <Sparkles size={15} />
          Chấm độ khớp CV – JD
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "library"}
          className={tab === "library" ? "portal-tab active" : "portal-tab"}
          onClick={() => setTab("library")}
        >
          <FolderOpen size={15} />
          Kho CV & JD
          {library && (
            <span className="portal-tab-count">
              {library.cvs.length + library.jobs.length}
            </span>
          )}
        </button>
      </div>

      {tab === "analyze" && (
        <ProfileForm
          library={library}
          finalStepLabel="Hồ sơ năng lực"
          renderResult={({ profile, backToConfirm, resetAll }) => (
            <Results
              profile={profile}
              clear={resetAll}
              onBackToConfirm={backToConfirm}
            />
          )}
        />
      )}
      {tab === "library" && (
        <LibraryTab library={library} reload={loadLibrary} />
      )}
    </>
  );
}
