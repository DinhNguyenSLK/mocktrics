"use client";
import { FormEvent, useState } from "react";
import { CheckCircle2, Flag } from "lucide-react";
import { api, message } from "@/lib/api";
import { Modal } from "@/components/controls";

type TargetType = "question" | "coding_task" | "session";
type Category =
  | "wrong_content"
  | "unclear_prompt"
  | "broken_test"
  | "scoring_issue"
  | "other";

const CATEGORY_LABELS: Record<Category, string> = {
  wrong_content: "Nội dung kiến thức sai hoặc lỗi thời",
  unclear_prompt: "Đề bài / câu hỏi chưa rõ ngữ cảnh",
  broken_test: "Test case hoặc sandbox bị lỗi",
  scoring_issue: "Điểm số hoặc nhận xét chưa hợp lý",
  other: "Vấn đề khác",
};

export function ReportIssueModal({
  targetType,
  targetId,
  targetLabel,
  close,
}: {
  targetType: TargetType;
  targetId: string;
  targetLabel: string;
  close: () => void;
}) {
  const [category, setCategory] = useState<Category>(
    targetType === "coding_task" ? "broken_test" : "unclear_prompt",
  );
  const [description, setDescription] = useState("");
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (description.trim().length < 5) {
      setError("Vui lòng mô tả lỗi tối thiểu 5 ký tự.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await api("practice/reports", "POST", {
        target_type: targetType,
        target_id: targetId,
        category,
        description: description.trim(),
      });
      setSent(true);
    } catch (err) {
      setError(message(err));
      setBusy(false);
    }
  }

  return (
    <Modal title="Báo lỗi đề / phiên luyện" close={close}>
      {sent ? (
        <div className="stack">
          <div className="notice flex items-center gap-2.5">
            <CheckCircle2 size={18} className="shrink-0" />
            <span>
              Đã gửi phản hồi tới Admin Portal. Cảm ơn bạn đã góp ý cải thiện
              kho đề!
            </span>
          </div>
          <div className="flex justify-end">
            <button type="button" className="primary" onClick={close}>
              Đóng
            </button>
          </div>
        </div>
      ) : (
        <form className="stack" onSubmit={submit}>
          <p className="muted text-sm">
            Đối tượng báo lỗi: <strong>{targetLabel}</strong>{" "}
            <span className="font-mono text-xs">({targetId})</span>
          </p>
          <label>
            Loại vấn đề
            <select
              value={category}
              disabled={busy}
              onChange={(e) => setCategory(e.target.value as Category)}
            >
              {Object.entries(CATEGORY_LABELS).map(([key, text]) => (
                <option key={key} value={key}>
                  {text}
                </option>
              ))}
            </select>
          </label>
          <label>
            Mô tả chi tiết
            <textarea
              required
              rows={4}
              minLength={5}
              maxLength={2000}
              disabled={busy}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Ví dụ: Đề thiếu điều kiện biên hoặc test case trả sai kết quả…"
              className="interview-textarea"
            />
          </label>
          {error && <p role="alert">{error}</p>}
          <div className="flex justify-end gap-2.5">
            <button type="button" className="secondary" onClick={close}>
              Hủy
            </button>
            <button type="submit" className="primary" disabled={busy}>
              <Flag size={15} />
              {busy ? "Đang gửi…" : "Gửi báo lỗi"}
            </button>
          </div>
        </form>
      )}
    </Modal>
  );
}
