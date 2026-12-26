"use client";
import { FormEvent, useState } from "react";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { api, message, User } from "@/lib/api";
import { Brand, Password } from "@/components/controls";
import { LoginArt } from "@/components/login-art";

export default function SignIn() {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api(
        "session",
        "POST",
        Object.fromEntries(new FormData(e.currentTarget)),
      );
      const user = await api<User>("session");
      location.replace(
        user.role === "admin" ? "/admin/operations" : "/dashboard",
      );
    } catch (err) {
      setError(message(err));
      setBusy(false);
    }
  }
  return (
    <main className="login">
      <section className="intro">
        <Brand />
        <div className="pitch">
          <LoginArt />
          <h1>
            Mỗi câu hỏi, một góc nhìn
            <br />
            về <em>năng lực.</em>
          </h1>
          <p>
            Luyện trả lời câu hỏi kỹ thuật, xem lại dẫn chứng và chọn kỹ năng
            cần cải thiện cho lần phỏng vấn tiếp theo.
          </p>
        </div>
        <small>Mocktrics · Luyện phỏng vấn kỹ thuật</small>
      </section>
      <section className="access">
        <div className="access-inner">
          <div className="mobile-brand">
            <Brand />
          </div>
          <div className="kicker">Chào mừng bạn trở lại</div>
          <h1>Đăng nhập</h1>
          <p className="muted">Nhập email và mật khẩu của bạn để tiếp tục.</p>
          <form onSubmit={submit} className="stack">
            <label>
              Email
              <input
                name="email"
                type="email"
                required
                maxLength={254}
                autoComplete="username"
                placeholder="ban@congty.vn"
              />
            </label>
            <Password current />
            {error && <p role="alert">{error}</p>}
            <button className="primary" disabled={busy}>
              {busy ? "Đang đăng nhập…" : "Đăng nhập"}
              <ArrowRight size={18} />
            </button>
          </form>
          <div className="secure">
            Chưa có tài khoản?
            <Link className="link" href="/register">
              Đăng ký
            </Link>
          </div>
        </div>
      </section>
    </main>
  );
}
