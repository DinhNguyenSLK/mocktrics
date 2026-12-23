import { FormEvent, useState } from "react";
import { Recruiter, api, message } from "@/lib/api";
import { Modal, Password } from "@/components/controls";

export type Action =
  { kind: "create" } | { kind: "edit" | "reset" | "toggle"; user: Recruiter };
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
  const existing = action.kind === "create" ? undefined : action.user;
  const title = {
    create: "Thêm Recruiter",
    edit: "Đổi tên",
    reset: "Đặt lại mật khẩu",
    toggle: existing?.active ? "Khóa tài khoản" : "Mở khóa tài khoản",
  }[action.kind];
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    const fields = Object.fromEntries(new FormData(e.currentTarget));
    try {
      if (existing)
        await api("recruiters/" + existing.id, "PATCH", {
          ...fields,
          version: existing.version,
          active: action.kind === "toggle" ? !existing.active : undefined,
        });
      else await api("recruiters", "POST", fields);
      saved();
    } catch (err) {
      setBusy(false);
      setError(message(err));
    }
  }
  return (
    <Modal title={title} close={close}>
      <form className="stack" onSubmit={submit}>
        {existing && <p className="muted break-all">{existing.email}</p>}
        {(action.kind === "create" || action.kind === "edit") && (
          <label>
            Họ và tên
            <input
              name="name"
              required
              maxLength={100}
              defaultValue={existing?.name}
            />
          </label>
        )}
        {action.kind === "create" && (
          <label>
            Email
            <input type="email" required name="email" autoComplete="off" />
          </label>
        )}
        {(action.kind === "create" || action.kind === "reset") && <Password />}
        {(action.kind === "reset" ||
          (action.kind === "toggle" && existing?.active)) && (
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
