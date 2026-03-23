
import os
import json
from datetime import datetime
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from dotenv import load_dotenv

from database import engine, get_db
from models import (
    Base, Customer, Supplier, PartMaster, Component,
    PartPlanning, Inventory,
    SupplierPerformance, ActionTable, Allocation
)

load_dotenv()

# Note: In a production app, we wouldn't drop everything every time main.py loads.
# But for this task, we assume the DB is already seeded by our scripts.
# Base.metadata.create_all(bind=engine)

app = FastAPI(title="SupplyIQ API")

ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "http://localhost:5173").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def row_to_dict(obj) -> dict:
    if not obj: return {}
    return {c.name: getattr(obj, c.name) for c in obj.__table__.columns}

# ── Customers ─────────────────────────────────────────────

@app.get("/api/customers")
def get_customers(db: Session = Depends(get_db)):
    customers = db.query(Customer).all()
    result = []
    for c in customers:
        cd = row_to_dict(c)
        # Pull 50 parts for this customer
        parts = db.query(PartMaster).filter(PartMaster.customer_id == c.id).all()
        cd["parts"] = [row_to_dict(p) for p in parts]
        result.append(cd)
    return result

# ── Suppliers ─────────────────────────────────────────────

@app.get("/api/suppliers")
def get_suppliers(db: Session = Depends(get_db)):
    suppliers = db.query(Supplier).all()
    return [row_to_dict(s) for s in suppliers]

# ── BOM / Part Details ────────────────────────────────────

@app.get("/api/parts/{part_id}/bom")
def get_part_bom(part_id: int, db: Session = Depends(get_db)):
    part = db.query(PartMaster).filter(PartMaster.id == part_id).first()
    if not part:
        raise HTTPException(status_code=404, detail="Part not found")
    
    components = db.query(Component).filter(Component.part_id == part_id).all()
    
    comp_list = []
    for c in components:
        cd = row_to_dict(c)
        # Find buy options for this component instance
        options = (
            db.query(Inventory, Supplier, Mpn)
            .join(Supplier, Inventory.supplier_id == Supplier.id)
            .outerjoin(Mpn, (Mpn.component_id == c.id) & (Mpn.supplier_id == Supplier.id))
            .filter(Inventory.component_id == c.id)
            .all()
        )
        cd["options"] = [
            {
                "supplier_name": s.name,
                "stock": i.stock,
                "mpn": m.mpn if m else "N/A",
                "last_updated": i.last_updated.isoformat() if i.last_updated else None
            }
            for i, s, m in options
        ]

        # Find allocation status for this component in this part
        alloc = db.query(Allocation).filter(
            Allocation.part_id == part_id,
            Allocation.component_id == c.id
        ).first()
        if alloc:
            cd["allocation"] = {
                "required_qty": float(alloc.required_qty),
                "allocated_qty": float(alloc.allocated_qty),
                "shortage_qty": float(alloc.shortage_qty),
                "status": alloc.status
            }
        else:
            cd["allocation"] = None

        comp_list.append(cd)
    
    res = {
        "part": row_to_dict(part),
        "components": comp_list
    }
    return res

# ── KPI / Dashboard Endpoints ────────────────────────────

@app.get("/api/dashboard/kpis")
def get_dashboard_kpis(db: Session = Depends(get_db)):
    # Simple aggregates
    total_parts = db.query(PartMaster).count()
    total_suppliers = db.query(Supplier).count()
    allocations = db.query(Allocation).all()
    
    green_parts = 0
    yellow_parts = 0
    red_parts = 0
    
    for a in allocations:
        if a.status == "Allocated": green_parts += 1
        elif a.status == "Shortage": red_parts += 1
        else: yellow_parts += 1
        
    return {
        "totalParts": total_parts,
        "activeSuppliers": total_suppliers,
        "greenParts": green_parts,
        "yellowParts": yellow_parts,
        "redParts": red_parts
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
