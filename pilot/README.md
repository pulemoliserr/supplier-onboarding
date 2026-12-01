# Pilot results

The offline runs (rules baseline, label oracle) show that the pipeline works. This folder holds
the **model-backed** runs, with Claude doing the reading and the note, which is what the
evaluation and the business case need.

## How a run is recorded

1. In the app choose **Claude**, enter the access code, pick **Pilot set (7)** (or All 15) and
   press **Run checks**. Leave "Call tools through the MCP server" on.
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
| *pending* | claude-haiku-5-5 | 7 | | | | |
