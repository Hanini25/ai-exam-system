/**
 * Chart theme for the whole app (light + dark).
 *
 * Colour rules (palette checked with the data-viz validator for both themes):
 *  - colour carries a meaning: difficulty (easy / medium / hard), lower- vs higher-order thinking, role, status
 *  - status colours are used ONLY for real states (approved, under review, rejected, met target) and always come
 *    with an icon or a text label, never colour alone
 *  - bars get a soft gradient and a 6px rounded end, lines a gradient wash; charts animate in once
 *  - every chart keeps its hover tooltip and a "Table" view, so no value depends on colour or hover alone
 */
import { useEffect, useState } from "react";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, LabelList, Pie, PieChart, ReferenceLine, ResponsiveContainer,
  Tooltip, XAxis, YAxis } from "recharts";
import Icon from "./Icon";

const TOKENS = ["viz-1", "viz-ramp-0", "viz-ramp-1", "viz-ramp-2", "viz-ramp-3", "viz-grid", "viz-axis", "viz-ink",
  "viz-ink-2", "viz-surface", "viz-hover", "viz-neutral", "viz-good", "viz-warning", "viz-critical", "viz-ref",
  "viz-cat-1", "viz-cat-2", "viz-cat-3", "viz-cat-4", "viz-easy", "viz-medium", "viz-hard", "viz-lower", "viz-higher"];

function readTokens() {
  const cs = getComputedStyle(document.documentElement);
  return Object.fromEntries(TOKENS.map((k) => [k.replace(/-(\w)/g, (_, c) => c.toUpperCase()), cs.getPropertyValue(`--${k}`).trim()]));
}

/** Current chart colours; updates when the user switches light / dark mode. */
export function useVizTheme() {
  const [t, setT] = useState(readTokens);
  useEffect(() => {
    const obs = new MutationObserver(() => setT(readTokens()));
    obs.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    return () => obs.disconnect();
  }, []);
  return t;
}

/** Animate once on load, unless the user asked the system for reduced motion. */
const ANIMATE = typeof window === "undefined" || !window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
const anim = { isAnimationActive: ANIMATE, animationDuration: 750, animationEasing: "ease-out" };

/** Categorical colours in a fixed order (never cycled). */
export const catColors = (t) => [t.vizCat1, t.vizCat2, t.vizCat3, t.vizCat4];
export const DIFF_COLOR = (t) => ({ Easy: t.vizEasy, Medium: t.vizMedium, Hard: t.vizHard });
export const BLOOM_ORDER = ["Remember", "Understand", "Apply", "Analyze", "Evaluate", "Create"];
export const DIFF_ORDER = ["Easy", "Medium", "Hard"];
export const bloomColor = (t, level) => (BLOOM_ORDER.indexOf(level) >= 3 ? t.vizHigher : t.vizLower);

const fmt = (v, unit = "") => (v == null || Number.isNaN(v) ? "–" : `${Number.isInteger(v) ? v : Number(v).toFixed(1)}${unit}`);
const gid = (dir, c) => `g${dir}-${String(c).replace(/[^a-z0-9]/gi, "")}`;

/** One gradient per colour: full colour at the data end, softer at the baseline. */
function Grads({ colors, dir }) {
  const uniq = [...new Set(colors.filter(Boolean))];
  return (
    <defs>
      {uniq.map((c) => (dir === "v" ? (
        <linearGradient key={c} id={gid("v", c)} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={c} stopOpacity={1} />
          <stop offset="100%" stopColor={c} stopOpacity={0.62} />
        </linearGradient>
      ) : dir === "h" ? (
        <linearGradient key={c} id={gid("h", c)} x1="0" y1="0" x2="1" y2="0">
          <stop offset="0%" stopColor={c} stopOpacity={0.62} />
          <stop offset="100%" stopColor={c} stopOpacity={1} />
        </linearGradient>
      ) : (
        <linearGradient key={c} id={gid("a", c)} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={c} stopOpacity={0.32} />
          <stop offset="100%" stopColor={c} stopOpacity={0.02} />
        </linearGradient>
      )))}
    </defs>
  );
}

/** Card with an icon, a title, optional note, and a Chart / Table switch (the table shows every value). */
export function ChartCard({ title, sub, table, height = 240, children, actions, empty, icon = "chart", tone = "blue", footer }) {
  const [asTable, setAsTable] = useState(false);
  return (
    <div className={`card chart-card tone-${tone}`}>
      <div className="card-head">
        <div className="chart-title">
          <span className="chart-icon"><Icon n={icon} weight="duotone" /></span>
          <div>
            <h3>{title}</h3>
            {sub && <div className="chart-sub">{sub}</div>}
          </div>
        </div>
        <div className="row">
          {actions}
          {table && !empty && (
            <div className="seg" role="group" aria-label="View">
              <button className={!asTable ? "on" : ""} onClick={() => setAsTable(false)}>Chart</button>
              <button className={asTable ? "on" : ""} onClick={() => setAsTable(true)}>Table</button>
            </div>
          )}
        </div>
      </div>
      {empty ? <div className="empty">{empty}</div> : asTable && table ? (
        <div className="table-wrap chart-table" style={{ maxHeight: height + 40 }}>
          <table className="table">
            <thead><tr>{table.columns.map((c) => <th key={c}>{c}</th>)}</tr></thead>
            <tbody>{table.rows.map((r, i) => <tr key={i}>{r.map((v, j) => <td key={j} className={j ? "num" : ""}>{v}</td>)}</tr>)}</tbody>
          </table>
        </div>
      ) : (
        <>
          <div className="chart-body" style={{ height }}>{children}</div>
          {footer}
        </>
      )}
    </div>
  );
}

/** Small legend: coloured key beside text in text colours. */
export function Legend({ items }) {
  return (
    <div className="viz-legend">
      {items.map((i) => <span key={i.label}><i style={{ background: i.color }} />{i.label}</span>)}
    </div>
  );
}

function VizTooltip({ active, payload, label, unit = "", nameOf, labelOf }) {
  if (!active || !payload?.length) return null;
  const p = payload[0];
  return (
    <div className="viz-tip">
      <div className="viz-tip-title">{labelOf ? labelOf(p.payload) : (label ?? p.payload?.__label ?? p.name)}</div>
      {payload.map((x) => (
        <div key={x.dataKey + x.name} className="viz-tip-row">
          <i style={{ background: x.payload?.__color || x.color || x.fill }} />
          <span>{nameOf ? nameOf(x) : x.name}</span>
          <b>{fmt(x.value, unit)}</b>
        </div>
      ))}
    </div>
  );
}

function axisProps(t) {
  return {
    x: { tickLine: false, axisLine: { stroke: t.vizAxis }, tick: { fill: t.vizInk2, fontSize: 12 }, tickMargin: 8 },
    y: { tickLine: false, axisLine: false, tick: { fill: t.vizInk2, fontSize: 12 }, width: 40, tickMargin: 4 },
  };
}

/** Name and number of a target line, printed in the right margin so bars never cover it. */
function RefLabel({ viewBox, text, value, color }) {
  if (!viewBox) return null;
  const x = viewBox.x + viewBox.width + 6;
  return (
    <text x={x} y={viewBox.y} fill={color} fontSize={11}>
      <tspan x={x} dy="-0.15em">{text}</tspan>
      <tspan x={x} dy="1.15em" fontWeight={600}>{value}</tspan>
    </text>
  );
}
const refMargin = (refs) => (refs.length ? 56 : 8);

function refLine(t, r) {
  return (
    <ReferenceLine key={r.label} y={r.value} stroke={t.vizRef} strokeWidth={1.5} strokeDasharray="6 4" ifOverflow="extendDomain"
      label={<RefLabel text={r.label} value={fmt(r.value, r.unit || "")} color={t.vizInk2} />} />
  );
}

/**
 * Vertical bars (columns) for ordered categories.
 * colorOf(row, t) -> colour lets a chart give each bar a meaning (difficulty, level, met target); default is the data colour.
 */
export function ColumnChart({ data, x, y, name = "Value", unit = "", domain, ticks, refs = [], colorOf, valueLabels = false }) {
  const t = useVizTheme();
  const a = axisProps(t);
  const rows = data.map((d) => ({ ...d, __color: colorOf ? colorOf(d, t) : t.viz1 }));
  return (
    <ResponsiveContainer width="100%" height="100%">
      <BarChart data={rows} margin={{ top: valueLabels ? 20 : 10, right: refMargin(refs), left: 0, bottom: 0 }} barCategoryGap="22%">
        {Grads({ colors: rows.map((r) => r.__color), dir: "v" })}
        <CartesianGrid vertical={false} stroke={t.vizGrid} strokeDasharray="3 4" />
        <XAxis dataKey={x} {...a.x} interval={0} />
        <YAxis {...a.y} domain={domain || [0, "auto"]} ticks={ticks} allowDecimals={false} unit={unit} />
        <Tooltip cursor={{ fill: t.vizHover, radius: 8 }} content={<VizTooltip unit={unit} />} />
        {refs.map((r) => refLine(t, r))}
        <Bar dataKey={y} name={name} maxBarSize={38} radius={[6, 6, 0, 0]} {...anim}>
          {rows.map((r, i) => <Cell key={i} fill={`url(#${gid("v", r.__color)})`} stroke={r.__color} strokeOpacity={0.35} />)}
          {valueLabels && <LabelList dataKey={y} position="top" fill={t.vizInk} fontSize={12} fontWeight={650} formatter={(v) => fmt(v, unit)} />}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

/** Horizontal bars: long category names (Bloom's levels, units). Value printed at the bar tip. */
export function BarList({ data, label, y, name = "Value", unit = "", colorOf, labelWidth = 96 }) {
  const t = useVizTheme();
  const rows = data.map((d) => ({ ...d, __color: colorOf ? colorOf(d, t) : t.viz1 }));
  return (
    <ResponsiveContainer width="100%" height="100%">
      <BarChart data={rows} layout="vertical" margin={{ top: 4, right: 40, left: 0, bottom: 4 }} barCategoryGap="24%">
        {Grads({ colors: rows.map((r) => r.__color), dir: "h" })}
        <CartesianGrid horizontal={false} stroke={t.vizGrid} strokeDasharray="3 4" />
        <XAxis type="number" hide domain={[0, "dataMax"]} />
        <YAxis type="category" dataKey={label} width={labelWidth} tickLine={false} axisLine={false}
          tick={{ fill: t.vizInk, fontSize: 12.5 }} interval={0} />
        <Tooltip cursor={{ fill: t.vizHover, radius: 6 }} content={<VizTooltip unit={unit} />} />
        <Bar dataKey={y} name={name} maxBarSize={20} radius={[0, 6, 6, 0]} minPointSize={3} {...anim}
          background={{ fill: t.vizHover, radius: 6 }}>
          {rows.map((r, i) => <Cell key={i} fill={`url(#${gid("h", r.__color)})`} />)}
          <LabelList dataKey={y} position="right" fill={t.vizInk} fontSize={12} fontWeight={650} formatter={(v) => fmt(v, unit)} />
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

/** Trend over time: smooth 2.5px line, gradient wash, an end dot with its value. */
export function TrendChart({ data, x, y, name = "Value", unit = "", domain, refs = [], tickFormatter, labelOf }) {
  const t = useVizTheme();
  const a = axisProps(t);
  const last = data.length - 1;
  const EndDot = ({ cx, cy, index, payload }) => (index === last && cx != null && payload ? (
    <g>
      <circle cx={cx} cy={cy} r={9} fill={t.viz1} opacity={0.18} />
      <circle cx={cx} cy={cy} r={5} fill={t.viz1} stroke={t.vizSurface} strokeWidth={2} />
      <text x={cx - 10} y={cy - 12} textAnchor="end" fill={t.vizInk} fontSize={12} fontWeight={650}>{fmt(payload[y], unit)}</text>
    </g>
  ) : null);
  return (
    <ResponsiveContainer width="100%" height="100%">
      <AreaChart data={data} margin={{ top: 24, right: refs.length ? refMargin(refs) : 16, left: 0, bottom: 0 }}>
        {Grads({ colors: [t.viz1], dir: "a" })}
        <CartesianGrid vertical={false} stroke={t.vizGrid} strokeDasharray="3 4" />
        <XAxis dataKey={x} {...a.x} tickFormatter={tickFormatter} minTickGap={18} />
        <YAxis {...a.y} domain={domain || [0, "auto"]} allowDecimals={false} unit={unit} />
        <Tooltip cursor={{ stroke: t.vizAxis, strokeWidth: 1, strokeDasharray: "4 4" }} content={<VizTooltip unit={unit} labelOf={labelOf} />} />
        {refs.map((r) => refLine(t, r))}
        <Area type="monotone" dataKey={y} name={name} stroke={t.viz1} strokeWidth={2.5} fill={`url(#${gid("a", t.viz1)})`} fillOpacity={1}
          strokeLinecap="round" strokeLinejoin="round" dot={<EndDot />} activeDot={{ r: 6, fill: t.viz1, stroke: t.vizSurface, strokeWidth: 2 }}
          {...anim} />
      </AreaChart>
    </ResponsiveContainer>
  );
}

/**
 * Donut for a few parts of one whole (at most 5). The total sits in the centre; the legend beside it names every part
 * with its number and share, so nothing depends on colour alone.
 */
export function DonutChart({ data, label = "label", value = "count", colorOf, iconOf, centerLabel = "Total", name = "Count" }) {
  const t = useVizTheme();
  const total = data.reduce((n, d) => n + (d[value] || 0), 0);
  const rows = data.map((d, i) => ({ ...d, __label: d[label], __color: colorOf ? colorOf(d, t, i) : catColors(t)[i] }));
  const shown = rows.filter((r) => r[value] > 0);
  return (
    <div className="donut">
      <div className="donut-chart">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Tooltip content={<VizTooltip nameOf={() => name} />} />
            <Pie data={shown.length ? shown : [{ __label: "None", [value]: 1, __color: t.vizGrid }]} dataKey={value} nameKey="__label"
              innerRadius="64%" outerRadius="94%" paddingAngle={shown.length > 1 ? 2 : 0} cornerRadius={5}
              stroke={t.vizSurface} strokeWidth={2} startAngle={90} endAngle={-270} {...anim}>
              {(shown.length ? shown : [{ __color: t.vizGrid }]).map((r, i) => <Cell key={i} fill={r.__color} />)}
            </Pie>
          </PieChart>
        </ResponsiveContainer>
        <div className="donut-center"><b>{total}</b><span>{centerLabel}</span></div>
      </div>
      <ul className="donut-legend">
        {rows.map((r) => (
          <li key={r.__label}>
            {iconOf ? <Icon n={iconOf(r)} weight="fill" style={{ color: r.__color }} /> : <i style={{ background: r.__color }} />}
            <span className="name">{r.__label}</span>
            <b>{r[value]}</b>
            <span className="pct">{total ? Math.round((r[value] * 100) / total) : 0}%</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Fixed natural orders, so categories never appear shuffled. */
export function inOrder(rows, order, key = "label", valueKey = "count") {
  const by = Object.fromEntries((rows || []).map((r) => [r[key], r]));
  return order.map((o) => by[o] || { [key]: o, [valueKey]: 0 })
    .concat((rows || []).filter((r) => !order.includes(r[key])));
}
