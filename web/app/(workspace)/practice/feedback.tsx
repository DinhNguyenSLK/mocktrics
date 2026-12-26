import { useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  LayoutDashboard,
  Sparkles,
} from "lucide-react";
import { api, message, types } from "@/lib/api";
import { useWorkspace } from "@/lib/workspace";
import type { AnswerFeedback, Feedback, Session } from "./types";

function AnswerCoachingCard({
  item,
  index,
  competencyName,
}: {
  item: AnswerFeedback;
  index: number;
  competencyName: string;
}) {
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

      <details className="coach-sample">
        <summary className="cursor-pointer font-semibold text-indigo-700 flex items-center gap-2">
          <BookOpen size={15} />
          {item.star_sample
            ? "Xem câu trả lời mẫu tốt hơn theo khung STAR"
            : "Xem hướng trả lời mẫu tốt hơn"}
        </summary>
        {item.star_sample ? (
          <div className="coach-star-grid">
            {(
              [
                ["S", "Situation · Bối cảnh", item.star_sample.situation],
                ["T", "Task · Nhiệm vụ", item.star_sample.task],
                ["A", "Action · Hành động", item.star_sample.action],
                ["R", "Result · Kết quả", item.star_sample.result],
              ] as const
            ).map(([letter, heading, body]) => (
              <div key={letter} className="coach-star-cell">
                <span className="coach-star-letter">{letter}</span>
                <div>
                  <strong>{heading}</strong>
                  <p>{body}</p>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <p className="whitespace-pre-wrap mt-3 text-sm leading-relaxed text-slate-700">
            {item.sample_answer}
          </p>
        )}
      </details>
    </article>
  );
}

function Report({ data, session }: { data: Feedback; session: Session }) {
  const { catalog } = useWorkspace();
  const name = (id: string) =>
    catalog.competencies[id] ?? id.split(".").pop()!.replaceAll("_", " ");
  const answers = data.answers ?? [];
  const improvementPlan = data.improvement_plan ?? [];

  return (
    <div className="stack">
      <section className="panel stack wrap-anywhere">
        <div className="section-title flex-wrap">
          <h2>Kết quả luyện tập</h2>
          <div className="flex items-center gap-2 flex-wrap">
            <span className="pill">
              {data.source === "single" ? "Một giám khảo" : "Hội đồng"}
            </span>
            <Link href="/dashboard" className="secondary !min-h-9 !py-1.5 !px-3 text-xs">
              <LayoutDashboard size={14} />
              Xem Dashboard tiến bộ
            </Link>
          </div>
        </div>
        {data.strengths.length > 0 && (
          <p>
            <strong>Điểm mạnh</strong> · {data.strengths.map(name).join(", ")}
          </p>
        )}
        {data.clarification.length > 0 && (
          <p>
            <strong>Cần luyện thêm</strong> ·{" "}
            {data.clarification.map(name).join(", ")}
          </p>
        )}
        {data.scores.map(({ competency, score, turns, review }) => (
          <article key={competency} className="border-t border-slate-200 pt-4">
            <div className="flex items-center justify-between gap-4">
              <h3>{name(competency)}</h3>
              <strong className="text-indigo-700">
                {score === null ? "Chưa đủ bằng chứng" : score + "/5"}
              </strong>
            </div>
            {score !== null && (
              <progress
                className="w-full h-2 accent-indigo-600"
                aria-label={name(competency)}
                value={score}
                max={5}
              />
            )}
            {review && (
              <p className="muted">Cần xem lại bằng chứng trước khi kết luận.</p>
            )}
            {turns.map((id) => (
              <details key={id} className="mt-2">
                <summary className="cursor-pointer text-indigo-700">
                  Xem câu trả lời lượt {id}
                </summary>
                <p>
                  {session.transcript.find((t) => t.turn === id)?.answer ??
                    "Không có câu trả lời"}
                </p>
              </details>
            ))}
            {data.next_questions[competency] && (
              <p className="mt-3 rounded-xl bg-indigo-50 p-4">
                <strong>Gợi ý luyện tập</strong> ·{" "}
                {data.next_questions[competency].replace(
                  competency,
                  name(competency),
                )}
              </p>
            )}
          </article>
        ))}
      </section>

      {answers.length > 0 && (
        <section className="panel stack wrap-anywhere">
          <div className="section-title flex-wrap">
            <div>
              <span className="cand-eyebrow">
                <Sparkles size={13} aria-hidden />
                Phân tích bám sát câu trả lời
              </span>
              <h2>Phản hồi chi tiết từng câu hỏi</h2>
            </div>
            <span className="pill">{answers.length} câu</span>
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

async function loadFeedback(id: string): Promise<Feedback | null> {
  const response = await fetch("/api/practice/" + id + "/feedback", {
    cache: "no-store",
  });
  if (response.status === 404) return null;
  if (!response.ok) throw new Error("Chưa thể tải kết quả luyện tập.");
  return response.json();
}
export function Evaluation({ session }: { session: Session }) {
  const [result, setResult] = useState<Feedback | null>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const id = session.session_id;
  useEffect(() => {
    let active = true;
    loadFeedback(id)
      .then((value) => {
        if (active) setResult(value);
      })
      .catch((err) => {
        if (active) setError(message(err));
      });
    return () => {
      active = false;
    };
  }, [id]);
  async function grade(method: "grading" | "council") {
    setBusy(true);
    setError("");
    try {
      await api("interviews/" + id + "/" + method, "POST", {});
      const data = await loadFeedback(id);
      if (!data) throw new Error("Chưa có kết quả. Vui lòng tải lại trang.");
      setResult(data);
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }
  if (result) return <Report data={result} session={session} />;
  return (
    <section className="panel stack">
      <h2>Buổi phỏng vấn đã kết thúc</h2>
      {error && (
        <p role="alert">
          {error} <button onClick={() => location.reload()}>Tải lại</button>
        </p>
      )}
      {result === null ? (
        <>
          <p>
            Chọn cách chấm để nhận phản hồi chi tiết từng câu, câu trả lời mẫu
            và cập nhật bộ nhớ dài hạn trên Dashboard. Hội đồng đối chiếu nhiều
            đánh giá độc lập và có thể tốn thêm thời gian, chi phí.
          </p>
          <div className="flex gap-3 flex-wrap">
            <button
              disabled={busy}
              className="primary"
              onClick={() => grade("grading")}
            >
              Chấm theo rubric
            </button>
            <button
              disabled={busy}
              className="secondary"
              onClick={() => grade("council")}
            >
              Chấm bằng hội đồng
            </button>
          </div>
          {busy && <p role="status">Đang đối chiếu các câu trả lời…</p>}
        </>
      ) : (
        !error && <p>Đang tải kết quả…</p>
      )}
    </section>
  );
}
