import type { Transaction } from "@/lib/api/types";
import { formatCurrency, formatDate } from "@/lib/format";
import { CategoryPicker, normalizeCategory } from "@/components/finance/CategoryPicker";
import { Sheet } from "@/components/layout/Sheet";
import { useEffect, useState } from "react";

/**
 * Decide what to persist for `user_category`.
 *
 * Returning null means "keep inheriting" — the rule/Plaid mapping stays live.
 * Only an actual change (or a transaction already manually overridden) pins a
 * value.
 *
 * The comparison is case-insensitive on purpose: `effective_category` can be
 * the SQL fallback literal 'uncategorized' (lowercase) while the picker emits
 * canonical uppercase. Comparing exactly would pin a manual "UNCATEGORIZED"
 * override on every save of an uncategorized transaction, silently detaching it
 * from future rule/Plaid categorization.
 */
export function resolveUserCategory(
  tx: Pick<Transaction, "category_source" | "effective_category">,
  selected: string,
): string | null {
  const isInherited =
    tx.category_source !== "manual" &&
    selected.toUpperCase() === (tx.effective_category ?? "").toUpperCase();
  return isInherited ? null : selected;
}

type AnnotationPayload = {
  user_category?: string | null;
  merchant_name_override?: string | null;
  notes?: string | null;
  reviewed?: boolean;
  refund_status?: "confirmed" | "not_refund" | "auto" | null;
};

export function AnnotationSheet({
  tx,
  onClose,
  onSave,
  duplicateRelationship,
  onReverseDuplicate,
  onOpenRelated,
}: {
  tx: Transaction | null;
  onClose: () => void;
  onSave: (id: number, payload: AnnotationPayload) => Promise<void>;
  duplicateRelationship?: {
    correctionId: number;
    role: "canonical" | "duplicate";
    relatedTransactionId: number;
  };
  onReverseDuplicate?: (correctionId: number) => void;
  onOpenRelated?: (transactionId: number) => void;
}) {
  const [category, setCategory] = useState("");
  const [merchant, setMerchant] = useState("");
  const [notes, setNotes] = useState("");
  const [reviewed, setReviewed] = useState(false);
  const [refund, setRefund] = useState<"auto" | "confirmed" | "not_refund">("auto");
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  useEffect(() => {
    if (!tx) return;
    setCategory(tx.annotation.user_category ?? tx.effective_category);
    setMerchant(tx.annotation.merchant_name_override ?? tx.effective_merchant ?? "");
    setNotes(tx.annotation.notes ?? "");
    setReviewed(tx.annotation.reviewed);
    setRefund(
      tx.refund_status === "confirmed"
        ? "confirmed"
        : tx.refund_status === "not_refund"
          ? "not_refund"
          : "auto",
    );
  }, [tx]);

  if (!tx) return null;

  const bankCategory = tx.plaid_category_friendly ?? tx.plaid_category_primary ?? "Uncategorized";
  const bankCategoryDetail =
    tx.plaid_category_detailed && tx.plaid_category_detailed !== tx.plaid_category_primary
      ? tx.plaid_category_detailed
      : null;
  const sourceLabel = categorySourceLabel(tx.category_source);
  const selectedCategory = normalizeCategory(category) || tx.effective_category;
  const willInherit = resolveUserCategory(tx, selectedCategory) === null;

  const handleSave = async () => {
    setSaving(true);
    setSaveError(null);
    try {
      await onSave(tx.id, {
        user_category: resolveUserCategory(tx, selectedCategory),
        merchant_name_override: merchant || null,
        notes: notes || null,
        reviewed,
        ...(refund !== (tx.refund_status === "confirmed" || tx.refund_status === "not_refund"
          ? tx.refund_status : "auto") ? { refund_status: refund } : {}),
      });
      onClose();
    } catch (error) {
      setSaveError(error instanceof Error ? error.message : "Could not save this transaction.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Sheet
      label="Edit transaction"
      title={tx.effective_merchant ?? tx.name}
      subtitle={`${formatDate(tx.date)} · ${tx.effective_account_name}`}
      onClose={onClose}
    >
        <div className="px-4 py-4">
          <div className="mb-4 flex items-baseline justify-between">
            <span className="text-xs uppercase tracking-wide text-muted-foreground">Amount</span>
            <span
              className={
                "text-2xl font-semibold tabular-nums " +
                (tx.amount < 0 ? "text-emerald-700" : "text-foreground")
              }
            >
              {tx.amount < 0 ? "+" : ""}
              {formatCurrency(Math.abs(tx.amount))}
            </span>
          </div>

          <div className="mb-4 rounded-md border border-border bg-secondary/40 px-3 py-2">
            <div className="mb-1 text-[10px] font-medium uppercase tracking-wide text-muted-foreground">
              Original (from bank)
            </div>
            <dl className="space-y-1 text-xs">
              <div className="flex gap-2">
                <dt className="w-24 shrink-0 text-muted-foreground">Description</dt>
                <dd className="min-w-0 flex-1 break-words font-medium text-foreground">{tx.name}</dd>
              </div>
              <div className="flex gap-2">
                <dt className="w-24 shrink-0 text-muted-foreground">Merchant</dt>
                <dd className="min-w-0 flex-1 break-words text-foreground">
                  {tx.merchant_name ?? "—"}
                </dd>
              </div>
              <div className="flex gap-2">
                <dt className="w-24 shrink-0 text-muted-foreground">Category</dt>
                <dd className="min-w-0 flex-1 break-words text-foreground">
                  {bankCategory}
                  {bankCategoryDetail ? (
                    <span className="ml-1 text-muted-foreground">({bankCategoryDetail})</span>
                  ) : null}
                </dd>
              </div>
            </dl>
          </div>

          <div className="mb-3 rounded-md border border-border px-3 py-2">
            <div className="mb-1 text-[10px] font-medium uppercase tracking-wide text-muted-foreground">
              Current mapping
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="break-words text-sm font-semibold">{tx.effective_category}</span>
              <span className="rounded bg-secondary px-1.5 py-0.5 text-[11px] font-medium text-muted-foreground">
                {sourceLabel}
              </span>
            </div>
            {tx.category_source === "manual" ? (
              <div className="mt-1 text-xs text-muted-foreground">
                Saved manual override.
              </div>
            ) : (
              <div className="mt-1 text-xs text-muted-foreground">
                Saving this category unchanged keeps the automatic mapping.
              </div>
            )}
          </div>

          {tx.is_transfer ? (
            <p className="mb-3 rounded-md bg-sky-50 px-3 py-2 text-xs text-sky-800">
              Confirmed internal transfer — excluded from income and spending totals.
            </p>
          ) : tx.unresolved || tx.payment_kind ? (
            <p className="mb-3 rounded-md bg-amber-50 px-3 py-2 text-xs text-amber-800">
              {tx.unresolved ? "Unresolved card payment · excluded pending review" :
                tx.payment_kind === "own" ? "Own payment · excluded" : "External payment · counted"}.
              {" "}<a className="underline" href={import.meta.env.BASE_URL + "data-health"}>Review in Data Health</a>
            </p>
          ) : tx.is_transfer_candidate ? (
            <p className="mb-3 rounded-md bg-amber-50 px-3 py-2 text-xs text-amber-800">
              Possible internal transfer. Review its contribution in Data Health.
            </p>
          ) : null}
          {tx.refund_status ? (
            <p className="mb-3 rounded-md bg-sky-50 px-3 py-2 text-xs text-sky-800">
              Refund status: {tx.refund_status.replace("_", " ")}
              {tx.refund_reason ? ` · ${tx.refund_reason}` : ""}
            </p>
          ) : null}
          {duplicateRelationship ? (
            <div className="mb-3 rounded-md border border-violet-200 bg-violet-50 px-3 py-2 text-xs text-violet-900">
              <div className="font-semibold">
                {duplicateRelationship.role === "canonical" ? "Canonical" : "Marked duplicate"}
              </div>
              <div className="mt-1">
                Linked to transaction {duplicateRelationship.relatedTransactionId}. Both imported records
                remain visible; the marked duplicate is excluded from spending and income totals.
              </div>
              {onOpenRelated ? (
                <button
                  type="button"
                  onClick={() => onOpenRelated(duplicateRelationship.relatedTransactionId)}
                  className="mt-2 rounded-md border border-violet-300 bg-background px-2.5 py-1.5 text-xs font-medium text-violet-900 hover:bg-violet-100"
                >
                  View related transaction
                </button>
              ) : null}
              {onReverseDuplicate ? (
                <button
                  type="button"
                  onClick={() => onReverseDuplicate(duplicateRelationship.correctionId)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter" || event.key === " ") {
                      event.preventDefault();
                      onReverseDuplicate(duplicateRelationship.correctionId);
                    }
                  }}
                  className="mt-2 rounded-md border border-violet-300 bg-background px-2.5 py-1.5 text-xs font-medium text-violet-900 hover:bg-violet-100"
                >
                  Reverse duplicate correction
                </button>
              ) : null}
            </div>
          ) : null}
          <Field label="Category">
            <CategoryPicker value={category} onChange={setCategory} placeholder="Choose a category" />
            <div className="mt-1 flex items-center justify-between gap-2 text-xs text-muted-foreground">
              <span>After save</span>
              <span className="min-w-0 truncate font-medium text-foreground">
                {willInherit ? "keeps the automatic mapping" : selectedCategory}
              </span>
            </div>
          </Field>

          <Field label="Merchant override">
            <input
              value={merchant}
              onChange={(e) => setMerchant(e.target.value)}
              placeholder="e.g. Blue Bottle Coffee"
              className="h-9 w-full rounded-md border border-input bg-background px-2 text-sm"
            />
          </Field>

          <Field label="Notes">
            <textarea
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              rows={3}
              className="w-full rounded-md border border-input bg-background p-2 text-sm"
            />
          </Field>

          <Field label="Refund status">
            <div className="grid grid-cols-3 gap-1 rounded-md bg-secondary p-1">
              {(["auto", "confirmed", "not_refund"] as const).map((r) => (
                <button
                  key={r}
                  onClick={() => setRefund(r)}
                  className={
                    "rounded px-2 py-1 text-xs font-medium capitalize transition-colors " +
                    (refund === r
                      ? "bg-background text-foreground shadow-sm"
                      : "text-muted-foreground")
                  }
                >
                  {r === "not_refund" ? "Not refund" : r}
                </button>
              ))}
            </div>
          </Field>

          <label className="mt-4 flex items-center justify-between rounded-md border border-border px-3 py-2 text-sm">
            <span>Mark as reviewed</span>
            <input
              type="checkbox"
              checked={reviewed}
              onChange={(e) => setReviewed(e.target.checked)}
              className="h-4 w-4"
            />
          </label>

          <div className="mt-4 flex gap-2">
            <button
              onClick={onClose}
              disabled={saving}
              className="flex-1 rounded-md border border-input px-3 py-2 text-sm font-medium hover:bg-secondary"
            >
              Cancel
            </button>
            <button
              onClick={handleSave}
              disabled={saving}
              className="flex-1 rounded-md bg-foreground px-3 py-2 text-sm font-medium text-background hover:bg-foreground/90 disabled:opacity-60"
            >
              {saving ? "Saving…" : "Save"}
            </button>
          </div>
          {saveError ? <p role="alert" className="mt-2 text-sm text-red-600">Save failed: {saveError}</p> : null}
        </div>
    </Sheet>
  );
}

export function BatchAnnotationSheet({
  count,
  onClose,
  onSave,
}: {
  count: number;
  onClose: () => void;
  onSave: (payload: AnnotationPayload) => Promise<void>;
}) {
  const [category, setCategory] = useState("");
  const [merchant, setMerchant] = useState("");
  const [notes, setNotes] = useState("");
  const [reviewed, setReviewed] = useState(false);
  const [refund, setRefund] = useState<"auto" | "confirmed" | "not_refund">("auto");
  const [dirty, setDirty] = useState<Record<string, boolean>>({});
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  if (!count) return null;

  const markDirty = (field: string) => setDirty((current) => ({ ...current, [field]: true }));
  const selectedCategory = normalizeCategory(category);
  const hasChanges = Object.values(dirty).some(Boolean);

  const handleSave = async () => {
    const payload: AnnotationPayload = {};
    if (dirty.category) payload.user_category = selectedCategory || null;
    if (dirty.merchant) payload.merchant_name_override = merchant || null;
    if (dirty.notes) payload.notes = notes || null;
    if (dirty.reviewed) payload.reviewed = reviewed;
    if (dirty.refund) payload.refund_status = refund;
    setSaving(true);
    setSaveError(null);
    try {
      await onSave(payload);
      onClose();
    } catch (error) {
      setSaveError(error instanceof Error ? error.message : "Could not apply the changes.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Sheet
      label="Batch edit transactions"
      title="Batch edit"
      subtitle={`${count} selected transactions`}
      onClose={onClose}
    >
        <div className="px-4 py-4">
          <div className="mb-3 rounded-md border border-border px-3 py-2 text-xs text-muted-foreground">
            Only fields you change here will be applied.
          </div>

          <Field label="Category">
            <CategoryPicker
              value={category}
              onChange={(next) => {
                setCategory(next);
                markDirty("category");
              }}
              placeholder="Leave unchanged"
              allowClear
              clearLabel="Clear category override"
            />
          </Field>

          <Field label="Merchant override">
            <input
              value={merchant}
              onChange={(e) => {
                setMerchant(e.target.value);
                markDirty("merchant");
              }}
              placeholder="Leave unchanged"
              className="h-9 w-full rounded-md border border-input bg-background px-2 text-sm"
            />
          </Field>

          <Field label="Notes">
            <textarea
              value={notes}
              onChange={(e) => {
                setNotes(e.target.value);
                markDirty("notes");
              }}
              rows={3}
              placeholder="Leave unchanged"
              className="w-full rounded-md border border-input bg-background p-2 text-sm"
            />
          </Field>

          <Field label="Refund status">
            <div className="grid grid-cols-3 gap-1 rounded-md bg-secondary p-1">
              {(["auto", "confirmed", "not_refund"] as const).map((r) => (
                <button
                  key={r}
                  onClick={() => {
                    setRefund(r);
                    markDirty("refund");
                  }}
                  className={
                    "rounded px-2 py-1 text-xs font-medium capitalize transition-colors " +
                    (refund === r && dirty.refund
                      ? "bg-background text-foreground shadow-sm"
                      : "text-muted-foreground")
                  }
                >
                  {r === "not_refund" ? "Not refund" : r}
                </button>
              ))}
            </div>
          </Field>

          <label className="mt-4 flex items-center justify-between rounded-md border border-border px-3 py-2 text-sm">
            <span>Mark as reviewed</span>
            <input
              type="checkbox"
              checked={reviewed}
              onChange={(e) => {
                setReviewed(e.target.checked);
                markDirty("reviewed");
              }}
              className="h-4 w-4"
            />
          </label>

          <div className="mt-4 flex gap-2">
            <button
              onClick={onClose}
              disabled={saving}
              className="flex-1 rounded-md border border-input px-3 py-2 text-sm font-medium hover:bg-secondary"
            >
              Cancel
            </button>
            <button
              onClick={handleSave}
              disabled={!hasChanges || saving}
              className="flex-1 rounded-md bg-foreground px-3 py-2 text-sm font-medium text-background hover:bg-foreground/90 disabled:cursor-not-allowed disabled:opacity-40"
            >
              {saving ? "Applying…" : "Apply"}
            </button>
          </div>
          {saveError ? <p role="alert" className="mt-2 text-sm text-red-600">Save failed: {saveError}</p> : null}
        </div>
    </Sheet>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="mt-3">
      <label className="mb-1 block text-xs font-medium uppercase tracking-wide text-muted-foreground">
        {label}
      </label>
      {children}
    </div>
  );
}

function categorySourceLabel(source: Transaction["category_source"]) {
  switch (source) {
    case "manual":
      return "Manual override";
    case "rule":
      return "Rule";
    case "plaid":
      return "Bank";
    case "default":
      return "Default";
    case "refund":
      return "Matched refund";
  }
}
