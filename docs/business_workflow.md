# Case handling and assumptions

Slide 7 determines the four visible gates. Processing events additionally distinguish classification from deterministic category comparison and normalization from deterministic scoring. Each terminal run stores an automatic outcome or operational error. Review and re-upload append history. A quarterly case is unique across property, declared category and fiscal quarter. A corrected declaration is archived in audit and prior run snapshots.

| Decision | Deterministic rule | Action |
| --- | --- | --- |
| RC-BLANK | File, page, integrity, density or legibility check failed | Inspect measured intake details and re-upload |
| RC-CATEGORY | Detected type differs from the published mapping | Correct the declaration or supply another certificate |
| RC-PROPERTY | Weighted score below the pass floor | Inspect the exact comparisons and weights |
| RC-CONFIDENCE | Classifier confidence below floor | Hold for a reviewer |
| RC-INCOMPLETE | Required field missing, unreadable, uncertain or below floor | Hold for a reviewer |
| RC-SERVICE | Processing provider unavailable or output invalid | Fix configuration and retry |
| RC-REVIEW | Human decision requiring correction | Read the reviewer justification |

Scores use case-folded, sorted alphanumeric tokens and sequence similarity. The best approved alias may satisfy the name comparison. City and state require both components to match. Missing evidence contributes zero. All four weights total one. Date normalization accepts ISO, day/month/year and day-month-year (numeric or abbreviated English month). Unsupported dates stay uncertain. Dates use the local business day and are inclusive through valid-until. The validity horizon is independent of reviewer approval.

Local policy starts at classifier/extractor confidence 0.80, match 0.85, partial 0.60 and a 90-day near-expiry window. Property name, locality, city/state and entity weights start at 0.40/0.25/0.20/0.15. Fire, food licence, establishment registration and electrical installation each have their own number label and optional category detail. Additional published schema fields are required. A scanned page sampled at 128 pixels on its longer edge is treated as white when every sampled grayscale value meets the configurable blank_white_level (249/255 by default). These settings require business approval before use with real compliance records.

## Access

| Role | Scope |
| --- | --- |
| Cinema Manager | Own cases at assigned properties, submit, correct and inspect |
| Regional Head | Assigned properties, review, override with justification and export |
| Compliance Administrator | Consolidated cases, review, registry, publish schema/mapping/threshold releases, evaluation, audit and export |
| System Administrator | Account assignments, credentials, application size/session settings and operational telemetry |

The review screen keeps the source version alongside field evidence, decisions and snapshot. Approval follows automated validation. Overrides may approve exceptions with a recorded reason. Expiry reporting includes validated and approved cases with known dates. SEBI/NSE exports are working CSV reports for internal review.

