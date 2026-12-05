import type { Transaction } from "@/lib/api/types";
import { localToday } from "@/lib/dateRange";

function csvCell(value: string | number | null | undefined): string {
  if (typeof value !== "string") return String(value ?? "");
  // Spreadsheet apps can execute formulas even when a CSV field is quoted.
  const safe = /^[\s\uFEFF]*[=+@-]|^[\t\r\n]/.test(value) ? "'" + value : value;
  return '"' + safe.replaceAll('"', '""') + '"';
}

export function transactionCsv(items: readonly Transaction[]): string {
  const header = ["date", "merchant", "category", "account", "amount", "category_source", "pending", "reviewed", "notes", "transaction_id"];
  const rows = items.map((item) => [
    item.date,
    item.effective_merchant ?? item.name,
    item.effective_category,
    item.effective_account_name,
    -item.amount, // Inflows are positive, outflows negative.
    item.category_source,
    String(item.pending),
    String(item.annotation.reviewed),
    item.annotation.notes,
    item.id,
  ]);
  return [header, ...rows].map((row) => row.map(csvCell).join(",")).join("\r\n") + "\r\n";
}

export function downloadTransactionCsv(items: readonly Transaction[]) {
  const url = URL.createObjectURL(new Blob(["\uFEFF", transactionCsv(items)], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = `transactions-${localToday()}.csv`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1_000);
}
