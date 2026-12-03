# Benchmark execution

The seed creates twelve synthetic labeled PDFs across the four categories. The set includes blank, wrong-category, wrong-property, expired, near-expiry and incomplete scenarios. Evaluation reads the original stored files and executes the same graph as upload. Model outputs never become ground truth. Records carry the declared property, category and expected type, fields, property verdict, status and reason. Use Export labels to obtain the exact import format. Register a new dataset to preserve historical labels. Production-quality claims require a representative, manually reviewed benchmark.

From backend run `..\.venv\Scripts\python.exe -m app.seed --evaluate synthetic-v1`. Append --output report.json to save a detailed CLI evaluation report. Compliance administrators can execute, compare and export runs in the UI. POST /api/v1/evaluations/datasets/{id}/run accepts casefold, text_similarity, date_tolerance_days and a targets dictionary. Defaults use exact normalized text and zero date tolerance.

Each metric records its numerator and denominator. Classification includes blank interception. Blank detection uses known blank records. Extraction counts agreement for each expected field. Property accuracy counts expected verdicts. Outcome coverage and straight-through rate count validated or automatically rejected outcomes. A manual hold is a completed processing path and misses the terminal business outcome target. Rejection completeness checks the closed automatic taxonomy. Traceability checks the source can be read, the run has steps and non-null fields have evidence. Empty denominators display as unavailable. Per-document differences identify incorrect values and outcome disagreements.

Seeded metrics describe only these fixtures and the configured fixture reader. The synthetic baseline has one unresolved hold by design. Measures in the Control Tower label benchmark accuracy separately from the operational case population.

