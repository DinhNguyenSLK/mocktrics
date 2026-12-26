import { FormEvent, useState } from "react";
import { Candidate, api, message } from "@/lib/api";
import { Modal } from "@/components/controls";

export type Action = { kind: "edit" | "toggle"; user: Candidate };
export function Editor({
  action,
  close,
  saved,
}: {
  action: Action;
  close: () => void;
  saved: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const existing = action.user;
  const title = {
    edit: "Đổi tên",
    toggle: existing.active ? "Khóa tài khoản" : "Mở khóa tài khoản",
  }[action.kind];
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    const fields = Object.fromEntries(new FormData(e.currentTarget));
    try {
      await api("admin/candidates/" + existing.id, "PATCH", {
        ...fields,
        version: existing.version,
        active: action.kind === "toggle" ? !existing.active : undefined,
      });
      saved();
    } catch (err) {
      setBusy(false);
      setError(message(err));
    }
  }
  return (
    <Modal title={title} close={close}>
      <form className="stack" onSubmit={submit}>
        <p className="muted break-all">{existing.email}</p>
        {action.kind === "edit" && (
          <label>
            Họ và tên
            <input
              name="name"
              required
              maxLength={100}
              defaultValue={existing.name}
            />
          </label>
        )}
        {action.kind === "toggle" && existing.active && (
          <p>Thao tác này sẽ kết thúc mọi phiên đăng nhập của tài khoản.</p>
        )}
        {error && <p role="alert">{error}</p>}
        <div className="flex gap-3 justify-end">
          <button type="button" className="secondary" onClick={close}>
            Hủy
          </button>
          <button className="primary" disabled={busy}>
            {busy ? "Đang lưu…" : title}
          </button>
        </div>
      </form>
    </Modal>
  );
}
