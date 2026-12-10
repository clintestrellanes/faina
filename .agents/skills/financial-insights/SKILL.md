---
name: financial-insights
description: >-
  Use this skill whenever the user asks for spending summaries, budget burn rate,
  month-over-month comparisons, weekday spending habits, or financial analysis in FAINA.
---

# Financial Insights & Spending Diagnostics

## Rule: Never Hallucinate Math
Always pull exact pre-aggregated JSON metrics from `faina.py` instead of manually adding numbers from `data/ledger.json`.

## Steps

1. Sync first if needed:
   ```bash
   python3 faina.py startup --json
   ```

2. Pull exact analytics for the user's requested scope:
   - All-time: `python3 faina.py viewt --overall --json`
   - Specific year: `python3 faina.py viewt --year 2026 --json`
   - Specific month: `python3 faina.py viewt --month 2026-12 --json`
   - Filtered slice: `python3 faina.py viewt -m 2026-12 --category "Food" --json`

3. Highlight actionable takeaways concisely:
   - Total spend vs. budget limit (and remaining daily safe-spend budget for the rest of the month).
   - Top 3 categories by share (`%`) and count.
   - `Need` vs. `Want` / `Type / Mode` ratio.
   - Payment method concentration (`Cash` vs `GCash` vs `Maya`).
   - Highest-spend **Day of the Week** pattern.
