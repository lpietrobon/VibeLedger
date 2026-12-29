import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { ArrowDownUp, ChartNoAxesCombined, Download, Edit3, SlidersHorizontal, X } from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";
import { DateRangeSelector } from "@/components/finance/DateRangeSelector";
import { initialDateSelection, validateRange } from "@/lib/dateRange";
import type { DateRangeSelection } from "@/lib/dateRange";
import { TransactionTimeline } from "@/components/finance/charts/TransactionTimeline";
import { SearchBar, SearchChips, splitTokens } from "@/components/finance/SearchBar";
import { TransactionRow } from "@/components/finance/TransactionRow";
import { AnnotationSheet, BatchAnnotationSheet } from "@/components/finance/AnnotationSheet";
import { Sheet } from "@/components/layout/Sheet";
import {
  CATEGORIES,
  CATEGORY_GROUPS,
  getTransactions,
  getDuplicateCorrections,
  createDuplicateCorrection,
  reverseDuplicateCorrection,
  patchTransactionAnnotation,
  patchTransactionAnnotations,
} from "@/lib/api/client";
import type { DuplicateCorrection, Transaction } from "@/lib/api/types";
import { formatCurrency, formatDate } from "@/lib/format";
import { useAccountScope } from "@/lib/accountScope";
import { downloadTransactionCsv } from "@/lib/transactionCsv";
import { invalidateLedger } from "@/lib/api/cache";

const basePath = import.meta.env.BASE_URL.replace(/\/+$/, "");

type AttentionFilter = "unreviewed" | "uncategorized" | "refunds";
const FILTER_LABEL: Record<AttentionFilter, string> = {
  unreviewed: "Unreviewed",
  uncategorized: "Uncategorized",
  refunds: "Likely refunds",
};

/** Overview's counts are whole-ledger, so these have to filter server-side too —
 *  narrowing a single page client-side hides matches beyond it. */
const FILTER_QUERY: Record<AttentionFilter, string> = {
  unreviewed: "is:unreviewed is:not-transfer",
  uncategorized: "is:uncategorized",
  refunds: "is:likely-refund",
};

const SOURCE_LABEL: Record<string, string> = {
  manual: "Manual",
  refund: "Matched refund",
  rule: "Rule",
  plaid: "Plaid",
  default: "Auto",
};

export default function TransactionsPage() {
  const queryClient = useQueryClient();
  const urlParams = new URLSearchParams(window.location.search);
  const rawFilter = urlParams.get("filter");
  const filter = isAttentionFilter(rawFilter) ? rawFilter : undefined;
  const source = urlParams.get("source");
  const comparison = urlParams.get("comparison");
  const [query, setQuery] = useState(urlParams.get("query") ?? "");
  const [category, setCategory] = useState(urlParams.get("category") ?? "All");
  const [dateRange, setDateRange] = useState<DateRangeSelection>(() => {
    const startDate = urlParams.get("startDate");
    const endDate = urlParams.get("endDate");
    if (startDate !== null || endDate !== null) {
      return { preset: "custom", comparison: "none", startDate: startDate ?? "", endDate: endDate ?? "" };
    }
    return initialDateSelection("all");
  });
  const startDate = dateRange.startDate;
  const endDate = dateRange.endDate;
  const [sort, setSort] = useState(urlParams.get("sort") ?? "date");
  const [order, setOrder] = useState(urlParams.get("order") ?? "desc");
  const [selected, setSelected] = useState<Transaction | null>(null);
  const [selectedIds, setSelectedIds] = useState<Set<number>>(() => new Set());
  const [batchOpen, setBatchOpen] = useState(false);
  const [duplicateDialogOpen, setDuplicateDialogOpen] = useState(false);
  const [canonicalId, setCanonicalId] = useState<number | null>(null);
  const [reverseCorrectionId, setReverseCorrectionId] = useState<number | null>(null);
  const [duplicateError, setDuplicateError] = useState<string | null>(null);
  const [duplicateFeedback, setDuplicateFeedback] = useState<string | null>(null);
  const [onlyUnreviewed, setOnlyUnreviewed] = useState(false);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [searchPending, setSearchPending] = useState(false);
  const applySearch = (next: string) => {
    setQuery(next);
    setSearchPending(false);
  };
  const [timelineOpen, setTimelineOpen] = useState(false);
  const activeFilterCount = splitTokens(query).length + Number(category !== "All")
    + Number(dateRange.preset !== "all") + Number(onlyUnreviewed);
  const [accountIds] = useAccountScope();
  const transactionId = Number(new URLSearchParams(location.search).get("transactionId")) || undefined;
  const limit = filter || startDate || endDate || category !== "All" || query || accountIds || onlyUnreviewed ? 500 : 100;
  const serverQuery = [filter ? FILTER_QUERY[filter] : "", query, onlyUnreviewed ? "is:unreviewed" : ""]
    .filter(Boolean)
    .join(" ");

  const scope = JSON.stringify([accountIds, transactionId, serverQuery, category, startDate, endDate, sort, order]);
  const [pagination, setPagination] = useState({scope, offset: 0});
  const offset = pagination.scope === scope ? pagination.offset : 0;
  const validDateRange = validateRange(dateRange, dateRange.preset === "all");
  const tx = useQuery({
    enabled: validDateRange,
    queryKey: ["all-tx", accountIds, transactionId, serverQuery, category, startDate, endDate, limit, sort, order, offset],
    queryFn: () => getTransactions({
      ...(transactionId ? {transactionId} : accountIds ? {accountIds} : {}), query: serverQuery, category, startDate, endDate, limit, ...(offset ? {offset} : {}),
      sort: sort === "amount" ? "amount" : "date",
      order: order === "asc" ? "asc" : "desc",
    }),
  });

  const duplicateCorrections = useQuery({
    queryKey: ["duplicate-corrections"],
    queryFn: getDuplicateCorrections,
  });

  const activeCorrections = useMemo(
    () => (duplicateCorrections.data?.items ?? []).filter((correction) => correction.status === "active"),
    [duplicateCorrections.data?.items],
  );

  const items = tx.data?.items ?? [];

  const clearFilter = () => {
    window.history.replaceState(null, "", `${basePath}/transactions`);
    window.location.reload();
  };

  const handleSave = async (
    id: number,
    payload: Parameters<typeof patchTransactionAnnotation>[1],
  ) => {
    await patchTransactionAnnotation(id, payload);
    await invalidateLedger(queryClient);
  };

  const selectedCount = selectedIds.size;
  const selectedTransactions = items.filter((item) => selectedIds.has(item.id));
  const duplicateSelectionIssue = duplicateSelectionValidation(selectedTransactions, activeCorrections);
  const allVisibleSelected = items.length > 0 && items.every((t) => selectedIds.has(t.id));

  const toggleSelected = (id: number) => {
    setSelectedIds((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const toggleAllVisible = () => {
    setSelectedIds((current) => {
      const next = new Set(current);
      if (allVisibleSelected) {
        for (const item of items) next.delete(item.id);
      } else {
        for (const item of items) next.add(item.id);
      }
      return next;
    });
  };

  const handleBatchSave = async (
    payload: Parameters<typeof patchTransactionAnnotations>[1],
  ) => {
    const ids = Array.from(selectedIds);
    if (!ids.length) return;
    await patchTransactionAnnotations(ids, payload);
    setSelectedIds(new Set());
    await invalidateLedger(queryClient);
  };

  const openDuplicateDialog = () => {
    if (selectedCount !== 2 || duplicateSelectionIssue) return;
    setCanonicalId(selectedTransactions[0]?.id ?? null);
    setDuplicateError(null);
    setDuplicateFeedback(null);
    setDuplicateDialogOpen(true);
  };

  const handleCreateDuplicateCorrection = async () => {
    if (canonicalId === null || selectedTransactions.length !== 2) return;
    const duplicate = selectedTransactions.find((transaction) => transaction.id !== canonicalId);
    if (!duplicate) return;
    setDuplicateError(null);
    try {
      await createDuplicateCorrection({
        canonicalTransactionId: canonicalId,
        duplicateTransactionId: duplicate.id,
      });
      setDuplicateDialogOpen(false);
      setSelectedIds(new Set());
      setDuplicateFeedback("Duplicate correction saved.");
      await invalidateLedger(queryClient);
    } catch (error) {
      setDuplicateError(error instanceof Error ? error.message : "Could not save duplicate correction.");
    }
  };

  const handleReverseDuplicateCorrection = async () => {
    if (reverseCorrectionId === null) return;
    setDuplicateError(null);
    try {
      await reverseDuplicateCorrection(reverseCorrectionId);
      setReverseCorrectionId(null);
      setDuplicateFeedback("Duplicate correction reversed.");
      await invalidateLedger(queryClient);
    } catch (error) {
      setDuplicateError(error instanceof Error ? error.message : "Could not reverse duplicate correction.");
    }
  };

  const selectedRelationship = selected ? duplicateRelationshipFor(selected, activeCorrections) : undefined;
  const openRelatedTransaction = (transactionId: number) => {
    const related = items.find((item) => item.id === transactionId);
    if (related) setSelected(related);
  };

  const dateControl = <DateRangeSelector value={dateRange} onChange={setDateRange} allowAll compact />;
  const categoryControl = (
          <select
            aria-label="Category"
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="h-10 w-full min-w-0 rounded-md border border-input bg-background px-2 text-sm lg:h-9"
          >
            <option value="All">All categories</option>
            {category !== "All" && !CATEGORIES.includes(category) ? (
              <option value={category}>{category}</option>
            ) : null}
            {CATEGORY_GROUPS.map((group) => (
              <optgroup key={group.label} label={group.label}>
                {group.options.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </optgroup>
            ))}
          </select>
  );
  const sortBy = (field: "date" | "amount") => {
    setSort(field);
    setOrder(sort === field && order === "desc" ? "asc" : "desc");
  };
  const sortDirection = (field: string) => sort === field ? (order === "asc" ? "ascending" : "descending") : "none";

  return (
    <AppShell>
      <div className="mb-2 flex items-center justify-between gap-2">
        <div className="flex min-w-0 flex-wrap items-baseline gap-x-2">
          <h1 className="font-semibold tracking-tight sm:text-xl">Transactions</h1>
          {offset > 0 && <button className="text-xs underline" onClick={() => setPagination({scope, offset: offset - limit})}>Previous</button>}
          {offset + limit < (tx.data?.total ?? 0) && <button className="text-xs underline"
            onClick={() => setPagination({scope, offset: offset + limit})}>Next</button>}
          <span className="text-xs text-muted-foreground" aria-live="polite">
            {tx.data
              ? `${items.length.toLocaleString()}${tx.data.total > items.length ? ` of ${tx.data.total.toLocaleString()}` : ""} shown`
              : tx.isError ? "" : "Loading…"}
          </span>
        </div>
        <div className="flex shrink-0 items-center gap-1.5">
          <button type="button" onClick={() => downloadTransactionCsv(items)}
            disabled={!items.length || !validDateRange || searchPending || tx.isFetching || tx.isError}
            aria-label="Download CSV" title="Download the rows shown as CSV"
            className="inline-flex h-9 items-center gap-1.5 rounded-md border border-input px-2 text-sm hover:bg-secondary disabled:opacity-40">
            <Download className="h-4 w-4" aria-hidden />
            <span className="hidden sm:inline">Download CSV</span>
          </button>
          <button type="button" onClick={() => setTimelineOpen((open) => !open)} aria-expanded={timelineOpen}
            aria-controls={timelineOpen ? "transaction-timeline" : undefined} aria-label="Timeline"
            className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-md border border-input px-2 text-sm hover:bg-secondary aria-expanded:bg-secondary">
            <ChartNoAxesCombined className="h-4 w-4" aria-hidden />
            <span className="hidden sm:inline">Timeline</span>
          </button>
        </div>
      </div>

      <section aria-label="Transaction results">
        {tx.isError ? (
          <p role="alert" className="mb-3 text-sm text-red-600">Could not load transactions: {tx.error.message}</p>
        ) : null}
        {filter ? (
          <div className="mb-3 inline-flex items-center gap-2 rounded-md border border-amber-300 bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-800">
            <span>Filtered from Overview: {FILTER_LABEL[filter]}</span>
            <button
              onClick={clearFilter}
              aria-label="Clear filter"
              className="grid h-4 w-4 place-items-center rounded hover:bg-amber-100"
            >
              <X className="h-3 w-3" />
            </button>
          </div>
        ) : null}
        {source && startDate && endDate ? (
          <div className="mb-3 rounded-md border border-sky-200 bg-sky-50 px-2.5 py-1 text-xs text-sky-900">
            Inspecting {category === "All" ? "posted spending" : <>exact spending category <strong>{category}</strong></>} from {startDate} through {endDate}
            {comparison ? ` · ${comparison} period` : ""}{source ? ` · from ${source}` : ""}.
          </div>
        ) : null}
        <div className="flex items-center gap-2">
          <button type="button" className="text-xs underline" onClick={() => applySearch("is:needs-review")}>Needs review</button>
          <SearchBar value={query} onChange={applySearch} onDraftChange={(draft) => setSearchPending(draft !== query)} placeholder="Search transactions…"
            className="min-w-0 flex-1" showMobileFacets={false} />
          <div className="hidden w-32 shrink-0 lg:block">{dateControl}</div>
          <div className="hidden w-40 shrink-0 lg:block">{categoryControl}</div>
          <button type="button" onClick={() => setOnlyUnreviewed((v) => !v)} aria-pressed={onlyUnreviewed}
            className={`hidden shrink-0 rounded-md border px-3 text-sm lg:block lg:h-9 ${onlyUnreviewed ? "border-amber-300 bg-amber-50 text-amber-800" : "border-input hover:bg-secondary"}`}>
            Unreviewed
          </button>
          <button type="button" onClick={() => setFiltersOpen(true)}
            className="inline-flex h-10 shrink-0 items-center gap-1.5 rounded-md border border-input px-3 text-sm lg:hidden">
            <SlidersHorizontal className="h-4 w-4" aria-hidden />
            Filters{activeFilterCount ? ` (${activeFilterCount})` : ""}
          </button>
        </div>
        {dateRange.preset === "custom" && !source && (
          <p className="mt-1 text-xs text-muted-foreground">{startDate} – {endDate}</p>
        )}
        {query && <div className="mt-2 hidden lg:block"><SearchChips query={query} onChange={applySearch} /></div>}
        {timelineOpen && <TransactionTimeline items={items} total={tx.data?.total ?? items.length} />}
        {filtersOpen && (
          <Sheet title="Transaction filters" onClose={() => setFiltersOpen(false)}>
            <div className="space-y-3 p-4">
              <label className="block space-y-1 text-sm"><span>Date range</span>{dateControl}</label>
              {dateRange.preset === "custom" && <p className="text-xs text-muted-foreground">{startDate} – {endDate}</p>}
              <label className="block space-y-1 text-sm"><span>Category</span>{categoryControl}</label>
              <label className="block space-y-1 text-sm">
                <span>Sort</span>
                <select aria-label="Sort transactions" value={`${sort}:${order}`}
                  onChange={(event) => {
                    const [nextSort, nextOrder] = event.target.value.split(":");
                    setSort(nextSort);
                    setOrder(nextOrder);
                  }}
                  className="h-10 w-full rounded-md border border-input bg-background px-2">
                  <option value="date:desc">Newest</option>
                  <option value="date:asc">Oldest</option>
                  <option value="amount:desc">Highest price</option>
                  <option value="amount:asc">Lowest price</option>
                </select>
              </label>
              <label className="flex min-h-10 items-center gap-2 text-sm">
                <input type="checkbox" checked={onlyUnreviewed} onChange={(event) => setOnlyUnreviewed(event.target.checked)} />
                Unreviewed
              </label>
              <SearchChips query={query} onChange={applySearch} />
            </div>
          </Sheet>
        )}
        {selectedCount > 0 ? (
          <div className="fixed inset-x-0 bottom-[calc(3.25rem+env(safe-area-inset-bottom))] z-30 flex flex-wrap items-center gap-2 border border-border bg-background px-2 py-2 text-sm shadow-lg md:static md:mt-2 md:rounded-md md:shadow-none">
            <label className="flex items-center gap-2 text-xs font-medium text-muted-foreground md:hidden">
              <input
                type="checkbox"
                checked={allVisibleSelected}
                onChange={toggleAllVisible}
                className="h-4 w-4"
              />
              Select all shown
            </label>
            <span className="text-xs text-muted-foreground">{selectedCount} selected</span>
            <button
              type="button"
              onClick={openDuplicateDialog}
              onKeyDown={(event) => {
                if (event.key === "Enter" || event.key === " ") {
                  event.preventDefault();
                  openDuplicateDialog();
                }
              }}
              disabled={selectedCount !== 2 || Boolean(duplicateSelectionIssue)}
              className="inline-flex h-8 items-center rounded-md border border-violet-300 px-2.5 text-xs font-medium text-violet-800 hover:bg-violet-50 disabled:cursor-not-allowed disabled:opacity-40"
            >
              Mark as duplicates
            </button>
            <button
              type="button"
              onClick={() => setBatchOpen(true)}
              disabled={!selectedCount}
              className="ml-auto inline-flex h-8 items-center gap-1.5 rounded-md bg-foreground px-2.5 text-xs font-medium text-background hover:bg-foreground/90 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <Edit3 className="h-3.5 w-3.5" />
              Edit selected
            </button>
            <button
              type="button"
              onClick={() => setSelectedIds(new Set())}
              disabled={!selectedCount}
              className="h-8 rounded-md border border-input px-2.5 text-xs font-medium text-muted-foreground hover:bg-background disabled:cursor-not-allowed disabled:opacity-40"
            >
              Clear
            </button>
          </div>
        ) : null}
        {selectedCount > 0 && duplicateSelectionIssue ? (
          <p className="mb-3 text-xs text-muted-foreground">{duplicateSelectionIssue}</p>
        ) : null}
        {duplicateFeedback ? (
          <p role="status" className="mb-3 rounded-md bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
            {duplicateFeedback}
          </p>
        ) : null}
        {duplicateError ? (
          <p role="alert" className="mb-3 rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">
            Duplicate correction failed: {duplicateError}
          </p>
        ) : null}

        {/* Mobile: rows. Desktop: table. */}
        <div className={`mt-2 -mx-4 border-t border-border md:hidden ${selectedCount ? "pb-24" : ""}`}>
          {items.map((t) => (
            <div key={t.id} className="flex items-stretch border-b border-border">
              <label className="grid w-11 shrink-0 place-items-center">
                <input
                  type="checkbox"
                  checked={selectedIds.has(t.id)}
                  onChange={() => toggleSelected(t.id)}
                  aria-label={`Select ${t.effective_merchant ?? t.name}`}
                  className="h-4 w-4"
                />
              </label>
              <div className="min-w-0 flex-1">
                <TransactionRow
                  tx={withDuplicateStatus(t, duplicateRelationshipFor(t, activeCorrections))}
                  onClick={() => setSelected(t)}
                  selected={selected?.id === t.id}
                />
              </div>
            </div>
          ))}
          {tx.data && items.length === 0 ? (
            <div className="grid h-24 place-items-center text-sm text-muted-foreground">
              No transactions match those filters.
            </div>
          ) : null}
        </div>

        <div className="mt-2 hidden md:block">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border text-left text-[11px] uppercase tracking-wide text-muted-foreground">
                <th className="w-8 py-2 font-medium">
                  <input
                    type="checkbox"
                    checked={allVisibleSelected}
                    onChange={toggleAllVisible}
                    aria-label="Select all shown"
                    className="h-4 w-4"
                  />
                </th>
                <th className="py-2 font-medium" aria-sort={sortDirection("date")}>
                  <button type="button" onClick={() => sortBy("date")} className="inline-flex items-center gap-1 uppercase hover:text-foreground">
                    Date <span aria-hidden>{sort === "date" ? (order === "asc" ? "↑" : "↓") : <ArrowDownUp className="h-3 w-3" />}</span>
                  </button>
                </th>
                <th className="py-2 font-medium">Merchant</th>
                <th className="py-2 font-medium">Category</th>
                <th className="py-2 font-medium">Account</th>
                <th className="py-2 font-medium">Source</th>
                <th className="py-2 text-right font-medium" aria-sort={sortDirection("amount")}>
                  <button type="button" onClick={() => sortBy("amount")} className="inline-flex items-center gap-1 uppercase hover:text-foreground">
                    Amount <span aria-hidden>{sort === "amount" ? (order === "asc" ? "↑" : "↓") : <ArrowDownUp className="h-3 w-3" />}</span>
                  </button>
                </th>
                <th className="py-2 text-right font-medium">Status</th>
              </tr>
            </thead>
            <tbody>
              {items.map((t) => {
                const isIncome = t.amount < 0;
                const duplicateRelationship = duplicateRelationshipFor(t, activeCorrections);
                return (
                  <tr
                    key={t.id}
                    onClick={() => setSelected(t)}
                    className={
                      "cursor-pointer border-b border-border hover:bg-secondary/60 " +
                      (selected?.id === t.id ? "bg-secondary" : "")
                    }
                  >
                    <td className="py-2">
                      <input
                        type="checkbox"
                        checked={selectedIds.has(t.id)}
                        onClick={(e) => e.stopPropagation()}
                        onChange={() => toggleSelected(t.id)}
                        aria-label={`Select ${t.effective_merchant ?? t.name}`}
                        className="h-4 w-4"
                      />
                    </td>
                    <td className="py-2 text-muted-foreground">{formatDate(t.date)}</td>
                    <td className="py-2 font-medium">{t.effective_merchant ?? t.name}</td>
                    <td className="py-2">{t.effective_category}</td>
                    <td className="py-2 text-muted-foreground">{t.effective_account_name}</td>
                    <td className="py-2">
                      <span className="rounded bg-secondary px-1.5 py-0.5 text-[11px] text-muted-foreground">
                        {SOURCE_LABEL[t.category_source]}
                      </span>
                    </td>
                    <td
                      className={
                        "py-2 text-right font-semibold tabular-nums " +
                        (isIncome ? "text-emerald-700" : "")
                      }
                    >
                      {isIncome ? "+" : ""}
                      {formatCurrency(Math.abs(t.amount))}
                    </td>
                    <td className="py-2 text-right">
                      {duplicateRelationship?.role === "canonical" ? (
                        <span className="rounded bg-violet-50 px-1.5 py-0.5 text-[11px] font-medium text-violet-700">
                          Canonical
                        </span>
                      ) : duplicateRelationship?.role === "duplicate" ? (
                        <span className="rounded bg-orange-50 px-1.5 py-0.5 text-[11px] font-medium text-orange-700">
                          Marked duplicate
                        </span>
                      ) : t.is_transfer ? (
                        <span
                          className="rounded bg-sky-50 px-1.5 py-0.5 text-[11px] font-medium text-sky-700"
                          title="Part of a transfer pair — excluded from spend and income totals"
                        >
                          Transfer
                        </span>
                      ) : t.is_transfer_candidate ? (
                        <span
                          className="rounded bg-amber-50 px-1.5 py-0.5 text-[11px] font-medium text-amber-700"
                          title="Open Data Health to check how this transaction affects totals"
                        >
                          Possible transfer · review
                        </span>
                      ) : t.pending ? (
                        <span className="rounded bg-amber-50 px-1.5 py-0.5 text-[11px] font-medium text-amber-700">
                          Pending
                        </span>
                      ) : !t.annotation.reviewed ? (
                        <span className="rounded bg-amber-50 px-1.5 py-0.5 text-[11px] font-medium text-amber-700">
                          Review
                        </span>
                      ) : (
                        <span className="text-[11px] text-muted-foreground">Reviewed</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {tx.data && items.length === 0 ? (
            <div className="grid h-24 place-items-center text-sm text-muted-foreground">
              No transactions match those filters.
            </div>
          ) : null}
          {!tx.data ? (
            <div className="space-y-2">
              {Array.from({ length: 6 }).map((_, i) => (
                <div key={i} className="h-9 animate-pulse rounded bg-secondary" />
              ))}
            </div>
          ) : null}
        </div>
      </section>

      <AnnotationSheet
        tx={selected}
        onClose={() => setSelected(null)}
        onSave={handleSave}
        duplicateRelationship={selectedRelationship}
        onReverseDuplicate={(correctionId) => setReverseCorrectionId(correctionId)}
        onOpenRelated={openRelatedTransaction}
      />
      {duplicateDialogOpen ? (
        <DuplicateCorrectionSheet
          transactions={selectedTransactions}
          canonicalId={canonicalId}
          onCanonicalChange={setCanonicalId}
          onClose={() => setDuplicateDialogOpen(false)}
          onConfirm={handleCreateDuplicateCorrection}
          error={duplicateError}
        />
      ) : null}
      {reverseCorrectionId !== null ? (
        <DuplicateReverseSheet
          onClose={() => setReverseCorrectionId(null)}
          onConfirm={handleReverseDuplicateCorrection}
          error={duplicateError}
        />
      ) : null}
      <BatchAnnotationSheet
        count={batchOpen ? selectedCount : 0}
        onClose={() => setBatchOpen(false)}
        onSave={handleBatchSave}
      />
    </AppShell>
  );
}

function duplicateSelectionValidation(
  transactions: Transaction[],
  activeCorrections: DuplicateCorrection[],
): string | null {
  if (transactions.length !== 2) return "Select exactly two transactions to mark as duplicates.";
  if (transactions.some((transaction) => transaction.pending)) {
    return "Duplicate correction is only available for posted transactions.";
  }
  if (transactions.some((transaction) => transaction.is_transfer || transaction.is_transfer_candidate)) {
    return "Resolve transfer relationships before marking transactions as duplicates.";
  }
  if (transactions.some((transaction) => transaction.refund_status === "confirmed" || transaction.refund_status === "likely")) {
    return "Resolve refund relationships before marking transactions as duplicates.";
  }
  if (transactions.some((transaction) => activeCorrections.some(
    (correction) => correction.canonical_transaction_id === transaction.id || correction.duplicate_transaction_id === transaction.id,
  ))) {
    return "Reverse the existing duplicate correction before selecting these transactions again.";
  }
  if (transactions[0].effective_account_name !== transactions[1].effective_account_name) {
    return "Duplicate correction requires two transactions from the same account.";
  }
  if (transactions[0].amount !== transactions[1].amount) {
    return "Duplicate correction requires transactions with the same signed amount.";
  }
  if (
    transactions[0].plaid_transaction_id &&
    transactions[0].plaid_transaction_id === transactions[1].plaid_transaction_id
  ) {
    return "These rows share a provider identity; resolve the import replay instead.";
  }
  return null;
}

function duplicateRelationshipFor(
  transaction: Transaction,
  activeCorrections: DuplicateCorrection[],
) {
  const correction = activeCorrections.find(
    (candidate) =>
      candidate.canonical_transaction_id === transaction.id ||
      candidate.duplicate_transaction_id === transaction.id,
  );
  if (!correction || correction.canonical_transaction_id === null || correction.duplicate_transaction_id === null) {
    return undefined;
  }
  const role = correction.canonical_transaction_id === transaction.id ? "canonical" : "duplicate";
  return {
    correctionId: correction.id,
    role: role as "canonical" | "duplicate",
    relatedTransactionId:
      role === "canonical" ? correction.duplicate_transaction_id : correction.canonical_transaction_id,
  };
}

function withDuplicateStatus(
  transaction: Transaction,
  relationship:
    | { correctionId: number; role: "canonical" | "duplicate"; relatedTransactionId: number }
    | undefined,
): Transaction {
  if (!relationship || transaction.duplicate_status) return transaction;
  return { ...transaction, duplicate_status: relationship.role };
}

function DuplicateCorrectionSheet({
  transactions,
  canonicalId,
  onCanonicalChange,
  onClose,
  onConfirm,
  error,
}: {
  transactions: Transaction[];
  canonicalId: number | null;
  onCanonicalChange: (id: number) => void;
  onClose: () => void;
  onConfirm: () => Promise<void>;
  error: string | null;
}) {
  return (
    <Sheet label="Duplicate correction" title="Confirm duplicate correction" onClose={onClose}>
      <div className="px-4 py-4">
        <h2 className="text-sm font-semibold">Choose the canonical transaction</h2>
        <p className="mt-2 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
          Both imported records will remain visible. Only the record marked duplicate will be excluded from spending and income totals.
        </p>
        <fieldset className="mt-4 space-y-2">
          <legend className="sr-only">Choose the canonical transaction</legend>
          {transactions.map((transaction) => (
            <label key={transaction.id} className="flex cursor-pointer items-start gap-3 rounded-md border border-border px-3 py-3 hover:bg-secondary/60">
              <input
                type="radio"
                name="canonical-transaction"
                checked={canonicalId === transaction.id}
                onChange={() => onCanonicalChange(transaction.id)}
                className="mt-0.5 h-4 w-4"
              />
              <span className="min-w-0 text-sm">
                <span className="block font-medium">{transaction.effective_merchant ?? transaction.name}</span>
                <span className="block text-xs text-muted-foreground">
                  {formatDate(transaction.date)} · {transaction.effective_account_name} · {formatCurrency(Math.abs(transaction.amount))}
                </span>
              </span>
            </label>
          ))}
        </fieldset>
        <div className="mt-4 flex gap-2">
          <button type="button" onClick={onClose} className="flex-1 rounded-md border border-input px-3 py-2 text-sm font-medium hover:bg-secondary">
            Cancel
          </button>
          <button
            type="button"
            onClick={onConfirm}
            disabled={canonicalId === null}
            className="flex-1 rounded-md bg-foreground px-3 py-2 text-sm font-medium text-background hover:bg-foreground/90 disabled:cursor-not-allowed disabled:opacity-40"
          >
            Confirm duplicate correction
          </button>
        </div>
        {error ? <p role="alert" className="mt-2 text-sm text-red-600">Duplicate correction failed: {error}</p> : null}
      </div>
    </Sheet>
  );
}

function DuplicateReverseSheet({
  onClose,
  onConfirm,
  error,
}: {
  onClose: () => void;
  onConfirm: () => Promise<void>;
  error: string | null;
}) {
  return (
    <Sheet level={1} label="Reverse duplicate correction" title="Reverse duplicate correction" onClose={onClose}>
      <div className="px-4 py-4">
        <p className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
          Both records will again count normally.
        </p>
        <div className="mt-4 flex gap-2">
          <button type="button" onClick={onClose} className="flex-1 rounded-md border border-input px-3 py-2 text-sm font-medium hover:bg-secondary">
            Cancel
          </button>
          <button type="button" onClick={onConfirm} className="flex-1 rounded-md bg-foreground px-3 py-2 text-sm font-medium text-background hover:bg-foreground/90">
            Reverse correction
          </button>
        </div>
        {error ? <p role="alert" className="mt-2 text-sm text-red-600">Duplicate correction failed: {error}</p> : null}
      </div>
    </Sheet>
  );
}

function isAttentionFilter(value: string | null): value is AttentionFilter {
  return value === "unreviewed" || value === "uncategorized" || value === "refunds";
}
