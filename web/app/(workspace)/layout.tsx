"use client";
import { useEffect, useState, FormEvent } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  BookOpen,
  FileSearch,
  LayoutDashboard,
  Users,
  KeyRound,
  LogOut,
  Menu,
  X,
  ChevronRight,
} from "lucide-react";
import { api, User, Catalog, message } from "@/lib/api";
import { Brand, Modal, Password } from "@/components/controls";

import { Context } from "@/lib/workspace";

function ChangePassword({ close }: { close: () => void }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    try {
      await api(
        "password",
        "POST",
        Object.fromEntries(new FormData(e.currentTarget)),
      );
      location.replace("/sign-in");
    } catch (err) {
      setError(message(err));
      setBusy(false);
    }
  }
  return (
    <Modal title="Đổi mật khẩu" close={close}>
      <form className="stack" onSubmit={submit}>
        <Password current name="current" label="Mật khẩu hiện tại" />
        <Password name="new" label="Mật khẩu mới" />
        <p className="muted">Bạn sẽ cần đăng nhập lại trên tất cả thiết bị.</p>
        {error && <p role="alert">{error}</p>}
        <button className="primary" disabled={busy}>
          Lưu mật khẩu
        </button>
      </form>
    </Modal>
  );
}

export default function Layout({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const [state, setState] = useState<{ user: User; catalog: Catalog }>();
  const [error, setError] = useState("");
  const [password, setPassword] = useState(false);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    let alive = true;
    async function load() {
      try {
        const user = await api<User>("session");
        const catalog = await api<Catalog>("questions");
        if (alive) setState({ user, catalog });
      } catch (err) {
        if (alive) setError(message(err));
      }
    }
    load();
    return () => {
      alive = false;
    };
  }, []);
  useEffect(() => {
    setOpen(false);
  }, [path]);
  async function logout() {
    try {
      await api("session", "DELETE");
      location.replace("/sign-in");
    } catch (err) {
      setError(message(err));
    }
  }
  if (!state)
    return (
      <main className="loading">
        {error ? (
          <>
            <p role="alert">{error}</p>
            <button className="secondary" onClick={() => location.reload()}>
              Thử lại
            </button>
          </>
        ) : (
          "Đang tải không gian làm việc…"
        )}
      </main>
    );
  const { user } = state;
  const links = [
    { href: "/dashboard", icon: LayoutDashboard, text: "Tổng quan" },
    { href: "/profiles", icon: FileSearch, text: "Phân tích JD & CV" },
    { href: "/questions", icon: BookOpen, text: "Kho câu hỏi" },
    ...(user.role === "admin"
      ? [{ href: "/admin/recruiters", icon: Users, text: "Quản lý Recruiter" }]
      : []),
  ];
  const role = user.role === "admin" ? "Quản trị viên" : "Recruiter";
  const initials = user.name
    .split(/\s+/)
    .slice(-2)
    .map((s) => s[0])
    .join("")
    .toUpperCase();
  return (
    <Context.Provider value={state}>
      <div className="workspace">
        {open && (
          <button
            className="scrim"
            aria-label="Đóng menu"
            onClick={() => setOpen(false)}
          />
        )}
        <aside className={open ? "opened" : ""}>
          <div className="flex items-center justify-between">
            <Link href="/dashboard">
              <Brand />
            </Link>
            <button
              className="mobile"
              aria-label="Đóng menu"
              onClick={() => setOpen(false)}
            >
              <X />
            </button>
          </div>
          <nav>
            <div className="caption">Không gian làm việc</div>
            {links.map(({ href, icon: Icon, text }) => (
              <Link
                key={href}
                href={href}
                onClick={() => setOpen(false)}
                aria-current={path === href ? "page" : undefined}
              >
                <Icon size={19} />
                {text}
              </Link>
            ))}
          </nav>
          <div className="profile">
            <div className="flex gap-3 items-center mb-4">
              <span className="avatar">{initials}</span>
              <div className="min-w-0">
                <strong className="block truncate">{user.name}</strong>
                <span className="block truncate text-xs" title={user.email}>
                  {user.email}
                </span>
              </div>
            </div>
            <button
              onClick={() => {
                setPassword(true);
                setOpen(false);
              }}
            >
              <KeyRound size={17} />
              Đổi mật khẩu
            </button>
            <button onClick={logout}>
              <LogOut size={17} />
              Đăng xuất
            </button>
          </div>
        </aside>
        <div className="content">
          <header>
            <button
              className="mobile"
              aria-label="Mở menu"
              onClick={() => setOpen(true)}
            >
              <Menu />
            </button>
            <span className="crumb">
              Mocktrics <ChevronRight size={14} />
            </span>
            <strong>
              {links.find((l) => l.href === path)?.text ?? "Không có quyền"}
            </strong>
            <span className="ml-auto pill">{role}</span>
          </header>
          <main>
            {error && <p role="alert">{error}</p>}
            {children}
          </main>
        </div>
        {password && <ChangePassword close={() => setPassword(false)} />}
      </div>
    </Context.Provider>
  );
}
