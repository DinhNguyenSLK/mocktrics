import { useState, type FormEvent } from "react";
import { Target } from "lucide-react";
import { api, message } from "@/lib/api";
import { useWorkspace, type Goal } from "@/lib/workspace";

export function GoalForm({
  close,
  onSaved,
}: {
  close?: () => void;
  onSaved?: () => Promise<void>;
}) {
  const { goal, setGoal } = useWorkspace();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    try {
      const { memory } = await api<{ memory: Goal }>("practice/memory", "PUT", {
        target_role: data.get("target_role"),
        target_level: data.get("target_level"),
      });
      setGoal({
        target_role: memory.target_role,
        target_level: memory.target_level,
      });
      await onSaved?.();
      close?.();
    } catch (err) {
      setError(message(err));
      setBusy(false);
    }
  }

  return (
    <form className="stack" onSubmit={submit}>
      <label>
        Vị trí mục tiêu
        <select
          name="target_role"
          aria-label="Vị trí mục tiêu"
          required
          defaultValue={goal?.target_role ?? ""}
        >
          <option value="" disabled>
            Chọn vị trí
          </option>
          <option value="backend">Backend</option>
          <option value="frontend">Frontend</option>
        </select>
      </label>
      <label>
        Cấp độ mục tiêu
        <select
          name="target_level"
          aria-label="Cấp độ mục tiêu"
          required
          defaultValue={goal?.target_level ?? ""}
        >
          <option value="" disabled>
            Chọn cấp độ
          </option>
          <option value="intern">Intern</option>
          <option value="junior">Junior</option>
        </select>
      </label>
      <p className="muted text-sm">
        Bạn có thể đổi lựa chọn cho từng lần luyện tập hoặc phân tích CV. Để đổi
        mặc định, hãy chỉnh mục tiêu tại Dashboard.
      </p>
      {error && <p role="alert">{error}</p>}
      <div className="flex justify-end gap-3">
        {close && (
          <button type="button" className="secondary" onClick={close}>
            Hủy
          </button>
        )}
        <button type="submit" className="primary" disabled={busy}>
          {busy ? "Đang lưu…" : close ? "Lưu thay đổi" : "Lưu mục tiêu"}
        </button>
      </div>
    </form>
  );
}

export function FirstGoal({ logout }: { logout: () => void }) {
  return (
    <main className="mx-auto max-w-lg px-5 py-12">
      <section className="panel stack">
        <Target className="text-indigo-600" size={32} />
        <h1>Thiết lập mục tiêu luyện tập</h1>
        <p>
          Chọn vị trí và cấp độ để Mocktrics điền sẵn khi bạn luyện tập và phân
          tích CV.
        </p>
        <GoalForm />
        <button type="button" className="link" onClick={logout}>
          Đăng xuất
        </button>
      </section>
    </main>
  );
}
