import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { fetchInvestmentHistory, getInvestmentActivity } from "@/lib/api/client";
import { formatDate } from "@/lib/format";
import { Section } from "./Section";

type Props = { accountId: string; taxFilter: string; startDate: string; endDate: string };

function money(value: number | null, currency: string | null) {
  if (value == null) return "—";
  if (currency === "USD") return new Intl.NumberFormat("en-US", {style:"currency", currency:"USD", minimumFractionDigits:2, maximumFractionDigits:8}).format(value);
  return `${value.toLocaleString("en-US", { maximumFractionDigits: 8 })} ${currency ?? "(currency unknown)"}`;
}

export function InvestmentActivity({ accountId, taxFilter, startDate, endDate }: Props) {
  const [tradesOnly, setTradesOnly] = useState(false);
  const [offset, setOffset] = useState(0);
  const [fetching, setFetching] = useState(false);
  const [message, setMessage] = useState("");
  const client = useQueryClient();
  useEffect(() => { setOffset(0); }, [accountId, taxFilter, startDate, endDate, tradesOnly]);
  const query = useQuery({
    queryKey: ["investments-activity", accountId, taxFilter, startDate, endDate, tradesOnly, offset],
    queryFn: () => getInvestmentActivity({
      accountIds: accountId ? [Number(accountId)] : null, taxFilter,
      startDate: startDate || undefined, endDate: endDate || undefined, tradesOnly, offset,
    }),
  });
  const data = query.data;
  async function fetchHistory() {
    setFetching(true); setMessage("");
    try {
      const result = await fetchInvestmentHistory({accountIds:accountId ? [Number(accountId)] : null,taxFilter});
      setMessage(result.status === "success" ? "History requested from Plaid. Older records may take time to become available; try again later if needed." : result.status === "no_items" ? "No active investment connections matched this selection." : "Some investment connections could not be refreshed. Previous records are retained.");
      await Promise.all(["investments-activity", "investments-summary", "investments-performance"].map(key => client.invalidateQueries({queryKey:[key]})));
    } catch (err) { setMessage(err instanceof Error ? err.message : "History could not be requested."); }
    finally { setFetching(false); }
  }
  return <Section title="Investment activity" className="mt-4">
    <p className="mb-3 text-xs text-muted-foreground">Provider-reported trades and other activity. History depends on what Plaid and your institution supplied; it may be incomplete. Positive amounts generally debit the account, such as a purchase; negative amounts generally credit it, such as a sale.</p>
    <p className="mb-2 text-xs text-muted-foreground">Daily collection requests recent activity. To request older available history, refresh the selected investment connections; other accounts at the same institution may also be refreshed.</p>
    <button type="button" className="mb-2 text-sm underline disabled:opacity-40" disabled={fetching} onClick={() => void fetchHistory()}>{fetching ? "Requesting history…" : "Fetch available history"}</button>
    {message ? <p role="status" className="mb-2 text-sm">{message}</p> : null}
    {data?.coverage?.length ? <details className="mb-3 text-xs text-muted-foreground"><summary className="cursor-pointer">Most recent requests by account</summary>
      <ul className="mt-1 space-y-1">{data.coverage.map(account => <li key={account.account_id}>{account.account_name}: {account.requested_start_date && account.requested_end_date ? `${formatDate(account.requested_start_date)} to ${formatDate(account.requested_end_date)}` : "No successful request"} · {account.sync_status}{!account.in_latest_response ? " · absent from last response" : ""}</li>)}</ul>
      <p className="mt-1">Request dates do not establish that all activity was returned.</p>
    </details> : null}
    <label className="mb-3 block text-sm"><input type="checkbox" checked={tradesOnly} onChange={event => setTradesOnly(event.target.checked)} /> Trades only (buys and sells)</label>
    {query.isLoading ? <p role="status">Loading activity…</p> : null}
    {query.isError ? <p role="alert">Investment activity could not be loaded: {query.error.message}</p> : null}
    {data && data.items.length === 0 ? <p className="text-sm text-muted-foreground">No retrieved investment activity matches this selection.</p> : null}
    {data && data.items.length > 0 ? <>
      <div className="overflow-x-auto"><table className="w-full text-left text-sm">
        <caption className="sr-only">Provider-reported investment activity</caption>
        <thead><tr><th className="py-2 pr-3">Date</th><th className="pr-3">Account</th><th className="pr-3">Activity</th><th className="pr-3">Security</th><th className="pr-3">Quantity</th><th className="pr-3">Price</th><th className="pr-3">Fees</th><th>Amount</th></tr></thead>
        <tbody>{data.items.map(row => <tr key={row.id} className="border-t border-border">
          <td className="py-2 pr-3 whitespace-nowrap">{formatDate(row.date)}</td>
          <td className="pr-3">{row.account_name}</td>
          <td className="pr-3"><span className="block font-medium">{row.name || row.type}</span><span className="text-xs text-muted-foreground">{row.type}{row.subtype && row.subtype !== row.type ? ` · ${row.subtype}` : ""}{row.status ? ` · ${row.status}` : ""}</span></td>
          <td className="pr-3">{row.security_name || row.ticker_symbol || "—"}{row.security_name && row.ticker_symbol ? <span className="block text-xs text-muted-foreground">{row.ticker_symbol}</span> : null}</td>
          <td className="pr-3">{row.quantity == null ? "—" : row.quantity.toLocaleString("en-US", { maximumFractionDigits: 8 })}</td>
          <td className="pr-3">{money(row.price, row.currency)}</td><td className="pr-3">{money(row.fees, row.currency)}</td><td>{money(row.amount, row.currency)}</td>
        </tr>)}</tbody>
      </table></div>
      <div className="mt-3 flex items-center gap-3 text-sm"><span>{offset + 1}–{offset + data.items.length} of {data.total}</span>
        <button type="button" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - data.limit))} className="underline disabled:opacity-40">Previous</button>
        <button type="button" disabled={!data.has_more} onClick={() => setOffset(offset + data.limit)} className="underline disabled:opacity-40">Next</button>
      </div>
    </> : null}
  </Section>;
}
