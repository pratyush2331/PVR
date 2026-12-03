import re
from datetime import date
from difflib import SequenceMatcher
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

CategoryId = Literal["FIRE_SAFETY", "FSSAI", "SHOP_ACT", "ELECTRICITY_BOARD"]
CATEGORIES = {
    "FIRE_SAFETY": "Fire Safety NOC",
    "FSSAI": "FSSAI Licence",
    "SHOP_ACT": "Shop & Establishment Act",
    "ELECTRICITY_BOARD": "Electricity Board",
}
NUMBERS = dict(
    zip(
        CATEGORIES, ["NOC number", "FSSAI licence number", "Registration number", "Installation number"]
    )
)
COMMON = {
    "authority": "Issuing authority",
    "name": "Premises name",
    "address": "Premises address",
    "locality": "Locality",
    "city": "City",
    "state": "State",
    "entity": "Licence holder",
    "issued": "Date of issue",
    "until": "Valid until",
}
EXTRAS = dict(
    zip(CATEGORIES, ["Fire department", "Food business type", "Establishment type", "Sanctioned load"])
)
SCHEMAS = {c: {"number": NUMBERS[c], **COMMON, "category_detail": EXTRAS[c]} for c in CATEGORIES}
PERMISSIONS = {
    "Cinema Manager": ["cases", "submit", "registry"],
    "Regional Head": ["cases", "review", "registry", "export"],
    "Compliance Administrator": [
        "cases",
        "review",
        "registry",
        "configure",
        "audit",
        "evaluate",
        "export",
    ],
    "System Administrator": ["users", "operations"],
}
MESSAGES = {
    "RC-BLANK": "Upload a legible, complete PDF within the size and page limits.",
    "RC-CATEGORY": "Check the detected certificate type and submit it under the correct category.",
    "RC-PROPERTY": "Check the premises and upload the certificate for the declared property.",
    "RC-INCOMPLETE": "Inspect the missing or uncertain fields against the source certificate.",
    "RC-CONFIDENCE": "Verify the certificate type against the original document.",
    "RC-SERVICE": "Check provider configuration and service access, then retry this run.",
    "RC-REVIEW": "Read the reviewer’s reason and supply a corrected certificate.",
}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Rules(Strict):
    messages: dict[str, str] = Field(default_factory=lambda: MESSAGES.copy())
    classification: float = Field(0.8, ge=0, le=1)
    extraction: float = Field(0.8, ge=0, le=1)
    match: float = Field(0.85, gt=0, le=1)
    partial: float = Field(0.6, ge=0, le=1)
    weights: dict[str, float] = Field(
        default_factory=lambda: {"name": 0.4, "locality": 0.25, "city_state": 0.2, "entity": 0.15}
    )
    near_days: int = Field(90, ge=0, le=365)
    fiscal_start: int = Field(4, ge=1, le=12)
    blank_white_level: int = Field(249, ge=240, le=255)
    min_chars: int = Field(30, ge=1)
    max_pages: int = Field(40, ge=1, le=100)
    max_blank_ratio: float = Field(0.5, ge=0, le=1)
    min_ocr_chars: int = Field(20, ge=1)
    min_density: float = Field(0.000025, ge=0)

    @model_validator(mode="after")
    def bands(self):
        if set(self.messages) != set(MESSAGES) or any(
            not value.strip() for value in self.messages.values()
        ):
            raise ValueError("Provide an actionable message for every closed reason code.")
        if (
            self.partial >= self.match
            or set(self.weights) != {"name", "locality", "city_state", "entity"}
            or any(v < 0 for v in self.weights.values())
            or abs(sum(self.weights.values()) - 1) > 1e-8
        ):
            raise ValueError("Weights must total one and partial must be below match.")
        return self


def quarter(day, rules):
    year = day.year - int(day.month < rules.fiscal_start)
    return f"FY{year}-{str(year + 1)[2:]} Q{(day.month - rules.fiscal_start) % 12 // 3 + 1}"


def validity(until, days, as_of=None):
    if not until:
        return "Unknown"
    remaining = (date.fromisoformat(until) - (as_of or date.today())).days
    return "Expired" if remaining < 0 else "Near-expiry" if remaining <= days else "Valid"


def norm(value):
    return " ".join(sorted(re.findall(r"[^\W_]+", str(value or "").casefold())))


def similarity(a, b):
    x, y = norm(a), norm(b)
    return SequenceMatcher(None, x, y, autojunk=False).ratio() if x and y else 0.0


def match_property(extracted, prop, rules):
    scores = {}
    comparisons = {}
    for k in rules.weights:
        if k == "city_state":
            a, b = [
                " / ".join(v.get(x, "") or "" for x in ("city", "state")) for v in (extracted, prop)
            ]
            score = float(
                all(
                    norm(extracted.get(x)) and norm(extracted.get(x)) == norm(prop[x])
                    for x in ("city", "state")
                )
            )
        else:
            a, b = extracted.get(k), prop[k]
            choices = [b, *prop.get("aliases", [])] if k == "name" else [b]
            score = max(similarity(a, v) for v in choices)
        scores[k] = score
        comparisons[k] = {"extracted": a, "registry": b, "weight": rules.weights[k]}
    total = sum(scores[k] * w for k, w in rules.weights.items())
    return {
        "verdict": "MATCH"
        if total >= rules.match
        else "PARTIAL_MATCH"
        if total >= rules.partial
        else "MISMATCH",
        "score": total,
        "threshold": rules.match,
        "attribute_scores": scores,
        "comparison": comparisons,
        "registry_version": prop["version"],
    }
