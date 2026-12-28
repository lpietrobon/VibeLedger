// @vitest-environment jsdom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { expect, it, vi } from "vitest";
import DataHealthPage from "./data-health";

vi.mock("@/components/layout/AppShell", () => ({ AppShell: ({children}: {children: React.ReactNode}) => children }));
vi.mock("@/lib/api/client", () => ({
  jsonFetch: async () => ({
    checked_at: "2026-01-02T00:00:00Z", decisions: [],
    checks: [{ group: "Ledger", status: "pass", checked: 100, count: 0 },
      { group: "History", status: "unknown", checked: 0, count: 0 }],
    issues: Array.from({length: 501}, (_, i) => ({group: "Payment", title: "Payment " + i, records: [{id: i+1}]})),
  }),
}));

it("shows passing and unverified checks alongside all issues and exact evidence links", async () => {
  vi.stubGlobal("IS_REACT_ACT_ENVIRONMENT", true);
  const host = document.createElement("div");
  const root = createRoot(host);
  const client = new QueryClient();
  try {
    await act(async () => root.render(<QueryClientProvider client={client}><DataHealthPage /></QueryClientProvider>));
    await act(async () => { await new Promise(resolve => setTimeout(resolve, 20)); });
    expect(host.textContent).toContain("All open issues (501)");
    expect(host.textContent).toContain("✓ Passed");
    expect(host.textContent).toContain("○ Unverified");
    const click = (label: string) => act(() => {
      Array.from(host.querySelectorAll("button")).find(b => b.textContent?.includes(label))!.click();
    });
    await click("Next");
    expect(host.querySelector('a[href$="transactionId=26"]')).toBeTruthy();
    await click("Ledger");
    expect(host.textContent).toContain("No entries");
    await click("All open");
    expect(host.textContent).toContain("Page 1 of 21");
  } finally {
    await act(async () => root.unmount());
    client.clear();
    vi.unstubAllGlobals();
  }
});
