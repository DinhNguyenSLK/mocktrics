import type { Guard, Session, Turn } from "./types";

export const MAX_FOLLOW_UPS = 2;

export type QuestionStatus = "completed" | "skipped" | "timeout";

export type QuestionGroup = {
  index: number;
  questionId: string;
  competencyId: string | null;
  originalPrompt: string;
  turns: Turn[];
  status: QuestionStatus;
};

export type InterviewViewModel = {
  pinnedQuestion: string;
  currentQuestionNumber: number;
  totalQuestions: number | null;
  currentCompetencyId: string | null;
  followUps: number;
  currentTurns: Turn[];
  previousGroups: QuestionGroup[];
  justAdvanced: boolean;
};

export function formatClock(totalSeconds: number): string {
  const clamped = Math.max(0, Math.floor(totalSeconds));
  const hours = Math.floor(clamped / 3600);
  const minutes = Math.floor((clamped % 3600) / 60);
  const seconds = clamped % 60;
  if (hours > 0) {
    return `${hours}:${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`;
  }
  return `${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`;
}

export function topicLabel(
  competencyId: string | null | undefined,
  competencies: Record<string, string>,
): string {
  if (!competencyId) return "Phỏng vấn kỹ thuật";
  if (competencies[competencyId]) return competencies[competencyId];
  const tail = competencyId.split(".").pop() ?? competencyId;
  return tail
    .split("_")
    .filter(Boolean)
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}

export function guardBadge(
  guard?: Guard,
): { label: string; tone: "neutral" | "warn" | "danger" } | null {
  switch (guard) {
    case "short":
      return { label: "Cần thêm chi tiết", tone: "warn" };
    case "off_topic":
      return { label: "Chưa sát trọng tâm", tone: "warn" };
    case "injection":
      return { label: "Nội dung đã lọc", tone: "danger" };
    case "unknown":
      return { label: "Đã bỏ qua", tone: "neutral" };
    case "timeout":
      return { label: "Hết thời gian phần", tone: "neutral" };
    default:
      return null;
  }
}

function resolveGroupStatus(turns: Turn[]): QuestionStatus {
  const last = turns[turns.length - 1];
  if (last?.guard === "timeout") return "timeout";
  if (turns.every((turn) => turn.guard === "unknown")) return "skipped";
  return "completed";
}

function groupByQuestion(turns: Turn[]): QuestionGroup[] {
  const groups: QuestionGroup[] = [];
  const byKey = new Map<string, QuestionGroup>();

  for (const turn of turns) {
    const key = turn.question_id ?? `turn-${turn.turn}`;
    let group = byKey.get(key);
    if (!group) {
      group = {
        index: groups.length + 1,
        questionId: key,
        competencyId: turn.competency_id ?? null,
        originalPrompt: turn.prompt,
        turns: [],
        status: "completed",
      };
      byKey.set(key, group);
      groups.push(group);
    }
    group.turns.push(turn);
  }

  for (const group of groups) {
    group.status = resolveGroupStatus(group.turns);
  }
  return groups;
}

export function buildInterviewViewModel(session: Session): InterviewViewModel {
  const open = session.status === "active" || session.status === "paused";
  const activeQuestionId = open ? (session.question_id ?? null) : null;
  const allGroups = groupByQuestion(session.transcript);

  const currentGroup = activeQuestionId
    ? allGroups.find((group) => group.questionId === activeQuestionId)
    : undefined;

  const previousGroups = activeQuestionId
    ? allGroups
        .filter((group) => group.questionId !== activeQuestionId)
        .map((group, idx) => ({ ...group, index: idx + 1 }))
    : allGroups;

  const currentTurns = currentGroup?.turns ?? [];
  const pinnedQuestion =
    session.question_text ??
    currentGroup?.originalPrompt ??
    session.decision.utterance;

  const currentQuestionNumber =
    session.question_number ?? previousGroups.length + 1;
  const totalQuestions =
    session.total_questions && session.total_questions > 0
      ? session.total_questions
      : null;
  const currentCompetencyId =
    session.competency_id ?? currentGroup?.competencyId ?? null;
  const followUps = session.follow_ups ?? currentTurns.length;
  const action = session.decision.action;
  const justAdvanced =
    open &&
    currentTurns.length === 0 &&
    previousGroups.length > 0 &&
    (action === "next_question" || action === "next_section" || !action);

  return {
    pinnedQuestion,
    currentQuestionNumber,
    totalQuestions,
    currentCompetencyId,
    followUps,
    currentTurns,
    previousGroups,
    justAdvanced,
  };
}
