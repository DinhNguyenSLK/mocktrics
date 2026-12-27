"use client";
import { useEffect, useMemo, useRef, useState, type DragEvent, type FormEvent } from "react";
import {
  BriefcaseBusiness,
  Eye,
  FileText,
  FolderOpen,
  ScanSearch,
  ShieldCheck,
  Upload,
  X,
} from "lucide-react";
import { api, label as roleLabel, message } from "@/lib/api";
import {
  encodeFileBase64,
  formatFileSize,
  type LibraryView,
  type SavedCV,
  type SavedJob,
} from "@/lib/profile-library";
import {
  DocumentViewerModal,
  type DocumentPreviewTarget,
} from "@/components/document-viewer";
import type { Profile } from "@/app/(workspace)/profiles/results";

type Roles = Record<string, { description: string; keywords: string[] }>;

export function ProfileForm({
  onProfile,
  label = "CV ứng viên",
  library: externalLibrary,
  initialCvId,
  initialJobId,
}: {
  onProfile: (profile: Profile) => void;
  label?: string;
  library?: LibraryView;
  initialCvId?: string | null;
  initialJobId?: string | null;
}) {
  const [roles, setRoles] = useState<Roles>({});
  const [role, setRole] = useState("");
  const [level, setLevel] = useState("");
  const [jdText, setJdText] = useState("");
  const [uploadedFile, setUploadedFile] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);

  const [fetchedLibrary, setFetchedLibrary] = useState<LibraryView>();
  const [selectedJobId, setSelectedJobId] = useState("");
  const [selectedCvId, setSelectedCvId] = useState("");
  const [previewTarget, setPreviewTarget] =
    useState<DocumentPreviewTarget | null>(null);

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const fileInputRef = useRef<HTMLInputElement>(null);
  const prefilledRef = useRef(false);

  const library = externalLibrary ?? fetchedLibrary;
  const ready = Boolean(roles[role] && level);

  useEffect(() => {
    api<Roles>("profiles/roles")
      .then((data) => {
        setRoles(data);
        if (!Object.keys(data).length) {
          setError("Hiện chưa có vị trí nào được mở để phân tích.");
        }
      })
      .catch((e) => setError(message(e)));
  }, []);

  useEffect(() => {
    if (externalLibrary !== undefined) return;
    let alive = true;
    fetch("/api/profiles/library", { cache: "no-store" })
      .then((res) => (res.ok ? (res.json() as Promise<LibraryView>) : null))
      .then((data) => {
        if (alive && data) setFetchedLibrary(data);
      })
      .catch(() => {
        // Optional vault load; manual upload still works if unavailable.
      });
    return () => {
      alive = false;
    };
  }, [externalLibrary]);

  const selectableCvs = useMemo(
    () =>
      (library?.cvs ?? []).filter(
        (cv) => cv.has_file && (cv.format === "pdf" || cv.format === "docx"),
      ),
    [library],
  );
  const savedJobs = useMemo(() => library?.jobs ?? [], [library]);

  const selectedCv: SavedCV | undefined = useMemo(
    () => selectableCvs.find((item) => item.cv_id === selectedCvId),
    [selectableCvs, selectedCvId],
  );
  const selectedJob: SavedJob | undefined = useMemo(
    () => savedJobs.find((item) => item.job_id === selectedJobId),
    [savedJobs, selectedJobId],
  );

  // Pre-fill when arriving from Vault ("Dùng cho Phỏng vấn thử AI")
  useEffect(() => {
    if (prefilledRef.current) return;
    if (!Object.keys(roles).length || !library) return;
    if (!initialJobId && !initialCvId) {
      prefilledRef.current = true;
      return;
    }
    prefilledRef.current = true;
    if (initialJobId) {
      const matchJob = library.jobs.find((j) => j.job_id === initialJobId);
      if (matchJob) {
        setSelectedJobId(matchJob.job_id);
        setJdText(matchJob.jd_text);
        setLevel(matchJob.target_level);
        if (roles[matchJob.role]) {
          setRole(matchJob.role);
        } else {
          setError(
            `Vị trí ${roleLabel(matchJob.role)} hiện đang tạm tắt phân tích hồ sơ.`,
          );
        }
      }
    }
    if (initialCvId) {
      const matchCv = selectableCvs.find((c) => c.cv_id === initialCvId);
      if (matchCv) setSelectedCvId(matchCv.cv_id);
    }
  }, [roles, library, initialJobId, initialCvId, selectableCvs]);

  function handlePickSavedJob(jobId: string) {
    setSelectedJobId(jobId);
    setError("");
    if (!jobId) return;
    const found = savedJobs.find((item) => item.job_id === jobId);
    if (!found) return;
    setJdText(found.jd_text);
    setLevel(found.target_level);
    if (roles[found.role]) {
      setRole(found.role);
    } else {
      setError(
        `Vị trí ${roleLabel(found.role)} hiện đang tạm tắt phân tích hồ sơ.`,
      );
    }
  }

  function handlePickSavedCv(cvId: string) {
    setSelectedCvId(cvId);
    setError("");
    if (cvId) {
      setUploadedFile(null);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  }

  function handleFileSelected(file: File | null) {
    setError("");
    if (!file) {
      setUploadedFile(null);
      return;
    }
    const format = file.name.split(".").pop()?.toLowerCase();
    if (
      !file.size ||
      file.size > 5 * 1024 * 1024 ||
      !["pdf", "docx"].includes(format ?? "")
    ) {
      setError("Hãy chọn CV dạng PDF hoặc DOCX tối đa 5 MB.");
      return;
    }
    setSelectedCvId("");
    setUploadedFile(file);
  }

  function handleDrop(e: DragEvent<HTMLLabelElement>) {
    e.preventDefault();
    setDragging(false);
    if (busy || !ready) return;
    const file = e.dataTransfer.files?.[0] ?? null;
    if (file) handleFileSelected(file);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!ready) return;
    const form = event.currentTarget;
    const trimmedJd = jdText.trim();
    if (!trimmedJd) {
      setError("Vui lòng nhập hoặc chọn mô tả công việc (JD).");
      return;
    }
    setError("");

    if (selectedCv) {
      setBusy(true);
      try {
        const profile = await api<Profile>("profiles", "POST", {
          jd: trimmedJd,
          role,
          target_level: level,
          cv_id: selectedCv.cv_id,
        });
        onProfile(profile);
        form.reset();
        setRole("");
        setLevel("");
        setJdText("");
        setSelectedJobId("");
        setSelectedCvId("");
        setUploadedFile(null);
      } catch (err) {
        setError(message(err));
      } finally {
        setBusy(false);
      }
      return;
    }

    const inputFile =
      uploadedFile ?? ((new FormData(form).get("cv") as File | null) ?? null);
    const format = inputFile?.name.split(".").pop()?.toLowerCase();
    if (
      !inputFile ||
      !inputFile.size ||
      inputFile.size > 5 * 1024 * 1024 ||
      !["pdf", "docx"].includes(format ?? "")
    ) {
      setError("Hãy chọn CV dạng PDF hoặc DOCX tối đa 5 MB.");
      return;
    }
    setBusy(true);
    try {
      const profile = await api<Profile>("profiles", "POST", {
        jd: trimmedJd,
        role,
        target_level: level,
        format,
        cv: await encodeFileBase64(inputFile),
      });
      onProfile(profile);
      form.reset();
      setRole("");
      setLevel("");
      setJdText("");
      setSelectedJobId("");
      setUploadedFile(null);
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <form onSubmit={submit} className="stack">
        <fieldset disabled={busy} className="panel stack">
          <div className="vault-card-head">
            <span className="vault-icon-badge jd" aria-hidden>
              <BriefcaseBusiness size={18} />
            </span>
            <div>
              <h2>Mục tiêu vị trí & Cấp bậc</h2>
              <p className="muted text-xs mt-0.5">
                {roles[role]?.description ??
                  "Chọn vị trí và cấp độ (hoặc chọn nhanh JD đã lưu bên dưới) để bắt đầu phân tích."}
              </p>
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <label>
              Vị trí
              <select
                name="role"
                required
                value={role}
                onChange={(e) => setRole(e.target.value)}
              >
                <option value="">Chọn vị trí</option>
                {Object.keys(roles).map((key) => (
                  <option key={key} value={key}>
                    {key === "backend" ? "Backend" : "Frontend"}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Cấp độ
              <select
                name="target_level"
                required
                value={level}
                onChange={(e) => setLevel(e.target.value)}
              >
                <option value="">Chọn cấp độ</option>
                <option value="intern">Intern</option>
                <option value="junior">Junior</option>
              </select>
            </label>
          </div>

          {roles[role]?.keywords.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {roles[role].keywords.map((kw) => (
                <span key={kw} className="qp-mini-tag">
                  {kw}
                </span>
              ))}
            </div>
          )}
        </fieldset>

        <div className="grid gap-5 lg:grid-cols-[1.35fr_1fr] items-stretch">
          <section className="panel flex flex-col gap-4">
            <div className="flex items-start justify-between gap-3">
              <div className="vault-card-head flex-1">
                <span className="vault-icon-badge jd" aria-hidden>
                  <FileText size={18} />
                </span>
                <div className="min-w-0">
                  <label htmlFor="jd" className="!gap-0 text-base font-semibold">
                    Mô tả công việc (JD)
                  </label>
                  <p className="muted text-xs mt-0.5">
                    Chọn JD từ kho đã lưu hoặc dán trực tiếp nội dung công việc.
                  </p>
                </div>
              </div>
              {selectedJob && (
                <button
                  type="button"
                  className="secondary vault-btn-sm shrink-0"
                  onClick={() =>
                    setPreviewTarget({ kind: "job", job: selectedJob })
                  }
                >
                  <Eye size={13} />
                  Xem JD
                </button>
              )}
            </div>

            {savedJobs.length > 0 && (
              <div className="vault-picker-bar">
                <FolderOpen
                  size={15}
                  className="text-indigo-600 shrink-0"
                  aria-hidden
                />
                <select
                  aria-label="Chọn nhanh JD từ Kho đã lưu"
                  disabled={busy}
                  value={selectedJobId}
                  onChange={(e) => handlePickSavedJob(e.target.value)}
                >
                  <option value="">
                    Chọn nhanh từ Kho JD ({savedJobs.length})…
                  </option>
                  {savedJobs.map((job) => (
                    <option key={job.job_id} value={job.job_id}>
                      {job.title}
                      {job.company ? ` · ${job.company}` : ""} (
                      {roleLabel(job.role)} / {roleLabel(job.target_level)})
                    </option>
                  ))}
                </select>
              </div>
            )}

            <fieldset
              disabled={busy || !ready}
              className="flex flex-col flex-1 min-w-0"
            >
              <textarea
                className="vault-textarea flex-1 min-h-64"
                id="jd"
                name="jd"
                required
                maxLength={20000}
                value={jdText}
                onChange={(e) => setJdText(e.target.value)}
                placeholder="Dán mô tả công việc, kỹ năng yêu cầu và kinh nghiệm mong đợi…"
              />
            </fieldset>
          </section>

          <section className="panel flex flex-col gap-4">
            <div className="flex items-start justify-between gap-3">
              <div className="vault-card-head flex-1">
                <span className="vault-icon-badge pdf" aria-hidden>
                  <Upload size={18} />
                </span>
                <div className="min-w-0">
                  <label htmlFor="cv" className="!gap-0 text-base font-semibold">
                    {label}
                  </label>
                  <p className="muted text-xs mt-0.5">
                    Chọn CV PDF đã lưu trong kho hoặc tải lên tệp mới.
                  </p>
                </div>
              </div>
              {selectedCv && (
                <button
                  type="button"
                  className="secondary vault-btn-sm shrink-0"
                  onClick={() =>
                    setPreviewTarget({ kind: "cv", cv: selectedCv })
                  }
                >
                  <Eye size={13} />
                  Xem PDF
                </button>
              )}
            </div>

            {selectableCvs.length > 0 && (
              <div className="vault-picker-bar">
                <FolderOpen
                  size={15}
                  className="text-indigo-600 shrink-0"
                  aria-hidden
                />
                <select
                  aria-label="Chọn nhanh CV từ Kho đã lưu"
                  disabled={busy}
                  value={selectedCvId}
                  onChange={(e) => handlePickSavedCv(e.target.value)}
                >
                  <option value="">
                    Chọn nhanh từ Kho CV ({selectableCvs.length})…
                  </option>
                  {selectableCvs.map((cv) => (
                    <option key={cv.cv_id} value={cv.cv_id}>
                      {cv.title} ({cv.format.toUpperCase()} ·{" "}
                      {formatFileSize(cv.size_bytes)})
                    </option>
                  ))}
                </select>
              </div>
            )}

            <fieldset
              disabled={busy || !ready}
              className="flex flex-col flex-1 gap-4 min-w-0"
            >
              {selectedCv ? (
                <div className="vault-selected-chip">
                  <span className="vault-format-badge pdf">
                    {selectedCv.format.toUpperCase()}
                  </span>
                  <div className="min-w-0 flex-1">
                    <strong className="block truncate text-sm">
                      {selectedCv.title}
                    </strong>
                    <span className="muted text-xs block truncate">
                      {selectedCv.filename ?? "CV đã lưu"} ·{" "}
                      {formatFileSize(selectedCv.size_bytes)}
                    </span>
                  </div>
                  <button
                    type="button"
                    className="icon"
                    aria-label="Bỏ chọn CV đã lưu"
                    onClick={() => setSelectedCvId("")}
                  >
                    <X size={16} />
                  </button>
                </div>
              ) : (
                <label
                  htmlFor="cv"
                  className={`vault-dropzone ${dragging ? "dragging" : ""} ${!ready ? "disabled" : ""}`}
                  onDragOver={(e) => {
                    e.preventDefault();
                    if (!busy && ready) setDragging(true);
                  }}
                  onDragLeave={() => setDragging(false)}
                  onDrop={handleDrop}
                >
                  <input
                    ref={fileInputRef}
                    type="file"
                    className="vault-file-input"
                    id="cv"
                    name="cv"
                    required={!selectedCv}
                    accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                    onChange={(e) =>
                      handleFileSelected(e.target.files?.[0] ?? null)
                    }
                  />
                  {uploadedFile ? (
                    <div className="vault-dropzone-picked">
                      <span className="vault-format-badge pdf">
                        {uploadedFile.name.split(".").pop()?.toUpperCase()}
                      </span>
                      <div className="min-w-0 text-left flex-1">
                        <strong className="block truncate text-sm">
                          {uploadedFile.name}
                        </strong>
                        <span className="muted text-xs">
                          {formatFileSize(uploadedFile.size)} · Nhấn để đổi tệp
                        </span>
                      </div>
                    </div>
                  ) : (
                    <>
                      <span className="vault-dropzone-icon" aria-hidden>
                        <Upload size={20} />
                      </span>
                      <strong className="text-sm">
                        Kéo thả hoặc nhấn để chọn tệp CV
                      </strong>
                      <span className="muted text-xs">
                        PDF hoặc DOCX có văn bản · Tối đa 5 MB, 20 trang
                      </span>
                    </>
                  )}
                </label>
              )}

              <div className="vault-info-strip">
                <ShieldCheck
                  size={16}
                  className="text-indigo-600 shrink-0 mt-0.5"
                  aria-hidden
                />
                <span>
                  Hệ thống che thông tin cá nhân trong CV trước khi gửi qua
                  9Router. JD được gửi trực tiếp; không nhập bí mật hoặc dữ liệu
                  cá nhân vào JD.
                </span>
              </div>

              {error && <p role="alert">{error}</p>}

              <button
                type="submit"
                className="primary w-full mt-auto"
                disabled={busy || !ready}
              >
                <ScanSearch size={18} />
                {busy ? "Đang xử lý…" : "Phân tích hồ sơ"}
              </button>
            </fieldset>
          </section>
        </div>
      </form>

      <DocumentViewerModal
        target={previewTarget}
        onClose={() => setPreviewTarget(null)}
        showPracticeLink={false}
      />
    </>
  );
}
