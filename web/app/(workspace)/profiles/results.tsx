import { ArrowLeft } from "lucide-react";
import { useWorkspace } from "@/lib/workspace";

const strengths = { weak: "Yếu", moderate: "Trung bình", strong: "Mạnh" };

export type Profile = {
  role: string;
  target_level: string;
  required_competencies: {
    competency_id: string;
    weight: number;
    source_quote_jd: string;
  }[];
  evidence_in_cv: {
    competency_id: string;
    quote: string;
    strength: keyof typeof strengths;
  }[];
  gaps_to_probe: string[];
  missing_competencies?: string[];
  weak_competencies?: string[];
  red_flags: string[];
  warnings: string[];
  redacted_fields: string[];
  injection_detected: boolean;
};

const roleTitles: Record<string, string> = {
  backend: "Backend Developer",
  frontend: "Frontend Developer",
};

const levelTitles: Record<string, string> = {
  intern: "Intern",
  junior: "Junior",
};

export function Results({
  profile,
  clear,
  onBackToConfirm,
}: {
  profile: Profile;
  clear: () => void;
  onBackToConfirm?: () => void;
}) {
  const { catalog } = useWorkspace();
  const notices = [...profile.red_flags, ...profile.warnings];
  if (profile.injection_detected) {
    notices.unshift("Đã phát hiện và loại nội dung ẩn hoặc chỉ dẫn đáng ngờ.");
  }

  // Fallback gracefully if an older payload omits explicit missing/weak arrays.
  const missingIds =
    profile.missing_competencies ??
    profile.required_competencies
      .map((item) => item.competency_id)
      .filter(
        (id) =>
          !profile.evidence_in_cv.some((ev) => ev.competency_id === id),
      );
  const weakIds =
    profile.weak_competencies ??
    profile.required_competencies
      .map((item) => item.competency_id)
      .filter((id) => {
        const items = profile.evidence_in_cv.filter(
          (ev) => ev.competency_id === id,
        );
        return (
          items.length > 0 && items.every((ev) => ev.strength === "weak")
        );
      });

  const missingSet = new Set(missingIds);
  const weakSet = new Set(weakIds);
  const coveredCount =
    profile.required_competencies.length - missingIds.length - weakIds.length;
  const nameOf = (id: string) => catalog.competencies[id] ?? id;

  return (
    <div className="stack">
      <div className="panel flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2>
            {roleTitles[profile.role] ?? profile.role} ·{" "}
            {levelTitles[profile.target_level] ?? profile.target_level}
          </h2>
          <p>
            {profile.required_competencies.length} năng lực yêu cầu ·{" "}
            {missingIds.length} thiếu bằng chứng · {weakIds.length} bằng chứng
            yếu · {profile.redacted_fields.length} loại thông tin đã che
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 shrink-0">
          {onBackToConfirm && (
            <button
              type="button"
              className="secondary vault-btn-sm"
              onClick={onBackToConfirm}
            >
              <ArrowLeft size={14} />
              Quay lại xác nhận &amp; PII
            </button>
          )}
          <button
            type="button"
            className={onBackToConfirm ? "practice-btn-ghost" : "secondary"}
            onClick={clear}
          >
            Phân tích hồ sơ khác
          </button>
        </div>
      </div>

      <section
        className="panel profile-gap-summary"
        aria-label="Tổng hợp gap và bằng chứng yếu"
      >
        <div className="profile-gap-col">
          <span className="profile-gap-heading missing">
            Thiếu bằng chứng — Gap ({missingIds.length})
          </span>
          {missingIds.length ? (
            <div className="flex flex-wrap gap-1.5 mt-2">
              {missingIds.map((id) => (
                <span key={id} className="profile-badge missing">
                  {nameOf(id)}
                </span>
              ))}
            </div>
          ) : (
            <p className="muted text-xs mt-1.5">
              Không có năng lực nào thiếu hoàn toàn trong CV.
            </p>
          )}
        </div>

        <div className="profile-gap-col">
          <span className="profile-gap-heading weak">
            Bằng chứng CV yếu ({weakIds.length})
          </span>
          {weakIds.length ? (
            <div className="flex flex-wrap gap-1.5 mt-2">
              {weakIds.map((id) => (
                <span key={id} className="profile-badge weak">
                  {nameOf(id)}
                </span>
              ))}
            </div>
          ) : (
            <p className="muted text-xs mt-1.5">
              Không có năng lực nào chỉ dừng ở mức nhắc tên yếu.
            </p>
          )}
        </div>

        <div className="profile-gap-col">
          <span className="profile-gap-heading covered">
            Đáp ứng tốt ({Math.max(0, coveredCount)})
          </span>
          <p className="muted text-xs mt-1.5">
            Các năng lực có bằng chứng trung bình hoặc mạnh trong CV so với mức{" "}
            <strong>
              {levelTitles[profile.target_level] ?? profile.target_level}
            </strong>
            .
          </p>
        </div>
      </section>

      {notices.length > 0 && (
        <div
          className="rounded-xl bg-amber-50 text-amber-950 p-4"
          role="status"
        >
          {notices.map((text) => (
            <p key={text}>{text}</p>
          ))}
        </div>
      )}

      {profile.required_competencies.map(
        ({ competency_id: id, source_quote_jd, weight }) => {
          const evidence = profile.evidence_in_cv.filter(
            (item) => item.competency_id === id,
          );
          const isMissing = missingSet.has(id);
          const isWeak = weakSet.has(id);
          return (
            <article key={id} className="panel stack [overflow-wrap:anywhere]">
              <div className="flex flex-wrap items-center gap-2.5">
                <h2>{nameOf(id)}</h2>
                <span className="muted">
                  Trọng số {weight.toLocaleString("vi-VN")}
                </span>
                {isMissing && (
                  <span className="profile-badge missing">
                    Thiếu bằng chứng (Gap)
                  </span>
                )}
                {isWeak && (
                  <span className="profile-badge weak">Bằng chứng yếu</span>
                )}
                {!isMissing && !isWeak && (
                  <span className="profile-badge covered">Đáp ứng tốt</span>
                )}
                {profile.gaps_to_probe.includes(id) && (
                  <span className="rounded-full bg-amber-100 px-3 py-1 text-amber-950 text-xs font-medium">
                    Cần hỏi sâu
                  </span>
                )}
              </div>
              <div className="grid gap-5 md:grid-cols-2">
                <div>
                  <strong>Yêu cầu trong JD</strong>
                  <blockquote>{source_quote_jd}</blockquote>
                </div>
                <div>
                  <strong>Bằng chứng trong CV</strong>
                  {evidence.length ? (
                    evidence.map(({ quote, strength }, i) => (
                      <blockquote key={i}>
                        {quote}{" "}
                        <span className="text-indigo-700">
                          · {strengths[strength]}
                        </span>
                      </blockquote>
                    ))
                  ) : (
                    <p className="muted">Chưa tìm thấy bằng chứng trong CV.</p>
                  )}
                </div>
              </div>
            </article>
          );
        },
      )}
      <p className="muted">
        Kết quả hỗ trợ chuẩn bị câu hỏi phỏng vấn. Rời trang sẽ xóa kết quả.
      </p>
    </div>
  );
}
