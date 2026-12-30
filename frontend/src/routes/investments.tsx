import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { AppShell, appHref } from "@/components/layout/AppShell";
import { DateRangeSelector } from "@/components/finance/DateRangeSelector";
import { initialDateSelection } from "@/lib/dateRange";
import { Section } from "@/components/finance/Section";
import { KpiCard } from "@/components/finance/KpiCard";
import { InvestmentAllocation } from "@/components/finance/InvestmentAllocation";
import { InvestmentActivity } from "@/components/finance/InvestmentActivity";
import { InvestmentPerformance } from "@/components/finance/InvestmentPerformance";
import { getInvestmentSummary } from "@/lib/api/client";
import { formatCurrency, formatDate } from "@/lib/format";

function securityType(value: string | null | undefined) {
  const normalized = value?.trim().toLowerCase().replace(/[_-]+/g, " ");
  const labels: Record<string, string> = {
    equity: "Stock", bond: "Bond", "fixed income": "Fixed income", cash: "Cash",
    etf: "ETF", "mutual fund": "Mutual fund", "money market": "Money market fund",
    derivative: "Derivative", loan: "Loan", other: "Other",
  };
  return normalized ? labels[normalized] ?? normalized.replace(/\b\w/g, character => character.toUpperCase()) : "Unknown";
}

function holdingMoney(value: number | null | undefined, currency: string | null) {
  if (value == null) return "Unavailable";
  if (currency === "USD") return formatCurrency(value);
  return `${value.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} ${currency ?? "(currency unknown)"}`;
}

export default function InvestmentsPage() {
  const [taxFilter, setTaxFilter] = useState("all");
  const [accountId, setAccountId] = useState("");
  const [historyRange, setHistoryRange] = useState(() => initialDateSelection("all"));
  const { startDate: rangeStart, endDate: rangeEnd } = historyRange;
  const catalog = useQuery({
    queryKey: ["investments-summary", taxFilter, "", "", ""],
    queryFn: () => getInvestmentSummary({ taxFilter }),
  });
  const query = useQuery({
    queryKey: ["investments-summary", taxFilter, accountId, rangeStart, rangeEnd],
    queryFn: () => getInvestmentSummary({
      taxFilter,
      accountIds: accountId ? [Number(accountId)] : null,
      startDate: rangeStart || undefined,
      endDate: rangeEnd || undefined,
    }),
  });
  const data = query.data;
  const scoped = taxFilter !== "all" || Boolean(accountId);
  const controlClass = "min-w-0 w-full rounded-md border border-input bg-background px-2 py-1";

  return <AppShell>
    <div className="mb-4"><h1 className="text-xl font-semibold tracking-tight">Investments</h1><p className="text-sm text-muted-foreground">Observed account values, holdings, and provider-reported activity.</p></div>
    <div className="mb-4 grid grid-cols-2 gap-3 lg:max-w-xl">
      <label className="grid min-w-0 gap-1 text-sm">
        Investment scope
        <select aria-label="Investment tax scope" value={taxFilter} onChange={event => {
          setTaxFilter(event.target.value);
          setAccountId("");
        }} className={controlClass}>
          <option value="all">All investments</option>
          <option value="taxable">Taxable</option>
          <option value="tax-deferred">Tax-deferred</option>
          <option value="roth">Roth</option>
        </select>
      </label>
      <label className="grid min-w-0 gap-1 text-sm">
        Account
        <select aria-label="Investment account" value={accountId} onChange={event => setAccountId(event.target.value)} className={controlClass}>
          <option value="">All accounts</option>
          {catalog.data?.accounts.map(account => (
            <option key={account.account_id} value={account.account_id}>{account.name}</option>
          ))}
        </select>
      </label>
    </div>
    {taxFilter === "taxable" ? <p className="mb-4 text-sm text-muted-foreground">Taxable uses the account subtype reported by your institution. Accounts with unknown treatment appear under All investments.</p> : null}
    <div className="mb-4 space-y-2">
      <DateRangeSelector value={historyRange} onChange={setHistoryRange} allowAll allowComparison={false}
        presets={["last-365", "current-year", "custom"]} allLabel="Since tracked" />
    </div>
    {query.isLoading ? <p role="status" className="mb-4 text-sm">Loading investments…</p> : null}
    {query.isError ? <p role="alert" className="mb-4 rounded-md border border-red-300 bg-red-50 p-3 text-sm">Investment data could not be loaded: {query.error.message}</p> : null}
    {data?.state === "not_connected" ? (
      <section className="rounded-lg border border-border bg-card p-6">
        <h2 className="font-semibold">{scoped ? "No investment accounts match this selection" : "No investment accounts connected"}</h2>
        {!scoped ? <a className="mt-4 inline-block underline" href={appHref("/accounts")}>Go to Accounts</a> : null}
      </section>
    ) : null}
    {data?.state === "empty" ? <p className="rounded-lg border border-border bg-card p-6 text-sm">No observed valuation is available for the selected dates. This is not a zero balance.</p> : null}
    {data?.state === "available" ? <>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3"><KpiCard label="Total observed value" value={data.total_value == null ? "Unavailable" : formatCurrency(data.total_value, { compact: true })} tone="net" /></div>
      <p className="mt-3 text-xs text-muted-foreground">As of {data.as_of.observed_at ? formatDate(data.as_of.observed_at.slice(0, 10)) : "unknown"} · {data.as_of.provenance ?? "missing"} · {data.completeness} · {data.history_coverage} · effective {data.effective_range.start_date ?? "since tracked"} to {data.effective_range.end_date ?? "latest"} · observed {data.first_observed_date ?? "unknown"} to {data.last_observed_date ?? "unknown"}</p>
      <p className="mt-1 text-xs text-muted-foreground">
        Portfolio totals require supported USD valuations. Duplicate-account coverage: {data.duplicate_account_coverage}.
      </p>
      {data.snapshot_start_date && data.snapshot_end_date && data.snapshot_start_date !== data.snapshot_end_date ? (
        <p className="mt-1 text-xs text-muted-foreground">Account values use each account’s latest observation in the selected dates, from {formatDate(data.snapshot_start_date)} to {formatDate(data.snapshot_end_date)}.</p>
      ) : null}
      <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2"><Section title="Accounts"><ul className="divide-y divide-border">{data.accounts.map(a => <li key={a.account_id} className="flex justify-between gap-3 py-3"><span><span className="block text-sm font-medium">{a.name}</span><span className="text-xs text-muted-foreground">{a.subtype ?? "investment"} · {a.freshness} · {a.coverage}</span></span><span className="text-sm font-semibold">{holdingMoney(a.value, a.currency)}</span></li>)}</ul></Section><Section title="Holdings">{data.holdings.length === 0 ? <p className="text-sm text-muted-foreground">Holdings are unavailable for these observations.</p> : <><p className="mb-2 text-xs text-muted-foreground">Cost basis is the provider-reported total for each holding, not per share or lifetime contributions. Fund types do not describe underlying asset allocation.</p><div className="overflow-x-auto"><table className="w-full text-left text-sm"><caption className="sr-only">Observed investment holdings</caption><thead><tr><th className="py-2">Security</th><th className="py-2">Type</th><th className="py-2">Value</th><th className="py-2">Cost basis</th><th className="py-2">Observed</th></tr></thead><tbody>{data.holdings.map(h => <tr key={`${h.account_id}-${h.security_id}`} className="border-t border-border"><td className="py-2 pr-3"><span className="block font-medium">{h.name || h.ticker_symbol || "Unnamed security"}</span>{h.name && h.ticker_symbol ? <span className="block text-xs text-muted-foreground">{h.ticker_symbol}</span> : null}<span className="block text-xs text-muted-foreground">{data.accounts.find(a => a.account_id === h.account_id)?.name ?? "Account unavailable"}</span></td><td className="py-2 pr-3">{securityType(h.security_type)}</td><td className="py-2 pr-3">{holdingMoney(h.value, h.currency)}</td><td className="py-2 pr-3">{holdingMoney(h.cost_basis, h.currency)}</td><td className="py-2">{h.observed_at ? formatDate(h.observed_at.slice(0, 10)) : "—"}</td></tr>)}</tbody></table></div></>}</Section></div>
      <InvestmentAllocation data={data} />
      <Section title="Observed value history" className="mt-4"><div className="overflow-x-auto"><table className="w-full text-left text-sm"><caption className="sr-only">Observed value history; exact dates and provenance</caption><thead><tr><th className="py-2">Date</th><th className="py-2">Value</th><th className="py-2">Provenance</th></tr></thead><tbody>{data.history.map((h, i) => <tr key={`${h.account_id}-${h.date}-${i}`} className="border-t border-border"><td className="py-2">{h.date}</td><td className="py-2">{holdingMoney(h.value, h.currency)}</td><td className="py-2">{h.provenance}</td></tr>)}</tbody></table></div></Section>
    </> : null}
    {data && data.state !== "not_connected" ? <><InvestmentPerformance accountId={accountId} taxFilter={taxFilter} startDate={rangeStart ?? ""} endDate={rangeEnd ?? ""} /><InvestmentActivity accountId={accountId} taxFilter={taxFilter} startDate={rangeStart ?? ""} endDate={rangeEnd ?? ""} /></> : null}
  </AppShell>;
}
