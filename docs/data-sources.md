# Data Sources for the India Health Claims Learning Project

**Checked: 25 December 2026.** This guide records what can be collected from public sources, what is only a specification or test environment, and what must be created as fictional project data. The project is for private/retail and group health insurance in India.

## The important finding

No open, official Indian **patient-level private health-insurance claims dataset** was identified in the sources checked. Public programme dashboards and some government datasets show aggregate counts or amounts, not connected patient journeys with policies, bills, clinical records and insurer decisions. Do not treat aggregate statistics as test claims.

You can still build the whole project with a small synthetic dataset. Use public documents to understand formats and rules; write original mock policies, cases, bills and payer replies yourself.

## Source directory

| What you need | Source to use | What it provides | Important limit |
|---|---|---|---|
| Synthetic patient records and FHIR examples | [Synthea sample downloads](https://synthetichealth.github.io/downloads.html), [Synthea project](https://github.com/synthetichealth/synthea) | Sample records in FHIR R4 and other formats; you can also generate your own synthetic population. | It is not India-specific and contains no Indian policy or claims decisions. Use it to learn formats, not as the project's Indian claims dataset. |
| Health-insurance rules | [IRDAI website](https://irdai.gov.in/), search for **Master Circular on Health Insurance Business, 29 May 2024** | Regulatory source for cashless processing and other requirements. The circular sets the 1-hour initial cashless decision and 3-hour discharge authorization timelines. | The circular is not an individual product policy. Check later amendments and the exact product wording before encoding any rule. |
| Real product wording for study | Product-document pages on individual insurer websites; look for the policy wording and Customer Information Sheet (CIS). | Examples of how benefits, exclusions, limits, waiting periods and claim documents are described. | Product and version matter. Read for learning, record the effective date, and create your own short mock wording rather than copying insurer text into the demo. |
| Indian health-data profiles | [ABDM/NRCeS FHIR implementation guide](https://docs.abdm.gov.in/docs/hiecm/v3/resources/standards/fhir/nrces) | India-specific FHIR R4 profiles and implementation guidance. | Describes structure and conformance, not real claims data. |
| National terminology | [Bharat Health Terminology Service documentation](https://docs.abdm.gov.in/docs/hiecm/v3/resources/standards/bhts) | Guidance for terminology lookup/validation, including ICD-10, SNOMED CT, LOINC and ABDM code systems. | Check access terms and licensing of terminology content before use. Start with fictional `DEMO_*` codes if needed. |
| Claims-exchange specification | [NHCX website](https://nhcx.abdm.gov.in/) and [NHCX Implementation Guide for Payers (2026)](https://abdm.gov.in/strapicms/uploads/NHCX_Implementation_Guide_for_Payers_2026_1_66f3fbcee1.pdf) | Public claim-exchange specifications and FHIR message guidance; useful for a later mock channel adapter or validator. | NHCX transports standardized messages; it is not a public dump of claim records and does not itself adjudicate a claim. Use synthetic bundles only. |
| Simulated integration environment | [ABDM Developer Sandbox](https://sbxai.abdm.gov.in/), [sandbox access instructions](https://docs.abdm.gov.in/docs/hiecm/v3/getting-started/sandbox) | Simulated participants and test workflows for ABDM integrations. | API credentials and access may require an application and approval. Do not make the learning plan depend on immediate access. |
| NHCX simulated payer/provider flows | [NHCX Agentic AI Sandbox](https://nhcxai.abdm.gov.in/) | Describes a sandbox for simulated eligibility, pre-auth, claim and payment scenarios. | Check current registration/access conditions. It is a test environment, not permission to access production claims. |
| Bills, receipts, clinical reports and letters | Create with your own fictional templates. | Exactly the document bundles needed for rule-based extraction, validation, RAG and evaluation. | Never scrape or reuse real patient letters, bills or reports. |
| Expected labels and eval answers | Write and review by hand against your mock policy and scenario. | Known answers for path selection, extraction, dates, evidence, safe next step and escalation. | Keep the answer key separate from model inputs and retrieval documents. |

## What “live data” means for this project

There are three different things that are easy to confuse:

1. **Public documents/specifications** (IRDAI circulars, FHIR guides, policy PDFs): good for understanding terminology and message structure.
2. **Public aggregate statistics** (dashboards): useful for background charts, not for individual case processing.
3. **Sandbox data** (ABDM/NHCX simulated participants): useful for integration tests, but access can require registration and the data is simulated.

None of these gives you an open, joined-up set of real private insurance cases. The safest and most practical plan is therefore to make all patient-level examples fictional.

## Source-handling checklist

For each public reference you use:

- Record its title, publisher, URL, publication/effective date and the date you checked it.
- Save only material you are allowed to retain; do not copy insurer documents into a public demo corpus without checking reuse terms.
- Keep regulatory rules, product-specific policy terms, technical profiles and your mock assumptions in separate source categories.
- Version the source-to-rule mapping. A source change should create a review task, not silently rewrite past case outcomes.
- Verify dates, deadlines, and coverage against the exact policy version used in a fictional case.

For the detailed fictional records and document bundles, see the [Synthetic Dataset Build Plan](synthetic-dataset-plan.md). For the four implementation releases, see the [milestone guides](selected-projects.md#milestones).
