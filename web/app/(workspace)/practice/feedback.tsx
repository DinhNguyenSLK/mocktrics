import { useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  CodeXml,
  LayoutDashboard,
  ChevronDown,
  Lightbulb,
  ChartNoAxesColumn,
  Award,
  RefreshCw,
  Target,
  ListChecks,
  Users,
} from "lucide-react";
import { api, message, types } from "@/lib/api";
import { useWorkspace } from "@/lib/workspace";
import { loadFeedback, useFeedback } from "./use-feedback";
import "./report.css";
import type {
  AnswerFeedback,
  CodingEvaluation,
  Feedback,
  Session,
} from "./types";

function AnswerCoachingCard({
  item,
  index,
  competencyName,
}: {
  item: AnswerFeedback;
  index: number;
  competencyName: string;
}) {
  const [expanded, setExpanded] = useState(false);
  const star = item.star_sample;
  const isBehavioral = item.question_type === "behavioral";
  return (
    <article className="coach-answer-card">
      <div className="flex flex-wrap items-center gap-2 mb-2">
        <span className="interview-q-chip">Câu {index + 1}</span>
        <span className="interview-topic-chip">{competencyName}</span>
        <span className={isBehavioral ? "pill" : "tag"}>
          {isBehavioral
            ? "Hành vi · Khung STAR"
            : (types[item.question_type] ?? item.question_type)}
        </span>
      </div>
      <h3 className="text-base leading-snug mb-3">{item.question_text}</h3>

      <div className="coach-columns">
        <div className="coach-box good">
          <div className="coach-box-head">
            <CheckCircle2 size={15} />
            <strong>Điểm đã làm tốt</strong>
          </div>
          {item.strengths.length > 0 ? (
            <ul className="coach-list">
              {item.strengths.map((st, idx) => (
                <li key={`${st.turn_id}-${idx}`}>
                  <blockquote className="coach-quote">
                    “{st.quote}” <span>(Lượt {st.turn_id})</span>
                  </blockquote>
                  <p>{st.note}</p>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted text-xs">
              Chưa ghi nhận trích dẫn nổi bật cho câu này.
            </p>
          )}
        </div>

        <div className="coach-box miss">
          <div className="coach-box-head">
            <AlertCircle size={15} />
            <strong>Ý còn thiếu theo tiêu chí</strong>
          </div>
          {item.missing.length > 0 ? (
            <ul className="coach-list">
              {item.missing.map((m) => (
                <li key={m.signal_id} className="flex items-start gap-2">
                  <span
                    className={
                      m.weight === "core"
                        ? "coach-weight core"
                        : "coach-weight bonus"
                    }
                  >
                    {m.weight === "core" ? "Cốt lõi" : "Điểm cộng"}
                  </span>
                  <span>{m.signal_text}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-xs text-emerald-700">
              Bạn đã bao phủ đầy đủ các tín hiệu trọng tâm của câu hỏi này.
            </p>
          )}
        </div>
      </div>
      <button
        className="sample-toggle"
        aria-expanded={expanded}
        onClick={() => setExpanded(!expanded)}
      >
        <BookOpen size={16} />
        {expanded ? "Ẩn" : "Xem"} câu trả lời mẫu <ChevronDown size={16} />
      </button>
      {expanded && (
        <div className="sample-card">
          {star ? (
            <div className="coach-star-grid">
              {[
                ["Situation · Bối cảnh", star.situation],
                ["Task · Nhiệm vụ", star.task],
                ["Action · Hành động", star.action],
                ["Result · Kết quả", star.result],
              ].map(([title, text]) => (
                <div key={title} className="coach-star-cell">
                  <strong>{title}</strong>
                  <p>{text}</p>
                </div>
              ))}
            </div>
          ) : (
            <p>{item.sample_answer}</p>
          )}
        </div>
      )}
    </article>
  );
}

const ASPECT_LABELS: Record<
  "complexity" | "edge_case" | "improvement",
  string
> = {
  complexity: "Độ phức tạp",
  edge_case: "Trường hợp biên",
  improvement: "Cải tiến & đánh đổi",
};

const VERDICT_META: Record<
  "strong" | "partial" | "weak" | "missing",
  { label: string; className: string }
> = {
  strong: { label: "Tốt", className: "pill text-emerald-700" },
  partial: { label: "Đạt một phần", className: "tag" },
  weak: { label: "Cần bổ sung", className: "tag text-amber-700" },
  missing: { label: "Chưa có", className: "tag text-slate-500" },
};

function CodingEvaluationSection({
  evaluation,
  retrying,
  onRetry,
}: {
  evaluation: CodingEvaluation;
  retrying: boolean;
  onRetry: () => void;
}) {
  const pub = evaluation.public;
  const pubTotal = pub.passed + pub.failed + pub.errors + pub.timeout;
  const hid = evaluation.hidden;
  const isSystemError = evaluation.status === "sandbox_unavailable";

  return (
    <section className="panel stack wrap-anywhere">
      <div className="section-title flex-wrap">
        <div>
          <span className="cand-eyebrow">
            <CodeXml size={13} aria-hidden />
            Đánh giá bài lập trình · {evaluation.skill_name}
          </span>
          <h2>
            {evaluation.task_title} ({evaluation.language})
          </h2>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <span className="pill">
            Công khai: {pub.passed}/{pubTotal}
          </span>
          {hid !== null && evaluation.hidden_total !== null ? (
            <span className="pill">
              Test ẩn: {hid.passed}/{evaluation.hidden_total}
            </span>
          ) : (
            <span className="tag">Test ẩn: lỗi hệ thống</span>
          )}
          <span className="tag tabular-nums">{evaluation.runtime_ms} ms</span>
        </div>
      </div>

      {isSystemError && (
        <div
          role="alert"
          className="rounded-xl border border-amber-300 bg-amber-50 p-4 flex flex-wrap items-center justify-between gap-3"
        >
          <div className="flex items-start gap-2.5 text-sm text-amber-900">
            <AlertTriangle
              size={16}
              className="shrink-0 mt-0.5 text-amber-600"
            />
            <div>
              <strong>
                Lỗi hệ thống sandbox — không tính là ứng viên làm sai
              </strong>
              <p className="mt-1">
                {evaluation.system_error_message ??
                  evaluation.code_quality_summary}
              </p>
            </div>
          </div>
          <button
            type="button"
            disabled={retrying}
            className="secondary !min-h-9 !py-1.5 !px-3 text-xs"
            onClick={onRetry}
          >
            <RefreshCw size={14} />
            {retrying ? "Đang chấm lại…" : "Thử chấm lại bài code"}
          </button>
        </div>
      )}

      {!isSystemError && (
        <>
          <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 stack !gap-2 text-sm">
            <p>
              <strong>Nhận xét chất lượng code:</strong>{" "}
              {evaluation.code_quality_summary}
            </p>
            <p>
              <strong>Đánh giá độ phức tạp:</strong>{" "}
              {evaluation.complexity_note}
            </p>
          </div>

          <div className="coach-columns">
            <div className="coach-box good">
              <div className="coach-box-head">
                <CheckCircle2 size={15} />
                <strong>Điểm mạnh của mã nguồn</strong>
              </div>
              {evaluation.code_strengths.length > 0 ? (
                <ul className="coach-list">
                  {evaluation.code_strengths.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              ) : (
                <p className="muted text-xs">Chưa có ghi nhận nổi bật.</p>
              )}
            </div>

            <div className="coach-box miss">
              <div className="coach-box-head">
                <AlertCircle size={15} />
                <strong>Gợi ý cải tiến mã nguồn</strong>
              </div>
              {evaluation.code_improvements.length > 0 ? (
                <ul className="coach-list">
                  {evaluation.code_improvements.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              ) : (
                <p className="text-xs text-emerald-700">
                  Không có điểm cần khắc phục ngay.
                </p>
              )}
            </div>
          </div>

          {evaluation.explanations.length > 0 && (
            <div className="stack !gap-2.5">
              <h3 className="text-sm font-semibold">
                Đánh giá câu trả lời giải thích mã nguồn
              </h3>
              {evaluation.explanations.map((item) => {
                const badge = VERDICT_META[item.verdict];
                return (
                  <article
                    key={item.index}
                    className="rounded-xl border border-slate-200 p-3.5 text-sm space-y-1.5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="interview-q-chip">
                          Câu {item.index}/3
                        </span>
                        <span className="tag">Dòng {item.line}</span>
                        <span className="interview-topic-chip">
                          {ASPECT_LABELS[item.aspect]}
                        </span>
                      </div>
                      <span className={badge.className}>{badge.label}</span>
                    </div>
                    <p className="text-slate-700">{item.feedback}</p>
                  </article>
                );
              })}
            </div>
          )}
        </>
      )}
    </section>
  );
}

function Report({
  data,
  session,
  retryingCoding,
  onRetryCoding,
}: {
  data: Feedback;
  session: Session;
  retryingCoding: boolean;
  onRetryCoding: () => void;
}) {
  const { catalog } = useWorkspace();
  const name = (id: string) =>
    catalog.competencies[id] ?? id.split(".").pop()!.replaceAll("_", " ");
  const answers = data.answers ?? [];
  const improvementPlan = data.improvement_plan ?? [];

  const scored = data.scores.filter((row) => row.score !== null);
  const pending = data.scores.filter((row) => row.score === null);
  function renderSkill({
    competency,
    score,
    turns,
    review,
  }: Feedback["scores"][number]) {
    const prompt = data.next_questions[competency];
    return (
      <article className="skill-result" key={competency}>
        <div className="skill-title">
          <div className="flex flex-wrap items-center gap-2">
            <h3>{name(competency)}</h3>
            {data.strengths.includes(competency) && (
              <span className="skill-tag">Điểm mạnh</span>
            )}
            {data.clarification.includes(competency) && (
              <span className="skill-tag train">Cần luyện thêm</span>
            )}
          </div>
          {score !== null && (
            <div className="skill-score">
              <div
                className="score-track"
                role="meter"
                aria-label={name(competency)}
                aria-valuemin={0}
                aria-valuemax={5}
                aria-valuenow={score}
              >
                <div style={{ width: score * 20 + "%" }} />
              </div>
              <strong>{score}/5</strong>
            </div>
          )}
        </div>
        {review && (
          <p className="muted text-sm">
            Cần xem lại bằng chứng trước khi kết luận.
          </p>
        )}
        {turns.map((id) => (
          <details key={id}>
            <summary>
              Xem câu trả lời lượt {id}
              <ChevronDown size={15} />
            </summary>
            <p className="whitespace-pre-wrap">
              {session.transcript.find((t) => t.turn === id)?.answer ??
                "Không có câu trả lời"}
            </p>
          </details>
        ))}
        {prompt && (
          <div className="practice-tip">
            <Lightbulb size={18} />
            <div>
              <strong>Gợi ý luyện tập</strong>
              <p>{prompt.replace(competency, name(competency))}</p>
            </div>
          </div>
        )}
      </article>
    );
  }
  return (
    <div className="report stack wrap-anywhere">
      <section className="panel report-summary">
        <div className="section-title flex-wrap">
          <div className="flex items-center flex-wrap gap-3">
            <h2>Kết quả luyện tập</h2>
            <span className="report-source">
              <Users size={15} />
              {data.source === "single" ? "Một giám khảo" : "Hội đồng"}
            </span>
          </div>
          <Link className="report-link" href="/dashboard">
            <LayoutDashboard size={16} />
            Xem tiến bộ
            <ArrowRight size={15} />
          </Link>
        </div>
        <div
          className="report-stats"
          role="group"
          aria-label="Tổng quan năng lực"
        >
          <div>
            <span>
              <ListChecks />
            </span>
            <div>
              <b>
                {scored.length}/{data.scores.length}
              </b>
              <p>Đã chấm</p>
            </div>
          </div>
          <div>
            <span>
              <Award />
            </span>
            <div>
              <b>{data.strengths.length}</b>
              <p>Điểm mạnh</p>
            </div>
          </div>
          <div>
            <span>
              <Target />
            </span>
            <div>
              <b>{data.clarification.length}</b>
              <p>Cần luyện thêm</p>
            </div>
          </div>
        </div>
      </section>
      <section className="panel report-skills">
        <h2 className="flex gap-2 items-center">
          <ChartNoAxesColumn size={20} />
          Đánh giá theo năng lực
        </h2>
        {scored.map(renderSkill)}
        {pending.length > 0 && (
          <details className="pending-skills" open={!scored.length}>
            <summary>
              Chưa đủ bằng chứng ({pending.length})<ChevronDown size={18} />
            </summary>
            {pending.map(renderSkill)}
          </details>
        )}
      </section>
      {data.coding_evaluation && (
        <CodingEvaluationSection
          evaluation={data.coding_evaluation}
          retrying={retryingCoding}
          onRetry={onRetryCoding}
        />
      )}
      {answers.length > 0 && (
        <section className="panel stack wrap-anywhere">
          <div className="section-title flex-wrap">
            <div>
              <h2>Phản hồi chi tiết từng câu hỏi</h2>
            </div>
          </div>
          <div className="stack">
            {answers.map((ans, idx) => (
              <AnswerCoachingCard
                key={ans.question_id}
                item={ans}
                index={idx}
                competencyName={name(ans.competency_id)}
              />
            ))}
          </div>
        </section>
      )}

      {improvementPlan.length > 0 && (
        <section className="panel stack">
          <div className="section-title flex-wrap">
            <div>
              <span className="cand-eyebrow">Đã lưu vào bộ nhớ dài hạn</span>
              <h2>Kế hoạch cải thiện cho phiên tiếp theo</h2>
            </div>
            <Link href="/dashboard" className="primary">
              Mở Dashboard tiến bộ
              <ArrowRight size={15} />
            </Link>
          </div>
          <ol className="cand-plan-steps">
            {improvementPlan.map((step, idx) => (
              <li key={step}>
                <span className="cand-step-num">
                  {String(idx + 1).padStart(2, "0")}
                </span>
                <p>{step}</p>
              </li>
            ))}
          </ol>
        </section>
      )}
    </div>
  );
}

export function Evaluation({ session }: { session: Session }) {
  const id = session.session_id;
  const { result, setResult, error, setError } = useFeedback(id);
  const [pending, setPending] = useState<
    "grading" | "coding" | "loading" | null
  >(null);
  const busy = pending !== null;

  async function showReport(
    source: Feedback["source"],
    action: NonNullable<typeof pending>,
  ) {
    setPending(action);
    setError("");
    try {
      if (action !== "loading") {
        const method =
          action === "coding"
            ? "coding/evaluate"
            : source === "single"
              ? "grading"
              : "council";
        await api("interviews/" + id + "/" + method, "POST", {});
      }
      const data = await loadFeedback(id, source);
      if (!data) throw new Error("Chưa có kết quả. Vui lòng tải lại trang.");
      setResult(data);
    } catch (err) {
      setError(message(err));
    } finally {
      setPending(null);
    }
  }

  return (
    <div className="stack">
      <section className="panel stack">
        {!result && <h2>Buổi phỏng vấn đã kết thúc</h2>}
        {error && (
          <p role="alert">
            {error} <button onClick={() => location.reload()}>Tải lại</button>
          </p>
        )}
        {result === undefined && !error && <p>Đang tải kết quả…</p>}
        {result === null && (
          <p>Chọn cách chấm để nhận phản hồi từng câu và cập nhật Dashboard.</p>
        )}
        {result !== undefined && (
          <>
            {!result?.available_sources?.includes("council") && (
              <p>
                Hội đồng đối chiếu nhiều đánh giá độc lập và có thể tốn thêm
                thời gian, chi phí.
              </p>
            )}
            <div
              className="flex gap-3 flex-wrap"
              role="group"
              aria-label="Cách chấm"
            >
              {(["single", "council"] as const).map((source) => {
                const selected = source === result?.source;
                const saved =
                  selected || result?.available_sources?.includes(source);
                const label =
                  source === "single" ? "Một giám khảo" : "Hội đồng";
                const grade =
                  source === "single"
                    ? "Chấm theo rubric"
                    : "Chấm bằng hội đồng";
                return (
                  <button
                    key={source}
                    disabled={busy || selected}
                    className={
                      selected || (!result && source === "single")
                        ? "primary"
                        : "secondary"
                    }
                    aria-pressed={saved ? selected : undefined}
                    onClick={() =>
                      showReport(source, saved ? "loading" : "grading")
                    }
                  >
                    {saved ? label : grade}
                  </button>
                );
              })}
            </div>
          </>
        )}
        {pending === "grading" && (
          <p role="status">Đang đối chiếu các câu trả lời…</p>
        )}
        {pending === "loading" && <p role="status">Đang tải kết quả…</p>}
      </section>
      {result && (
        <Report
          key={result.source}
          data={result}
          session={session}
          retryingCoding={busy}
          onRetryCoding={() => void showReport(result.source, "coding")}
        />
      )}
    </div>
  );
}
