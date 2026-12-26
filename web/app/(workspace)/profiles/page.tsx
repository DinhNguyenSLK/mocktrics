"use client";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import {
  ArrowRight,
  BriefcaseBusiness,
  FileText,
  FolderGit2,
  Plus,
  RefreshCw,
  Sparkles,
  Trash2,
  Upload,
} from "lucide-react";
import { api, label, message } from "@/lib/api";
import { useWorkspace } from "@/lib/workspace";
import { ProfileForm } from "@/components/practice-profile";
import { Results, type Profile } from "./results";
import { dateTime } from "../practice/types";

type SavedCV = {
  cv_id: string;
  title: string;
  filename: string | null;
  format: "pdf" | "docx" | "text";
  content_text: string;
  char_count: number;
  created_at: number;
  updated_at: number;
};

type MatchBreakdown = {
  score: number;
  matched_competencies: string[];
  missing_competencies: string[];
  matched_keywords: string[];
  missing_keywords: string[];
  source: "heuristic" | "ai_profile";
  summary: string;
};

type SavedJob = {
  job_id: string;
  title: string;
  company: string;
  role: "backend" | "frontend";
  target_level: "intern" | "junior";
  jd_text: string;
  cv_id: string | null;
  match: MatchBreakdown | null;
  created_at: number;
  updated_at: number;
};

type ProjectNote = {
  note_id: string;
  title: string;
  tech_stack: string[];
  summary: string;
  highlights: string[];
  updated_at: number;
};

type LibraryView = {
  cvs: SavedCV[];
  jobs: SavedJob[];
  project_notes: ProjectNote[];
  retention_days: number;
};

function toBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("Không thể đọc tệp CV."));
    reader.onload = () => {
      const value = String(reader.result ?? "");
      const idx = value.indexOf(",");
      resolve(idx >= 0 ? value.slice(idx + 1) : value);
    };
    reader.readAsDataURL(file);
  });
}

function LibraryTab({
  library,
  reload,
}: {
  library?: LibraryView;
  reload: () => Promise<void>;
}) {
  const {
    catalog: { competencies },
  } = useWorkspace();
  const [cvTitle, setCvTitle] = useState("");
  const [cvText, setCvText] = useState("");
  const [cvFile, setCvFile] = useState<File | null>(null);
  const [jobTitle, setJobTitle] = useState("");
  const [company, setCompany] = useState("");
  const [jobRole, setJobRole] = useState<"backend" | "frontend">("backend");
  const [jobLevel, setJobLevel] = useState<"intern" | "junior">("intern");
  const [jdText, setJdText] = useState("");
  const [selectedCvId, setSelectedCvId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  async function addCV(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      if (cvFile) {
        const lower = cvFile.name.toLowerCase();
        const fmt = lower.endsWith(".docx") ? "docx" : "pdf";
        const cv_b64 = await toBase64(cvFile);
        await api("profiles/cvs", "POST", {
          title: cvTitle.trim() || cvFile.name,
          filename: cvFile.name,
          format: fmt,
          cv_b64,
        });
      } else {
        await api("profiles/cvs", "POST", {
          title: cvTitle.trim(),
          format: "text",
          content_text: cvText.trim(),
        });
      }
      setCvTitle("");
      setCvText("");
      setCvFile(null);
      setNotice("Đã lưu bản CV vào thư viện cá nhân.");
      await reload();
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  async function addJob(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await api("profiles/jobs", "POST", {
        title: jobTitle.trim(),
        company: company.trim(),
        role: jobRole,
        target_level: jobLevel,
        jd_text: jdText.trim(),
        cv_id: selectedCvId || null,
      });
      setJobTitle("");
      setCompany("");
      setJdText("");
      setNotice("Đã lưu JD mục tiêu và tính điểm độ khớp.");
      await reload();
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  async function rematch(jobId: string, cvId: string) {
    if (!cvId) return;
    setBusy(true);
    setError("");
    try {
      await api(`profiles/jobs/${encodeURIComponent(jobId)}/match`, "POST", {
        cv_id: cvId,
      });
      await reload();
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  async function deleteCV(cvId: string) {
    if (!confirm("Xóa bản CV này khỏi thư viện?")) return;
    await api(`profiles/cvs/${encodeURIComponent(cvId)}`, "DELETE");
    await reload();
  }

  async function deleteJob(jobId: string) {
    if (!confirm("Xóa JD mục tiêu này?")) return;
    await api(`profiles/jobs/${encodeURIComponent(jobId)}`, "DELETE");
    await reload();
  }

  const nameOf = (id: string) => competencies[id] ?? id;

  return (
    <div className="stack">
      {notice && (
        <p className="notice" role="status">
          {notice}
        </p>
      )}
      {error && <p role="alert">{error}</p>}

      <div className="grid lg:grid-cols-2 gap-5 items-start">
        <form className="panel stack" onSubmit={addCV}>
          <div className="flex items-center gap-2">
            <FileText size={18} className="text-indigo-600" />
            <h2>Lưu bản CV mới</h2>
          </div>
          <label>
            Tên gợi nhớ phiên bản CV
            <input
              required={!cvFile}
              value={cvTitle}
              onChange={(e) => setCvTitle(e.target.value)}
              placeholder="Ví dụ: CV Backend Intern Q2/2026"
            />
          </label>
          <label>
            Tải lên tệp PDF/DOCX (tùy chọn)
            <input
              type="file"
              accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
              onChange={(e) => setCvFile(e.target.files?.[0] ?? null)}
            />
          </label>
          {!cvFile && (
            <label>
              Hoặc dán nội dung văn bản CV
              <textarea
                required
                rows={4}
                value={cvText}
                onChange={(e) => setCvText(e.target.value)}
                placeholder="Dán tóm tắt kỹ năng, dự án, kinh nghiệm từ CV…"
                className="interview-textarea"
              />
            </label>
          )}
          <p className="muted text-xs">
            CV lưu riêng theo tài khoản của bạn (tự động xóa sau{" "}
            {library?.retention_days ?? 90} ngày) và có thể xóa bất cứ lúc nào.
          </p>
          <button type="submit" className="primary" disabled={busy}>
            <Upload size={15} />
            Lưu CV
          </button>
        </form>

        <form className="panel stack" onSubmit={addJob}>
          <div className="flex items-center gap-2">
            <BriefcaseBusiness size={18} className="text-indigo-600" />
            <h2>Thêm JD đang nhắm tới</h2>
          </div>
          <div className="grid sm:grid-cols-2 gap-3">
            <label>
              Tên vị trí
              <input
                required
                value={jobTitle}
                onChange={(e) => setJobTitle(e.target.value)}
                placeholder="Ví dụ: Backend Intern"
              />
            </label>
            <label>
              Công ty
              <input
                value={company}
                onChange={(e) => setCompany(e.target.value)}
                placeholder="Ví dụ: TechCorp"
              />
            </label>
          </div>
          <div className="grid sm:grid-cols-3 gap-3">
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
            <label>
              So khớp với CV
              <select
                value={selectedCvId}
                onChange={(e) => setSelectedCvId(e.target.value)}
              >
                <option value="">Chọn sau</option>
                {(library?.cvs ?? []).map((cv) => (
                  <option key={cv.cv_id} value={cv.cv_id}>
                    {cv.title}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <label>
            Nội dung JD
            <textarea
              required
              rows={4}
              value={jdText}
              onChange={(e) => setJdText(e.target.value)}
              placeholder="Dán mô tả công việc (JD) cần ứng tuyển…"
              className="interview-textarea"
            />
          </label>
          <button type="submit" className="primary" disabled={busy}>
            <Plus size={15} />
            Lưu JD & Chấm độ khớp
          </button>
        </form>
      </div>

      <section className="panel stack">
        <h2>Các bản CV đã lưu ({library?.cvs.length ?? 0})</h2>
        {!library?.cvs.length ? (
          <p className="muted">Chưa có bản CV nào được lưu.</p>
        ) : (
          <div className="grid md:grid-cols-2 gap-3.5">
            {library.cvs.map((cv) => (
              <article
                key={cv.cv_id}
                className="rounded-xl border border-slate-200 p-4 flex flex-col gap-2 bg-slate-50/50"
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <strong>{cv.title}</strong>
                    <div className="muted text-xs">
                      {cv.format.toUpperCase()} ·{" "}
                      {cv.char_count.toLocaleString("vi-VN")} ký tự ·{" "}
                      {dateTime(cv.updated_at)}
                    </div>
                  </div>
                  <button
                    type="button"
                    className="icon text-red-700"
                    aria-label={`Xóa CV ${cv.title}`}
                    onClick={() => deleteCV(cv.cv_id)}
                  >
                    <Trash2 size={16} />
                  </button>
                </div>
                <p className="text-xs text-slate-600 line-clamp-3 whitespace-pre-wrap">
                  {cv.content_text}
                </p>
              </article>
            ))}
          </div>
        )}
      </section>

      <section className="panel stack">
        <h2>Danh sách JD mục tiêu ({library?.jobs.length ?? 0})</h2>
        {!library?.jobs.length ? (
          <p className="muted">
            Chưa có JD mục tiêu nào. Thêm JD ở trên để chấm độ khớp với CV của
            bạn.
          </p>
        ) : (
          <div className="stack">
            {library.jobs.map((job) => (
              <article
                key={job.job_id}
                className="rounded-xl border border-slate-200 p-4 stack !gap-3"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2 flex-wrap">
                      <h3 className="text-base">{job.title}</h3>
                      {job.company && (
                        <span className="muted text-sm">· {job.company}</span>
                      )}
                      <span className="tag">{label(job.role)}</span>
                      <span className="pill">{label(job.target_level)}</span>
                    </div>
                    <p className="muted text-xs mt-1">
                      Lưu ngày {dateTime(job.created_at)}
                    </p>
                  </div>
                  <div className="flex items-center gap-2 flex-wrap">
                    {job.match && (
                      <span className="qp-match-badge">
                        Độ khớp: {job.match.score}%
                      </span>
                    )}
                    <Link
                      href={`/practice?role=${job.role}&level=${job.target_level}`}
                      className="secondary !min-h-9 !py-1.5 !px-3 text-xs"
                    >
                      Luyện phỏng vấn
                      <ArrowRight size={13} />
                    </Link>
                    <button
                      type="button"
                      className="icon text-red-700"
                      aria-label={`Xóa JD ${job.title}`}
                      onClick={() => deleteJob(job.job_id)}
                    >
                      <Trash2 size={16} />
                    </button>
                  </div>
                </div>

                {job.match && (
                  <div className="rounded-lg bg-slate-50 border border-slate-200 p-3 text-xs space-y-2">
                    <p className="text-slate-700">{job.match.summary}</p>
                    <div className="flex flex-wrap gap-1.5">
                      {job.match.matched_competencies.map((cid) => (
                        <span key={cid} className="pill !py-0.5 !px-2 text-xs">
                          ✓ {nameOf(cid)}
                        </span>
                      ))}
                      {job.match.missing_competencies.map((cid) => (
                        <span
                          key={cid}
                          className="tag locked !py-0.5 !px-2 text-xs"
                        >
                          Thiếu: {nameOf(cid)}
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                {(library?.cvs.length ?? 0) > 0 && (
                  <div className="flex items-center gap-2 flex-wrap text-xs">
                    <span className="muted">Chấm khớp với CV:</span>
                    <select
                      aria-label={`Chọn CV so khớp cho ${job.title}`}
                      className="!w-auto !py-1.5 text-xs"
                      defaultValue={job.cv_id ?? ""}
                      onChange={(e) => rematch(job.job_id, e.target.value)}
                    >
                      <option value="">Chọn CV…</option>
                      {library.cvs.map((cv) => (
                        <option key={cv.cv_id} value={cv.cv_id}>
                          {cv.title}
                        </option>
                      ))}
                    </select>
                    {job.cv_id && (
                      <button
                        type="button"
                        className="interview-ghost-btn"
                        disabled={busy}
                        onClick={() => rematch(job.job_id, job.cv_id!)}
                      >
                        <RefreshCw size={12} />
                        Tính lại
                      </button>
                    )}
                  </div>
                )}
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

function NotesTab({
  notes,
  reload,
}: {
  notes: ProjectNote[];
  reload: () => Promise<void>;
}) {
  const [title, setTitle] = useState("");
  const [stackInput, setStackInput] = useState("");
  const [summary, setSummary] = useState("");
  const [highlightsInput, setHighlightsInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api("profiles/notes", "POST", {
        title: title.trim(),
        tech_stack: stackInput
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
        summary: summary.trim(),
        highlights: highlightsInput
          .split("\n")
          .map((s) => s.trim())
          .filter(Boolean),
      });
      setTitle("");
      setStackInput("");
      setSummary("");
      setHighlightsInput("");
      await reload();
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  async function remove(noteId: string) {
    if (!confirm("Xóa ghi chú dự án này?")) return;
    await api(`profiles/notes/${encodeURIComponent(noteId)}`, "DELETE");
    await reload();
  }

  return (
    <div className="stack">
      <form className="panel stack" onSubmit={save}>
        <div className="flex items-center gap-2">
          <FolderGit2 size={18} className="text-indigo-600" />
          <h2>Thêm ghi chú dự án cá nhân</h2>
        </div>
        <p className="muted text-sm">
          Chuẩn bị trước số liệu, kiến trúc và bài học STAR của từng dự án để
          trả lời mạch lạc trong buổi phỏng vấn.
        </p>
        <div className="grid sm:grid-cols-2 gap-3">
          <label>
            Tên dự án
            <input
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Ví dụ: Hệ thống đặt lịch khám trực tuyến"
            />
          </label>
          <label>
            Công nghệ sử dụng (phân cách bằng dấu phẩy)
            <input
              value={stackInput}
              onChange={(e) => setStackInput(e.target.value)}
              placeholder="Python, FastAPI, PostgreSQL, Redis"
            />
          </label>
        </div>
        <label>
          Tóm tắt vai trò & kiến trúc
          <textarea
            required
            rows={3}
            value={summary}
            onChange={(e) => setSummary(e.target.value)}
            placeholder="Mô tả bài toán, vai trò của bạn và các quyết định kỹ thuật chính…"
            className="interview-textarea"
          />
        </label>
        <label>
          Điểm nhấn / Kết quả đo lường được (mỗi dòng 1 ý STAR)
          <textarea
            rows={3}
            value={highlightsInput}
            onChange={(e) => setHighlightsInput(e.target.value)}
            placeholder="Giảm thời gian truy vấn báo cáo từ 1.8s xuống 180ms nhờ composite index"
            className="interview-textarea"
          />
        </label>
        {error && <p role="alert">{error}</p>}
        <div className="flex justify-end">
          <button type="submit" className="primary" disabled={busy}>
            <Plus size={15} />
            Lưu ghi chú dự án
          </button>
        </div>
      </form>

      <div className="grid md:grid-cols-2 gap-4">
        {notes.map((note) => (
          <article key={note.note_id} className="panel stack !gap-3">
            <div className="flex items-start justify-between gap-2">
              <div>
                <h3>{note.title}</h3>
                <span className="muted text-xs">
                  Cập nhật {dateTime(note.updated_at)}
                </span>
              </div>
              <button
                type="button"
                className="icon text-red-700"
                aria-label={`Xóa ghi chú ${note.title}`}
                onClick={() => remove(note.note_id)}
              >
                <Trash2 size={16} />
              </button>
            </div>
            {note.tech_stack.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {note.tech_stack.map((tech) => (
                  <span key={tech} className="tag !py-0.5 !px-2 text-xs">
                    {tech}
                  </span>
                ))}
              </div>
            )}
            <p className="text-sm text-slate-700 whitespace-pre-wrap">
              {note.summary}
            </p>
            {note.highlights.length > 0 && (
              <ul className="list-disc pl-5 text-xs text-slate-600 space-y-1">
                {note.highlights.map((h) => (
                  <li key={h}>{h}</li>
                ))}
              </ul>
            )}
          </article>
        ))}
      </div>
    </div>
  );
}

export default function Profiles() {
  const [tab, setTab] = useState<"analyze" | "library" | "notes">("analyze");
  const [result, setResult] = useState<Profile>();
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
          <h1>Hồ sơ & Mục tiêu (CV & Jobs)</h1>
          <p>
            Quản lý các bản CV, danh sách JD mục tiêu, chấm độ khớp CV – JD và
            ghi chú dự án cá nhân.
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
          <BriefcaseBusiness size={15} />
          Kho CV & JD mục tiêu
          {library && (
            <span className="portal-tab-count">
              {library.cvs.length + library.jobs.length}
            </span>
          )}
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "notes"}
          className={tab === "notes" ? "portal-tab active" : "portal-tab"}
          onClick={() => setTab("notes")}
        >
          <FolderGit2 size={15} />
          Ghi chú dự án
          {library && (
            <span className="portal-tab-count">
              {library.project_notes.length}
            </span>
          )}
        </button>
      </div>

      {tab === "analyze" &&
        (result ? (
          <Results profile={result} clear={() => setResult(undefined)} />
        ) : (
          <ProfileForm onProfile={setResult} />
        ))}
      {tab === "library" && (
        <LibraryTab library={library} reload={loadLibrary} />
      )}
      {tab === "notes" && (
        <NotesTab notes={library?.project_notes ?? []} reload={loadLibrary} />
      )}
    </>
  );
}
