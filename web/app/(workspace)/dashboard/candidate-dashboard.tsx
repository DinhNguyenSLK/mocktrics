"use client";
import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowDown,
  ArrowRight,
  CalendarDays,
  Check,
  CheckCircle2,
  ChevronDown,
  Edit3,
  FileText,
  Flame,
  Lightbulb,
  Play,
  Rocket,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  Star,
  Target,
  Trash2,
  TrendingUp,
  Trophy,
  Zap,
  type LucideIcon,
} from "lucide-react";
import { api, label, message } from "@/lib/api";
import { useWorkspace } from "@/lib/workspace";
import { Modal } from "@/components/controls";
import {
  type CandidateMemory,
  type DashboardData,
  dateTime,
} from "../practice/types";
import {
  CompetencyRadarChart,
  FrequencyPanel,
  ScoreTrendChart,
} from "./charts";

function ScrollReveal({
  children,
  id,
}: {
  children: ReactNode;
  id?: string;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    const el = ref.current;
    if (!el || typeof IntersectionObserver === "undefined") {
      setVisible(true);
      return;
    }
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setVisible(true);
          observer.disconnect();
        }
      },
      { threshold: 0.06, rootMargin: "0px 0px -24px 0px" },
    );
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  return (
    <div
      id={id}
      ref={ref}
      className={visible ? "cand-reveal is-visible" : "cand-reveal"}
    >
      {children}
    </div>
  );
}

function MiniWave({
  stroke,
  fill,
  id,
}: {
  stroke: string;
  fill: string;
  id: string;
}) {
  return (
    <svg
      className="cand-kpi-wave"
      viewBox="0 0 110 58"
      fill="none"
      aria-hidden
    >
      <defs>
        <linearGradient id={id} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={fill} stopOpacity="0.28" />
          <stop offset="100%" stopColor={fill} stopOpacity="0.02" />
        </linearGradient>
      </defs>
      <path
        d="M4 44 C 24 42, 32 22, 52 28 C 72 34, 82 12, 108 10 L 108 58 L 4 58 Z"
        fill={`url(#${id})`}
      />
      <path
        d="M4 44 C 24 42, 32 22, 52 28 C 72 34, 82 12, 108 10"
        stroke={stroke}
        strokeWidth="2.2"
        strokeLinecap="round"
        opacity="0.55"
      />
    </svg>
  );
}

function MemoryEditorModal({
  memory,
  competencies,
  close,
  onSaved,
}: {
  memory: CandidateMemory | null;
  competencies: Record<string, string>;
  close: () => void;
  onSaved: () => Promise<void>;
}) {
  const [role, setRole] = useState<"backend" | "frontend">(
    memory?.target_role ?? "backend",
  );
  const [weak, setWeak] = useState<string[]>(memory?.weak_competencies ?? []);
  const [planText, setPlanText] = useState(
    (memory?.improvement_plan ?? []).join("\n"),
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const roleComps = useMemo(
    () =>
      Object.entries(competencies).filter(([id]) => id.startsWith(role + ".")),
    [competencies, role],
  );

  function switchRole(next: "backend" | "frontend") {
    setRole(next);
    setWeak((prev) => prev.filter((id) => id.startsWith(next + ".")));
  }

  function toggleWeak(id: string) {
    setWeak((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    );
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    const planLines = planText
      .split("\n")
      .map((line) => line.trim())
      .filter(Boolean);
    try {
      await api("practice/memory", "PUT", {
        target_role: role,
        weak_competencies: weak.filter((id) => id.startsWith(role + ".")),
        improvement_plan: planLines,
      });
      await onSaved();
      close();
    } catch (err) {
      setError(message(err));
      setBusy(false);
    }
  }

  return (
    <Modal title="Chỉnh sửa mục tiêu & hồ sơ luyện tập" close={close}>
      <form className="stack" onSubmit={submit}>
        <label>
          Vị trí mục tiêu
          <select
            aria-label="Vị trí mục tiêu"
            value={role}
            onChange={(e) =>
              switchRole(e.target.value as "backend" | "frontend")
            }
          >
            <option value="backend">Backend</option>
            <option value="frontend">Frontend</option>
          </select>
        </label>

        <div>
          <strong className="block text-sm mb-2">
            Năng lực cần ưu tiên ôn tập ({weak.length})
          </strong>
          <div className="cand-modal-chips">
            {roleComps.map(([id, text]) => {
              const selected = weak.includes(id);
              return (
                <button
                  key={id}
                  type="button"
                  aria-pressed={selected}
                  className={
                    selected ? "setup-comp-btn selected" : "setup-comp-btn"
                  }
                  onClick={() => toggleWeak(id)}
                >
                  <span className="setup-comp-check" aria-hidden>
                    {selected && <Check size={12} />}
                  </span>
                  <span className="text-left text-xs font-medium">{text}</span>
                </button>
              );
            })}
          </div>
        </div>

        <label>
          Kế hoạch cải thiện (mỗi dòng một mục tiêu)
          <textarea
            rows={4}
            maxLength={1200}
            value={planText}
            onChange={(e) => setPlanText(e.target.value)}
            placeholder="Ví dụ: Ôn lại idempotency, phân tích kế hoạch thực thi truy vấn…"
            className="interview-textarea"
          />
        </label>

        <p className="muted text-xs">
          Hệ thống tự động loại bỏ thông tin cá nhân (PII) và thuộc tính nhạy
          cảm trước khi lưu.
        </p>

        {error && <p role="alert">{error}</p>}

        <div className="flex justify-end gap-3 flex-wrap">
          <button type="button" className="secondary" onClick={close}>
            Hủy
          </button>
          <button type="submit" className="primary" disabled={busy}>
            {busy ? "Đang lưu…" : "Lưu thay đổi"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

type SuggestionCard = {
  id: string;
  tone: "lavender" | "mint" | "amber";
  icon: LucideIcon;
  title: string;
  subtitle: string;
  href: string;
};

export function CandidateDashboard() {
  const {
    user,
    catalog: { competencies },
  } = useWorkspace();
  const [data, setData] = useState<DashboardData>();
  const [error, setError] = useState("");
  const [editing, setEditing] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);

  const load = useCallback(async () => {
    setError("");
    try {
      setData(await api<DashboardData>("practice/dashboard"));
    } catch (err) {
      setError(message(err));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function wipeMemory() {
    setDeleting(true);
    setError("");
    try {
      await api("practice/memory", "DELETE");
      setConfirmDelete(false);
      await load();
    } catch (err) {
      setError(message(err));
    } finally {
      setDeleting(false);
    }
  }

  const nameOf = useCallback(
    (id: string) =>
      competencies[id] ?? id.split(".").pop()?.replaceAll("_", " ") ?? id,
    [competencies],
  );

  const suggestions = useMemo<SuggestionCard[]>(() => {
    const memory = data?.memory ?? null;
    const role = memory?.target_role ?? "backend";
    const weakList = memory?.weak_competencies ?? [];
    const cards: SuggestionCard[] = [];
    const tones: Array<"lavender" | "mint" | "amber"> = [
      "lavender",
      "mint",
      "amber",
    ];
    const icons: LucideIcon[] = [Rocket, TrendingUp, Star];

    for (const compId of weakList.slice(0, 2)) {
      const idx = cards.length;
      const compName = nameOf(compId);
      cards.push({
        id: `weak-${compId}`,
        tone: tones[idx],
        icon: icons[idx],
        title: `Tập trung cải thiện kỹ năng ${compName}`,
        subtitle: "Phiên luyện ưu tiên câu hỏi trọng tâm",
        href: `/practice?competency=${encodeURIComponent(compId)}`,
      });
    }

    if (cards.length < 2) {
      cards.push({
        id: "quick-drill",
        tone: tones[cards.length],
        icon: Zap,
        title: "Luyện nhanh câu hỏi kỹ thuật & Coding IDE",
        subtitle: "Ôn chủ đề ngắn 5–10 phút mỗi ngày",
        href: "/quick-practice",
      });
    }

    if (cards.length < 3) {
      cards.push({
        id: "role-mock",
        tone: "amber",
        icon: Star,
        title: `Thử phỏng vấn với vị trí ${label(role)} Developer`,
        subtitle: "Đánh giá toàn diện và chấm điểm rubric",
        href: "/practice",
      });
    }

    return cards.slice(0, 3);
  }, [data, nameOf]);

  if (error && !data) {
    return (
      <div className="panel stack">
        <p role="alert">{error}</p>
        <button className="secondary justify-self-start" onClick={load}>
          Tải lại
        </button>
      </div>
    );
  }

  if (!data) return <p role="status">Đang tải bảng theo dõi luyện tập…</p>;

  const memory = data.memory;
  const targetRole = memory?.target_role ?? "backend";
  const weakList = memory?.weak_competencies ?? [];
  const planList = memory?.improvement_plan ?? [];
  const primaryWeakId = weakList[0] ?? null;
  const primaryWeakName = primaryWeakId ? nameOf(primaryWeakId) : null;
  const longestStreak = Math.max(data.streak_days, data.longest_streak ?? 0);
  const readiness =
    data.readiness_score ??
    (data.average_score !== null
      ? Math.min(100, Math.round((data.average_score / 5) * 100))
      : null);

  return (
    <div className="cand-dash">
      {/* 1. Hero Banner with greeting and sitting developer illustration */}
      <section className="cand-hero" aria-label="Tổng quan tiến bộ cá nhân">
        <div className="cand-hero-copy">
          <h1>
            Chào mừng trở lại,{" "}
            <span className="whitespace-nowrap">
              {user.name}!
              <span className="cand-wave" aria-hidden>
                👋
              </span>
            </span>
          </h1>
          <p className="cand-hero-sub">
            {primaryWeakName
              ? `AI gợi ý tập trung ôn ${primaryWeakName} — cùng luyện tập thông minh, chinh phục buổi phỏng vấn mơ ước của bạn!`
              : "Cùng luyện tập thông minh, chinh phục buổi phỏng vấn mơ ước của bạn!"}
          </p>
          <div className="cand-hero-actions">
            <Link
              href={weakList.length > 0 ? "/practice?focus=weak" : "/practice"}
              className="primary cand-hero-cta"
            >
              <Play size={15} fill="currentColor" aria-hidden />
              <span>Bắt đầu luyện tập ngay</span>
              <ArrowRight size={15} aria-hidden />
            </Link>
            <button
              type="button"
              className="cand-role-pill"
              onClick={() => setEditing(true)}
              title="Bấm để đổi vị trí mục tiêu hoặc năng lực ưu tiên"
            >
              <Target size={14} aria-hidden />
              <span>Mục tiêu: {label(targetRole)}</span>
              <ChevronDown size={14} aria-hidden />
            </button>
          </div>
        </div>

        <div className="cand-hero-art">
          <img
            src="/images/hero-candidate.jpg"
            alt="Ứng viên đang ngồi trước máy tính xách tay chuẩn bị luyện phỏng vấn"
            className="cand-hero-img"
            width={1344}
            height={756}
          />
        </div>
      </section>

      {error && <p role="alert">{error}</p>}

      {/* 2. 4 KPI Stat Cards */}
      <section className="cand-kpi-grid" aria-label="Chỉ số luyện tập tổng quan">
        <article className="cand-kpi-card">
          <span className="cand-kpi-icon indigo" aria-hidden>
            <Play size={18} fill="currentColor" />
          </span>
          <div className="cand-kpi-body">
            <span className="cand-kpi-label">Phiên luyện tập</span>
            <strong>{data.total_sessions}</strong>
            <span
              className={
                data.sessions_this_week > 0
                  ? "cand-kpi-sub positive"
                  : "cand-kpi-sub"
              }
            >
              {data.sessions_this_week > 0
                ? `↑ +${data.sessions_this_week} tuần này`
                : "Chưa có phiên tuần này"}
            </span>
          </div>
          <MiniWave id="waveIndigo" stroke="#6366f1" fill="#818cf8" />
        </article>

        <article className="cand-kpi-card">
          <span className="cand-kpi-icon emerald" aria-hidden>
            <CheckCircle2 size={20} />
          </span>
          <div className="cand-kpi-body">
            <span className="cand-kpi-label">Điểm trung bình</span>
            <div className="flex items-baseline gap-2 flex-wrap">
              <strong>
                {data.average_score !== null
                  ? `${data.average_score.toFixed(1)} / 5`
                  : "—"}
              </strong>
              {data.graded_sessions >= 2 && data.score_delta !== null && (
                <span
                  className={
                    data.score_delta >= 0 ? "cand-delta up" : "cand-delta down"
                  }
                >
                  {data.score_delta >= 0 ? "↑ +" : "↓ "}
                  {data.score_delta.toFixed(1)}
                </span>
              )}
            </div>
            <span className="cand-kpi-sub">
              {data.graded_sessions > 0
                ? `Từ ${data.graded_sessions} phiên đã chấm`
                : "Chưa có phiên chấm điểm"}
            </span>
          </div>
          <MiniWave id="waveEmerald" stroke="#10b981" fill="#34d399" />
        </article>

        <article className="cand-kpi-card">
          <span className="cand-kpi-icon amber" aria-hidden>
            <Flame size={20} />
          </span>
          <div className="cand-kpi-body">
            <span className="cand-kpi-label">Chuỗi luyện tập</span>
            <strong>{data.streak_days} ngày</strong>
            <span className="cand-kpi-sub">Kỷ lục: {longestStreak} ngày</span>
          </div>
          <MiniWave id="waveAmber" stroke="#f59e0b" fill="#fbbf24" />
        </article>

        <article className="cand-kpi-card">
          <span className="cand-kpi-icon violet" aria-hidden>
            <Trophy size={19} />
          </span>
          <div className="cand-kpi-body">
            <span className="cand-kpi-label">
              {readiness !== null ? "Mức độ sẵn sàng" : "Ưu tiên ôn tiếp"}
            </span>
            {readiness !== null ? (
              <strong>{readiness}%</strong>
            ) : (
              <strong
                className="cand-kpi-focus"
                title={primaryWeakName ?? "Chưa có điểm yếu"}
              >
                {primaryWeakName ?? "Chưa có"}
              </strong>
            )}
            <span
              className="cand-kpi-sub"
              title={primaryWeakName ?? undefined}
            >
              {readiness !== null
                ? primaryWeakName
                  ? `Ôn tiếp: ${primaryWeakName}`
                  : "Các năng lực đồng đều"
                : weakList.length > 0
                  ? "Ưu tiên ở phiên kế tiếp"
                  : "Sẵn sàng khám phá"}
            </span>
          </div>
          {readiness !== null && (
            <span className="cand-kpi-check" aria-hidden>
              <Check size={20} strokeWidth={2.6} />
            </span>
          )}
        </article>
      </section>

      {/* 3. Main Analytics Unified Bento Card */}
      <ScrollReveal>
        <div className="cand-analytics-bento">
          <ScoreTrendChart
            points={data.session_trend}
            competencies={competencies}
          />
          <CompetencyRadarChart
            items={data.competency_radar}
            targetRole={targetRole}
            competencies={competencies}
          />
        </div>
      </ScrollReveal>

      {/* 4. Next Actions ("Công việc tiếp theo") */}
      <ScrollReveal>
        <section className="cand-actions-card" aria-label="Công việc tiếp theo">
          <div className="cand-section-head">
            <div className="cand-section-title">
              <span className="cand-section-icon" aria-hidden>
                <CalendarDays size={16} />
              </span>
              <h2>Công việc tiếp theo</h2>
            </div>
            <Link href="/quick-practice" className="link">
              Xem tất cả →
            </Link>
          </div>

          <div className="cand-actions-grid">
            <article className="cand-action-tile indigo">
              <div className="cand-action-left">
                <span className="cand-action-icon" aria-hidden>
                  <Target size={22} />
                </span>
                <div>
                  <strong>Luyện tập phỏng vấn</strong>
                  <p>
                    Dành 20–30 phút để luyện tập với bộ câu hỏi được cá nhân hóa
                  </p>
                </div>
              </div>
              <Link
                href={weakList.length > 0 ? "/practice?focus=weak" : "/practice"}
                className="cand-action-btn indigo"
              >
                Bắt đầu ngay
                <ArrowRight size={14} />
              </Link>
            </article>

            <article className="cand-action-tile emerald">
              <div className="cand-action-left">
                <span className="cand-action-icon" aria-hidden>
                  <FileText size={22} />
                </span>
                <div>
                  <strong>Phân tích CV & JD</strong>
                  <p>
                    Khám phá điểm mạnh, điểm yếu và định hướng cải thiện hồ sơ
                  </p>
                </div>
              </div>
              <Link href="/profiles" className="cand-action-btn emerald">
                Phân tích ngay
                <ArrowRight size={14} />
              </Link>
            </article>
          </div>
        </section>
      </ScrollReveal>

      {/* 5. Personalized Recommendations ("Gợi ý cho bạn") */}
      <ScrollReveal>
        <section className="cand-suggest-section" aria-label="Gợi ý cho bạn">
          <div className="cand-section-head">
            <div className="cand-section-title">
              <span className="cand-section-icon amber" aria-hidden>
                <Lightbulb size={16} />
              </span>
              <h2>Gợi ý cho bạn</h2>
            </div>
            <a href="#dashboard-insights" className="cand-scroll-cue">
              <span>Kéo xuống để khám phá thêm</span>
              <ArrowDown size={13} aria-hidden />
            </a>
          </div>

          <div className="cand-suggest-grid">
            {suggestions.map((item) => {
              const Icon = item.icon;
              return (
                <Link
                  key={item.id}
                  href={item.href}
                  className={`cand-suggest-card ${item.tone}`}
                >
                  <span className="cand-suggest-icon" aria-hidden>
                    <Icon size={20} />
                  </span>
                  <div className="cand-suggest-copy">
                    <strong>{item.title}</strong>
                    <span>{item.subtitle}</span>
                  </div>
                  <span className="cand-suggest-arrow" aria-hidden>
                    <ArrowRight size={15} />
                  </span>
                </Link>
              );
            })}
          </div>
        </section>
      </ScrollReveal>

      {/* 6. Long-scroll Deeper Insights (Frequency, Plan, History, Privacy) */}
      <div className="cand-scroll-divider" aria-hidden>
        Khám phá chi tiết tiến bộ
      </div>

      <ScrollReveal id="dashboard-insights">
        <div className="cand-charts-secondary">
          <FrequencyPanel
            weekly={data.weekly_frequency}
            activityDays={data.activity_days}
            streakDays={data.streak_days}
          />

          <section className="cand-card">
            <div className="cand-card-head">
              <div>
                <span className="cand-eyebrow">
                  <Sparkles size={13} aria-hidden />
                  Lộ trình đề xuất
                </span>
                <h2>Kế hoạch cải thiện & điểm yếu</h2>
              </div>
            </div>

            {weakList.length > 0 && (
              <div className="cand-weak-list">
                {weakList.map((compId) => {
                  const stat = data.competency_radar.find(
                    (c) => c.competency_id === compId,
                  );
                  return (
                    <div key={compId} className="cand-weak-item">
                      <div className="min-w-0">
                        <strong className="block text-sm truncate">
                          {nameOf(compId)}
                        </strong>
                        <span className="muted text-xs">
                          {stat
                            ? `Điểm gần nhất: ${stat.latest_score.toFixed(1)}/5`
                            : "Đã đánh dấu cần ôn tập"}
                        </span>
                      </div>
                      <Link
                        href={`/practice?competency=${encodeURIComponent(compId)}`}
                        className="cand-drill-link"
                      >
                        Ôn ngay
                        <ArrowRight size={13} />
                      </Link>
                    </div>
                  );
                })}
              </div>
            )}

            {planList.length > 0 ? (
              <ol className="cand-plan-steps">
                {planList.map((step, idx) => (
                  <li key={step}>
                    <span className="cand-step-num">
                      {String(idx + 1).padStart(2, "0")}
                    </span>
                    <p>{step}</p>
                  </li>
                ))}
              </ol>
            ) : (
              <div className="cand-chart-empty">
                <p>
                  Sau khi chấm điểm một phiên luyện, các bước ôn tập cụ thể cho
                  từng mảng yếu sẽ hiển thị tại đây.
                </p>
              </div>
            )}
          </section>
        </div>
      </ScrollReveal>

      {data.recent_sessions.length > 0 && (
        <ScrollReveal>
          <section className="cand-card">
            <div className="cand-card-head">
              <div>
                <span className="cand-eyebrow">Gần đây</span>
                <h2>Các phiên luyện mới nhất</h2>
              </div>
              <Link href="/history" className="link">
                Xem tất cả →
              </Link>
            </div>
            <div className="cand-recent-list">
              {data.recent_sessions.map((item) => (
                <Link
                  key={item.session_id}
                  href={
                    "/practice?session=" + encodeURIComponent(item.session_id)
                  }
                  className="cand-recent-row"
                >
                  <div>
                    <strong className="capitalize">
                      {item.role} · {item.level}
                    </strong>
                    <span className="muted block text-xs">
                      {dateTime(item.consent_at)} · {item.duration_min} phút
                    </span>
                  </div>
                  <div className="flex items-center gap-3">
                    <span className="pill">
                      {item.feedback ? "Đã có phản hồi" : item.status}
                    </span>
                    <ArrowRight size={15} className="text-slate-400" />
                  </div>
                </Link>
              ))}
            </div>
          </section>
        </ScrollReveal>
      )}

      <ScrollReveal>
        <section
          className="cand-card cand-memory-card"
          aria-label="Quản lý dữ liệu cá nhân hóa"
        >
          <div className="cand-card-head">
            <div>
              <span className="cand-eyebrow">
                <SlidersHorizontal size={13} aria-hidden />
                Cá nhân hóa & quyền riêng tư
              </span>
              <h2>Hồ sơ luyện tập đã lưu</h2>
            </div>
            <div className="flex items-center gap-2.5 flex-wrap">
              <button
                type="button"
                className="secondary"
                onClick={() => setEditing(true)}
              >
                <Edit3 size={15} />
                {memory ? "Chỉnh sửa mục tiêu" : "Thiết lập mục tiêu"}
              </button>
              {memory && (
                <button
                  type="button"
                  className="interview-end-btn"
                  onClick={() => setConfirmDelete(true)}
                >
                  <Trash2 size={15} />
                  Xóa dữ liệu gợi ý
                </button>
              )}
            </div>
          </div>

          <div className="cand-privacy-strip">
            <ShieldCheck size={16} className="shrink-0 text-indigo-600" />
            <span>
              Chỉ lưu vị trí mục tiêu, điểm năng lực qua các phiên và kế hoạch
              ôn tập. <strong>Không lưu</strong> họ tên, email, thông tin nhạy
              cảm hay nguyên văn CV. Tự động xóa sau{" "}
              <strong>{data.retention_days} ngày</strong>.
            </span>
          </div>

          {memory ? (
            <div className="cand-memory-grid">
              <div>
                <span className="cand-mem-label">Vị trí mục tiêu</span>
                <strong className="capitalize">
                  {label(memory.target_role)}
                </strong>
              </div>
              <div>
                <span className="cand-mem-label">Phiên đã phân tích</span>
                <strong>{memory.sessions.length} phiên</strong>
              </div>
              <div>
                <span className="cand-mem-label">Cập nhật gần nhất</span>
                <strong>{dateTime(memory.updated_at)}</strong>
              </div>
              <div>
                <span className="cand-mem-label">Lưu đến ngày</span>
                <strong>{dateTime(memory.retention_until)}</strong>
              </div>
            </div>
          ) : (
            <p className="muted">
              Chưa có dữ liệu cá nhân hóa nào được lưu. Bạn có thể hoàn thành
              một phiên luyện hoặc bấm <strong>Thiết lập mục tiêu</strong> để
              chọn vị trí và năng lực muốn ưu tiên.
            </p>
          )}
        </section>
      </ScrollReveal>

      {editing && (
        <MemoryEditorModal
          memory={memory}
          competencies={competencies}
          close={() => setEditing(false)}
          onSaved={load}
        />
      )}

      {confirmDelete && (
        <Modal
          title="Xóa toàn bộ dữ liệu cá nhân hóa?"
          close={() => setConfirmDelete(false)}
        >
          <div className="stack">
            <div className="interview-modal-warn">
              <AlertTriangle size={18} className="shrink-0 mt-0.5" />
              <p>
                Hành động này sẽ xóa sạch vị trí mục tiêu, danh sách năng lực
                yếu, biểu đồ điểm đã lưu và kế hoạch cải thiện. Phiên luyện tiếp
                theo sẽ bắt đầu hoàn toàn mới.
              </p>
            </div>
            <div className="flex justify-end gap-3 flex-wrap">
              <button
                type="button"
                className="secondary"
                onClick={() => setConfirmDelete(false)}
              >
                Quay lại
              </button>
              <button
                type="button"
                className="interview-danger-solid"
                disabled={deleting}
                onClick={wipeMemory}
              >
                <Trash2 size={16} />
                {deleting ? "Đang xóa…" : "Xác nhận xóa"}
              </button>
            </div>
          </div>
        </Modal>
      )}
    </div>
  );
}
