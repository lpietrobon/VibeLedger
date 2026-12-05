import { useMemo } from "react";
import { Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Transaction } from "@/lib/api/types";
import { formatCurrency } from "@/lib/format";

const DAY = 86_400_000;
const dateLabel = new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric", year: "2-digit", timeZone: "UTC" });
const tooltipDate = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeZone: "UTC" });

type DailyPoint = { date: number; net: number | null; count: number };

export function dailyNetPoints(items: Pick<Transaction, "date" | "amount">[], partial: boolean): DailyPoint[] {
  const days = new Map<number, { date: number; net: number; count: number }>();
  for (const { date, amount } of items) {
    const timestamp = Date.parse(`${date}T00:00:00Z`);
    const day = days.get(timestamp) ?? { date: timestamp, net: 0, count: 0 };
    day.net -= Math.round(amount * 100);
    day.count += 1;
    days.set(timestamp, day);
  }
  const sorted = [...days.values()].sort((a, b) => a.date - b.date);
  return sorted.flatMap<DailyPoint>(({ date, net, count }, index) => {
    const previous = sorted[index - 1]?.date ?? date;
    if (partial && date - previous > DAY) {
      return [{ date: previous + DAY, net: null, count: 0 }, { date, net: net / 100, count }];
    }
    const zeros = [];
    // The two edges represent a flat zero line across a gap, without
    // allocating a point for every day in long or unbounded date ranges.
    if (date - previous > DAY) zeros.push({ date: previous + DAY, net: 0, count: 0 });
    if (date - previous > 2 * DAY) zeros.push({ date: date - DAY, net: 0, count: 0 });
    return [...zeros, { date, net: net / 100, count }];
  });
}

export function TransactionTimeline({ items, total }: { items: Transaction[]; total: number }) {
  const partial = total > items.length;
  const points = useMemo(() => dailyNetPoints(items, partial), [items, partial]);
  const days = points.filter((point) => point.count > 0);
  const tickCount = Math.min(4, days.length);
  const ticks = tickCount < 2
    ? days.map((point) => point.date)
    : Array.from({ length: tickCount }, (_, index) =>
      days[Math.round(index * (days.length - 1) / (tickCount - 1))].date);

  return (
    <section id="transaction-timeline" aria-label="Daily net timeline" className="mt-2 rounded-md border border-border bg-card px-2 pt-2">
      <div className="flex flex-wrap items-baseline justify-between gap-x-2 px-2">
        <h2 className="text-sm font-medium">Daily net</h2>
        <span className="text-xs text-muted-foreground">
          {items.length.toLocaleString()}{total > items.length ? ` of ${total.toLocaleString()}` : ""} shown · inflows minus outflows{partial ? " · partial results" : ""}
        </span>
      </div>
      {points.length ? (
        <div className="h-28 min-w-0 sm:h-32">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={points} margin={{ top: 6, right: 16, bottom: 0, left: 0 }} accessibilityLayer>
              <XAxis dataKey="date" type="number" domain={[(min: number) => min - DAY / 2, (max: number) => max + DAY / 2]} allowDataOverflow
                tickFormatter={(value: number) => dateLabel.format(value)}
                ticks={ticks}
                minTickGap={26} tick={{ fontSize: 10 }} tickLine={false} />
              <YAxis width={48} domain={[(min: number) => Math.min(0, min), (max: number) => Math.max(0, max)]}
                tickCount={3} tickFormatter={(value: number) => formatCurrency(value, { compact: true })}
                tick={{ fontSize: 10 }} tickLine={false} axisLine={false} />
              <ReferenceLine y={0} stroke="currentColor" strokeOpacity={0.35} strokeDasharray="4 3" />
              <Tooltip content={({ active, payload }) => {
                const day = payload?.[0]?.payload as (typeof points)[number] | undefined;
                return active && day && day.net !== null ? (
                  <div className="rounded-md border border-border bg-background px-2 py-1 text-xs shadow">
                    <div>{tooltipDate.format(day.date)}</div>
                    <strong>{formatCurrency(day.net, { sign: true })}</strong> · {day.count} {day.count === 1 ? "transaction" : "transactions"}
                  </div>
                ) : null;
              }} />
              <Line dataKey="net" stroke="var(--primary)" strokeWidth={2}
                dot={partial || points.length === 1 ? { r: 2, strokeWidth: 0, fill: "var(--primary)" } : false} activeDot={{ r: 4 }} isAnimationActive={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      ) : <p className="px-2 py-4 text-sm text-muted-foreground">No transactions to chart.</p>}
    </section>
  );
}
