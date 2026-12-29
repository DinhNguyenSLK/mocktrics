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
  ArrowUpRight,
  Bot,
  CheckCircle2,
  CodeXml,
  FlagOff,
  History,
  Mic,
  MicOff,
  Pause,
  Play,
  Send,
  ShieldAlert,
  ShieldCheck,
  SkipForward,
  Sparkles,
  Timer,
} from "lucide-react";
import { api, message } from "@/lib/api";
import { useWorkspace } from "@/lib/workspace";
import { Modal } from "@/components/controls";
import { CodingModal } from "./coding";
import { Evaluation } from "./feedback";
import { QuestionHistory } from "./history-drawer";
import { buildInterviewViewModel, formatClock } from "./model";
import { useSpeechToText } from "./speech";
import {
  type ChatMessage,
  type Phase,
  type Session,
  dateTime,
} from "./types";

const MAX_ANSWER_LENGTH = 4000;

const PHASE_META: Record<Phase, { label: string; tone: string }> = {
  intro: { label: "Chào hỏi", tone: "chat-phase--greeting" },
  interview: { label: "Phỏng vấn trực tiếp", tone: "chat-phase--live" },
  coding: { label: "Thực hành lập trình", tone: "chat-phase--coding" },
  wrap_up_offer: { label: "Mở rộng cuối buổi", tone: "chat-phase--offer" },
  ended: { label: "Đã kết thúc", tone: "chat-phase--ended" },
};

function renderFormattedText(text: string) {
  const parts = text.split(/(\*\*[^*]+\*\*)/g);
  return parts.map((segment, idx) => {
    if (segment.startsWith("**") && segment.endsWith("**") && segment.length > 4) {
      return <strong key={idx}>{segment.slice(2, -2)}</strong>;
    }
    return <span key={idx}>{segment}</span>;
  });
}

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
  const due = !remaining || elapsed >= session.section_remaining_seconds;

  useEffect(() => {
    if (due && !busy) void refresh();
  }, [due, busy, refresh]);

  const tone =
    remaining <= 60
      ? "interview-timer-critical"
      : remaining <= 180
        ? "interview-timer-warn"
        : "interview-timer-ok";

  return (
    <span className={`interview-timer ${tone}`} title="Thời gian còn lại toàn phiên">
      <Timer size={14} aria-hidden />
      <span>{formatClock(remaining)}</span>
    </span>
  );
}

function messageBadge(msg: ChatMessage): { label: string; className: string } | null {
  switch (msg.kind) {
    case "follow_up":
      return { label: "Hỏi đào sâu", className: "chat-tag chat-tag--probe" };
    case "clarify":
      return { label: "Làm rõ", className: "chat-tag chat-tag--clarify" };
    case "blocked":
      return { label: "Nội dung đã lọc", className: "chat-tag chat-tag--blocked" };
    case "coding_invite":
      return { label: "Vòng lập trình", className: "chat-tag chat-tag--coding" };
    case "coding_explain_prompt":
      return { label: "Giải thích mã nguồn", className: "chat-tag chat-tag--coding" };
    case "wrap_up_offer":
      return { label: "Còn dư thời gian", className: "chat-tag chat-tag--offer" };
    case "recovery_start":
      return { label: "Câu cơ bản bổ sung", className: "chat-tag chat-tag--recovery" };
    default:
      return null;
  }
}

function CodingCard({
  msg,
  session,
  onOpen,
}: {
  msg: ChatMessage;
  session: Session;
  onOpen: () => void;
}) {
  const status = msg.coding_status ?? "pending";
  const isCompleted = status === "completed" || Boolean(session.coding_completed);
  const isSubmitted =
    status === "submitted" || Boolean(session.coding_explain_index);
  const canOpen =
    session.status === "active" && !isCompleted && !isSubmitted;

  const statusText = isCompleted
    ? "Đã hoàn thành"
    : isSubmitted
      ? "Đã nộp · Đang giải thích"
      : status === "active"
        ? "Đang thực hiện"
        : "Nhấn để mở trình soạn thảo";

  return (
    <button
      type="button"
      disabled={!canOpen}
      onClick={onOpen}
      className={`chat-coding-card ${isCompleted ? "done" : isSubmitted ? "submitted" : "ready"}`}
    >
      <span className="chat-coding-card-icon" aria-hidden>
        {isCompleted ? <CheckCircle2 size={18} /> : <CodeXml size={18} />}
      </span>
      <span className="chat-coding-card-body">
        <strong className="chat-coding-card-title">
          Bài tập code
          {msg.coding_task_title ? ` · ${msg.coding_task_title}` : ""}
        </strong>
        <span className="chat-coding-card-sub">
          {msg.coding_language ? `${msg.coding_language} · ` : ""}
          {statusText}
        </span>
      </span>
      {canOpen && (
        <span className="chat-coding-card-cta" aria-hidden>
          Mở
          <ArrowUpRight size={15} />
        </span>
      )}
    </button>
  );
}

function ChatStream({
  messages,
  pendingUserText,
  session,
  busy,
  onOpenCoding,
}: {
  messages: ChatMessage[];
  pendingUserText: string | null;
  session: Session;
  busy: boolean;
  onOpenCoding: () => void;
}) {
  const streamRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = streamRef.current;
    if (el) {
      el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
    }
  }, [messages.length, pendingUserText, busy]);

  return (
    <div
      ref={streamRef}
      className="chat-stream"
      aria-live="polite"
      aria-label="Hội thoại phỏng vấn trực tiếp"
    >
      <div className="chat-stream-inner">
        {messages.map((msg) => {
          if (msg.role === "user") {
            const isBlocked = msg.kind === "blocked";
            return (
              <div key={msg.id} className="chat-row user">
                <div
                  className={
                    isBlocked
                      ? "chat-bubble-user blocked"
                      : "chat-bubble-user"
                  }
                >
                  {isBlocked && (
                    <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-rose-700 mb-1">
                      <ShieldAlert size={13} aria-hidden />
                      Đã chặn
                    </span>
                  )}
                  <p className="whitespace-pre-wrap wrap-anywhere">
                    {msg.text}
                  </p>
                </div>
              </div>
            );
          }

          if (msg.kind === "coding_result") {
            return (
              <div key={msg.id} className="chat-row ai">
                <span className="chat-ai-avatar" aria-hidden>
                  <CodeXml size={15} />
                </span>
                <div className="chat-bubble-ai coding-result">
                  <div className="chat-bubble-meta">
                    <span className="chat-tag chat-tag--coding">Kết quả nộp bài</span>
                  </div>
                  <p className="whitespace-pre-wrap wrap-anywhere">
                    {renderFormattedText(msg.text)}
                  </p>
                </div>
              </div>
            );
          }

          const badge = messageBadge(msg);
          return (
            <div key={msg.id} className="chat-row ai">
              <span className="chat-ai-avatar" aria-hidden>
                <Sparkles size={15} />
              </span>
              <div
                className={`chat-bubble-ai ${msg.kind === "blocked" ? "blocked" : ""}`}
              >
                {badge && (
                  <div className="chat-bubble-meta">
                    <span className={badge.className}>{badge.label}</span>
                  </div>
                )}

                {msg.referenced_answer_span && (
                  <blockquote className="interview-quote">
                    <span>Bạn vừa nhắc tới:</span> “{msg.referenced_answer_span}”
                  </blockquote>
                )}

                <p className="whitespace-pre-wrap wrap-anywhere">
                  {renderFormattedText(msg.text)}
                </p>

                {msg.kind === "coding_invite" && (
                  <CodingCard
                    msg={msg}
                    session={session}
                    onOpen={onOpenCoding}
                  />
                )}
              </div>
            </div>
          );
        })}

        {pendingUserText && (
          <div className="chat-row user">
            <div className="chat-bubble-user">
              <p className="whitespace-pre-wrap wrap-anywhere">
                {pendingUserText}
              </p>
            </div>
          </div>
        )}

        {busy && (
          <div className="chat-row ai" role="status">
            <span className="chat-ai-avatar" aria-hidden>
              <Sparkles size={15} />
            </span>
            <div className="interview-thinking">
              <span className="interview-typing" aria-hidden>
                <i />
                <i />
                <i />
              </span>
              <span>AI Interviewer đang lắng nghe và suy nghĩ…</span>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

function ChatComposer({
  session,
  busy,
  suspended,
  draft,
  onDraftChange,
  onSend,
  onSkip,
  onOpenCoding,
}: {
  session: Session;
  busy: boolean;
  suspended: boolean;
  draft: string;
  onDraftChange: (value: string) => void;
  onSend: (text: string) => void;
  onSkip: () => void;
  onOpenCoding: () => void;
}) {
  const phase = session.phase ?? "interview";
  const waitingCodeSubmit =
    phase === "coding" &&
    !session.coding_explain_index &&
    !session.coding_completed;
  const explainIdx = session.coding_explain_index ?? null;
  const draftRef = useRef(draft);
  draftRef.current = draft;

  const appendSpeech = useCallback(
    (chunk: string) => {
      const prev = draftRef.current;
      const separator = prev.trim().length > 0 ? " " : "";
      onDraftChange(
        (prev.trimEnd() + separator + chunk).slice(0, MAX_ANSWER_LENGTH),
      );
    },
    [onDraftChange],
  );

  const { supported, listening, interim, speechError, toggle, stop } =
    useSpeechToText(appendSpeech);

  useEffect(() => {
    if (busy || suspended) stop();
  }, [busy, suspended, stop]);

  if (waitingCodeSubmit) {
    return (
      <div className="chat-composer-dock">
        <div className="chat-coding-dock">
          <div className="flex items-center gap-3 min-w-0">
            <span className="chat-coding-card-icon" aria-hidden>
              <CodeXml size={18} />
            </span>
            <div className="min-w-0">
              <strong className="block text-sm">
                Đang ở phần Bài tập code
              </strong>
              <span className="muted text-xs">
                Mở trình soạn thảo để hoàn thành và nộp bài, sau đó giải thích
                ngay trong khung chat này.
              </span>
            </div>
          </div>
          <button
            type="button"
            className="primary shrink-0"
            disabled={busy || suspended}
            onClick={onOpenCoding}
          >
            <CodeXml size={16} />
            Mở Bài tập code
          </button>
        </div>
      </div>
    );
  }

  function submitText(value = draft) {
    const trimmed = value.trim();
    if (busy || !trimmed) return;
    stop();
    onDraftChange("");
    onSend(trimmed);
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    submitText();
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.nativeEvent.isComposing) return;
    if (
      (event.key === "Enter" && !event.shiftKey) ||
      ((event.ctrlKey || event.metaKey) && event.key === "Enter")
    ) {
      event.preventDefault();
      submitText();
    }
  }

  const placeholder =
    phase === "intro"
      ? "Chào AI Interviewer hoặc nhắn “Sẵn sàng” để bắt đầu…"
      : explainIdx
        ? `Trả lời câu hỏi giải thích mã nguồn (${explainIdx}/3)…`
        : phase === "wrap_up_offer"
          ? "Nhắn “Có” để thử thêm câu cơ bản hoặc “Không” để kết thúc…"
          : "Nhập câu trả lời của bạn… (Enter để gửi, Shift+Enter xuống dòng)";

  return (
    <div className="chat-composer-dock">
      {phase === "wrap_up_offer" && (
        <div className="chat-quick-replies" aria-label="Lựa chọn nhanh">
          <button
            type="button"
            disabled={busy}
            className="chat-chip-btn primary-chip"
            onClick={() => submitText("Có, mình muốn thử thêm câu cơ bản.")}
          >
            Có, thử thêm câu cơ bản
          </button>
          <button
            type="button"
            disabled={busy}
            className="chat-chip-btn"
            onClick={() => submitText("Không, mình muốn kết thúc buổi phỏng vấn.")}
          >
            Không, kết thúc buổi phỏng vấn
          </button>
        </div>
      )}

      {explainIdx && (
        <div className="chat-explain-banner" role="status">
          <CodeXml size={14} aria-hidden />
          <span>
            Đang trả lời giải thích mã nguồn · <strong>Câu {explainIdx}/3</strong>
          </span>
        </div>
      )}

      <form className="chat-composer" onSubmit={handleSubmit}>
        <label htmlFor="interview-answer" className="sr-only">
          Câu trả lời
        </label>
        <textarea
          id="interview-answer"
          name="answer"
          required
          rows={3}
          maxLength={MAX_ANSWER_LENGTH}
          disabled={busy}
          value={draft}
          onChange={(event) => onDraftChange(event.target.value)}
          onKeyDown={handleKeyDown}
          className="chat-textarea"
          placeholder={placeholder}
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

        <div className="chat-composer-foot">
          <div className="flex items-center gap-3 flex-wrap min-w-0">
            <span className="interview-privacy-note">
              <ShieldCheck size={14} className="shrink-0 text-indigo-600" />
              <span>Không nhập thông tin cá nhân</span>
            </span>
            <span className="chat-char-count tabular-nums">
              {draft.length.toLocaleString("vi-VN")}/4.000
            </span>
          </div>

          <div className="flex items-center gap-2 flex-wrap justify-end">
            {session.can_skip && (
              <button
                type="button"
                disabled={busy}
                className="chat-action-ghost"
                onClick={onSkip}
              >
                <SkipForward size={14} />
                <span>Bỏ qua câu này</span>
              </button>
            )}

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
                    ? "interview-voice-btn recording !min-h-9 !py-1.5 !px-3"
                    : "interview-voice-btn !min-h-9 !py-1.5 !px-3"
                }
                onClick={toggle}
              >
                {listening ? <MicOff size={15} /> : <Mic size={15} />}
                <span>{listening ? "Dừng" : "Giọng nói"}</span>
              </button>
            )}

            <button
              type="submit"
              disabled={busy || !draft.trim()}
              className="primary chat-send-btn"
            >
              <Send size={15} />
              <span>Gửi</span>
            </button>
          </div>
        </div>
      </form>
    </div>
  );
}

export function Interview({ id, initial }: { id: string; initial?: Session }) {
  const { catalog } = useWorkspace();
  const path = "interviews/" + encodeURIComponent(id);
  const [session, setSession] = useState(initial);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [draft, setDraft] = useState("");
  const [pendingUserText, setPendingUserText] = useState<string | null>(null);
  const [confirmModal, setConfirmModal] = useState<"skip" | "end" | null>(null);
  const [codingModalOpen, setCodingModalOpen] = useState(false);
  const [expandedHistory, setExpandedHistory] = useState<Set<string>>(
    () => new Set(),
  );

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

  async function sendChatMessage(answer: string, restoreOnError = true) {
    if (!session) return;
    setConfirmModal(null);
    setPendingUserText(answer);
    setBusy(true);
    setError("");
    try {
      if (session.coding_explain_index) {
        await api(path + "/coding/explain", "POST", {
          index: session.coding_explain_index,
          answer,
        });
        await refresh();
      } else if (session.turn !== null) {
        setSession(
          await api<Session>(path + "/answers", "POST", {
            turn: session.turn,
            answer,
          }),
        );
      }
    } catch (err) {
      setError(message(err));
      if (restoreOnError) setDraft(answer);
    } finally {
      setPendingUserText(null);
      setBusy(false);
    }
  }

  const active = session?.status === "active";
  const paused = session?.status === "paused";
  const open = active || paused;
  const phase: Phase = session?.phase ?? (open ? "interview" : "ended");
  const phaseInfo = PHASE_META[phase];
  const view = session && !open ? buildInterviewViewModel(session) : null;

  const chatMessages: ChatMessage[] = session
    ? session.chat && session.chat.length > 0
      ? session.chat
      : [
          {
            id: "fallback-start",
            role: "assistant",
            kind: phase === "intro" ? "greeting" : "question",
            text: session.decision.utterance,
            at: session.consent_at,
          },
        ]
    : [];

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

  return (
    <div className={open ? "chat-studio-full" : "interview-studio"}>
      {!open && (
        <div className="heading flex-wrap">
          <div>
            <h1>Đánh giá sau phỏng vấn</h1>
          </div>
          <Link className="secondary" href="/history">
            <History size={16} />
            Lịch sử luyện tập
          </Link>
        </div>
      )}

      {!open && error && (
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

      {session && open && (
        <section
          className="chat-studio"
          aria-label="Phòng phỏng vấn trực tiếp với AI Interviewer"
        >
          <header className="chat-header">
            <div className="chat-header-left">
              <div className="chat-brand-avatar" aria-hidden>
                <Bot size={18} />
                <i className={paused ? "dot paused" : "dot live"} />
              </div>
              <div className="min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <h1 className="chat-title">AI Interviewer</h1>
                  <span className={`chat-phase-pill ${phaseInfo.tone}`}>
                    {phaseInfo.label}
                  </span>
                </div>
              </div>
            </div>

            <div className="chat-header-right">
              {paused ? (
                <span className="interview-timer interview-timer-paused">
                  <Pause size={14} aria-hidden />
                  <span>{formatClock(session.remaining_seconds)}</span>
                </span>
              ) : (
                <Clock
                  key={session.version}
                  session={session}
                  refresh={refresh}
                  busy={busy}
                />
              )}

              {paused ? (
                <button
                  type="button"
                  disabled={busy}
                  className="primary interview-ctrl-btn"
                  onClick={() => change("resume", { version: session.version })}
                >
                  <Play size={14} />
                  Tiếp tục
                </button>
              ) : (
                <button
                  type="button"
                  disabled={busy}
                  className="secondary interview-ctrl-btn"
                  onClick={() => change("pause", { version: session.version })}
                >
                  <Pause size={14} />
                  Tạm dừng
                </button>
              )}

              <button
                type="button"
                disabled={busy}
                className="interview-end-btn"
                onClick={() => setConfirmModal("end")}
              >
                <FlagOff size={14} />
                Kết thúc
              </button>
            </div>
          </header>

          {error && (
            <div className="chat-error-strip" role="alert">
              <span>{error}</span>
              <button
                type="button"
                className="secondary !min-h-8 !py-1 !px-3"
                onClick={refresh}
              >
                Tải lại
              </button>
            </div>
          )}

          {paused && (
            <div className="chat-paused-strip">
              <div className="flex items-center gap-3 min-w-0">
                <span className="interview-paused-icon" aria-hidden>
                  <Pause size={18} />
                </span>
                <div className="min-w-0">
                  <strong className="block text-sm">
                    Buổi phỏng vấn đang tạm dừng
                  </strong>
                  <span className="muted text-xs">
                    Đồng hồ đã đóng băng.
                    {session.resume_until
                      ? ` Tiếp tục trước ${dateTime(session.resume_until)}.`
                      : ""}
                  </span>
                </div>
              </div>
              <button
                type="button"
                className="primary shrink-0"
                disabled={busy}
                onClick={() => change("resume", { version: session.version })}
              >
                <Play size={15} />
                Tiếp tục phỏng vấn
              </button>
            </div>
          )}

          <ChatStream
            messages={chatMessages}
            pendingUserText={pendingUserText}
            session={session}
            busy={busy}
            onOpenCoding={() => setCodingModalOpen(true)}
          />

          {active && (
            <ChatComposer
              session={session}
              busy={busy}
              suspended={!active || confirmModal !== null || codingModalOpen}
              draft={draft}
              onDraftChange={setDraft}
              onSend={(text) => void sendChatMessage(text, true)}
              onSkip={() => setConfirmModal("skip")}
              onOpenCoding={() => setCodingModalOpen(true)}
            />
          )}

          <CodingModal
            path={path + "/coding"}
            open={codingModalOpen}
            onClose={() => setCodingModalOpen(false)}
            onSubmitted={async () => {
              setCodingModalOpen(false);
              await refresh();
            }}
            refresh={refresh}
          />
        </section>
      )}

      {session && !open && (
        <>
          {session.status === "expired" && (
            <p className="notice">
              Phiên đã hết hạn tiếp tục. Bạn vẫn có thể xem lại toàn bộ nội dung
              đã trao đổi bên dưới.
            </p>
          )}

          {session.status === "ended" && <Evaluation session={session} />}

          {view && (
            <QuestionHistory
              groups={view.previousGroups}
              competencies={catalog.competencies}
              expandedIds={expandedHistory}
              onToggleGroup={toggleHistoryGroup}
              onToggleAll={toggleAllHistory}
              title="Toàn bộ nội dung đã trao đổi"
            />
          )}

          <Link className="secondary justify-self-start" href="/practice">
            Luyện phiên mới
          </Link>
        </>
      )}

      {confirmModal === "skip" && session && session.turn && (
        <Modal
          title="Bỏ qua câu hỏi hiện tại?"
          close={() => setConfirmModal(null)}
        >
          <div className="stack">
            <p className="muted">
              Hệ thống sẽ ghi nhận bạn bỏ qua câu hỏi hiện tại và chuyển sang
              phần tiếp theo. Nếu cuối buổi còn dư thời gian, AI có thể đề xuất
              câu mức cơ bản để bạn gỡ lại dẫn chứng.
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
                onClick={() => void sendChatMessage("Bỏ qua", false)}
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
                Phiên sẽ kết thúc ngay và giữ lại toàn bộ các lượt đã trả lời để
                chấm điểm theo rubric hoặc hội đồng. Các nội dung chưa trả lời
                sẽ được đánh dấu là chưa đủ bằng chứng.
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
