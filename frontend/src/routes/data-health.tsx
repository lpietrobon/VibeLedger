import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AppShell } from "@/components/layout/AppShell";
import { jsonFetch } from "@/lib/api/client";
import { invalidateLedger } from "@/lib/api/cache";

const base = import.meta.env.BASE_URL.replace(/\/+$/, "");
const states = {
  consistent: ["≈ Consistent", "text-sky-700"],
  pass: ["✓ Passed", "text-emerald-700"],
  review: ["● Review", "text-amber-700"],
  error: ["! Failed", "text-red-700"],
  unknown: ["○ Unverified", "text-muted-foreground"],
};
type Check = { group: string; status: keyof typeof states; checked: number; count: number };
type Evidence = { id: number; date?: string; account: string; name: string; amount: number;
  currency?: string; spend: number; income: number };
type Issue = { group: string; title: string; records: Evidence[]; payment?: number;
  retry?: number; match?: number; pair?: number; link?: string; undo?: number; severity: string };
type BalanceCheck = { account_id: number; account: string; reason: string; start?: string; end?: string;
  balance_change?: number; posted_change?: number; difference?: number };
type Report = { balance_checks?: BalanceCheck[]; revision: number; checks: Check[]; issues: Issue[]; decisions: Issue[]; checked_at: string };
const action = "rounded-md border bg-background px-3 py-2 text-xs font-medium hover:bg-secondary disabled:opacity-50";
export default function DataHealthPage() {
  const client = useQueryClient();
  const report = useQuery({queryKey: ["data-health"], queryFn: () => jsonFetch<Report>("/analytics/data-health"),
    refetchOnMount: "always", retry: false});
  const [filter, setFilter] = useState("");
  const [page, setPage] = useState(0);
  const select = (value: string) => { setFilter(value); setPage(0); };
  const update = useMutation({mutationFn: (fn: () => Promise<unknown>) => fn(),
    onSettled: () => invalidateLedger(client)});
  const data = report.data;
  const send = (path: string, method: string, body: object) =>
    jsonFetch(path, undefined, { method, headers: {"X-Ledger-Revision": String(data?.revision), "Content-Type": "application/json"}, body: JSON.stringify(body) });
  const classify = (id: number, payment_kind: string) =>
    send(`/transactions/${id}/annotation`, "PATCH", { payment_kind });
  
  const rows = filter === "decisions" ? data?.decisions ?? [] :
    data?.issues.filter(i => !filter || i.group === filter) ?? [];
  const current = Math.min(page, Math.max(0, Math.ceil(rows.length / 25) - 1));
  const busy = update.isPending || report.isFetching || report.isError || report.isPaused;
  return <AppShell>
    <div className="mx-auto max-w-5xl space-y-5">
      <header className="flex items-center justify-between gap-3">
        <div><h1 className="text-2xl font-semibold tracking-tight">Data Health</h1>
          <p className="text-sm text-muted-foreground">All accounts · All dates</p></div>
        <button className={action} disabled={report.isFetching} onClick={() => report.refetch()}>Check again</button>
      </header>
      {report.isFetching && <p role="status">Checking ledger…</p>}
      {(report.isError || report.isPaused) && <p role="alert">Checks unavailable. Reconnect and try again.</p>}
      {update.isError && <p role="alert">Could not save. {update.error.message} Review the latest evidence.</p>}
      {data && !report.isError && !report.isPaused && <>
        <p className="text-sm">Checked {new Date(data.checked_at).toLocaleString()}. Passing checks cover recorded data only.
          Plaid snapshots may have different cutoffs from posted transactions.</p>
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {data.checks.map(c => <button key={c.group} onClick={() => select(c.group)}
            aria-pressed={filter === c.group} className="rounded-xl border p-4 text-left hover:bg-secondary aria-pressed:ring-2">
            <span className={"block text-xs font-semibold " + states[c.status][1]}>{states[c.status][0]}</span>
            <span className="block py-1 text-sm font-medium">{c.group}</span>
            <span className="text-xs text-muted-foreground">{c.checked} checked · {c.count} open</span>
          </button>)}
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <button className={action} aria-pressed={!filter} onClick={() => select("")}>All open issues ({data.issues.length})</button>
          <button className={action} onClick={() => select("decisions")}>Payment decisions ({data.decisions.length})</button>
          <a className="text-sm underline" href={base + "/transfers"}>Manage transfers</a>
        </div>
        <h2 className="font-semibold">{filter === "decisions" ? "Payment decisions" : filter || "Open issues"} · {rows.length}</h2>
        {filter === "Balance changes" && <section className="space-y-3 rounded-lg border p-4 text-sm">
          <p>Observed changes across successful syncs, in USD. Deposits increase cash and purchases increase card debt.
            Transfers count on each account. Pending transactions are excluded.</p>
          <p className="text-muted-foreground">Balances may be cached. Equal changes cannot prove that all
            transactions arrived. Missing offsetting entries can cancel out.</p>
          {data.balance_checks?.map(r => <div key={r.account_id} className="border-t pt-2">
            <strong>{r.account}</strong> · {r.reason}
            {r.start && r.end && <>
              <p className="text-xs">{new Date(r.start).toLocaleString()} – {new Date(r.end).toLocaleString()}</p>
              <p className="tabular-nums">Balance ${r.balance_change?.toFixed(2)} · Posted ${r.posted_change?.toFixed(2)}
                {" · "}Difference ${r.difference?.toFixed(2)}</p>
            </>}
          </div>)}
        </section>}
        {!rows.length && filter !== "Balance changes" && <p>No entries in this view.</p>}
        {rows.slice(current * 25, current * 25 + 25).map((i, n) => {
          const id = i.payment;
          const match = i.match;
          const pair = i.pair;
          const undo = i.undo;
          return <article key={n} className="space-y-2 rounded-xl border p-4 text-sm">
            <h3 className="font-medium">{i.severity === "error" && "Failed · "}{i.title}</h3>
            {i.records.map(r => <a key={r.id} href={base + "/transactions?transactionId=" + r.id}
              className="block rounded-md bg-secondary/50 p-3 hover:underline">
              {r.date ? <>{r.date} · {r.account} · {r.name}
                <span className="block text-xs">{r.currency || "Currency unknown"} {Math.abs(r.amount).toFixed(2)}
                {r.amount > 0 ? " outgoing" : " incoming"} · Spend {r.spend.toFixed(2)} · Income {r.income.toFixed(2)}</span>
              </> : "Inspect transaction " + r.id}</a>)}
            <fieldset disabled={busy} className="flex flex-wrap gap-2">
              {i.retry && <button className={action} onClick={() => {
                if (window.confirm("Retry removal? This deletes the connection and its local history.")) {
                  update.mutate(() => send(`/items/${i.retry}/remove`, "POST", {}));
                }
              }}>Retry removal</button>}
              {i.link && <a className={action} href={base + i.link}>Inspect details</a>}
              {pair && <>
                <button className={action} onClick={() => update.mutate(() => send(`/transfers/${pair}/confirm`, "POST", {}))}>Confirm transfer</button>
                <button className={action} onClick={() => update.mutate(() => send(`/transfers/${pair}`, "DELETE", {}))}>Reject match</button>
              </>}
              {id && <>
                {match && <button className={action} onClick={() => update.mutate(() =>
                  send("/transfers", "POST", {txn_a_id: id, txn_b_id: match}))}>Pair these payments</button>}
                <button className={action} onClick={() => update.mutate(() => classify(id, "own"))}>Own payment · exclude first entry</button>
                <button className={action} onClick={() => update.mutate(() => classify(id, "external"))}>External · count first entry</button>
              </>}
              {undo && <button className={action} onClick={() => update.mutate(() => classify(undo, "auto"))}>Undo decision</button>}
            </fieldset>
          </article>;
        })}
        {rows.length > 25 && <div className="flex items-center gap-4 text-sm">
          <button className={action} disabled={!current} onClick={() => setPage(current - 1)}>Previous</button>
          Page {current + 1} of {Math.ceil(rows.length / 25)}
          <button className={action} disabled={(current + 1) * 25 >= rows.length} onClick={() => setPage(current + 1)}>Next</button>
        </div>}
      </>}
    </div>
  </AppShell>;
}
