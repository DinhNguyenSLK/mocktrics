import { useEffect, useState, ReactNode } from "react";
import { api, Question, message } from "@/lib/api";
import { useWorkspace } from "@/lib/workspace";
import { Plus, Trash2 } from "lucide-react";

type Signal = {
  id: string;
  weight: "core" | "bonus";
  text: string;
  evidence_requirements: string[] | null;
};
type Criteria = { expected_signals: Signal[]; common_mistakes: string[] };
type Example = {
  candidate_answer: string;
  grading_breakdown: {
    matched_score: number;
    signals_found: string[];
    signals_missing: string[];
    common_mistakes_triggered: string[];
    rationale: string;
  };
};
export type Rubric = {
  rubric_id: string;
  rubric_version: string;
  competency_id: string;
  role: Question["role"];
  access_scope: "rubric:read";
  grading_policy: {
    missing_evidence_status: string;
    common_mistake_cap: number;
    rules: string[];
  };
  scale: {
    score: number;
    label: string;
    competency_descriptor: string;
    signal_criteria: Record<string, string>;
  }[];
  calibration_examples: Criteria & {
    reference_question: string;
    level_2_example: Example;
    level_4_example: Example;
  };
};
export type Bank = {
  revision: number;
  questions: (Question & { language: "vi"; version: number })[];
  competencies: Record<string, string>;
  keys: Record<
    string,
    Criteria & {
      question_id: string;
      rubric_id: string;
      rubric_version: string;
    }
  >;
  rubrics: Record<string, Rubric>;
};

export function AdminBank({
  children,
}: {
  children: (bank: Bank) => ReactNode;
}) {
  const { user } = useWorkspace();
  const [bank, setBank] = useState<Bank>();
  const [error, setError] = useState("");
  useEffect(() => {
    if (user.role !== "admin") return;
    let active = true;
    api<Bank>("admin/bank")
      .then((data) => {
        if (active) setBank(data);
      })
      .catch((e) => {
        if (active) setError(message(e));
      });
    return () => {
      active = false;
    };
  }, [user.role]);
  if (user.role !== "admin")
    return <p role="alert">Chỉ quản trị viên được truy cập.</p>;
  if (error) return <p role="alert">{error}</p>;
  if (!bank) return <p role="status">Đang tải dữ liệu quản trị…</p>;
  return children(bank);
}

export function useMutation() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function save(
    path: string,
    method: "POST" | "PUT" | "DELETE",
    body?: unknown,
  ) {
    setBusy(true);
    setError("");
    try {
      await api(path, method, body);
      location.reload();
    } catch (e) {
      setError(message(e));
      setBusy(false);
    }
  }
  return { busy, error, save };
}

export function TextField({
  title,
  name,
  value,
  lines = false,
  optional = false,
}: {
  title: string;
  name: string;
  value: string | string[];
  lines?: boolean;
  optional?: boolean;
}) {
  const multiple = Array.isArray(value);
  return (
    <label>
      {title}
      {multiple && (
        <span className="muted text-xs">
          Mỗi mục một dòng{optional ? " · Không bắt buộc" : ""}
        </span>
      )}
      {lines || multiple ? (
        <textarea
          name={name}
          required={!optional}
          rows={3}
          className="bg-white border border-slate-300 rounded-lg p-3 w-full font-normal"
          defaultValue={multiple ? value.join("\n") : value}
        />
      ) : (
        <input name={name} required={!optional} defaultValue={value} />
      )}
    </label>
  );
}

export function text(form: FormData, name: string) {
  return String(form.get(name) ?? "").trim();
}
export function list(form: FormData, name: string) {
  return text(form, name)
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
}

export function CriteriaFields({
  value,
  onChange,
}: {
  value: Criteria;
  onChange?: () => void;
}) {
  const [rows, setRows] = useState(() =>
    value.expected_signals.map((signal, index) => ({ signal, index })),
  );
  const [next, setNext] = useState(rows.length);
  function add() {
    onChange?.();
    setRows([
      ...rows,
      {
        index: next,
        signal: {
          id: "",
          weight: "core",
          text: "",
          evidence_requirements: null,
        },
      },
    ]);
    setNext(next + 1);
  }
  return (
    <div className="stack">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3>Tín hiệu kỳ vọng</h3>
        <button type="button" className="secondary" onClick={add}>
          <Plus size={16} />
          Thêm tín hiệu
        </button>
      </div>
      {rows.map(({ signal, index }, i) => (
        <section key={index} className="stack rounded-xl bg-slate-50 p-4">
          <input type="hidden" name="row" value={index} />
          <div className="flex items-center justify-between">
            <strong>Tín hiệu {i + 1}</strong>
            {rows.length > 1 && (
              <button
                type="button"
                aria-label={"Xóa tín hiệu " + (i + 1)}
                className="icon"
                onClick={() => {
                  onChange?.();
                  setRows(rows.filter((r) => r.index !== index));
                }}
              >
                <Trash2 size={16} />
              </button>
            )}
          </div>
          <div className="grid sm:grid-cols-2 gap-3">
            <TextField
              name={"id" + index}
              title="Mã tín hiệu"
              value={signal.id}
            />
            <label>
              Mức yêu cầu
              <select name={"weight" + index} defaultValue={signal.weight}>
                <option value="core">Cốt lõi</option>
                <option value="bonus">Điểm cộng</option>
              </select>
            </label>
          </div>
          <TextField
            lines
            name={"signal" + index}
            title="Nội dung tín hiệu"
            value={signal.text}
          />
          <TextField
            optional
            name={"evidence" + index}
            title="Yêu cầu dẫn chứng"
            value={signal.evidence_requirements ?? []}
          />
        </section>
      ))}
      <TextField
        name="mistakes"
        title="Lỗi thường gặp"
        value={value.common_mistakes}
      />
    </div>
  );
}
export function readCriteria(form: FormData) {
  return {
    common_mistakes: list(form, "mistakes"),
    expected_signals: form.getAll("row").map((index) => {
      const requirements = list(form, "evidence" + index);
      return {
        id: text(form, "id" + index),
        weight: text(form, "weight" + index),
        text: text(form, "signal" + index),
        evidence_requirements: requirements.length ? requirements : null,
      };
    }),
  };
}
