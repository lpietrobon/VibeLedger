import type { ReportingScope } from "@/lib/api/types";

export function PaymentNotice({scope}: {scope: ReportingScope}) {
  if (!scope?.unresolvedCount) return null;
  const params = new URLSearchParams({query: "is:card-payment-review"});
  if (scope.startDate && scope.endDate) {
    params.set("startDate", scope.startDate);
    params.set("endDate", scope.endDate);
  }
  const base = import.meta.env.BASE_URL.replace(/\/+$/, "");
  return <aside className="mb-3 rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950">
    <strong>Provisional totals</strong> · {scope.unresolvedCount} unresolved card payments excluded.
    {" "}${scope.unresolvedOutgoing?.toFixed(2)} outgoing · ${scope.unresolvedIncoming?.toFixed(2)} incoming.
    {" "}<a className="underline" href={base + "/transactions?" + params}>Inspect entries</a>
    {" · "}<a className="underline" href={base + "/data-health"}>Resolve in Data Health</a>
  </aside>;
}
