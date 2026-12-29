// @vitest-environment jsdom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { expect, it, vi } from "vitest";
import { InvestmentAllocation } from "./InvestmentAllocation";
import type { InvestmentSummary } from "@/lib/api/types";

it("shows unknown exposure and submits a sourced classification", async () => {
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  const fetchMock = vi.fn(async () => ({ok: true, json: async () => ({status: "saved"})}));
  vi.stubGlobal("fetch", fetchMock);
  const data = {holdings: [{security_id: "fund", account_id: 1, name: "Fund"}],
    allocation: {coverage: "partial", excluded_holdings: 0,
      amounts: {stocks: 0, bonds: 0, cash: 0, other: 0, unknown: 100},
      weights: {stocks: 0, bonds: 0, cash: 0, other: 0, unknown: 1},
      holdings: [{security_id: "fund", account_id: 1, value: 100, source: "Factsheet", as_of: "2026-01-01",
        weights: {stocks: 60, bonds: 40, cash: 0, other: 0, unknown: 0}}]}} as unknown as InvestmentSummary;
  const host = document.createElement("div"), root = createRoot(host), client = new QueryClient();
  try {
    await act(async () => root.render(<QueryClientProvider client={client}><InvestmentAllocation data={data} /></QueryClientProvider>));
    expect(host.textContent).toContain("Coverage is partial");
    expect(host.textContent).toContain("Unknown");
    await act(async () => host.querySelector("form")!.dispatchEvent(new Event("submit", {bubbles: true, cancelable: true})));
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0] as unknown as [URL, RequestInit];
    expect(url.pathname).toContain("/investments/securities/fund/exposure");
    expect(JSON.parse(String(init.body))).toMatchObject({stocks: 60, bonds: 40, source: "Factsheet", as_of: "2026-01-01"});
  } finally { await act(async () => root.unmount()); client.clear(); vi.unstubAllGlobals(); }
});
