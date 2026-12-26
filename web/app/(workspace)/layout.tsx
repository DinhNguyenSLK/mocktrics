"use client";
import { useEffect, useState, FormEvent } from "react";
import Link from "next/link";
import { redirect, usePathname } from "next/navigation";
import {
  BookOpen,
  CodeXml,
  History,
  Users,
  ListChecks,
  LayoutDashboard,
  MessagesSquare,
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
        const catalog =
          user.role === "admin"
            ? await api<Catalog>("questions")
            : {
                questions: [],
                competencies:
                  await api<Catalog["competencies"]>("competencies"),
              };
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
  const admin = user.role === "admin";
  const links = admin
    ? [
        { href: "/dashboard", icon: LayoutDashboard, text: "Tổng quan" },
        { href: "/questions", icon: BookOpen, text: "Kho câu hỏi" },
        { href: "/coding", icon: CodeXml, text: "Bài lập trình" },
        { href: "/rubrics", icon: ListChecks, text: "Rubric" },
        { href: "/admin/candidates", icon: Users, text: "Người luyện tập" },
      ]
    : [
        { href: "/dashboard", icon: LayoutDashboard, text: "Tổng quan" },
        { href: "/practice", icon: MessagesSquare, text: "Luyện phỏng vấn" },
        { href: "/history", icon: History, text: "Lịch sử luyện tập" },
      ];
  if (
    !links.some((link) => link.href === path) &&
    (admin || path !== "/profiles")
  )
    redirect(admin ? "/dashboard" : "/practice");
  const role = user.role === "admin" ? "Quản trị viên" : "Ứng viên";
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
            <Link href={user.role === "admin" ? "/dashboard" : "/practice"}>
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
              {links.find((l) => l.href === path)?.text ?? "Phân tích JD & CV"}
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
