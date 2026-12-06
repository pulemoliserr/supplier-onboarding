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
| [3 Dec 2026](2026-12-03_claude-haiku-5-5/) | claude-haiku-5-5 | 9 (pilot 7 + S-005, S-010) | 9/9 | 0 of 6 | 100% | 1,398 / 843 |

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
