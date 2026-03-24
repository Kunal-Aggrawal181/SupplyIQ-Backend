
import os
from datetime import datetime
from typing import List, Optional
from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy import extract, func
from pydantic import BaseModel

from database import engine, get_db
from models import (
    Base, Customer, Supplier, PartMaster, Component,
    PartPlanning, Inventory,
    ActionTable, Allocation
)

app = FastAPI(title="SupplyIQ API v2")

# CORS configuration
ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS", "http://localhost:5173").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Helper function to apply month filtering (Format: YYYY-MM)
def filter_by_month(query, model, month_str: Optional[str]):
    if not month_str:
        return query
    try:
        year, month = map(int, month_str.split("-"))
        return query.filter(
            extract('year', model.date) == year,
            extract('month', model.date) == month
        )
    except Exception:
        return query

# Request Models
class ActionCreate(BaseModel):
    part_id: int
    action_steps: str
    date: str  # YYYY-MM-DD

# 1. Get all customer with parts details from part master and part planning table
# Fields: part name, part code, unit cost, priority, opening stock, schedule_qty, dispatched_qty, per_day_plan, till_date_plan
@app.get("/api/customers/parts")
def get_all_customers_parts(month: Optional[str] = Query(None, description="Format YYYY-MM"), db: Session = Depends(get_db)):
    query = db.query(
        Customer.name.label("customer_name"),
        PartMaster.name.label("part_name"),
        PartMaster.part_code,
        PartMaster.unit_cost,
        PartMaster.priority,
        PartPlanning.opening_stock,
        PartPlanning.schedule_qty,
        PartPlanning.dispatched_qty,
        PartPlanning.per_day_plan,
        PartPlanning.till_date_plan,
        PartPlanning.date
    ).join(PartMaster, Customer.id == PartMaster.customer_id)\
     .join(PartPlanning, PartMaster.id == PartPlanning.part_id)

    query = filter_by_month(query, PartPlanning, month)
    
    results = query.all()
    return [dict(r._mapping) for r in results]

# 2. All details of the common parts across all customers
# Same fields as above
@app.get("/api/parts/common")
def get_common_parts(month: Optional[str] = Query(None, description="Format YYYY-MM"), db: Session = Depends(get_db)):
    # Identify common part codes (appearing for more than one distinct customer)
    common_codes_subquery = db.query(PartMaster.part_code)\
        .group_by(PartMaster.part_code)\
        .having(func.count(PartMaster.customer_id.distinct()) > 1)\
        .subquery()
    
    query = db.query(
        PartMaster.name.label("part_name"),
        PartMaster.part_code,
        PartMaster.unit_cost,
        PartMaster.priority,
        PartPlanning.opening_stock,
        PartPlanning.schedule_qty,
        PartPlanning.dispatched_qty,
        PartPlanning.per_day_plan,
        PartPlanning.till_date_plan,
        PartPlanning.date
    ).join(PartPlanning, PartMaster.id == PartPlanning.part_id)\
     .filter(PartMaster.part_code.in_(common_codes_subquery))

    query = filter_by_month(query, PartPlanning, month)
    
    results = query.all()
    return [dict(r._mapping) for r in results]

# 3. All components details under each part
# Fields: name, supplier id, category, uom, sap_code, quantity_per_part
@app.get("/api/parts/components")
def get_part_components_details(month: Optional[str] = Query(None, description="Format YYYY-MM"), db: Session = Depends(get_db)):
    query = db.query(
        PartMaster.name.label("part_name"),
        PartMaster.part_code,
        Component.name.label("component_name"),
        Component.supplier_id,
        Component.category,
        Component.uom,
        Component.sap_code,
        Component.quantity_per_part,
        Component.date
    ).join(Component, PartMaster.id == Component.part_id)

    query = filter_by_month(query, Component, month)
    
    results = query.all()
    return [dict(r._mapping) for r in results]

# 4. Data from inventory as per the component id and supplier id
@app.get("/api/inventory")
def get_inventory_data(
    component_id: Optional[int] = Query(None),
    supplier_id: Optional[int] = Query(None),
    month: Optional[str] = Query(None, description="Format YYYY-MM"),
    db: Session = Depends(get_db)
):
    query = db.query(
        Inventory.id,
        Inventory.supplier_id,
        Supplier.name.label("supplier_name"),
        Inventory.component_id,
        Inventory.stock,
        Inventory.date,
        Inventory.last_updated
    ).join(Supplier, Inventory.supplier_id == Supplier.id)
    
    if component_id is not None:
        query = query.filter(Inventory.component_id == component_id)
    if supplier_id is not None:
        query = query.filter(Inventory.supplier_id == supplier_id)
        
    query = filter_by_month(query, Inventory, month)
    
    results = query.all()
    return [dict(r._mapping) for r in results]

# 5. In allocation table using part id, component id, supplier id give all data
@app.get("/api/allocations")
def get_allocation_data(
    part_id: Optional[int] = Query(None),
    component_id: Optional[int] = Query(None),
    supplier_id: Optional[int] = Query(None),
    month: Optional[str] = Query(None, description="Format YYYY-MM"),
    db: Session = Depends(get_db)
):
    query = db.query(Allocation)
    
    if part_id is not None:
        query = query.filter(Allocation.part_id == part_id)
    if component_id is not None:
        query = query.filter(Allocation.component_id == component_id)
    if supplier_id is not None:
        query = query.filter(Allocation.supplier_id == supplier_id)
        
    query = filter_by_month(query, Allocation, month)
    
    results = query.all()
    return [
        {
            "id": r.id,
            "date": r.date,
            "part_id": r.part_id,
            "component_id": r.component_id,
            "supplier_id": r.supplier_id,
            "required_qty": r.required_qty,
            "allocated_qty": r.allocated_qty,
            "shortage_qty": r.shortage_qty,
            "status": r.status
        } for r in results
    ]

# 6. Add action in action_table and get the actions
@app.post("/api/actions")
def create_action(action: ActionCreate, db: Session = Depends(get_db)):
    try:
        action_date = datetime.strptime(action.date, "%Y-%m-%d").date()
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date format. Use YYYY-MM-DD")
        
    db_action = ActionTable(
        part_id=action.part_id,
        action_steps=action.action_steps,
        date=action_date
    )
    db.add(db_action)
    db.commit()
    db.refresh(db_action)
    return {"status": "success", "data": {"id": db_action.id}}

@app.get("/api/actions")
def list_actions(part_id: Optional[int] = Query(None), db: Session = Depends(get_db)):
    query = db.query(ActionTable)
    if part_id is not None:
        query = query.filter(ActionTable.part_id == part_id)
    
    results = query.all()
    return [
        {
            "id": r.id,
            "part_id": r.part_id,
            "action_steps": r.action_steps,
            "date": r.date,
            "created_at": r.created_at
        } for r in results
    ]

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
