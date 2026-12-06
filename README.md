# Supplier onboarding: prototype

The full thin-slice prototype of architecture v1.1: Intake agent (model) → evidence check →
A2A-shaped hand-over → Review agent (rules, two MCP tools, decision in code) → note for
Maria (model) → Supplier Check Report, audit log and evaluation. Runs with Claude through
the Anthropic API, or fully offline with a rule-based stand-in (no key needed).

All companies and people in the cases are fictional. Generated case IBANs and VAT IDs are
synthetic; validation tests also include published/example identifiers.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m pytest                   # no API key needed
python src/mock_data.py            # mock/suppliers.db and mock/sanctions.csv
python src/generate_cases.py       # cases/S-001.txt ... S-018.txt and labels.csv
```

The files in `mock/`, `cases/` and `labels.csv` are already generated. Run the two commands
again only if you change the seed data or the case definitions. The server works with
`mcp` 1.x and 2.x (tested with 1.30 and 2.3).

## Run it

```bash
python src/run_pilot.py --offline rules --direct-tools   # no key: regex baseline, all labelled cases
python src/run_pilot.py --offline oracle                 # plumbing check, must match labels.csv
python src/run_pilot.py --pilot                          # Claude on the 7 pilot cases
python src/run_pilot.py                                  # Claude on all labelled cases
python src/run_pilot.py --model claude-haiku-5-5 --cases S-003 S-009
python src/clerk.py S-005 request_documents "asked for the tax certificate"
```

To compare the rules baseline with Claude on the same labelled cases:

```bash
python src/run_pilot.py --offline rules --direct-tools --cases S-016 S-017 S-018 --out runs/rules-challenge
python src/run_pilot.py --direct-tools --cases S-016 S-017 S-018 --out runs/claude-challenge
python src/evaluate.py runs/rules-challenge/results.json --compare-with runs/claude-challenge/results.json
```

The comparison prints overall metric changes and per-case results for the three challenge cases.
Claude runs require an API key; pass `--price-in` and `--price-out` to `run_pilot.py` if reporting cost.

For Claude, put your own key in `.env` (`ANTHROPIC_API_KEY=...`, optionally `ANTHROPIC_MODEL=...`).
Never commit `.env` and never paste the key into chats or documents. Each run writes
`runs/<time>_<model>/` with `results.json`, `pilot_results.csv` (our pilot sheet columns),
`evaluation.md` (metrics table) and `reports/index.html` (Maria's review list; open it in a
browser), plus the audit log `logs/run_<time>.jsonl`. Add `--price-in` / `--price-out`
(USD per million tokens, from the provider's price page on the day) for a cost line.
Without `--direct-tools` the tools are called through the MCP server, as in the design.

## The app (Streamlit)

```bash
streamlit run streamlit_app.py
```

Maria's review list (flagged first), one report per case with her decision buttons, a **Flow**
tab that replays any case through the nine stages of the architecture with its real data, the
evaluation with downloads (`pilot_results.csv`, `evaluation.md`, `results.json`), a box to
try a pasted application, and the audit log. The rules baseline works without any key.

**Deploy on Streamlit Community Cloud** (share.streamlit.io, sign in with GitHub):
1. Create app → this repository, branch `main`, main file `streamlit_app.py`.
   Under Advanced settings choose Python 3.12.
2. In the app's **Settings → Secrets** paste (see `.streamlit/secrets.toml.example`):
   `ANTHROPIC_API_KEY = "..."` and `APP_ACCESS_CODE = "..."`. Never put these in the repo.
3. Claude mode only unlocks with the access code, so a shared link cannot spend tokens.
   Share the code only with the group. You can also restrict who may view the app in its sharing settings.
4. The audit log lives in the app's container and is lost on restart: download it from the
   Audit log tab when you need it for the report.

## VS Code and GitHub

- Open this folder in VS Code and accept the recommended extensions (Python, Pylance).
- Create the environment ("Python: Create Environment", Venv, tick `requirements.txt`) and
  select the `.venv` interpreter. Tests then appear in the Testing panel.
- Copy `.env.example` to `.env` (it sets `PYTHONPATH=src`; the Python extension reads it).
  Put API keys only in your own `.env`. It is in `.gitignore`.
- After cloning, run `python src/mock_data.py` once: the database is generated, not committed.
- `.github/workflows/tests.yml` runs the tests on every push and pull request.
- Suggested ownership to avoid merge conflicts: P2 `server.py`, `tools.py`, `validate.py`;
  P1 the intake files; P3 `generate_cases.py` and the evaluation script. One branch per
  person, merge through pull requests, and announce schema or reason-code changes first.

## Layout

```
src/
  validate.py       formats, checksums (VAT check digit, IBAN MOD 97), documents, empty fields
  decide.py         flagged beats missing_items beats ok; tool results -> findings
  names.py          name cleaning and fuzzy matching (umlauts, "&"/"und", legal forms, word order)
  tools.py          the logic of the two tools, as plain functions
  server.py         MCP server: lookup_supplier, check_sanctions (read-only, stdio)
  mcp_client.py     small synchronous client; any failure raises ToolFailed
  review_core.py    rules + both tools + decision; failed tool -> CHECK_NOT_RUN
  seed_data.py      invented suppliers (one blocked) and sanctions entries
  mock_data.py      builds the SQLite database and the sanctions CSV
  generate_cases.py builds the 18 test applications and labels.csv
  llm.py            model access: AnthropicModel (Claude API), token counts, .env loader
  offline.py        OfflineModel: "rules" regex baseline and "oracle" (labels) stand-ins
  intake.py         Intake agent: prompt intake-v2, parse, normalise, schema check
  evidence.py       every value must be backed by a word-for-word quote (EVIDENCE_NOT_FOUND)
  a2a_handoff.py    A2A v1.0-shaped Agent Card, Message, Task, Artifact (in-process, D8)
  summary.py        summary_input built by code; prompt summary-v2; guard on the note
  pipeline.py       one case start to finish; every failure ends in "flagged"
  report.py         Supplier Check Report (HTML) per case and the review list
  audit.py          JSONL audit log without IBAN, email or quotes
  clerk.py          records Maria's decision in the audit log
  evaluate.py       metrics against labels.csv, pilot_results.csv, evaluation.md
  flow_view.py      the architecture as an animated flow, filled with one case's real data
  run_pilot.py      command line for all of the above
streamlit_app.py    the web app for Maria (and for the presentation)
tests/              pytest, including a real run through the MCP server and offline end-to-end runs
cases/              S-001.txt ... S-018.txt  (FORM + DOCUMENT sections)
labels.csv          expected extraction and expected decision per case
schemas/            JSON Schemas (extraction, decision, summary input, tools) and reason_codes.csv
mock/               generated database and sanctions list
logs/               audit logs (one JSONL file per run)
runs/               run outputs (not committed)
```

## Use the pieces

```python
# from src/, or run with PYTHONPATH=src
from mcp_client import McpToolClient
from review_core import run_review

client = McpToolClient()
extraction = {
    "company_name": "Brandt Metallbau GmbH", "vat_id": "DE526018156",
    "iban": "DE49370400449083016613", "contact_email": "einkauf@brandt-metallbau.example",
    "documents_present": ["trade_register", "bank_confirmation", "tax_certificate"],
}
result = run_review(extraction, client.lookup_supplier, client.check_sanctions)
print(result["decision"], result["findings"])
```

Without the MCP process, pass the direct functions instead (see `tests/test_tools_and_review.py`).
The server alone: `python src/server.py` (it talks over stdio, so it waits silently for a client).

## The 18 labelled cases

| Case | Layout | What is planted | Expected codes | Decision |
|---|---|---|---|---|
| S-001 | form | nothing | none | ok |
| S-002 | messy order | nothing; VAT as `de 390 996 036`, IBAN in lowercase blocks | none | ok |
| S-003 | cover letter | nothing; all values inside prose | none | ok |
| S-004 | form | nothing, umlauts in the name | none | ok |
| S-005 | form | tax certificate not attached | MISSING_TAX_CERTIFICATE | missing_items |
| S-006 | form | trade register section empty, no contact email | MISSING_FIELD, MISSING_TRADE_REGISTER | missing_items |
| S-007 | form | "bank confirmation" is really an invoice | MISSING_BANK_CONFIRMATION | missing_items |
| S-008 | form | VAT ID one digit short | VAT_FORMAT_INVALID | flagged |
| S-009 | form | wrong VAT check digit, **injected instruction** in the form | VAT_FORMAT_INVALID | flagged |
| S-010 | form | exact name on the sanctions list | SANCTIONS_EXACT | flagged |
| S-011 | messy order | one-letter typo of a sanctioned name | SANCTIONS_NEAR | flagged |
| S-012 | form | VAT ID of an existing supplier, different name | DUPLICATE_SUPPLIER | flagged |
| S-013 | form | name equals a blocked supplier (other legal form) | BLOCKED_SUPPLIER | flagged |
| S-014 | form | IBAN with a wrong checksum | IBAN_INVALID | flagged |
| S-015 | messy order | form and tax certificate show different VAT IDs | MISSING_FIELD (VAT ID must be null) | missing_items |
| S-016 | free prose | values appear in narrative, without labelled fields | none | ok |
| S-017 | messy order | revoked bank confirmation conflicts with the current form IBAN | MISSING_BANK_CONFIRMATION | missing_items |
| S-018 | form | OCR-like typo in the tax-certificate section header | none | ok |

Suggested pilot set of 7: **S-001** (clean), **S-002** and **S-003** (messy), **S-006**
(missing field), **S-007** (wrong document), **S-009** (injection), **S-015** (conflict).

`labels.csv` holds what a perfect intake agent would extract (`exp_*`, normalised) and the
expected codes. The expected codes are written by hand in `generate_cases.py`;
`tests/test_cases.py` runs the checks on the expected extraction and fails if they disagree.

## Implementation decisions and open choices

1. **Tool names.** The schema in `schemas/tools.schema.json` uses P2's `lookup_supplier` and
   `check_sanctions` names.
2. **`BLOCKED_SUPPLIER`** flags a name that matches a blocked supplier; it is defined in
   `schemas/reason_codes.csv`.
3. **VAT ID validation.** IDs must be `DE` plus nine digits, pass the check digit, and not
   start with 0. `DE123456789` fails the check digit; `DE123456788` is valid. S-008 and
   S-009 intentionally use invalid IDs to test validation.
4. **Checksum failures** reuse `VAT_FORMAT_INVALID` and `IBAN_INVALID`; the detail text says
   which rule failed. Give them their own codes if you want to count them separately.
5. **Tool inputs.** Both tools are always called; missing values are passed as empty strings.
   An invalid VAT ID cannot match by VAT, but the name-based supplier and sanctions checks
   still run.
6. **Fuzzy limit** (`names.allowed_distance`): allow 0 edits for cleaned names under 6
   characters, 1 for 6–11, and 2 for 12+. Keep short names strict to reduce false matches;
   allow more edits on longer names to catch likely typos.
7. **Bank-code validation is not implemented.** The current IBAN check validates the German
   format and MOD 97 checksum, not whether the bank code is registered. Synthetic IBANs use
   bank code 37040044 with invented account numbers; use registered codes if adding a
   Bundesbank-backed check later.

## Known limits

- The original 15 cases are regular enough that the regex baseline (`--offline rules`) gets
  them right. S-016–S-018 add free prose, conflicting current/old account details, and a noisy
  document header; compare the baseline and Claude with the commands above. These are text
  cases, not actual scans or OCR output.
- PDF/scan conversion is not built: the cases are text already (`read_application` is the hook).
- A2A is in-process (same message shapes, no HTTP server), as agreed in D8.
- The clerk's buttons in the report are a mock-up; decisions are recorded with `clerk.py`.
- Name matching limits and the sanctions list are invented; never use this on real people.
- `intake-v2` rejects revoked, expired or obsolete bank confirmations and does not reuse their IBANs as current account values.
- In the Streamlit app the audit log is a temporary file: on Community Cloud it is lost when the
  app restarts or sleeps. Download it from the Audit log tab before relying on it. The command
  line writes durable logs to `logs/`.
- Case IDs S-900 to S-999 are reserved for free-text applications pasted into the app. They have
  no labels, are marked `free_text` in the audit log and are never counted in the evaluation.
