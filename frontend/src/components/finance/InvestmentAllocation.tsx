import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import type { InvestmentSummary } from "@/lib/api/types";
import { jsonBody, jsonFetch } from "@/lib/api/client";
import { formatCurrency } from "@/lib/format";
import { Section } from "./Section";

const categories = ["stocks", "bonds", "cash", "other", "unknown"] as const;
type Row = NonNullable<InvestmentSummary["allocation"]>["holdings"][number];

function ExposureEditor({ row, name }: { row: Row; name: string }) {
  const client = useQueryClient();
  const [values, setValues] = useState(() => Object.fromEntries(categories.map(k => [k, String(row.weights[k])])));
  const [source, setSource] = useState(row.source ?? "");
  const [asOf, setAsOf] = useState(row.as_of ?? "");
  const [message, setMessage] = useState("");
  async function save(event: React.FormEvent) {
    event.preventDefault();
    setMessage("");
    try {
      await jsonFetch(`/investments/securities/${encodeURIComponent(row.security_id)}/exposure`, undefined,
        jsonBody("PUT", { ...Object.fromEntries(categories.map(k => [k, Number(values[k])])), source, as_of: asOf }));
      await client.invalidateQueries({ queryKey: ["investments-summary"] });
      setMessage("Saved");
    } catch (error) { setMessage(error instanceof Error ? error.message : "Could not save exposure"); }
  }
  return <details className="border-t border-border py-2"><summary className="cursor-pointer">{name} · {formatCurrency(row.value)} · {row.source ?? "unclassified"}{row.as_of ? ` · source dated ${row.as_of}` : ""}</summary>
    <form onSubmit={save} className="grid grid-cols-2 gap-2 py-2 text-sm">
      {categories.map(key => <label key={key} className="capitalize">{key} % <input className="w-full rounded border border-input bg-background px-2" type="number" min="0" max="100" step="0.0001" required value={values[key]} onChange={e => setValues({...values, [key]: e.target.value})} /></label>)}
      <label>Source <input className="w-full rounded border border-input bg-background px-2" required maxLength={255} value={source} onChange={e => setSource(e.target.value)} /></label>
      <label>Source date <input className="w-full rounded border border-input bg-background px-2" type="date" required value={asOf} onChange={e => setAsOf(e.target.value)} /></label>
      <button className="rounded border border-input px-2 py-1" type="submit">Save exposure</button><p role="status">{message}</p>
    </form>
  </details>;
}

export function InvestmentAllocation({data}: {data: InvestmentSummary}) {
  const allocation = data.allocation;
  if (!allocation) return null;
  return <Section title="Investment allocation" className="mt-4">
    <p className="mb-2 text-sm">Based on observed USD holdings. Coverage is {allocation.coverage}. Unclassified holdings remain in Unknown. {allocation.excluded_holdings ? `${allocation.excluded_holdings} holdings have unsupported or missing values.` : ""}</p>
    <table className="w-full text-left text-sm"><thead><tr><th>Exposure</th><th>Value</th><th>Share of valued holdings</th></tr></thead><tbody>{categories.map(k => <tr key={k} className="border-t border-border"><td className="capitalize">{k}</td><td>{formatCurrency(allocation.amounts[k])}</td><td>{allocation.weights[k] == null ? "Unavailable" : `${(allocation.weights[k]! * 100).toFixed(1)}%`}</td></tr>)}</tbody></table>
    <h3 className="mt-4 font-medium">Classify holdings</h3><p className="text-sm text-muted-foreground">Enter a sourced split totaling 100%. Changes apply to this security across accounts. A source dated after the observation is not used for that observation.</p>
    {allocation.holdings.map(row => <ExposureEditor key={`${row.account_id}-${row.security_id}-${row.as_of}-${row.source}-${JSON.stringify(row.weights)}`} row={row} name={data.holdings.find(h => h.account_id === row.account_id && h.security_id === row.security_id)?.name ?? row.security_id} />)}
  </Section>;
}
