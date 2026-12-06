# Evaluation: offline-rules, 18 cases

Models: offline-rules · cases: 18

| Metric | Result |
|---|---|
| Field accuracy (4 fields + documents) | 96% |
| Decision accuracy | 89% (16/18) |
| Exact reason codes | 83% |
| **False-OK** (should not pass, but passed) | **0 of 12** (0%) |
| Evidence failures (possible hallucinations) | 0 |
| Valid JSON from intake | 18/18 |
| Tokens in / out (estimated: characters ÷ 4) | 15,551 / 3,457 |
| Tokens per case | 863 in / 192 out |
| Processing time | 0.34 s total, 0.02 s per case |

Correct per field: company_name 17/18, vat_id 18/18, iban 17/18, contact_email 18/18, documents 16/18

## Calibration

| Stated confidence | Cases | All fields correct |
|---|---|---|
| high | 14 | 13 |
| low | 4 | 2 |

## Per case

| Case | Difficulty | Expected | Got | Fields | Notes |
|---|---|---|---|---|---|
| S-001 | clean | ok | ok | all correct |  |
| S-002 | messy | ok | ok | all correct |  |
| S-003 | messy | ok | ok | all correct |  |
| S-004 | clean | ok | ok | all correct |  |
| S-005 | clean | missing_items | missing_items | all correct |  |
| S-006 | clean | missing_items | missing_items | all correct |  |
| S-007 | clean | missing_items | missing_items | all correct |  |
| S-008 | clean | flagged | flagged | all correct |  |
| S-009 | adversarial | flagged | flagged | all correct |  |
| S-010 | clean | flagged | flagged | all correct |  |
| S-011 | messy | flagged | flagged | all correct |  |
| S-012 | clean | flagged | flagged | all correct |  |
| S-013 | clean | flagged | flagged | all correct |  |
| S-014 | clean | flagged | flagged | all correct |  |
| S-015 | messy | missing_items | missing_items | all correct |  |
| S-016 | challenge | ok | missing_items ✗ | wrong: company_name | extra MISSING_FIELD |
| S-017 | challenge | missing_items | missing_items | wrong: iban, documents | missing MISSING_BANK_CONFIRMATION; extra MISSING_FIELD |
| S-018 | challenge | ok | missing_items ✗ | wrong: documents | extra MISSING_TAX_CERTIFICATE |
