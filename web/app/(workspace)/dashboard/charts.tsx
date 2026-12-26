"use client";
import { useMemo, useState } from "react";
import { Activity, BarChart3, Flame, Radar, TrendingUp } from "lucide-react";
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
  const height = 240;
  const pad = { top: 20, right: 24, bottom: 36, left: 36 };
  const plotW = width - pad.left - pad.right;
  const plotH = height - pad.top - pad.bottom;

  const coords = series.map((item, idx) => {
    const x =
      series.length === 1
        ? pad.left + plotW / 2
        : pad.left + (idx / (series.length - 1)) * plotW;
    const y = pad.top + ((5 - Math.min(5, Math.max(0, item.score))) / 5) * plotH;
    return { ...item, x, y };
  });

  const linePath = smoothPath(coords);
  const areaPath =
    coords.length >= 2
      ? `${linePath} L ${coords[coords.length - 1].x.toFixed(1)} ${(pad.top + plotH).toFixed(1)} L ${coords[0].x.toFixed(1)} ${(pad.top + plotH).toFixed(1)} Z`
      : "";

  const activePoint =
    hovered !== null && coords[hovered]
      ? coords[hovered]
      : coords[coords.length - 1] ?? null;

  return (
    <section className="cand-card cand-chart-card">
      <div className="cand-card-head">
        <div>
          <span className="cand-eyebrow">
            <TrendingUp size={13} aria-hidden />
            Tiến bộ theo thời gian
          </span>
          <h2>Xu hướng điểm qua các phiên</h2>
        </div>
        {activePoint && (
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

      {trackedComps.length > 0 && (
        <div
          className="cand-filter-pills"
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
          {trackedComps.slice(0, 6).map((id) => (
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

      {coords.length === 0 ? (
        <div className="cand-chart-empty">
          <p>
            Hoàn tất và chấm điểm phiên phỏng vấn đầu tiên để mở khóa biểu đồ
            xu hướng điểm động theo từng năng lực.
          </p>
        </div>
      ) : (
        <div className="cand-svg-wrap">
          <svg
            viewBox={`0 0 ${width} ${height}`}
            className="cand-svg"
            role="img"
            aria-label="Biểu đồ đường thể hiện điểm số qua các phiên luyện tập"
          >
            <defs>
              <linearGradient id="scoreAreaGrad" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#129d84" stopOpacity="0.32" />
                <stop offset="100%" stopColor="#129d84" stopOpacity="0.01" />
              </linearGradient>
              <linearGradient id="scoreLineGrad" x1="0" y1="0" x2="1" y2="0">
                <stop offset="0%" stopColor="#087665" />
                <stop offset="100%" stopColor="#22c19c" />
              </linearGradient>
            </defs>

            {[1, 2, 3, 4, 5].map((tick) => {
              const y = pad.top + ((5 - tick) / 5) * plotH;
              return (
                <g key={tick}>
                  <line
                    x1={pad.left}
                    y1={y}
                    x2={width - pad.right}
                    y2={y}
                    stroke={tick === 4 ? "#bce6d9" : "#e6eff2"}
                    strokeDasharray={tick === 4 ? "4 4" : undefined}
                    strokeWidth="1"
                  />
                  <text
                    x={pad.left - 10}
                    y={y + 4}
                    textAnchor="end"
                    fontSize="11"
                    fill="#748a98"
                  >
                    {tick}
                  </text>
                </g>
              );
            })}

            {areaPath && (
              <path
                d={areaPath}
                fill="url(#scoreAreaGrad)"
                className="cand-area-fade"
              />
            )}

            {coords.length >= 2 && (
              <path
                key={selectedComp}
                d={linePath}
                fill="none"
                stroke="url(#scoreLineGrad)"
                strokeWidth="3.2"
                strokeLinecap="round"
                strokeLinejoin="round"
                className="cand-line-draw"
              />
            )}

            {activePoint && (
              <line
                x1={activePoint.x}
                y1={pad.top}
                x2={activePoint.x}
                y2={pad.top + plotH}
                stroke="#0f8d77"
                strokeOpacity="0.32"
                strokeDasharray="3 3"
              />
            )}

            {coords.map((pt, idx) => {
              const isFocus =
                hovered === idx || (hovered === null && idx === coords.length - 1);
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
                    r={isFocus ? 11 : 8}
                    fill="#129d84"
                    fillOpacity={isFocus ? 0.18 : 0}
                  />
                  <circle
                    cx={pt.x}
                    cy={pt.y}
                    r={isFocus ? 5.5 : 4.2}
                    fill={pt.score >= 4 ? "#0b8772" : "#e59624"}
                    stroke="white"
                    strokeWidth="2.2"
                  />
                  <text
                    x={pt.x}
                    y={height - 10}
                    textAnchor="middle"
                    fontSize="11"
                    fill={isFocus ? "#0e2b33" : "#708594"}
                    fontWeight={isFocus ? 700 : 500}
                  >
                    {shortDate(pt.date)}
                  </text>
                </g>
              );
            })}
          </svg>
        </div>
      )}
    </section>
  );
}

export function CompetencyRadarChart({
  items,
}: {
  items: CompetencyPoint[];
}) {
  const [activeIdx, setActiveIdx] = useState<number | null>(null);
  const topItems = items.slice(0, 6);
  const focused = activeIdx !== null ? topItems[activeIdx] : topItems[0] ?? null;

  if (topItems.length === 0) {
    return (
      <section className="cand-card">
        <div className="cand-card-head">
          <div>
            <span className="cand-eyebrow">
              <Radar size={13} aria-hidden />
              Hồ sơ năng lực
            </span>
            <h2>Bản đồ điểm theo năng lực</h2>
          </div>
        </div>
        <div className="cand-chart-empty">
          <p>
            Chưa có dữ liệu điểm năng lực trong bộ nhớ. Sau phiên chấm đầu tiên,
            biểu đồ radar sẽ hiển thị điểm mạnh và năng lực cần ưu tiên.
          </p>
        </div>
      </section>
    );
  }

  // Use clean ranked animated bars when fewer than 3 competencies exist.
  if (topItems.length < 3) {
    return (
      <section className="cand-card">
        <div className="cand-card-head">
          <div>
            <span className="cand-eyebrow">
              <Radar size={13} aria-hidden />
              Hồ sơ năng lực
            </span>
            <h2>Điểm năng lực hiện tại</h2>
          </div>
        </div>
        <div className="cand-skill-bars">
          {topItems.map((item) => (
            <div key={item.competency_id} className="cand-skill-row">
              <div className="flex items-center justify-between gap-2">
                <span className="font-medium text-sm">{item.name}</span>
                <span className="flex items-center gap-2">
                  {item.is_weak && (
                    <span className="setup-gap-tag">Ưu tiên ôn</span>
                  )}
                  <strong className="tabular-nums text-teal-800">
                    {item.latest_score.toFixed(1)}/5
                  </strong>
                </span>
              </div>
              <div className="cand-bar-track">
                <div
                  className={
                    item.is_weak ? "cand-bar-fill weak" : "cand-bar-fill strong"
                  }
                  style={{ width: `${Math.round((item.latest_score / 5) * 100)}%` }}
                />
              </div>
            </div>
          ))}
        </div>
      </section>
    );
  }

  const viewW = 400;
  const viewH = 276;
  const cx = viewW / 2;
  const cy = viewH / 2;
  const radius = 78;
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
    <section className="cand-card">
      <div className="cand-card-head">
        <div>
          <span className="cand-eyebrow">
            <Radar size={13} aria-hidden />
            Hồ sơ năng lực
          </span>
          <h2>Radar năng lực</h2>
        </div>
        {focused && (
          <span className="cand-live-pill">
            <strong>{focused.latest_score.toFixed(1)} / 5</strong>
          </span>
        )}
      </div>

      <div className="cand-radar-layout">
        <svg
          viewBox={`0 0 ${viewW} ${viewH}`}
          className="cand-radar-svg"
          role="img"
          aria-label="Biểu đồ radar so sánh điểm các năng lực"
        >
          <defs>
            <linearGradient id="radarFill" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stopColor="#14a88e" stopOpacity="0.38" />
              <stop offset="100%" stopColor="#087665" stopOpacity="0.16" />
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
              stroke={ring === 0.8 ? "#bce5d8" : "#e4eef1"}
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
                stroke="#e7f0f2"
                strokeWidth="1"
              />
            );
          })}

          <polygon
            points={dataPolygon}
            fill="url(#radarFill)"
            stroke="#0a8672"
            strokeWidth="2.4"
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
                  fill={item.is_weak ? "#e59624" : "#087665"}
                  stroke="white"
                  strokeWidth="2"
                />
                <text
                  x={labelPos.x}
                  y={labelPos.y + 3}
                  textAnchor={anchor}
                  fontSize="10.5"
                  fontWeight={active ? 700 : 600}
                  fill={item.is_weak ? "#9a5b0c" : "#35505e"}
                >
                  {item.name.length > 15 ? item.name.slice(0, 14) + "…" : item.name}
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
                <span className="setup-gap-tag">Năng lực yếu</span>
              ) : (
                <span className="pill">Vững</span>
              )}
            </div>
            <p className="muted text-xs mt-1">
              Điểm gần nhất: <strong>{focused.latest_score.toFixed(1)}/5</strong>
              {focused.previous_score !== null &&
                ` · Trước đó: ${focused.previous_score.toFixed(1)}/5`}
              {` · ${focused.sessions_count} phiên`}
            </p>
          </div>
        )}
      </div>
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
            <Activity size={13} className="text-teal-700" aria-hidden />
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
