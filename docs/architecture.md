# Design and implementation plan

Source: document.pdf, particularly slides 4–10 and the I1–I6 specifications. Deliver foundation and migrations, graph and storage, role-scoped screens and review, then benchmarks, instrumentation and AWS adapters. Exercise the public upload-to-workbench path at each integration boundary.

## Decisions from the blueprint

A quarterly case belongs to one property and one category. Each submission is an immutable version. SHA-256 detects duplicates. Gate 1 rejects unreadable input to quarantine. Classification precedes a deterministic declared-category comparison. Extraction binds fields to category and page evidence. AI normalization supplies components to a weighted property check. All four workbench gates must pass for automated validation. Regional approval is a subsequent human decision. Three automatic rejection codes correspond to blank/illegible, wrong category and property mismatch. Human decisions preserve the original run. The external KPMG portal is outside this system.

## Local architecture

React → same-origin Vite proxy → FastAPI → SQLAlchemy/SQLite. A controlled LangGraph invokes schema-bound agents through an injected provider. Only application services persist results. Documents live in local storage or an existing S3 bucket. Model inference uses the synthetic fixture provider or Bedrock Converse. The UI reads persisted results and a separate, labeled benchmark population. No Azure services or cloud hosting.

## Provisional business settings

The PRD requires owner approval of schema, confidence floors, matching bands, weights, reporting quarter and near-expiry window. Seed values are demonstration settings. Fiscal year begins in April by default. Expiry is inclusive through the printed date. Partial matches below the pass threshold receive RC-PROPERTY. An unavailable OCR service or missing field requires intervention. Typed category-specific number labels and common identity/date fields are starter schemas. A published configuration and property snapshot accompanies every run. Synthetic benchmark targets follow slide 5. Live use requires independently labeled representative records and owner sign-off.

