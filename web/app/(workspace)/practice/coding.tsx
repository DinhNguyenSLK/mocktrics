import { useEffect, useState, type FormEvent } from "react";
import { CodeXml, Play } from "lucide-react";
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
function Tests({ result, hidden }: { result: Result; hidden: number | null }) {
  return (
    <div className="rounded-xl bg-slate-100 p-4" role="status">
      <strong>Kiểm thử công khai</strong>
      <p>
        {result.passed} đạt · {result.failed} sai · {result.errors} lỗi ·{" "}
        {result.timeout} quá giờ · {result.runtime_ms} ms
      </p>
      {hidden !== null && <p>Đạt {hidden} kiểm thử ẩn.</p>}
    </div>
  );
}
function Exercise({
  view,
  run,
  submit,
}: {
  view: View;
  run: (code: string) => void;
  submit: (code: string) => void;
}) {
  const task = view.task!;
  const [code, setCode] = useState(task.starter);
  return (
    <>
      <p className="whitespace-pre-wrap">{task.statement}</p>
      <details>
        <summary className="cursor-pointer">Ví dụ kiểm thử công khai</summary>
        {task.tests.map((t) => (
          <p key={t.id} className="font-mono mt-2">
            {JSON.stringify(t.input)} → {JSON.stringify(t.expected)}
          </p>
        ))}
      </details>
      <label>
        Mã nguồn ({task.meta.language})
        <textarea
          spellCheck={false}
          className="resize-y w-full font-mono rounded-xl bg-slate-950 text-slate-100 p-4 leading-6"
          rows={13}
          value={code}
          onChange={(event) => setCode(event.target.value)}
        />
      </label>
      <div className="flex flex-wrap gap-3">
        <button
          type="button"
          className="secondary"
          disabled={!code.trim()}
          onClick={() => run(code)}
        >
          <Play size={16} />
          Chạy thử
        </button>
        <button
          type="button"
          className="primary"
          disabled={!code.trim()}
          onClick={() => {
            if (
              confirm(
                "Sau khi nộp bạn sẽ chuyển sang giải thích và không thể sửa mã. Xác nhận nộp bài?",
              )
            )
              submit(code);
          }}
        >
          Nộp bài
        </button>
      </div>
    </>
  );
}

type Props = {
  path: string;
  active: boolean;
  defaultOpen?: boolean;
  refresh: () => Promise<void>;
  setBusy: (value: boolean) => void;
};
export function Coding({
  path,
  active,
  defaultOpen = false,
  refresh,
  setBusy,
}: Props) {
  const [view, setView] = useState<View>();
  const [trial, setTrial] = useState<Result>();
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  useEffect(() => {
    let mounted = true;
    api<View>(path)
      .then((result) => {
        if (mounted) setView(result);
      })
      .catch((err) => {
        if (mounted) setError(message(err));
      });
    return () => {
      mounted = false;
    };
  }, [path]);
  async function act(endpoint: string, body: object) {
    setBusy(true);
    setLoading(true);
    setError("");
    setTrial(undefined);
    try {
      if (endpoint === "/run")
        setTrial(await api<Result>(path + endpoint, "POST", body));
      else {
        setView(await api<View>(path + endpoint, "POST", body));
        await refresh();
      }
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
      setLoading(false);
    }
  }
  function explain(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void act("/explain", {
      index: view?.question_index,
      answer: new FormData(event.currentTarget).get("explanation"),
    });
  }
  if (!view && !error) return active ? <p>Đang tải bài lập trình…</p> : null;
  const result = view?.public ?? trial;
  return (
    <section className="panel stack wrap-anywhere">
      <div className="flex items-center gap-3">
        <CodeXml size={21} />
        <h2>{view?.task?.meta.title ?? "Bài lập trình"}</h2>
      </div>
      {error && (
        <p role="alert">
          {error} <button onClick={() => location.reload()}>Tải lại</button>
        </p>
      )}
      {loading && <p role="status">Đang xử lý bài lập trình…</p>}
      {view &&
        !view.task &&
        (view.available.length ? (
          <details open={defaultOpen}>
            <summary className="cursor-pointer font-semibold text-indigo-700">
              Chọn bài lập trình
            </summary>
            <p className="muted my-3">
              Bạn có thể chọn một bài phù hợp. Đồng hồ toàn phiên vẫn chạy; hoàn
              tất phần giải thích để tiếp tục hoặc kết thúc buổi luyện.
            </p>
            <div className="grid gap-2">
              {view.available.map((task) => (
                <button
                  key={task.task_id}
                  type="button"
                  className="secondary justify-between"
                  onClick={() => act("", { task_id: task.task_id })}
                >
                  <span>
                    {task.title} · {task.language}
                  </span>
                  <span className="muted text-xs">
                    {task.difficulty ? difficulties[task.difficulty] : "Dễ"}
                    {task.est_minutes ? ` · ${task.est_minutes} phút` : ""}
                  </span>
                </button>
              ))}
            </div>
          </details>
        ) : (
          <p className="muted">Chưa có bài lập trình khả dụng ở độ khó này.</p>
        ))}
      {view?.task && !view.question && !view.completed && active && (
        <Exercise
          view={view}
          run={(code) => act("/run", { code })}
          submit={(code) => act("/submit", { code })}
        />
      )}
      {view && result && <Tests result={result} hidden={view.hidden_passed} />}
      {view?.question && (
        <form key={view.question_index} className="stack" onSubmit={explain}>
          <strong>Giải thích · Câu {view.question_index}</strong>
          <p>{view.question}</p>
          <label>
            Giải thích của bạn
            <textarea
              name="explanation"
              rows={4}
              required
              maxLength={4000}
              className="rounded-xl border border-slate-300 p-3"
            />
          </label>
          <button className="primary">Gửi giải thích</button>
        </form>
      )}
      {view?.completed && (
        <p className="muted">Đã hoàn thành phần lập trình.</p>
      )}
    </section>
  );
}
