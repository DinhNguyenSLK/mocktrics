"use client";
import { ProfileRoles } from "@/components/profile-roles";
import { useEffect, useState } from "react";
import { CheckCircle2, Save, SlidersHorizontal } from "lucide-react";
import { api, message } from "@/lib/api";
import { useWorkspace } from "@/lib/workspace";
import { dateTime } from "../../practice/types";

type LevelPolicy = {
  level: "intern" | "junior";
  easy_ratio: number;
  medium_ratio: number;
  hard_ratio: number;
  default_duration_min: number;
  max_duration_min: number;
  max_follow_ups: number;
  hint_threshold: number;
  coding_budget_min: number;
};

type AgentPolicy = {
  intern: LevelPolicy;
  junior: LevelPolicy;
  updated_at: number | null;
};

function LevelPolicyCard({
  title,
  subtitle,
  value,
  onChange,
}: {
  title: string;
  subtitle: string;
  value: LevelPolicy;
  onChange: (next: LevelPolicy) => void;
}) {
  const sum = value.easy_ratio + value.medium_ratio + value.hard_ratio;
  const validSum = sum === 100;

  function patch(partial: Partial<LevelPolicy>) {
    onChange({ ...value, ...partial });
  }

  return (
    <section className="panel stack">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2>{title}</h2>
          <p className="muted text-xs mt-1">{subtitle}</p>
        </div>
        <span className={validSum ? "pill" : "tag locked"}>
          Tổng tỷ lệ: {sum}%
        </span>
      </div>

      <div className="stack !gap-2">
        <strong className="text-sm">Phân bổ tỷ lệ độ khó (%)</strong>
        <div className="bar !h-3 !rounded-full" aria-hidden>
          <div style={{ flex: Math.max(0, value.easy_ratio) }} />
          <div style={{ flex: Math.max(0, value.medium_ratio) }} />
          <div style={{ flex: Math.max(0, value.hard_ratio) }} />
        </div>
        <div className="grid grid-cols-3 gap-3 mt-1">
          <label>
            Dễ (%)
            <input
              aria-label={`${title} Dễ (%)`}
              type="number"
              min={0}
              max={100}
              value={value.easy_ratio}
              onChange={(e) =>
                patch({ easy_ratio: Math.max(0, Number(e.target.value) || 0) })
              }
            />
          </label>
          <label>
            Trung bình (%)
            <input
              aria-label={`${title} Trung bình (%)`}
              type="number"
              min={0}
              max={100}
              value={value.medium_ratio}
              onChange={(e) =>
                patch({
                  medium_ratio: Math.max(0, Number(e.target.value) || 0),
                })
              }
            />
          </label>
          <label>
            Khó (%)
            <input
              aria-label={`${title} Khó (%)`}
              type="number"
              min={0}
              max={100}
              value={value.hard_ratio}
              onChange={(e) =>
                patch({ hard_ratio: Math.max(0, Number(e.target.value) || 0) })
              }
            />
          </label>
        </div>
        {!validSum && (
          <p role="alert" className="text-xs">
            Tổng 3 mức độ khó của {title} phải đúng bằng 100%.
          </p>
        )}
      </div>

      <div className="grid sm:grid-cols-3 gap-3 items-end pt-2 border-t border-slate-200">
        <label>
          Thời lượng mặc định (phút)
          <input
            aria-label={`${title} Thời lượng mặc định`}
            type="number"
            min={5}
            max={180}
            value={value.default_duration_min}
            onChange={(e) =>
              patch({
                default_duration_min: Math.max(5, Number(e.target.value) || 5),
              })
            }
          />
        </label>
        <label>
          Giới hạn tối đa (phút)
          <input
            aria-label={`${title} Giới hạn tối đa`}
            type="number"
            min={10}
            max={180}
            value={value.max_duration_min}
            onChange={(e) =>
              patch({
                max_duration_min: Math.max(10, Number(e.target.value) || 10),
              })
            }
          />
        </label>
        <label>
          Quỹ bài Coding (phút)
          <input
            aria-label={`${title} Quỹ bài Coding`}
            type="number"
            min={0}
            max={60}
            value={value.coding_budget_min}
            onChange={(e) =>
              patch({
                coding_budget_min: Math.max(0, Number(e.target.value) || 0),
              })
            }
          />
        </label>
      </div>

      <div className="grid sm:grid-cols-2 gap-3 items-end pt-2 border-t border-slate-200">
        <label>
          Số lượt hỏi xoáy tối đa (0–5)
          <input
            aria-label={`${title} Số lượt hỏi xoáy tối đa`}
            type="number"
            min={0}
            max={5}
            value={value.max_follow_ups}
            onChange={(e) =>
              patch({
                max_follow_ups: Math.min(
                  5,
                  Math.max(0, Number(e.target.value) || 0),
                ),
              })
            }
          />
        </label>
        <label>
          Ngưỡng tung gợi ý (sau N lượt ngắn/chưa rõ)
          <input
            aria-label={`${title} Ngưỡng tung gợi ý`}
            type="number"
            min={1}
            max={5}
            value={value.hint_threshold}
            onChange={(e) =>
              patch({
                hint_threshold: Math.min(
                  5,
                  Math.max(1, Number(e.target.value) || 1),
                ),
              })
            }
          />
        </label>
      </div>
    </section>
  );
}

export default function AdminAgentPolicyPage() {
  const { user } = useWorkspace();
  const [policy, setPolicy] = useState<AgentPolicy>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [savedNotice, setSavedNotice] = useState("");

  useEffect(() => {
    if (user.role !== "admin") return;
    let alive = true;
    api<AgentPolicy>("admin/agent-policy")
      .then((data) => {
        if (alive) setPolicy(data);
      })
      .catch((err) => {
        if (alive) setError(message(err));
      });
    return () => {
      alive = false;
    };
  }, [user.role]);

  if (user.role !== "admin")
    return <p role="alert">Chỉ quản trị viên được truy cập.</p>;

  const valid =
    policy !== undefined &&
    policy.intern.easy_ratio +
      policy.intern.medium_ratio +
      policy.intern.hard_ratio ===
      100 &&
    policy.junior.easy_ratio +
      policy.junior.medium_ratio +
      policy.junior.hard_ratio ===
      100 &&
    policy.intern.default_duration_min <= policy.intern.max_duration_min &&
    policy.junior.default_duration_min <= policy.junior.max_duration_min;

  async function save() {
    if (!policy || !valid) return;
    setBusy(true);
    setError("");
    setSavedNotice("");
    try {
      const updated = await api<AgentPolicy>("admin/agent-policy", "PUT", {
        intern: policy.intern,
        junior: policy.junior,
      });
      setPolicy(updated);
      setSavedNotice("Đã lưu chính sách Interview Agent và áp dụng cho các phiên mới.");
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <section className="heading flex-wrap">
        <div>
          <h1>Cấu hình Interview Agent</h1>
          <p>
            Điều chỉnh chính sách theo từng cấp bậc: tỷ lệ độ khó, giới hạn thời
            gian, số lượt hỏi xoáy tối đa và ngưỡng tung gợi ý.
          </p>
        </div>
        <button
          type="button"
          className="primary"
          disabled={busy || !valid}
          onClick={save}
        >
          <Save size={16} />
          {busy ? "Đang lưu…" : "Lưu chính sách Agent"}
        </button>
      </section>

      {savedNotice && (
        <p className="notice flex items-center gap-2" role="status">
          <CheckCircle2 size={16} />
          {savedNotice}
        </p>
      )}
      {error && <p role="alert">{error}</p>}
      {!policy && !error && <p role="status">Đang tải cấu hình Agent…</p>}

      {policy && (
        <>
          <div className="grid xl:grid-cols-2 gap-5">
            <LevelPolicyCard
              title="Chính sách Intern"
              subtitle="Ưu tiên câu hỏi nền tảng, gợi ý kịp thời và áp lực thời gian vừa phải."
              value={policy.intern}
              onChange={(intern) => setPolicy({ ...policy, intern })}
            />
            <LevelPolicyCard
              title="Chính sách Junior"
              subtitle="Tăng tỷ trọng trung bình/khó, đào sâu thiết kế hệ thống và trade-off."
              value={policy.junior}
              onChange={(junior) => setPolicy({ ...policy, junior })}
            />
          </div>

          <section className="panel flex items-center justify-between gap-3 flex-wrap text-sm">
            <div className="flex items-center gap-2 text-slate-600">
              <SlidersHorizontal size={16} className="text-indigo-600" />
              <span>
                {policy.updated_at
                  ? `Cập nhật gần nhất: ${dateTime(policy.updated_at)}`
                  : "Đang dùng cấu hình mặc định của hệ thống."}
              </span>
            </div>
            <span className="muted text-xs">
              Các phiên đang diễn ra giữ nguyên cấu hình cũ để đảm bảo tính nhất
              quán.
            </span>
          </section>
        </>
      )}
      <ProfileRoles />
    </>
  );
}
