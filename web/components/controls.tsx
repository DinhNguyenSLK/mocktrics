"use client";
import { Eye, EyeOff, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";

export function Brand({ subtitle }: { subtitle?: string } = {}) {
  return (
    <span className="brand">
      <svg viewBox="0 0 40 40" width="36" height="36" aria-hidden>
        <defs>
          <linearGradient id="mocktricsBrandGrad" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#7268f7" />
            <stop offset="100%" stopColor="#4f46e5" />
          </linearGradient>
        </defs>
        <rect width="40" height="40" rx="12" fill="url(#mocktricsBrandGrad)" />
        <path
          d="M10 27V13l10 10 10-10v14"
          stroke="#ffffff"
          strokeWidth="4"
          strokeLinecap="round"
          strokeLinejoin="round"
          fill="none"
        />
      </svg>
      <span className="brand-text">
        <span>Mocktrics</span>
        {subtitle && <small className="brand-sub">{subtitle}</small>}
      </span>
    </span>
  );
}

export function Password({
  name = "password",
  label = "Mật khẩu",
  current = false,
}: {
  name?: string;
  label?: string;
  current?: boolean;
}) {
  const [shown, show] = useState(false);
  return (
    <label>
      {label}
      <span className="password">
        <input
          name={name}
          autoComplete={current ? "current-password" : "new-password"}
          type={shown ? "text" : "password"}
          required
          minLength={current ? 1 : 12}
          maxLength={128}
          placeholder={current ? "Nhập mật khẩu" : "Tối thiểu 12 ký tự"}
        />
        <button
          type="button"
          aria-label={shown ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
          aria-pressed={shown}
          onClick={() => show(!shown)}
        >
          {shown ? <EyeOff size={18} /> : <Eye size={18} />}
        </button>
      </span>
    </label>
  );
}
export function Modal({
  title,
  close,
  children,
}: {
  title: string;
  close: () => void;
  children: React.ReactNode;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = dialog.current!;
    el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog ref={dialog} aria-labelledby="dialog-title" onCancel={close}>
      <div className="flex items-center justify-between gap-4 mb-5">
        <h2 id="dialog-title">{title}</h2>
        <button aria-label="Đóng" onClick={close} className="icon">
          <X size={20} />
        </button>
      </div>
      {children}
    </dialog>
  );
}
