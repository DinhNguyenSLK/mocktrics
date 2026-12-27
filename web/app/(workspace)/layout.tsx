"use client";
import { useEffect, useRef, useState, FormEvent } from "react";
import Link from "next/link";
import { redirect, usePathname } from "next/navigation";
import {
  Activity,
  BookOpen,
  BriefcaseBusiness,
  ChevronsUpDown,
  ChevronRight,
  CodeXml,
  History,
  KeyRound,
  LayoutDashboard,
  LogOut,
  Menu,
  MessagesSquare,
  Shield,
  SlidersHorizontal,
  X,
  Zap,
  type LucideIcon,
} from "lucide-react";
import { api, User, Catalog, message } from "@/lib/api";
import { Brand, Modal, Password } from "@/components/controls";

import { FirstGoal } from "@/components/practice-goal";
import { Context, type Workspace, type Goal } from "@/lib/workspace";

type NavItem = {
  href: string;
  icon: LucideIcon;
  text: string;
  aliases?: string[];
};

type NavGroup = {
  caption: string;
  items: NavItem[];
};

const CANDIDATE_GROUPS: NavGroup[] = [
  {
    caption: "Tổng quan",
    items: [
      { href: "/dashboard", icon: LayoutDashboard, text: "Bảng điều khiển" },
    ],
  },
  {
    caption: "Luyện tập",
    items: [
      { href: "/practice", icon: MessagesSquare, text: "Phỏng vấn thử AI" },
      { href: "/quick-practice", icon: Zap, text: "Luyện nhanh" },
    ],
  },
  {
    caption: "Hồ sơ & Phân tích",
    items: [
      { href: "/profiles", icon: BriefcaseBusiness, text: "Hồ sơ & Mục tiêu" },
      { href: "/history", icon: History, text: "Lịch sử & Báo cáo" },
    ],
  },
];

const ADMIN_GROUPS: NavGroup[] = [
  {
    caption: "Quản trị hệ thống",
    items: [
      {
        href: "/questions",
        icon: BookOpen,
        text: "Ngân hàng Q&A & Rubric",
        aliases: ["/rubrics"],
      },
      { href: "/coding", icon: CodeXml, text: "Kho bài Coding & Sandbox" },
      {
        href: "/admin/agent",
        icon: SlidersHorizontal,
        text: "Cấu hình Interview Agent",
      },
      {
        href: "/admin/operations",
        icon: Activity,
        text: "Giám sát & Vận hành",
        aliases: ["/admin/candidates", "/dashboard"],
      },
    ],
  },
];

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
  const [state, setState] = useState<Workspace>();
  const [error, setError] = useState("");
  const [password, setPassword] = useState(false);
  const [open, setOpen] = useState(false);
  const [accountOpen, setAccountOpen] = useState(false);
  const profileRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let alive = true;
    async function load() {
      try {
        const user = await api<User>("session");
        if (user.role === "admin") {
          const catalog = await api<Catalog>("questions");
          if (alive) setState({ user, catalog, goal: null });
          return;
        }
        const [competencies, { memory }] = await Promise.all([
          api<Catalog["competencies"]>("competencies"),
          api<{ memory: Goal | null }>("practice/memory"),
        ]);
        const goal = memory && {
          target_role: memory.target_role,
          target_level: memory.target_level,
        };
        if (alive)
          setState({ user, catalog: { questions: [], competencies }, goal });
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
    setAccountOpen(false);
  }, [path]);

  useEffect(() => {
    if (!accountOpen) return;
    function onPointerDown(event: MouseEvent) {
      if (
        profileRef.current &&
        !profileRef.current.contains(event.target as Node)
      ) {
        setAccountOpen(false);
      }
    }
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") setAccountOpen(false);
    }
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [accountOpen]);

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
  const setGoal = (goal: Goal | null) => setState({ ...state, goal });
  const workspace = { ...state, setGoal };
  if (!admin && !state.goal?.target_level) {
    return (
      <Context.Provider value={workspace}>
        {error && <p role="alert">{error}</p>}
        <FirstGoal logout={logout} />
      </Context.Provider>
    );
  }
  const groups = admin ? ADMIN_GROUPS : CANDIDATE_GROUPS;
  const allItems = groups.flatMap((group) => group.items);
  const activeItem = allItems.find(
    (item) => item.href === path || item.aliases?.includes(path),
  );

  if (!activeItem) {
    redirect(admin ? "/admin/operations" : "/dashboard");
  }

  const role = admin ? "Admin Portal" : "Ứng viên";
  const initials = user.name
    .split(/\s+/)
    .slice(-2)
    .map((s) => s[0])
    .join("")
    .toUpperCase();
  const compactTopbar = !admin && path === "/dashboard";

  return (
    <Context.Provider value={workspace}>
      <div className={`workspace${admin ? " admin-portal" : ""}`}>
        {open && (
          <button
            className="scrim"
            aria-label="Đóng menu"
            onClick={() => setOpen(false)}
          />
        )}
        <aside className={open ? "opened" : ""}>
          <div className="flex items-center justify-between px-1">
            <Link href={admin ? "/admin/operations" : "/dashboard"}>
              <Brand
                subtitle={
                  admin ? "Admin Operations" : "Luyện tập • Cải thiện • Tự tin"
                }
              />
            </Link>
            <button
              className="mobile"
              aria-label="Đóng menu"
              onClick={() => setOpen(false)}
            >
              <X />
            </button>
          </div>

          {admin && (
            <div className="admin-portal-badge">
              <Shield size={14} aria-hidden />
              <span>Admin Portal</span>
            </div>
          )}

          <nav
            aria-label={admin ? "Điều hướng quản trị" : "Điều hướng ứng viên"}
          >
            {groups.map((group) => (
              <div key={group.caption} className="nav-group">
                <div className="caption">{group.caption}</div>
                {group.items.map(({ href, icon: Icon, text, aliases }) => {
                  const isCurrent =
                    path === href || Boolean(aliases?.includes(path));
                  return (
                    <Link
                      key={href}
                      href={href}
                      onClick={() => setOpen(false)}
                      aria-current={isCurrent ? "page" : undefined}
                    >
                      <Icon size={17} className="shrink-0" />
                      <span className="truncate">{text}</span>
                    </Link>
                  );
                })}
              </div>
            ))}
          </nav>

          <div ref={profileRef} className="profile">
            {accountOpen && (
              <div
                className="account-popover"
                role="menu"
                aria-label="Tùy chọn tài khoản"
              >
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setPassword(true);
                    setAccountOpen(false);
                    setOpen(false);
                  }}
                >
                  <KeyRound size={16} />
                  Đổi mật khẩu
                </button>
                <button
                  type="button"
                  role="menuitem"
                  className="danger"
                  onClick={logout}
                >
                  <LogOut size={16} />
                  Đăng xuất
                </button>
              </div>
            )}

            <button
              type="button"
              className="profile-trigger"
              aria-haspopup="menu"
              aria-expanded={accountOpen}
              aria-label="Tài khoản và cài đặt"
              onClick={() => setAccountOpen((prev) => !prev)}
            >
              <span className="avatar">{initials}</span>
              <div className="min-w-0 flex-1 text-left">
                <strong className="block truncate">{user.name}</strong>
                <span className="block truncate text-xs" title={user.email}>
                  {admin ? user.email : role}
                </span>
              </div>
              <ChevronsUpDown size={15} className="shrink-0 opacity-60" />
            </button>
          </div>
        </aside>

        <div className={`content${compactTopbar ? " compact-top" : ""}`}>
          <header className={compactTopbar ? "mobile-only-bar" : ""}>
            <button
              className="mobile"
              aria-label="Mở menu"
              onClick={() => setOpen(true)}
            >
              <Menu />
            </button>
            <span className="crumb">
              {admin ? "Admin Portal" : "Mocktrics"} <ChevronRight size={14} />
            </span>
            <strong>{activeItem.text}</strong>
            <span className={`ml-auto pill${admin ? " admin-pill" : ""}`}>
              {role}
            </span>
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
