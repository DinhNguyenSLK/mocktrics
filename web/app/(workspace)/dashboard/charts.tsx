"use client";
import { useMemo, useState } from "react";
import Link from "next/link";
import {
  Activity,
  ArrowRight,
  BarChart3,
  Flame,
  TrendingUp,
} from "lucide-react";
import type {
  ActivityDay,
  CompetencyPoint,
  FrequencyBucket,
  SessionTrendPoint,
} from "../practice/types";

function shortDate(iso: string): string {
  const parts = iso.split("-");
  return parts.length === 3 ? `${parts[2]}/${parts[1]}` : iso;
}

function smoothPath(points: { x: number; y: number }[]): string {
  if (points.length === 0) return "";
  if (points.length === 1) return `M ${points[0].x} ${points[0].y}`;
  let d = `M ${points[0].x.toFixed(1)} ${points[0].y.toFixed(1)}`;
  for (let i = 0; i < points.length - 1; i++) {
    const curr = points[i];
    const next = points[i + 1];
    const mx = ((curr.x + next.x) / 2).toFixed(1);
    d += ` C ${mx} ${curr.y.toFixed(1)}, ${mx} ${next.y.toFixed(1)}, ${next.x.toFixed(1)} ${next.y.toFixed(1)}`;
  }
  return d;
}

function skillTier(score: number, isWeak: boolean): {
  barClass: "good" | "fair" | "mid" | "weak";
  badgeClass: "good" | "fair" | "weak";
  label: string;
} {
  if (isWeak || score < 3.0) {
    return { barClass: "weak", badgeClass: "weak", label: "Cần cải thiện" };
  }
  if (score >= 4.0) {
    return { barClass: "good", badgeClass: "good", label: "Tốt" };
  }
  if (score >= 3.5) {
    return { barClass: "fair", badgeClass: "fair", label: "Khá" };
  }
  return { barClass: "mid", badgeClass: "fair", label: "Khá" };
}

const CORE_ROLE_ORDER: Record<"backend" | "frontend", string[]> = {
  backend: [
    "backend.programming_fundamentals",
    "backend.api_design",
    "backend.database",
    "backend.system_design",
    "backend.communication_collaboration",
    "backend.security_basics",
  ],
  frontend: [
    "frontend.programming_fundamentals",
    "frontend.component_design",
    "frontend.state_management",
    "frontend.performance_optimization",
    "frontend.communication_collaboration",
    "frontend.ui_fundamentals",
  ],
};

export function ScoreTrendChart({
  points,
  competencies,
}: {
  points: SessionTrendPoint[];
  competencies: Record<string, string>;
}) {
  const [selectedComp, setSelectedComp] = useState<string>("all");
  const [hovered, setHovered] = useState<number | null>(null);

  const trackedComps = useMemo(() => {
    const ids = new Set<string>();
    for (const pt of points) {
      for (const id of Object.keys(pt.scores)) ids.add(id);
    }
    return Array.from(ids);
  }, [points]);

  const series = useMemo(() => {
    const items: {
      date: string;
      role: string;
      score: number;
      delta: number | null;
    }[] = [];
    for (const pt of points) {
      const value =
        selectedComp === "all" ? pt.average_score : pt.scores[selectedComp];
      if (value === undefined || value === null) continue;
      const prev = items[items.length - 1];
      items.push({
        date: pt.date,
        role: pt.role,
        score: value,
        delta: prev ? Number((value - prev.score).toFixed(2)) : null,
      });
    }
    return items;
  }, [points, selectedComp]);

  const width = 620;
  const height = 236;
  const pad = { top: 34, right: 26, bottom: 32, left: 34 };
  const plotW = width - pad.left - pad.right;
  const plotH = height - pad.top - pad.bottom;

  const isColdStart = series.length < 2;

  const coords = series.map((item, idx) => {
    const x =
      series.length === 1
        ? pad.left + plotW * 0.16
        : pad.left + (idx / (series.length - 1)) * plotW;
    const y = pad.top + ((5 - Math.min(5, Math.max(0, item.score))) / 5) * plotH;
    return { ...item, x, y };
  });

  // Illustrative projected dashed line for cold-start (< 2 graded sessions).
  const ghostCoords = useMemo(() => {
    const startScore = series.length === 1 ? series[0].score : 2.3;
    const targets = [
      startScore,
      Math.min(4.8, startScore + 0.7),
      Math.min(4.9, startScore + 1.3),
      Math.min(5.0, startScore + 1.8),
    ];
    return targets.map((val, idx) => ({
      x: pad.left + plotW * (0.16 + idx * 0.26),
      y: pad.top + ((5 - val) / 5) * plotH,
    }));
  }, [series, pad.left, pad.top, plotW, plotH]);

  const ghostPath = smoothPath(ghostCoords);
  const linePath = smoothPath(coords);
  const areaPath =
    coords.length >= 2
      ? `${linePath} L ${coords[coords.length - 1].x.toFixed(1)} ${(pad.top + plotH).toFixed(1)} L ${coords[0].x.toFixed(1)} ${(pad.top + plotH).toFixed(1)} Z`
      : "";

  const activePoint =
    hovered !== null && coords[hovered]
      ? coords[hovered]
      : (coords[coords.length - 1] ?? null);

  const tooltipX = activePoint
    ? Math.max(pad.left + 64, Math.min(width - pad.right - 64, activePoint.x))
    : pad.left + 64;
  const tooltipY = activePoint ? Math.max(18, activePoint.y - 24) : 24;

  return (
    <section className="cand-bento-pane">
      <div className="cand-section-head">
        <div className="cand-section-title">
          <span className="cand-section-icon" aria-hidden>
            <TrendingUp size={16} />
          </span>
          <div>
            <h2>Tổng quan hiệu suất</h2>
            <p className="muted text-xs">Xu hướng điểm qua các phiên</p>
          </div>
        </div>

        {activePoint && !isColdStart && (
          <div className="cand-live-pill">
            <span>{shortDate(activePoint.date)}</span>
            <strong>{activePoint.score.toFixed(1)} / 5</strong>
            {activePoint.delta !== null && (
              <em
                className={
                  activePoint.delta >= 0 ? "cand-delta up" : "cand-delta down"
                }
              >
                {activePoint.delta >= 0 ? "+" : ""}
                {activePoint.delta.toFixed(1)}
              </em>
            )}
          </div>
        )}
      </div>

      {trackedComps.length > 0 && !isColdStart && (
        <div
          className="cand-seg-group"
          role="tablist"
          aria-label="Lọc biểu đồ điểm theo năng lực"
        >
          <button
            type="button"
            role="tab"
            aria-selected={selectedComp === "all"}
            className={
              selectedComp === "all" ? "cand-pill-btn active" : "cand-pill-btn"
            }
            onClick={() => {
              setSelectedComp("all");
              setHovered(null);
            }}
          >
            Điểm trung bình
          </button>
          {trackedComps.slice(0, 4).map((id) => (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={selectedComp === id}
              className={
                selectedComp === id ? "cand-pill-btn active" : "cand-pill-btn"
              }
              onClick={() => {
                setSelectedComp(id);
                setHovered(null);
              }}
            >
              {competencies[id] ?? id.split(".").pop()?.replaceAll("_", " ")}
            </button>
          ))}
        </div>
      )}

      <div className="cand-svg-wrap relative">
        <svg
          viewBox={`0 0 ${width} ${height}`}
          className="cand-svg"
          role="img"
          aria-label="Biểu đồ đường thể hiện điểm số qua các phiên luyện tập"
        >
          <defs>
            <linearGradient id="scoreAreaGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#6c63f6" stopOpacity="0.22" />
              <stop offset="100%" stopColor="#6c63f6" stopOpacity="0.01" />
            </linearGradient>
            <linearGradient id="scoreLineGrad" x1="0" y1="0" x2="1" y2="0">
              <stop offset="0%" stopColor="#5b5ce6" />
              <stop offset="100%" stopColor="#818cf8" />
            </linearGradient>
            <filter id="pillShadow" x="-20%" y="-30%" width="140%" height="180%">
              <feDropShadow
                dx="0"
                dy="4"
                stdDeviation="5"
                floodColor="#4f46e5"
                floodOpacity="0.16"
              />
            </filter>
          </defs>

          {[0, 1, 2, 3, 4, 5].map((tick) => {
            const y = pad.top + ((5 - tick) / 5) * plotH;
            return (
              <g key={tick}>
                <line
                  x1={pad.left}
                  y1={y}
                  x2={width - pad.right}
                  y2={y}
                  stroke={tick === 4 ? "#dcd9fd" : "#f0f1fa"}
                  strokeDasharray={tick === 4 ? "4 4" : undefined}
                  strokeWidth="1"
                />
                <text
                  x={pad.left - 10}
                  y={y + 4}
                  textAnchor="end"
                  fontSize="11"
                  fill="#949bb8"
                >
                  {tick}
                </text>
              </g>
            );
          })}

          {isColdStart ? (
            <>
              <path
                d={ghostPath}
                fill="none"
                stroke="#a5b4fc"
                strokeOpacity="0.6"
                strokeWidth="2.5"
                strokeDasharray="6 6"
                strokeLinecap="round"
              />
              {ghostCoords.slice(1).map((pt, idx) => (
                <circle
                  key={idx}
                  cx={pt.x}
                  cy={pt.y}
                  r="4"
                  fill="#fafaff"
                  stroke="#c7cbf0"
                  strokeWidth="2"
                />
              ))}
              {coords[0] && (
                <g>
                  <circle
                    cx={coords[0].x}
                    cy={coords[0].y}
                    r="11"
                    fill="#6c63f6"
                    fillOpacity="0.16"
                  />
                  <circle
                    cx={coords[0].x}
                    cy={coords[0].y}
                    r="5.5"
                    fill={coords[0].score >= 4 ? "#10b981" : "#6c63f6"}
                    stroke="white"
                    strokeWidth="2.2"
                  />
                  <text
                    x={coords[0].x}
                    y={height - 8}
                    textAnchor="middle"
                    fontSize="11"
                    fontWeight="650"
                    fill="#343b5c"
                  >
                    {shortDate(coords[0].date)}
                  </text>
                </g>
              )}
              <text
                x={ghostCoords[1].x}
                y={height - 8}
                textAnchor="middle"
                fontSize="11"
                fill="#949bb8"
              >
                Phiên 2
              </text>
              <text
                x={ghostCoords[2].x}
                y={height - 8}
                textAnchor="middle"
                fontSize="11"
                fill="#949bb8"
              >
                Phiên 3
              </text>
            </>
          ) : (
            <>
              {areaPath && (
                <path
                  d={areaPath}
                  fill="url(#scoreAreaGrad)"
                  className="cand-area-fade"
                />
              )}

              <path
                key={selectedComp}
                d={linePath}
                fill="none"
                stroke="url(#scoreLineGrad)"
                strokeWidth="3"
                strokeLinecap="round"
                strokeLinejoin="round"
                className="cand-line-draw"
              />

              {activePoint && (
                <>
                  <line
                    x1={activePoint.x}
                    y1={activePoint.y}
                    x2={activePoint.x}
                    y2={pad.top + plotH}
                    stroke="#6c63f6"
                    strokeOpacity="0.28"
                    strokeDasharray="3 3"
                  />
                  <g
                    transform={`translate(${tooltipX.toFixed(1)}, ${tooltipY.toFixed(1)})`}
                    filter="url(#pillShadow)"
                  >
                    <rect
                      x="-54"
                      y="-14"
                      width="108"
                      height="26"
                      rx="13"
                      fill="#ffffff"
                      stroke="#e5e7fa"
                      strokeWidth="1"
                    />
                    <circle cx="-39" cy="-1" r="4" fill="#6366f1" />
                    <text
                      x="-29"
                      y="3"
                      fontSize="11.5"
                      fontWeight="650"
                      fill="#1e243d"
                    >
                      Điểm: {activePoint.score.toFixed(1)}
                    </text>
                  </g>
                </>
              )}

              {coords.map((pt, idx) => {
                const isFocus =
                  hovered === idx ||
                  (hovered === null && idx === coords.length - 1);
                return (
                  <g
                    key={`${pt.date}-${idx}`}
                    className="cand-node"
                    onMouseEnter={() => setHovered(idx)}
                    onMouseLeave={() => setHovered(null)}
                  >
                    <circle
                      cx={pt.x}
                      cy={pt.y}
                      r={isFocus ? 10 : 7}
                      fill="#6366f1"
                      fillOpacity={isFocus ? 0.16 : 0}
                    />
                    <circle
                      cx={pt.x}
                      cy={pt.y}
                      r={isFocus ? 5.2 : 4.2}
                      fill="#6366f1"
                      stroke="white"
                      strokeWidth="2.2"
                    />
                    <text
                      x={pt.x}
                      y={height - 8}
                      textAnchor="middle"
                      fontSize="11"
                      fill={isFocus ? "#1e243d" : "#7c84a3"}
                      fontWeight={isFocus ? 700 : 500}
                    >
                      {shortDate(pt.date)}
                    </text>
                  </g>
                );
              })}
            </>
          )}
        </svg>

        {isColdStart && (
          <div className="cand-cold-overlay">
            <div className="cand-cold-pill">
              <span>
                {series.length === 1
                  ? "Hoàn thành thêm 1 phiên nữa để mở khóa biểu đồ xu hướng"
                  : "Hoàn thành 2 phiên được chấm để theo dõi xu hướng tiến bộ"}
              </span>
              <Link href="/practice" className="cand-cold-link">
                Luyện ngay <ArrowRight size={13} />
              </Link>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}

export function CompetencyRadarChart({
  items,
  targetRole,
  competencies,
}: {
  items: CompetencyPoint[];
  targetRole: "backend" | "frontend";
  competencies: Record<string, string>;
}) {
  const [view, setView] = useState<"bars" | "radar">("bars");
  const [activeIdx, setActiveIdx] = useState<number | null>(null);
  const topItems = items.slice(0, 6);
  const focused =
    activeIdx !== null ? topItems[activeIdx] : (topItems[0] ?? null);

  // Cold-start (< 3 graded competencies): render a complete 5-competency role roadmap.
  if (topItems.length < 3) {
    const byId = new Map(items.map((item) => [item.competency_id, item]));
    const preferred = CORE_ROLE_ORDER[targetRole];
    const allRoleIds = Object.keys(competencies).filter((id) =>
      id.startsWith(targetRole + "."),
    );
    const orderedIds = Array.from(
      new Set([
        ...items.map((i) => i.competency_id),
        ...preferred.filter((id) => competencies[id]),
        ...allRoleIds,
      ]),
    ).slice(0, 5);

    const roadmap = orderedIds.map((id) => {
      const evaluated = byId.get(id);
      return {
        id,
        name:
          evaluated?.name ??
          competencies[id] ??
          id.split(".").pop()?.replaceAll("_", " ") ??
          id,
        evaluated,
      };
    });

    return (
      <section className="cand-bento-pane">
        <div className="cand-section-head">
          <div className="cand-section-title">
            <span className="cand-section-icon" aria-hidden>
              <BarChart3 size={16} />
            </span>
            <div>
              <h2>Tiến độ học tập theo kỹ năng</h2>
              <p className="muted text-xs">
                Lộ trình năng lực{" "}
                {targetRole === "backend" ? "Backend" : "Frontend"}
              </p>
            </div>
          </div>
          <span className="cand-live-pill">
            <strong>{items.length}</strong>/<span>{roadmap.length} đã đánh giá</span>
          </span>
        </div>

        <div className="cand-skill-list">
          {roadmap.map(({ id, name, evaluated }) => {
            const tier = evaluated
              ? skillTier(evaluated.latest_score, evaluated.is_weak)
              : null;
            return (
              <div key={id} className="cand-skill-row">
                <span className="cand-skill-name" title={name}>
                  {name}
                </span>
                <div className="cand-skill-track">
                  <div
                    className={`cand-skill-fill ${tier ? tier.barClass : "untested"}`}
                    style={{
                      width: evaluated
                        ? `${Math.max(12, Math.round((evaluated.latest_score / 5) * 100))}%`
                        : "100%",
                    }}
                  />
                </div>
                <div className="cand-skill-meta">
                  {evaluated && tier ? (
                    <>
                      <span className="cand-skill-score">
                        {evaluated.latest_score.toFixed(1)}/5
                      </span>
                      <span className={`cand-skill-badge ${tier.badgeClass}`}>
                        {tier.label}
                      </span>
                    </>
                  ) : (
                    <>
                      <span className="cand-untested-label">Chưa đánh giá</span>
                      <Link
                        href={`/practice?competency=${encodeURIComponent(id)}`}
                        className="cand-mini-practice"
                      >
                        Luyện
                      </Link>
                    </>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </section>
    );
  }

  const viewW = 400;
  const viewH = 248;
  const cx = viewW / 2;
  const cy = viewH / 2;
  const radius = 74;
  const count = topItems.length;

  const pointAt = (index: number, scale: number) => {
    const angle = (Math.PI * 2 * index) / count - Math.PI / 2;
    return {
      x: cx + Math.cos(angle) * radius * scale,
      y: cy + Math.sin(angle) * radius * scale,
    };
  };

  const dataPolygon = topItems
    .map((item, idx) => {
      const p = pointAt(idx, Math.max(0.08, Math.min(1, item.latest_score / 5)));
      return `${p.x.toFixed(1)},${p.y.toFixed(1)}`;
    })
    .join(" ");

  return (
    <section className="cand-bento-pane">
      <div className="cand-section-head">
        <div className="cand-section-title">
          <span className="cand-section-icon" aria-hidden>
            <BarChart3 size={16} />
          </span>
          <div>
            <h2>Tiến độ học tập theo kỹ năng</h2>
            <p className="muted text-xs">
              Đánh giá năng lực{" "}
              {targetRole === "backend" ? "Backend" : "Frontend"}
            </p>
          </div>
        </div>

        <div className="cand-seg-group" role="group" aria-label="Chế độ xem kỹ năng">
          <button
            type="button"
            className={view === "bars" ? "cand-pill-btn active" : "cand-pill-btn"}
            onClick={() => setView("bars")}
          >
            Thanh tiến độ
          </button>
          <button
            type="button"
            className={view === "radar" ? "cand-pill-btn active" : "cand-pill-btn"}
            onClick={() => setView("radar")}
          >
            Radar năng lực
          </button>
        </div>
      </div>

      {view === "bars" ? (
        <div className="cand-skill-list">
          {topItems.map((item) => {
            const tier = skillTier(item.latest_score, item.is_weak);
            const pct = Math.max(
              10,
              Math.min(100, Math.round((item.latest_score / 5) * 100)),
            );
            return (
              <div key={item.competency_id} className="cand-skill-row">
                <span className="cand-skill-name" title={item.name}>
                  {item.name}
                </span>
                <div className="cand-skill-track">
                  <div
                    className={`cand-skill-fill ${tier.barClass}`}
                    style={{ width: `${pct}%` }}
                  />
                </div>
                <div className="cand-skill-meta">
                  <span className="cand-skill-score">
                    {item.latest_score.toFixed(1)}/5
                  </span>
                  <span className={`cand-skill-badge ${tier.badgeClass}`}>
                    {tier.label}
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      ) : (
        <div className="cand-radar-layout">
          <svg
            viewBox={`0 0 ${viewW} ${viewH}`}
            className="cand-radar-svg"
            role="img"
            aria-label="Biểu đồ radar so sánh điểm các năng lực"
          >
            <defs>
              <linearGradient id="radarFill" x1="0" y1="0" x2="1" y2="1">
                <stop offset="0%" stopColor="#818cf8" stopOpacity="0.34" />
                <stop offset="100%" stopColor="#5b5ce6" stopOpacity="0.14" />
              </linearGradient>
            </defs>

            {[0.2, 0.4, 0.6, 0.8, 1].map((ring) => (
              <polygon
                key={ring}
                points={topItems
                  .map((_, idx) => {
                    const p = pointAt(idx, ring);
                    return `${p.x.toFixed(1)},${p.y.toFixed(1)}`;
                  })
                  .join(" ")}
                fill="none"
                stroke={ring === 0.8 ? "#c7c5fa" : "#eceef9"}
                strokeDasharray={ring === 0.8 ? "3 3" : undefined}
                strokeWidth="1"
              />
            ))}

            {topItems.map((_, idx) => {
              const outer = pointAt(idx, 1);
              return (
                <line
                  key={idx}
                  x1={cx}
                  y1={cy}
                  x2={outer.x}
                  y2={outer.y}
                  stroke="#eceef9"
                  strokeWidth="1"
                />
              );
            })}

            <polygon
              points={dataPolygon}
              fill="url(#radarFill)"
              stroke="#5b5ce6"
              strokeWidth="2.3"
              className="cand-radar-poly"
            />

            {topItems.map((item, idx) => {
              const p = pointAt(idx, Math.max(0.08, item.latest_score / 5));
              const labelPos = pointAt(idx, 1.24);
              const active = activeIdx === idx;
              const anchor =
                labelPos.x < cx - 24
                  ? "end"
                  : labelPos.x > cx + 24
                    ? "start"
                    : "middle";
              return (
                <g
                  key={item.competency_id}
                  className="cand-node"
                  onMouseEnter={() => setActiveIdx(idx)}
                  onMouseLeave={() => setActiveIdx(null)}
                >
                  <circle
                    cx={p.x}
                    cy={p.y}
                    r={active ? 6.5 : 4.5}
                    fill={item.is_weak ? "#f59e0b" : "#5b5ce6"}
                    stroke="white"
                    strokeWidth="2"
                  />
                  <text
                    x={labelPos.x}
                    y={labelPos.y + 3}
                    textAnchor={anchor}
                    fontSize="10.5"
                    fontWeight={active ? 700 : 600}
                    fill={item.is_weak ? "#b4620a" : "#323959"}
                  >
                    {item.name.length > 15
                      ? item.name.slice(0, 14) + "…"
                      : item.name}
                  </text>
                </g>
              );
            })}
          </svg>

          {focused && (
            <div className="cand-radar-detail">
              <div className="flex items-center justify-between gap-2">
                <strong className="text-sm">{focused.name}</strong>
                {focused.is_weak ? (
                  <span className="setup-gap-tag">Cần cải thiện</span>
                ) : (
                  <span className="pill">Vững</span>
                )}
              </div>
              <p className="muted text-xs mt-1">
                Điểm gần nhất:{" "}
                <strong>{focused.latest_score.toFixed(1)}/5</strong>
                {focused.previous_score !== null &&
                  ` · Trước đó: ${focused.previous_score.toFixed(1)}/5`}
                {` · ${focused.sessions_count} phiên`}
              </p>
            </div>
          )}
        </div>
      )}
    </section>
  );
}

export function FrequencyPanel({
  weekly,
  activityDays,
  streakDays,
}: {
  weekly: FrequencyBucket[];
  activityDays: ActivityDay[];
  streakDays: number;
}) {
  const [activeDay, setActiveDay] = useState<ActivityDay | null>(null);
  const maxWeek = Math.max(1, ...weekly.map((b) => b.count));

  return (
    <section className="cand-card">
      <div className="cand-card-head">
        <div>
          <span className="cand-eyebrow">
            <BarChart3 size={13} aria-hidden />
            Tần suất luyện tập
          </span>
          <h2>Nhịp độ 8 tuần & 35 ngày gần nhất</h2>
        </div>
        <span className="cand-streak-pill">
          <Flame size={14} aria-hidden />
          {streakDays} ngày liên tiếp
        </span>
      </div>

      <div
        className="cand-freq-bars"
        role="img"
        aria-label="Biểu đồ cột tần suất số phiên luyện tập theo tuần"
      >
        {weekly.map((bucket, idx) => {
          const pct = Math.max(8, Math.round((bucket.count / maxWeek) * 100));
          const latest = idx === weekly.length - 1;
          return (
            <div key={bucket.label} className="cand-freq-col">
              <span className="cand-freq-val">
                {bucket.count > 0 ? bucket.count : ""}
              </span>
              <div className="cand-freq-track">
                <div
                  className={
                    latest
                      ? "cand-freq-bar latest"
                      : bucket.count > 0
                        ? "cand-freq-bar active"
                        : "cand-freq-bar empty"
                  }
                  style={{
                    height: bucket.count > 0 ? `${pct}%` : "8%",
                    animationDelay: `${idx * 45}ms`,
                  }}
                />
              </div>
              <span className="cand-freq-label">{bucket.label}</span>
            </div>
          );
        })}
      </div>

      <div className="cand-heat-section">
        <div className="flex items-center justify-between gap-2 mb-2.5">
          <span className="text-xs font-semibold text-slate-600 flex items-center gap-1.5">
            <Activity size={13} className="text-indigo-600" aria-hidden />
            Hoạt động 35 ngày gần nhất
          </span>
          <span className="text-xs text-slate-500 tabular-nums">
            {activeDay
              ? `${shortDate(activeDay.date)}: ${activeDay.count} phiên`
              : "Di chuột lên ô để xem chi tiết"}
          </span>
        </div>
        <div className="cand-heatmap" aria-label="Bản đồ nhiệt tần suất 35 ngày">
          {activityDays.map((day) => {
            const level =
              day.count === 0
                ? 0
                : day.count === 1
                  ? 1
                  : day.count === 2
                    ? 2
                    : 3;
            return (
              <button
                key={day.date}
                type="button"
                className={`cand-heat-cell lv${level}`}
                title={`${day.date}: ${day.count} phiên`}
                aria-label={`${day.date}: ${day.count} phiên`}
                onMouseEnter={() => setActiveDay(day)}
                onFocus={() => setActiveDay(day)}
                onMouseLeave={() => setActiveDay(null)}
              />
            );
          })}
        </div>
      </div>
    </section>
  );
}
