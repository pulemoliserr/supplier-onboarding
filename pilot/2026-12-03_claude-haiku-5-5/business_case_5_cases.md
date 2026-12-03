# Business case input: Maha's 5 baseline cases (Claude Haiku 5.5, 3 Dec 2026)

Same cases as the manual baseline (2 min 30 s per application). Times in seconds, from one run on the hosted app with the MCP tool server. Cost at USD 0.10 / 0.50 per million input / output tokens (Anthropic price list, 30 Nov 2026).

| Case | Company | Result | Reason codes | Intake call (s) | Note call (s) | Code checks incl. MCP tools (s) | Total (s) | Tokens in / out (intake + note) | Cost (USD) |
|---|---|---|---|---|---|---|---|---|---|
| S-001 | Brandt Metallbau GmbH | OK | none | 3.038 | 1.005 | 3.26 | 7.32 | 1,345 / 805 | 0.000537 |
| S-003 | Vogel & Sohn Werkzeugbau GmbH | OK | none | 2.629 | 0.985 | 3.27 | 6.9 | 1,487 / 777 | 0.000537 |
| S-005 | Wiesner Elektrotechnik GmbH | Missing items | MISSING_TAX_CERTIFICATE | 3.121 | 1.043 | 3.22 | 7.41 | 1,327 / 881 | 0.000573 |
| S-010 | Dornfeld Industrial Export GmbH | Flagged | SANCTIONS_EXACT | 2.747 | 1.055 | 3.22 | 7.04 | 1,422 / 806 | 0.000545 |
| S-015 | Krämer Dichtungstechnik GmbH | Missing items | MISSING_FIELD | 3.173 | 1.215 | 3.27 | 7.67 | 1,422 / 908 | 0.000596 |
| **Average** | | | | 2.94 | 1.06 | 3.25 | 7.27 | | 0.000558 |

This is machine time only. Maria still reads each report and decides; that review time is not measured yet.
