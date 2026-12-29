import type { QueryClient } from "@tanstack/react-query";

/** A ledger version is monotonic within one running client and database. */
export function revisionGuard(client: QueryClient) {
  let current: number | undefined;
  return (header: string | null) => {
    if (header === null || !/^\d+$/.test(header) || !Number.isSafeInteger(Number(header))) {
      throw new Error("Missing ledger revision. Check that the API and app are up to date.");
    }
    const next = Number(header);
    if (current !== undefined && next < current) {
      throw new Error("Older ledger response discarded. Refresh to retry.");
    }
    const changed = current !== undefined && next > current;
    current = next;
    if (changed) {
      // Invalidation alone keeps old data visible. Reset removes old values,
      // cancels in-flight queries and refetches active panels with their filters.
      void client.resetQueries({ predicate: q => q.queryKey[0] !== "ledger-revision" });
    }
  };
}

let accept: ReturnType<typeof revisionGuard> | undefined;

export function trackLedger(client: QueryClient) {
  accept = revisionGuard(client);
}

export function checkResponse(response: Response) {
  accept?.(response.headers.get("X-Ledger-Revision"));
}
