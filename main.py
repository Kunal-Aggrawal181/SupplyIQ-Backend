import json
import os
from datetime import datetime
from typing import Any

from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy.orm import Session
from dotenv import load_dotenv

from database import engine, get_db
from models import Base, Kpi, Customer, Part, Supplier, SupplierDeliveryTrend, AiAlert, Action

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
