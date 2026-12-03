# API, repository and operations

FastAPI generates interactive API documentation at /api/docs and machine-readable contracts at /api/openapi.json. Authenticate with POST /api/v1/auth/login before protected requests. HttpOnly, SameSite cookies expire and are revoked on logout or account changes. Browser traffic uses the Vite same-origin proxy. Collection filters include category, property, quarter, region, status, population, expiry_from and expiry_to. Case, audit, expiry and rejection lists accept page and size. Upload transport accepts files up to 100 MiB. The smaller configurable business limit is applied by the intake gate and produces a quarantined rejection. Case ordering supports updated, created, property, status and until.

## Database

Roles and permissions join through role_permissions. Users have assignments and expiring hashed sessions. Registry entries own aliases. Each configuration release owns four category mappings and schemas. Cases own document_versions. Versions link content-addressed documents to submissions. Each processing run owns gate_results, extracted_attributes, property_matches and rejection records. Reviews point to a specific case and run. Audit events record actor, entity, action, UTC timestamp and change details. Evaluation datasets hold reviewed labels and immutable document references. Evaluation runs persist denominators, predictions, differences, targets and configuration provenance. The system_configuration table controls local operational settings. Binary files live in storage. Schema migrations run from backend with alembic upgrade head.

## Observability

System administrators can open System Observability for spans, logs, error counts, model calls, token consumption and retries. Authenticated /api/v1/metrics serves Prometheus exposition. Counters and histograms describe the current server process. Runs and gate measurements persist across restarts. data/operations.jsonl and data/traces.jsonl rotate at 4 MB with three backups. Correlate run_id, document_id, request_id, trace_id and parent/span IDs. Bedrock usage logs include estimated USD only when both per-million-token rates are configured. JSON logs omit document text, credentials and passwords. The workbench intentionally exposes source evidence to authorized users.

## Troubleshooting

- Windows Store python alias opens or fails. Pass the absolute interpreter to scripts/setup.ps1 -PythonPath. Subsequent commands use the venv executable directly.
- Windows native-module policy. The dependency set uses portable Rollup WASM and pins a Windows-compatible ormsgpack wheel. Use npm ci from the lockfile.
- API reports unavailable tables. From backend run the Alembic upgrade, then the seed command once.
- Upload stops at intake. Open the intake result for pages, characters, blank ratio and density. For scans, configure DOCUMENT_PROCESSOR_PROVIDER=local_ocr, install Tesseract language data and set TESSDATA_PREFIX in the server process. Default PDF processing reads embedded text. Missing OCR support results in a recoverable processing error.
- An interrupted server left a processing run. Inspect the case and use Retry processing after its ten-minute active-run window. An operational failure supports immediate retry.
- Duplicate uploads return HTTP 409. Open the existing case. A correction attaches a new document version. A corrected declaration can reuse the original case's binary.
- Service start failed. Inspect data/api.stderr.log and data/ui.stderr.log. Ports 8000 and 5173 must be available. To stop the local servers, close foreground terminals or use Stop-Process on the specific PIDs printed by scripts/start.ps1.

