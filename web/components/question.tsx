import { Question, label, types } from "@/lib/api";
import { Modal } from "./controls";
import { Clock3, ChevronRight } from "lucide-react";
export function QuestionRow({
  q,
  skill,
  open,
}: {
  q: Question;
  skill: string;
  open: () => void;
}) {
  return (
    <button className="question" onClick={open}>
      <span className="flex gap-2 flex-wrap items-center">
        <span className={"tag " + q.role}>{label(q.role)}</span>
        <b>{label(q.level)}</b>
        <span>·</span>
        {skill}
      </span>
      <strong>{q.text}</strong>
      <span className="flex items-center flex-wrap gap-2">
        {types[q.type]} <span>·</span> Độ khó {q.difficulty} <span>·</span>
        <Clock3 size={14} />
        {q.est_minutes} phút
      </span>
      <ChevronRight size={18} className="next" />
    </button>
  );
}
export function Detail({ q, close }: { q: Question; close: () => void }) {
  return (
    <Modal title="Chi tiết câu hỏi" close={close}>
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className={"tag " + q.role}>{label(q.role)}</span>
        {label(q.level)} · {types[q.type]} · {q.est_minutes} phút
      </div>
      <p className="detail">{q.text}</p>
      <h3>Gợi ý hỏi sâu</h3>
      <ol>
        {q.follow_up_hints.map((hint, i) => (
          <li key={i}>{hint}</li>
        ))}
      </ol>
      <p className="muted text-xs">{q.question_id}</p>
    </Modal>
  );
}
