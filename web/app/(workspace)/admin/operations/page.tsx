"use client";
import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  Cpu,
  Flag,
  Gauge,
  RefreshCw,
  Timer,
  Users,
} from "lucide-react";
import { api, message } from "@/lib/api";
import { useWorkspace } from "@/lib/workspace";
import { dateTime } from "../../practice/types";
import { CandidatesPanel } from "@/components/candidates-panel";

type ReportStatus = "open" | "in_review" | "resolved";

type IssueReport = {
  report_id: string;
  reporter_email: string;
  target_type: "question" | "coding_task" | "session";
  target_id: string;
  category: string;
  description: string;
  status: ReportStatus;
  admin_note: string;
  created_at: number;
  resolved_at: number | null;
};

type DailyUsage = {
  date: string;
  llm_calls: number;
  total_tokens: number;
  cost_usd: number;
  sandbox_runs: number;
  avg_sandbox_ms: number;
};

type SessionQualityRow = {
  session_id: string;
  role: string;
  level: string;
  status: string;
  duration_min: number;
  turns_count: number;
  average_score: number | null;
  created_at: number;
};

type OperationsOverview = {
  total_sessions: number;
  completed_sessions: number;
  active_sessions: number;
  graded_sessions: number;
  average_score: number | null;
  score_distribution: Record<string, number>;
  llm_calls: number;
  llm_error_calls: number;
  prompt_tokens: number;
  completion_tokens: number;
  total_cost_usd: number;
  avg_llm_latency_ms: number;
  sandbox_runs: number;
  sandbox_errors: number;
  avg_sandbox_latency_ms: number;
  p95_sandbox_latency_ms: number;
  open_reports: number;
  daily_usage: DailyUsage[];
  recent_sessions: SessionQualityRow[];
  reports: IssueReport[];
};

const CATEGORY_VI: Record<string, string> = {
  wrong_content: "Kiến thức sai",
  unclear_prompt: "Đề chưa rõ",
  broken_test: "Lỗi test/sandbox",
  scoring_issue: "Chấm điểm",
  other: "Khác",
};

const STATUS_VI: Record<ReportStatus, string> = {
  open: "Chờ xử lý",
  in_review: "Đang xem",
  resolved: "Đã xử lý",
};

function ReportCard({
  report,
  onUpdated,
}: {
  report: IssueReport;
  onUpdated: (item: IssueReport) => void;
}) {
  const [status, setStatus] = useState<ReportStatus>(report.status);
  const [note, setNote] = useState(report.admin_note);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function save() {
    setBusy(true);
    setError("");
    try {
      const updated = await api<IssueReport>(
        `admin/reports/${encodeURIComponent(report.report_id)}`,
        "PATCH",
        { status, admin_note: note },
      );
      onUpdated(updated);
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <article className="rounded-xl border border-slate-200 p-4 stack !gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 flex-wrap">
          <span
            className={
              report.status === "resolved" ? "pill" : "tag locked"
            }
          >
            {STATUS_VI[report.status]}
          </span>
          <span className="tag">
            {CATEGORY_VI[report.category] ?? report.category}
          </span>
          <span className="font-mono text-xs text-slate-600">
            {report.target_type} · {report.target_id}
          </span>
        </div>
        <span className="muted text-xs">
          {report.reporter_email} · {dateTime(report.created_at)}
        </span>
      </div>

      <p className="text-sm text-slate-800 whitespace-pre-wrap">
        {report.description}
      </p>

      <div className="grid sm:grid-cols-[180px_1fr_auto] gap-2.5 items-end">
        <label>
          Trạng thái
          <select
            aria-label={`Trạng thái báo lỗi ${report.report_id}`}
            value={status}
            disabled={busy}
            onChange={(e) => setStatus(e.target.value as ReportStatus)}
          >
            <option value="open">Chờ xử lý</option>
            <option value="in_review">Đang xem</option>
            <option value="resolved">Đã xử lý</option>
          </select>
        </label>
        <label>
          Ghi chú xử lý của Admin
          <input
            value={note}
            disabled={busy}
            onChange={(e) => setNote(e.target.value)}
            placeholder="Nhập hướng khắc phục hoặc phản hồi…"
          />
        </label>
        <button
          type="button"
          className="secondary"
          disabled={busy}
          onClick={save}
        >
          {busy ? "Đang lưu…" : "Cập nhật"}
        </button>
      </div>
      {error && <p role="alert">{error}</p>}
    </article>
  );
}

export default function AdminOperationsPage() {
  const { user } = useWorkspace();
  const [tab, setTab] = useState<"metrics" | "reports" | "candidates">(
    "metrics",
  );
  const [data, setData] = useState<OperationsOverview>();
  const [statusFilter, setStatusFilter] = useState<"all" | ReportStatus>("all");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      setData(await api<OperationsOverview>("admin/operations"));
    } catch (err) {
      setError(message(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (user.role === "admin") void load();
  }, [user.role, load]);

  if (user.role !== "admin")
    return <p role="alert">Chỉ quản trị viên được truy cập.</p>;

  const totalTokens =
    (data?.prompt_tokens ?? 0) + (data?.completion_tokens ?? 0);
  const maxScoreCount = Math.max(
    1,
    ...Object.values(data?.score_distribution ?? { "1": 1 }),
  );
  const maxDailyCalls = Math.max(
    1,
    ...(data?.daily_usage ?? []).map((d) => d.llm_calls + d.sandbox_runs),
  );
  const filteredReports = (data?.reports ?? []).filter(
    (r) => statusFilter === "all" || r.status === statusFilter,
  );

  return (
    <>
      <section className="heading flex-wrap">
        <div>
          <h1>Giám sát & Vận hành</h1>
          <p>
            Theo dõi chất lượng phiên phỏng vấn, chi phí token LLM, độ trễ
            Sandbox, báo lỗi đề từ ứng viên và tài khoản người luyện tập.
          </p>
        </div>
        <button
          type="button"
          className="secondary"
          disabled={loading}
          onClick={load}
        >
          <RefreshCw size={15} />
          Làm mới dữ liệu
        </button>
      </section>

      <div
        className="portal-tabs"
        role="tablist"
        aria-label="Giám sát và vận hành"
      >
        <button
          type="button"
          role="tab"
          aria-selected={tab === "metrics"}
          className={tab === "metrics" ? "portal-tab active" : "portal-tab"}
          onClick={() => setTab("metrics")}
        >
          <Activity size={15} />
          Chất lượng & Hạ tầng
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "reports"}
          className={tab === "reports" ? "portal-tab active" : "portal-tab"}
          onClick={() => setTab("reports")}
        >
          <Flag size={15} />
          Báo lỗi đề
          {data && (
            <span className="portal-tab-count">{data.open_reports}</span>
          )}
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "candidates"}
          className={tab === "candidates" ? "portal-tab active" : "portal-tab"}
          onClick={() => setTab("candidates")}
        >
          <Users size={15} />
          Tài khoản ứng viên
        </button>
      </div>

      {error && <p role="alert">{error}</p>}

      {tab === "metrics" &&
        (!data ? (
          <p role="status">Đang tải số liệu vận hành…</p>
        ) : (
          <div className="stack">
            <section className="cand-kpi-grid" aria-label="Chỉ số vận hành">
              <article className="cand-kpi-card">
                <span className="cand-kpi-icon teal" aria-hidden>
                  <Gauge size={18} />
                </span>
                <div className="min-w-0">
                  <span className="cand-kpi-label">Chất lượng phiên</span>
                  <strong>
                    {data.average_score !== null
                      ? `${data.average_score.toFixed(1)} / 5`
                      : "—"}
                  </strong>
                  <small className="muted">
                    {data.total_sessions} phiên · {data.graded_sessions} đã chấm
                  </small>
                </div>
              </article>

              <article className="cand-kpi-card">
                <span className="cand-kpi-icon blue" aria-hidden>
                  <Cpu size={18} />
                </span>
                <div className="min-w-0">
                  <span className="cand-kpi-label">Chi phí & Token LLM</span>
                  <strong>{totalTokens.toLocaleString("vi-VN")} tok</strong>
                  <small className="muted">
                    ${data.total_cost_usd.toFixed(4)} · {data.llm_calls} lượt (
                    {data.llm_error_calls} lỗi)
                  </small>
                </div>
              </article>

              <article className="cand-kpi-card">
                <span className="cand-kpi-icon amber" aria-hidden>
                  <Timer size={18} />
                </span>
                <div className="min-w-0">
                  <span className="cand-kpi-label">Độ trễ Sandbox Code</span>
                  <strong>
                    {data.sandbox_runs > 0
                      ? `${Math.round(data.avg_sandbox_latency_ms)} ms`
                      : "—"}
                  </strong>
                  <small className="muted">
                    P95: {Math.round(data.p95_sandbox_latency_ms)} ms ·{" "}
                    {data.sandbox_runs} lượt chạy
                  </small>
                </div>
              </article>

              <article className="cand-kpi-card">
                <span className="cand-kpi-icon rose" aria-hidden>
                  <Flag size={18} />
                </span>
                <div className="min-w-0">
                  <span className="cand-kpi-label">Báo lỗi đề đang mở</span>
                  <strong>{data.open_reports} mục</strong>
                  <small className="muted">
                    Tổng cộng {data.reports.length} phản hồi từ ứng viên
                  </small>
                </div>
              </article>
            </section>

            <div className="grid lg:grid-cols-2 gap-5">
              <section className="panel stack">
                <h2>Phân bố điểm các phiên đã chấm (1–5)</h2>
                <div className="stack !gap-2.5">
                  {["5", "4", "3", "2", "1"].map((bucket) => {
                    const count = data.score_distribution[bucket] ?? 0;
                    const pct = Math.round((count / maxScoreCount) * 100);
                    return (
                      <div
                        key={bucket}
                        className="grid grid-cols-[54px_1fr_44px] items-center gap-3 text-xs"
                      >
                        <span className="font-semibold text-slate-700">
                          Mức {bucket}/5
                        </span>
                        <div className="h-2.5 rounded-full bg-slate-100 overflow-hidden">
                          <div
                            className="h-full rounded-full bg-indigo-500 transition-all"
                            style={{ width: `${count > 0 ? Math.max(6, pct) : 0}%` }}
                          />
                        </div>
                        <span className="text-right tabular-nums text-slate-600">
                          {count}
                        </span>
                      </div>
                    );
                  })}
                </div>
              </section>

              <section className="panel stack">
                <h2>Lưu lượng LLM & Sandbox (14 ngày gần nhất)</h2>
                {data.daily_usage.length === 0 ? (
                  <p className="muted text-sm">
                    Chưa có bản ghi trace từ LLM hoặc Sandbox trong thư mục vận
                    hành.
                  </p>
                ) : (
                  <div className="stack !gap-2">
                    {data.daily_usage.slice(-7).map((day) => {
                      const total = day.llm_calls + day.sandbox_runs;
                      const pct = Math.round((total / maxDailyCalls) * 100);
                      return (
                        <div
                          key={day.date}
                          className="grid grid-cols-[84px_1fr_140px] items-center gap-3 text-xs"
                        >
                          <span className="font-mono text-slate-600">
                            {day.date.slice(5)}
                          </span>
                          <div className="h-2.5 rounded-full bg-slate-100 overflow-hidden">
                            <div
                              className="h-full rounded-full bg-sky-600"
                              style={{ width: `${Math.max(5, pct)}%` }}
                            />
                          </div>
                          <span className="text-right text-slate-600 tabular-nums">
                            {day.llm_calls} LLM · {day.sandbox_runs} Code
                          </span>
                        </div>
                      );
                    })}
                  </div>
                )}
              </section>
            </div>

            <section className="panel stack">
              <h2>Chất lượng các phiên gần đây (Ẩn danh)</h2>
              {data.recent_sessions.length === 0 ? (
                <p className="muted text-sm">Chưa có phiên phỏng vấn nào.</p>
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Vị trí / Cấp bậc</th>
                        <th>Trạng thái</th>
                        <th>Thời lượng</th>
                        <th>Số lượt</th>
                        <th>Điểm TB</th>
                        <th>Thời điểm</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.recent_sessions.map((row) => (
                        <tr key={row.session_id}>
                          <td className="capitalize font-medium">
                            {row.role} · {row.level}
                          </td>
                          <td>
                            <span className="tag">{row.status}</span>
                          </td>
                          <td>{row.duration_min} phút</td>
                          <td>{row.turns_count}</td>
                          <td>
                            <strong>
                              {row.average_score !== null
                                ? `${row.average_score.toFixed(1)}/5`
                                : "—"}
                            </strong>
                          </td>
                          <td className="text-xs text-slate-500">
                            {dateTime(row.created_at)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </div>
        ))}

      {tab === "reports" && (
        <section className="panel stack">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2>Phản hồi báo lỗi đề từ ứng viên ({filteredReports.length})</h2>
            <select
              aria-label="Lọc trạng thái báo lỗi"
              className="!w-auto"
              value={statusFilter}
              onChange={(e) =>
                setStatusFilter(e.target.value as "all" | ReportStatus)
              }
            >
              <option value="all">Tất cả trạng thái</option>
              <option value="open">Chờ xử lý</option>
              <option value="in_review">Đang xem</option>
              <option value="resolved">Đã xử lý</option>
            </select>
          </div>
          {!data ? (
            <p role="status">Đang tải danh sách báo lỗi…</p>
          ) : filteredReports.length === 0 ? (
            <p className="empty">Chưa có báo lỗi đề nào khớp bộ lọc.</p>
          ) : (
            <div className="stack">
              {filteredReports.map((item) => (
                <ReportCard
                  key={item.report_id}
                  report={item}
                  onUpdated={(updated) =>
                    setData((prev) => {
                      if (!prev) return prev;
                      const reports = prev.reports.map((r) =>
                        r.report_id === updated.report_id ? updated : r,
                      );
                      return {
                        ...prev,
                        reports,
                        open_reports: reports.filter(
                          (r) => r.status !== "resolved",
                        ).length,
                      };
                    })
                  }
                />
              ))}
            </div>
          )}
        </section>
      )}

      {tab === "candidates" && <CandidatesPanel embedded />}
    </>
  );
}
