export type Difficulty = "easy" | "medium" | "hard";

export type Guard =
  | "clean"
  | "short"
  | "empty"
  | "off_topic"
  | "unknown"
  | "injection"
  | "timeout";

export type DecisionAction =
  | "start"
  | "follow_up"
  | "clarify"
  | "next_question"
  | "next_section"
  | "end";

export type Phase = "intro" | "interview" | "coding" | "wrap_up_offer" | "ended";

export type ChatRole = "assistant" | "user";

export type ChatKind =
  | "greeting"
  | "question"
  | "follow_up"
  | "clarify"
  | "answer"
  | "blocked"
  | "coding_invite"
  | "coding_result"
  | "coding_explain_prompt"
  | "coding_explain_answer"
  | "wrap_up_offer"
  | "recovery_start"
  | "system_notice"
  | "end";

export type CodingCardStatus = "pending" | "active" | "submitted" | "completed";

export type ChatMessage = {
  id: string;
  role: ChatRole;
  kind: ChatKind;
  text: string;
  at: number;
  referenced_answer_span?: string | null;
  coding_task_title?: string | null;
  coding_language?: string | null;
  coding_status?: CodingCardStatus | null;
};

export type TurnDecision = {
  action?: DecisionAction;
  reason?: string;
  utterance: string;
  referenced_answer_span?: string | null;
  answer_kind?: string | null;
  blocked?: boolean;
};

export type Turn = {
  turn: number;
  at?: number;
  competency_id?: string;
  question_id?: string;
  prompt: string;
  answer: string | null;
  guard?: Guard;
  decision?: TurnDecision;
};

export type SectionStatus = {
  index: number;
  competency_id: string;
  question_count: number;
  answered_questions: number;
  time_budget_min: number;
  remaining_seconds: number;
  status: "pending" | "active" | "completed" | "timeout";
};

export type InterviewRound =
  | "full_loop"
  | "hr_behavioral"
  | "technical_qa"
  | "live_coding";

export type Session = {
  session_id: string;
  version: number;
  consent_at: number;
  phase?: Phase;
  status: "active" | "paused" | "ended" | "expired";
  turn: number | null;
  can_skip?: boolean;
  coding_active: boolean;
  coding_enabled?: boolean;
  coding_completed?: boolean;
  coding_pending?: boolean;
  coding_budget_min?: number;
  coding_difficulty?: Difficulty | null;
  coding_explain_index?: number | null;
  coding_explain_prompt?: string | null;
  interview_round?: string;
  max_follow_ups?: number;
  section_index?: number | null;
  question_id?: string | null;
  question_text?: string | null;
  competency_id?: string | null;
  question_number?: number | null;
  total_questions?: number;
  follow_ups?: number;
  remaining_seconds: number;
  section_remaining_seconds: number;
  resume_until: number | null;
  sections?: SectionStatus[];
  chat?: ChatMessage[];
  decision: TurnDecision;
  transcript: Turn[];
};

export type SectionPreview = {
  competency_id: string;
  name: string;
  question_count: number;
  time_budget_min: number;
  gap_to_probe: boolean;
};

export type DifficultyOption = {
  difficulty: Difficulty;
  task_count: number;
  default_minutes: number;
};

export type CodingPreview = {
  enabled: boolean;
  difficulty: Difficulty;
  allocated_minutes: number;
  eligible_count: number;
  options: DifficultyOption[];
};

export type PracticePreview = {
  role: "backend" | "frontend";
  level: "intern" | "junior";
  total_duration_min: number;
  oral_duration_min: number;
  total_questions: number;
  can_start: boolean;
  memory_applied?: boolean;
  memory_weak_competencies?: string[];
  sections: SectionPreview[];
  uncovered_competencies: string[];
  warnings: string[];
  coding: CodingPreview;
};

export type StrengthItem = {
  turn_id: number;
  quote: string;
  signal_id?: string | null;
  note: string;
};

export type MissingItem = {
  signal_id: string;
  signal_text: string;
  weight: "core" | "bonus";
};

export type StarSample = {
  situation: string;
  task: string;
  action: string;
  result: string;
};

export type AnswerFeedback = {
  question_id: string;
  competency_id: string;
  question_type: "technical" | "behavioral" | "situational";
  question_text: string;
  turns: number[];
  strengths: StrengthItem[];
  missing: MissingItem[];
  sample_answer: string;
  star_sample?: StarSample | null;
};

export type CodingResults = {
  passed: number;
  failed: number;
  errors: number;
  timeout: number;
  stdout_truncated: boolean;
  runtime_ms: number;
};

export type CodingExplanation = {
  line: number;
  prompt: string;
  aspect?: "complexity" | "edge_case" | "improvement" | null;
  excerpt?: string | null;
  answer?: string | null;
};

export type ExplanationReview = {
  index: number;
  line: number;
  aspect: "complexity" | "edge_case" | "improvement";
  verdict: "strong" | "partial" | "weak" | "missing";
  feedback: string;
};

export type CodingEvaluation = {
  status: "graded" | "sandbox_unavailable";
  task_id: string;
  task_title: string;
  language: "python" | "javascript";
  public: CodingResults;
  hidden: CodingResults | null;
  hidden_total: number | null;
  runtime_ms: number;
  code_quality_summary: string;
  code_strengths: string[];
  code_improvements: string[];
  complexity_note: string;
  explanations: ExplanationReview[];
  system_error_message: string | null;
  skill_name: string;
  graded_at: number;
};

export type Feedback = {
  source: "single" | "council";
  available_sources: Feedback["source"][];
  scores: {
    competency: string;
    score: number | null;
    review: boolean;
    turns: number[];
  }[];
  strengths: string[];
  clarification: string[];
  next_questions: Record<string, string>;
  answers?: AnswerFeedback[];
  improvement_plan?: string[];
  weak_competencies?: string[];
  coding_evaluation?: CodingEvaluation | null;
};

export type SessionRecord = {
  session_id: string;
  date: string;
  role: "backend" | "frontend";
  scores: Record<string, number>;
};

export type CandidateMemory = {
  candidate_id: string;
  target_role: "backend" | "frontend";
  target_level: "intern" | "junior" | null;
  weak_competencies: string[];
  sessions: SessionRecord[];
  improvement_plans: Partial<Record<"backend" | "frontend", string[]>>;
  updated_at: number;
  retention_until: number;
};

export type MemoryView = {
  memory: CandidateMemory | null;
  retention_days: number;
};

export type FrequencyBucket = { label: string; count: number };
export type ActivityDay = { date: string; count: number };
export type SessionTrendPoint = {
  session_id: string;
  date: string;
  role: "backend" | "frontend";
  average_score: number | null;
  scores: Record<string, number>;
};
export type CompetencyPoint = {
  competency_id: string;
  name: string;
  latest_score: number;
  previous_score: number | null;
  is_weak: boolean;
  sessions_count: number;
};
export type DashboardData = {
  memory: CandidateMemory | null;
  retention_days: number;
  readiness_score?: number | null;
  total_sessions: number;
  graded_sessions: number;
  average_score: number | null;
  score_delta: number | null;
  streak_days: number;
  longest_streak?: number;
  sessions_this_week: number;
  weekly_frequency: FrequencyBucket[];
  activity_days: ActivityDay[];
  session_trend: SessionTrendPoint[];
  competency_radar: CompetencyPoint[];
  recent_sessions: PracticeRecord[];
};

export type PracticeRecord = Pick<
  Session,
  "session_id" | "consent_at" | "status"
> & {
  role: string;
  level: string;
  duration_min: number;
  personalized: boolean;
  interview_round?: string;
  has_coding_submission?: boolean;
  feedback: Feedback | null;
};

export type CodingSubmissionDetail = {
  task_id: string;
  task_title: string;
  language: string;
  code: string;
  public_passed: number;
  public_failed: number;
  public_errors: number;
  public_timeout: number;
  hidden_passed: number | null;
  hidden_total: number | null;
  runtime_ms: number;
  explanations?: CodingExplanation[];
  evaluation?: CodingEvaluation | null;
};

export type SessionDetail = {
  session_id: string;
  role: "backend" | "frontend";
  level: "intern" | "junior";
  duration_min: number;
  consent_at: number;
  status: "active" | "paused" | "ended" | "expired";
  personalized: boolean;
  interview_round: string;
  transcript: Turn[];
  coding: CodingSubmissionDetail | null;
  feedback: Feedback | null;
};

export type AnswerMistake = {
  session_id: string;
  session_date: number;
  role: "backend" | "frontend";
  question_id: string;
  competency_id: string;
  competency_name: string;
  question_text: string;
  score: number | null;
  missing_signals: string[];
  sample_answer: string;
};

export type CodingMistake = {
  source: "interview" | "drill";
  session_id: string | null;
  task_id: string;
  task_title: string;
  language: string;
  passed: number;
  failed: number;
  errors: number;
  timeout: number;
  failed_cases: string[];
  code: string;
  created_at: number;
};

export type MistakesView = {
  answer_mistakes: AnswerMistake[];
  coding_mistakes: CodingMistake[];
};

export const dateTime = (seconds: number) =>
  new Date(seconds * 1000).toLocaleString("vi-VN", {
    dateStyle: "medium",
    timeStyle: "short",
  });
