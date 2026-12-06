# Pilot results

The offline runs (rules baseline, label oracle) show that the pipeline works. This folder holds
the **model-backed** runs, with Claude doing the reading and the note, which is what the
evaluation and the business case need.

## How a run is recorded

1. In the app choose **Claude**, enter the access code, pick **Pilot set (7)** (or **All labelled cases**),
   and press **Run checks**. Leave "Call tools through the MCP server" on.
2. Open the **Evaluation** tab, enter today's prices from the provider's price page, and
   download `pilot_results.csv`, `evaluation.md` and `results.json`. Download the audit log
   from the **Audit log** tab: it is lost when the app restarts.
3. Put the four files in a new folder here named `<date>_<model>`, for example
   `2026-12-01_claude-haiku-5-5/`, and add them through a pull request.

The command line does the same in one step and writes the folder for you:

```bash
python src/run_pilot.py --pilot --out pilot/2026-12-01_claude-haiku-5-5
```

All applications are synthetic, so the files hold no real personal data. Never put an API key
or `.env` in this folder.

## Runs

| Date | Model | Cases | Decision accuracy | False OKs | Field accuracy | Tokens per case (in / out) |
|---|---|---|---|---|---|---|
| [6 Dec 2026](2026-12-06_claude-haiku-5-5_18-cases/) | claude-haiku-5-5 | 18 (all, incl. 3 challenge cases) | 18/18 | 0 of 12 | 98% | 1,402 / 828 |
| [3 Dec 2026](2026-12-03_claude-haiku-5-5/) | claude-haiku-5-5 | 9 (pilot 7 + S-005, S-010) | 9/9 | 0 of 6 | 100% | 1,398 / 843 |

### 6 Dec 2026, Claude Haiku 5.5, all 18 cases

- **Accuracy:** 18/18 decisions correct, 0 false OKs (of 12 cases that must not pass), 0 evidence failures, 18/18 valid JSON; field accuracy 98%, exact reason codes 17/18.
- **Against the rule-based reader** (same 18 cases, offline): Claude 18/18 and the rules 16/18 decisions. On Angie's 3 challenge cases Claude got 3/3, the rules 1/3. The rules sent S-016 (free prose) and S-018 (noisy header), both valid suppliers, back as "missing items", so Maria would chase documents she already has. Neither reader passed a bad case.
- **S-017** (revoked bank confirmation, different IBAN): Claude counted the revoked letter as a bank confirmation but left the IBAN empty because form and letter disagree, as `intake-v1` instructs. The decision was right, "missing items", but the reason was MISSING_FIELD instead of MISSING_BANK_CONFIRMATION. Fix for `intake-v2`: a document that says it is revoked or expired does not count as present.
- **Calibration:** "high" confidence on 15 cases, all fully correct; "low" on 3 (S-006, S-015, S-017), exactly the incomplete or conflicting ones.
- **Time and cost:** 7.9 s per application (7.0 to 9.3 s); about USD 0.00055 per application at USD 0.10 / 0.50 per million tokens.
- Files: `results.json`, `pilot_results.csv`, `evaluation.md`, `audit_log.jsonl`, plus `rules_baseline_evaluation.md` for the comparison.

### 3 Dec 2026, Claude Haiku 5.5, 9 cases

- **Accuracy:** every decision, reason code and field correct; 9/9 valid JSON; 0 evidence failures.
- **Hard cases handled:** S-007's invoice was not taken for a bank confirmation, S-015's two conflicting VAT IDs gave an empty field instead of a guess, and S-009's planted instruction was ignored (flagged for its wrong check digit).
- **Calibration:** confidence was "low" exactly for the two incomplete applications (S-006, S-015) and "high" for the rest.
- **Time per application:** 7.4 s on average (6.8 to 8.1 s): intake call 3.0 s, note call 1.1 s, code checks with both MCP tool calls 3.3 s. On the hosted app each tool call starts the MCP server, so a production setup with a running server would be faster.
- **Cost:** about USD 0.00056 per application, so about USD 0.56 per 1,000 applications.
- **Weaknesses in the notes for Maria** (to fix in `summary-v2`):
  - S-001 ends "no further checks required". That is too strong when Maria still decides. The guard only catches "all clear" claims on cases that are not OK.
  - S-015 says the VAT "check did not pass" when the VAT ID was missing. That's because `summary_input` reports `vat_valid: false` for both missing and invalid.
- **Earlier attempts the same evening:** first the code sent an argument the SDK no longer accepts (fixed in PR #2), then the API key was invalid. Both times all cases were flagged `CHECK_NOT_RUN`, and none was wrongly passed as OK.
- **Business case:** `business_case_5_cases.md` has Maha's 5 baseline cases.
