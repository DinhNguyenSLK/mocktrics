"use client";
import { Suspense, useEffect, useMemo, useState, type FormEvent } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import {
  ArrowRight,
  BookOpenCheck,
  Check,
  CheckCircle2,
  Clock,
  CodeXml,
  Flag,
  Play,
  RotateCcw,
  Terminal,
  XCircle,
  Zap,
} from "lucide-react";
import { api, difficulties, message, types } from "@/lib/api";
import { ReportIssueModal } from "@/components/report-issue";
import type { Difficulty, Session } from "../practice/types";

type TopicSummary = {
  competency_id: string;
  role: "backend" | "frontend";
  name: string;
  total_questions: number;
  by_difficulty: Record<Difficulty, number>;
  by_type: Record<"technical" | "behavioral" | "situational", number>;
  topics: string[];
};

type PublicTask = {
  meta: {
    task_id: string;
    title: string;
    language: "python" | "javascript";
    entrypoint: string;
    difficulty: Difficulty;
    est_minutes?: number | null;
    limits: { time_s_per_test: number; memory_mb: number };
  };
  statement: string;
  starter: string;
  tests: { id: string; input: unknown[]; expected: unknown }[];
};

type CodingAttempt = {
  attempt_id: string;
  task_id: string;
  task_title: string;
  language: string;
  code: string;
  passed: number;
  failed: number;
  errors: number;
  timeout: number;
  runtime_ms: number;
  failed_cases: string[];
  created_at: number;
};

type CodingLibraryView = {
  tasks: PublicTask[];
  recent_attempts: CodingAttempt[];
};

type DrillRunResponse = {
  results: {
    passed: number;
    failed: number;
    errors: number;
    timeout: number;
    runtime_ms: number;
  };
  cases: { case_id: string; status: "passed" | "failed" | "error" | "timeout" }[];
  attempt: CodingAttempt;
};

function TheoryDrillTab() {
  const router = useRouter();
  const [topics, setTopics] = useState<TopicSummary[]>();
  const [role, setRole] = useState<"backend" | "frontend">("backend");
  const [level, setLevel] = useState<"intern" | "junior">("intern");
  const [difficulty, setDifficulty] = useState<"all" | Difficulty>("all");
  const [qType, setQType] = useState<
    "all" | "technical" | "behavioral" | "situational"
  >("all");
  const [duration, setDuration] = useState(10);
  const [selected, setSelected] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let alive = true;
    api<TopicSummary[]>("quick-practice/topics")
      .then((rows) => {
        if (!alive) return;
        setTopics(rows);
        const first = rows.find((r) => r.role === "backend");
        if (first) setSelected([first.competency_id]);
      })
      .catch((err) => {
        if (alive) setError(message(err));
      });
    return () => {
      alive = false;
    };
  }, []);

  const roleTopics = useMemo(
    () => (topics ?? []).filter((t) => t.role === role),
    [topics, role],
  );

  function switchRole(next: "backend" | "frontend") {
    setRole(next);
    const first = (topics ?? []).find((t) => t.role === next);
    setSelected(first ? [first.competency_id] : []);
  }

  function toggle(cid: string) {
    setSelected((prev) =>
      prev.includes(cid) ? prev.filter((id) => id !== cid) : [...prev, cid],
    );
  }

  function matchingCount(item: TopicSummary) {
    if (difficulty !== "all") return item.by_difficulty[difficulty] ?? 0;
    if (qType !== "all") return item.by_type[qType] ?? 0;
    return item.total_questions;
  }

  async function launch(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!selected.length) {
      setError("Hãy chọn ít nhất 1 chủ đề để bắt đầu phiên luyện nhanh.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const session = await api<Session>("quick-practice/start", "POST", {
        consent: true,
        role,
        target_level: level,
        competency_ids: selected,
        difficulty,
        question_type: qType,
        duration_min: duration,
      });
      router.push("/practice?session=" + encodeURIComponent(session.session_id));
    } catch (err) {
      setError(message(err));
      setBusy(false);
    }
  }

  return (
    <form className="panel stack" onSubmit={launch}>
      <div>
        <h2>Luyện nhanh Lý thuyết & Tình huống (10–15 phút)</h2>
        <p className="muted mt-1">
          Chọn chủ đề, độ khó và thời lượng để vào phiên luyện mini với AI ngay
          lập tức. Đề bài được bốc ngẫu nhiên theo tiêu chí để giữ cảm giác
          phỏng vấn thực tế.
        </p>
      </div>

      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
        <label>
          Vị trí
          <select
            value={role}
            onChange={(e) =>
              switchRole(e.target.value as "backend" | "frontend")
            }
          >
            <option value="backend">Backend</option>
            <option value="frontend">Frontend</option>
          </select>
        </label>
        <label>
          Cấp bậc
          <select
            value={level}
            onChange={(e) => setLevel(e.target.value as "intern" | "junior")}
          >
            <option value="intern">Intern</option>
            <option value="junior">Junior</option>
          </select>
        </label>
        <label>
          Độ khó
          <select
            value={difficulty}
            onChange={(e) => setDifficulty(e.target.value as "all" | Difficulty)}
          >
            <option value="all">Tất cả độ khó</option>
            <option value="easy">Dễ</option>
            <option value="medium">Trung bình</option>
            <option value="hard">Khó</option>
          </select>
        </label>
        <label>
          Loại câu hỏi
          <select
            value={qType}
            onChange={(e) =>
              setQType(
                e.target.value as
                  | "all"
                  | "technical"
                  | "behavioral"
                  | "situational",
              )
            }
          >
            <option value="all">Tất cả loại</option>
            {Object.entries(types).map(([key, labelText]) => (
              <option key={key} value={key}>
                {labelText}
              </option>
            ))}
          </select>
        </label>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2 flex-wrap">
          <span className="text-sm font-semibold text-slate-700">
            Thời lượng:
          </span>
          {[10, 15, 20].map((mins) => (
            <button
              key={mins}
              type="button"
              className={
                duration === mins ? "setup-preset active" : "setup-preset"
              }
              onClick={() => setDuration(mins)}
            >
              <Clock size={13} aria-hidden />
              {mins} phút
            </button>
          ))}
        </div>
        <span className="pill">Đã chọn {selected.length} chủ đề</span>
      </div>

      {!topics && !error ? (
        <p role="status">Đang tải danh mục chủ đề…</p>
      ) : (
        <div className="qp-topic-grid">
          {roleTopics.map((item) => {
            const active = selected.includes(item.competency_id);
            const count = matchingCount(item);
            return (
              <button
                key={item.competency_id}
                type="button"
                aria-pressed={active}
                className={active ? "qp-topic-card selected" : "qp-topic-card"}
                onClick={() => toggle(item.competency_id)}
              >
                <div className="flex items-start justify-between gap-2">
                  <span className="setup-comp-check mt-0.5" aria-hidden>
                    {active && <Check size={12} />}
                  </span>
                  <span className="qp-count-pill">{count} câu khả dụng</span>
                </div>
                <strong className="block text-left text-sm leading-snug mt-2">
                  {item.name}
                </strong>
                <div className="flex flex-wrap gap-1.5 mt-2">
                  <span className="qp-mini-tag">
                    Dễ {item.by_difficulty.easy}
                  </span>
                  <span className="qp-mini-tag">
                    TB {item.by_difficulty.medium}
                  </span>
                  <span className="qp-mini-tag">
                    Khó {item.by_difficulty.hard}
                  </span>
                </div>
              </button>
            );
          })}
        </div>
      )}

      {error && <p role="alert">{error}</p>}

      <div className="flex items-center justify-between gap-3 flex-wrap pt-2 border-t border-slate-200">
        <p className="muted text-xs">
          Phiên luyện nhanh được lưu lịch sử và hỗ trợ chấm điểm Rubric chi tiết
          sau khi kết thúc.
        </p>
        <button
          type="submit"
          className="primary"
          disabled={busy || selected.length === 0}
        >
          <Zap size={16} />
          {busy ? "Đang tạo phiên mini…" : `Bắt đầu luyện ${duration} phút`}
          <ArrowRight size={15} />
        </button>
      </div>
    </form>
  );
}

function CodingDrillTab({ initialTaskId }: { initialTaskId?: string | null }) {
  const [library, setLibrary] = useState<CodingLibraryView>();
  const [diffFilter, setDiffFilter] = useState<"all" | Difficulty>("all");
  const [langFilter, setLangFilter] = useState<"all" | "python" | "javascript">(
    "all",
  );
  const [activeId, setActiveId] = useState<string>("");
  const [codeByTask, setCodeByTask] = useState<Record<string, string>>({});
  const [runResult, setRunResult] = useState<DrillRunResponse>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [reporting, setReporting] = useState(false);

  useEffect(() => {
    let alive = true;
    api<CodingLibraryView>("quick-practice/coding")
      .then((data) => {
        if (!alive) return;
        setLibrary(data);
        const preferred =
          (initialTaskId &&
            data.tasks.find((t) => t.meta.task_id === initialTaskId)?.meta
              .task_id) ||
          data.tasks[0]?.meta.task_id ||
          "";
        setActiveId(preferred);
        const initCode: Record<string, string> = {};
        for (const t of data.tasks) {
          const latest = data.recent_attempts.find(
            (a) => a.task_id === t.meta.task_id,
          );
          initCode[t.meta.task_id] = latest?.code ?? t.starter;
        }
        setCodeByTask(initCode);
      })
      .catch((err) => {
        if (alive) setError(message(err));
      });
    return () => {
      alive = false;
    };
  }, [initialTaskId]);

  const filteredTasks = useMemo(
    () =>
      (library?.tasks ?? []).filter(
        (t) =>
          (diffFilter === "all" || t.meta.difficulty === diffFilter) &&
          (langFilter === "all" || t.meta.language === langFilter),
      ),
    [library, diffFilter, langFilter],
  );

  const activeTask =
    filteredTasks.find((t) => t.meta.task_id === activeId) ?? filteredTasks[0];
  const currentCode = activeTask
    ? (codeByTask[activeTask.meta.task_id] ?? activeTask.starter)
    : "";

  async function runTests() {
    if (!activeTask || !currentCode.trim()) return;
    setBusy(true);
    setError("");
    try {
      const res = await api<DrillRunResponse>(
        `quick-practice/coding/${encodeURIComponent(activeTask.meta.task_id)}/run`,
        "POST",
        { code: currentCode },
      );
      setRunResult(res);
      setLibrary((prev) =>
        prev
          ? {
              ...prev,
              recent_attempts: [res.attempt, ...prev.recent_attempts].slice(
                0,
                30,
              ),
            }
          : prev,
      );
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  if (!library && !error)
    return <p role="status">Đang tải danh sách bài luyện code…</p>;

  const caseStatusMap = new Map(
    (runResult?.cases ?? []).map((c) => [c.case_id, c.status]),
  );

  return (
    <div className="stack">
      <div className="panel flex flex-wrap items-center justify-between gap-3 !py-4">
        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Lọc độ khó bài code"
            className="!w-auto"
            value={diffFilter}
            onChange={(e) => setDiffFilter(e.target.value as "all" | Difficulty)}
          >
            <option value="all">Mọi độ khó</option>
            <option value="easy">Dễ</option>
            <option value="medium">Trung bình</option>
            <option value="hard">Khó</option>
          </select>
          <select
            aria-label="Lọc ngôn ngữ"
            className="!w-auto"
            value={langFilter}
            onChange={(e) =>
              setLangFilter(
                e.target.value as "all" | "python" | "javascript",
              )
            }
          >
            <option value="all">Mọi ngôn ngữ</option>
            <option value="python">Python</option>
            <option value="javascript">JavaScript</option>
          </select>
        </div>
        <div className="flex flex-wrap gap-2">
          {filteredTasks.map((t) => {
            const isSel = activeTask?.meta.task_id === t.meta.task_id;
            return (
              <button
                key={t.meta.task_id}
                type="button"
                className={isSel ? "setup-preset active" : "setup-preset"}
                onClick={() => {
                  setActiveId(t.meta.task_id);
                  setRunResult(undefined);
                  setError("");
                }}
              >
                <CodeXml size={13} aria-hidden />
                {t.meta.title}
                <span className="opacity-70">
                  · {difficulties[t.meta.difficulty]}
                </span>
              </button>
            );
          })}
        </div>
      </div>

      {error && <p role="alert">{error}</p>}

      {!activeTask ? (
        <div className="panel empty">
          Không có bài lập trình phù hợp bộ lọc hiện tại.
        </div>
      ) : (
        <div className="qp-ide-grid">
          <section className="panel stack">
            <div className="flex items-start justify-between gap-3 flex-wrap">
              <div>
                <div className="flex items-center gap-2 flex-wrap mb-1">
                  <span className="tag">{activeTask.meta.task_id}</span>
                  <span className="pill capitalize">
                    {activeTask.meta.language}
                  </span>
                  <span className="pill">
                    {difficulties[activeTask.meta.difficulty]}
                  </span>
                </div>
                <h2>{activeTask.meta.title}</h2>
              </div>
              <button
                type="button"
                className="interview-ghost-btn"
                onClick={() => setReporting(true)}
              >
                <Flag size={13} />
                Báo lỗi đề
              </button>
            </div>

            <p className="whitespace-pre-wrap text-sm leading-relaxed text-slate-700">
              {activeTask.statement}
            </p>

            <div className="rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-xs text-slate-600 flex flex-wrap gap-4">
              <span>
                Hàm đầu vào:{" "}
                <strong className="font-mono text-slate-900">
                  {activeTask.meta.entrypoint}()
                </strong>
              </span>
              <span>
                Giới hạn:{" "}
                <strong>
                  {activeTask.meta.limits.time_s_per_test}s /{" "}
                  {activeTask.meta.limits.memory_mb}MB
                </strong>
              </span>
            </div>

            <div className="stack !gap-2">
              <strong className="text-sm">
                Sample Test Cases ({activeTask.tests.length})
              </strong>
              {activeTask.tests.map((tc) => {
                const st = caseStatusMap.get(tc.id);
                return (
                  <div
                    key={tc.id}
                    className={`qp-case-row${st ? ` ${st}` : ""}`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-xs font-semibold">
                        {tc.id}
                      </span>
                      {st === "passed" && (
                        <span className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-700">
                          <CheckCircle2 size={14} /> Đạt
                        </span>
                      )}
                      {st && st !== "passed" && (
                        <span className="inline-flex items-center gap-1 text-xs font-semibold text-red-700">
                          <XCircle size={14} />{" "}
                          {st === "timeout"
                            ? "Quá giờ"
                            : st === "error"
                              ? "Lỗi chạy"
                              : "Sai kết quả"}
                        </span>
                      )}
                    </div>
                    <div className="font-mono text-xs text-slate-600 mt-1 break-all">
                      Input: {JSON.stringify(tc.input)} → Expected:{" "}
                      {JSON.stringify(tc.expected)}
                    </div>
                  </div>
                );
              })}
            </div>
          </section>

          <section className="panel stack">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <div className="flex items-center gap-2">
                <Terminal size={17} className="text-indigo-600" />
                <strong>Trình soạn thảo ({activeTask.meta.language})</strong>
              </div>
              <button
                type="button"
                className="interview-ghost-btn"
                onClick={() =>
                  setCodeByTask((prev) => ({
                    ...prev,
                    [activeTask.meta.task_id]: activeTask.starter,
                  }))
                }
              >
                <RotateCcw size={13} />
                Khôi phục mã mẫu
              </button>
            </div>

            <textarea
              aria-label="Mã nguồn luyện tập"
              spellCheck={false}
              rows={15}
              value={currentCode}
              onChange={(e) =>
                setCodeByTask((prev) => ({
                  ...prev,
                  [activeTask.meta.task_id]: e.target.value,
                }))
              }
              className="resize-y w-full font-mono text-sm rounded-xl bg-slate-950 text-slate-100 p-4 leading-6"
            />

            <div className="flex items-center justify-between gap-3 flex-wrap">
              <span className="muted text-xs">
                Các lần trượt test case sẽ tự động lưu vào mục{" "}
                <strong>Lỗi cần ôn lại</strong>.
              </span>
              <button
                type="button"
                className="primary"
                disabled={busy || !currentCode.trim()}
                onClick={runTests}
              >
                <Play size={16} />
                {busy ? "Đang chạy Sandbox…" : "Chạy Sample Tests"}
              </button>
            </div>

            {runResult && (
              <div
                className={`rounded-xl border p-4 text-sm ${
                  runResult.results.failed +
                    runResult.results.errors +
                    runResult.results.timeout ===
                  0
                    ? "border-emerald-200 bg-emerald-50 text-emerald-900"
                    : "border-amber-200 bg-amber-50 text-amber-950"
                }`}
                role="status"
              >
                <strong>
                  Kết quả Sandbox: {runResult.results.passed} đạt ·{" "}
                  {runResult.results.failed} sai · {runResult.results.errors}{" "}
                  lỗi · {runResult.results.timeout} quá giờ (
                  {runResult.results.runtime_ms} ms)
                </strong>
              </div>
            )}
          </section>
        </div>
      )}

      {reporting && activeTask && (
        <ReportIssueModal
          targetType="coding_task"
          targetId={activeTask.meta.task_id}
          targetLabel={activeTask.meta.title}
          close={() => setReporting(false)}
        />
      )}
    </div>
  );
}

function QuickPracticeContent() {
  const params = useSearchParams();
  const initialTab = params.get("tab") === "coding" ? "coding" : "theory";
  const initialTask = params.get("task");
  const [tab, setTab] = useState<"theory" | "coding">(initialTab);

  return (
    <>
      <div className="heading flex-wrap">
        <div>
          <h1>Luyện nhanh & Thực hành</h1>
          <p>
            Ôn tập rời từng phần trong 10–15 phút theo chủ đề hoặc thực hành
            trực tiếp trên IDE lập trình.
          </p>
        </div>
      </div>

      <div className="portal-tabs" role="tablist" aria-label="Chế độ luyện nhanh">
        <button
          type="button"
          role="tab"
          aria-selected={tab === "theory"}
          className={tab === "theory" ? "portal-tab active" : "portal-tab"}
          onClick={() => setTab("theory")}
        >
          <BookOpenCheck size={16} />
          Lý thuyết & Tình huống
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "coding"}
          className={tab === "coding" ? "portal-tab active" : "portal-tab"}
          onClick={() => setTab("coding")}
        >
          <CodeXml size={16} />
          Luyện Code (IDE)
        </button>
      </div>

      {tab === "theory" ? (
        <TheoryDrillTab />
      ) : (
        <CodingDrillTab initialTaskId={initialTask} />
      )}
    </>
  );
}

export default function QuickPracticePage() {
  return (
    <Suspense fallback={<p>Đang tải chế độ luyện nhanh…</p>}>
      <QuickPracticeContent />
    </Suspense>
  );
}
