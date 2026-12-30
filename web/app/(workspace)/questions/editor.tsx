import { useState } from "react";
import {
  AdminBank,
  Bank,
  CriteriaFields,
  TextField,
  list,
  readCriteria,
  text,
  useMutation,
} from "@/components/admin-bank";
import { Modal } from "@/components/controls";
import { difficulties, types } from "@/lib/api";

export function QuestionEditor({
  id,
  close,
}: {
  id: string;
  close: () => void;
}) {
  return (
    <Modal title="Chỉnh sửa câu hỏi" close={close}>
      <AdminBank>{(bank) => <Editor bank={bank} id={id} />}</AdminBank>
    </Modal>
  );
}

export function QuestionCreator({ close }: { close: () => void }) {
  return (
    <Modal title="Thêm câu hỏi mới" close={close}>
      <AdminBank>{(bank) => <Creator bank={bank} />}</AdminBank>
    </Modal>
  );
}

function Creator({ bank }: { bank: Bank }) {
  const { save, busy, error } = useMutation();
  const [role, setRole] = useState<"backend" | "frontend">("backend");
  const choices = Object.values(bank.rubrics).filter((r) => r.role === role);
  const [rubricId, setRubric] = useState(choices[0]?.rubric_id ?? "");
  const [requiresExp, setRequiresExp] = useState(false);

  function create(form: FormData) {
    const rubric = choices.find((r) => r.rubric_id === rubricId);
    if (!rubric) return;
    const questionId = text(form, "question_id");
    const topicVal = text(form, "topic");
    const question = {
      question_id: questionId,
      role,
      competency_id: rubric.competency_id,
      type: text(form, "type"),
      language: "vi",
      difficulty: text(form, "difficulty"),
      est_minutes: Number(form.get("minutes")),
      text: text(form, "text"),
      follow_up_hints: list(form, "hints"),
      version: 1,
      topic: topicVal || null,
      requires_work_exp: requiresExp,
    };
    void save("admin/questions", "POST", {
      revision: bank.revision,
      question,
      key: {
        question_id: questionId,
        rubric_id: rubric.rubric_id,
        rubric_version: rubric.rubric_version,
        ...readCriteria(form),
      },
    });
  }

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        create(new FormData(e.currentTarget));
      }}
    >
      <fieldset disabled={busy} className="stack min-w-0">
        <div className="grid grid-cols-2 gap-3">
          <TextField
            name="question_id"
            title="Mã câu hỏi (ví dụ: BE-API-CUSTOM-01-VI)"
            value=""
          />
          <TextField
            optional
            name="topic"
            title="Nhãn chủ đề (topic)"
            value=""
          />
        </div>
        <TextField lines name="text" title="Nội dung câu hỏi" value="" />
        <div className="grid grid-cols-2 gap-3">
          <label>
            Vị trí
            <select
              value={role}
              onChange={(e) => {
                const next = e.target.value as "backend" | "frontend";
                setRole(next);
                const first = Object.values(bank.rubrics).find(
                  (r) => r.role === next,
                );
                setRubric(first?.rubric_id ?? "");
              }}
            >
              <option value="backend">Backend</option>
              <option value="frontend">Frontend</option>
            </select>
          </label>
          <label>
            Độ khó
            <select name="difficulty" defaultValue="easy">
              {Object.entries(difficulties).map(([value, name]) => (
                <option key={value} value={value}>
                  {name}
                </option>
              ))}
            </select>
          </label>
        </div>
        <label>
          Năng lực và rubric
          <select
            required
            value={rubricId}
            onChange={(e) => setRubric(e.target.value)}
          >
            <option value="" disabled>
              Chọn năng lực
            </option>
            {choices.map((r) => (
              <option value={r.rubric_id} key={r.rubric_id}>
                {bank.competencies[r.competency_id]} · {r.rubric_version}
              </option>
            ))}
          </select>
        </label>
        <div className="grid grid-cols-2 gap-3">
          <label>
            Loại câu hỏi
            <select name="type" defaultValue="technical">
              {Object.entries(types).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </label>
          <label>
            Thời gian (phút)
            <input
              name="minutes"
              type="number"
              required
              min={1}
              defaultValue={4}
            />
          </label>
        </div>
        <label className="!flex items-center gap-2.5 !font-normal text-sm">
          <input
            type="checkbox"
            checked={requiresExp}
            onChange={(e) => setRequiresExp(e.target.checked)}
          />
          Yêu cầu kinh nghiệm đi làm thực tế (requires_work_exp)
        </label>
        <TextField
          name="hints"
          title="Gợi ý hỏi sâu"
          value={["Hãy cho ví dụ thực tế khi áp dụng kỹ thuật này."]}
        />
        <div className="border-t border-slate-200 pt-4">
          <h2>Đáp án nội bộ</h2>
          <p className="muted">Dùng để chấm điểm, chỉ quản trị viên được xem.</p>
        </div>
        <CriteriaFields
          value={{
            expected_signals: [
              {
                id: "sig_core_1",
                weight: "core",
                text: "",
                evidence_requirements: null,
              },
            ],
            common_mistakes: [""],
          }}
        />
        <div className="sticky bottom-0 bg-white pt-3 border-t border-slate-200">
          {error && <p role="alert">{error}</p>}
          <div className="flex justify-end">
            <button className="primary">
              {busy ? "Đang lưu…" : "Tạo câu hỏi"}
            </button>
          </div>
        </div>
      </fieldset>
    </form>
  );
}

function Editor({ bank, id }: { bank: Bank; id: string }) {
  const q = bank.questions.find((item) => item.question_id === id);
  const key = bank.keys[id];
  const { save, busy, error } = useMutation();
  const [role, setRole] = useState(q?.role);
  const [rubricId, setRubric] = useState(key?.rubric_id);
  const [requiresExp, setRequiresExp] = useState(Boolean(q?.requires_work_exp));
  const choices = Object.values(bank.rubrics).filter((r) => r.role === role);
  const path = "admin/questions/" + encodeURIComponent(id);
  if (!q || !key)
    return (
      <p role="alert">
        Không tìm thấy câu hỏi hoặc đáp án tương ứng. Hãy tải lại trang.
      </p>
    );
  function update(form: FormData) {
    const rubric = choices.find((r) => r.rubric_id === rubricId);
    if (!rubric) return;
    const topicVal = text(form, "topic");
    const question = {
      ...q,
      role,
      competency_id: rubric.competency_id,
      type: text(form, "type"),
      text: text(form, "text"),
      difficulty: text(form, "difficulty"),
      est_minutes: Number(form.get("minutes")),
      follow_up_hints: list(form, "hints"),
      topic: topicVal || null,
      requires_work_exp: requiresExp,
    };
    void save(path, "PUT", {
      revision: bank.revision,
      question,
      key: {
        ...key,
        ...readCriteria(form),
        rubric_id: rubric.rubric_id,
        rubric_version: rubric.rubric_version,
      },
    });
  }
  function remove() {
    if (
      window.confirm(
        "Xóa câu hỏi " +
          id +
          " và đáp án liên kết? Thao tác này không thể hoàn tác.",
      )
    )
      void save(path + "?revision=" + bank.revision, "DELETE");
  }
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        update(new FormData(e.currentTarget));
      }}
    >
      <fieldset disabled={busy} className="stack min-w-0">
        <p className="muted text-xs">
          {id} · Phiên bản {q.version} · Tiếng Việt
        </p>
        <TextField lines name="text" title="Nội dung câu hỏi" value={q.text} />
        <div className="grid grid-cols-2 gap-3">
          <label>
            Vị trí
            <select
              value={role}
              onChange={(e) => {
                setRole(e.target.value as typeof role);
                setRubric("");
              }}
            >
              <option value="backend">Backend</option>
              <option value="frontend">Frontend</option>
            </select>
          </label>
          <label>
            Độ khó
            <select name="difficulty" defaultValue={q.difficulty}>
              {Object.entries(difficulties).map(([value, name]) => (
                <option key={value} value={value}>
                  {name}
                </option>
              ))}
            </select>
          </label>
        </div>
        <label>
          Năng lực và rubric
          <select
            required
            value={rubricId}
            onChange={(e) => setRubric(e.target.value)}
          >
            <option value="" disabled>
              Chọn năng lực
            </option>
            {choices.map((r) => (
              <option value={r.rubric_id} key={r.rubric_id}>
                {bank.competencies[r.competency_id]} · {r.rubric_version}
              </option>
            ))}
          </select>
        </label>
        <div className="grid grid-cols-2 gap-3">
          <label>
            Loại câu hỏi
            <select name="type" defaultValue={q.type}>
              {Object.entries(types).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </label>
          <label>
            Thời gian (phút)
            <input
              name="minutes"
              type="number"
              required
              min={1}
              defaultValue={q.est_minutes}
            />
          </label>
        </div>
        <TextField
          optional
          name="topic"
          title="Nhãn chủ đề (topic)"
          value={q.topic ?? ""}
        />
        <label className="!flex items-center gap-2.5 !font-normal text-sm">
          <input
            type="checkbox"
            checked={requiresExp}
            onChange={(e) => setRequiresExp(e.target.checked)}
          />
          Yêu cầu kinh nghiệm đi làm thực tế (requires_work_exp)
        </label>
        <TextField
          name="hints"
          title="Gợi ý hỏi sâu"
          value={q.follow_up_hints}
        />
        <div className="border-t border-slate-200 pt-4">
          <h2>Đáp án nội bộ</h2>
          <p className="muted">
            Dùng để chấm điểm, chỉ quản trị viên được xem.
          </p>
        </div>
        <CriteriaFields value={key} />
        <div className="sticky bottom-0 bg-white pt-3 border-t border-slate-200">
          {error && <p role="alert">{error}</p>}
          <div className="flex justify-between gap-3 flex-wrap">
            <button type="button" className="text-red-700" onClick={remove}>
              Xóa câu hỏi
            </button>
            <button className="primary">
              {busy ? "Đang xử lý…" : "Lưu thay đổi"}
            </button>
          </div>
        </div>
      </fieldset>
    </form>
  );
}
