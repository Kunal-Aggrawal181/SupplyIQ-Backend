import json
import os
import time
from datetime import datetime
from typing import Any

from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy.orm import Session, selectinload
from dotenv import load_dotenv

from database import engine, get_db
from models import (
    Base, Kpi, Customer, Part, Supplier, SupplierDeliveryTrend, AiAlert, Action,
    ComponentCategory, ComponentItem, ComponentAlternatePart, ComponentSapCode,
)
from bom_helpers import (
    parse_reference_designators,
    serialize_reference_designators,
    dump_reference_designators,
)

load_dotenv()

Base.metadata.create_all(bind=engine)

app = FastAPI(title="SupplyIQ API")

ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "http://localhost:5173").split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Helpers ───────────────────────────────────────────────

def row_to_dict(obj) -> dict:
    return {c.name: getattr(obj, c.name) for c in obj.__table__.columns}


# ── KPIs ──────────────────────────────────────────────────

@app.get("/api/kpis")
def get_kpis(db: Session = Depends(get_db)):
    kpi = db.query(Kpi).first()
    if not kpi:
        raise HTTPException(status_code=404, detail="KPIs not found")
    d = row_to_dict(kpi)
    d.pop("id", None)
    return d


# ── Customers ─────────────────────────────────────────────

def _serialize_part(p: Part) -> dict:
    d = row_to_dict(p)
    d.pop("id", None)
    d.pop("customerId", None)
    d["gap"] = (p.dispatched or 0) - (p.tillDatePlan or 0)
    d["balance"] = (p.scheduleN or 0) - (p.dispatched or 0)
    d["pct"] = round((p.dispatched / p.tillDatePlan) * 100, 2) if p.tillDatePlan else 0
    return d


@app.get("/api/customers")
def get_customers(db: Session = Depends(get_db)):
    customers = db.query(Customer).all()
    result = []
    for c in customers:
        parts = db.query(Part).filter(Part.customerId == c.id).order_by(Part.sno).all()
        cd = row_to_dict(c)
        cd["parts"] = [_serialize_part(p) for p in parts]
        result.append(cd)
    return result


# ── Suppliers ─────────────────────────────────────────────

@app.get("/api/suppliers")
def get_suppliers(db: Session = Depends(get_db)):
    suppliers = db.query(Supplier).all()
    return [row_to_dict(s) for s in suppliers]


# ── Supplier delivery trend ───────────────────────────────

@app.get("/api/supplier-delivery-trend")
def get_delivery_trend(db: Session = Depends(get_db)):
    rows = db.query(SupplierDeliveryTrend).all()
    return [
        {
            "month": r.month,
            "LIL": r.lil,
            "Osram": r.osram,
            "Sup-C": r.sup_c,
            "Sup-X": r.sup_x,
        }
        for r in rows
    ]


# ── AI Alerts ─────────────────────────────────────────────

def _serialize_alert(a: AiAlert) -> dict:
    d = row_to_dict(a)
    d["affectedParts"] = json.loads(d["affectedParts"])
    return d


@app.get("/api/alerts")
def get_alerts(db: Session = Depends(get_db)):
    alerts = db.query(AiAlert).all()
    return [_serialize_alert(a) for a in alerts]


# ── Actions ───────────────────────────────────────────────

class ActionIn(BaseModel):
    type: str
    label: str
    action: str | None = None
    alertId: str | None = None
    alertTitle: str | None = None
    fromSupplier: str | None = None
    toSupplier: str | None = None
    affectedParts: list | None = None
    customer: str | None = None
    partCode: str | None = None
    partDesc: str | None = None
    supplierId: str | None = None
    quantity: int | None = None


@app.post("/api/actions", status_code=201)
def save_action(payload: ActionIn, db: Session = Depends(get_db)):
    action = Action(
        type=payload.type,
        label=payload.label,
        action=payload.action,
        alertId=payload.alertId,
        alertTitle=payload.alertTitle,
        fromSupplier=payload.fromSupplier,
        toSupplier=payload.toSupplier,
        affectedParts=json.dumps(payload.affectedParts) if payload.affectedParts else None,
        customer=payload.customer,
        partCode=payload.partCode,
        partDesc=payload.partDesc,
        supplierId=payload.supplierId,
        quantity=payload.quantity,
        ts=datetime.utcnow().isoformat(),
    )
    db.add(action)
    db.commit()
    db.refresh(action)

    # ── Apply supplier update to Part records ──────────────
    if payload.type == "SupplierShift" and payload.partCode and payload.supplierId:
        cust = db.query(Customer).filter(Customer.name == payload.customer).first()
        if cust:
            part = db.query(Part).filter(
                Part.customerId == cust.id,
                Part.itemCode == payload.partCode,
            ).first()
            if part:
                part.supplier = payload.supplierId
                db.commit()

    elif (
        payload.type == "AIRecommendation"
        and payload.action == "APPROVE"
        and payload.affectedParts
        and payload.supplierId
    ):
        cust = db.query(Customer).filter(Customer.name == payload.customer).first()
        if cust:
            for code in payload.affectedParts:
                part = db.query(Part).filter(
                    Part.customerId == cust.id,
                    Part.itemCode == code,
                ).first()
                if part:
                    part.supplier = payload.supplierId
            db.commit()

    return {"id": action.id, "ts": action.ts}


@app.get("/api/actions")
def get_actions(db: Session = Depends(get_db)):
    actions = db.query(Action).order_by(Action.id.desc()).all()
    result = []
    for a in actions:
        d = row_to_dict(a)
        if d.get("affectedParts"):
            d["affectedParts"] = json.loads(d["affectedParts"])
        result.append(d)
    return result


# ── Part Actions (user-entered steps per part) ─────────

class PartActionsUpdate(BaseModel):
    customer: str
    partCode: str
    steps: list


@app.put("/api/part-actions", status_code=200)
def update_part_actions(payload: PartActionsUpdate, db: Session = Depends(get_db)):
    """Replace all ActionSteps for a part+customer with the provided steps list."""
    db.query(Action).filter(
        Action.type == "ActionSteps",
        Action.customer == payload.customer,
        Action.partCode == payload.partCode,
    ).delete()
    if payload.steps:
        action = Action(
            type="ActionSteps",
            label=f"Take Action: {payload.partCode}",
            partCode=payload.partCode,
            customer=payload.customer,
            affectedParts=json.dumps(payload.steps),
            ts=datetime.utcnow().isoformat(),
        )
        db.add(action)
    db.commit()
    return {"steps": payload.steps}


@app.get("/api/part-actions")
def get_part_actions(customer: str, partCode: str, db: Session = Depends(get_db)):
    """Return all PartAction records for a specific part+customer, newest first."""
    actions = (
        db.query(Action)
        .filter(
            Action.type == "ActionSteps",
            Action.customer == customer,
            Action.partCode == partCode,
        )
        .order_by(Action.id.desc())
        .all()
    )
    result = []
    for a in actions:
        d = row_to_dict(a)
        if d.get("affectedParts"):
            d["affectedParts"] = json.loads(d["affectedParts"])
        result.append(d)
    return result


# ══════════════════════════════════════════════════════════════════════════════
# BOM / Component Breakdown  ── NEW SECTION
# ══════════════════════════════════════════════════════════════════════════════

# ── Pydantic schemas ──────────────────────────────────────────────────────────

class AlternatePartIn(BaseModel):
    manufacturer: str
    mfr_part_no: str


class AlternatePartUpdate(BaseModel):
    manufacturer: str | None = None
    mfr_part_no: str | None = None


class ComponentItemIn(BaseModel):
    sr_no: int | None = None
    item_description: str
    # Accept "C1,C2,C3" or ["C1","C2","C3"]
    reference_designators: Any | None = None
    quantity_per_pcb: float
    uom: str = "NOS"
    sap_codes: list[str]
    alternate_parts: list[AlternatePartIn]


class ComponentItemUpdate(BaseModel):
    sr_no: int | None = None
    item_description: str | None = None
    reference_designators: Any | None = None
    quantity_per_pcb: float | None = None
    uom: str | None = None
    # If provided these REPLACE the existing SAP codes for the item
    sap_codes: list[str] | None = None


class ComponentCategoryIn(BaseModel):
    name: str
    # Optional link to a Part — provide both or neither
    customer_id: str | None = None
    part_item_code: str | None = None


# ── Serialisers ───────────────────────────────────────────────────────────────

def _serialize_alternate(ap: ComponentAlternatePart) -> dict:
    return {
        "id": ap.id,
        "manufacturer": ap.manufacturer,
        "mfr_part_no": ap.mfr_part_no,
    }


def _serialize_item(item: ComponentItem, include_category: bool = False) -> dict:
    d = {
        "id": item.id,
        "category_id": item.category_id,
        "sr_no": item.sr_no,
        "item_description": item.item_description,
        "reference_designators": serialize_reference_designators(item.reference_designators),
        "quantity_per_pcb": item.quantity_per_pcb,
        "uom": item.uom,
        "created_at": item.created_at,
        "sap_codes": [sc.sap_code for sc in item.sap_codes],
        "alternate_parts": [_serialize_alternate(ap) for ap in item.alternate_parts],
    }
    if include_category and item.category:
        d["category_name"] = item.category.name
    return d


def _serialize_category(cat: ComponentCategory, include_items: bool = True) -> dict:
    d = {
        "id": cat.id,
        "name": cat.name,
        "customer_id": cat.customer_id,
        "part_item_code": cat.part_item_code,
        "created_at": cat.created_at,
    }
    if include_items:
        d["items"] = [_serialize_item(i) for i in cat.items]
    return d


# ── Validation helpers ────────────────────────────────────────────────────────

def _validate_alternates(alternates: list[AlternatePartIn]) -> None:
    if not alternates:
        raise HTTPException(status_code=422, detail="alternate_parts must not be empty.")
    seen = set()
    for ap in alternates:
        if not ap.manufacturer.strip():
            raise HTTPException(status_code=422, detail="Each alternate part must have a manufacturer.")
        if not ap.mfr_part_no.strip():
            raise HTTPException(status_code=422, detail="Each alternate part must have a mfr_part_no.")
        key = ap.mfr_part_no.strip().upper()
        if key in seen:
            raise HTTPException(
                status_code=422,
                detail=f"Duplicate mfr_part_no '{ap.mfr_part_no}' in alternate_parts list.",
            )
        seen.add(key)


def _validate_sap_codes(sap_codes: list[str]) -> None:
    if not sap_codes:
        raise HTTPException(status_code=422, detail="At least one sap_code is required.")
    for code in sap_codes:
        if not str(code).strip():
            raise HTTPException(status_code=422, detail="sap_code values must not be blank.")


def _check_duplicate_mfr_part(db: Session, item_id: int, mfr_part_no: str, exclude_id: int | None = None) -> None:
    q = db.query(ComponentAlternatePart).filter(
        ComponentAlternatePart.component_item_id == item_id,
        ComponentAlternatePart.mfr_part_no == mfr_part_no,
    )
    if exclude_id is not None:
        q = q.filter(ComponentAlternatePart.id != exclude_id)
    if q.first():
        raise HTTPException(
            status_code=409,
            detail=f"mfr_part_no '{mfr_part_no}' already exists for this component item.",
        )


# ── Category endpoints ────────────────────────────────────────────────────────

@app.post("/api/bom/categories", status_code=201)
def create_category(payload: ComponentCategoryIn, db: Session = Depends(get_db)):
    """Create a new BOM category/group, optionally linked to a part."""
    if not payload.name.strip():
        raise HTTPException(status_code=422, detail="Category name must not be blank.")

    # Both or neither must be supplied when linking to a part
    if bool(payload.customer_id) != bool(payload.part_item_code):
        raise HTTPException(
            status_code=422,
            detail="Provide both customer_id and part_item_code together, or neither.",
        )

    # Verify the part exists when a link is requested
    if payload.customer_id and payload.part_item_code:
        part = db.query(Part).filter(
            Part.customerId == payload.customer_id,
            Part.itemCode == payload.part_item_code,
        ).first()
        if not part:
            raise HTTPException(
                status_code=404,
                detail=f"Part '{payload.part_item_code}' not found for customer '{payload.customer_id}'.",
            )

    existing = db.query(ComponentCategory).filter(
        ComponentCategory.name == payload.name.strip(),
        ComponentCategory.customer_id == payload.customer_id,
        ComponentCategory.part_item_code == payload.part_item_code,
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail=f"Category '{payload.name}' already exists for this part.")

    cat = ComponentCategory(
        name=payload.name.strip(),
        customer_id=payload.customer_id,
        part_item_code=payload.part_item_code,
        created_at=datetime.utcnow().isoformat(),
    )
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return _serialize_category(cat, include_items=False)


@app.get("/api/bom/categories")
def list_categories(db: Session = Depends(get_db)):
    """List all categories with their full item breakdown."""
    cats = db.query(ComponentCategory).order_by(ComponentCategory.id).all()
    return [_serialize_category(c) for c in cats]


@app.get("/api/customers/{customer_id}/parts/{item_code}/bom")
def get_part_bom(customer_id: str, item_code: str, db: Session = Depends(get_db)):
    """
    Return the full hierarchy for a specific part of a customer:
      customer  →  part (with supplier details)  →  BOM categories  →  items  →  alternates + SAP codes

    Example: GET /api/customers/CUST-HCI/parts/61025856/bom

    Response shape:
    {
      "customer": { id, name, shortName, code, color, project, contactPerson },
      "part": {
        "itemCode", "sno", "project", "desc",
        "quantity": { opening, scheduleN, dispatched, perDayPlan, tillDatePlan, gap, balance, pct },
        "status",
        "supplier": { id, name, score, leadTime, risk, ... }   ← full supplier object
      },
      "bom_categories": [
        {
          "id", "name",
          "items": [
            {
              "id", "sr_no", "item_description",
              "reference_designators": [...],
              "quantity_per_pcb", "uom",
              "sap_codes": ["12021051"],
              "alternate_parts": [
                { "id", "manufacturer", "mfr_part_no" }
              ]
            }
          ]
        }
      ]
    }
    """
    t0 = time.time()
    row = (
        db.query(Part, Customer, Supplier)
        .join(Customer, Part.customerId == Customer.id)
        .outerjoin(Supplier, Part.supplier == Supplier.id)
        .filter(Part.customerId == customer_id, Part.itemCode == item_code)
        .first()
    )
    with open("timing.log", "a") as f:
        f.write(f"Time for part/cust/supp query: {time.time() - t0}\n")
    
    if not row:
        raise HTTPException(
            status_code=404,
            detail=f"Part '{item_code}' not found for customer '{customer_id}'.",
        )
    part, customer, supplier = row

    supplier_data = None
    if supplier:
        supplier_data = {
            "id": supplier.id,
            "name": supplier.name,
            "score": supplier.score,
            "leadTime": supplier.leadTime,
            "unitCost": supplier.unitCost,
            "quality": supplier.quality,
            "delivery": supplier.delivery,
            "risk": supplier.risk,
            "riskScore": supplier.riskScore,
            "onTimePct": supplier.onTimePct,
            "status": supplier.status,
        }

    # ── BOM categories for this part ──────────────────────────
    t1 = time.time()
    rows = (
        db.query(ComponentCategory, ComponentItem, ComponentSapCode, ComponentAlternatePart)
        .outerjoin(ComponentItem, ComponentItem.category_id == ComponentCategory.id)
        .outerjoin(ComponentSapCode, ComponentSapCode.component_item_id == ComponentItem.id)
        .outerjoin(ComponentAlternatePart, ComponentAlternatePart.component_item_id == ComponentItem.id)
        .filter(
            ComponentCategory.customer_id == customer_id,
            ComponentCategory.part_item_code == item_code,
        )
        .all()
    )
    with open("timing.log", "a") as f:
        f.write(f"Time for cats query: {time.time() - t1}\n")

    t2 = time.time()

    # Manual grouping to avoid multiple queries or N+1 overhead
    cats_dict = {}
    for cat, item, sap, alt in rows:
        if cat.id not in cats_dict:
            cats_dict[cat.id] = {
                "id": cat.id,
                "name": cat.name,
                "items": {}
            }
        
        if item:
            if item.id not in cats_dict[cat.id]["items"]:
                cats_dict[cat.id]["items"][item.id] = {
                    "id": item.id,
                    "category_id": item.category_id,
                    "sr_no": item.sr_no,
                    "item_description": item.item_description,
                    "reference_designators": serialize_reference_designators(item.reference_designators),
                    "quantity_per_pcb": item.quantity_per_pcb,
                    "uom": item.uom,
                    "created_at": item.created_at,
                    "sap_codes": set(),
                    "alternate_parts": {}
                }
            if sap:
                cats_dict[cat.id]["items"][item.id]["sap_codes"].add(sap.sap_code)
            
            if alt:
                if alt.id not in cats_dict[cat.id]["items"][item.id]["alternate_parts"]:
                    cats_dict[cat.id]["items"][item.id]["alternate_parts"][alt.id] = {
                        "id": alt.id,
                        "manufacturer": alt.manufacturer,
                        "mfr_part_no": alt.mfr_part_no
                    }

    bom_categories = []
    for cat_id in sorted(cats_dict.keys()):
        cat_data = cats_dict[cat_id]
        
        items_list = []
        for item_id in sorted(cat_data["items"].keys(), key=lambda i: cat_data["items"][i]["sr_no"] or 0):
            item_data = cat_data["items"][item_id]
            # Convert sets/dicts back to lists
            item_data["sap_codes"] = list(item_data["sap_codes"])
            item_data["alternate_parts"] = list(item_data["alternate_parts"].values())
            items_list.append(item_data)
            
        cat_data["items"] = items_list
        bom_categories.append(cat_data)
        
    res = {
        "customer": {
            "id": customer.id,
            "name": customer.name,
            "shortName": customer.shortName,
            "code": customer.code,
            "color": customer.color,
            "project": customer.project,
            "contactPerson": customer.contactPerson,
        },
        "part": {
            "itemCode": part.itemCode,
            "sno": part.sno,
            "project": part.project,
            "desc": part.desc,
            "status": part.status,
            "leadTime": part.leadTime,
            "unitCost": part.unitCost,
            "moq": part.moq,
            "quantity": {
                "opening": part.opening,
                "scheduleN": part.scheduleN,
                "dispatched": part.dispatched,
                "perDayPlan": part.perDayPlan,
                "tillDatePlan": part.tillDatePlan,
                "gap": (part.dispatched or 0) - (part.tillDatePlan or 0),
                "balance": (part.scheduleN or 0) - (part.dispatched or 0),
                "pct": round((part.dispatched / part.tillDatePlan) * 100, 2) if part.tillDatePlan else 0,
            },
            "supplier": supplier_data,
        },
        "bom_categories": bom_categories,
    }
    with open("timing.log", "a") as f:
        f.write(f"Time for building dict: {time.time() - t2}\n")
        f.write(f"Total time: {time.time() - t0}\n")
    return res


@app.get("/api/bom/categories/{category_id}")
def get_category(category_id: int, db: Session = Depends(get_db)):
    """Get a single category with all items, alternates, and SAP codes."""
    cat = db.query(ComponentCategory).filter(ComponentCategory.id == category_id).first()
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found.")
    return _serialize_category(cat)


@app.put("/api/bom/categories/{category_id}")
def update_category(category_id: int, payload: ComponentCategoryIn, db: Session = Depends(get_db)):
    """Rename a category."""
    cat = db.query(ComponentCategory).filter(ComponentCategory.id == category_id).first()
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found.")
    if not payload.name.strip():
        raise HTTPException(status_code=422, detail="Category name must not be blank.")
    clash = db.query(ComponentCategory).filter(
        ComponentCategory.name == payload.name.strip(),
        ComponentCategory.customer_id == cat.customer_id,
        ComponentCategory.part_item_code == cat.part_item_code,
        ComponentCategory.id != category_id,
    ).first()
    if clash:
        raise HTTPException(status_code=409, detail=f"Category '{payload.name}' already exists for this part.")
    cat.name = payload.name.strip()
    db.commit()
    db.refresh(cat)
    return _serialize_category(cat)


@app.delete("/api/bom/categories/{category_id}", status_code=204)
def delete_category(category_id: int, db: Session = Depends(get_db)):
    """Delete a category and all its items, alternates, and SAP codes (cascade)."""
    cat = db.query(ComponentCategory).filter(ComponentCategory.id == category_id).first()
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found.")
    db.delete(cat)
    db.commit()


# ── Component Item endpoints ──────────────────────────────────────────────────

@app.post("/api/bom/categories/{category_id}/items", status_code=201)
def create_component_item(category_id: int, payload: ComponentItemIn, db: Session = Depends(get_db)):
    """Create a new component item under a category, with alternates and SAP codes."""
    cat = db.query(ComponentCategory).filter(ComponentCategory.id == category_id).first()
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found.")

    if not payload.item_description.strip():
        raise HTTPException(status_code=422, detail="item_description must not be blank.")
    if payload.quantity_per_pcb <= 0:
        raise HTTPException(status_code=422, detail="quantity_per_pcb must be greater than 0.")
    if not payload.uom.strip():
        raise HTTPException(status_code=422, detail="uom must not be blank.")

    _validate_sap_codes(payload.sap_codes)
    _validate_alternates(payload.alternate_parts)

    # Parse reference designators
    try:
        ref_list = parse_reference_designators(payload.reference_designators)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    item = ComponentItem(
        category_id=category_id,
        sr_no=payload.sr_no,
        item_description=payload.item_description.strip(),
        reference_designators=dump_reference_designators(ref_list),
        quantity_per_pcb=payload.quantity_per_pcb,
        uom=payload.uom.strip().upper(),
        created_at=datetime.utcnow().isoformat(),
    )
    db.add(item)
    db.flush()  # get item.id before adding children

    for code in payload.sap_codes:
        db.add(ComponentSapCode(component_item_id=item.id, sap_code=str(code).strip()))

    seen_parts: set[str] = set()
    for ap in payload.alternate_parts:
        key = ap.mfr_part_no.strip().upper()
        if key in seen_parts:
            db.rollback()
            raise HTTPException(
                status_code=422,
                detail=f"Duplicate mfr_part_no '{ap.mfr_part_no}' in request.",
            )
        seen_parts.add(key)
        db.add(ComponentAlternatePart(
            component_item_id=item.id,
            manufacturer=ap.manufacturer.strip(),
            mfr_part_no=ap.mfr_part_no.strip(),
        ))

    db.commit()
    db.refresh(item)
    return _serialize_item(item, include_category=True)


@app.get("/api/bom/items/{item_id}")
def get_component_item(item_id: int, db: Session = Depends(get_db)):
    """Fetch one component item with all its alternate parts and SAP codes."""
    item = db.query(ComponentItem).filter(ComponentItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Component item not found.")
    return _serialize_item(item, include_category=True)


@app.put("/api/bom/items/{item_id}")
def update_component_item(item_id: int, payload: ComponentItemUpdate, db: Session = Depends(get_db)):
    """
    Update scalar fields on a component item.
    If sap_codes is provided it REPLACES the existing SAP codes for the item.
    Alternate parts are managed via their own endpoints.
    """
    item = db.query(ComponentItem).filter(ComponentItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Component item not found.")

    if payload.item_description is not None:
        if not payload.item_description.strip():
            raise HTTPException(status_code=422, detail="item_description must not be blank.")
        item.item_description = payload.item_description.strip()

    if payload.quantity_per_pcb is not None:
        if payload.quantity_per_pcb <= 0:
            raise HTTPException(status_code=422, detail="quantity_per_pcb must be greater than 0.")
        item.quantity_per_pcb = payload.quantity_per_pcb

    if payload.uom is not None:
        if not payload.uom.strip():
            raise HTTPException(status_code=422, detail="uom must not be blank.")
        item.uom = payload.uom.strip().upper()

    if payload.sr_no is not None:
        item.sr_no = payload.sr_no

    if payload.reference_designators is not None:
        try:
            ref_list = parse_reference_designators(payload.reference_designators)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        item.reference_designators = dump_reference_designators(ref_list)

    if payload.sap_codes is not None:
        _validate_sap_codes(payload.sap_codes)
        db.query(ComponentSapCode).filter(
            ComponentSapCode.component_item_id == item_id
        ).delete()
        for code in payload.sap_codes:
            db.add(ComponentSapCode(component_item_id=item_id, sap_code=str(code).strip()))

    db.commit()
    db.refresh(item)
    return _serialize_item(item, include_category=True)


@app.delete("/api/bom/items/{item_id}", status_code=204)
def delete_component_item(item_id: int, db: Session = Depends(get_db)):
    """Delete a component item and all its alternates and SAP codes (cascade)."""
    item = db.query(ComponentItem).filter(ComponentItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Component item not found.")
    db.delete(item)
    db.commit()


# ── Alternate Part endpoints ──────────────────────────────────────────────────

@app.post("/api/bom/items/{item_id}/alternates", status_code=201)
def add_alternate_parts(item_id: int, payload: list[AlternatePartIn], db: Session = Depends(get_db)):
    """Add one or more alternate/vendor parts to an existing component item."""
    item = db.query(ComponentItem).filter(ComponentItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Component item not found.")

    if not payload:
        raise HTTPException(status_code=422, detail="alternate_parts list must not be empty.")

    _validate_alternates(payload)

    added = []
    for ap in payload:
        _check_duplicate_mfr_part(db, item_id, ap.mfr_part_no.strip())
        new_ap = ComponentAlternatePart(
            component_item_id=item_id,
            manufacturer=ap.manufacturer.strip(),
            mfr_part_no=ap.mfr_part_no.strip(),
        )
        db.add(new_ap)
        db.flush()
        added.append(_serialize_alternate(new_ap))

    db.commit()
    return added


@app.put("/api/bom/alternates/{alternate_id}")
def update_alternate_part(alternate_id: int, payload: AlternatePartUpdate, db: Session = Depends(get_db)):
    """Update a single alternate part entry."""
    ap = db.query(ComponentAlternatePart).filter(ComponentAlternatePart.id == alternate_id).first()
    if not ap:
        raise HTTPException(status_code=404, detail="Alternate part not found.")

    if payload.manufacturer is not None:
        if not payload.manufacturer.strip():
            raise HTTPException(status_code=422, detail="manufacturer must not be blank.")
        ap.manufacturer = payload.manufacturer.strip()

    if payload.mfr_part_no is not None:
        if not payload.mfr_part_no.strip():
            raise HTTPException(status_code=422, detail="mfr_part_no must not be blank.")
        _check_duplicate_mfr_part(db, ap.component_item_id, payload.mfr_part_no.strip(), exclude_id=alternate_id)
        ap.mfr_part_no = payload.mfr_part_no.strip()

    db.commit()
    db.refresh(ap)
    return _serialize_alternate(ap)


@app.delete("/api/bom/alternates/{alternate_id}", status_code=204)
def delete_alternate_part(alternate_id: int, db: Session = Depends(get_db)):
    """Remove one alternate part entry."""
    ap = db.query(ComponentAlternatePart).filter(ComponentAlternatePart.id == alternate_id).first()
    if not ap:
        raise HTTPException(status_code=404, detail="Alternate part not found.")
    db.delete(ap)
    db.commit()
