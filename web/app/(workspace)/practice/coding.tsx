import {
  useEffect,
  useRef,
  useState,
  type KeyboardEvent,
} from "react";
import {
  AlertTriangle,
  CheckCircle2,
  CodeXml,
  Play,
  Send,
  Terminal,
  X,
} from "lucide-react";
import { api, difficulties, message } from "@/lib/api";

type Task = {
  task_id: string;
  title: string;
  language: string;
  difficulty?: keyof typeof difficulties;
  est_minutes?: number | null;
};
type Result = {
  passed: number;
  failed: number;
  errors: number;
  timeout: number;
  stdout_truncated?: boolean;
  runtime_ms: number;
};
type View = {
  available: Task[];
  task: {
    meta: Task;
    statement: string;
    starter: string;
    tests: { id: string; input: unknown[]; expected: unknown }[];
  } | null;
  public: Result | null;
  hidden_passed: number | null;
  question_index: number | null;
  question: string | null;
  completed: boolean;
};

function TestSummary({
  result,
  hidden,
}: {
  result: Result;
  hidden: number | null;
}) {
  const allOk =
    result.failed === 0 && result.errors === 0 && result.timeout === 0;
  return (
    <div
      className={`chat-code-results ${allOk ? "ok" : "warn"}`}
      role="status"
    >
      <div className="flex items-center gap-2 font-semibold">
        {allOk ? (
          <CheckCircle2 size={15} className="text-emerald-600 shrink-0" />
        ) : (
          <AlertTriangle size={15} className="text-amber-600 shrink-0" />
        )}
        <span>Kết quả kiểm thử công khai</span>
      </div>
      <div className="chat-code-metrics">
        <span>
          <strong>{result.passed}</strong> đạt
        </span>
        <span>
          <strong>{result.failed}</strong> sai
        </span>
        <span>
          <strong>{result.errors}</strong> lỗi
        </span>
        <span>
          <strong>{result.timeout}</strong> quá giờ
        </span>
        <span className="tabular-nums">{result.runtime_ms} ms</span>
        {result.stdout_truncated && (
          <span className="text-amber-700">· Output bị cắt ngắn</span>
        )}
        {hidden !== null && (
          <span>
            · Đạt <strong>{hidden}</strong> test ẩn
          </span>
        )}
      </div>
    </div>
  );
}

export function CodingModal({
  path,
  open,
  onClose,
  onSubmitted,
  refresh,
}: {
  path: string;
  open: boolean;
  onClose: () => void;
  onSubmitted: () => Promise<void>;
  refresh: () => Promise<void>;
}) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [view, setView] = useState<View>();
  const [code, setCode] = useState("");
  const [trial, setTrial] = useState<Result>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirmingSubmit, setConfirmingSubmit] = useState(false);

  useEffect(() => {
    const el = dialogRef.current;
    if (!el) return;
    if (open && !el.open) el.showModal();
    if (!open && el.open) el.close();
  }, [open]);

  useEffect(() => {
    if (!open) return;
    let alive = true;
    async function loadOrAssign() {
      setBusy(true);
      setError("");
      setConfirmingSubmit(false);
      try {
        let current = await api<View>(path);
        if (!current.task && !current.completed) {
          current = await api<View>(path, "POST", {});
          if (alive) await refresh();
        }
        if (!alive) return;
        setView(current);
        if (current.task) {
          setCode((prev) => prev || current.task!.starter);
        }
      } catch (err) {
        if (alive) setError(message(err));
      } finally {
        if (alive) setBusy(false);
      }
    }
    void loadOrAssign();
    return () => {
      alive = false;
    };
  }, [open, path, refresh]);

  async function runCode() {
    if (!code.trim() || busy) return;
    setBusy(true);
    setError("");
    setTrial(undefined);
    try {
      setTrial(await api<Result>(path + "/run", "POST", { code }));
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  async function submitCode() {
    if (!code.trim() || busy) return;
    setBusy(true);
    setError("");
    setConfirmingSubmit(false);
    try {
      const next = await api<View>(path + "/submit", "POST", { code });
      setView(next);
      await onSubmitted();
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  function handleCodeKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Tab") {
      event.preventDefault();
      const target = event.currentTarget;
      const start = target.selectionStart;
      const end = target.selectionEnd;
      const next = code.slice(0, start) + "    " + code.slice(end);
      setCode(next);
      requestAnimationFrame(() => {
        target.setSelectionRange(start + 4, start + 4);
      });
    }
  }

  if (!open) return null;

  const task = view?.task;
  const result = view?.public ?? trial;
  const alreadySubmitted = Boolean(view?.public || view?.completed);

  return (
    <dialog
      ref={dialogRef}
      className="chat-coding-dialog"
      aria-labelledby="coding-modal-title"
      onCancel={(e) => {
        e.preventDefault();
        if (!busy) onClose();
      }}
    >
      <div className="chat-coding-modal-head">
        <div className="flex items-center gap-3 min-w-0">
          <span className="chat-coding-modal-icon" aria-hidden>
            <CodeXml size={18} />
          </span>
          <div className="min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <h2 id="coding-modal-title" className="truncate">
                {task ? task.meta.title : "Bài tập code"}
              </h2>
              {task && (
                <span className="chat-code-lang-pill">
                  <Terminal size={12} aria-hidden />
                  {task.meta.language}
                </span>
              )}
              {task?.meta.difficulty && (
                <span className="pill">
                  {difficulties[task.meta.difficulty]}
                </span>
              )}
            </div>
            <p className="muted text-xs mt-0.5">
              Viết lời giải, chạy kiểm thử công khai rồi bấm Nộp bài để tiếp tục
              giải thích ngay trong khung chat.
            </p>
          </div>
        </div>
        <button
          type="button"
          className="icon"
          aria-label="Đóng khung bài tập code"
          disabled={busy}
          onClick={onClose}
        >
          <X size={20} />
        </button>
      </div>

      <div className="chat-coding-modal-body">
        {error && <p role="alert">{error}</p>}

        {!task && busy && (
          <p role="status" className="muted py-8 text-center">
            Đang chuẩn bị đề bài lập trình…
          </p>
        )}

        {task && (
          <>
            <section className="chat-code-statement">
              <span className="chat-code-section-label">Đề bài</span>
              <p className="whitespace-pre-wrap leading-relaxed">
                {task.statement}
              </p>
              {task.tests.length > 0 && (
                <details className="mt-3">
                  <summary className="cursor-pointer text-xs font-semibold text-indigo-700">
                    Ví dụ kiểm thử công khai ({task.tests.length})
                  </summary>
                  <div className="grid gap-1.5 mt-2">
                    {task.tests.map((t) => (
                      <div key={t.id} className="chat-code-case">
                        <code>
                          {JSON.stringify(t.input)} → {JSON.stringify(t.expected)}
                        </code>
                      </div>
                    ))}
                  </div>
                </details>
              )}
            </section>

            <section className="grid gap-2">
              <div className="flex items-center justify-between gap-2">
                <label
                  htmlFor="coding-modal-editor"
                  className="chat-code-section-label"
                >
                  Mã nguồn ({task.meta.language})
                </label>
                <span className="muted text-xs">Hỗ trợ phím Tab thụt lề</span>
              </div>
              <textarea
                id="coding-modal-editor"
                spellCheck={false}
                disabled={busy || alreadySubmitted}
                className="chat-code-editor"
                rows={13}
                value={code}
                onChange={(event) => setCode(event.target.value)}
                onKeyDown={handleCodeKeyDown}
              />
            </section>

            {result && (
              <TestSummary result={result} hidden={view?.hidden_passed ?? null} />
            )}

            {confirmingSubmit && !alreadySubmitted && (
              <div className="chat-code-confirm" role="status">
                <div className="flex items-start gap-2.5">
                  <AlertTriangle
                    size={16}
                    className="shrink-0 text-amber-600 mt-0.5"
                  />
                  <p className="text-sm">
                    Sau khi nộp bài, hệ thống chạy kiểm thử công khai và bạn sẽ
                    quay lại khung chat để trả lời 3 câu hỏi giải thích mã nguồn
                    (không thể chỉnh sửa mã nữa). Bộ kiểm thử ẩn và nhận xét
                    chất lượng code sẽ được chấm khi tổng kết cuối buổi.
                  </p>
                </div>
                <div className="flex items-center gap-2 justify-end">
                  <button
                    type="button"
                    className="secondary !min-h-9 !py-1.5 !px-3 text-xs"
                    disabled={busy}
                    onClick={() => setConfirmingSubmit(false)}
                  >
                    Kiểm tra lại
                  </button>
                  <button
                    type="button"
                    className="primary !min-h-9 !py-1.5 !px-3 text-xs"
                    disabled={busy}
                    onClick={() => void submitCode()}
                  >
                    <Send size={14} />
                    Xác nhận nộp bài
                  </button>
                </div>
              </div>
            )}
          </>
        )}
      </div>

      {task && !alreadySubmitted && (
        <div className="chat-coding-modal-foot">
          <button
            type="button"
            className="secondary"
            disabled={busy || !code.trim()}
            onClick={() => void runCode()}
          >
            <Play size={15} />
            {busy ? "Đang chạy…" : "Chạy thử"}
          </button>
          <button
            type="button"
            className="primary"
            disabled={busy || !code.trim()}
            onClick={() => setConfirmingSubmit(true)}
          >
            <Send size={15} />
            Nộp bài
          </button>
        </div>
      )}
    </dialog>
  );
}
