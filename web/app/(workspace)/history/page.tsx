"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  CalendarDays,
  CodeXml,
  Eye,
  Flag,
  History as HistoryIcon,
  Plus,
} from "lucide-react";
import { api, message } from "@/lib/api";
import { useWorkspace } from "@/lib/workspace";
import { Modal } from "@/components/controls";
import { ReportIssueModal } from "@/components/report-issue";
import {
  dateTime,
  type MistakesView,
  type PracticeRecord,
  type SessionDetail,
} from "../practice/types";

const states = {
  active: "Đang luyện tập",
  paused: "Tạm dừng",
  ended: "Đã kết thúc",
  expired: "Hết hạn",
};

const roundLabels: Record<string, string> = {
  full_loop: "Full Loop",
  hr_behavioral: "HR / Behavioral",
  technical_qa: "Technical Q&A",
  live_coding: "Live Coding",
  quick_drill: "Luyện nhanh",
};

function SessionDetailModal({
  sessionId,
  close,
  onReport,
}: {
  sessionId: string;
  close: () => void;
  onReport: (targetId: string, label: string) => void;
}) {
  const {
    catalog: { competencies },
  } = useWorkspace();
  const [detail, setDetail] = useState<SessionDetail>();
  const [error, setError] = useState("");

  useEffect(() => {
    let alive = true;
    api<SessionDetail>(`practice/${encodeURIComponent(sessionId)}/detail`)
      .then((data) => {
        if (alive) setDetail(data);
      })
      .catch((err) => {
        if (alive) setError(message(err));
      });
    return () => {
      alive = false;
    };
  }, [sessionId]);

  const nameOf = (id: string) => competencies[id] ?? id;

  return (
    <Modal title="Chi tiết phiên phỏng vấn & Báo cáo" close={close}>
      {error && <p role="alert">{error}</p>}
      {!detail && !error && <p role="status">Đang tải chi tiết phiên…</p>}
      {detail && (
        <div className="stack">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="pill capitalize">
                {detail.role} · {detail.level}
              </span>
              <span className="tag">
                {roundLabels[detail.interview_round] ?? detail.interview_round}
              </span>
              <span className="muted text-xs">
                {dateTime(detail.consent_at)} · {detail.duration_min} phút
              </span>
            </div>
            <button
              type="button"
              className="interview-ghost-btn"
              onClick={() =>
                onReport(
                  detail.session_id,
                  `Phiên ${detail.role}/${detail.level}`,
                )
              }
            >
              <Flag size={13} />
              Báo lỗi phiên
            </button>
          </div>

          {detail.feedback && (
            <section className="rounded-xl border border-slate-200 bg-slate-50 p-4 stack !gap-2">
              <strong>Điểm chi tiết theo Rubric</strong>
              <div className="grid sm:grid-cols-2 gap-2.5">
                {detail.feedback.scores.map((s) => (
                  <div
                    key={s.competency}
                    className="rounded-lg bg-white border border-slate-200 p-2.5 flex items-center justify-between text-xs"
                  >
                    <span>{nameOf(s.competency)}</span>
                    <strong className="text-indigo-600">
                      {s.score !== null ? `${s.score}/5` : "Chưa đủ bằng chứng"}
                    </strong>
                  </div>
                ))}
              </div>
            </section>
          )}

          {detail.coding && (
            <section className="rounded-xl border border-slate-200 p-4 stack !gap-2.5">
              <div className="flex items-center justify-between gap-2 flex-wrap">
                <strong className="flex items-center gap-2">
                  <CodeXml size={16} className="text-indigo-600" />
                  Bài code đã nộp: {detail.coding.task_title}
                </strong>
                <span className="pill text-xs">
                  Public {detail.coding.public_passed} đạt ·{" "}
                  {detail.coding.hidden_passed !== null &&
                  detail.coding.hidden_total !== null
                    ? `Hidden ${detail.coding.hidden_passed}/${detail.coding.hidden_total}`
                    : detail.coding.evaluation?.status === "sandbox_unavailable"
                      ? "Hidden: lỗi hệ thống sandbox"
                      : "Hidden: chưa chấm"}{" "}
                  · {detail.coding.runtime_ms}ms
                </span>
              </div>
              <pre className="rounded-xl bg-slate-950 text-slate-100 p-3.5 text-xs overflow-x-auto leading-relaxed">
                <code>{detail.coding.code}</code>
              </pre>
              {detail.coding.evaluation && (
                <div className="rounded-lg bg-slate-50 border border-slate-200 p-3 text-xs space-y-1.5">
                  <p>
                    <strong>Nhận xét chất lượng code:</strong>{" "}
                    {detail.coding.evaluation.code_quality_summary}
                  </p>
                  <p>
                    <strong>Độ phức tạp:</strong>{" "}
                    {detail.coding.evaluation.complexity_note}
                  </p>
                </div>
              )}
              {detail.coding.explanations &&
                detail.coding.explanations.length > 0 && (
                  <div className="space-y-1.5 text-xs">
                    <strong>Giải thích mã nguồn</strong>
                    {detail.coding.explanations.map((item, idx) => {
                      const review = detail.coding?.evaluation?.explanations?.find(
                        (r) => r.index === idx + 1,
                      );
                      return (
                        <article
                          key={`${item.line}-${idx}`}
                          className="rounded-lg border border-slate-200 p-2.5 space-y-1"
                        >
                          <p className="font-semibold text-slate-800">
                            Câu {idx + 1}: {item.prompt}
                          </p>
                          <p className="text-slate-700 whitespace-pre-wrap">
                            {item.answer || "Chưa có câu trả lời"}
                          </p>
                          {review && (
                            <p className="text-indigo-700">
                              Nhận xét: {review.feedback}
                            </p>
                          )}
                        </article>
                      );
                    })}
                  </div>
                )}
            </section>
          )}

          <section className="stack !gap-2.5">
            <strong>Bản ghi hội thoại ({detail.transcript.length} lượt)</strong>
            {detail.transcript.length === 0 ? (
              <p className="muted text-xs">Chưa có lượt trả lời nào.</p>
            ) : (
              detail.transcript.map((turn) => (
                <article
                  key={turn.turn}
                  className="rounded-xl border border-slate-200 p-3.5 text-xs space-y-1.5"
                >
                  <div className="flex items-center justify-between gap-2 text-slate-500">
                    <span>
                      Lượt {turn.turn} ·{" "}
                      {turn.competency_id ? nameOf(turn.competency_id) : ""}
                    </span>
                    {turn.guard && <span className="tag">{turn.guard}</span>}
                  </div>
                  <p className="font-semibold text-slate-800">{turn.prompt}</p>
                  <p className="text-slate-700 whitespace-pre-wrap">
                    {turn.answer || "Không có câu trả lời"}
                  </p>
                </article>
              ))
            )}
          </section>
        </div>
      )}
    </Modal>
  );
}

function HistoryEntry({
  item,
  onInspect,
}: {
  item: PracticeRecord;
  onInspect: () => void;
}) {
  const graded = item.feedback?.scores.filter((score) => score.score !== null);
  const action = item.feedback
    ? "Xem kết quả"
    : item.status === "ended"
      ? "Chấm điểm"
      : item.status === "expired"
        ? "Xem lại"
        : "Tiếp tục";
  return (
    <article className="panel flex flex-wrap gap-5 items-center">
      <span className="stat-icon shrink-0">
        <CalendarDays size={22} />
      </span>
      <div className="grow">
        <div className="flex gap-2.5 items-center flex-wrap">
          <h2 className="capitalize">
            {item.role} · {item.level}
          </h2>
          <span className="pill">
            {item.feedback ? "Đã chấm" : states[item.status]}
          </span>
          {item.interview_round && (
            <span className="tag">
              {roundLabels[item.interview_round] ?? item.interview_round}
            </span>
          )}
          {item.has_coding_submission && (
            <span className="tag">
              <CodeXml size={12} className="mr-1" />
              Có bài code
            </span>
          )}
        </div>
        <p className="muted mt-2">
          {dateTime(item.consent_at)} · {item.duration_min} phút ·{" "}
          {item.personalized ? "Theo JD và CV" : "Theo vị trí"}
        </p>
        {graded && (
          <p className="mt-1">
            {graded.length}/{item.feedback?.scores.length} năng lực có điểm
          </p>
        )}
      </div>
      <div className="flex items-center gap-2 flex-wrap">
        <button
          type="button"
          className="secondary !min-h-10 !px-3.5 text-sm"
          onClick={onInspect}
        >
          <Eye size={15} />
          Chi tiết
        </button>
        <Link
          href={"/practice?session=" + encodeURIComponent(item.session_id)}
          className="secondary"
        >
          {action}
          <ArrowRight size={16} />
        </Link>
      </div>
    </article>
  );
}

function MistakesTab() {
  const [data, setData] = useState<MistakesView>();
  const [error, setError] = useState("");

  useEffect(() => {
    let alive = true;
    api<MistakesView>("practice/mistakes")
      .then((res) => {
        if (alive) setData(res);
      })
      .catch((err) => {
        if (alive) setError(message(err));
      });
    return () => {
      alive = false;
    };
  }, []);

  if (error) return <p role="alert">{error}</p>;
  if (!data) return <p role="status">Đang tổng hợp lỗi cần ôn lại…</p>;

  const total = data.answer_mistakes.length + data.coding_mistakes.length;
  if (total === 0) {
    return (
      <div className="panel text-center">
        <h2>Chưa có lỗi nào cần ôn lại</h2>
        <p className="muted mt-2">
          Các câu trả lời điểm thấp (≤ 3/5), thiếu tín hiệu cốt lõi hoặc bài
          code trượt test case sẽ tự động được gom tại đây.
        </p>
      </div>
    );
  }

  return (
    <div className="stack">
      <section className="panel stack">
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <h2>Câu trả lời cần cải thiện ({data.answer_mistakes.length})</h2>
          <span className="pill">Điểm ≤ 3/5 hoặc thiếu ý cốt lõi</span>
        </div>
        {data.answer_mistakes.length === 0 ? (
          <p className="muted text-sm">
            Chưa có câu trả lời vấn đáp nào cần ôn lại.
          </p>
        ) : (
          <div className="stack">
            {data.answer_mistakes.map((m, idx) => (
              <article
                key={`${m.session_id}-${m.question_id}-${idx}`}
                className="rounded-xl border border-slate-200 p-4 stack !gap-2.5"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="tag">{m.competency_name}</span>
                    {m.score !== null && (
                      <span className="tag locked">
                        Điểm: {m.score.toFixed(1)}/5
                      </span>
                    )}
                    <span className="muted text-xs">
                      {dateTime(m.session_date)}
                    </span>
                  </div>
                  <Link
                    href={`/practice?competency=${encodeURIComponent(m.competency_id)}`}
                    className="cand-drill-link"
                  >
                    Ôn lại mảng này
                    <ArrowRight size={13} />
                  </Link>
                </div>
                <strong className="text-sm">{m.question_text}</strong>
                {m.missing_signals.length > 0 && (
                  <div className="rounded-lg bg-amber-50 border border-amber-200 p-3 text-xs space-y-1">
                    <strong className="text-amber-900">
                      Ý còn thiếu theo rubric:
                    </strong>
                    <ul className="list-disc pl-4 text-amber-950 space-y-0.5">
                      {m.missing_signals.map((sig) => (
                        <li key={sig}>{sig}</li>
                      ))}
                    </ul>
                  </div>
                )}
                {m.sample_answer && (
                  <details className="text-xs">
                    <summary className="cursor-pointer font-semibold text-indigo-700">
                      Xem hướng trả lời mẫu
                    </summary>
                    <p className="mt-2 whitespace-pre-wrap text-slate-700 leading-relaxed">
                      {m.sample_answer}
                    </p>
                  </details>
                )}
              </article>
            ))}
          </div>
        )}
      </section>

      <section className="panel stack">
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <h2>Bài lập trình từng trượt test case ({data.coding_mistakes.length})</h2>
          <span className="pill">Phỏng vấn & Luyện Code</span>
        </div>
        {data.coding_mistakes.length === 0 ? (
          <p className="muted text-sm">
            Chưa có bài lập trình nào trượt test case.
          </p>
        ) : (
          <div className="stack">
            {data.coding_mistakes.map((cm, idx) => (
              <article
                key={`${cm.task_id}-${cm.created_at}-${idx}`}
                className="rounded-xl border border-slate-200 p-4 stack !gap-2.5"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="tag">
                      {cm.source === "interview" ? "Phỏng vấn" : "Luyện Code"}
                    </span>
                    <strong>{cm.task_title}</strong>
                    <span className="tag locked">
                      {cm.passed} đạt · {cm.failed} sai · {cm.errors} lỗi
                      {cm.timeout ? ` · ${cm.timeout} quá giờ` : ""}
                    </span>
                  </div>
                  <Link
                    href={`/quick-practice?tab=coding&task=${encodeURIComponent(cm.task_id)}`}
                    className="cand-drill-link"
                  >
                    Làm lại trên IDE
                    <ArrowRight size={13} />
                  </Link>
                </div>
                {cm.failed_cases.length > 0 && (
                  <p className="text-xs text-red-700 font-mono">
                    Test case trượt: {cm.failed_cases.join(", ")}
                  </p>
                )}
                <details className="text-xs">
                  <summary className="cursor-pointer font-semibold text-indigo-700">
                    Xem mã nguồn đã nộp ({cm.language})
                  </summary>
                  <pre className="mt-2 rounded-xl bg-slate-950 text-slate-100 p-3 overflow-x-auto">
                    <code>{cm.code}</code>
                  </pre>
                </details>
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

export default function History() {
  const [tab, setTab] = useState<"sessions" | "mistakes">("sessions");
  const [items, setItems] = useState<PracticeRecord[]>();
  const [error, setError] = useState("");
  const [inspectId, setInspectId] = useState<string | null>(null);
  const [reportTarget, setReportTarget] = useState<{
    id: string;
    label: string;
  } | null>(null);

  useEffect(() => {
    let active = true;
    api<PracticeRecord[]>("practice")
      .then((rows) => {
        if (active)
          setItems([...rows].sort((a, b) => b.consent_at - a.consent_at));
      })
      .catch((err) => {
        if (active) setError(message(err));
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <>
      <div className="heading flex-wrap">
        <div>
          <h1>Lịch sử & Báo cáo</h1>
          <p>
            Xem bản ghi hội thoại, bài code đã nộp, điểm chi tiết theo Rubric và
            các lỗi cần ôn lại.
          </p>
        </div>
        <Link href="/practice" className="primary">
          <Plus size={17} />
          Phỏng vấn thử AI
        </Link>
      </div>

      <div className="portal-tabs" role="tablist" aria-label="Báo cáo luyện tập">
        <button
          type="button"
          role="tab"
          aria-selected={tab === "sessions"}
          className={tab === "sessions" ? "portal-tab active" : "portal-tab"}
          onClick={() => setTab("sessions")}
        >
          <HistoryIcon size={15} />
          Lịch sử phiên luyện
          {items && <span className="portal-tab-count">{items.length}</span>}
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "mistakes"}
          className={tab === "mistakes" ? "portal-tab active" : "portal-tab"}
          onClick={() => setTab("mistakes")}
        >
          <AlertTriangle size={15} />
          Lỗi cần ôn lại
        </button>
      </div>

      {tab === "sessions" ? (
        error ? (
          <p role="alert">
            {error} <button onClick={() => location.reload()}>Tải lại</button>
          </p>
        ) : !items ? (
          <p role="status">Đang tải lịch sử…</p>
        ) : items.length === 0 ? (
          <div className="panel text-center">
            <h2>Bạn chưa có phiên luyện tập nào</h2>
            <p className="muted">
              Bắt đầu một buổi phỏng vấn để theo dõi kết quả tại đây.
            </p>
          </div>
        ) : (
          items.map((item) => (
            <HistoryEntry
              key={item.session_id}
              item={item}
              onInspect={() => setInspectId(item.session_id)}
            />
          ))
        )
      ) : (
        <MistakesTab />
      )}

      {inspectId && (
        <SessionDetailModal
          sessionId={inspectId}
          close={() => setInspectId(null)}
          onReport={(id, label) => {
            setInspectId(null);
            setReportTarget({ id, label });
          }}
        />
      )}

      {reportTarget && (
        <ReportIssueModal
          targetType="session"
          targetId={reportTarget.id}
          targetLabel={reportTarget.label}
          close={() => setReportTarget(null)}
        />
      )}
    </>
  );
}
