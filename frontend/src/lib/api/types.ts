export type Money = number;

export type InvestmentActivityItem = {
  id: number; account_id: number; account_name: string; date: string;
  name: string | null; type: string; subtype: string | null;
  security_name: string | null; ticker_symbol: string | null;
  quantity: number | null; price: number | null; fees: number | null;
  amount: number; currency: string | null; status: string | null;
};
export type InvestmentActivityResponse = {
  items: InvestmentActivityItem[]; total: number; limit: number; offset: number;
  has_more: boolean; history_verified: false; note: string;
  coverage: Array<{account_id: number; account_name: string; requested_start_date: string | null;
    requested_end_date: string | null; last_success_at: string | null; sync_status: string; in_latest_response: boolean}>;
};

export type InvestmentPerformance = {
  status: "unavailable" | "needs_review" | "partial" | "estimated";
  history_verified: false; revision: number; qualification: string;
  flow_start_date: string | null; flow_end_date: string | null;
  start_date: string | null; end_date: string | null;
  opening_value: number | null; closing_value: number | null;
  deposits: number | null; withdrawals: number | null; net_contributions: number | null;
  gain_net_contributions: number | null; gain: number | null; reasons: string[];
  activity: Array<{ id: number; account_id: number; account_name: string; date: string; name: string;
    type: string; subtype: string | null; amount: number; currency: string | null; classification: string;
    decision_id: number | null; decision_stale: boolean; can_undo_decision: boolean; reviewable: boolean;
    allowed_classifications: Array<"deposit" | "withdrawal" | "internal"> }>;
  transfer_suggestions: Array<{outgoing_id: number; incoming_id: number; outgoing_date: string; incoming_date: string;
    outgoing_account: string; incoming_account: string; outgoing_amount: number; incoming_amount: number}>;
  transfer_suggestions_truncated: boolean;
  transfer_decisions: Array<{id: number; decision: "same_transfer" | "separate"; stale: boolean;
    outgoing_account: string; incoming_account: string; outgoing_date: string; incoming_date: string;
    outgoing_amount: number; incoming_amount: number}>;
};

export type InvestmentSummary = {
  allocation?: { amounts: Record<string, number>; weights: Record<string, number | null>; coverage: string; excluded_holdings: number; holdings: Array<{security_id: string; account_id: number; value: number; source: string | null; as_of: string | null; weights: Record<string, number>}> };
  accounts: Array<{ account_id: number; name: string; subtype?: string | null; value: Money | null; currency: string | null; valuation_status: string; coverage: string; freshness: string; observed_at: string | null }>;
  total_value: Money | null;
  currency: string | null;
  holdings: Array<{ account_id: number; security_id: string; name?: string | null; ticker_symbol?: string | null; security_type?: string | null; cost_basis?: Money | null; quantity: number | null; value: Money | null; currency: string | null; observed_at: string | null }>;
  history: Array<{ account_id: number; date: string; value: Money | null; currency: string | null; provenance: string; observed_at: string | null }>;
  state: "not_connected" | "empty" | "available";
  snapshot_start_date: string | null;
  snapshot_end_date: string | null;
  as_of: { provenance: string | null; observed_at: string | null };
  effective_range: { start_date: string | null; end_date: string | null };
  gain: Money | null;
  history_coverage: string;
  duplicate_account_coverage: string;
  completeness: string;
  first_observed_date: string | null;
  last_observed_date: string | null;
};

export type ReportingScope = {
  unresolvedCount?: number;
  unresolvedOutgoing?: number;
  unresolvedIncoming?: number;
  currency: string | null;
  currencyStatus: "empty" | "unknown" | "mixed" | "single";
  currencies: string[];
  historyCoverage: "unverified";
  duplicateAccountCoverage: "unverified";
  qualification: string;
  startDate: string | null;
  endDate: string | null;
  recordedRowCount: number;
  firstRecordedDate: string | null;
  lastRecordedDate: string | null;
};

export type ComparisonReporting = ReportingScope & {
  reportingDate: string;
  currentPeriod: ReportingScope;
  previousPeriod: ReportingScope;
  comparisonAvailable: boolean;
  comparisonQualification: string;
  projectionQualification?: string;
};

export type OverviewSummary = {
  asOfDate: string;
  reporting: ComparisonReporting;
  netWorth: Money;
  assets: Money;
  liabilities: Money;
  monthSpend: Money;
  previousMonthSpend: Money;
  monthIncome: Money;
  previousMonthIncome: Money;
  netCashflow: Money;
  previousNetCashflow: Money;
  needsAttention: {
    unreviewedTransactions: number;
    uncategorizedTransactions: number;
    likelyRefunds: number;
    transferPairsPending: number;
  };
};

export type CashflowPoint = {
  month: string;
  income: Money;
  expenses: Money;
  net: Money;
};

export type CategoryComparisonPoint = {
  category: string;
  current: Money;
  previous: Money;
};

export type CategorySpendPoint = {
  category: string;
  spend: Money;
  color?: string;
};

export type Account = {
  id: number;
  name: string;
  display_name?: string;
  nickname?: string | null;
  mask?: string | null;
  subtype?: string | null;
  current_balance: Money;
  available_balance?: Money | null;
  currency?: string | null;
  credit_limit?: Money | null;
};

export type AccountSummary = {
  assets: Money;
  liabilities: Money;
  net_worth: Money;
  groups: Record<string, Account[]>;
  coverage: {
    duplicate_account_coverage: "unverified";
    history_coverage: "unverified";
  };
};

export type Transaction = {
  id: number;
  plaid_transaction_id?: string;
  date: string;
  amount: Money;
  name: string;
  merchant_name?: string | null;
  effective_merchant?: string | null;
  effective_account_name?: string | null;
  pending: boolean;
  plaid_category_primary?: string | null;
  plaid_category_detailed?: string | null;
  plaid_category_friendly?: string | null;
  effective_category: string;
  category_source: "manual" | "rule" | "plaid" | "default" | "refund";
  rule_id?: number | null;
  /** True when this transaction is one leg of a transfer pair (so it is
   *  excluded from spend/income analytics). */
  is_transfer?: boolean;
  /** Candidate pair; it remains included until the user confirms it. */
  is_transfer_candidate?: boolean;
  payment_kind?: "external" | "own" | null;
  unresolved?: boolean;
  transfer_pair_id?: number | null;
  refund_status?: "confirmed" | "likely" | "not_refund" | null;
  refund_match_transaction_id?: number | null;
  refund_reason?: string | null;
  /** Active manual duplicate-correction role, when present. */
  duplicate_status?: "canonical" | "duplicate";
  annotation: {
    user_category?: string | null;
    merchant_name_override?: string | null;
    notes?: string | null;
    reviewed: boolean;
  };
};

export type DuplicateCorrection = {
  id: number;
  canonical_transaction_id: number | null;
  duplicate_transaction_id: number | null;
  status: "active" | "reversed" | "invalidated";
};

export type DuplicateCorrectionsResponse = {
  items: DuplicateCorrection[];
};

export type TransactionsResponse = {
  total: number;
  items: Transaction[];
};

export type SpendingSummary = {
  reporting: ComparisonReporting;
  periodLabel: string;
  total: Money;
  dailyAverage?: Money;
  previousTotal: Money;
  change: Money | null;
  changePct: number | null;
  projection: Money;
  topDriver: {
    category: string;
    amount: Money;
  } | null;
};

export type CumulativeSpendingPoint = {
  day: number;
  date?: string;
  current: Money | null;
  previous1: Money | null;
  previous2: Money | null;
  previous3: Money | null;
};

export type CategoryRule = {
  id: number;
  rank: number;
  enabled: boolean;
  description_regex?: string | null;
  account_name_regex?: string | null;
  min_amount?: Money | null;
  max_amount?: Money | null;
  assigned_category: string;
  name?: string | null;
  created_at: string;
  updated_at: string;
};

export type TransferLeg = {
  transaction_id: number;
  account_id?: number | null;
  /** Display name of the account this leg sits on — the point of a transfer. */
  account_name?: string | null;
  account_type?: string | null;
  date?: string | null;
  name?: string | null;
  amount?: Money | null;
};

export type TransferCandidate = {
  id: number;
  detected_by: string;
  confirmed: boolean;
  amount: Money | null;
  gap_days?: number | null;
  out: TransferLeg;
  in: TransferLeg;
};

export type TransfersResponse = {
  total: number;
  /** Whole-table count of unconfirmed pairs — `items` is one page, so counting
   *  it would under-report exactly what Overview links here for. */
  pending: number;
  items: TransferCandidate[];
};

export type RecurringSeries = {
  merchant_key: string;
  merchant_label: string;
  /** Search query that matches the whole series — use for drilldowns, not merchant_label. */
  search_query: string;
  cadence: "weekly" | "biweekly" | "monthly" | "quarterly" | "yearly";
  occurrences: number;
  average_amount: Money;
  min_amount: Money;
  max_amount: Money;
  amount_consistent: boolean;
  first_date: string;
  last_date: string;
  next_expected_date: string;
  median_interval_days: number;
  monthly_estimate: Money;
  annual_estimate: Money;
  status: "active" | "inactive";
  auto_status: "active" | "inactive";
  manual_status: "kept" | "canceled" | null;
  category: string | null;
  account_ids: number[];
  sample_transaction_ids: number[];
};

export type RecurringResponse = {
  items: RecurringSeries[];
  reporting?: ReportingScope;
  summary: {
    count: number;
    active_count: number;
    active_monthly_estimate: Money;
    active_annual_estimate: Money;
  };
};

export type ConnectSession = {
  session_token: string;
  expires_at: string;
  connect_url: string;
};

export type ConnectStatus = {
  status: string;
  created_at: string;
  expires_at: string;
  completed_at: string | null;
  item_id: string | null;
};

export type CategoryEntry = {
  value: string;
  /** Transactions currently resolving to this category; 0 for rule/default entries. */
  count: number;
  source: "ledger" | "rule" | "default";
};

export type SearchSuggestion = {
  value: string;
  label: string;
  hint: string;
  has_values: boolean;
};

export type SearchSuggestionsResponse = {
  context: "field" | "value";
  field: string | null;
  replace_token: string;
  suggestions: SearchSuggestion[];
};

export type SankeyFlow = {
  category: string;
  amount: Money;
};

export type SankeyBucket = {
  bucket: string;
  amount: Money;
  categories: SankeyFlow[];
};

export type CashflowSankey = {
  sankeySupported: boolean;
  visualizationQualification: string | null;
  negativeCategories: SankeyFlow[];
  /** Residual credits from categories whose refunds exceed their charges. */
  netRefundCredits: Money;
  netRefundCreditCategories: SankeyFlow[];
  positiveNetSpend: Money;
  income: Money;
  totalSpend: Money;
  savings: Money;
  deficit: Money;
  incomeSources: SankeyFlow[];
  buckets: SankeyBucket[];
};

export type CategoryMover = {
  category: string;
  current: Money;
  previous: Money;
  change: Money;
};

export type CategoryMovers = {
  month: string;
  previousMonth: string;
  items: CategoryMover[];
};

export type DailySpendPoint = {
  date: string;
  amount: Money;
};

export type DailySpend = {
  year: number;
  availableYears: number[];
  days: DailySpendPoint[];
};

export type CategoryRuleDraft = {
  rank?: number;
  enabled?: boolean;
  description_regex?: string | null;
  account_name_regex?: string | null;
  min_amount?: Money | null;
  max_amount?: Money | null;
  assigned_category: string;
  name?: string | null;
};
