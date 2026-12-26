"use client";
import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  Brain,
  CalendarDays,
  Check,
  Edit3,
  Flame,
  Play,
  ShieldCheck,
  Sparkles,
  Target,
  Trash2,
  TrendingUp,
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
    <Modal title="Chỉnh sửa bộ nhớ luyện tập" close={close}>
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
          cảm trước khi lưu bộ nhớ.
        </p>

        {error && <p role="alert">{error}</p>}

        <div className="flex justify-end gap-3 flex-wrap">
          <button type="button" className="secondary" onClick={close}>
            Hủy
          </button>
          <button type="submit" className="primary" disabled={busy}>
            {busy ? "Đang lưu…" : "Lưu bộ nhớ"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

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

  const nameOf = (id: string) =>
    competencies[id] ?? id.split(".").pop()?.replaceAll("_", " ") ?? id;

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
  const weakList = memory?.weak_competencies ?? [];
  const planList = memory?.improvement_plan ?? [];

  return (
    <div className="cand-dash">
      <section className="cand-hero">
        <div className="cand-hero-main">
          <div className="flex items-center gap-2 flex-wrap mb-2">
            <span className="cand-hero-badge">
              <Sparkles size={13} aria-hidden />
              Dashboard tiến bộ cá nhân
            </span>
            {memory && (
              <span className="cand-hero-pill">
                <Target size={13} aria-hidden />
                Mục tiêu: {label(memory.target_role)}
              </span>
            )}
          </div>
          <h1>Chào {user.name.split(/\s+/).pop()}, cùng theo dõi bước tiến của bạn</h1>
          <p>
            {weakList.length > 0
              ? `Bộ nhớ dài hạn đang ưu tiên ${weakList.length} năng lực cần cải thiện — phiên luyện tiếp theo sẽ tự động dành ít nhất 60% câu hỏi cho các phần này.`
              : "Hoàn thành và chấm điểm các buổi luyện để hệ thống ghi nhận năng lực yếu, theo dõi tiến bộ và xây lộ trình tối ưu riêng cho bạn."}
          </p>
        </div>

        <div className="cand-hero-actions">
          <Link
            href={weakList.length > 0 ? "/practice?focus=weak" : "/practice"}
            className="cand-hero-cta"
          >
            <Play size={16} />
            {weakList.length > 0 ? "Luyện ngay điểm yếu" : "Bắt đầu luyện tập"}
          </Link>
          <Link href="/history" className="cand-hero-ghost">
            Lịch sử phiên
            <ArrowRight size={15} />
          </Link>
        </div>
      </section>

      {error && <p role="alert">{error}</p>}

      <section className="cand-kpi-grid" aria-label="Chỉ số luyện tập tổng quan">
        <article className="cand-kpi-card">
          <span className="cand-kpi-icon teal" aria-hidden>
            <TrendingUp size={20} />
          </span>
          <div>
            <span className="cand-kpi-label">Điểm trung bình</span>
            <div className="flex items-baseline gap-2 flex-wrap">
              <strong>
                {data.average_score !== null
                  ? `${data.average_score.toFixed(1)} / 5`
                  : "—"}
              </strong>
              {data.score_delta !== null && (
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
            <small className="muted">Dữ liệu từ bộ nhớ dài hạn</small>
          </div>
        </article>

        <article className="cand-kpi-card">
          <span className="cand-kpi-icon blue" aria-hidden>
            <CalendarDays size={20} />
          </span>
          <div>
            <span className="cand-kpi-label">Tổng phiên luyện</span>
            <strong>{data.total_sessions} phiên</strong>
            <small className="muted">{data.graded_sessions} phiên đã chấm điểm</small>
          </div>
        </article>

        <article className="cand-kpi-card">
          <span className="cand-kpi-icon amber" aria-hidden>
            <Flame size={20} />
          </span>
          <div>
            <span className="cand-kpi-label">Tần suất tuần này</span>
            <strong>{data.sessions_this_week} phiên</strong>
            <small className="muted">
              Chuỗi {data.streak_days} ngày liên tiếp
            </small>
          </div>
        </article>

        <article className="cand-kpi-card">
          <span className="cand-kpi-icon rose" aria-hidden>
            <Target size={20} />
          </span>
          <div>
            <span className="cand-kpi-label">Năng lực cần ưu tiên</span>
            <strong>{weakList.length} năng lực</strong>
            <small className="muted">
              {weakList.length > 0
                ? "Tự động ưu tiên ≥ 60% phiên sau"
                : "Chưa ghi nhận điểm yếu"}
            </small>
          </div>
        </article>
      </section>

      <div className="cand-charts-primary">
        <ScoreTrendChart
          points={data.session_trend}
          competencies={competencies}
        />
        <CompetencyRadarChart items={data.competency_radar} />
      </div>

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
                      href={`/practice?focus=weak`}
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
                Chưa có kế hoạch cải thiện. Sau khi chấm điểm một phiên luyện,
                hệ thống sẽ đề xuất từng bước hành động cụ thể tại đây.
              </p>
            </div>
          )}
        </section>
      </div>

      <section
        className="cand-card cand-memory-card"
        aria-label="Quản lý bộ nhớ dài hạn"
      >
        <div className="cand-card-head">
          <div>
            <span className="cand-eyebrow">
              <Brain size={13} aria-hidden />
              Bộ nhớ dài hạn của bạn
            </span>
            <h2>Dữ liệu cá nhân hóa buổi luyện</h2>
          </div>
          <div className="flex items-center gap-2.5 flex-wrap">
            <button
              type="button"
              className="secondary"
              onClick={() => setEditing(true)}
            >
              <Edit3 size={15} />
              {memory ? "Chỉnh sửa bộ nhớ" : "Tạo mục tiêu bộ nhớ"}
            </button>
            {memory && (
              <button
                type="button"
                className="interview-end-btn"
                onClick={() => setConfirmDelete(true)}
              >
                <Trash2 size={15} />
                Xóa bộ nhớ
              </button>
            )}
          </div>
        </div>

        <div className="cand-privacy-strip">
          <ShieldCheck size={16} className="shrink-0 text-teal-700" />
          <span>
            Chỉ lưu mã ứng viên, vị trí mục tiêu, năng lực yếu, điểm số qua các
            phiên và kế hoạch ôn tập. <strong>Không lưu</strong> họ tên, email,
            thuộc tính được bảo vệ hay nguyên văn CV. Tự động hết hạn sau{" "}
            <strong>{data.retention_days} ngày</strong>.
          </span>
        </div>

        {memory ? (
          <div className="cand-memory-grid">
            <div>
              <span className="cand-mem-label">Vị trí mục tiêu</span>
              <strong className="capitalize">{label(memory.target_role)}</strong>
            </div>
            <div>
              <span className="cand-mem-label">Số phiên ghi nhận</span>
              <strong>{memory.sessions.length} phiên</strong>
            </div>
            <div>
              <span className="cand-mem-label">Cập nhật gần nhất</span>
              <strong>{dateTime(memory.updated_at)}</strong>
            </div>
            <div>
              <span className="cand-mem-label">Tự động hết hạn</span>
              <strong>{dateTime(memory.retention_until)}</strong>
            </div>
          </div>
        ) : (
          <p className="muted">
            Hiện chưa có bản ghi bộ nhớ dài hạn nào. Bạn có thể hoàn thành một
            buổi luyện tập hoặc bấm <strong>Tạo mục tiêu bộ nhớ</strong> để tự
            thiết lập vị trí và năng lực muốn ưu tiên.
          </p>
        )}
      </section>

      {data.recent_sessions.length > 0 && (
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
      )}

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
          title="Xóa toàn bộ bộ nhớ luyện tập?"
          close={() => setConfirmDelete(false)}
        >
          <div className="stack">
            <div className="interview-modal-warn">
              <AlertTriangle size={18} className="shrink-0 mt-0.5" />
              <p>
                Hành động này sẽ xóa sạch mục tiêu vị trí, danh sách năng lực
                yếu, biểu đồ điểm từ bộ nhớ và kế hoạch cải thiện. Phiên luyện
                tiếp theo sẽ không còn dấu vết dữ liệu cũ.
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
                {deleting ? "Đang xóa…" : "Xác nhận xóa bộ nhớ"}
              </button>
            </div>
          </div>
        </Modal>
      )}
    </div>
  );
}
