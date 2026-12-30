"use client";
import { FormEvent, useEffect, useState } from "react";
import { api, message } from "@/lib/api";
import { Brand } from "@/components/controls";

type Screen = {
  title: string;
  duration_min: number;
  status: "invited" | "active" | "ended";
  prompt: string | null;
  turn: number | null;
  deadline: number | null;
};

const pendingKey = "assessment.pending";

function activateSession(token: string) {
  sessionStorage.setItem("assessment", token);
  sessionStorage.removeItem(pendingKey);
}

async function readScreen(token: string) {
  const pending = sessionStorage.getItem(pendingKey);
  if (pending) {
    // A lost response can leave either credential valid. Never replay consent.
    const recovered = await api<Screen>("assessment", "POST", {
      token: pending,
    }).catch(() => null);
    if (recovered) {
      activateSession(pending);
      return recovered;
    }
  }
  return api<Screen>("assessment", "POST", { token });
}

async function startSession(token: string) {
  const session = sessionStorage.getItem(pendingKey) ?? crypto.randomUUID();
  sessionStorage.setItem(pendingKey, session);
  const next = await api<Screen>("assessment/start", "POST", {
    token,
    consent: true,
    session_token: session,
  });
  activateSession(session);
  return next;
}

function Timer({
  deadline,
  refresh,
}: {
  deadline: number;
  refresh: () => void;
}) {
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  const seconds = Math.max(0, Math.ceil(deadline - now / 1000));
  useEffect(() => {
    if (!seconds) refresh();
  }, [seconds]);
  return (
    <span className="muted">
      Còn {Math.floor(seconds / 60)} phút {seconds % 60} giây
    </span>
  );
}

export default function Assessment() {
  const [screen, setScreen] = useState<Screen>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [answer, setAnswer] = useState("");
  async function send(
    request: (token: string) => Promise<Screen> = readScreen,
  ) {
    setBusy(true);
    setError("");
    try {
      const token = sessionStorage.getItem("assessment");
      if (!token)
        throw new Error("Vui lòng mở liên kết mời trong trình duyệt này.");
      const next = await request(token);
      setScreen(next);
      setAnswer("");
    } catch (err) {
      if (request === startSession) setScreen(undefined);
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }
  useEffect(() => {
    if (location.hash) {
      const invitation = location.hash.slice(1);
      if (invitation !== sessionStorage.getItem("assessment"))
        activateSession(invitation);
      history.replaceState(null, "", location.pathname);
    }
    void send();
  }, []);
  function submit(event: FormEvent) {
    event.preventDefault();
    if (screen?.status === "invited") return void send(startSession);
    void send((token) =>
      api<Screen>("assessment/answers", "POST", {
        token,
        turn: screen?.turn,
        answer,
      }),
    );
  }
  return (
    <main className="max-w-2xl mx-auto px-5 py-10 stack">
      <Brand />
      <section className="stack bg-white rounded-2xl border border-slate-200 p-6 sm:p-9">
        <h1>{screen?.title ?? "Phỏng vấn trực tuyến"}</h1>
        {error && (
          <div role="alert">
            {error} <button onClick={() => send()}>Tải lại</button>
          </div>
        )}
        {!screen && busy && <p>Đang kiểm tra lời mời…</p>}
        {screen?.status === "ended" ? (
          <p className="notice">
            Buổi phỏng vấn đã kết thúc. Cảm ơn bạn đã tham gia.
          </p>
        ) : (
          screen && (
            <form className="stack" onSubmit={submit}>
              {screen.status === "invited" ? (
                <>
                  <p>
                    Thời lượng {screen.duration_min} phút. Sau khi bắt đầu, liên
                    kết chỉ dùng được trong thẻ này. Bạn có thể tải lại trang.
                    Đồng hồ vẫn chạy khi rời trang.
                  </p>
                  <label className="flex gap-3 items-start">
                    <input type="checkbox" required />
                    Tôi đồng ý cho hệ thống lưu câu trả lời, xử lý bằng AI và
                    chia sẻ kết quả với nhà tuyển dụng. Tôi sẽ không nhập thông
                    tin cá nhân.
                  </label>
                  <button disabled={busy} className="primary">
                    Bắt đầu phỏng vấn
                  </button>
                </>
              ) : (
                <>
                  <div className="flex justify-between">
                    <strong>Lượt {screen.turn}</strong>
                    {screen.deadline && (
                      <Timer
                        deadline={screen.deadline}
                        refresh={() => send()}
                      />
                    )}
                  </div>
                  <h2>{screen.prompt}</h2>
                  <label>
                    Câu trả lời
                    <textarea
                      className="rounded-lg border border-slate-300 p-3 font-normal"
                      rows={7}
                      required
                      maxLength={4000}
                      value={answer}
                      onChange={(e) => setAnswer(e.target.value)}
                    />
                  </label>
                  <button disabled={busy} className="primary">
                    {busy ? "Đang gửi…" : "Gửi câu trả lời"}
                  </button>
                </>
              )}
            </form>
          )
        )}
      </section>
    </main>
  );
}
