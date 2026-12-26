import { useEffect, useState } from "react";
import { api, message } from "@/lib/api";
import { useWorkspace } from "@/lib/workspace";

type Score = {
  competency: string;
  score: number | null;
  turns: number[];
  rubrics: string[];
  review: boolean;
};
type Report = {
  report: {
    source: string;
    model_version: string;
    recommend_level: string;
    scores: Score[];
    flags: string[];
    strengths: string[];
    next_questions: Record<string, string>;
  };
  transcript: { turn: number; prompt: string; answer: string | null }[];
};
const levels: Record<string, string> = {
  strong: "Tốt",
  weak: "Yếu",
  moderate: "Trung bình",
  insufficient: "Chưa đủ bằng chứng",
};
export const choices: Record<string, string> = {
  advance: "Vào vòng sau",
  hold: "Tạm giữ",
  reject: "Từ chối",
};

export function Review({
  path,
  pending,
  onSaved,
}: {
  path: string;
  pending: boolean;
  onSaved: () => void;
}) {
  const { catalog } = useWorkspace();
  const [data, setData] = useState<Report>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let active = true;
    api<Report>(path + "/report")
      .then((r) => {
        if (active) setData(r);
      })
      .catch((e) => {
        if (active) setError(message(e));
      });
    return () => {
      active = false;
    };
  }, [path]);
  async function decide(form: HTMLFormElement) {
    const payload = Object.fromEntries(new FormData(form));
    if (
      !confirm(
        "Xác nhận quyết định cuối cùng “" +
          choices[String(payload.decision)] +
          "”? Bạn không thể sửa sau khi lưu.",
      )
    )
      return;
    setBusy(true);
    try {
      await api(path + "/decision", "POST", payload);
      onSaved();
    } catch (e) {
      setError(message(e));
      setBusy(false);
    }
  }
  if (!data) return <p>{error || "Đang tải báo cáo…"}</p>;
  const { report, transcript } = data;
  return (
    <section className="stack">
      <header>
        <h2>Báo cáo phỏng vấn · {levels[report.recommend_level]}</h2>
        <p className="muted">
          {report.source === "single" ? "Một giám khảo" : "Hội đồng"} ·{" "}
          {report.model_version} ·{" "}
          {report.scores.filter((s) => s.score !== null).length}/
          {report.scores.length} năng lực có điểm
        </p>
      </header>
      {report.flags.includes("needs_human_review") && (
        <p role="alert">Có năng lực cần đối chiếu thủ công.</p>
      )}
      {report.flags.includes("injection_attempt") && (
        <p role="alert">Đã chặn chỉ dẫn đáng ngờ trong câu trả lời.</p>
      )}
      <div className="divide-y divide-slate-200">
        {report.scores.map((s) => {
          const name = catalog.competencies[s.competency] || s.competency;
          return (
            <details className="py-3" key={s.competency}>
              <summary className="cursor-pointer">
                <strong>{name}</strong> ·{" "}
                {s.score === null ? "Thiếu bằng chứng" : s.score + "/5"} ·{" "}
                {s.review
                  ? "Cần xem lại"
                  : report.strengths.includes(s.competency)
                    ? "Điểm mạnh"
                    : "Cần làm rõ"}
              </summary>
              {s.rubrics.length > 0 && (
                <p className="muted">Rubric {s.rubrics.join(", ")}</p>
              )}
              {s.turns.map((id) => (
                <p className="border-l-2 border-indigo-500 pl-3 my-3" key={id}>
                  Lượt {id} · {transcript.find((t) => t.turn === id)?.answer}
                </p>
              ))}
              {report.next_questions[s.competency] && (
                <p>
                  Gợi ý vòng sau ·{" "}
                  {report.next_questions[s.competency].replace(
                    s.competency,
                    name,
                  )}
                </p>
              )}
            </details>
          );
        })}
      </div>
      <details>
        <summary className="cursor-pointer font-semibold">
          Biên bản phỏng vấn ({transcript.length} lượt)
        </summary>
        {transcript.map((t) => (
          <div key={t.turn} className="mt-3">
            <strong>
              {t.turn}. {t.prompt}
            </strong>
            <p>{t.answer || "Không có câu trả lời"}</p>
          </div>
        ))}
      </details>
      {pending && (
        <form
          className="stack border-t border-slate-200 pt-5"
          onSubmit={(e) => {
            e.preventDefault();
            void decide(e.currentTarget);
          }}
        >
          <h2>Chờ quyết định của nhà tuyển dụng</h2>
          <label>
            Quyết định cuối cùng
            <select required name="decision" defaultValue="">
              <option value="" disabled>
                Chọn sau khi xem báo cáo
              </option>
              {Object.entries(choices).map(([v, label]) => (
                <option key={v} value={v}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label>
            Ghi chú
            <textarea
              className="border border-slate-300 rounded-lg p-3"
              name="note"
              required
            />
          </label>
          {error && <p role="alert">{error}</p>}
          <button className="primary" disabled={busy}>
            Xác nhận và ghi nhật ký
          </button>
        </form>
      )}
    </section>
  );
}
