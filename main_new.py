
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

class ReallocateComponent(BaseModel):
    source_customer_id: int
    target_customer_id: int
    source_part_id: int
    target_part_id: int
    source_component_id: int
    target_component_id: int
    shift_qty: float

class ReallocatePart(BaseModel):
    source_customer_id: int
    target_customer_id: int
    source_part_id: int
    target_part_id: int
    shift_qty_of_parts: float

class ShiftSupplierRequest(BaseModel):
    new_supplier_id: int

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

# # 2. All details of the common parts across all customers
# @app.get("/api/parts/common")
# def get_common_parts(month: Optional[str] = Query(None, description="Format YYYY-MM"), db: Session = Depends(get_db)):
#     # Identify common part codes (appearing for more than one distinct customer)
#     common_codes_subquery = db.query(PartMaster.part_code)\
#         .group_by(PartMaster.part_code)\
#         .having(func.count(PartMaster.customer_id.distinct()) > 1)\
#         .subquery()
    
#     query = db.query(
#         PartMaster.name.label("part_name"),
#         PartMaster.part_code,
#         Customer.name.label("customer_name"),
#         PartMaster.unit_cost,
#         PartMaster.priority,
#         PartPlanning.opening_stock,
#         PartPlanning.schedule_qty,
#         PartPlanning.dispatched_qty,
#         PartPlanning.per_day_plan,
#         PartPlanning.till_date_plan,
#         PartPlanning.date
#     ).join(Customer, PartMaster.customer_id == Customer.id)\
#      .join(PartPlanning, PartMaster.id == PartPlanning.part_id)\
#      .filter(PartMaster.part_code.in_(common_codes_subquery.select()))

#     query = filter_by_month(query, PartPlanning, month)
    
#     results = query.all()
#     return [dict(r._mapping) for r in results]

# # All details of common components across different parts and customers
# @app.get("/api/components/common")
# def get_common_components(month: Optional[str] = Query(None, description="Format YYYY-MM"), db: Session = Depends(get_db)):
#     # Identify common components by sap_code (used across multiple parts)
#     common_sap_subquery = db.query(Component.sap_code)\
#         .group_by(Component.sap_code)\
#         .having(func.count(Component.part_id.distinct()) > 1)\
#         .subquery()
        
#     query = db.query(
#         Component.name.label("component_name"),
#         Component.sap_code,
#         PartMaster.name.label("part_name"),
#         Customer.name.label("customer_name"),
#         Component.quantity_per_part,
#         Component.uom,
#         Component.category,
#         Component.date
#     ).join(PartMaster, Component.part_id == PartMaster.id)\
#      .join(Customer, PartMaster.customer_id == Customer.id)\
#      .filter(Component.sap_code.in_(common_sap_subquery.select()))
     
#     query = filter_by_month(query, Component, month)
    
#     results = query.all()
#     return [dict(r._mapping) for r in results]

# Trace commonality for a specific part across all customers
@app.get("/api/customers/{customer_id}/parts/{part_id}/common")
def get_part_common(customer_id: int, part_id: int, db: Session = Depends(get_db)):
    # 1. Get the current part context to find its part_code
    base_part = db.query(PartMaster).filter(
        PartMaster.id == part_id,
        PartMaster.customer_id == customer_id
    ).first()
    
    if not base_part:
        raise HTTPException(status_code=404, detail="Part not found for this customer")
        
    # 2. Find all other customers/parts that share this same part_code
    results = db.query(
        PartMaster.id,
        PartMaster.name.label("part_name"),
        PartMaster.part_code,
        Customer.name.label("customer_name")
    ).join(Customer, PartMaster.customer_id == Customer.id)\
     .filter(PartMaster.part_code == base_part.part_code)\
     .filter(PartMaster.id != part_id).all()
     
    return [dict(r._mapping) for r in results]

# Trace commonality for a specific component across all parts and customers
@app.get("/api/customers/{customer_id}/parts/{part_id}/components/{component_id}/common")
def get_component_common(
    customer_id: int, 
    part_id: int, 
    component_id: int, 
    db: Session = Depends(get_db)
):
    # 1. Get the current component context to find its sap_code
    base_comp = db.query(Component).join(PartMaster, Component.part_id == PartMaster.id).filter(
        Component.id == component_id,
        PartMaster.id == part_id,
        PartMaster.customer_id == customer_id
    ).first()
    
    if not base_comp:
        raise HTTPException(status_code=404, detail="Component not found or unauthorized access")
        
    # 2. Find all other parts/customers where this component (same sap_code) is used
    # Including allocation and inventory data to support reallocation decisions
    results = db.query(
        Component.id,
        PartMaster.id.label("part_id"),
        PartMaster.name.label("part_name"),
        Customer.id.label("customer_id"),
        Customer.name.label("customer_name"),
        Component.name.label("component_name"),
        Component.sap_code,
        Allocation.id.label("allocation_id"),
        Allocation.allocated_qty,
        Allocation.required_qty,
        Allocation.shortage_qty,
        Allocation.status,
        Inventory.stock.label("inventory_stock")
    ).join(PartMaster, Component.part_id == PartMaster.id)\
     .join(Customer, PartMaster.customer_id == Customer.id)\
     .outerjoin(Allocation, (Allocation.component_id == Component.id) & (Allocation.part_id == PartMaster.id))\
     .outerjoin(Inventory, (Inventory.component_id == Component.id) & (Inventory.supplier_id == Component.supplier_id))\
     .filter(Component.sap_code == base_comp.sap_code)\
     .filter(Component.id != component_id).all()
     
    return [dict(r._mapping) for r in results]

# ── Re-allocation Endpoints ────────────────────────────────────

@app.post("/api/reallocate/component")
def reallocate_component(req: ReallocateComponent, db: Session = Depends(get_db)):
    # Look up allocations based on the provided hierarchy
    source = db.query(Allocation).filter(
        Allocation.part_id == req.source_part_id,
        Allocation.component_id == req.source_component_id
    ).first()
    
    target = db.query(Allocation).filter(
        Allocation.part_id == req.target_part_id,
        Allocation.component_id == req.target_component_id
    ).first()
    
    if not source or not target:
        raise HTTPException(status_code=404, detail="Source or Target allocation record not found")
    
    # Check source balance
    if float(source.allocated_qty) < req.shift_qty:
        raise HTTPException(status_code=400, detail="Insufficient allocated quantity in source to shift")
        
    # Update Source
    source.allocated_qty = float(source.allocated_qty) - req.shift_qty
    source.shortage_qty = float(source.shortage_qty) + req.shift_qty
    source.status = "Shortage" if float(source.shortage_qty) > 0 else "Allocated"
    
    # Update Target
    target.allocated_qty = float(target.allocated_qty) + req.shift_qty
    target.shortage_qty = max(0, float(target.shortage_qty) - req.shift_qty)
    target.status = "Shortage" if float(target.shortage_qty) > 0 else "Allocated"
    
    db.commit()
    return {"status": "success", "message": f"Successfully shifted {req.shift_qty} units"}

@app.post("/api/reallocate/part")
def reallocate_part(req: ReallocatePart, db: Session = Depends(get_db)):
    # Shift shared components between two specific part IDs
    source_components = db.query(Component).filter(Component.part_id == req.source_part_id).all()
    
    shifted_count = 0
    for s_comp in source_components:
        # Find matching component by sap_code in the target part
        t_comp = db.query(Component).filter(
            Component.part_id == req.target_part_id,
            Component.sap_code == s_comp.sap_code
        ).first()
        
        if t_comp:
            # Shift qty based on number of parts and components required per part
            shift_qty = float(s_comp.quantity_per_part) * req.shift_qty_of_parts
            
            s_alloc = db.query(Allocation).filter(
                Allocation.part_id == req.source_part_id,
                Allocation.component_id == s_comp.id
            ).first()
            
            t_alloc = db.query(Allocation).filter(
                Allocation.part_id == req.target_part_id,
                Allocation.component_id == t_comp.id
            ).first()
            
            if s_alloc and t_alloc and float(s_alloc.allocated_qty) >= shift_qty:
                # Perform the shift
                s_alloc.allocated_qty = float(s_alloc.allocated_qty) - shift_qty
                s_alloc.shortage_qty = float(s_alloc.shortage_qty) + shift_qty
                s_alloc.status = "Shortage" if float(s_alloc.shortage_qty) > 0 else "Allocated"
                
                t_alloc.allocated_qty = float(t_alloc.allocated_qty) + shift_qty
                t_alloc.shortage_qty = max(0, float(t_alloc.shortage_qty) - shift_qty)
                t_alloc.status = "Shortage" if float(t_alloc.shortage_qty) > 0 else "Allocated"
                shifted_count += 1
                
    db.commit()
    return {"status": "success", "components_affected": shifted_count}

# 3. All components details under each part
# Fields: name, supplier id, category, uom, sap_code, quantity_per_part
# @app.get("/api/parts/components")
# def get_part_components_details(month: Optional[str] = Query(None, description="Format YYYY-MM"), db: Session = Depends(get_db)):
#     query = db.query(
#         PartMaster.name.label("part_name"),
#         PartMaster.part_code,
#         Component.name.label("component_name"),
#         Component.supplier_id,
#         Component.category,
#         Component.uom,
#         Component.sap_code,
#         Component.quantity_per_part,
#         Component.date
#     ).join(Component, PartMaster.id == Component.part_id)

#     query = filter_by_month(query, Component, month)
    
#     results = query.all()
#     return [dict(r._mapping) for r in results]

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
    
    final_results = []
    for r in results:
        rd = dict(r._mapping)
        # Find alternates (other suppliers with stock for this component)
        alternates = db.query(
            Inventory.supplier_id,
            Supplier.name.label("supplier_name"),
            Inventory.stock
        ).join(Supplier, Inventory.supplier_id == Supplier.id)\
         .filter(Inventory.component_id == r.component_id)\
         .filter(Inventory.supplier_id != r.supplier_id)\
         .all()
         
        rd["alternates"] = [dict(alt._mapping) for alt in alternates]
        final_results.append(rd)
        
    return final_results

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

# ── Drill-down Endpoints ────────────────────────────────────

# Get all customers (base list) with part count
@app.get("/api/customers")
def get_customers(db: Session = Depends(get_db)):
    results = db.query(
        Customer.id,
        Customer.name,
        Customer.code,
        func.count(PartMaster.id).label("parts_count")
    ).outerjoin(PartMaster, Customer.id == PartMaster.customer_id)\
     .group_by(Customer.id, Customer.name, Customer.code)\
     .all()
    
    return [dict(r._mapping) for r in results]

# Get parts for a specific customer
@app.get("/api/customers/{customer_id}/parts")
def get_customer_parts(customer_id: int, month: Optional[str] = Query(None), db: Session = Depends(get_db)):
    query = db.query(
        PartMaster.id,
        PartMaster.name,
        PartMaster.part_code,
        PartMaster.unit_cost,
        PartMaster.priority,
        PartPlanning.opening_stock,
        PartPlanning.schedule_qty,
        PartPlanning.dispatched_qty,
        PartPlanning.per_day_plan,
        PartPlanning.till_date_plan
    ).join(PartPlanning, PartMaster.id == PartPlanning.part_id)\
     .filter(PartMaster.customer_id == customer_id)
    
    query = filter_by_month(query, PartPlanning, month)
    results = query.all()
    return [dict(r._mapping) for r in results]

# Get details of a specific part for a specific customer
@app.get("/api/customers/{customer_id}/parts/{part_id}")
def get_part_details(
    customer_id: int, 
    part_id: int, 
    month: Optional[str] = Query(None), 
    db: Session = Depends(get_db)
):
    part = db.query(PartMaster).filter(
        PartMaster.id == part_id,
        PartMaster.customer_id == customer_id
    ).first()
    
    if not part:
        raise HTTPException(status_code=404, detail="Part not found for this customer")
    
    planning = db.query(PartPlanning).filter(PartPlanning.part_id == part_id)
    planning = filter_by_month(planning, PartPlanning, month).first()
    
    components = db.query(
        Component.id,
        Component.name,
        Component.category,
        Component.uom,
        Component.sap_code,
        Component.quantity_per_part,
        Supplier.name.label("supplier_name")
    ).join(Supplier, Component.supplier_id == Supplier.id)\
     .filter(Component.part_id == part_id).all()
    
    return {
        "part": {
            "id": part.id,
            "name": part.name,
            "part_code": part.part_code,
            "unit_cost": float(part.unit_cost),
            "priority": part.priority
        },
        "planning": {
            "opening_stock": float(planning.opening_stock),
            "schedule_qty": float(planning.schedule_qty),
            "dispatched_qty": float(planning.dispatched_qty),
            "per_day_plan": float(planning.per_day_plan),
            "till_date_plan": float(planning.till_date_plan),
            "date": str(planning.date)
        } if planning else None,
        "components": [dict(c._mapping) for c in components]
    }

@app.get("/api/customers/{customer_id}/parts/{part_id}/components/{component_id}")
def get_component_details(
    customer_id: int, 
    part_id: int, 
    component_id: int, 
    month: Optional[str] = Query(None), 
    db: Session = Depends(get_db)
):
    comp = db.query(Component).join(PartMaster, Component.part_id == PartMaster.id).filter(
        Component.id == component_id,
        PartMaster.id == part_id,
        PartMaster.customer_id == customer_id
    ).first()
    
    if not comp:
        raise HTTPException(status_code=404, detail="Component not found or unauthorized access")
    
    supplier = db.query(Supplier).filter(Supplier.id == comp.supplier_id).first()
    
    # Fetch all inventory sources for this component
    inventory_records = db.query(
        Inventory.stock,
        Inventory.last_updated,
        Inventory.date,
        Supplier.id.label("supplier_id"),
        Supplier.name.label("supplier_name")
    ).join(Supplier, Inventory.supplier_id == Supplier.id)\
     .filter(Inventory.component_id == component_id)
    
    inventory_records = filter_by_month(inventory_records, Inventory, month).all()
    
    # Logic: Get specific stock for the primary supplier
    primary_stock_record = next((inv for inv in inventory_records if inv.supplier_id == comp.supplier_id), None)
    
    # Fetch allocation specifically for this part-component pair
    allocation = db.query(Allocation).filter(
        Allocation.part_id == part_id,
        Allocation.component_id == component_id
    )
    allocation = filter_by_month(allocation, Allocation, month).first()
    
    return {
        "id": comp.id,
        "name": comp.name,
        "category": comp.category,
        "uom": comp.uom,
        "sap_code": comp.sap_code,
        "quantity_per_part": float(comp.quantity_per_part),
        "primary_supplier": {
            "id": supplier.id,
            "name": supplier.name,
            "stock": float(primary_stock_record.stock) if primary_stock_record else 0.0
        } if supplier else None,
        "inventory": [
            {
                "stock": float(inv.stock),
                "supplier_name": inv.supplier_name,
                "supplier_id": inv.supplier_id,
                "last_updated": inv.last_updated.isoformat() if inv.last_updated else None,
                "date": str(inv.date)
            } for inv in inventory_records
        ],
        "allocation": {
            "required_qty": float(allocation.required_qty),
            "allocated_qty": float(allocation.allocated_qty),
            "shortage_qty": float(allocation.shortage_qty),
            "status": allocation.status,
            "date": str(allocation.date)
        } if allocation else None
    }
@app.post("/api/customers/{customer_id}/parts/{part_id}/components/{component_id}/shift-supplier")
def shift_component_supplier(
    customer_id: int,
    part_id: int,
    component_id: int,
    req: ShiftSupplierRequest,
    db: Session = Depends(get_db)
):
    # 1. Verify and fetch the component in the given context
    comp = db.query(Component).join(PartMaster, Component.part_id == PartMaster.id).filter(
        Component.id == component_id,
        PartMaster.id == part_id,
        PartMaster.customer_id == customer_id
    ).first()
    
    if not comp:
        raise HTTPException(status_code=404, detail="Component not found in this customer/part context")
    
    old_supplier_id = comp.supplier_id
    new_supplier_id = req.new_supplier_id
    
    # 2. Update the primary supplier for this component
    comp.supplier_id = new_supplier_id
    
    # 3. Update related allocation records for this specific part/component combination
    # We shift the existing allocation requirement to the new supplier
    allocation = db.query(Allocation).filter(
        Allocation.part_id == part_id,
        Allocation.component_id == component_id
    ).first()
    
    if allocation:
        allocation.supplier_id = new_supplier_id
        
    db.commit()
    
    return {
        "status": "success", 
        "message": f"Supplier shifted for component {component_id}",
        "old_supplier_id": old_supplier_id,
        "new_supplier_id": new_supplier_id
    }


from collections import defaultdict

@app.get("/api/customers/{customer_id}/parts/{part_id}/components")
def get_all_components_for_part(
    customer_id: int,
    part_id: int,
    month: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    # Verify part belongs to customer
    part = db.query(PartMaster).filter(
        PartMaster.id == part_id,
        PartMaster.customer_id == customer_id
    ).first()

    if not part:
        raise HTTPException(status_code=404, detail="Part not found or unauthorized access")

    # Fetch all components for this part
    components = db.query(Component).filter(
        Component.part_id == part_id
    ).all()

    if not components:
        return []

    component_ids = [c.id for c in components]
    supplier_ids  = [c.supplier_id for c in components if c.supplier_id]

    # Batch fetch all suppliers
    suppliers = db.query(Supplier).filter(
        Supplier.id.in_(supplier_ids)
    ).all()
    supplier_map = {s.id: s for s in suppliers}

    # Batch fetch all inventory records for all components
    inventory_query = db.query(
        Inventory.component_id,
        Inventory.stock,
        Inventory.last_updated,
        Inventory.date,
        Supplier.id.label("supplier_id"),
        Supplier.name.label("supplier_name")
    ).join(Supplier, Inventory.supplier_id == Supplier.id)\
     .filter(Inventory.component_id.in_(component_ids))

    inventory_records = filter_by_month(inventory_query, Inventory, month).all()

    # Group inventory by component_id
    inventory_map = defaultdict(list)
    for inv in inventory_records:
        inventory_map[inv.component_id].append(inv)

    # Batch fetch all allocations for all components
    allocation_query = db.query(Allocation).filter(
        Allocation.part_id == part_id,
        Allocation.component_id.in_(component_ids)
    )
    allocation_records = filter_by_month(allocation_query, Allocation, month).all()

    # Map allocation by component_id (one per component)
    allocation_map = {a.component_id: a for a in allocation_records}

    # Build response
    result = []
    for comp in components:
        comp_inventory = inventory_map.get(comp.id, [])
        allocation    = allocation_map.get(comp.id)
        supplier      = supplier_map.get(comp.supplier_id)

        primary_stock_record = next(
            (inv for inv in comp_inventory if inv.supplier_id == comp.supplier_id),
            None
        )

        result.append({
            "id": comp.id,
            "name": comp.name,
            "category": comp.category,
            "uom": comp.uom,
            "sap_code": comp.sap_code,
            "quantity_per_part": float(comp.quantity_per_part),
            "primary_supplier": {
                "id": supplier.id,
                "name": supplier.name,
                "stock": float(primary_stock_record.stock) if primary_stock_record else 0.0
            } if supplier else None,
            "inventory": [
                {
                    "stock": float(inv.stock),
                    "supplier_name": inv.supplier_name,
                    "supplier_id": inv.supplier_id,
                    "last_updated": inv.last_updated.isoformat() if inv.last_updated else None,
                    "date": str(inv.date)
                } for inv in comp_inventory
            ],
            "allocation": {
                "required_qty": float(allocation.required_qty),
                "allocated_qty": float(allocation.allocated_qty),
                "shortage_qty": float(allocation.shortage_qty),
                "status": allocation.status,
                "date": str(allocation.date)
            } if allocation else None
        })

    return result


@app.get("/api/customers/{customer_id}/parts-commonality")
def get_parts_commonality_bulk(
    customer_id: int,
    db: Session = Depends(get_db)
):
    # 1. Verify customer exists
    customer = db.query(Customer).filter(Customer.id == customer_id).first()
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")

    # 2. Get all parts for this customer
    customer_parts = db.query(PartMaster).filter(
        PartMaster.customer_id == customer_id
    ).all()

    if not customer_parts:
        return []

    part_codes     = [p.part_code for p in customer_parts]
    part_code_map  = {p.part_code: p.id for p in customer_parts}  # part_code → our part_id

    # 3. Single query — find all parts across ALL customers sharing these part_codes
    #    excluding our own customer's parts
    matching_parts = db.query(
        PartMaster.id,
        PartMaster.part_code,
        PartMaster.name.label("part_name"),
        Customer.id.label("customer_id"),
        Customer.name.label("customer_name")
    ).join(Customer, PartMaster.customer_id == Customer.id)\
     .filter(
         PartMaster.part_code.in_(part_codes),
         PartMaster.customer_id != customer_id       # exclude self
     ).all()

    # 4. Group results by part_code in memory
    commonality_map = defaultdict(list)              # part_code → [matches]
    for row in matching_parts:
        commonality_map[row.part_code].append({
            "part_id":       row.id,
            "part_name":     row.part_name,
            "customer_id":   row.customer_id,
            "customer_name": row.customer_name
        })

    # 5. Build response — one entry per part of our customer
    result = []
    for part in customer_parts:
        common = commonality_map.get(part.part_code, [])
        result.append({
            "part_id":          part.id,
            "part_name":        part.name,
            "part_code":        part.part_code,
            "common_in":        common,                      # list of other customer-parts
            "common_count":     len(common),
            "is_common":        len(common) > 0,
            "shared_customers": list({c["customer_name"] for c in common})  # unique names
        })

    return result


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
