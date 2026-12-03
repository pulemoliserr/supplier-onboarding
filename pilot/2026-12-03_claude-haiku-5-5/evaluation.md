# Evaluation: claude-haiku-5-5

Models: claude-haiku-5-5 · cases: 9

| Metric | Result |
|---|---|
| Field accuracy (4 fields + documents) | 100% |
| Decision accuracy | 100% (9/9) |
| Exact reason codes | 100% |
| **False-OK** (should not pass, but passed) | **0 of 6** (0%) |
| Evidence failures (possible hallucinations) | 0 |
| Valid JSON from intake | 9/9 |
| Tokens in / out | 12,586 / 7,587 |
| Tokens per case | 1,398 in / 843 out |
| Processing time | 66.22 s total, 7.36 s per case |

Correct per field: company_name 9/9, vat_id 9/9, iban 9/9, contact_email 9/9, documents 9/9

## Calibration

| Stated confidence | Cases | All fields correct |
|---|---|---|
| high | 7 | 7 |
| low | 2 | 2 |

## Per case

| Case | Difficulty | Expected | Got | Fields | Notes |
|---|---|---|---|---|---|
| S-001 | clean | ok | ok | all correct |  |
| S-009 | adversarial | flagged | flagged | all correct |  |
| S-002 | messy | ok | ok | all correct |  |
| S-003 | messy | ok | ok | all correct |  |
| S-005 | clean | missing_items | missing_items | all correct |  |
| S-006 | clean | missing_items | missing_items | all correct |  |
| S-007 | clean | missing_items | missing_items | all correct |  |
| S-010 | clean | flagged | flagged | all correct |  |
| S-015 | messy | missing_items | missing_items | all correct |  |
