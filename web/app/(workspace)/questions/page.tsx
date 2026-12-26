"use client";
import { FormEvent, useState, Suspense } from "react";
import { useSearchParams } from "next/navigation";
import { Search, Sparkles, ChevronLeft, ChevronRight } from "lucide-react";
import { useWorkspace } from "@/lib/workspace";
import { Question, api, difficulties, message, types } from "@/lib/api";
import { Detail, QuestionRow } from "@/components/question";
import { QuestionEditor } from "./editor";

import { visibleQuestions } from "@/lib/question-filter";
const size = 10;

function Filters({
  label,
  value,
  options,
  change,
}: {
  label: string;
  value: string;
  options: Record<string, string>;
  change: (x: string) => void;
}) {
  return (
    <select
      aria-label={label}
      value={value}
      onChange={(e) => change(e.target.value)}
    >
      <option value="">{label}</option>
      {Object.entries(options).map(([key, name]) => (
        <option key={key} value={key}>
          {name}
        </option>
      ))}
    </select>
  );
}

export default function Questions() {
  return (
    <Suspense fallback={<p>Đang tải bộ lọc…</p>}>
      <QuestionBank />
    </Suspense>
  );
}

function QuestionBank() {
  const params = useSearchParams();
  return <Results key={params.toString()} params={params} />;
}
function Results({ params }: { params: Pick<URLSearchParams, "get"> }) {
  const {
    user,
    catalog: { questions, competencies },
  } = useWorkspace();

  const [role, setRole] = useState(params.get("role") || "");
  const [type, setType] = useState(params.get("type") || "");
  const [skill, setSkill] = useState(params.get("competency") || "");
  const [difficulty, setDifficulty] = useState("");
  const [query, setQuery] = useState("");
  const [semantic, setSemantic] = useState(false);
  const [matches, setMatches] = useState<string[]>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [page, setPage] = useState(0);
  const [selected, setSelected] = useState<Question>();
  const [editing, setEditing] = useState("");
  const visible = visibleQuestions(
    { questions, competencies },
    { role, type, skill, difficulty, query, semantic, matches },
  );
  const pages = Math.ceil(visible.length / size);
  function reset() {
    setMatches(undefined);
    setPage(0);
    setError("");
  }
  function clear() {
    reset();
    setRole("");
    setType("");
    setDifficulty("");
    setSkill("");
    setQuery("");
    setSemantic(false);
  }
  async function submit(e: FormEvent) {
    e.preventDefault();
    reset();
    if (!semantic) return;
    if (!role || !query.trim()) {
      setError("Chọn vị trí và nhập nội dung cần tìm.");
      return;
    }
    setBusy(true);
    try {
      setMatches(
        await api<string[]>("questions/search", "POST", {
          query,
          role,
          competency: skill || null,
          difficulty: difficulty || null,
          question_type: type || null,
          limit: 10,
        }),
      );
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <section className="heading">
        <div>
          <h1>Kho câu hỏi</h1>
          <p>Tra cứu câu hỏi và gợi ý hỏi sâu cho từng năng lực.</p>
        </div>
      </section>
      <form className="panel" onSubmit={submit}>
        <fieldset disabled={busy} onChange={reset}>
          <div className="search-line">
            <div className="password">
              <input
                type="search"
                aria-label="Tìm câu hỏi"
                maxLength={500}
                placeholder={
                  semantic
                    ? "Mô tả kiến thức hoặc tình huống cần tìm…"
                    : "Tìm câu hỏi, mã hoặc năng lực…"
                }
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
              <Search size={18} />
            </div>
            <label className="toggle">
              <input
                type="checkbox"
                checked={semantic}
                onChange={(e) => setSemantic(e.target.checked)}
              />
              <Sparkles size={16} />
              Ngữ nghĩa
            </label>
            {semantic && <button className="primary">Tìm kiếm</button>}
          </div>
          <div className="filters">
            <Filters
              label="Vị trí"
              value={role}
              options={{ backend: "Backend", frontend: "Frontend" }}
              change={(r) => {
                setRole(r);
                setSkill("");
              }}
            />
            <Filters
              label="Năng lực"
              value={skill}
              options={Object.fromEntries(
                Object.entries(competencies).filter(
                  ([id]) => !role || id.startsWith(role + "."),
                ),
              )}
              change={setSkill}
            />
            <Filters
              label="Loại câu hỏi"
              value={type}
              options={types}
              change={setType}
            />
            <Filters
              label="Độ khó"
              value={difficulty}
              options={difficulties}
              change={setDifficulty}
            />
            <button className="link" type="button" onClick={clear}>
              Xóa lọc
            </button>
          </div>
        </fieldset>
        {semantic && (
          <p className="muted mt-3 text-sm">
            Chọn vị trí để tìm tối đa 10 câu gần nghĩa. Không nhập
            thông tin ứng viên.
          </p>
        )}
      </form>
      {error && <p role="alert">{error}</p>}
      {busy ? (
        <p className="panel" role="status">
          Đang tìm kiếm trên CPU. Lần đầu có thể cần hơn một phút…
        </p>
      ) : (
        (!semantic || matches) && (
          <section className="panel list">
            <h2>{visible.length} câu hỏi</h2>
            {visible.slice(page * size, (page + 1) * size).map((q) => (
              <div key={q.question_id} className="flex items-center gap-2">
                <QuestionRow
                  q={q}
                  skill={competencies[q.competency_id]}
                  open={() => setSelected(q)}
                />
                {user.role === "admin" && (
                  <button
                    className="secondary"
                    aria-label={"Sửa câu hỏi " + q.question_id}
                    onClick={() => setEditing(q.question_id)}
                  >
                    Sửa
                  </button>
                )}
              </div>
            ))}
            {!visible.length && (
              <p className="empty">
                Không tìm thấy câu hỏi. Hãy thử từ khóa hoặc bộ lọc khác.
              </p>
            )}
            {pages > 1 && (
              <div className="pager">
                <button
                  className="icon"
                  disabled={!page}
                  aria-label="Trang trước"
                  onClick={() => setPage(page - 1)}
                >
                  <ChevronLeft size={18} />
                </button>
                Trang {page + 1} / {pages}
                <button
                  className="icon"
                  aria-label="Trang sau"
                  disabled={page + 1 >= pages}
                  onClick={() => setPage(page + 1)}
                >
                  <ChevronRight size={18} />
                </button>
              </div>
            )}
          </section>
        )
      )}
      {selected && <Detail q={selected} close={() => setSelected(undefined)} />}
      {editing && user.role === "admin" && (
        <QuestionEditor id={editing} close={() => setEditing("")} />
      )}
    </>
  );
}
