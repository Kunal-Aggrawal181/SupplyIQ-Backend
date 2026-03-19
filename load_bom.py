"""
load_bom.py
Reads bom_data.json and inserts/updates BOM data into the database.

Run anytime:
    python load_bom.py

Rules:
  - If a category already exists for that customer+part → SKIP it (no duplicate)
  - If customer or part is not found in DB     → SKIP that entry, print warning
  - Everything else is inserted fresh
"""
import json
import os
import sys

from database import engine, SessionLocal
from models import Base, Customer, Part, ComponentCategory, ComponentItem, ComponentAlternatePart, ComponentSapCode
from bom_helpers import dump_reference_designators, parse_reference_designators

Base.metadata.create_all(bind=engine)

# ── Locate JSON file ──────────────────────────────────────────────────────────
JSON_FILE = os.path.join(os.path.dirname(__file__), "bom_data.json")

if not os.path.exists(JSON_FILE):
    print(f"ERROR: {JSON_FILE} not found.")
    sys.exit(1)

with open(JSON_FILE, "r", encoding="utf-8") as f:
    data = json.load(f)

db = SessionLocal()

stats = {"categories": 0, "items": 0, "alternates": 0, "sap_codes": 0, "skipped": 0, "warnings": 0}

# ── Process each customer+part block ─────────────────────────────────────────
for block in data:
    customer_id    = block.get("customer_id", "").strip()
    part_item_code = block.get("part_item_code", "").strip()
    categories     = block.get("categories", [])

    # Validate customer exists
    customer = db.query(Customer).filter(Customer.id == customer_id).first()
    if not customer:
        print(f"  WARNING: customer '{customer_id}' not found in DB — skipping block.")
        stats["warnings"] += 1
        continue

    # Validate part exists for that customer; auto-create a placeholder if missing
    part = db.query(Part).filter(
        Part.customerId == customer_id,
        Part.itemCode == part_item_code,
    ).first()
    if not part:
        from sqlalchemy import func
        max_sno = db.query(func.max(Part.sno)).filter(Part.customerId == customer_id).scalar() or 0
        part = Part(
            customerId   = customer_id,
            itemCode     = part_item_code,
            sno          = max_sno + 1,
            desc         = part_item_code,
            supplier     = "",
            project      = "SOP",
            opening      = 0, scheduleN = 0, dispatched   = 0,
            perDayPlan   = 0, tillDatePlan = 0, gap        = 0,
            balance      = 0, pct          = 0,
            status       = "action needed",
            leadTime     = 0, unitCost     = 0, moq        = 0,
        )
        db.add(part)
        db.flush()
        print(f"  + Auto-created part '{part_item_code}' for customer '{customer_id}' with status='{part.status}'.") 
        print(f"    Update full details in seed.py and re-seed for proper values.")

    print(f"\n  Customer: {customer.name}  |  Part: {part_item_code} — {part.desc[:50]}")

    for cat_data in categories:
        cat_name = cat_data.get("name", "").strip()
        if not cat_name:
            print(f"    SKIP: category has no name.")
            stats["skipped"] += 1
            continue

        # Skip if this category already exists for this customer+part
        existing_cat = db.query(ComponentCategory).filter(
            ComponentCategory.customer_id    == customer_id,
            ComponentCategory.part_item_code == part_item_code,
            ComponentCategory.name           == cat_name,
        ).first()

        if existing_cat:
            print(f"    Using existing category '{cat_name}'.")
            cat = existing_cat
        else:
            # Insert category
            cat = ComponentCategory(
                name           = cat_name,
                customer_id    = customer_id,
                part_item_code = part_item_code,
            )
            db.add(cat)
            db.flush()
            stats["categories"] += 1
            print(f"    + Category: {cat_name}")

        # Insert items
        for item_data in cat_data.get("items", []):
            description = item_data.get("item_description", "").strip()
            if not description:
                print(f"      SKIP item with no item_description.")
                stats["skipped"] += 1
                continue
            
            existing_item = db.query(ComponentItem).filter(
                ComponentItem.category_id == cat.id,
                ComponentItem.item_description == description
            ).first()
            if existing_item:
                print(f"      SKIP item '{description}' — already exists.")
                stats["skipped"] += 1
                continue

            qty = item_data.get("quantity_per_pcb")
            if qty is None or float(qty) <= 0:
                print(f"      SKIP '{description}' — invalid quantity_per_pcb.")
                stats["skipped"] += 1
                continue

            # Parse reference designators
            try:
                ref_list = parse_reference_designators(item_data.get("reference_designators", ""))
            except ValueError as e:
                print(f"      SKIP '{description}' — bad reference_designators: {e}")
                stats["skipped"] += 1
                continue

            item = ComponentItem(
                category_id           = cat.id,
                sr_no                 = item_data.get("sr_no"),
                item_description      = description,
                reference_designators = dump_reference_designators(ref_list),
                quantity_per_pcb      = float(qty),
                uom                   = item_data.get("uom", "NOS").strip().upper(),
            )
            db.add(item)
            db.flush()
            stats["items"] += 1

            # SAP codes
            sap_codes = item_data.get("sap_codes", [])
            if not sap_codes:
                print(f"      WARNING: '{description}' has no sap_codes.")
                stats["warnings"] += 1
            for code in sap_codes:
                db.add(ComponentSapCode(component_item_id=item.id, sap_code=str(code).strip()))
                stats["sap_codes"] += 1

            # Alternate parts — skip duplicates within this item
            seen = set()
            alternates = item_data.get("alternate_parts", [])
            if not alternates:
                print(f"      WARNING: '{description}' has no alternate_parts.")
                stats["warnings"] += 1
            for ap in alternates:
                mfr      = ap.get("manufacturer", "").strip()
                part_no  = ap.get("mfr_part_no", "").strip()
                if not mfr or not part_no:
                    print(f"        SKIP alternate with missing manufacturer or mfr_part_no.")
                    stats["skipped"] += 1
                    continue
                key = part_no.upper()
                if key in seen:
                    print(f"        SKIP duplicate mfr_part_no '{part_no}' in item '{description}'.")
                    stats["skipped"] += 1
                    continue
                seen.add(key)
                db.add(ComponentAlternatePart(
                    component_item_id = item.id,
                    manufacturer      = mfr,
                    mfr_part_no       = part_no,
                ))
                stats["alternates"] += 1

db.commit()
db.close()

print("\n" + "="*50)
print("Load complete.")
print(f"  Categories inserted : {stats['categories']}")
print(f"  Items inserted      : {stats['items']}")
print(f"  SAP codes inserted  : {stats['sap_codes']}")
print(f"  Alternates inserted : {stats['alternates']}")
print(f"  Skipped             : {stats['skipped']}")
print(f"  Warnings            : {stats['warnings']}")
