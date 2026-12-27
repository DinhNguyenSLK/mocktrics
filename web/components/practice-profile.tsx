"use client";
import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type DragEvent,
  type FormEvent,
} from "react";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Ban,
  Check,
  CheckCircle2,
  Eye,
  EyeOff,
  FileText,
  FolderOpen,
  Info,
  Pencil,
  RotateCcw,
  Save,
  ScanSearch,
  ShieldCheck,
  Sparkles,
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
import { Modal } from "@/components/controls";
import {
  DocumentViewerModal,
  type DocumentPreviewTarget,
} from "@/components/document-viewer";
import type { Profile } from "@/app/(workspace)/profiles/results";

type RoleId = "backend" | "frontend";
type LevelId = "intern" | "junior";

export type TargetInference = {
  role: RoleId | null;
  detected_role_label: string;
  role_supported: boolean;
  role_reason: string;
  role_quote: string | null;
  level: LevelId | null;
  detected_level_label: string | null;
  level_source: "explicit" | "experience" | "responsibility" | "insufficient";
  level_mismatch: boolean;
  level_reason: string;
  level_quote: string | null;
  injection_detected: boolean;
  available_roles: RoleId[];
};

export type PreparedProfile = {
  prepare_id: string | null;
  target: TargetInference;
  redacted_cv_text: string | null;
  redacted_fields: string[];
  cv_injection_detected: boolean;
  cv_char_count: number;
  cv_error: string | null;
};

type UpdatedPreparedCV = {
  prepare_id: string;
  redacted_cv_text: string;
  redacted_fields: string[];
  cv_injection_detected: boolean;
  cv_char_count: number;
};

const ROLE_TITLES: Record<RoleId, string> = {
  backend: "Backend Developer",
  frontend: "Frontend Developer",
};

const LEVEL_TITLES: Record<LevelId, string> = {
  intern: "Intern",
  junior: "Junior",
};

const PII_FIELD_LABELS: Record<string, string> = {
  full_name: "Họ tên",
  email: "Email",
  phone: "Số điện thoại",
  address: "Địa chỉ",
  age_or_dob: "Ngày sinh / Tuổi",
  date_of_birth: "Ngày sinh",
  identity_number: "CCCD / Hộ chiếu",
  social_url: "Liên kết cá nhân",
  secret: "Khóa bí mật",
  gender: "Giới tính",
  hometown: "Quê quán",
  marital_status: "Tình trạng hôn nhân",
  ethnicity: "Dân tộc",
  religion: "Tôn giáo",
  appearance: "Ngoại hình",
};

function piiFieldLabel(key: string): string {
  return PII_FIELD_LABELS[key] ?? key.replaceAll("_", " ");
}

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
  const [jdText, setJdText] = useState("");
  const [uploadedFile, setUploadedFile] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);

  const [fetchedLibrary, setFetchedLibrary] = useState<LibraryView>();
  const [selectedJobId, setSelectedJobId] = useState("");
  const [selectedCvId, setSelectedCvId] = useState("");
  const [previewTarget, setPreviewTarget] =
    useState<DocumentPreviewTarget | null>(null);

  const [prepared, setPrepared] = useState<PreparedProfile | null>(null);
  const [initialRedactedCv, setInitialRedactedCv] = useState("");
  const [draftRedactedCv, setDraftRedactedCv] = useState("");
  const [savingCv, setSavingCv] = useState(false);
  const [cvModalError, setCvModalError] = useState("");
  const [cvModalHint, setCvModalHint] = useState("");
  const [confirmedRole, setConfirmedRole] = useState<RoleId | "">("");
  const [confirmedLevel, setConfirmedLevel] = useState<LevelId | "">("");
  const [editingRole, setEditingRole] = useState(false);
  const [editingLevel, setEditingLevel] = useState(false);
  const [viewingRedactedCv, setViewingRedactedCv] = useState(false);

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const fileInputRef = useRef<HTMLInputElement>(null);
  const redactedTextareaRef = useRef<HTMLTextAreaElement>(null);
  const prefilledRef = useRef(false);

  const library = externalLibrary ?? fetchedLibrary;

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

  // Pre-fill when arriving from Vault ("Phỏng vấn thử")
  useEffect(() => {
    if (prefilledRef.current) return;
    if (!library) return;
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
      }
    }
    if (initialCvId) {
      const matchCv = selectableCvs.find((c) => c.cv_id === initialCvId);
      if (matchCv) setSelectedCvId(matchCv.cv_id);
    }
  }, [library, initialJobId, initialCvId, selectableCvs]);

  function handlePickSavedJob(jobId: string) {
    setSelectedJobId(jobId);
    setError("");
    if (!jobId) return;
    const found = savedJobs.find((item) => item.job_id === jobId);
    if (!found) return;
    setJdText(found.jd_text);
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
    if (busy) return;
    const file = e.dataTransfer.files?.[0] ?? null;
    if (file) handleFileSelected(file);
  }

  async function prepareStep(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const trimmedJd = jdText.trim();
    if (!trimmedJd) {
      setError("Vui lòng nhập hoặc chọn mô tả công việc (JD).");
      return;
    }

    let payload: Record<string, unknown>;
    if (selectedCv) {
      payload = {
        jd: trimmedJd,
        cv_id: selectedCv.cv_id,
      };
    } else {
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
      if (!uploadedFile) setUploadedFile(inputFile);
      payload = {
        jd: trimmedJd,
        format,
        cv: await encodeFileBase64(inputFile),
      };
    }

    setError("");
    setBusy(true);
    try {
      const result = await api<PreparedProfile>(
        "profiles/prepare",
        "POST",
        payload,
      );
      setPrepared(result);
      setInitialRedactedCv(result.redacted_cv_text ?? "");
      setDraftRedactedCv(result.redacted_cv_text ?? "");
      setCvModalError("");
      setCvModalHint("");
      setConfirmedRole(result.target.role ?? "");
      setConfirmedLevel(result.target.level ?? "");
      setEditingRole(false);
      setEditingLevel(!result.target.level);
      setViewingRedactedCv(false);
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  async function confirmAndAnalyze(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!prepared || !prepared.target.role_supported || !prepared.prepare_id) {
      return;
    }
    if (!confirmedRole) {
      setError("Vui lòng chọn vị trí hỗ trợ.");
      return;
    }
    if (!confirmedLevel) {
      setError("Vui lòng chọn cấp độ trước khi bắt đầu.");
      return;
    }

    setError("");
    setBusy(true);
    try {
      const profile = await api<Profile>("profiles", "POST", {
        prepare_id: prepared.prepare_id,
        role: confirmedRole,
        target_level: confirmedLevel,
      });
      onProfile(profile);
      setPrepared(null);
      setInitialRedactedCv("");
      setDraftRedactedCv("");
      setConfirmedRole("");
      setConfirmedLevel("");
      setEditingRole(false);
      setEditingLevel(false);
      setViewingRedactedCv(false);
      setJdText("");
      setSelectedJobId("");
      setSelectedCvId("");
      setUploadedFile(null);
      if (fileInputRef.current) fileInputRef.current.value = "";
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  function backToInput() {
    const staleId = prepared?.prepare_id;
    if (staleId) {
      void api(`profiles/prepare/${encodeURIComponent(staleId)}`, "DELETE").catch(
        () => {
          // Best-effort cleanup; TTL expires the temporary staging entry otherwise.
        },
      );
    }
    setPrepared(null);
    setInitialRedactedCv("");
    setDraftRedactedCv("");
    setCvModalError("");
    setCvModalHint("");
    setEditingRole(false);
    setEditingLevel(false);
    setViewingRedactedCv(false);
    setError("");
  }

  function openRedactedCvModal() {
    setDraftRedactedCv(prepared?.redacted_cv_text ?? "");
    setCvModalError("");
    setCvModalHint("");
    setViewingRedactedCv(true);
  }

  function maskSelectedText() {
    const el = redactedTextareaRef.current;
    if (!el) return;
    const start = el.selectionStart ?? 0;
    const end = el.selectionEnd ?? 0;
    if (end <= start) {
      setCvModalHint(
        "Hãy bôi đen đoạn văn bản cần ẩn trong ô bên dưới trước khi bấm.",
      );
      return;
    }
    const token = "[REDACTED]";
    const next =
      draftRedactedCv.slice(0, start) + token + draftRedactedCv.slice(end);
    setDraftRedactedCv(next);
    setCvModalError("");
    setCvModalHint("Đã thay đoạn bôi đen bằng [REDACTED]. Bấm Lưu thay đổi để áp dụng.");
    requestAnimationFrame(() => {
      el.focus();
      const caret = start + token.length;
      el.setSelectionRange(caret, caret);
    });
  }

  async function saveRedactedCvEdits() {
    if (!prepared?.prepare_id) return;
    if (!draftRedactedCv.trim()) {
      setCvModalError("Nội dung CV sau chỉnh sửa không được để trống.");
      return;
    }
    setSavingCv(true);
    setCvModalError("");
    setCvModalHint("");
    try {
      const updated = await api<UpdatedPreparedCV>(
        `profiles/prepare/${encodeURIComponent(prepared.prepare_id)}`,
        "PATCH",
        { redacted_cv: draftRedactedCv },
      );
      setPrepared((prev) =>
        prev
          ? {
              ...prev,
              redacted_cv_text: updated.redacted_cv_text,
              redacted_fields: updated.redacted_fields,
              cv_injection_detected: updated.cv_injection_detected,
              cv_char_count: updated.cv_char_count,
            }
          : prev,
      );
      setDraftRedactedCv(updated.redacted_cv_text);
      setViewingRedactedCv(false);
    } catch (err) {
      setCvModalError(message(err));
    } finally {
      setSavingCv(false);
    }
  }

  const cvDisplayName = selectedCv
    ? selectedCv.title
    : (uploadedFile?.name ?? "");

  if (prepared) {
    const inference = prepared.target;
    const allowedLabels = inference.available_roles
      .map((r) => ROLE_TITLES[r])
      .join(", ");
    const canEditRole = inference.available_roles.length > 1;
    const roleChanged = Boolean(
      confirmedRole && inference.role && confirmedRole !== inference.role,
    );
    const levelChanged = Boolean(
      confirmedLevel && inference.level && confirmedLevel !== inference.level,
    );
    const canStart = Boolean(
      inference.role_supported &&
        prepared.prepare_id &&
        confirmedRole &&
        confirmedLevel &&
        !busy,
    );
    const hasRedactedCv = Boolean(prepared.redacted_cv_text);
    const canEditRedactedCv = Boolean(
      hasRedactedCv && prepared.prepare_id && inference.role_supported,
    );
    const cvManuallyEdited = Boolean(
      canEditRedactedCv &&
        initialRedactedCv &&
        prepared.redacted_cv_text !== initialRedactedCv,
    );

    return (
      <>
        <form
          onSubmit={confirmAndAnalyze}
          className="panel stack confirm-target-card"
          aria-label="Xác nhận vị trí và cấp độ từ JD"
        >
          <ol className="pipeline-steps" aria-label="Tiến trình phân tích hồ sơ">
            <li className="done">
              <span className="pipeline-step-dot" aria-hidden>
                <Check size={12} />
              </span>
              <span>1. Đọc JD &amp; che PII CV</span>
            </li>
            <li className="active" aria-current="step">
              <span className="pipeline-step-dot" aria-hidden>
                2
              </span>
              <span>2. Xác nhận mục tiêu</span>
            </li>
            <li>
              <span className="pipeline-step-dot" aria-hidden>
                3
              </span>
              <span>3. Hồ sơ năng lực</span>
            </li>
          </ol>

          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="vault-card-head">
              <span
                className={`vault-icon-badge ${inference.role_supported ? "jd" : "blocked"}`}
                aria-hidden
              >
                {inference.role_supported ? (
                  <Sparkles size={18} />
                ) : (
                  <Ban size={18} />
                )}
              </span>
              <div>
                <h2>
                  {inference.role_supported
                    ? "Xác nhận vị trí & cấp độ"
                    : "JD không thuộc vị trí hỗ trợ"}
                </h2>
                <p className="muted text-xs mt-0.5">
                  {inference.role_supported
                    ? "Đã chạy song song nhận diện JD và che PII CV. Kiểm tra lại mục tiêu, xem bản CV đã che PII rồi bấm Bắt đầu."
                    : "Vui lòng kiểm tra lại JD trước khi tạo kịch bản phỏng vấn."}
                </p>
              </div>
            </div>

            <button
              type="button"
              className="secondary vault-btn-sm"
              disabled={busy}
              onClick={backToInput}
            >
              <ArrowLeft size={14} />
              Đổi CV / JD
            </button>
          </div>

          <div className="confirm-source-bar">
            <span className="pill">
              <FileText size={12} aria-hidden />
              CV: {cvDisplayName}
            </span>
            <span className="pill">
              JD:{" "}
              {selectedJob
                ? selectedJob.title
                : `${jdText.trim().length.toLocaleString("vi-VN")} ký tự`}
            </span>
          </div>

          {/* Redacted CV preview bar */}
          {hasRedactedCv ? (
            <div className="confirm-redact-bar">
              <div className="flex items-start gap-2.5 min-w-0">
                <ShieldCheck
                  size={18}
                  className="text-emerald-600 shrink-0 mt-0.5"
                  aria-hidden
                />
                <div className="min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <strong className="block text-sm text-slate-900">
                      CV đã trích xuất và che thông tin cá nhân (PII)
                    </strong>
                    {cvManuallyEdited && (
                      <span className="tag !py-0.5 !px-2 text-[11px]">
                        Đã chỉnh sửa thủ công
                      </span>
                    )}
                  </div>
                  <span className="muted text-xs block mt-0.5">
                    {prepared.redacted_fields.length > 0
                      ? `Đã che ${prepared.redacted_fields.length} loại PII: ${prepared.redacted_fields.map(piiFieldLabel).join(", ")}.`
                      : "Không phát hiện thông tin cá nhân cần che thêm."}
                  </span>
                </div>
              </div>
              <button
                type="button"
                className="secondary vault-btn-sm shrink-0"
                disabled={busy}
                onClick={openRedactedCvModal}
              >
                {canEditRedactedCv ? <Pencil size={14} /> : <Eye size={14} />}
                {canEditRedactedCv
                  ? "Xem / Sửa CV sau che PII"
                  : "Xem CV sau khi che PII"}
              </button>
            </div>
          ) : (
            prepared.cv_error && (
              <div
                className="rounded-xl border border-amber-200 bg-amber-50 p-3.5 text-xs text-amber-950 flex items-start gap-2"
                role="status"
              >
                <AlertTriangle size={15} className="shrink-0 mt-0.5" />
                <span>Lưu ý tệp CV: {prepared.cv_error}</span>
              </div>
            )
          )}

          {(inference.injection_detected || prepared.cv_injection_detected) && (
            <div
              className="rounded-xl border border-amber-200 bg-amber-50 p-3.5 text-sm text-amber-950 flex items-start gap-2.5"
              role="status"
            >
              <AlertTriangle size={16} className="shrink-0 mt-0.5" />
              <span>
                Đã phát hiện và loại bỏ nội dung ẩn hoặc dấu hiệu chèn chỉ dẫn
                trong{" "}
                {inference.injection_detected && prepared.cv_injection_detected
                  ? "JD và CV"
                  : prepared.cv_injection_detected
                    ? "CV"
                    : "JD"}
                .
              </span>
            </div>
          )}

          {!inference.role_supported ? (
            <div className="confirm-blocked-box" role="alert">
              <div className="flex items-start gap-3">
                <Ban size={20} className="text-red-600 shrink-0 mt-0.5" />
                <div className="stack !gap-2 min-w-0">
                  <strong className="text-red-900">
                    Không thể tiếp tục với JD này
                  </strong>
                  <p className="text-sm text-red-900">
                    <strong>Vị trí nhận diện:</strong>{" "}
                    {inference.detected_role_label}
                  </p>
                  <p className="text-sm text-red-800">
                    <strong>Căn cứ:</strong> {inference.role_reason}
                  </p>
                  {inference.role_quote && (
                    <blockquote className="text-xs text-red-900/90 !my-0">
                      “{inference.role_quote}”
                    </blockquote>
                  )}
                  <p className="text-xs text-red-800/90">
                    Hệ thống hiện chỉ hỗ trợ phân tích và phỏng vấn cho:{" "}
                    <strong>
                      {allowedLabels || "chưa có vị trí nào được mở"}
                    </strong>
                    . Hãy quay lại và nhập JD thuộc vị trí hỗ trợ.
                  </p>
                </div>
              </div>
            </div>
          ) : (
            <>
              <div className="confirm-fields-box">
                {/* Row 1: Vị trí */}
                <div className="confirm-row">
                  <span className="confirm-label">Vị trí</span>
                  <div className="confirm-value-wrap">
                    {editingRole ? (
                      <div className="flex items-center gap-2 flex-wrap">
                        <select
                          name="role"
                          aria-label="Vị trí"
                          className="!w-auto min-w-[210px]"
                          disabled={busy}
                          value={confirmedRole}
                          onChange={(e) => {
                            setConfirmedRole(e.target.value as RoleId);
                            setError("");
                          }}
                        >
                          {inference.available_roles.map((r) => (
                            <option key={r} value={r}>
                              {ROLE_TITLES[r]}
                            </option>
                          ))}
                        </select>
                        <button
                          type="button"
                          className="secondary vault-btn-sm"
                          onClick={() => setEditingRole(false)}
                        >
                          Xong
                        </button>
                      </div>
                    ) : (
                      <div className="flex items-center gap-2.5 flex-wrap">
                        <strong className="text-base text-slate-900">
                          {confirmedRole
                            ? ROLE_TITLES[confirmedRole]
                            : inference.detected_role_label}
                        </strong>
                        {roleChanged && (
                          <span className="tag !py-0.5 !px-2 text-[11px]">
                            Đã chỉnh sửa
                          </span>
                        )}
                        {canEditRole && (
                          <button
                            type="button"
                            className="confirm-edit-btn"
                            aria-label="Sửa vị trí"
                            disabled={busy}
                            onClick={() => setEditingRole(true)}
                          >
                            <Pencil size={12} aria-hidden />
                            Sửa
                          </button>
                        )}
                      </div>
                    )}
                  </div>
                </div>

                {/* Row 2: Level */}
                <div className="confirm-row">
                  <span className="confirm-label">Level</span>
                  <div className="confirm-value-wrap">
                    {confirmedLevel && !editingLevel ? (
                      <div className="flex items-center gap-2.5 flex-wrap">
                        <strong className="text-base text-slate-900">
                          {LEVEL_TITLES[confirmedLevel]}
                        </strong>
                        {levelChanged && (
                          <span className="tag !py-0.5 !px-2 text-[11px]">
                            Đã chỉnh sửa
                          </span>
                        )}
                        <button
                          type="button"
                          className="confirm-edit-btn"
                          aria-label="Sửa level"
                          disabled={busy}
                          onClick={() => setEditingLevel(true)}
                        >
                          <Pencil size={12} aria-hidden />
                          Sửa
                        </button>
                      </div>
                    ) : (
                      <div className="flex items-center gap-2 flex-wrap">
                        <select
                          name="target_level"
                          aria-label="Level"
                          required
                          className="!w-auto min-w-[210px]"
                          disabled={busy}
                          value={confirmedLevel}
                          onChange={(e) => {
                            setConfirmedLevel(e.target.value as LevelId | "");
                            setError("");
                          }}
                        >
                          <option value="">Chọn cấp độ (Intern / Junior)</option>
                          <option value="intern">Intern</option>
                          <option value="junior">Junior</option>
                        </select>
                        {confirmedLevel && (
                          <button
                            type="button"
                            className="secondary vault-btn-sm"
                            onClick={() => setEditingLevel(false)}
                          >
                            Xong
                          </button>
                        )}
                      </div>
                    )}
                  </div>
                </div>

                {/* Row 3: Căn cứ */}
                <div className="confirm-row">
                  <span className="confirm-label">Căn cứ</span>
                  <div className="confirm-value-wrap stack !gap-1.5">
                    <p className="text-sm text-slate-800 !m-0">
                      {inference.level_reason}
                    </p>
                    {inference.level_quote && (
                      <span className="text-xs text-slate-500">
                        Trích JD: “{inference.level_quote}”
                      </span>
                    )}
                    <span className="text-xs text-slate-500">
                      Vị trí: {inference.role_reason}
                    </span>
                  </div>
                </div>
              </div>

              {inference.level_mismatch && (
                <div className="confirm-warn-box" role="status">
                  <AlertTriangle size={18} className="shrink-0 mt-0.5" />
                  <div>
                    <strong>
                      Thông báo lệch level (
                      {inference.detected_level_label ?? "vượt khung"})
                    </strong>
                    <p className="text-xs mt-1 !m-0">
                      JD này yêu cầu mức{" "}
                      <strong>{inference.detected_level_label}</strong>, hiện hệ
                      thống hỗ trợ khung đánh giá <strong>Intern</strong> và{" "}
                      <strong>Junior</strong>. Bạn vẫn có thể chọn cấp độ phù
                      hợp ở mục Level phía trên để tạo kịch bản phỏng vấn.
                    </p>
                  </div>
                </div>
              )}

              {!inference.level_mismatch && !inference.level && (
                <div className="confirm-info-box" role="status">
                  <Info size={17} className="shrink-0 mt-0.5" />
                  <span>
                    JD chưa đủ căn cứ để tự suy ra cấp độ. Vui lòng chọn{" "}
                    <strong>Intern</strong> hoặc <strong>Junior</strong> ở mục
                    Level phía trên rồi bấm <strong>Bắt đầu</strong>.
                  </span>
                </div>
              )}

              {error && <p role="alert">{error}</p>}

              <div className="flex items-center justify-between gap-3 flex-wrap pt-1">
                <button
                  type="button"
                  className="secondary"
                  disabled={busy}
                  onClick={backToInput}
                >
                  <ArrowLeft size={15} />
                  Quay lại
                </button>
                <button type="submit" className="primary" disabled={!canStart}>
                  <CheckCircle2 size={16} />
                  {busy ? "Đang phân tích song song CV & JD…" : "Bắt đầu"}
                  <ArrowRight size={15} />
                </button>
              </div>
            </>
          )}
        </form>

        {viewingRedactedCv && prepared.redacted_cv_text && (
          <Modal
            title={
              canEditRedactedCv
                ? "Xem & chỉnh sửa CV sau khi che PII"
                : "CV sau khi che thông tin cá nhân (PII)"
            }
            close={() => {
              if (!savingCv) setViewingRedactedCv(false);
            }}
          >
            <div className="stack">
              <div className="flex flex-wrap items-center gap-1.5">
                {prepared.redacted_fields.length > 0 ? (
                  prepared.redacted_fields.map((field) => (
                    <span key={field} className="tag !py-0.5 !px-2 text-xs">
                      Đã che: {piiFieldLabel(field)}
                    </span>
                  ))
                ) : (
                  <span className="pill text-xs">
                    Không phát hiện PII cần thay thế
                  </span>
                )}
              </div>

              {prepared.cv_injection_detected && (
                <div
                  className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-950"
                  role="status"
                >
                  Nội dung ẩn hoặc dòng văn bản có dấu hiệu chèn chỉ dẫn đã được
                  loại bỏ khỏi bản CV bên dưới.
                </div>
              )}

              {canEditRedactedCv ? (
                <>
                  <p className="muted text-xs !m-0">
                    Bạn có thể xóa hoặc bôi đen thông tin muốn ẩn thêm (tên công
                    ty, dự án, thông tin cá nhân còn sót…) rồi bấm{" "}
                    <strong>Lưu thay đổi</strong> trước khi gửi AI phân tích.
                  </p>

                  <div className="redacted-cv-toolbar">
                    <button
                      type="button"
                      className="secondary vault-btn-sm"
                      disabled={savingCv}
                      onClick={maskSelectedText}
                    >
                      <EyeOff size={14} />
                      Che đoạn đã chọn
                    </button>
                    <button
                      type="button"
                      className="secondary vault-btn-sm"
                      disabled={
                        savingCv || draftRedactedCv === initialRedactedCv
                      }
                      onClick={() => {
                        setDraftRedactedCv(initialRedactedCv);
                        setCvModalError("");
                        setCvModalHint(
                          "Đã khôi phục bản gốc sau redact. Bấm Lưu thay đổi nếu muốn áp dụng.",
                        );
                      }}
                    >
                      <RotateCcw size={14} />
                      Khôi phục bản gốc
                    </button>
                    <span className="muted text-xs ml-auto">
                      {draftRedactedCv.length.toLocaleString("vi-VN")} / 50.000
                      ký tự
                    </span>
                  </div>

                  <textarea
                    ref={redactedTextareaRef}
                    aria-label="Nội dung CV sau khi che PII"
                    className="vault-textarea redacted-cv-editor"
                    rows={14}
                    maxLength={50000}
                    disabled={savingCv}
                    value={draftRedactedCv}
                    onChange={(e) => {
                      setDraftRedactedCv(e.target.value);
                      setCvModalError("");
                      setCvModalHint("");
                    }}
                  />

                  {cvModalHint && (
                    <p className="muted text-xs !m-0" role="status">
                      {cvModalHint}
                    </p>
                  )}
                  {cvModalError && <p role="alert">{cvModalError}</p>}

                  <div className="flex items-center justify-between gap-3 flex-wrap">
                    <span className="muted text-xs">
                      Bản CV sau khi lưu sẽ được dùng trực tiếp cho bước phân
                      tích năng lực.
                    </span>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        className="secondary vault-btn-sm"
                        disabled={savingCv}
                        onClick={() => setViewingRedactedCv(false)}
                      >
                        Đóng
                      </button>
                      <button
                        type="button"
                        className="primary vault-btn-sm"
                        disabled={
                          savingCv ||
                          !draftRedactedCv.trim() ||
                          draftRedactedCv === prepared.redacted_cv_text
                        }
                        onClick={saveRedactedCvEdits}
                      >
                        <Save size={14} />
                        {savingCv ? "Đang lưu…" : "Lưu thay đổi"}
                      </button>
                    </div>
                  </div>
                </>
              ) : (
                <>
                  <div
                    className="vault-text-sheet redacted-cv-sheet"
                    tabIndex={0}
                    aria-label="Nội dung CV sau khi che PII"
                  >
                    {prepared.redacted_cv_text}
                  </div>

                  <div className="flex items-center justify-between gap-3 flex-wrap">
                    <span className="muted text-xs">
                      Đây là toàn bộ nội dung CV sau khi trích xuất và che PII (
                      {prepared.cv_char_count.toLocaleString("vi-VN")} ký tự).
                    </span>
                    <button
                      type="button"
                      className="secondary vault-btn-sm"
                      onClick={() => setViewingRedactedCv(false)}
                    >
                      Đóng
                    </button>
                  </div>
                </>
              )}
            </div>
          </Modal>
        )}
      </>
    );
  }

  return (
    <>
      <form onSubmit={prepareStep} className="stack">
        <div className="grid gap-5 lg:grid-cols-[1.35fr_1fr] items-stretch">
          <section className="panel flex flex-col gap-4">
            <div className="flex items-start justify-between gap-3">
              <div className="vault-card-head flex-1">
                <span className="vault-icon-badge jd" aria-hidden>
                  <FileText size={18} />
                </span>
                <div className="min-w-0">
                  <label
                    htmlFor="jd"
                    className="!gap-0 text-base font-semibold"
                  >
                    Mô tả công việc (JD)
                  </label>
                  <p className="muted text-xs mt-0.5">
                    Chọn JD từ kho hoặc dán trực tiếp — hệ thống sẽ tự nhận diện
                    vị trí và cấp độ từ JD để bạn xác nhận.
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

            <fieldset disabled={busy} className="flex flex-col flex-1 min-w-0">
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
                  <label
                    htmlFor="cv"
                    className="!gap-0 text-base font-semibold"
                  >
                    {label}
                  </label>
                  <p className="muted text-xs mt-0.5">
                    Chọn CV PDF đã lưu trong kho hoặc tải lên tệp mới — CV sẽ
                    được trích xuất và che PII song song với bước đọc JD.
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
              disabled={busy}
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
                  className={`vault-dropzone ${dragging ? "dragging" : ""}`}
                  onDragOver={(e) => {
                    e.preventDefault();
                    if (!busy) setDragging(true);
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
                    required={!selectedCv && !uploadedFile}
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
                  Bước 1 chạy song song nhận diện JD và che thông tin cá nhân CV
                  cục bộ. Bạn có thể kiểm tra bản CV đã che PII trước khi gửi
                  sang AI phân tích năng lực.
                </span>
              </div>

              {error && <p role="alert">{error}</p>}

              <button
                type="submit"
                className="primary w-full mt-auto"
                disabled={busy}
              >
                <ScanSearch size={18} />
                {busy ? "Đang đọc JD & che PII CV…" : "Tiếp tục xác nhận"}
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
