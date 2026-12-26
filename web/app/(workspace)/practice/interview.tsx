import {
  useState,
  useEffect,
  useCallback,
  useRef,
  type FormEvent,
  type KeyboardEvent,
} from "react";
import Link from "next/link";
import {
  AlertTriangle,
  BookMarked,
  CheckCircle2,
  Clock as ClockIcon,
  CodeXml,
  Flag,
  FlagOff,
  History,
  MessageSquareText,
  Mic,
  MicOff,
  Pause,
  Pin,
  Play,
  Send,
  ShieldCheck,
  SkipForward,
  Sparkles,
  Timer,
} from "lucide-react";
import { api, difficulties, message } from "@/lib/api";
import { useWorkspace } from "@/lib/workspace";
import { Modal } from "@/components/controls";
import { ReportIssueModal } from "@/components/report-issue";
import { Coding } from "./coding";
import { Evaluation } from "./feedback";
import { QuestionHistory } from "./history-drawer";
import {
  MAX_FOLLOW_UPS,
  buildInterviewViewModel,
  formatClock,
  guardBadge,
  topicLabel,
} from "./model";
import { useSpeechToText } from "./speech";
import { type Session, type Turn, type TurnDecision, dateTime } from "./types";

const MAX_ANSWER_LENGTH = 4000;

function Clock({
  session,
  refresh,
  busy,
}: {
  session: Session;
  refresh: () => Promise<void>;
  busy: boolean;
}) {
  const [elapsed, setElapsed] = useState(0);
  useEffect(() => {
    const started = Date.now();
    const timer = setInterval(
      () => setElapsed(Math.floor((Date.now() - started) / 1000)),
      1000,
    );
    return () => clearInterval(timer);
  }, []);

  const remaining = Math.max(0, Math.ceil(session.remaining_seconds) - elapsed);
  const sectionRemaining = Math.max(
    0,
    Math.ceil(session.section_remaining_seconds) - elapsed,
  );
  const due = !remaining || elapsed >= session.section_remaining_seconds;

  useEffect(() => {
    if (due && !busy) void refresh();
  }, [due, busy, refresh]);

  const urgent = Math.min(remaining, sectionRemaining);
  const tone =
    urgent <= 30
      ? "interview-timer-critical"
      : urgent <= 120
        ? "interview-timer-warn"
        : "interview-timer-ok";
  const showSection =
    !session.coding_active && sectionRemaining + 1 < remaining;

  return (
    <span className="inline-flex items-center gap-2 flex-wrap">
      <span className={`interview-timer ${tone}`}>
        <Timer size={15} aria-hidden />
        <span>Thời gian còn lại: {formatClock(remaining)}</span>
      </span>
      {showSection && (
        <span
          className="interview-subtimer"
          title="Thời gian còn lại cho chủ đề hiện tại"
        >
          Chủ đề: {formatClock(sectionRemaining)}
        </span>
      )}
    </span>
  );
}

function FollowUpDots({
  count,
  max = MAX_FOLLOW_UPS,
}: {
  count: number;
  max?: number;
}) {
  const limit = Math.max(1, max);
  const clamped = Math.min(limit, Math.max(0, count));
  const label =
    clamped === 0
      ? "Câu hỏi chính"
      : clamped >= limit
        ? `Hỏi xoáy ${clamped}/${limit} · Lượt cuối`
        : `Hỏi xoáy ${clamped}/${limit}`;
  return (
    <span className="interview-depth" title="Số lượt hỏi xoáy trong câu hiện tại">
      <span className="interview-dots" aria-hidden>
        {Array.from({ length: limit }, (_, index) => (
          <i key={index} className={index < clamped ? "filled" : ""} />
        ))}
      </span>
      <span>{label}</span>
    </span>
  );
}

function SoftThread({
  turns,
  decision,
  busy,
  justAdvanced,
  previousIndex,
  currentQuestionNumber,
  onInspectPrevious,
}: {
  turns: Turn[];
  decision: TurnDecision;
  busy: boolean;
  justAdvanced: boolean;
  previousIndex: number | null;
  currentQuestionNumber: number;
  onInspectPrevious: () => void;
}) {
  const threadRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const container = threadRef.current;
    if (container && (turns.length > 0 || busy)) {
      container.scrollTo({ top: container.scrollHeight, behavior: "smooth" });
    }
  }, [turns.length, busy, decision.utterance]);

  return (
    <div
      ref={threadRef}
      className="interview-thread"
      aria-live="polite"
      aria-label="Hội thoại trong câu hiện tại"
    >
      {justAdvanced && previousIndex !== null && (
        <div className="interview-transition" role="status">
          <CheckCircle2 size={15} className="shrink-0 text-indigo-600" />
          <span>
            Đã thu gọn{" "}
            <strong className="whitespace-nowrap">Câu {previousIndex}</strong>{" "}
            vào lịch sử · Chuyển sang{" "}
            <strong className="whitespace-nowrap">
              Câu {currentQuestionNumber}
            </strong>
          </span>
          <button
            type="button"
            className="interview-transition-link"
            onClick={onInspectPrevious}
          >
            Xem lại Câu {previousIndex}
          </button>
        </div>
      )}

      {turns.length === 0 && !busy ? (
        <div className="interview-thread-empty">
          <span className="interview-empty-icon" aria-hidden>
            <MessageSquareText size={20} />
          </span>
          <div>
            <strong>Sẵn sàng trả lời câu hỏi gốc ở trên</strong>
            <p>
              Trình bày hướng tiếp cận, đánh đổi kỹ thuật hoặc ví dụ thực tế.
              Nếu cần làm rõ thêm, AI sẽ hỏi xoáy ngay trong khung này mà vẫn
              giữ nguyên đề bài ở trên.
            </p>
          </div>
        </div>
      ) : turns.length > 0 ? (
        <div className="interview-messages">
          {turns.map((turn, index) => {
            const badge = guardBadge(turn.guard);
            const fallbackReply =
              index === turns.length - 1 &&
              (decision.action === "follow_up" || decision.action === "clarify")
                ? decision
                : null;
            const aiReply =
              turn.decision &&
              (turn.decision.action === "follow_up" ||
                turn.decision.action === "clarify")
                ? turn.decision
                : fallbackReply;

            return (
              <div key={turn.turn} className="interview-exchange">
                <div className="interview-row-user">
                  <div className="interview-bubble-user">
                    <div className="interview-bubble-meta">
                      <span>Bạn · Lượt {turn.turn}</span>
                      {badge && (
                        <span className={`interview-guard ${badge.tone}`}>
                          {badge.label}
                        </span>
                      )}
                    </div>
                    <p className="whitespace-pre-wrap wrap-anywhere">
                      {turn.answer || "Không có câu trả lời"}
                    </p>
                  </div>
                </div>

                {aiReply && (
                  <div className="interview-row-ai">
                    <span className="interview-ai-avatar" aria-hidden>
                      <Sparkles size={15} />
                    </span>
                    <div className="interview-bubble-ai">
                      <div className="interview-bubble-meta">
                        <span
                          className={
                            aiReply.action === "clarify"
                              ? "interview-ai-tag clarify"
                              : "interview-ai-tag"
                          }
                        >
                          {aiReply.action === "clarify"
                            ? "Yêu cầu làm rõ"
                            : "Câu hỏi xoáy"}
                        </span>
                      </div>
                      {aiReply.referenced_answer_span && (
                        <blockquote className="interview-quote">
                          <span>Trích từ câu trả lời của bạn:</span> “
                          {aiReply.referenced_answer_span}”
                        </blockquote>
                      )}
                      <p className="whitespace-pre-wrap wrap-anywhere">
                        {aiReply.utterance}
                      </p>
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      ) : null}

      {busy && (
        <div className="interview-row-ai" role="status">
          <span className="interview-ai-avatar" aria-hidden>
            <Sparkles size={15} />
          </span>
          <div className="interview-thinking">
            <span className="interview-typing" aria-hidden>
              <i />
              <i />
              <i />
            </span>
            <span>Đang đánh giá câu trả lời và chuẩn bị lượt tiếp theo…</span>
          </div>
        </div>
      )}
    </div>
  );
}

function Composer({
  isFollowUp,
  busy,
  suspended,
  onSend,
}: {
  isFollowUp: boolean;
  busy: boolean;
  suspended: boolean;
  onSend: (answer: string) => void;
}) {
  const [answer, setAnswer] = useState("");

  const appendSpeech = useCallback((chunk: string) => {
    setAnswer((prev) => {
      const separator = prev.trim().length > 0 ? " " : "";
      return (prev.trimEnd() + separator + chunk).slice(0, MAX_ANSWER_LENGTH);
    });
  }, []);

  const { supported, listening, interim, speechError, toggle, stop } =
    useSpeechToText(appendSpeech);

  useEffect(() => {
    if (busy || suspended) stop();
  }, [busy, suspended, stop]);

  function submitText() {
    if (busy || !answer.trim()) return;
    stop();
    onSend(answer);
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    submitText();
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
      event.preventDefault();
      submitText();
    }
  }

  return (
    <form className="interview-composer" onSubmit={handleSubmit}>
      <div className="interview-composer-head">
        <label htmlFor="interview-answer" className="interview-answer-label">
          Câu trả lời
        </label>
        <span className="interview-composer-meta">
          <span className="tabular-nums">
            {answer.length.toLocaleString("vi-VN")} / 4.000
          </span>
          <span className="interview-kbd" aria-hidden>
            Ctrl + Enter
          </span>
        </span>
      </div>

      <textarea
        id="interview-answer"
        name="answer"
        required
        rows={4}
        maxLength={MAX_ANSWER_LENGTH}
        disabled={busy}
        value={answer}
        onChange={(event) => setAnswer(event.target.value)}
        onKeyDown={handleKeyDown}
        className="interview-textarea"
        placeholder={
          isFollowUp
            ? "Trả lời câu hỏi xoáy ở trên với phân tích hoặc ví dụ cụ thể hơn…"
            : "Trình bày cách bạn tiếp cận vấn đề và ví dụ minh họa…"
        }
      />

      {listening && (
        <div className="interview-voice-live" role="status">
          <span className="interview-rec-dot" aria-hidden />
          <span>
            Đang nghe tiếng Việt…
            {interim ? ` “${interim}”` : ""}
          </span>
        </div>
      )}

      {speechError && (
        <p className="interview-voice-error" role="status">
          {speechError}
        </p>
      )}

      <div className="interview-composer-foot">
        <p className="interview-privacy-note">
          <ShieldCheck size={15} className="shrink-0 text-indigo-600" />
          <span>Đừng đưa thông tin cá nhân vào câu trả lời.</span>
        </p>

        <div className="flex items-center gap-2.5 flex-wrap justify-end">
          {supported && (
            <button
              type="button"
              disabled={busy}
              aria-pressed={listening}
              aria-label={
                listening
                  ? "Dừng nhập bằng giọng nói"
                  : "Bật nhập bằng giọng nói"
              }
              className={
                listening
                  ? "interview-voice-btn recording"
                  : "interview-voice-btn"
              }
              onClick={toggle}
            >
              {listening ? <MicOff size={16} /> : <Mic size={16} />}
              <span>{listening ? "Dừng nói" : "Giọng nói"}</span>
            </button>
          )}
          <button
            type="submit"
            disabled={busy || !answer.trim()}
            className="primary interview-send-btn"
          >
            <Send size={16} />
            Gửi câu trả lời
          </button>
        </div>
      </div>
    </form>
  );
}

export function Interview({ id, initial }: { id: string; initial?: Session }) {
  const { catalog } = useWorkspace();
  const path = "interviews/" + encodeURIComponent(id);
  const [session, setSession] = useState(initial);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [confirmModal, setConfirmModal] = useState<"skip" | "end" | null>(null);
  const [reportingQuestion, setReportingQuestion] = useState(false);
  const [codingOpen, setCodingOpen] = useState(false);
  const [expandedHistory, setExpandedHistory] = useState<Set<string>>(
    () => new Set(),
  );
  const studioRef = useRef<HTMLDivElement>(null);
  const prevQuestionId = useRef<string | null | undefined>(
    initial?.question_id,
  );

  useEffect(() => {
    const nextId = session?.question_id;
    if (nextId && prevQuestionId.current && prevQuestionId.current !== nextId) {
      studioRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
    prevQuestionId.current = nextId;
  }, [session?.question_id]);

  const refresh = useCallback(async () => {
    setError("");
    try {
      setSession(await api<Session>(path));
    } catch (err) {
      setError(message(err));
    }
  }, [path]);

  useEffect(() => {
    if (!initial) void refresh();
  }, [initial, refresh]);

  async function change(action: string, body: object) {
    setBusy(true);
    setError("");
    setConfirmModal(null);
    try {
      setSession(await api<Session>(path + "/" + action, "POST", body));
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  const active = session?.status === "active";
  const paused = session?.status === "paused";
  const open = active || paused;
  const view = session ? buildInterviewViewModel(session) : null;
  const topic = view
    ? topicLabel(view.currentCompetencyId, catalog.competencies)
    : "";
  const progressPercent =
    view && view.totalQuestions
      ? Math.min(
          100,
          Math.max(
            4,
            Math.round((view.currentQuestionNumber / view.totalQuestions) * 100),
          ),
        )
      : 0;

  function toggleHistoryGroup(questionId: string) {
    setExpandedHistory((prev) => {
      const next = new Set(prev);
      if (next.has(questionId)) next.delete(questionId);
      else next.add(questionId);
      return next;
    });
  }

  function toggleAllHistory() {
    if (!view) return;
    const allOpen = view.previousGroups.every((group) =>
      expandedHistory.has(group.questionId),
    );
    setExpandedHistory(
      allOpen
        ? new Set()
        : new Set(view.previousGroups.map((group) => group.questionId)),
    );
  }

  function inspectQuestion(questionId: string) {
    setExpandedHistory((prev) => {
      const next = new Set(prev);
      next.add(questionId);
      return next;
    });
    requestAnimationFrame(() => {
      document
        .getElementById(`history-q-${questionId}`)
        ?.scrollIntoView({ behavior: "smooth", block: "nearest" });
    });
  }

  const lastCompleted =
    view && view.previousGroups.length > 0
      ? view.previousGroups[view.previousGroups.length - 1]
      : null;
  const sections = session?.sections ?? [];
  const codingEnabled = session?.coding_enabled !== false;
  const showCodingTab = Boolean(
    session &&
      codingEnabled &&
      ((session.coding_budget_min ?? 0) > 0 ||
        session.coding_active ||
        session.coding_completed ||
        session.coding_pending),
  );
  const showNavigator = Boolean(
    open && (sections.length > 1 || showCodingTab),
  );
  const codingPending = Boolean(session?.coding_pending);
  const showCodingBox = Boolean(
    session &&
      active &&
      codingEnabled &&
      (session.coding_active ||
        codingPending ||
        codingOpen ||
        (session.coding_budget_min ?? 0) === 0),
  );

  return (
    <div ref={studioRef} className="interview-studio">
      <div className="heading flex-wrap">
        <div>
          <h1>Luyện phỏng vấn</h1>
          {open && (
            <p className="muted">
              Câu hỏi gốc luôn được ghim cố định để bạn tập trung đào sâu từng
              chủ đề.
            </p>
          )}
        </div>
        <Link className="secondary" href="/history">
          <History size={16} />
          Lịch sử luyện tập
        </Link>
      </div>

      {error && (
        <p role="alert" className="flex items-center justify-between gap-3">
          <span>{error}</span>
          <button
            type="button"
            className="secondary !min-h-8 !py-1 !px-3"
            onClick={refresh}
          >
            Tải lại
          </button>
        </p>
      )}

      {!session && !error && <p role="status">Đang tải phiên phỏng vấn…</p>}

      {session && view && (
        <>
          {open && (
            <fieldset disabled={busy} className="stack min-w-0">
              <section
                className="interview-shell"
                aria-label="Thanh tiến độ và điều khiển phỏng vấn"
              >
                {view.totalQuestions && (
                  <div
                    className="interview-progress-track"
                    role="progressbar"
                    aria-label="Tiến độ câu hỏi"
                    aria-valuemin={1}
                    aria-valuemax={view.totalQuestions}
                    aria-valuenow={view.currentQuestionNumber}
                  >
                    <div
                      className="interview-progress-fill"
                      style={{ width: `${progressPercent}%` }}
                    />
                  </div>
                )}

                <div className="interview-shell-body">
                  <div className="interview-shell-meta">
                    <span className="interview-counter-pill">
                      {codingPending
                        ? "Hoàn tất hỏi đáp"
                        : `Câu ${view.currentQuestionNumber}${view.totalQuestions ? ` / ${view.totalQuestions}` : ""}`}
                    </span>
                    <span className="interview-sep" aria-hidden>
                      •
                    </span>
                    <span className="interview-topic-pill">
                      <BookMarked size={14} aria-hidden />
                      <span>
                        Chủ đề:{" "}
                        <strong>
                          {session.coding_active || codingPending
                            ? "Bài lập trình"
                            : topic}
                        </strong>
                      </span>
                    </span>
                    <span className="interview-sep" aria-hidden>
                      •
                    </span>
                    {paused ? (
                      <span className="interview-timer interview-timer-paused">
                        <Pause size={14} aria-hidden />
                        <span>
                          Đang tạm dừng · Còn{" "}
                          {formatClock(session.remaining_seconds)}
                        </span>
                      </span>
                    ) : (
                      <Clock
                        key={session.version}
                        session={session}
                        refresh={refresh}
                        busy={busy}
                      />
                    )}
                  </div>

                  <div className="interview-controls">
                    {paused ? (
                      <button
                        type="button"
                        className="primary interview-ctrl-btn"
                        onClick={() =>
                          change("resume", { version: session.version })
                        }
                      >
                        <Play size={15} />
                        Tiếp tục
                      </button>
                    ) : (
                      <button
                        type="button"
                        className="secondary interview-ctrl-btn"
                        onClick={() =>
                          change("pause", { version: session.version })
                        }
                      >
                        <Pause size={15} />
                        Tạm dừng
                      </button>
                    )}

                    {active &&
                      !session.coding_active &&
                      !codingPending &&
                      session.turn && (
                        <button
                          type="button"
                          className="interview-skip-btn"
                          onClick={() => setConfirmModal("skip")}
                        >
                          <SkipForward size={15} />
                          Bỏ qua câu này
                        </button>
                      )}

                    <button
                      type="button"
                      className="interview-end-btn"
                      onClick={() => setConfirmModal("end")}
                    >
                      <FlagOff size={15} />
                      Kết thúc sớm
                    </button>
                  </div>
                </div>

                {showNavigator && (
                  <nav
                    className="interview-nav"
                    aria-label="Chọn năng lực để luyện tự do"
                  >
                    {sections.map((item) => {
                      const labelText = topicLabel(
                        item.competency_id,
                        catalog.competencies,
                      );
                      const isCurrent =
                        !session.coding_active &&
                        !codingPending &&
                        item.status === "active";
                      const canSwitch =
                        active &&
                        !session.coding_active &&
                        !codingPending &&
                        item.status === "pending";
                      return (
                        <button
                          key={item.competency_id}
                          type="button"
                          disabled={!canSwitch}
                          aria-current={isCurrent ? "step" : undefined}
                          className={`interview-nav-chip ${item.status} ${isCurrent ? "current" : ""}`}
                          onClick={() => {
                            setCodingOpen(false);
                            void change("section", {
                              version: session.version,
                              section_index: item.index,
                            });
                          }}
                        >
                          {item.status === "completed" && (
                            <CheckCircle2 size={13} aria-hidden />
                          )}
                          {item.status === "timeout" && (
                            <ClockIcon size={13} aria-hidden />
                          )}
                          <span>{labelText}</span>
                          <small>
                            {item.answered_questions}/{item.question_count}
                          </small>
                        </button>
                      );
                    })}

                    {showCodingTab && (
                      <button
                        type="button"
                        disabled={!active || session.coding_completed}
                        aria-current={
                          session.coding_active || codingPending
                            ? "step"
                            : undefined
                        }
                        className={`interview-nav-chip coding ${
                          session.coding_completed
                            ? "completed"
                            : session.coding_active || codingPending || codingOpen
                              ? "current"
                              : "pending"
                        }`}
                        onClick={() => setCodingOpen((prev) => !prev)}
                      >
                        <CodeXml size={13} aria-hidden />
                        <span>
                          Bài lập trình
                          {session.coding_difficulty
                            ? ` · ${difficulties[session.coding_difficulty]}`
                            : ""}
                        </span>
                        <small>
                          {session.coding_completed
                            ? "Đã xong"
                            : session.coding_active
                              ? "Đang làm"
                              : `${session.coding_budget_min ?? 0}p`}
                        </small>
                      </button>
                    )}
                  </nav>
                )}
              </section>

              {paused && (
                <section className="interview-paused-banner">
                  <div className="flex items-start gap-3.5">
                    <span className="interview-paused-icon" aria-hidden>
                      <Pause size={20} />
                    </span>
                    <div>
                      <h2>Buổi phỏng vấn đang tạm dừng</h2>
                      <p className="muted mt-1">
                        Đồng hồ đã được đóng băng.
                        {session.resume_until
                          ? ` Bạn có thể tiếp tục trước ${dateTime(session.resume_until)}.`
                          : ""}
                      </p>
                    </div>
                  </div>
                  <button
                    type="button"
                    className="primary"
                    onClick={() =>
                      change("resume", { version: session.version })
                    }
                  >
                    <Play size={16} />
                    Tiếp tục phỏng vấn
                  </button>
                </section>
              )}

              <div hidden={!active} className="stack min-w-0">
                {!session.coding_active && !codingPending && (
                  <section
                    className="interview-stage"
                    aria-label="Khung tương tác câu hỏi hiện tại"
                  >
                    <div className="interview-pinned">
                      <div className="interview-pinned-head">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="interview-pin-badge">
                            <Pin size={13} aria-hidden />
                            Câu hỏi gốc · Câu {view.currentQuestionNumber}
                          </span>
                          {session.turn && (
                            <span className="interview-turn-pill">
                              Lượt {session.turn}
                            </span>
                          )}
                        </div>
                        <div className="flex items-center gap-2 flex-wrap">
                          <FollowUpDots
                            count={view.followUps}
                            max={session.max_follow_ups ?? MAX_FOLLOW_UPS}
                          />
                          {session.question_id && (
                            <button
                              type="button"
                              className="interview-ghost-btn"
                              title="Báo lỗi câu hỏi này cho Admin"
                              onClick={() => setReportingQuestion(true)}
                            >
                              <Flag size={13} />
                              Báo lỗi đề
                            </button>
                          )}
                        </div>
                      </div>
                      <h2 className="interview-pinned-text whitespace-pre-wrap wrap-anywhere">
                        {view.pinnedQuestion}
                      </h2>
                    </div>

                    <SoftThread
                      turns={view.currentTurns}
                      decision={session.decision}
                      busy={busy}
                      justAdvanced={view.justAdvanced}
                      previousIndex={lastCompleted?.index ?? null}
                      currentQuestionNumber={view.currentQuestionNumber}
                      onInspectPrevious={() => {
                        if (lastCompleted)
                          inspectQuestion(lastCompleted.questionId);
                      }}
                    />

                    <Composer
                      key={`${session.question_id ?? ""}-${session.turn ?? 0}`}
                      isFollowUp={view.currentTurns.length > 0}
                      busy={busy}
                      suspended={!active || confirmModal !== null}
                      onSend={(answer) =>
                        change("answers", { turn: session.turn, answer })
                      }
                    />
                  </section>
                )}

                {codingPending && (
                  <section className="interview-coding-ready">
                    <div className="flex items-start gap-3">
                      <span className="interview-history-icon" aria-hidden>
                        <CodeXml size={18} />
                      </span>
                      <div>
                        <h2>Hoàn thành các năng lực hỏi đáp</h2>
                        <p className="muted mt-1">
                          Bạn đã hoàn tất toàn bộ câu hỏi vấn đáp. Hãy chọn và
                          hoàn thành bài lập trình bên dưới (quỹ thời gian{" "}
                          <strong>{session.coding_budget_min} phút</strong>)
                          hoặc bấm <strong>Kết thúc sớm</strong> nếu muốn chấm
                          điểm ngay.
                        </p>
                      </div>
                    </div>
                  </section>
                )}

                {(session.coding_active || codingPending) && codingEnabled && (
                  <Coding
                    path={path + "/coding"}
                    active={session.coding_active}
                    defaultOpen={codingPending}
                    refresh={refresh}
                    setBusy={setBusy}
                  />
                )}
              </div>
            </fieldset>
          )}

          {session.status === "expired" && (
            <p className="notice">
              Phiên đã hết hạn tiếp tục. Bạn vẫn có thể xem lại toàn bộ nội dung
              đã trao đổi bên dưới.
            </p>
          )}

          {session.status === "ended" && <Evaluation session={session} />}

          {reportingQuestion && session.question_id && (
            <ReportIssueModal
              targetType="question"
              targetId={session.question_id}
              targetLabel={`Câu ${view.currentQuestionNumber} · ${topic}`}
              close={() => setReportingQuestion(false)}
            />
          )}

          <QuestionHistory
            groups={view.previousGroups}
            competencies={catalog.competencies}
            expandedIds={expandedHistory}
            onToggleGroup={toggleHistoryGroup}
            onToggleAll={toggleAllHistory}
            title={
              open
                ? "Lịch sử các câu đã qua"
                : "Toàn bộ nội dung đã trao đổi"
            }
          />

          {showCodingBox && !session.coding_active && !codingPending && (
            <fieldset disabled={busy} className="min-w-0">
              <Coding
                path={path + "/coding"}
                active={session.coding_active}
                defaultOpen={codingOpen}
                refresh={refresh}
                setBusy={setBusy}
              />
            </fieldset>
          )}

          {!active && (
            <Link className="secondary justify-self-start" href="/practice">
              Luyện phiên mới
            </Link>
          )}
        </>
      )}

      {confirmModal === "skip" && session && session.turn && (
        <Modal
          title="Bỏ qua câu hỏi này?"
          close={() => setConfirmModal(null)}
        >
          <div className="stack">
            <p className="muted">
              Hệ thống sẽ ghi nhận bạn bỏ qua{" "}
              <strong>Câu {view?.currentQuestionNumber}</strong> và chuyển ngay
              sang câu hỏi tiếp theo. Bạn không thể quay lại trả lời câu này.
            </p>
            <div className="flex justify-end gap-3 flex-wrap">
              <button
                type="button"
                className="secondary"
                onClick={() => setConfirmModal(null)}
              >
                Quay lại
              </button>
              <button
                type="button"
                className="primary"
                disabled={busy}
                onClick={() =>
                  change("answers", { turn: session.turn, answer: "Bỏ qua" })
                }
              >
                <SkipForward size={16} />
                Xác nhận bỏ qua
              </button>
            </div>
          </div>
        </Modal>
      )}

      {confirmModal === "end" && session && (
        <Modal
          title="Kết thúc buổi phỏng vấn sớm?"
          close={() => setConfirmModal(null)}
        >
          <div className="stack">
            <div className="interview-modal-warn">
              <AlertTriangle size={18} className="shrink-0 mt-0.5" />
              <p>
                Phiên sẽ kết thúc ngay và giữ lại toàn bộ{" "}
                <strong>{session.transcript.length} lượt</strong> đã trả lời để
                chấm điểm theo rubric hoặc hội đồng. Các câu chưa trả lời sẽ
                được đánh dấu là chưa đủ bằng chứng.
              </p>
            </div>
            <div className="flex justify-end gap-3 flex-wrap">
              <button
                type="button"
                className="secondary"
                onClick={() => setConfirmModal(null)}
              >
                Tiếp tục phỏng vấn
              </button>
              <button
                type="button"
                className="interview-danger-solid"
                disabled={busy}
                onClick={() => change("end", { version: session.version })}
              >
                <FlagOff size={16} />
                Kết thúc và chấm điểm
              </button>
            </div>
          </div>
        </Modal>
      )}
    </div>
  );
}
