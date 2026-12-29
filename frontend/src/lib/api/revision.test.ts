import { QueryClient, QueryObserver } from "@tanstack/react-query";
import { expect, it, vi } from "vitest";
import { revisionGuard, trackLedger } from "./revision";
import { jsonFetch } from "./client";

it("clears old panels, refetches active filters, and rejects delayed responses", async () => {
  const client = new QueryClient({defaultOptions: {queries: {staleTime: Infinity, retry: false}}});
  const accept = revisionGuard(client);
  const key = ["spending", [7], "2026-11"];
  accept("9");
  client.setQueryData(key, 60);
  client.setQueryData(["timeline"], 60);
  const fetch = vi.fn(async () => 30);
  const observer = new QueryObserver(client, {queryKey: key, queryFn: fetch});
  const unsubscribe = observer.subscribe(() => {});
  accept("9");
  expect(fetch).not.toHaveBeenCalled();
  accept("10");
  expect(client.getQueryData(["timeline"])).toBeUndefined();
  expect(client.getQueryData(key)).toBeUndefined();
  expect(() => accept("9")).toThrow(/Older/);
  expect(() => accept(null)).toThrow(/Missing/);
  await vi.waitFor(() => expect(client.getQueryData(key)).toBe(30));
  expect(fetch).toHaveBeenCalledTimes(1);
  unsubscribe();
  client.clear();
});

it("checks a slow response after body decoding and preserves list shapes", async () => {
  const client = new QueryClient();
  trackLedger(client);
  let complete!: (value: number[]) => void;
  const slow = new Promise<number[]>(resolve => { complete = resolve; });
  const result = (version: string, json: () => Promise<number[]>) => ({
    ok: true, headers: new Headers({"X-Ledger-Revision": version}), json,
  });
  vi.stubGlobal("window", { location: { origin: "http://localhost" } });
  vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(result("10", () => slow))
    .mockResolvedValueOnce(result("11", async () => [30])));
  try {
    const old = jsonFetch("/analytics/cashflow-trend");
    expect(await jsonFetch("/analytics/cashflow-trend")).toEqual([30]);
    complete([60]);
    await expect(old).rejects.toThrow(/Older/);
  } finally {
    vi.unstubAllGlobals();
    client.clear();
  }
});

it("refreshes the panel that discovered the revision and discards pending work from its sibling", async () => {
  const client = new QueryClient({defaultOptions: {queries: {retry: false}}});
  const accept = revisionGuard(client);
  accept("21");
  let resolve!: (n: number) => void;
  const pending = new Promise<number>(done => { resolve = done; });
  const timeline = vi.fn().mockReturnValueOnce(pending).mockResolvedValue(30);
  const stopTimeline = new QueryObserver(client, {
    queryKey: ["timeline"], queryFn: timeline,
  }).subscribe(() => {});
  const spending = vi.fn(async () => {
    await Promise.resolve();
    accept("22");
    return 30;
  });
  const stopSpending = new QueryObserver(client, {
    queryKey: ["spending"], queryFn: spending,
  }).subscribe(() => {});
  try {
    await vi.waitFor(() => expect(client.getQueryData(["spending"])).toBe(30));
    resolve(60);
    await pending;
    await Promise.resolve();
    expect(client.getQueryData(["timeline"])).toBe(30);
    expect(timeline).toHaveBeenCalledTimes(2);
    expect(spending).toHaveBeenCalledTimes(2);
  } finally {
    resolve(60);
    stopTimeline();
    stopSpending();
    client.clear();
  }
});
