"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, CalendarDays, Plus } from "lucide-react";
import { api, message } from "@/lib/api";
import { dateTime, type PracticeRecord } from "../practice/types";

const states = {
  active: "Đang luyện tập",
  paused: "Tạm dừng",
  ended: "Đã kết thúc",
  expired: "Hết hạn",
};
function HistoryEntry({ item }: { item: PracticeRecord }) {
  const graded = item.feedback?.scores.filter((score) => score.score !== null);
  const action = item.feedback
    ? "Xem kết quả"
    : item.status === "ended"
      ? "Chấm điểm"
      : item.status === "expired"
        ? "Xem lại"
        : "Tiếp tục";
  return (
    <article className="panel flex flex-wrap gap-5 items-center">
      <span className="stat-icon shrink-0">
        <CalendarDays size={22} />
      </span>
      <div className="grow">
        <div className="flex gap-3 items-center flex-wrap">
          <h2 className="capitalize">
            {item.role} · {item.level}
          </h2>
          <span className="pill">
            {item.feedback ? "Đã chấm" : states[item.status]}
          </span>
        </div>
        <p className="muted mt-2">
          {dateTime(item.consent_at)} · {item.duration_min} phút ·{" "}
          {item.personalized ? "Theo JD và CV" : "Theo vị trí"}
        </p>
        {graded && (
          <p className="mt-1">
            {graded.length}/{item.feedback?.scores.length} năng lực có điểm
          </p>
        )}
      </div>
      <Link
        href={"/practice?session=" + encodeURIComponent(item.session_id)}
        className="secondary"
      >
        {action}
        <ArrowRight size={16} />
      </Link>
    </article>
  );
}
export default function History() {
  const [items, setItems] = useState<PracticeRecord[]>();
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    api<PracticeRecord[]>("practice")
      .then((rows) => {
        if (active)
          setItems([...rows].sort((a, b) => b.consent_at - a.consent_at));
      })
      .catch((err) => {
        if (active) setError(message(err));
      });
    return () => {
      active = false;
    };
  }, []);
  return (
    <>
      <div className="heading flex-wrap">
        <div>
          <h1>Lịch sử luyện tập</h1>
          <p>Mở lại phiên đã lưu hoặc xem nhận xét sau khi chấm.</p>
        </div>
        <Link href="/practice" className="primary">
          <Plus size={17} />
          Luyện phỏng vấn
        </Link>
      </div>
      {error ? (
        <p role="alert">
          {error} <button onClick={() => location.reload()}>Tải lại</button>
        </p>
      ) : !items ? (
        <p role="status">Đang tải lịch sử…</p>
      ) : items.length === 0 ? (
        <div className="panel text-center">
          <h2>Bạn chưa có phiên luyện tập nào</h2>
          <p className="muted">
            Bắt đầu một buổi phỏng vấn để theo dõi kết quả tại đây.
          </p>
        </div>
      ) : (
        items.map((item) => <HistoryEntry key={item.session_id} item={item} />)
      )}
    </>
  );
}
