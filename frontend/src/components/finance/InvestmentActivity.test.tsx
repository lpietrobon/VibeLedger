// @vitest-environment jsdom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { expect, it, vi } from "vitest";
import { InvestmentActivity } from "./InvestmentActivity";

it("shows provider trade details, history caveat, and scoped trade filter", async () => {
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  const response = {items:[{id:1, account_id:7, account_name:"Brokerage", date:"2026-01-10", name:"Buy fund", type:"buy", subtype:"buy", security_name:"Example Fund", ticker_symbol:"TEST", quantity:2, price:50.12345678, fees:2, amount:102, currency:"USD", status:null}], total:1, limit:50, offset:0, has_more:false, history_verified:false};
  const fetchMock = vi.fn(async (_url: string | URL | Request) => ({ok:true, json:async () => response, headers:new Headers({"X-Ledger-Revision":"1"})}));
  vi.stubGlobal("fetch", fetchMock);
  const host=document.createElement("div"), root=createRoot(host), client=new QueryClient({defaultOptions:{queries:{retry:false}}});
  try {
    await act(async () => { root.render(<QueryClientProvider client={client}><InvestmentActivity accountId="7" taxFilter="taxable" startDate="2026-01-01" endDate="2026-01-31" /></QueryClientProvider>); await new Promise(r => setTimeout(r,20)); });
    await act(async () => { await new Promise(r => setTimeout(r,20)); });
    expect(host.textContent).toContain("Example Fund");
    expect(host.textContent).toContain("TEST");
    expect(host.textContent).toContain("$102.00");
    expect(host.textContent).toContain("$50.12345678");
    expect(host.textContent).toContain("may be incomplete");
    const first = new URL(String(fetchMock.mock.calls[0]?.[0]));
    expect(first.searchParams.get("account_ids")).toBe("7");
    expect(first.searchParams.get("start_date")).toBe("2026-01-01");
    await act(async () => { host.querySelector("input")!.click(); await new Promise(r => setTimeout(r,20)); });
    expect(new URL(String(fetchMock.mock.calls.at(-1)?.[0])).searchParams.get("trades_only")).toBe("true");
  } finally { await act(async () => root.unmount()); client.clear(); vi.unstubAllGlobals(); }
});

it("requests older history for the selected account and explains provider delays", async () => {
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  const fetchMock = vi.fn(async (_url: string | URL | Request, init?: RequestInit) => ({ok:true,
    json:async () => init?.method === "POST" ? {status:"success"} : {items:[],total:0,limit:50,offset:0,has_more:false,coverage:[]},
    headers:new Headers({"X-Ledger-Revision":"1"})}));
  vi.stubGlobal("fetch", fetchMock);
  const host=document.createElement("div"), root=createRoot(host), client=new QueryClient({defaultOptions:{queries:{retry:false}}});
  try {
    await act(async () => {root.render(<QueryClientProvider client={client}><InvestmentActivity accountId="7" taxFilter="taxable" startDate="" endDate="" /></QueryClientProvider>);await new Promise(r => setTimeout(r,20));});
    const button=Array.from(host.querySelectorAll("button")).find(x => x.textContent === "Fetch available history")!;
    await act(async () => {button.click();await new Promise(r => setTimeout(r,20));});
    const call=fetchMock.mock.calls.find(([,init]) => init?.method === "POST")!;
    const url=new URL(String(call[0]));
    expect(url.pathname).toContain("/investments/history");
    expect(url.searchParams.get("account_ids")).toBe("7");
    expect(host.textContent).toContain("Older records may take time");
  } finally {await act(async () => root.unmount());client.clear();vi.unstubAllGlobals();}
});
