import argparse
import json
import os
import secrets
from datetime import date, timedelta
from pathlib import Path

import pymupdf

from . import db as m
from .auth import password_hash
from .config import DATA, settings
from .evaluations import evaluate
from .policy import CATEGORIES, PERMISSIONS, SCHEMAS, Rules
from .services import release, rows, submit

USERS = dict(zip(["manager", "regional", "compliance", "admin"], PERMISSIONS))
PROPS = [
    ("KOC-01", "Harbour Square", "Marine Drive", "Kochi", "Kerala", "South"),
    ("BLR-02", "Garden Forum", "Whitefield", "Bengaluru", "Karnataka", "South"),
    ("MUM-03", "Westgate Cinema", "Andheri", "Mumbai", "Maharashtra", "West"),
    ("DEL-04", "Capital Arcade", "Saket", "New Delhi", "Delhi", "North"),
]


def publish(db, rules, schemas, mappings):
    item = m.Release(rules=rules)
    db.add(item)
    db.flush()
    db.add_all([m.Schema(release=item.id, category=k, fields=v) for k, v in schemas.items()])
    db.add_all([m.Mapping(release=item.id, category=k, detected=v) for k, v in mappings.items()])
    return item


def pdf(category, values, index):
    with pymupdf.open() as doc:
        page = doc.new_page()
        if category:
            page.draw_rect((0, 0, 595, 106), fill=(0.06, 0.11, 0.19))
            page.insert_text(
                (38, 43), "SYNTHETIC TRAINING CERTIFICATE", color=(1, 0.77, 0.27), fontsize=11
            )
            page.insert_text((38, 78), CATEGORIES[category], color=(1, 1, 1), fontsize=25)
            y = 146
            for k, label in SCHEMAS[category].items():
                if values.get(k):
                    page.insert_text((38, y), f"{label}: {values[k]}", fontsize=11)
                    y += 27
            page.insert_text(
                (38, 740), f"Fictional specimen {index} / internal demonstration only", fontsize=10
            )
        return doc.tobytes()


def seed(db, password=None):
    if (
        settings.app_env == "production"
        or settings.llm_provider != "mock"
        or settings.storage_provider != "local"
    ):
        raise RuntimeError(
            "Use local mock inference and local storage to generate demonstration records."
        )
    if db.get(m.Dataset, "synthetic-v1"):
        print("Repository already initialized.")
        return
    if release(db):
        raise RuntimeError(
            "Demo initialization was interrupted. Inspect local records and use --reset-demo to restart an exclusively synthetic repository."
        )
    password = password or secrets.token_urlsafe(15)
    for k in PERMISSIONS:
        db.add(m.Role(id=k))
    for k in set().union(*PERMISSIONS.values()):
        db.add(m.Permission(id=k))
    db.flush()
    for k, grants in PERMISSIONS.items():
        db.add_all([m.Grant(role=k, permission=v) for v in grants])
    for user, role in USERS.items():
        db.add(m.User(id=user, role=role, password_hash=password_hash(password)))
    for code, name, locality, city, state, region in PROPS:
        db.add(
            m.Property(
                id=code,
                details={
                    "name": name,
                    "address": "12 Cinema Road, " + locality,
                    "locality": locality,
                    "city": city,
                    "state": state,
                    "region": region,
                    "entity": "Demo Exhibition " + city + " Ltd",
                    "synthetic": True,
                },
            )
        )
    db.add_all([m.Category(id=k, label=v) for k, v in CATEGORIES.items()])
    db.flush()
    for p in rows(db, m.Property):
        db.add(m.Alias(property=p.id, name=p.details["name"] + " Cinemas"))
        for user in ("manager", "regional"):
            if user == "manager" or p.details["region"] == "South":
                db.add(m.Assignment(user=user, property=p.id))
    publish(db, Rules().model_dump(), SCHEMAS, {k: k for k in CATEGORIES})
    db.commit()
    manager = db.get(m.User, "manager")
    samples = DATA / "samples"
    samples.mkdir(parents=True, exist_ok=True)
    records = []
    for i, (declared, scenario) in enumerate(
        [
            ("FIRE_SAFETY", "valid"),
            ("FSSAI", "near"),
            ("SHOP_ACT", "wrong"),
            ("ELECTRICITY_BOARD", "blank"),
            ("FIRE_SAFETY", "mismatch"),
            ("FSSAI", "expired"),
            ("SHOP_ACT", "incomplete"),
            ("ELECTRICITY_BOARD", "valid"),
            ("FIRE_SAFETY", "near"),
            ("FSSAI", "valid"),
            ("SHOP_ACT", "valid"),
            ("ELECTRICITY_BOARD", "valid"),
        ]
    ):
        prop = db.get(m.Property, PROPS[i // 4][0])
        actual = db.get(m.Property, PROPS[3][0]) if scenario == "mismatch" else prop
        category = "FSSAI" if scenario == "wrong" else declared
        day = date.today()
        values = {
            **actual.details,
            "number": f"DEMO-{i + 1000}",
            "issued": str(day - timedelta(days=360)),
            "until": str(day + timedelta(days={"near": 18 + i, "expired": -8}.get(scenario, 300))),
            "authority": "Synthetic municipal authority",
            "category_detail": "Demo classification",
        }
        if scenario == "incomplete":
            values.pop("until")
        data = pdf(None if scenario == "blank" else category, values, i)
        case = submit(
            db,
            manager,
            prop.id,
            declared,
            data,
            f"specimen-{i}.pdf",
            synthetic=True,
            day=day - timedelta(days=125),
        )
        doc = db.get(m.Version, db.get(m.Run, case.current_run).version).document
        reason = {
            "blank": "RC-BLANK",
            "wrong": "RC-CATEGORY",
            "mismatch": "RC-PROPERTY",
            "incomplete": "RC-INCOMPLETE",
        }.get(scenario)
        exp = {
            "status": "Manual review"
            if scenario == "incomplete"
            else "Rejected"
            if reason
            else "Validated",
            "reason": reason,
            "category": None if scenario == "blank" else category,
        }
        if scenario not in ("wrong", "blank"):
            exp["attributes"] = {k: values.get(k) for k in SCHEMAS[category]}
            exp["property_code"] = actual.id
            exp["property_verdict"] = (
                None if scenario == "incomplete" else "MISMATCH" if scenario == "mismatch" else "MATCH"
            )
        records.append({"document_id": doc, "property": prop.id, "declared": declared, "expected": exp})
    demo = {
        **db.get(m.Property, "DEL-04").details,
        "number": "DEMO-UPLOAD",
        "issued": str(date.today()),
        "until": str(date.today() + timedelta(days=365)),
        "authority": "Training Fire Department",
        "category_detail": "Municipal fire safety",
    }
    (samples / "Capital-Arcade-Fire-Safety.pdf").write_bytes(pdf("FIRE_SAFETY", demo, "interactive"))
    dataset = m.Dataset(id="synthetic-v1", name="Synthetic acceptance set", records=records)
    db.add(dataset)
    db.commit()
    evaluate(db, dataset, "seed")
    print("Demo users: manager, regional, compliance, admin. Shared local demo password:", password)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset-demo", action="store_true")
    parser.add_argument("--evaluate", metavar="DATASET")
    parser.add_argument("--output", type=Path, help="Write the detailed evaluation report as JSON.")
    args = parser.parse_args()
    with m.DB() as db:
        if args.reset_demo:
            if (
                settings.app_env != "local"
                or m.engine.url.database != (DATA / "app.db").as_posix()
                or settings.storage_provider != "local"
            ):
                raise SystemExit("Reset is restricted to the default local demo database.")
            if any(not c.synthetic for c in rows(db, m.Case)):
                raise SystemExit("Reset refused: repository contains user submissions.")
            for table in reversed(m.Base.metadata.sorted_tables):
                db.execute(table.delete())
            db.commit()
        if args.evaluate:
            dataset = db.get(m.Dataset, args.evaluate)
            if not dataset:
                raise SystemExit("Unknown dataset.")
            run = evaluate(db, dataset, "cli")
            if args.output:
                args.output.write_text(
                    json.dumps({"id": run.id, "dataset": dataset.id, **run.result}, indent=2),
                    encoding="utf8",
                )
            print(
                json.dumps(
                    {"id": run.id, "dataset": dataset.id, "metrics": run.result["metrics"]}, indent=2
                )
            )
        else:
            seed(db, os.getenv("DEMO_SEED_PASSWORD"))
