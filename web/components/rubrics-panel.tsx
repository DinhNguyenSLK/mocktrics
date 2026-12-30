"use client";
import { useState } from "react";
import {
  AdminBank,
  Bank,
  CriteriaFields,
  Rubric,
  TextField,
  list,
  readCriteria,
  text,
  useMutation,
} from "@/components/admin-bank";
import { label } from "@/lib/api";
import { ShieldCheck } from "lucide-react";

export function RubricsPanel({ embedded = false }: { embedded?: boolean }) {
  return (
    <AdminBank>
      {(bank) => <Library bank={bank} embedded={embedded} />}
    </AdminBank>
  );
}

function Library({
  bank,
  embedded = false,
}: {
  bank: Bank;
  embedded?: boolean;
}) {
  const rubrics = Object.values(bank.rubrics);
  const [id, select] = useState(rubrics[0]?.rubric_id);
  const current = rubrics.find((r) => r.rubric_id === id);
  const [dirty, setDirty] = useState(false);
  function choose(value: string) {
    if (dirty && !confirm("Bỏ các thay đổi chưa lưu để xem rubric khác?"))
      return;
    setDirty(false);
    select(value);
  }
  if (!current) return <p className="panel">Chưa có rubric.</p>;
  return (
    <>
      {!embedded && (
        <div className="heading">
          <div>
            <h1>Rubric chấm điểm</h1>
            <p>{rubrics.length} bộ tiêu chí · Chỉ dành cho quản trị viên</p>
          </div>
        </div>
      )}
      <div className="panel grid gap-5 md:grid-cols-2 items-center">
        <label>
          Chọn năng lực
          <select value={id} onChange={(e) => choose(e.target.value)}>
            {rubrics.map((r) => (
              <option key={r.rubric_id} value={r.rubric_id}>
                {label(r.role)} · {bank.competencies[r.competency_id]}
              </option>
            ))}
          </select>
        </label>
        <div>
          <h3 className="flex gap-2 items-center">
            <ShieldCheck size={18} />
            Phiên bản {current.rubric_version}
          </h3>
          <p className="muted wrap-anywhere">
            {current.rubric_id} ·{" "}
            {Object.values(bank.keys).filter((k) => k.rubric_id === id).length}{" "}
            câu hỏi liên kết
          </p>
        </div>
      </div>
      <Edit
        key={id}
        rubric={current}
        revision={bank.revision}
        changed={() => setDirty(true)}
        dirty={dirty}
      />
    </>
  );
}

type Example = Rubric["calibration_examples"]["level_2_example"];
function ExampleFields({ example }: { example: Example }) {
  const b = example.grading_breakdown;
  const n = b.matched_score;
  return (
    <section className="stack rounded-xl bg-slate-50 p-4">
      <h3>Ví dụ mức {n}</h3>
      <TextField
        lines
        name={"answer" + n}
        title="Câu trả lời mẫu"
        value={example.candidate_answer}
      />
      <div className="grid gap-3 md:grid-cols-2">
        <TextField
          optional
          name={"found" + n}
          title="Tín hiệu xuất hiện"
          value={b.signals_found}
        />
        <TextField
          optional
          name={"missing" + n}
          title="Tín hiệu còn thiếu"
          value={b.signals_missing}
        />
      </div>
      <TextField
        optional
        name={"errors" + n}
        title="Lỗi đã mắc"
        value={b.common_mistakes_triggered}
      />
      <TextField
        lines
        name={"reason" + n}
        title="Lý do chấm điểm"
        value={b.rationale}
      />
    </section>
  );
}
function readExample(f: FormData, n: number) {
  return {
    candidate_answer: text(f, "answer" + n),
    grading_breakdown: {
      matched_score: n,
      signals_found: list(f, "found" + n),
      signals_missing: list(f, "missing" + n),
      common_mistakes_triggered: list(f, "errors" + n),
      rationale: text(f, "reason" + n),
    },
  };
}
function readRubric(r: Rubric, f: FormData) {
  const scale = r.scale.map(({ score, signal_criteria }) => ({
    score,
    label: text(f, "label" + score),
    competency_descriptor: text(f, "desc" + score),
    signal_criteria: Object.fromEntries(
      Object.keys(signal_criteria).map((k) => [k, text(f, score + "." + k)]),
    ),
  }));
  return {
    ...r,
    scale,
    grading_policy: {
      missing_evidence_status: text(f, "status"),
      common_mistake_cap: Number(f.get("cap")),
      rules: list(f, "rules"),
    },
    calibration_examples: {
      reference_question: text(f, "reference"),
      ...readCriteria(f),
      level_2_example: readExample(f, 2),
      level_4_example: readExample(f, 4),
    },
  };
}

function Edit({
  rubric,
  revision,
  dirty,
  changed,
}: {
  rubric: Rubric;
  revision: number;
  dirty: boolean;
  changed: () => void;
}) {
  const { save, busy, error } = useMutation();
  const policy = rubric.grading_policy;
  const examples = rubric.calibration_examples;
  return (
    <form
      onChange={changed}
      onSubmit={(e) => {
        e.preventDefault();
        const updated = readRubric(rubric, new FormData(e.currentTarget));
        void save(
          "admin/rubrics/" + encodeURIComponent(rubric.rubric_id),
          "PUT",
          { revision, rubric: updated },
        );
      }}
    >
      <fieldset className="stack min-w-0" disabled={busy}>
        <section className="panel stack">
          <h2>Quy tắc chấm</h2>
          <div className="grid gap-4 md:grid-cols-2">
            <TextField
              name="status"
              title="Trạng thái khi thiếu dẫn chứng"
              value={policy.missing_evidence_status}
            />
            <label>
              Điểm tối đa khi mắc lỗi thường gặp
              <input
                required
                type="number"
                min={1}
                max={5}
                name="cap"
                defaultValue={policy.common_mistake_cap}
              />
            </label>
          </div>
          <TextField
            name="rules"
            title="Quy tắc áp dụng"
            value={policy.rules}
          />
        </section>
        <section className="panel stack">
          <h2>Thang điểm</h2>
          {rubric.scale.map((s) => (
            <details key={s.score} className="border-t border-slate-200 pt-4">
              <summary className="cursor-pointer font-semibold">
                {s.score} điểm · {s.label}
              </summary>
              <div className="stack mt-4">
                <TextField
                  name={"label" + s.score}
                  title="Tên mức điểm"
                  value={s.label}
                />
                <TextField
                  lines
                  name={"desc" + s.score}
                  title="Mô tả năng lực"
                  value={s.competency_descriptor}
                />
                {Object.entries(s.signal_criteria).map(([k, v]) => (
                  <TextField
                    lines
                    key={k}
                    name={s.score + "." + k}
                    title={"Tiêu chí · " + k}
                    value={v}
                  />
                ))}
              </div>
            </details>
          ))}
        </section>
        <section className="panel stack">
          <h2>Hiệu chuẩn chấm điểm</h2>
          <TextField
            lines
            name="reference"
            title="Câu hỏi tham chiếu"
            value={examples.reference_question}
          />
          <CriteriaFields value={examples} onChange={changed} />
          <ExampleFields example={examples.level_2_example} />
          <ExampleFields example={examples.level_4_example} />
        </section>
        <div className="panel sticky bottom-0 z-10">
          {error && <p role="alert">{error}</p>}
          <div className="flex items-center justify-between gap-3 flex-wrap">
            <p className="muted">
              {dirty
                ? "Có thay đổi chưa lưu"
                : "Đang xem phiên bản " + rubric.rubric_version}
            </p>
            <button className="primary" disabled={!dirty}>
              {busy ? "Đang lưu…" : "Lưu rubric"}
            </button>
          </div>
        </div>
      </fieldset>
    </form>
  );
}
