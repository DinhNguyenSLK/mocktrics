"use client";
import { useEffect, useState } from "react";
import { Check, CodeXml, Save } from "lucide-react";
import { api, difficulties, message } from "@/lib/api";
import { useWorkspace } from "@/lib/workspace";

type Difficulty = keyof typeof difficulties;

type CodingTaskRow = {
  task_id: string;
  title: string;
  language: string;
  entrypoint: string;
  difficulty: Difficulty;
  est_minutes: number;
};

const DEFAULT_MINUTES: Record<Difficulty, number> = {
  easy: 5,
  medium: 10,
  hard: 15,
};

function TaskEditorRow({
  item,
  onSaved,
}: {
  item: CodingTaskRow;
  onSaved: (updated: CodingTaskRow) => void;
}) {
  const [difficulty, setDifficulty] = useState<Difficulty>(item.difficulty);
  const [minutes, setMinutes] = useState(String(item.est_minutes));
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState("");

  const dirty =
    difficulty !== item.difficulty || Number(minutes) !== item.est_minutes;

  function changeDifficulty(next: Difficulty) {
    setDifficulty(next);
    setMinutes(String(DEFAULT_MINUTES[next]));
    setSaved(false);
  }

  async function save() {
    const parsed = Number(minutes);
    if (!Number.isInteger(parsed) || parsed < 1 || parsed > 60) {
      setError("Thời gian phải là số nguyên từ 1 đến 60 phút.");
      return;
    }
    setBusy(true);
    setError("");
    setSaved(false);
    try {
      const updated = await api<CodingTaskRow>(
        "admin/coding-tasks/" + encodeURIComponent(item.task_id),
        "PUT",
        { difficulty, est_minutes: parsed },
      );
      onSaved(updated);
      setSaved(true);
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <article className="panel stack">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <div className="flex items-center gap-2 flex-wrap mb-1">
            <span className="tag">{item.task_id}</span>
            <span className="pill capitalize">{item.language}</span>
            <span className="muted text-xs font-mono">{item.entrypoint}()</span>
          </div>
          <h2>{item.title}</h2>
        </div>

        <div className="flex flex-wrap items-end gap-3">
          <label className="w-36">
            Độ khó
            <select
              aria-label={`Độ khó ${item.task_id}`}
              value={difficulty}
              disabled={busy}
              onChange={(e) => changeDifficulty(e.target.value as Difficulty)}
            >
              <option value="easy">Dễ</option>
              <option value="medium">Trung bình</option>
              <option value="hard">Khó</option>
            </select>
          </label>

          <label className="w-32">
            Thời gian (phút)
            <input
              aria-label={`Thời gian ${item.task_id}`}
              type="number"
              min={1}
              max={60}
              disabled={busy}
              value={minutes}
              onChange={(e) => {
                setMinutes(e.target.value);
                setSaved(false);
              }}
            />
          </label>

          <button
            type="button"
            className="primary"
            disabled={busy || !dirty}
            onClick={save}
          >
            {saved && !dirty ? <Check size={16} /> : <Save size={16} />}
            {busy ? "Đang lưu…" : saved && !dirty ? "Đã lưu" : "Lưu"}
          </button>
        </div>
      </div>

      {error && <p role="alert">{error}</p>}
    </article>
  );
}

export default function AdminCodingPage() {
  const { user } = useWorkspace();
  const [tasks, setTasks] = useState<CodingTaskRow[]>();
  const [error, setError] = useState("");

  useEffect(() => {
    if (user.role !== "admin") return;
    let active = true;
    api<CodingTaskRow[]>("admin/coding-tasks")
      .then((rows) => {
        if (active) setTasks(rows);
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

  return (
    <>
      <div className="heading flex-wrap">
        <div>
          <h1>Quản lý bài lập trình</h1>
          <p>
            Bài lập trình áp dụng chung cho mọi vị trí theo độ khó. Mặc định: Dễ
            5 phút, Trung bình 10 phút, Khó 15 phút.
          </p>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <span className="pill">
            <CodeXml size={14} className="mr-1" />
            Dễ: {counts.easy}
          </span>
          <span className="pill">Trung bình: {counts.medium}</span>
          <span className="pill">Khó: {counts.hard}</span>
        </div>
      </div>

      {error && <p role="alert">{error}</p>}
      {!tasks && !error && <p role="status">Đang tải danh sách bài lập trình…</p>}

      {tasks && (
        <div className="stack">
          {tasks.map((task) => (
            <TaskEditorRow
              key={task.task_id}
              item={task}
              onSaved={(updated) =>
                setTasks((prev) =>
                  prev?.map((row) =>
                    row.task_id === updated.task_id ? updated : row,
                  ),
                )
              }
            />
          ))}
        </div>
      )}
    </>
  );
}
