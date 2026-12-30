# Milestone 2: Document Reading and Validation

This milestone adds fictional document uploads, text extraction, AI-assisted structured extraction,
validation and staff review. Python reads and validates the files; the configured model proposes
fields; people decide what becomes trusted case data. M2 calls the model directly through the
existing connector; LangGraph orchestration starts in [M3](milestone-3-agentic-intake.md).

**Prerequisites:** [Milestone 1](milestone-1-case-engine.md) must be runnable. Use only fictional
files from the [data plan](synthetic-dataset-plan.md).

**Status:** Implemented in the local UI/API. Configure the [AI model](ai-model-setup.md) before
uploading text-readable files; without a profile, originals are still stored and marked for retry or
manual review.

## Scope

| Supported | Handling |
|---|---|
| `.txt` (UTF-8) | Read with the standard library; one logical page. |
| `.pdf` with a text layer | Text per page with `pypdf`; maximum 30 pages, 8 MiB and 80,000 extracted characters. |
| Image-only (scanned) PDF | No OCR in M2. Mark `NO_TEXT_LAYER`; staff enter values manually. |
| Encrypted, oversized or other formats | Rejected with a visible reason. |

## Python versus human

| Step | Owner |
|---|---|
| Type, size and signature check (`%PDF-`), SHA-256, immutable storage, text per page | Python |
| File metadata and duplicate detection | Python |
| Candidate document type and typed fields with page/quote evidence | AI, constrained by a Pydantic schema |
| Quote/page verification, normalization, totals, duplicate and cross-document checks | Python |
| Accept, correct or reject the proposed field set | Human, one batch review |
| Record accepted values with provenance | Python (`ClaimEngine` command); never direct from model output |

## Pipeline

1. Validate the upload and compute its checksum; flag duplicates.
2. Store the original under `data\working\documents\CASE-ID\` and never modify it.
3. Extract page text (`.txt` = page 1). Empty PDF text → `NO_TEXT_LAYER`.
4. Send the document's page text with a Pydantic extraction schema. The model proposes its type
   and candidate values with source page and exact supporting quote; Python then enforces the
   allowlist of fields for that proposed type.
5. Validate the response against Pydantic; reject malformed output. Python verifies that cited
   pages exist and quotes occur in extracted page text, then normalizes dates and INR amounts.
6. Run arithmetic, duplicate and cross-document checks against already reviewed case evidence.
7. Save a proposal record; do not write proposed values to trusted case facts.
8. Show the proposal, source page/quote and any warnings together. Staff accept, correct or reject
   the batch; mismatched or missing fields are highlighted, not silently filled.
9. Record the model proposal and staff decision/provenance in case history.

The model must return `unknown`/`not legible` rather than infer an absent value. Confidence below
0.70 is marked `LOW_CONFIDENCE` and is not prefilled; confidence never substitutes for source
evidence or approval.

## Extraction result

```json
{
  "document_type": {
    "value": "BILL", "source_page": 1, "source_quote": "Hospital Bill",
    "normalized_value": "BILL", "status": "SUPPORTED"
  },
  "fields": [
    {
      "field": "bill_date", "status": "SUPPORTED",
      "candidates": [{
        "value": "04-03-2026", "normalized_value": "2026-03-04",
        "source_page": 1, "source_quote": "Bill Date: 04-03-2026",
        "confidence": 0.96, "status": "SUPPORTED"
      }]
    },
    {
      "field": "total_amount", "status": "SUPPORTED",
      "candidates": [{
        "value": "1250.00", "normalized_value": 125000,
        "source_page": 1, "source_quote": "Total Amount: Rs 1,250.00",
        "confidence": 0.98, "status": "SUPPORTED"
      }]
    }
  ]
}
```

Python derives field status after checking the response: `SUPPORTED`, `LOW_CONFIDENCE`,
`UNSUPPORTED_QUOTE`, `INVALID`, `AMBIGUOUS` or `MISSING`. Only supported proposals prefill the
batch review. The model's suggested document type remains unconfirmed until staff saves the review.
Staff may correct any proposal manually; all fields remain proposals until review.

## Automation and review gate

Everything up to staff review runs automatically on upload. Gate 1 is one batch review, not a
manual approval between extraction steps.

| Trigger | Runs automatically (Python) | Pauses for staff when |
|---|---|---|
| Upload | File checks, checksum, duplicate flag, storage, page text, model extraction, schema/quote checks, normalization | File rejected, model unavailable, or `NO_TEXT_LAYER` |
| Extraction done | Line-item totals, repeated bill numbers and cross-document comparison with reviewed documents | Any field is unsupported, low-confidence, ambiguous, missing or invalid; checks conflict |
| All fields supported, no findings | Show proposed fields pre-filled with source evidence | **Gate 1:** staff accept or edit the batch; no AI result is auto-written as a fact |
| New upload | Store a distinct immutable document and proposal; exact duplicate checksums are flagged | Staff reviews the new proposal |

## Deterministic checks

- Line items add up to the printed total (no tolerance unless configured).
- Patient name/reference and admission/discharge dates agree across reviewed documents.
- Repeated checksums and repeated bill numbers are flagged.
- Expected-document checklists and policy date windows are deferred to M3/M4; medical relatedness
  stays a human decision.
- Findings carry a rule ID for staff review.

## Safety

- Fictional documents only. Treat file content as untrusted data: limit size and page count,
  reject encrypted PDFs and never execute embedded content.
- Never overwrite an original or silently replace a value; corrections are review events.
- Explicit workspace reset removes `data\working\documents` originals along with the working case data.

## Evaluation (deferred until the app is complete)

Hand-label expected fields and supporting page/quotes for each fictional document; keep labels
separate from prompts and model inputs. Measure exact-match accuracy, source-quote validity,
unsupported-field escalation and the **silent-error rate** (target zero).

## Demo and release checks

Upload a clean sample from `data\mock\documents` and the deliberately inconsistent Karthi receipt
from `data\mock\variants`. Show verified page quotes and the line-total finding, then correct or
reject a field in one batch review. Try a text-layer PDF and an image-only PDF separately to see
the supported and `NO_TEXT_LAYER` paths. Both proposal and correction stay in the audit trail.

**Release 2 is complete when:**
- Every document-supported accepted value links to its source page and quote; manual entries are
  marked `STAFF_MANUAL` and retain reviewer/time.
- Unsupported, ambiguous and missing values are visibly queued for review.
- The event history keeps both proposals and corrections.

## What you learn

Safe file handling, model-assisted structured extraction, Pydantic contracts, provenance,
deterministic validation, review queues and audit. Only reviewed facts become evidence for M3–M4.
