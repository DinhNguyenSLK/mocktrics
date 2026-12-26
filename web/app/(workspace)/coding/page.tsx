"use client";
import { useEffect, useState } from "react";
import {
  CheckCircle2,
  CodeXml,
  Play,
  Plus,
  Save,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { api, difficulties, message } from "@/lib/api";
import { useWorkspace } from "@/lib/workspace";
import { dateTime } from "../practice/types";

type Difficulty = keyof typeof difficulties;

type CaseItem = { id: string; input: unknown[]; expected: unknown };
type HiddenCaseItem = CaseItem & { category: string; check?: string | null };

type CodingTaskRow = {
  task_id: string;
  title: string;
  language: "python" | "javascript";
  entrypoint: string;
  difficulty: Difficulty;
  est_minutes: number;
  statement: string;
  starter_code: string;
  driver_code: string;
  public_tests: CaseItem[];
  hidden_tests: HiddenCaseItem[];
  reference_solution: string;
  discussion_prompts: string[];
  published: boolean;
  verified_at: number | null;
  is_custom: boolean;
};

type VerifyResult = {
  task_id: string;
  verified: boolean;
  public: { passed: number; failed: number; errors: number; timeout: number; runtime_ms: number };
  hidden: { passed: number; failed: number; errors: number; timeout: number; runtime_ms: number };
  runtime_ms: number;
  verified_at: number | null;
};

const DEFAULT_MINUTES: Record<Difficulty, number> = {
  easy: 5,
  medium: 10,
  hard: 15,
};

function blankTask(): CodingTaskRow {
  return {
    task_id: "ct-new-01",
    title: "Bài lập trình mới",
    language: "python",
    entrypoint: "solve",
    difficulty: "easy",
    est_minutes: 5,
    statement: "Mô tả yêu cầu bài toán, đầu vào, đầu ra và ràng buộc.",
    starter_code: "def solve(nums):\n    # Viết lời giải tại đây\n    return []\n",
    driver_code: "",
    public_tests: [{ id: "sample_1", input: [[1, 2]], expected: [1, 2] }],
    hidden_tests: [
      { id: "hidden_1", category: "edge", input: [[]], expected: [] },
    ],
    reference_solution: "def solve(nums):\n    return list(nums)\n",
    discussion_prompts: [
      "Giải thích độ phức tạp thời gian và bộ nhớ của lời giải.",
    ],
    published: false,
    verified_at: null,
    is_custom: true,
  };
}

function TaskStudio({
  initial,
  isNew,
  onSaved,
}: {
  initial: CodingTaskRow;
  isNew: boolean;
  onSaved: (saved: CodingTaskRow, created: boolean) => void;
}) {
  const [taskId, setTaskId] = useState(initial.task_id);
  const [title, setTitle] = useState(initial.title);
  const [language, setLanguage] = useState<"python" | "javascript">(
    initial.language,
  );
  const [entrypoint, setEntrypoint] = useState(initial.entrypoint);
  const [difficulty, setDifficulty] = useState<Difficulty>(initial.difficulty);
  const [minutes, setMinutes] = useState(String(initial.est_minutes));
  const [statement, setStatement] = useState(initial.statement ?? "");
  const [starterCode, setStarterCode] = useState(initial.starter_code ?? "");
  const [driverCode, setDriverCode] = useState(initial.driver_code ?? "");
  const [referenceSolution, setReferenceSolution] = useState(
    initial.reference_solution ?? "",
  );
  const [pubJson, setPubJson] = useState(() =>
    JSON.stringify(initial.public_tests ?? [], null, 2),
  );
  const [hidJson, setHidJson] = useState(() =>
    JSON.stringify(initial.hidden_tests ?? [], null, 2),
  );
  const [published, setPublished] = useState(initial.published ?? true);
  const [verifiedAt, setVerifiedAt] = useState<number | null>(
    initial.verified_at,
  );
  const [editorTab, setEditorTab] = useState<"code" | "tests" | "verify">(
    "code",
  );
  const [verifyResult, setVerifyResult] = useState<VerifyResult>();
  const [busy, setBusy] = useState(false);
  const [verifying, setVerifying] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  function parseTests(): { pub: CaseItem[]; hid: HiddenCaseItem[] } | null {
    try {
      const pub = JSON.parse(pubJson) as CaseItem[];
      const hid = JSON.parse(hidJson) as HiddenCaseItem[];
      if (!Array.isArray(pub) || pub.length === 0) {
        setError("Sample Test Cases phải là mảng JSON có ít nhất 1 phần tử.");
        return null;
      }
      if (!Array.isArray(hid)) {
        setError("Hidden Test Cases phải là mảng JSON hợp lệ.");
        return null;
      }
      return { pub, hid };
    } catch {
      setError("Định dạng JSON của Sample/Hidden Test Cases chưa hợp lệ.");
      return null;
    }
  }

  async function save() {
    setError("");
    setNotice("");
    const parsedMinutes = Number(minutes);
    if (
      !Number.isInteger(parsedMinutes) ||
      parsedMinutes < 1 ||
      parsedMinutes > 60
    ) {
      setError("Thời gian phải là số nguyên từ 1 đến 60 phút.");
      return;
    }
    const tests = parseTests();
    if (!tests) return;

    setBusy(true);
    try {
      if (isNew) {
        const created = await api<CodingTaskRow>("admin/coding-tasks", "POST", {
          task_id: taskId.trim(),
          title: title.trim(),
          language,
          entrypoint: entrypoint.trim(),
          difficulty,
          est_minutes: parsedMinutes,
          statement,
          starter_code: starterCode,
          driver_code: driverCode,
          public_tests: tests.pub,
          hidden_tests: tests.hid,
          reference_solution: referenceSolution,
          discussion_prompts: initial.discussion_prompts,
          published,
        });
        setNotice("Đã tạo bài lập trình mới.");
        onSaved(created, true);
      } else {
        const updated = await api<CodingTaskRow>(
          `admin/coding-tasks/${encodeURIComponent(initial.task_id)}`,
          "PUT",
          {
            title: title.trim(),
            language,
            entrypoint: entrypoint.trim(),
            difficulty,
            est_minutes: parsedMinutes,
            statement,
            starter_code: starterCode,
            driver_code: driverCode,
            public_tests: tests.pub,
            hidden_tests: tests.hid,
            reference_solution: referenceSolution,
            discussion_prompts: initial.discussion_prompts,
            published,
          },
        );
        setNotice("Đã lưu cấu hình bài lập trình.");
        onSaved(updated, false);
      }
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  async function runVerify() {
    setError("");
    setNotice("");
    if (isNew) {
      setError("Hãy lưu bài lập trình trước khi chạy Verify Sandbox.");
      return;
    }
    const tests = parseTests();
    if (!tests) return;
    setVerifying(true);
    setVerifyResult(undefined);
    try {
      const res = await api<VerifyResult>(
        `admin/coding-tasks/${encodeURIComponent(initial.task_id)}/verify`,
        "POST",
        {
          reference_solution: referenceSolution,
          public_tests: tests.pub,
          hidden_tests: tests.hid,
        },
      );
      setVerifyResult(res);
      if (res.verified && res.verified_at) {
        setVerifiedAt(res.verified_at);
        setNotice("Verify thành công! Reference solution vượt qua toàn bộ Sample & Hidden test cases.");
      }
    } catch (err) {
      setError(message(err));
    } finally {
      setVerifying(false);
    }
  }

  return (
    <section className="panel stack">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2 flex-wrap mb-1">
            <span className="tag">{isNew ? "Bài mới" : initial.task_id}</span>
            <span className={published ? "pill" : "tag locked"}>
              {published ? "Đang xuất bản" : "Bản nháp"}
            </span>
            {verifiedAt && (
              <span className="pill">
                <ShieldCheck size={13} className="mr-1" />
                Đã Verify · {dateTime(verifiedAt)}
              </span>
            )}
          </div>
          <h2>{isNew ? "Tạo bài Coding mới" : title}</h2>
        </div>

        <div className="flex items-center gap-2.5 flex-wrap">
          <button
            type="button"
            className="secondary"
            disabled={verifying || busy || isNew}
            onClick={runVerify}
          >
            <Play size={15} />
            {verifying ? "Đang Verify Sandbox…" : "Verify Reference Solution"}
          </button>
          <button
            type="button"
            className="primary"
            disabled={busy || verifying}
            onClick={save}
          >
            <Save size={15} />
            {busy ? "Đang lưu…" : isNew ? "Tạo bài mới" : "Lưu thay đổi"}
          </button>
        </div>
      </div>

      {notice && (
        <p className="notice" role="status">
          {notice}
        </p>
      )}
      {error && <p role="alert">{error}</p>}

      {verifyResult && (
        <div
          className={`rounded-xl border p-4 text-sm flex items-start gap-3 ${
            verifyResult.verified
              ? "border-emerald-200 bg-emerald-50 text-emerald-900"
              : "border-red-200 bg-red-50 text-red-900"
          }`}
          role="status"
        >
          {verifyResult.verified ? (
            <CheckCircle2 size={18} className="shrink-0 mt-0.5 text-emerald-600" />
          ) : (
            <XCircle size={18} className="shrink-0 mt-0.5 text-red-700" />
          )}
          <div>
            <strong>
              {verifyResult.verified
                ? "Verify ĐẠT — Sẵn sàng xuất bản"
                : "Verify THẤT BẠI — Kiểm tra lại lời giải chuẩn hoặc test case"}
            </strong>
            <p className="text-xs mt-1">
              Sample: {verifyResult.public.passed} đạt /{" "}
              {verifyResult.public.failed} sai / {verifyResult.public.errors}{" "}
              lỗi · Hidden: {verifyResult.hidden.passed} đạt /{" "}
              {verifyResult.hidden.failed} sai / {verifyResult.hidden.errors}{" "}
              lỗi · Tổng thời gian: {verifyResult.runtime_ms} ms
            </p>
          </div>
        </div>
      )}

      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
        <label>
          Mã bài (task_id)
          <input
            value={taskId}
            disabled={!isNew}
            onChange={(e) => setTaskId(e.target.value)}
            placeholder="ct-07"
          />
        </label>
        <label>
          Tiêu đề bài toán
          <input value={title} onChange={(e) => setTitle(e.target.value)} />
        </label>
        <label>
          Ngôn ngữ
          <select
            value={language}
            onChange={(e) =>
              setLanguage(e.target.value as "python" | "javascript")
            }
          >
            <option value="python">Python</option>
            <option value="javascript">JavaScript</option>
          </select>
        </label>
        <label>
          Hàm đầu vào (entrypoint)
          <input
            value={entrypoint}
            onChange={(e) => setEntrypoint(e.target.value)}
          />
        </label>
      </div>

      <div className="grid sm:grid-cols-3 gap-3 items-end">
        <label>
          Độ khó
          <select
            aria-label={`Độ khó ${taskId}`}
            value={difficulty}
            onChange={(e) => {
              const next = e.target.value as Difficulty;
              setDifficulty(next);
              setMinutes(String(DEFAULT_MINUTES[next]));
            }}
          >
            <option value="easy">Dễ</option>
            <option value="medium">Trung bình</option>
            <option value="hard">Khó</option>
          </select>
        </label>
        <label>
          Thời gian (phút)
          <input
            aria-label={`Thời gian ${taskId}`}
            type="number"
            min={1}
            max={60}
            value={minutes}
            onChange={(e) => setMinutes(e.target.value)}
          />
        </label>
        <label className="!flex items-center gap-2.5 !font-normal text-sm h-[42px]">
          <input
            type="checkbox"
            checked={published}
            onChange={(e) => setPublished(e.target.checked)}
          />
          Xuất bản cho ứng viên luyện tập
        </label>
      </div>

      <div className="portal-tabs" role="tablist">
        <button
          type="button"
          role="tab"
          aria-selected={editorTab === "code"}
          className={editorTab === "code" ? "portal-tab active" : "portal-tab"}
          onClick={() => setEditorTab("code")}
        >
          Đề bài, Starter & Driver Code
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={editorTab === "tests"}
          className={editorTab === "tests" ? "portal-tab active" : "portal-tab"}
          onClick={() => setEditorTab("tests")}
        >
          Sample & Hidden Test Cases
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={editorTab === "verify"}
          className={
            editorTab === "verify" ? "portal-tab active" : "portal-tab"
          }
          onClick={() => setEditorTab("verify")}
        >
          Reference Solution (Private)
        </button>
      </div>

      {editorTab === "code" && (
        <div className="stack">
          <label>
            Đề bài (Markdown)
            <textarea
              rows={5}
              value={statement}
              onChange={(e) => setStatement(e.target.value)}
              className="interview-textarea"
            />
          </label>
          <div className="grid lg:grid-cols-2 gap-4">
            <label>
              starter_code (mã khởi tạo cho ứng viên)
              <textarea
                rows={10}
                spellCheck={false}
                value={starterCode}
                onChange={(e) => setStarterCode(e.target.value)}
                className="font-mono text-xs rounded-xl bg-slate-950 text-slate-100 p-3.5 leading-5"
              />
            </label>
            <label>
              driver_code (khung chạy kiểm thử Sandbox)
              <textarea
                rows={10}
                spellCheck={false}
                value={driverCode}
                onChange={(e) => setDriverCode(e.target.value)}
                className="font-mono text-xs rounded-xl bg-slate-900 text-slate-200 p-3.5 leading-5"
              />
            </label>
          </div>
        </div>
      )}

      {editorTab === "tests" && (
        <div className="grid lg:grid-cols-2 gap-4">
          <label>
            Sample Test Cases (public_tests.json)
            <textarea
              rows={12}
              spellCheck={false}
              value={pubJson}
              onChange={(e) => setPubJson(e.target.value)}
              className="font-mono text-xs rounded-xl bg-slate-50 border border-slate-300 p-3.5 leading-5"
            />
          </label>
          <label>
            Hidden Test Cases (hidden_tests.json · Chỉ Admin & Sandbox)
            <textarea
              rows={12}
              spellCheck={false}
              value={hidJson}
              onChange={(e) => setHidJson(e.target.value)}
              className="font-mono text-xs rounded-xl bg-slate-50 border border-slate-300 p-3.5 leading-5"
            />
          </label>
        </div>
      )}

      {editorTab === "verify" && (
        <div className="stack">
          <p className="muted text-xs">
            Lời giải chuẩn chỉ dùng nội bộ cho nút{" "}
            <strong>Verify Reference Solution</strong> chạy kiểm chứng trên
            Docker Sandbox trước khi xuất bản; tuyệt đối không lộ cho ứng viên.
          </p>
          <label>
            reference_solution ({language})
            <textarea
              rows={13}
              spellCheck={false}
              value={referenceSolution}
              onChange={(e) => setReferenceSolution(e.target.value)}
              className="font-mono text-xs rounded-xl bg-slate-950 text-slate-100 p-3.5 leading-5"
            />
          </label>
        </div>
      )}
    </section>
  );
}

export default function AdminCodingPage() {
  const { user } = useWorkspace();
  const [tasks, setTasks] = useState<CodingTaskRow[]>();
  const [selectedId, setSelectedId] = useState<string>("");
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (user.role !== "admin") return;
    let active = true;
    api<CodingTaskRow[]>("admin/coding-tasks")
      .then((rows) => {
        if (!active) return;
        setTasks(rows);
        if (rows.length > 0) setSelectedId(rows[0].task_id);
      })
      .catch((err) => {
        if (active) setError(message(err));
      });
    return () => {
      active = false;
    };
  }, [user.role]);

  if (user.role !== "admin")
    return <p role="alert">Chỉ quản trị viên được truy cập.</p>;

  const counts: Record<Difficulty, number> = { easy: 0, medium: 0, hard: 0 };
  for (const task of tasks ?? []) counts[task.difficulty]++;
  const activeTask = tasks?.find((t) => t.task_id === selectedId);

  return (
    <>
      <div className="heading flex-wrap">
        <div>
          <h1>Kho bài Coding & Sandbox</h1>
          <p>
            Quản lý đề code, starter_code, driver_code, Sample/Hidden test cases
            và chạy Verify với reference_solution trước khi xuất bản.
          </p>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <span className="pill">
            <CodeXml size={14} className="mr-1" />
            Dễ: {counts.easy} · TB: {counts.medium} · Khó: {counts.hard}
          </span>
          <button
            type="button"
            className="primary"
            onClick={() => setCreating(true)}
          >
            <Plus size={16} />
            Thêm bài Coding
          </button>
        </div>
      </div>

      {error && <p role="alert">{error}</p>}
      {!tasks && !error && (
        <p role="status">Đang tải danh sách bài lập trình…</p>
      )}

      {tasks && (
        <div className="admin-split-grid">
          <section className="panel stack !gap-2 !p-4">
            <strong className="text-sm px-1">
              Danh sách bài ({tasks.length})
            </strong>
            {tasks.map((task) => {
              const active = !creating && task.task_id === selectedId;
              return (
                <button
                  key={task.task_id}
                  type="button"
                  className={
                    active ? "admin-task-item active" : "admin-task-item"
                  }
                  onClick={() => {
                    setCreating(false);
                    setSelectedId(task.task_id);
                  }}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs font-semibold">
                      {task.task_id}
                    </span>
                    <span className="text-xs text-slate-500">
                      {difficulties[task.difficulty]} · {task.est_minutes}p
                    </span>
                  </div>
                  <strong className="block text-sm text-left truncate mt-0.5">
                    {task.title}
                  </strong>
                  <div className="flex items-center gap-1.5 mt-1.5 flex-wrap">
                    <span className="qp-mini-tag capitalize">
                      {task.language}
                    </span>
                    <span className="qp-mini-tag">
                      {(task.public_tests ?? []).length} sample /{" "}
                      {(task.hidden_tests ?? []).length} hidden
                    </span>
                    {!task.published && (
                      <span className="qp-mini-tag">Nháp</span>
                    )}
                    {task.verified_at && (
                      <span className="qp-mini-tag !text-emerald-700">
                        ✓ Verified
                      </span>
                    )}
                  </div>
                </button>
              );
            })}
          </section>

          {creating ? (
            <TaskStudio
              key="new"
              initial={blankTask()}
              isNew
              onSaved={(saved) => {
                setTasks((prev) => [...(prev ?? []), saved]);
                setCreating(false);
                setSelectedId(saved.task_id);
              }}
            />
          ) : (
            activeTask && (
              <TaskStudio
                key={activeTask.task_id}
                initial={activeTask}
                isNew={false}
                onSaved={(updated) =>
                  setTasks((prev) =>
                    prev?.map((row) =>
                      row.task_id === updated.task_id ? updated : row,
                    ),
                  )
                }
              />
            )
          )}
        </div>
      )}
    </>
  );
}
