"use client";

import { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  ChevronDown,
  Info,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  X,
} from "lucide-react";
import { useWorkspace } from "@/lib/workspace";

export type RequirementImportance = "must_have" | "nice_to_have";
type CompetencyStatus = "missing" | "weak" | "covered";
type EvidenceStrength = "weak" | "moderate" | "strong";

const STRENGTH_LABELS: Record<EvidenceStrength, string> = {
  weak: "Yếu",
  moderate: "Trung bình",
  strong: "Mạnh",
};

const IMPORTANCE_LABELS: Record<RequirementImportance, string> = {
  must_have: "Bắt buộc",
  nice_to_have: "Ưu tiên",
};

const STATUS_LABELS: Record<CompetencyStatus, string> = {
  missing: "Thiếu bằng chứng",
  weak: "Bằng chứng yếu",
  covered: "Đáp ứng tốt",
};

const IMPORTANCE_ORDER: Record<RequirementImportance, number> = {
  must_have: 0,
  nice_to_have: 1,
};

const STATUS_ORDER: Record<CompetencyStatus, number> = {
  missing: 0,
  weak: 1,
  covered: 2,
};

export type Profile = {
  role: string;
  target_level: string;
  required_competencies: {
    competency_id: string;
    weight: number;
    source_quote_jd: string;
    importance?: RequirementImportance | null;
  }[];
  evidence_in_cv: {
    competency_id: string;
    quote: string;
    strength: EvidenceStrength;
  }[];
  gaps_to_probe: string[];
  missing_competencies?: string[];
  weak_competencies?: string[];
  red_flags: string[];
  warnings: string[];
  redacted_fields: string[];
  injection_detected: boolean;
};

const ROLE_TITLES: Record<string, string> = {
  backend: "Backend Developer",
  frontend: "Frontend Developer",
};

const LEVEL_TITLES: Record<string, string> = {
  intern: "Intern",
  junior: "Junior",
};

type EnrichedCompetency = {
  competency_id: string;
  weight: number;
  weightPct: number;
  source_quote_jd: string;
  importance: RequirementImportance | null;
  status: CompetencyStatus;
  gapToProbe: boolean;
  evidence: Profile["evidence_in_cv"];
};

function defaultExpandedIds(items: EnrichedCompetency[]): Set<string> {
  const priorityGaps = items
    .filter(
      (item) =>
        item.importance === "must_have" &&
        (item.status === "missing" || item.status === "weak"),
    )
    .map((item) => item.competency_id);
  if (priorityGaps.length > 0) {
    return new Set(priorityGaps);
  }
  const anyGaps = items
    .filter((item) => item.status === "missing" || item.status === "weak")
    .slice(0, 3)
    .map((item) => item.competency_id);
  if (anyGaps.length > 0) {
    return new Set(anyGaps);
  }
  return new Set(items.slice(0, 1).map((item) => item.competency_id));
}

export function Results({
  profile,
  clear,
  onBackToConfirm,
  mode = "standalone",
}: {
  profile: Profile;
  clear: () => void;
  onBackToConfirm?: () => void;
  mode?: "standalone" | "embedded";
}) {
  const { catalog } = useWorkspace();
  const isEmbedded = mode === "embedded";

  const notices = useMemo(() => {
    const items = [...profile.red_flags, ...profile.warnings];
    if (profile.injection_detected) {
      items.unshift("Đã phát hiện và loại nội dung ẩn hoặc chỉ dẫn đáng ngờ.");
    }
    return items;
  }, [profile.red_flags, profile.warnings, profile.injection_detected]);

  const enriched = useMemo<EnrichedCompetency[]>(() => {
    // Fallback gracefully if an older payload omits explicit missing/weak arrays.
    const missingSet = new Set(
      profile.missing_competencies ??
        profile.required_competencies
          .map((item) => item.competency_id)
          .filter(
            (id) =>
              !profile.evidence_in_cv.some((ev) => ev.competency_id === id),
          ),
    );
    const weakSet = new Set(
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
          }),
    );
    const gapSet = new Set(profile.gaps_to_probe);
    const totalWeight =
      profile.required_competencies.reduce((sum, item) => sum + item.weight, 0) ||
      1;

    return profile.required_competencies
      .map((item) => {
        const status: CompetencyStatus = missingSet.has(item.competency_id)
          ? "missing"
          : weakSet.has(item.competency_id)
            ? "weak"
            : "covered";
        const importance: RequirementImportance | null =
          item.importance === "must_have" || item.importance === "nice_to_have"
            ? item.importance
            : null;
        return {
          competency_id: item.competency_id,
          weight: item.weight,
          weightPct: (item.weight / totalWeight) * 100,
          source_quote_jd: item.source_quote_jd,
          importance,
          status,
          gapToProbe: gapSet.has(item.competency_id),
          evidence: profile.evidence_in_cv.filter(
            (ev) => ev.competency_id === item.competency_id,
          ),
        };
      })
      .sort((a, b) => {
        const impA = a.importance ? IMPORTANCE_ORDER[a.importance] : 2;
        const impB = b.importance ? IMPORTANCE_ORDER[b.importance] : 2;
        if (impA !== impB) return impA - impB;
        if (STATUS_ORDER[a.status] !== STATUS_ORDER[b.status]) {
          return STATUS_ORDER[a.status] - STATUS_ORDER[b.status];
        }
        return b.weight - a.weight;
      });
  }, [profile]);

  const [detailsOpen, setDetailsOpen] = useState(!isEmbedded);
  const [importanceFilter, setImportanceFilter] = useState<
    "all" | RequirementImportance
  >("all");
  const [statusFilter, setStatusFilter] = useState<"all" | CompetencyStatus>(
    "all",
  );
  const [expandedIds, setExpandedIds] = useState<Set<string>>(() =>
    defaultExpandedIds(enriched),
  );

  useEffect(() => {
    setExpandedIds(defaultExpandedIds(enriched));
    setImportanceFilter("all");
    setStatusFilter("all");
    setDetailsOpen(!isEmbedded);
  }, [enriched, isEmbedded]);

  const hasImportance = enriched.some((item) => item.importance !== null);
  const mustHaveCount = enriched.filter(
    (item) => item.importance === "must_have",
  ).length;
  const niceToHaveCount = enriched.filter(
    (item) => item.importance === "nice_to_have",
  ).length;

  const stats = useMemo(() => {
    const bucket = (status: CompetencyStatus) => {
      const subset = enriched.filter((item) => item.status === status);
      return {
        count: subset.length,
        mustHave: subset.filter((item) => item.importance === "must_have")
          .length,
        pct: subset.reduce((sum, item) => sum + item.weightPct, 0),
      };
    };
    return {
      missing: bucket("missing"),
      weak: bucket("weak"),
      covered: bucket("covered"),
    };
  }, [enriched]);

  const visibleItems = useMemo(
    () =>
      enriched.filter((item) => {
        if (
          importanceFilter !== "all" &&
          item.importance !== importanceFilter
        ) {
          return false;
        }
        if (statusFilter !== "all" && item.status !== statusFilter) {
          return false;
        }
        return true;
      }),
    [enriched, importanceFilter, statusFilter],
  );

  const allVisibleExpanded =
    visibleItems.length > 0 &&
    visibleItems.every((item) => expandedIds.has(item.competency_id));

  const nameOf = (id: string) => catalog.competencies[id] ?? id;
  const roleTitle = ROLE_TITLES[profile.role] ?? profile.role;
  const levelTitle = LEVEL_TITLES[profile.target_level] ?? profile.target_level;

  function toggleStatusTile(status: CompetencyStatus) {
    const next = statusFilter === status ? "all" : status;
    setStatusFilter(next);
    if (isEmbedded && next !== "all") {
      setDetailsOpen(true);
    }
  }

  function toggleRow(id: string) {
    setExpandedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
  }

  function toggleExpandAll() {
    setExpandedIds((prev) => {
      const next = new Set(prev);
      if (allVisibleExpanded) {
        visibleItems.forEach((item) => next.delete(item.competency_id));
      } else {
        visibleItems.forEach((item) => next.add(item.competency_id));
      }
      return next;
    });
  }

  const kpiTiles: {
    status: CompetencyStatus;
    label: string;
    count: number;
    mustHave: number;
    pct: number;
  }[] = [
    {
      status: "missing",
      label: STATUS_LABELS.missing,
      ...stats.missing,
    },
    {
      status: "weak",
      label: STATUS_LABELS.weak,
      ...stats.weak,
    },
    {
      status: "covered",
      label: STATUS_LABELS.covered,
      ...stats.covered,
    },
  ];

  return (
    <div className="profile-res-shell">
      <section
        className="panel profile-res-summary"
        aria-label="Tổng quan hồ sơ năng lực"
      >
        <div className="profile-res-head">
          <div className="min-w-0">
            <h2
              className="profile-res-title"
              aria-label={`${roleTitle} · ${levelTitle}`}
            >
              <span>{roleTitle}</span>
              <span className="profile-res-level-pill">{levelTitle}</span>
            </h2>
            <div className="profile-res-meta">
              <span>
                <strong>{enriched.length}</strong> năng lực yêu cầu
                {hasImportance && (
                  <>
                    {" "}
                    ({mustHaveCount} Bắt buộc · {niceToHaveCount} Ưu tiên)
                  </>
                )}
              </span>
              {profile.redacted_fields.length > 0 && (
                <span className="profile-res-pii-chip">
                  <ShieldCheck size={13} aria-hidden />
                  Đã che {profile.redacted_fields.length} loại PII
                </span>
              )}
            </div>
          </div>

          <div className="profile-res-actions">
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
              <RotateCcw size={14} />
              Phân tích hồ sơ khác
            </button>
          </div>
        </div>

        <div className="profile-res-coverage">
          <div className="profile-res-coverage-top">
            <span className="profile-res-coverage-label">
              Phân bổ trọng số theo mức đáp ứng CV
            </span>
            <span className="profile-res-coverage-legend">
              <span className="profile-res-legend-item covered">
                {Math.round(stats.covered.pct)}% đáp ứng tốt
              </span>
              <span aria-hidden>·</span>
              <span className="profile-res-legend-item weak">
                {Math.round(stats.weak.pct)}% yếu
              </span>
              <span aria-hidden>·</span>
              <span className="profile-res-legend-item missing">
                {Math.round(stats.missing.pct)}% thiếu
              </span>
            </span>
          </div>

          <div
            className="profile-res-bar"
            role="img"
            aria-label={`Đáp ứng tốt ${Math.round(stats.covered.pct)}%, bằng chứng yếu ${Math.round(stats.weak.pct)}%, thiếu bằng chứng ${Math.round(stats.missing.pct)}%`}
          >
            {stats.covered.pct > 0 && (
              <span
                className="profile-res-bar-seg covered"
                style={{ width: `${stats.covered.pct}%` }}
              />
            )}
            {stats.weak.pct > 0 && (
              <span
                className="profile-res-bar-seg weak"
                style={{ width: `${stats.weak.pct}%` }}
              />
            )}
            {stats.missing.pct > 0 && (
              <span
                className="profile-res-bar-seg missing"
                style={{ width: `${stats.missing.pct}%` }}
              />
            )}
          </div>

          <div className="profile-res-kpi-grid">
            {kpiTiles.map((tile) => {
              const active = statusFilter === tile.status;
              return (
                <button
                  key={tile.status}
                  type="button"
                  aria-pressed={active}
                  className={`profile-res-kpi ${tile.status}${active ? " active" : ""}`}
                  onClick={() => toggleStatusTile(tile.status)}
                >
                  <div className="profile-res-kpi-top">
                    <span className="profile-res-kpi-label">
                      <span
                        className={`profile-res-dot ${tile.status}`}
                        aria-hidden
                      />
                      {tile.label}
                    </span>
                    <strong className="profile-res-kpi-num">
                      {tile.count}
                    </strong>
                  </div>
                  <div className="profile-res-kpi-sub">
                    {hasImportance ? (
                      <>
                        <span>{tile.mustHave} Bắt buộc</span>
                        <span aria-hidden>·</span>
                      </>
                    ) : null}
                    <span>{Math.round(tile.pct)}% trọng số</span>
                  </div>
                </button>
              );
            })}
          </div>
        </div>

        {isEmbedded && (
          <button
            type="button"
            className="profile-res-embed-toggle"
            aria-expanded={detailsOpen}
            onClick={() => setDetailsOpen((open) => !open)}
          >
            <span>
              {detailsOpen
                ? "Thu gọn đối chiếu chi tiết JD – CV"
                : `Xem đối chiếu chi tiết ${enriched.length} năng lực (JD – CV)`}
            </span>
            <ChevronDown
              size={16}
              className={`profile-res-chevron${detailsOpen ? " open" : ""}`}
              aria-hidden
            />
          </button>
        )}
      </section>

      {notices.length > 0 && (
        <div
          className={`profile-res-callout${profile.injection_detected ? " danger" : ""}`}
          role="status"
        >
          <AlertTriangle size={16} className="shrink-0 mt-0.5" aria-hidden />
          <div className="grid gap-1">
            {notices.map((text) => (
              <p key={text} className="m-0">
                {text}
              </p>
            ))}
          </div>
        </div>
      )}

      {detailsOpen && (
        <div className="profile-res-details">
          <div className="profile-res-toolbar">
            <div className="profile-res-filters">
              {hasImportance && (
                <div
                  className="profile-res-seg"
                  role="group"
                  aria-label="Lọc theo phân loại yêu cầu"
                >
                  <button
                    type="button"
                    aria-pressed={importanceFilter === "all"}
                    className={importanceFilter === "all" ? "active" : ""}
                    onClick={() => setImportanceFilter("all")}
                  >
                    Tất cả ({enriched.length})
                  </button>
                  <button
                    type="button"
                    aria-pressed={importanceFilter === "must_have"}
                    className={importanceFilter === "must_have" ? "active" : ""}
                    onClick={() => setImportanceFilter("must_have")}
                  >
                    Bắt buộc ({mustHaveCount})
                  </button>
                  <button
                    type="button"
                    aria-pressed={importanceFilter === "nice_to_have"}
                    className={
                      importanceFilter === "nice_to_have" ? "active" : ""
                    }
                    onClick={() => setImportanceFilter("nice_to_have")}
                  >
                    Ưu tiên ({niceToHaveCount})
                  </button>
                </div>
              )}

              {statusFilter !== "all" && (
                <button
                  type="button"
                  className="profile-res-active-filter"
                  onClick={() => setStatusFilter("all")}
                >
                  <span>Lọc: {STATUS_LABELS[statusFilter]}</span>
                  <X size={13} aria-hidden />
                </button>
              )}
            </div>

            {visibleItems.length > 0 && (
              <button
                type="button"
                className="profile-res-expand-btn"
                onClick={toggleExpandAll}
              >
                {allVisibleExpanded ? "Thu gọn tất cả" : "Mở rộng tất cả"}
              </button>
            )}
          </div>

          <section
            className="panel profile-res-list-card"
            aria-label="Danh sách đối chiếu năng lực"
          >
            {visibleItems.length === 0 ? (
              <div className="profile-res-empty">
                <p className="m-0 font-medium text-slate-700">
                  Không có năng lực nào khớp bộ lọc hiện tại.
                </p>
                <button
                  type="button"
                  className="secondary vault-btn-sm mt-2"
                  onClick={() => {
                    setImportanceFilter("all");
                    setStatusFilter("all");
                  }}
                >
                  Đặt lại bộ lọc
                </button>
              </div>
            ) : (
              <>
                <div
                  className={`profile-res-table-head${hasImportance ? "" : " no-importance"}`}
                  aria-hidden
                >
                  <span>Năng lực</span>
                  {hasImportance && <span>Phân loại</span>}
                  <span className="text-right">Trọng số</span>
                  <span>Trạng thái</span>
                  <span />
                </div>

                <div className="profile-res-rows">
                  {visibleItems.map((item) => {
                    const isOpen = expandedIds.has(item.competency_id);
                    const roundedWeight = Math.round(item.weightPct);
                    return (
                      <article
                        key={item.competency_id}
                        className={`profile-res-row${isOpen ? " open" : ""}`}
                      >
                        <button
                          type="button"
                          className={`profile-res-row-trigger${hasImportance ? "" : " no-importance"}`}
                          aria-expanded={isOpen}
                          onClick={() => toggleRow(item.competency_id)}
                        >
                          <span className="profile-res-cell-name">
                            <span className="profile-res-comp-name">
                              {nameOf(item.competency_id)}
                            </span>
                            {item.gapToProbe && (
                              <span className="profile-res-probe-hint">
                                <Sparkles size={12} aria-hidden />
                                Ưu tiên hỏi sâu
                              </span>
                            )}
                          </span>

                          {hasImportance && (
                            <span className="profile-res-cell-imp">
                              {item.importance ? (
                                <span
                                  className={`profile-imp-pill ${item.importance}`}
                                >
                                  {IMPORTANCE_LABELS[item.importance]}
                                </span>
                              ) : (
                                <span className="muted text-xs">—</span>
                              )}
                            </span>
                          )}

                          <span className="profile-res-cell-weight">
                            <span className="profile-res-weight-val">
                              {roundedWeight}%
                            </span>
                            <span
                              className="profile-res-weight-track"
                              aria-hidden
                            >
                              <span
                                className="profile-res-weight-fill"
                                style={{
                                  width: `${Math.min(100, Math.max(6, roundedWeight))}%`,
                                }}
                              />
                            </span>
                          </span>

                          <span className="profile-res-cell-status">
                            <span className={`profile-badge ${item.status}`}>
                              <span
                                className={`profile-res-dot ${item.status}`}
                                aria-hidden
                              />
                              {STATUS_LABELS[item.status]}
                            </span>
                          </span>

                          <span
                            className="profile-res-cell-chevron"
                            aria-hidden
                          >
                            <ChevronDown
                              size={16}
                              className={`profile-res-chevron${isOpen ? " open" : ""}`}
                            />
                          </span>
                        </button>

                        {isOpen && (
                          <div className="profile-res-row-detail">
                            <div className="profile-res-compare-col">
                              <span className="profile-res-col-eyebrow">
                                Yêu cầu trong JD
                              </span>
                              <blockquote className="profile-res-quote jd">
                                {item.source_quote_jd}
                              </blockquote>
                            </div>

                            <div className="profile-res-compare-col cv">
                              <span className="profile-res-col-eyebrow">
                                Bằng chứng trong CV
                              </span>
                              {item.evidence.length > 0 ? (
                                <div className="profile-res-ev-list">
                                  {item.evidence.map((ev, index) => (
                                    <div
                                      key={`${item.competency_id}-${index}`}
                                      className={`profile-res-quote cv ${ev.strength}`}
                                    >
                                      <div className="profile-res-ev-head">
                                        <span
                                          className={`profile-res-strength ${ev.strength}`}
                                        >
                                          Mức độ: {STRENGTH_LABELS[ev.strength]}
                                        </span>
                                      </div>
                                      <p className="m-0">{ev.quote}</p>
                                    </div>
                                  ))}
                                </div>
                              ) : (
                                <div className="profile-res-gap-empty">
                                  <p className="m-0 font-medium text-red-900">
                                    Chưa tìm thấy bằng chứng trong CV.
                                  </p>
                                  {item.gapToProbe && (
                                    <p className="m-0 mt-1 text-xs text-red-800/80">
                                      Nên ưu tiên đặt câu hỏi tình huống hoặc
                                      thực hành để kiểm chứng năng lực này.
                                    </p>
                                  )}
                                </div>
                              )}
                            </div>
                          </div>
                        )}
                      </article>
                    );
                  })}
                </div>
              </>
            )}
          </section>
        </div>
      )}

      {!isEmbedded && (
        <p className="profile-res-footnote">
          <Info size={14} className="shrink-0" aria-hidden />
          <span>
            Kết quả hỗ trợ chuẩn bị câu hỏi phỏng vấn. Rời trang sẽ xóa kết quả.
          </span>
        </p>
      )}
    </div>
  );
}
