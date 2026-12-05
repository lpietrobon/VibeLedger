import { describe, expect, it } from "vitest";
import { dailyNetPoints } from "./TransactionTimeline";

describe("dailyNetPoints", () => {
  const rows = [
    { date: "2026-01-02", amount: 100.25 },
    { date: "2025-12-30", amount: 12.34 },
    { date: "2026-01-02", amount: -200.5 },
  ];

  it("aggregates in cents and sorts UTC days regardless of table order", () => {
    const points = dailyNetPoints(rows, false);
    expect(points).toEqual(dailyNetPoints([...rows].reverse(), false));
    expect(points).toEqual([
      { date: Date.UTC(2025, 11, 30), net: -12.34, count: 1 },
      { date: Date.UTC(2025, 11, 31), net: 0, count: 0 },
      { date: Date.UTC(2026, 0, 1), net: 0, count: 0 },
      { date: Date.UTC(2026, 0, 2), net: 100.25, count: 2 },
    ]);
  });

  it("leaves a gap rather than claiming zero activity in capped results", () => {
    expect(dailyNetPoints(rows, true)).toEqual([
      { date: Date.UTC(2025, 11, 30), net: -12.34, count: 1 },
      { date: Date.UTC(2025, 11, 31), net: null, count: 0 },
      { date: Date.UTC(2026, 0, 2), net: 100.25, count: 2 },
    ]);
  });
});
