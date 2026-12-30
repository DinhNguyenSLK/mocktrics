import {
  CheckCircle2,
  ChevronDown,
  Clock,
  History,
  MessageSquare,
  SkipForward,
  Sparkles,
} from "lucide-react";
import { type QuestionGroup, type QuestionStatus, topicLabel } from "./model";

const statusMeta: Record<
  QuestionStatus,
  { label: string; className: string; icon: typeof CheckCircle2 }
> = {
  completed: {
    label: "Đã hoàn thành",
    className: "interview-badge-done",
    icon: CheckCircle2,
  },
  skipped: {
    label: "Đã bỏ qua",
    className: "interview-badge-skip",
    icon: SkipForward,
  },
  timeout: {
    label: "Hết giờ phần",
    className: "interview-badge-timeout",
    icon: Clock,
  },
};

type Props = {
  groups: QuestionGroup[];
  competencies: Record<string, string>;
  expandedIds: Set<string>;
  onToggleGroup: (questionId: string) => void;
  onToggleAll: () => void;
  title?: string;
};

export function QuestionHistory({
  groups,
  competencies,
  expandedIds,
  onToggleGroup,
  onToggleAll,
  title = "Lịch sử các câu đã qua",
}: Props) {
  if (!groups.length) return null;

  const totalTurns = groups.reduce((sum, group) => sum + group.turns.length, 0);
  const allOpen = groups.every((group) => expandedIds.has(group.questionId));

  return (
    <section
      id="interview-history"
      className="interview-history-panel"
      aria-label={title}
    >
      <div className="interview-history-head">
        <div className="flex items-center gap-2.5 flex-wrap">
          <span className="interview-history-icon" aria-hidden>
            <History size={16} />
          </span>
          <h2>{title}</h2>
          <span className="pill">
            {groups.length} câu · {totalTurns} lượt
          </span>
        </div>
        <button
          type="button"
          className="interview-ghost-btn"
          onClick={onToggleAll}
        >
          {allOpen ? "Thu gọn tất cả" : "Mở tất cả"}
        </button>
      </div>

      <div className="interview-history-list">
        {groups.map((group) => {
          const open = expandedIds.has(group.questionId);
          const badge = statusMeta[group.status];
          const StatusIcon = badge.icon;
          const topic = topicLabel(group.competencyId, competencies);

          return (
            <article
              key={group.questionId}
              id={`history-q-${group.questionId}`}
              className="interview-history-item"
              data-open={open || undefined}
            >
              <button
                type="button"
                className="interview-history-trigger"
                aria-expanded={open}
                onClick={() => onToggleGroup(group.questionId)}
              >
                <div className="min-w-0 flex-1 text-left">
                  <div className="flex items-center gap-2 flex-wrap mb-1.5">
                    <span className="interview-q-chip">Câu {group.index}</span>
                    <span className="interview-topic-chip">{topic}</span>
                    <span className={`interview-status-chip ${badge.className}`}>
                      <StatusIcon size={12} />
                      {badge.label}
                    </span>
                    <span className="interview-turn-count">
                      <MessageSquare size={12} />
                      {group.turns.length} lượt
                    </span>
                  </div>
                  <p className="interview-history-preview">
                    {group.originalPrompt}
                  </p>
                </div>
                <ChevronDown
                  size={18}
                  className={`interview-chevron ${open ? "rotate-180" : ""}`}
                />
              </button>

              {open && (
                <div className="interview-history-body">
                  <div className="interview-history-origin">
                    <span className="interview-origin-label">Câu hỏi gốc</span>
                    <p className="whitespace-pre-wrap wrap-anywhere">
                      {group.originalPrompt}
                    </p>
                  </div>

                  <div className="interview-history-turns">
                    {group.turns.map((turn) => {
                      const followUp =
                        turn.decision &&
                        (turn.decision.action === "follow_up" ||
                          turn.decision.action === "clarify")
                          ? turn.decision
                          : null;

                      return (
                        <div key={turn.turn} className="interview-history-pair">
                          <div className="interview-bubble-user compact">
                            <div className="interview-bubble-meta">
                              <span>Bạn · Lượt {turn.turn}</span>
                            </div>
                            <p className="whitespace-pre-wrap wrap-anywhere">
                              {turn.answer || "Không có câu trả lời"}
                            </p>
                          </div>

                          {followUp && (
                            <div className="interview-bubble-ai compact">
                              <div className="interview-bubble-meta">
                                <Sparkles size={13} />
                                <span>
                                  {followUp.action === "clarify"
                                    ? "Làm rõ thêm"
                                    : "Câu hỏi xoáy"}
                                </span>
                              </div>
                              {followUp.referenced_answer_span && (
                                <blockquote className="interview-quote">
                                  “{followUp.referenced_answer_span}”
                                </blockquote>
                              )}
                              <p className="whitespace-pre-wrap wrap-anywhere">
                                {followUp.utterance}
                              </p>
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}
            </article>
          );
        })}
      </div>
    </section>
  );
}
