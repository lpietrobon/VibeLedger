import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { getInvestmentPerformance, reviewInvestmentActivity, reviewInvestmentTransfer, undoInvestmentDecision } from "@/lib/api/client";
import { formatCurrency, formatDate } from "@/lib/format";
import { KpiCard } from "./KpiCard";
import { Section } from "./Section";

type Props = { accountId: string; taxFilter: string; startDate: string; endDate: string };
const money = (value: number | null) => value == null ? "Unavailable" : formatCurrency(value);
const labels = {deposit: "Deposit", withdrawal: "Withdrawal", internal: "Stayed in this account"};

export function InvestmentPerformance({accountId, taxFilter, startDate, endDate}: Props) {
  const client = useQueryClient();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const query = useQuery({
    queryKey:["investments-performance", taxFilter, accountId, startDate, endDate],
    queryFn:() => getInvestmentPerformance({taxFilter, accountIds:accountId ? [Number(accountId)] : null,
      startDate:startDate || undefined, endDate:endDate || undefined}),
  });
  const data = query.data;
  async function decide(action: () => Promise<unknown>) {
    setBusy(true); setError("");
    try { await action(); await client.invalidateQueries({queryKey:["investments-performance"]}); }
    catch (err) { setError(err instanceof Error ? err.message : "Review could not be saved."); await client.invalidateQueries({queryKey:["investments-performance"]}); }
    finally { setBusy(false); }
  }
  return <Section title="Contributions and investment gain" className="mt-4">
    {query.isLoading ? <p role="status">Loading investment performance…</p> : null}
    {query.isError ? <p role="alert">Investment performance could not be loaded: {query.error.message}</p> : null}
    {data ? <>
      <p className="mb-3 text-sm text-muted-foreground">{data.qualification}</p>
      <p className="mb-3 text-xs text-muted-foreground">These are unverified estimates, not a tax report or proof of complete investment history. A matching bank-side transfer may still appear in Spending until reconciled there.</p>
      {data.flow_start_date && data.flow_end_date ? <p className="mb-3 text-xs text-muted-foreground">Activity window: {formatDate(data.flow_start_date)} to {formatDate(data.flow_end_date)}.</p> : null}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <KpiCard label="Reported deposits" value={money(data.deposits)} tone="income" />
        <KpiCard label="Reported withdrawals" value={money(data.withdrawals)} tone="spend" />
        <KpiCard label="Reported net added" value={money(data.net_contributions)} tone="net" />
        <KpiCard label="Estimated gain" value={money(data.gain)} tone="income" />
      </div>
      {data.start_date && data.end_date ? <p className="mt-2 text-xs text-muted-foreground">Gain compares observed values from {formatDate(data.start_date)} to {formatDate(data.end_date)}. Net added within those observation dates: {money(data.gain_net_contributions)}.</p> : null}
      {data.reasons.length ? <ul className="mt-3 list-disc pl-5 text-sm">{data.reasons.map(reason => <li key={reason}>{reason}</li>)}</ul> : null}
      {error ? <p role="alert" className="mt-3 text-sm text-red-700">{error}</p> : null}
      {data.transfer_suggestions.length ? <div className="mt-4"><h3 className="font-medium">Possible transfers between investment accounts</h3><p className="mb-2 text-xs text-muted-foreground">Confirm only if these are the same movement. Different amounts remain in the gain estimate.</p>
        <ul className="space-y-3">{data.transfer_suggestions.map(pair => <li key={`${pair.outgoing_id}-${pair.incoming_id}`} className="rounded border border-border p-3 text-sm">
          <p>{pair.outgoing_account}: {formatDate(pair.outgoing_date)} · {money(pair.outgoing_amount)} out → {pair.incoming_account}: {formatDate(pair.incoming_date)} · {money(pair.incoming_amount)} in</p>
          <div className="mt-2 flex gap-3"><button className="underline" disabled={busy} onClick={() => void decide(() => reviewInvestmentTransfer(data.revision,pair.outgoing_id,pair.incoming_id,"same_transfer"))}>Same transfer</button><button className="underline" disabled={busy} onClick={() => void decide(() => reviewInvestmentTransfer(data.revision,pair.outgoing_id,pair.incoming_id,"separate"))}>Separate movements</button></div>
        </li>)}</ul>{data.transfer_suggestions_truncated ? <p className="mt-2 text-xs">Only the first 100 suggestions are shown. Review these to see more.</p> : null}
      </div> : null}
      {data.transfer_decisions.length ? <details className="mt-4 text-sm"><summary className="cursor-pointer font-medium">Reviewed transfers ({data.transfer_decisions.length})</summary>
        <ul>{data.transfer_decisions.map(pair => <li key={pair.id} className="mt-2">{pair.outgoing_account} {formatDate(pair.outgoing_date)} {money(pair.outgoing_amount)} → {pair.incoming_account} {formatDate(pair.incoming_date)} {money(pair.incoming_amount)} · {pair.decision === "same_transfer" ? "Same transfer" : "Separate"}{pair.stale ? " · Changed; review again" : ""} <button className="ml-2 underline" disabled={busy} onClick={() => void decide(() => undoInvestmentDecision(data.revision,"transfer",pair.id))}>Undo</button></li>)}</ul>
      </details> : null}
      {data.activity.length ? <details className="mt-4 text-sm"><summary className="cursor-pointer font-medium">Review underlying activity ({data.activity.length})</summary>
        <p className="mt-2 text-xs text-muted-foreground">Deposit or withdrawal means money entering or leaving the connected investment accounts. Use the provider record below to decide; no new amounts are requested.</p>
        <ul>{data.activity.map(row => <li key={row.id} className="border-b border-border py-3">
          <p>{formatDate(row.date)} · {row.account_name} · {row.name} · {row.type}{row.subtype ? ` / ${row.subtype}` : ""} · {row.currency === "USD" ? money(row.amount) : `${row.amount} ${row.currency ?? "currency unknown"}`} · {row.decision_stale ? "Changed; review again" : row.classification.replaceAll("_", " ")}</p>
          {row.reviewable ? <div className="mt-1 flex flex-wrap gap-3">{row.allowed_classifications.map(choice => <button key={choice} className="underline" disabled={busy} onClick={() => void decide(() => reviewInvestmentActivity(data.revision,row.id,choice))}>{labels[choice]}</button>)}</div> : null}
          {row.decision_id && row.can_undo_decision ? <button className="mt-1 underline" disabled={busy} onClick={() => void decide(() => undoInvestmentDecision(data.revision,"activity",row.decision_id!))}>Undo classification</button> : null}
          {!row.can_undo_decision ? <p className="text-xs text-muted-foreground">Undo the related transfer decision to change this classification.</p> : null}
        </li>)}</ul>
      </details> : null}
    </> : null}
  </Section>;
}
