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
  red_flags: string[];
  warnings: string[];
  redacted_fields: string[];
  injection_detected: boolean;
};
export function Results({
  profile,
  clear,
}: {
  profile: Profile;
  clear: () => void;
}) {
  const { catalog } = useWorkspace();
  const notices = [...profile.red_flags, ...profile.warnings];
  if (profile.injection_detected)
    notices.unshift("Đã phát hiện và loại nội dung ẩn hoặc chỉ dẫn đáng ngờ.");
  return (
    <div className="stack">
      <div className="panel flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="capitalize">
            {profile.role} · {profile.target_level}
          </h2>
          <p>
            {profile.required_competencies.length} năng lực ·{" "}
            {profile.gaps_to_probe.length} cần hỏi sâu ·{" "}
            {profile.redacted_fields.length} loại thông tin đã che
          </p>
        </div>
        <button className="secondary" onClick={clear}>
          Phân tích hồ sơ khác
        </button>
      </div>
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
          return (
            <article key={id} className="panel stack [overflow-wrap:anywhere]">
              <div className="flex flex-wrap items-center gap-3">
                <h2>{catalog.competencies[id] ?? id}</h2>
                <span className="muted">
                  Trọng số {weight.toLocaleString("vi-VN")}
                </span>
                {profile.gaps_to_probe.includes(id) && (
                  <span className="rounded-full bg-amber-100 px-3 py-1 text-amber-950">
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
                    <p className="muted">Chưa tìm thấy bằng chứng.</p>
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
