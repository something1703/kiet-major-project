"use client";

import { Table2, ChartColumn } from "lucide-react";
import { useRef, useState, type ReactNode } from "react";
import { Panel, TableFrame, tdClass, thClass } from "@/components/ui/Page";

/*
 * Small charts for the Insights page, drawn in HTML so they follow the page's fonts and reflow on phones.
 * Colours: a validated categorical order (blue, orange, aqua, yellow; adjacent pairs pass the colour-blind checks) and a
 * one-hue blue ramp for magnitude. Three of the four slots are under 3:1 on white, so every chart has a table view, and
 * text never takes a series colour: identity comes from the swatch beside it.
 */
export const SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600"] as const;
const SINGLE = SERIES[0];
// Blue ramp, light to dark, for heat cells (steps 100..700).
const RAMP = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"];
const GRID = "#e7e7e7";
const BASELINE = "#c2c2c2";

export const fmt = (value: number) => value.toLocaleString("en-IN");
export const pct = (part: number, whole: number) => (whole > 0 ? `${Math.round((part / whole) * 100)}%` : "—");

/** Clean axis ticks for counts, from 0 to just above the largest value (steps of 1, 2 or 5 × 10ⁿ). */
function ticks(max: number, count = 4): number[] {
  if (max <= 0) return [0, 1];
  const raw = max / count;
  const power = 10 ** Math.floor(Math.log10(raw));
  // Counts are whole numbers, so a step is never below 1.
  const step = Math.max(1, ([1, 2, 5, 10].find((m) => m * power >= raw) ?? 10) * power);
  const top = Math.max(step, Math.ceil(max / step) * step);
  const out = [];
  for (let v = 0; v <= top + step / 2; v += step) out.push(Math.round(v * 1000) / 1000);
  return out;
}

type Tip = { x: number; y: number; width: number; title: string; lines: { label: string; value: string; color?: string }[] } | null;

/** One tooltip per chart: the mark under the pointer (or keyboard focus) names its values; values lead, labels follow. */
function useTip() {
  const frame = useRef<HTMLDivElement>(null);
  const [tip, setTip] = useState<Tip>(null);
  const bind = (title: string, lines: NonNullable<Tip>["lines"]) => {
    const place = (x: number, y: number) => {
      const box = frame.current?.getBoundingClientRect();
      if (box) setTip({ x: x - box.left, y: y - box.top, width: box.width, title, lines });
    };
    return {
      tabIndex: 0,
      "aria-label": `${title}: ${lines.map((l) => `${l.label} ${l.value}`).join(", ")}`,
      onPointerMove: (e: React.PointerEvent) => place(e.clientX, e.clientY),
      onPointerLeave: () => setTip(null),
      onFocus: (e: React.FocusEvent<HTMLElement>) => {
        const r = e.currentTarget.getBoundingClientRect();
        place(r.left + r.width / 2, r.top);
      },
      onBlur: () => setTip(null),
    };
  };
  const view = tip && (
    <div
      role="presentation"
      className="pointer-events-none absolute z-10 min-w-36 rounded-xl bg-white px-3 py-2 text-xs shadow-lg ring-1 ring-black/10"
      style={{ left: Math.min(tip.x + 12, Math.max(tip.width - 180, 0)), top: Math.max(tip.y - 12, 0), transform: "translateY(-100%)" }}
    >
      <p className="font-semibold text-ink">{tip.title}</p>
      <ul className="mt-1 space-y-0.5">
        {tip.lines.map((line) => (
          <li key={line.label} className="flex items-center gap-2">
            {line.color && <span aria-hidden="true" className="h-0.5 w-3 rounded-full" style={{ background: line.color }} />}
            <span className="tabular font-semibold text-ink">{line.value}</span>
            <span className="text-muted">{line.label}</span>
          </li>
        ))}
      </ul>
    </div>
  );
  return { frame, bind, view };
}

/** A chart in a panel, with a switch to the same numbers as a table (for screen readers, print and colour-blind readers). */
export function ChartPanel({
  title,
  id,
  description,
  table,
  children,
  className = "",
}: {
  title: string;
  id: string;
  description?: ReactNode;
  table: { head: string[]; rows: (string | number)[][] };
  children: ReactNode;
  className?: string;
}) {
  const [asTable, setAsTable] = useState(false);
  return (
    <Panel title={title} id={id} description={description} className={className}>
      <div className="mt-5">
        {asTable ? (
          <TableFrame label={`${title} as a table`} minWidth="min-w-0">
              <thead>
                <tr>
                  {table.head.map((cell) => (
                    <th key={cell} className={thClass}>
                      {cell}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {table.rows.map((row, i) => (
                  <tr key={i}>
                    {row.map((cell, j) => (
                      <td key={j} className={`${tdClass} ${typeof cell === "number" ? "tabular" : ""}`}>
                        {typeof cell === "number" ? fmt(cell) : cell}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
          </TableFrame>
        ) : (
          children
        )}
        <div className="mt-3 flex justify-end">
          <button
            type="button"
            onClick={() => setAsTable(!asTable)}
            aria-pressed={asTable}
            className="inline-flex min-h-9 items-center gap-1.5 rounded-full px-3 text-xs font-semibold text-navy-900 ring-1 ring-line hover:bg-surface"
          >
            {asTable ? <ChartColumn aria-hidden="true" className="size-4" /> : <Table2 aria-hidden="true" className="size-4" />}
            {asTable ? "Show chart" : "Show table"}
          </button>
        </div>
      </div>
    </Panel>
  );
}

/** A headline number: label, value, and one line of context. */
export function StatTile({ label, value, detail }: { label: string; value: string; detail?: string }) {
  return (
    <div className="rounded-3xl bg-white p-5 ring-1 ring-line">
      <p className="text-sm font-semibold text-muted">{label}</p>
      <p className="mt-2 font-display text-3xl font-bold text-navy-900">{value}</p>
      {detail && <p className="mt-1 text-xs text-muted">{detail}</p>}
    </div>
  );
}

export function Legend({ series }: { series: { label: string; color: string }[] }) {
  return (
    <ul className="mb-4 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
      {series.map((s) => (
        <li key={s.label} className="inline-flex items-center gap-1.5">
          <span aria-hidden="true" className="size-2.5 rounded-sm" style={{ background: s.color }} />
          {s.label}
        </li>
      ))}
    </ul>
  );
}

/** Horizontal bars, one series: a label, a bar from a shared baseline, the value at its tip. */
export function BarList({
  rows,
  max,
  format = fmt,
  tipLabel = "count",
}: {
  rows: { label: string; value: number; tip?: { label: string; value: string }[] }[];
  max?: number;
  format?: (value: number) => string;
  tipLabel?: string;
}) {
  const { frame, bind, view } = useTip();
  const top = max ?? Math.max(1, ...rows.map((r) => r.value));
  return (
    <div ref={frame} className="relative">
      <ul className="space-y-2">
        {rows.map((row) => (
          <li key={row.label} className="grid grid-cols-[minmax(6rem,10rem)_1fr] items-center gap-3 text-sm">
            <span className="truncate text-ink" title={row.label}>
              {row.label}
            </span>
            <div
              className="flex items-center gap-2 rounded outline-offset-2"
              {...bind(row.label, [{ label: tipLabel, value: format(row.value) }, ...(row.tip ?? [])])}
            >
              <div className="h-4 flex-1 border-l" style={{ borderColor: BASELINE }}>
                <div className="h-4 rounded-r" style={{ width: `${(row.value / top) * 100}%`, minWidth: row.value > 0 ? 2 : 0, background: SINGLE }} />
              </div>
              <span className="tabular w-12 shrink-0 text-right text-xs font-semibold text-ink">{format(row.value)}</span>
            </div>
          </li>
        ))}
      </ul>
      {view}
    </div>
  );
}

/** Horizontal stacked bars: each row's parts side by side, a 2px gap between them; legend above. */
/** Stacked horizontal bars. A series may set its own colour (e.g. grey for "not started"); otherwise the palette in order. */
export function StackedBars({ rows, series }: { rows: { label: string; values: Record<string, number> }[]; series: { key: string; label: string; color?: string }[] }) {
  const { frame, bind, view } = useTip();
  const colored = series.map((s, i) => ({ ...s, color: s.color ?? SERIES[i] }));
  const top = Math.max(1, ...rows.map((row) => colored.reduce((sum, s) => sum + (row.values[s.key] ?? 0), 0)));
  return (
    <div ref={frame} className="relative">
      <Legend series={colored} />
      <ul className="space-y-2">
        {rows.map((row) => {
          const total = colored.reduce((sum, s) => sum + (row.values[s.key] ?? 0), 0);
          const parts = colored.filter((s) => (row.values[s.key] ?? 0) > 0);
          return (
            <li key={row.label} className="grid grid-cols-[minmax(4rem,8rem)_1fr] items-center gap-3 text-sm">
              <span className="truncate text-ink" title={row.label}>
                {row.label}
              </span>
              <div className="flex items-center gap-2">
                <div className="flex h-4 flex-1 border-l" style={{ borderColor: BASELINE }}>
                  <div className="flex h-4 gap-[2px]" style={{ width: `${(total / top) * 100}%` }}>
                    {parts.map((s, i) => (
                      <div
                        key={s.key}
                        className={`h-4 outline-offset-2 ${i === parts.length - 1 ? "rounded-r" : ""}`}
                        style={{ flexGrow: row.values[s.key], flexBasis: 0, minWidth: 2, background: s.color }}
                        {...bind(row.label, [
                          { label: s.label, value: `${fmt(row.values[s.key])} (${pct(row.values[s.key], total)})`, color: s.color },
                          { label: "in all", value: fmt(total) },
                        ])}
                      />
                    ))}
                  </div>
                </div>
                <span className="tabular w-12 shrink-0 text-right text-xs font-semibold text-ink">{fmt(total)}</span>
              </div>
            </li>
          );
        })}
      </ul>
      {view}
    </div>
  );
}

/** Vertical columns over time or buckets, with a clean y-axis and recessive gridlines; labels thinned to fit. */
export function Columns({
  points,
  height = 176,
  labelEvery = 1,
  highlight,
}: {
  points: { label: string; value: number; title?: string; tip?: { label: string; value: string }[] }[];
  height?: number;
  labelEvery?: number;
  highlight?: string;
}) {
  const { frame, bind, view } = useTip();
  const scale = ticks(Math.max(0, ...points.map((p) => p.value)));
  const top = scale[scale.length - 1];
  return (
    <div ref={frame} className="relative">
      <div className="grid grid-cols-[2.5rem_1fr] gap-2">
        <div className="relative text-right text-[11px] text-muted tabular" style={{ height }}>
          {scale.map((t) => (
            <span key={t} className="absolute right-0 -translate-y-1/2" style={{ top: `${(1 - t / top) * 100}%` }}>
              {fmt(t)}
            </span>
          ))}
        </div>
        <div>
          <div className="relative" style={{ height }}>
            {scale.map((t) => (
              <div key={t} aria-hidden="true" className="absolute inset-x-0 h-px" style={{ top: `${(1 - t / top) * 100}%`, background: t === 0 ? BASELINE : GRID }} />
            ))}
            <div className="absolute inset-0 flex items-end gap-[2px]">
              {points.map((p) => (
                <div key={p.label} className="flex h-full flex-1 items-end justify-center outline-offset-2" {...bind(p.title ?? p.label, [{ label: "count", value: fmt(p.value) }, ...(p.tip ?? [])])}>
                  <div
                    className="w-full max-w-6 rounded-t"
                    style={{ height: `${(p.value / top) * 100}%`, minHeight: p.value > 0 ? 2 : 0, background: SINGLE, opacity: highlight && p.label !== highlight ? 0.55 : 1 }}
                  />
                </div>
              ))}
            </div>
          </div>
          <div className="mt-1 flex gap-[2px] text-[11px] text-muted">
            {points.map((p, i) => (
              <span key={p.label} className={`flex-1 text-center ${labelEvery > 1 ? "overflow-visible whitespace-nowrap" : "truncate"}`}>
                {i % labelEvery === 0 ? p.label : ""}
              </span>
            ))}
          </div>
        </div>
      </div>
      {view}
    </div>
  );
}

/** A grid of shares (0 to 1) shaded on one blue ramp, the value printed in each cell; empty where there is no whole. */
export function HeatTable({
  rows,
  columns,
  label,
}: {
  rows: { label: string; title?: string; cells: { share: number | null; text: string; tip: string }[] }[];
  columns: string[];
  label: string;
}) {
  return (
    <div className="overflow-x-auto rounded-2xl ring-1 ring-line" role="region" aria-label={label} tabIndex={0}>
      <table className="w-full min-w-[760px] border-separate border-spacing-[2px] text-sm">
        <thead>
          <tr>
            <th className="px-2 py-2 text-left text-xs font-semibold text-muted">Department</th>
            {columns.map((c) => (
              <th key={c} className="px-2 py-2 text-left text-xs font-semibold text-muted">
                {c}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.label}>
              <th scope="row" className="px-2 py-2 text-left font-semibold text-navy-900" title={row.title}>
                {row.label}
              </th>
              {row.cells.map((cell, i) => {
                const step = cell.share === null ? -1 : Math.min(RAMP.length - 1, Math.floor(cell.share * RAMP.length));
                return (
                  <td
                    key={i}
                    title={cell.tip}
                    className="tabular rounded px-2 py-2 text-center text-xs font-semibold"
                    style={step < 0 ? { background: "#f6f7f9", color: "#5b6475" } : { background: RAMP[step], color: step >= 3 ? "#ffffff" : "#1c2433" }}
                  >
                    {cell.text}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
