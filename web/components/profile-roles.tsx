import { FormEvent, useEffect, useState } from "react";
import { api, label, message } from "@/lib/api";

type Rule = { enabled: boolean; description: string; keywords: string[] };
type Policy = Record<string, Rule>;
const endpoint = "admin/profile-roles";

export function ProfileRoles() {
  const [policy, setPolicy] = useState<Policy>();
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<Policy>(endpoint)
      .then(setPolicy)
      .catch((e) => setError(message(e)));
  }, []);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!policy) return;
    const data = new FormData(event.currentTarget);
    const changes = Object.fromEntries(
      Object.keys(policy).map((role) => [
        role,
        {
          enabled: data.has(role),
          description: String(data.get(role + "-description")).trim(),
          keywords: String(data.get(role + "-keywords"))
            .split("\n")
            .map((word) => word.trim())
            .filter(Boolean),
        },
      ]),
    );
    setBusy(true);
    setSaved(false);
    setError("");
    try {
      setPolicy(await api<Policy>(endpoint, "PUT", changes));
      setSaved(true);
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form
      className="panel stack"
      onSubmit={save}
      onChange={() => setSaved(false)}
    >
      <h2>Vị trí phân tích hồ sơ</h2>
      <p className="muted">
        Mô tả và từ khóa dùng để nhận diện vị trí từ JD và kiểm soát các vị trí
        được mở khi phân tích hồ sơ. Mỗi dòng là một từ khóa hoặc cụm từ riêng
        biệt. Tắt cả hai vị trí sẽ dừng phân tích hồ sơ.
      </p>
      {error && <p role="alert">{error}</p>}
      {policy && (
        <>
          <div className="grid gap-5 xl:grid-cols-2">
            {Object.entries(policy).map(([role, rule]) => (
              <fieldset key={role} className="stack" disabled={busy}>
                <label className="flex gap-2 items-center">
                  <input
                    type="checkbox"
                    name={role}
                    defaultChecked={rule.enabled}
                  />
                  Bật {label(role)}
                </label>
                <label>
                  Mô tả ngắn cho ứng viên
                  <textarea
                    name={role + "-description"}
                    required
                    defaultValue={rule.description}
                    rows={2}
                  />
                </label>
                <label>
                  Từ khóa {label(role)}
                  <textarea
                    name={role + "-keywords"}
                    defaultValue={rule.keywords.join("\n")}
                    rows={5}
                  />
                </label>
              </fieldset>
            ))}
          </div>
          <button className="primary self-start" disabled={busy}>
            {busy ? "Đang lưu…" : "Lưu cấu hình vị trí"}
          </button>
          {saved && <p role="status">Đã lưu cấu hình vị trí.</p>}
        </>
      )}
    </form>
  );
}
