import { lazy, Suspense } from "react";
import { trackLedger } from "@/lib/api/revision";
import { jsonFetch } from "@/lib/api/client";
import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";

const HealthPage = lazy(() => import("@/routes/data-health"));
const AccountsPage = lazy(() => import("@/routes/accounts"));
const AddAccountPage = lazy(() => import("@/routes/add-account"));
const InsightsPage = lazy(() => import("@/routes/insights"));
const InvestmentsPage = lazy(() => import("@/routes/investments"));
const MorePage = lazy(() => import("@/routes/more"));
const OverviewPage = lazy(() => import("@/routes/index"));
const RecurringPage = lazy(() => import("@/routes/recurring"));
const RulesPage = lazy(() => import("@/routes/rules"));
const SpendingPage = lazy(() => import("@/routes/spending"));
const TransactionsPage = lazy(() => import("@/routes/transactions"));
const TransfersPage = lazy(() => import("@/routes/transfers"));

const queryClient = new QueryClient();
trackLedger(queryClient);

function LedgerMonitor() {
  const probe = useQuery({
    queryKey: ["ledger-revision"],
    queryFn: () => jsonFetch<{revision: number}>("/ledger/revision"),
    refetchInterval: 60_000,
    refetchOnWindowFocus: "always",
    refetchOnReconnect: "always",
    retry: 1,
  });
  if (!probe.isError && !probe.isPaused) return null;
  return <div role="alert" className="bg-amber-50 px-4 py-2 text-center text-sm text-amber-950">
    Cannot verify the current ledger. Figures may be stale.{" "}
    <button className="underline" onClick={() => probe.refetch()}>Retry</button>
  </div>;
}

function currentPath() {
  const basePath = import.meta.env.BASE_URL.replace(/\/+$/, "");
  let pathname = window.location.pathname;
  if (basePath && pathname.startsWith(basePath)) {
    pathname = pathname.slice(basePath.length) || "/";
  }
  return pathname.replace(/\/+$/, "") || "/";
}

const ROUTES: Record<string, React.ComponentType> = {
  "/": SpendingPage,
  "/spending": SpendingPage,
  "/overview": InvestmentsPage,
  "/review": OverviewPage,
  "/investments": InvestmentsPage,
  "/transactions": TransactionsPage,
  "/accounts": AccountsPage,
  "/data-health": HealthPage,
  "/more": MorePage,
  "/rules": RulesPage,
  "/transfers": TransfersPage,
  "/recurring": RecurringPage,
  "/add-account": AddAccountPage,
  "/insights": InsightsPage,
};

export default function App() {
  const Page = ROUTES[currentPath()] ?? OverviewPage;

  return (
    <QueryClientProvider client={queryClient}>
      <LedgerMonitor />
      <Suspense fallback={<div className="min-h-screen bg-background" />}>
        <Page />
      </Suspense>
    </QueryClientProvider>
  );
}
