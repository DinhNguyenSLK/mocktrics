"use client";
import { FormEvent, useState } from "react";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { Brand, Password } from "@/components/controls";
import { LoginArt } from "@/components/login-art";
import { api, message } from "@/lib/api";

export default function Register() {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [created, setCreated] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const name = String(fields.get("name")).trim();
    const email = String(fields.get("email")).trim();
    const password = fields.get("password");
    setError("");
    setBusy(true);
    try {
      await api("register", "POST", { name, email, password });
      setCreated(true);
    } catch (err) {
      setError(message(err));
      setBusy(false);
      return;
    }
    try {
      await api("session", "POST", { email, password });
      location.replace("/practice");
    } catch {
      setError("Đã tạo tài khoản. Hãy đăng nhập để bắt đầu luyện tập.");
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
            Chuẩn bị cho <em>buổi phỏng vấn</em> của bạn.
          </h1>
          <p>
            Chọn vị trí, luyện trả lời theo thời gian thực và xem lại phản hồi
            sau mỗi phiên.
          </p>
        </div>
        <small>Mocktrics · Luyện phỏng vấn kỹ thuật</small>
      </section>
      <section className="access">
        <div className="access-inner">
          <div className="mobile-brand">
            <Brand />
          </div>
          <div className="kicker">Tài khoản ứng viên</div>
          <h1>Đăng ký</h1>
          <p className="muted">Tạo tài khoản để lưu lịch sử luyện tập.</p>
          <form onSubmit={submit} className="stack">
            <label>
              Họ và tên
              <input
                name="name"
                required
                maxLength={100}
                autoComplete="name"
                pattern=".*\S.*"
              />
            </label>
            <label>
              Email
              <input
                name="email"
                type="email"
                required
                maxLength={254}
                autoComplete="username"
                placeholder="ban@example.com"
              />
            </label>
            <Password label="Mật khẩu (12–128 ký tự)" />
            {error && <p role="alert">{error}</p>}
            <button className="primary" disabled={busy || created}>
              {created
                ? "Đã tạo tài khoản"
                : busy
                  ? "Đang tạo tài khoản…"
                  : "Đăng ký"}
              <ArrowRight size={18} />
            </button>
          </form>
          <div className="secure">
            Đã có tài khoản?
            <Link className="link" href="/sign-in">
              Đăng nhập
            </Link>
          </div>
        </div>
      </section>
    </main>
  );
}
