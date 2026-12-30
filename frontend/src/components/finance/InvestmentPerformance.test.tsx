// @vitest-environment jsdom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { expect, it, vi } from "vitest";
import { InvestmentPerformance } from "./InvestmentPerformance";
const wait = () => new Promise(resolve => setTimeout(resolve, 20));

it("shows uncertainty and sends transfer decisions with the displayed revision", async () => {
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  const data = {status:"needs_review", history_verified:false, revision:42,
    qualification:"Provider history may be incomplete.", flow_start_date:"2026-01-01",flow_end_date:"2026-01-31",
    start_date:null,end_date:null,opening_value:null,closing_value:null,deposits:null,withdrawals:null,
    net_contributions:null,gain_net_contributions:null,gain:null,reasons:["Possible transfers need review."], activity:[],
    transfer_suggestions:[{outgoing_id:1,incoming_id:2,outgoing_date:"2026-01-10",incoming_date:"2026-01-11",outgoing_account:"First",incoming_account:"Second",outgoing_amount:100,incoming_amount:99}],
    transfer_suggestions_truncated:false,transfer_decisions:[]};
  const fetchMock = vi.fn(async (_url: string | URL | Request, init?: RequestInit) => ({ok:true, json:async () => init?.method ? {id:3} : data, headers:new Headers({"X-Ledger-Revision":"42"})}));
  vi.stubGlobal("fetch", fetchMock);
  const host=document.createElement("div"), root=createRoot(host), client=new QueryClient({defaultOptions:{queries:{retry:false}}});
  try {
    await act(async () => { root.render(<QueryClientProvider client={client}><InvestmentPerformance accountId="7" taxFilter="all" startDate="2026-01-01" endDate="2026-01-31" /></QueryClientProvider>); await wait(); });
    await act(async () => { await wait(); });
    expect(host.textContent).toContain("unverified estimates");
    expect(host.textContent).toContain("Unavailable");
    expect(host.textContent).toContain("$100.00");
    expect(host.textContent).toContain("$99.00");
    const button=Array.from(host.querySelectorAll("button")).find(x => x.textContent === "Same transfer")!;
    await act(async () => {button.click(); await wait();});
    const call=fetchMock.mock.calls.find(([,init]) => init?.method === "POST")!;
    expect(new URL(String(call[0])).pathname).toContain("/investments/transfer-decisions");
    expect((call[1]?.headers as Record<string,string>)["X-Ledger-Revision"]).toBe("42");
    expect(JSON.parse(String(call[1]?.body))).toEqual({outgoing_id:1,incoming_id:2,decision:"same_transfer"});
  } finally {await act(async () => root.unmount());client.clear();vi.unstubAllGlobals();}
});

it("shows distinct activity and observation windows and net added for the gain", async () => {
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  const data = {status:"estimated", history_verified:false, revision:1, qualification:"Estimates may be incomplete.",
    flow_start_date:"2026-01-01",flow_end_date:"2026-01-31",start_date:"2026-01-05",end_date:"2026-01-31",
    opening_value:1000,closing_value:1250,deposits:300,withdrawals:0,net_contributions:300,
    gain_net_contributions:200,gain:50,reasons:[],activity:[],transfer_suggestions:[],transfer_suggestions_truncated:false,transfer_decisions:[]};
  vi.stubGlobal("fetch", vi.fn(async () => ({ok:true,json:async () => data,headers:new Headers({"X-Ledger-Revision":"1"})})));
  const host=document.createElement("div"), root=createRoot(host), client=new QueryClient({defaultOptions:{queries:{retry:false}}});
  try {
    await act(async () => {root.render(<QueryClientProvider client={client}><InvestmentPerformance accountId="" taxFilter="all" startDate="" endDate="" /></QueryClientProvider>);await wait();});
    await act(async () => {await wait();});
    expect(host.textContent).toContain("$300.00");
    expect(host.textContent).toContain("$200.00");
    expect(host.textContent).toContain("$50.00");
    expect(host.textContent).toContain("Activity window:");
    expect(host.textContent).toContain("Gain compares observed values");
  } finally {await act(async () => root.unmount());client.clear();vi.unstubAllGlobals();}
});
