import { useEffect, useMemo, useState, type FormEvent } from "react";
import { useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  ArrowRight,
  Brain,
  BriefcaseBusiness,
  Check,
  Clock,
  CodeXml,
  FileSearch,
  History,
  Layers,
  Lock,
  Sparkles,
} from "lucide-react";
import Link from "next/link";
import { api, difficulties, message } from "@/lib/api";
import { useWorkspace } from "@/lib/workspace";
import { ProfileForm } from "@/components/practice-profile";
import { Results, type Profile } from "../profiles/results";
import type {
  CandidateMemory,
  Difficulty,
  InterviewRound,
  MemoryView,
  PracticePreview,
  Session,
} from "./types";

const DURATION_PRESETS = [15, 30, 45, 60];
const ROUND_OPTIONS: {
  id: InterviewRound;
  title: string;
  desc: string;
}[] = [
  {
    id: "full_loop",
    title: "Full Loop",
    desc: "Đầy đủ Hành vi + Kỹ thuật + Live Coding",
  },
  {
    id: "hr_behavioral",
    title: "HR / Behavioral",
    desc: "Tình huống & hành vi theo khung STAR",
  },
  {
    id: "technical_qa",
    title: "Technical Q&A",
    desc: "Hỏi đáp chuyên sâu kỹ thuật & hệ thống",
  },
  {
    id: "live_coding",
    title: "Live Coding",
    desc: "Tập trung giải thuật & lập trình trực tiếp",
  },
];
const DIFFICULTY_FALLBACK_MIN: Record<Difficulty, number> = {
  easy: 5,
  medium: 10,
  hard: 15,
};

function PlanPreviewCard({
  preview,
  loading,
  error,
  selectedCount,
  competencies,
}: {
  preview?: PracticePreview;
  loading: boolean;
  error: string;
  selectedCount: number;
  competencies: Record<string, string>;
}) {
  const name = (id: string) =>
    competencies[id] ?? id.split(".").pop()?.replaceAll("_", " ") ?? id;

  return (
    <section
      className="setup-preview-card"
      aria-label="Xem trước kế hoạch phỏng vấn"
    >
      <div className="setup-preview-head">
        <div>
          <span className="setup-preview-kicker">
            <Sparkles size={13} aria-hidden />
            Kế hoạch dự kiến
          </span>
          <h2>Phân bổ năng lực & thời gian</h2>
        </div>
        {loading && (
          <span className="setup-preview-sync" role="status">
            Đang tính…
          </span>
        )}
      </div>

      {selectedCount === 0 ? (
        <div className="setup-preview-empty">
          Hãy chọn ít nhất <strong>1 năng lực</strong> ở bên trái để xem số câu
          hỏi và thời gian phân bổ tương ứng.
        </div>
      ) : error ? (
        <p role="alert">{error}</p>
      ) : !preview ? (
        <div className="setup-preview-empty">
          Đang tải kế hoạch phỏng vấn…
        </div>
      ) : (
        <>
          {preview.memory_applied && (
            <div className="setup-memory-banner">
              <Brain size={15} className="shrink-0 mt-0.5" />
              <span>
                <strong>Đang dùng bộ nhớ dài hạn:</strong> tự động ưu tiên ≥ 60%
                câu hỏi vào các năng lực yếu đã ghi nhận.
              </span>
            </div>
          )}

          <div className="setup-kpi-grid">
            <div className="setup-kpi">
              <span>Tổng thời lượng</span>
              <strong>{preview.total_duration_min} phút</strong>
            </div>
            <div className="setup-kpi">
              <span>Câu hỏi vấn đáp</span>
              <strong>{preview.total_questions} câu</strong>
            </div>
            <div className="setup-kpi">
              <span>Chủ đề sẽ hỏi</span>
              <strong>
                {preview.sections.length} năng lực
                {preview.coding.enabled ? " + code" : ""}
              </strong>
            </div>
          </div>

          {preview.total_duration_min > 0 && (
            <div className="setup-split-wrap">
              <div className="setup-split-bar" aria-hidden>
                <div
                  className="setup-split-oral"
                  style={{
                    width: `${Math.round((preview.oral_duration_min / preview.total_duration_min) * 100)}%`,
                  }}
                />
                {preview.coding.enabled && (
                  <div
                    className="setup-split-code"
                    style={{
                      width: `${Math.round((preview.coding.allocated_minutes / preview.total_duration_min) * 100)}%`,
                    }}
                  />
                )}
              </div>
              <div className="setup-split-legend">
                <span>
                  <i className="oral" />
                  Hỏi đáp: {preview.oral_duration_min} phút
                </span>
                {preview.coding.enabled && (
                  <span>
                    <i className="code" />
                    Bài lập trình: {preview.coding.allocated_minutes} phút
                  </span>
                )}
              </div>
            </div>
          )}

          <div className="setup-plan-list">
            {preview.sections.map((section, idx) => {
              const pct =
                preview.total_duration_min > 0
                  ? Math.max(
                      6,
                      Math.round(
                        (section.time_budget_min / preview.total_duration_min) *
                          100,
                      ),
                    )
                  : 0;
              return (
                <div key={section.competency_id} className="setup-plan-row">
                  <div className="setup-plan-top">
                    <div className="flex items-center gap-2 min-w-0">
                      <span className="setup-plan-index">
                        {String(idx + 1).padStart(2, "0")}
                      </span>
                      <span className="setup-plan-name">{section.name}</span>
                      {section.gap_to_probe && (
                        <span className="setup-gap-tag">Cần đào sâu</span>
                      )}
                    </div>
                    <div className="setup-plan-stats">
                      <span>{section.question_count} câu</span>
                      <span>·</span>
                      <strong>{section.time_budget_min} phút</strong>
                    </div>
                  </div>
                  <div className="setup-row-bar" aria-hidden>
                    <div style={{ width: `${pct}%` }} />
                  </div>
                </div>
              );
            })}

            {preview.coding.enabled && (
              <div className="setup-plan-row coding">
                <div className="setup-plan-top">
                  <div className="flex items-center gap-2 min-w-0">
                    <span className="setup-plan-index code">
                      <CodeXml size={13} />
                    </span>
                    <span className="setup-plan-name">
                      Bài lập trình · Mức{" "}
                      {difficulties[preview.coding.difficulty]}
                    </span>
                  </div>
                  <div className="setup-plan-stats">
                    <span>1 bài</span>
                    <span>·</span>
                    <strong>{preview.coding.allocated_minutes} phút</strong>
                  </div>
                </div>
                <p className="setup-plan-note">
                  <Lock size={12} aria-hidden />
                  Đề bài được giữ bí mật cho đến khi vào phòng phỏng vấn.
                </p>
              </div>
            )}
          </div>

          {preview.uncovered_competencies.length > 0 && (
            <div className="setup-warn-box">
              <AlertTriangle size={16} className="shrink-0 mt-0.5" />
              <div>
                <strong>
                  Chưa đủ thời gian cho {preview.uncovered_competencies.length}{" "}
                  năng lực:
                </strong>
                <p>
                  {preview.uncovered_competencies.map(name).join(", ")}. Hãy
                  tăng thời lượng hoặc chọn ít năng lực hơn để luyện sâu từng
                  phần.
                </p>
              </div>
            </div>
          )}

          {preview.warnings.length > 0 && (
            <ul className="setup-warnings">
              {preview.warnings
                .filter((w) => !w.includes("Không đủ thời gian hoặc câu hỏi riêng"))
                .map((warning) => (
                  <li key={warning}>{warning}</li>
                ))}
            </ul>
          )}

          <p className="setup-preview-foot">
            Khi vào phòng, bạn có thể <strong>chọn luyện tự do từng năng lực</strong>{" "}
            hoặc chuyển sang bài lập trình bất cứ lúc nào thay vì bắt buộc theo
            thứ tự.
          </p>
        </>
      )}
    </section>
  );
}

function Configurator({
  profile,
  onStart,
}: {
  profile?: Profile;
  onStart: (session: Session) => void;
}) {
  const {
    catalog: { competencies },
  } = useWorkspace();
  const searchParams = useSearchParams();
  const initialComp = searchParams.get("competency");
  const paramRole = searchParams.get("role");
  const paramLevel = searchParams.get("level");
  const initialRole: "backend" | "frontend" =
    profile?.role === "frontend"
      ? "frontend"
      : paramRole === "frontend" || initialComp?.startsWith("frontend.")
        ? "frontend"
        : "backend";
  const [role, setRole] = useState<"backend" | "frontend">(initialRole);
  const [level, setLevel] = useState<"intern" | "junior">(
    profile?.target_level === "junior" || paramLevel === "junior"
      ? "junior"
      : "intern",
  );
  const [round, setRound] = useState<InterviewRound>("full_loop");
  const [durationInput, setDurationInput] = useState("30");

  const activeRole = profile?.role ?? role;
  const roleCompetencies = useMemo(
    () =>
      Object.entries(competencies).filter(([id]) =>
        id.startsWith(activeRole + "."),
      ),
    [competencies, activeRole],
  );

  const defaultSelection = useMemo(() => {
    if (profile) {
      return profile.required_competencies.map((item) => item.competency_id);
    }
    if (
      initialComp &&
      initialComp.startsWith(activeRole + ".") &&
      competencies[initialComp]
    ) {
      return [initialComp];
    }
    return roleCompetencies.map(([id]) => id);
  }, [profile, roleCompetencies, initialComp, activeRole, competencies]);

  const [selectedIds, setSelectedIds] = useState<string[]>(defaultSelection);
  const [memory, setMemory] = useState<CandidateMemory | null>(null);
  const [customSelection, setCustomSelection] = useState(
    Boolean(initialComp && competencies[initialComp]),
  );

  useEffect(() => {
    setSelectedIds(defaultSelection);
    setCustomSelection(
      Boolean(
        initialComp &&
          initialComp.startsWith(activeRole + ".") &&
          competencies[initialComp],
      ),
    );
  }, [defaultSelection, initialComp, activeRole, competencies]);

  useEffect(() => {
    if (profile) return;
    let alive = true;
    fetch("/api/practice/memory", { cache: "no-store" })
      .then((res) => (res.ok ? (res.json() as Promise<MemoryView>) : null))
      .then((view) => {
        if (!alive || !view?.memory) return;
        setMemory(view.memory);
        if (!initialComp && view.memory.target_role !== role) {
          setRole(view.memory.target_role);
        }
      })
      .catch(() => {
        // Memory lookup is optional; setup still works normally if unavailable.
      });
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [profile]);

  const memoryWeakForRole = useMemo(() => {
    if (!memory || memory.target_role !== activeRole) return [];
    return memory.weak_competencies.filter((id) =>
      id.startsWith(activeRole + "."),
    );
  }, [memory, activeRole]);

  const memoryAutoActive =
    !profile && !customSelection && memoryWeakForRole.length > 0;

  const [codingEnabled, setCodingEnabled] = useState(false);
  const [codingDifficulty, setCodingDifficulty] = useState<Difficulty>("easy");
  const [codingMinutesInput, setCodingMinutesInput] = useState("5");
  const [customMinutes, setCustomMinutes] = useState(false);

  const [preview, setPreview] = useState<PracticePreview>();
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const duration = Math.max(1, Number(durationInput) || 0);
  const codingMinutes = Math.max(1, Number(codingMinutesInput) || 0);

  const gapSet = useMemo(
    () => new Set(profile?.gaps_to_probe ?? []),
    [profile],
  );
  const weightById = useMemo(
    () =>
      new Map(
        (profile?.required_competencies ?? []).map((item) => [
          item.competency_id,
          item.weight,
        ]),
      ),
    [profile],
  );

  function buildRequestPayload() {
    const validSelected = selectedIds.filter((id) =>
      id.startsWith(activeRole + "."),
    );
    if (profile) {
      return {
        profile,
        duration_min: duration,
        selected_competencies: validSelected,
      };
    }
    if (memoryAutoActive) {
      return {
        role,
        target_level: level,
        duration_min: duration,
      };
    }
    return {
      role,
      target_level: level,
      duration_min: duration,
      required_competencies: validSelected.map((competency_id) => ({
        competency_id,
        weight: 1,
      })),
    };
  }

  function buildCodingPayload() {
    return {
      enabled: codingEnabled,
      difficulty: codingDifficulty,
      minutes: codingEnabled && customMinutes ? codingMinutes : null,
    };
  }

  useEffect(() => {
    const validSelected = selectedIds.filter((id) =>
      id.startsWith(activeRole + "."),
    );
    if (!validSelected.length || !duration || duration < 1) {
      setPreview(undefined);
      setPreviewError("");
      return;
    }

    let alive = true;
    const timer = setTimeout(async () => {
      setPreviewLoading(true);
      setPreviewError("");
      try {
        const result = await api<PracticePreview>("practice/preview", "POST", {
          request: buildRequestPayload(),
          coding: buildCodingPayload(),
          interview_round: round,
        });
        if (!alive) return;
        setPreview(result);
        if (!customMinutes) {
          const opt = result.coding.options.find(
            (item) => item.difficulty === codingDifficulty,
          );
          if (opt) setCodingMinutesInput(String(opt.default_minutes));
        }
      } catch (err) {
        if (alive) setPreviewError(message(err));
      } finally {
        if (alive) setPreviewLoading(false);
      }
    }, 180);

    return () => {
      alive = false;
      clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    activeRole,
    level,
    duration,
    selectedIds,
    codingEnabled,
    codingDifficulty,
    codingMinutes,
    customMinutes,
    profile,
    memoryAutoActive,
    round,
  ]);

  function chooseRound(next: InterviewRound) {
    setRound(next);
    if (next === "hr_behavioral" || next === "technical_qa") {
      setCodingEnabled(false);
    } else if (next === "live_coding") {
      setCodingEnabled(true);
      const targetMins = Math.max(5, Math.min(20, Math.floor(duration * 0.65)));
      setCustomMinutes(true);
      setCodingMinutesInput(String(targetMins));
    } else if (next === "full_loop") {
      setCodingEnabled(true);
      setCustomMinutes(false);
    }
  }

  function toggleCompetency(id: string) {
    setCustomSelection(true);
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    );
  }

  function selectDifficulty(next: Difficulty) {
    setCodingDifficulty(next);
    setCustomMinutes(false);
    const opt = preview?.coding.options.find((item) => item.difficulty === next);
    setCodingMinutesInput(
      String(opt?.default_minutes ?? DIFFICULTY_FALLBACK_MIN[next]),
    );
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    if (!selectedIds.length) {
      setError("Vui lòng chọn ít nhất một năng lực để bắt đầu.");
      return;
    }
    setError("");
    setBusy(true);
    try {
      const session = await api<Session>("practice/start", "POST", {
        consent: form.has("consent"),
        request: buildRequestPayload(),
        coding: buildCodingPayload(),
        interview_round: round,
      });
      onStart(session);
    } catch (err) {
      setError(message(err));
      setBusy(false);
    }
  }

  const codingOptions = preview?.coding.options ?? [
    { difficulty: "easy" as Difficulty, task_count: 1, default_minutes: 5 },
    { difficulty: "medium" as Difficulty, task_count: 0, default_minutes: 10 },
    { difficulty: "hard" as Difficulty, task_count: 0, default_minutes: 15 },
  ];

  const cannotStart =
    busy ||
    selectedIds.length === 0 ||
    (preview !== undefined && !preview.can_start && !previewLoading);

  return (
    <div className="setup-grid">
      <form className="panel" onSubmit={submit}>
        <fieldset className="stack min-w-0" disabled={busy}>
          <div>
            <h2>Thiết lập buổi luyện tập</h2>
            <p className="muted mt-1">
              Chọn vòng phỏng vấn, năng lực muốn tập trung, thời lượng và tùy
              chọn bài lập trình.
            </p>
          </div>

          <section aria-label="Chọn vòng phỏng vấn">
            <strong className="block text-sm mb-2">Vòng phỏng vấn</strong>
            <div className="setup-round-grid">
              {ROUND_OPTIONS.map((item) => {
                const active = round === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    aria-pressed={active}
                    className={
                      active ? "setup-round-btn active" : "setup-round-btn"
                    }
                    onClick={() => chooseRound(item.id)}
                  >
                    <strong>{item.title}</strong>
                    <span>{item.desc}</span>
                  </button>
                );
              })}
            </div>
          </section>

          {!profile && (
            <div className="grid sm:grid-cols-2 gap-4">
              <label>
                Vị trí
                <select
                  name="role"
                  required
                  value={role}
                  onChange={(e) =>
                    setRole(e.target.value as "backend" | "frontend")
                  }
                >
                  <option value="backend">Backend</option>
                  <option value="frontend">Frontend</option>
                </select>
              </label>
              <label>
                Cấp độ
                <select
                  name="target_level"
                  required
                  value={level}
                  onChange={(e) =>
                    setLevel(e.target.value as "intern" | "junior")
                  }
                >
                  <option value="intern">Intern</option>
                  <option value="junior">Junior</option>
                </select>
              </label>
            </div>
          )}

          <div className="grid gap-2.5">
            <label>
              Thời lượng (phút)
              <input
                type="number"
                name="duration_min"
                required
                min={1}
                max={180}
                value={durationInput}
                onChange={(e) => setDurationInput(e.target.value)}
              />
            </label>
            <div className="flex flex-wrap gap-2">
              {DURATION_PRESETS.map((mins) => (
                <button
                  key={mins}
                  type="button"
                  className={
                    Number(durationInput) === mins
                      ? "setup-preset active"
                      : "setup-preset"
                  }
                  onClick={() => setDurationInput(String(mins))}
                >
                  <Clock size={13} aria-hidden />
                  {mins} phút
                </button>
              ))}
            </div>
          </div>

          <section className="setup-comp-box" aria-label="Chọn năng lực muốn luyện">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
              <div className="flex items-center gap-2">
                <Layers size={16} className="text-indigo-600" aria-hidden />
                <strong>Năng lực muốn luyện</strong>
                <span className="pill">
                  {selectedIds.length} / {roleCompetencies.length}
                </span>
              </div>
              <div className="flex items-center gap-2">
                {!profile && memoryWeakForRole.length > 0 && customSelection && (
                  <button
                    type="button"
                    className="interview-ghost-btn"
                    onClick={() => {
                      setCustomSelection(false);
                      setSelectedIds(roleCompetencies.map(([id]) => id));
                    }}
                  >
                    Ưu tiên theo bộ nhớ
                  </button>
                )}
                <button
                  type="button"
                  className="interview-ghost-btn"
                  onClick={() => {
                    setCustomSelection(true);
                    setSelectedIds(roleCompetencies.map(([id]) => id));
                  }}
                >
                  Chọn tất cả
                </button>
                <button
                  type="button"
                  className="interview-ghost-btn"
                  onClick={() => {
                    setCustomSelection(true);
                    setSelectedIds([]);
                  }}
                >
                  Bỏ chọn hết
                </button>
              </div>
            </div>
            {memoryAutoActive ? (
              <p className="setup-memory-inline">
                <Brain size={14} className="shrink-0 text-indigo-600" />
                <span>
                  Đang tự động ưu tiên{" "}
                  <strong>{memoryWeakForRole.length} năng lực yếu</strong> từ bộ
                  nhớ dài hạn (≥ 60% câu hỏi). Bấm vào bất kỳ năng lực nào bên
                  dưới nếu muốn tự chọn thủ công.
                </span>
              </p>
            ) : (
              <p className="muted text-xs mb-3">
                Bạn có thể chọn 1 năng lực duy nhất để luyện chuyên sâu hoặc kết
                hợp nhiều năng lực tùy ý.
              </p>
            )}
            <div className="setup-comp-grid">
              {roleCompetencies.map(([id, labelText]) => {
                const active = selectedIds.includes(id);
                const isGap = gapSet.has(id);
                const weight = weightById.get(id);
                return (
                  <button
                    key={id}
                    type="button"
                    aria-pressed={active}
                    className={
                      active ? "setup-comp-btn selected" : "setup-comp-btn"
                    }
                    onClick={() => toggleCompetency(id)}
                  >
                    <span className="setup-comp-check" aria-hidden>
                      {active && <Check size={12} />}
                    </span>
                    <span className="min-w-0 flex-1 text-left">
                      <span className="block font-medium leading-snug">
                        {labelText}
                      </span>
                      {(isGap || weight !== undefined) && (
                        <span className="flex items-center gap-1.5 mt-1 flex-wrap">
                          {isGap && (
                            <span className="setup-gap-tag">Cần đào sâu</span>
                          )}
                          {weight !== undefined && (
                            <span className="text-xs text-slate-500">
                              Trọng số {Math.round(weight * 100)}%
                            </span>
                          )}
                        </span>
                      )}
                    </span>
                  </button>
                );
              })}
            </div>
          </section>

          <section className="setup-coding-box" aria-label="Tùy chọn bài lập trình">
            <div className="flex items-center justify-between gap-4">
              <div className="flex items-start gap-3">
                <span className="setup-coding-icon" aria-hidden>
                  <CodeXml size={18} />
                </span>
                <div>
                  <strong className="block">Kèm bài lập trình (Coding)</strong>
                  <span className="muted text-xs">
                    Không phân biệt vị trí · Phân bổ thời gian trực tiếp trong
                    tổng {duration || 0} phút
                  </span>
                </div>
              </div>
              <button
                type="button"
                role="switch"
                aria-checked={codingEnabled}
                aria-label="Bật hoặc tắt bài lập trình"
                className={
                  codingEnabled ? "setup-switch checked" : "setup-switch"
                }
                onClick={() => setCodingEnabled((prev) => !prev)}
              >
                <span />
              </button>
            </div>

            {codingEnabled && (
              <div className="setup-coding-details">
                <div className="grid sm:grid-cols-3 gap-2.5">
                  {codingOptions.map((opt) => {
                    const selected = codingDifficulty === opt.difficulty;
                    const unavailable = opt.task_count === 0;
                    return (
                      <button
                        key={opt.difficulty}
                        type="button"
                        aria-pressed={selected}
                        disabled={unavailable}
                        className={
                          selected
                            ? "setup-diff-btn selected"
                            : "setup-diff-btn"
                        }
                        onClick={() => selectDifficulty(opt.difficulty)}
                      >
                        <strong>{difficulties[opt.difficulty]}</strong>
                        <span>
                          {unavailable
                            ? "Chưa có bài"
                            : `${opt.default_minutes} phút · ${opt.task_count} bài`}
                        </span>
                      </button>
                    );
                  })}
                </div>

                <div className="flex flex-wrap items-end justify-between gap-3 mt-3">
                  <label className="max-w-[230px]">
                    Thời gian dành cho bài code (phút)
                    <input
                      type="number"
                      min={1}
                      max={Math.max(1, duration - 1)}
                      value={codingMinutesInput}
                      onChange={(e) => {
                        setCustomMinutes(true);
                        setCodingMinutesInput(e.target.value);
                      }}
                    />
                  </label>
                  <p className="muted text-xs flex-1 min-w-[200px]">
                    Còn{" "}
                    <strong>{Math.max(0, duration - codingMinutes)} phút</strong>{" "}
                    cho phần hỏi đáp năng lực. Đề bài chỉ mở khi bạn vào phòng.
                  </p>
                </div>
              </div>
            )}
          </section>

          <label className="!flex gap-3 items-start !font-normal">
            <input
              type="checkbox"
              name="consent"
              className="mt-1 shrink-0"
              required
            />
            Tôi đồng ý lưu nội dung buổi luyện tập và sử dụng AI để phỏng vấn,
            chấm điểm. Tôi sẽ không nhập dữ liệu cá nhân vào câu trả lời.
          </label>

          {error && <p role="alert">{error}</p>}

          <button className="primary" disabled={cannotStart}>
            {busy ? "Đang chuẩn bị câu hỏi…" : "Bắt đầu phỏng vấn"}
            <ArrowRight size={17} />
          </button>
        </fieldset>
      </form>

      <PlanPreviewCard
        preview={preview}
        loading={previewLoading}
        error={previewError}
        selectedCount={selectedIds.length}
        competencies={competencies}
      />
    </div>
  );
}

const modes = [
  {
    title: "Theo vị trí",
    description: "Chọn chuyên môn, năng lực và thời lượng để luyện ngay.",
    icon: BriefcaseBusiness,
  },
  {
    title: "Theo JD và CV",
    description:
      "Chọn CV & JD đã lưu trong kho hoặc tải mới để cá nhân hóa buổi phỏng vấn.",
    icon: FileSearch,
  },
];

export function Setup({ onStart }: { onStart: (session: Session) => void }) {
  const searchParams = useSearchParams();
  const initialCvId = searchParams.get("cv_id");
  const initialJobId = searchParams.get("job_id");
  const startInProfileMode =
    searchParams.get("mode") === "profile" ||
    Boolean(initialCvId || initialJobId);
  const [mode, setMode] = useState(startInProfileMode ? 1 : 0);
  const [profile, setProfile] = useState<Profile>();
  return (
    <>
      <div className="heading flex-wrap">
        <div>
          <h1>Luyện phỏng vấn</h1>
          <p>
            Xem trước năng lực, số câu hỏi, phân bổ thời gian và tùy chọn bài
            lập trình trước khi bắt đầu.
          </p>
        </div>
        <Link className="secondary" href="/history">
          <History size={17} />
          Lịch sử luyện tập
        </Link>
      </div>
      <div className="grid sm:grid-cols-2 gap-4">
        {modes.map(({ title, description, icon: Icon }, index) => (
          <button
            key={title}
            type="button"
            aria-label={title}
            aria-pressed={mode === index}
            onClick={() => setMode(index)}
            className="text-left flex gap-4 items-center rounded-2xl border border-indigo-100 bg-white p-5 aria-pressed:border-indigo-600 aria-pressed:ring-1 aria-pressed:ring-indigo-600 aria-pressed:bg-indigo-50/70"
          >
            <span className="stat-icon shrink-0">
              <Icon size={23} />
            </span>
            <span>
              <strong className="block text-base">{title}</strong>
              <span className="muted">{description}</span>
            </span>
          </button>
        ))}
      </div>
      {mode === 0 ? (
        <Configurator onStart={onStart} />
      ) : profile ? (
        <>
          <Results profile={profile} clear={() => setProfile(undefined)} />
          {profile.injection_detected ? (
            <p role="alert">
              Vui lòng kiểm tra lại JD và CV, sau đó phân tích hồ sơ khác.
            </p>
          ) : (
            <Configurator profile={profile} onStart={onStart} />
          )}
        </>
      ) : (
        <ProfileForm
          onProfile={setProfile}
          label="CV của bạn"
          initialCvId={initialCvId}
          initialJobId={initialJobId}
        />
      )}
    </>
  );
}
