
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
    ActionTable, Allocation, SupplierPerformance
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


class DemandSimulationRequest(BaseModel):
    demands: list[dict]  # [{ "part_id": 12, "extra_qty": 500 }, ...]
    month: Optional[str] = None







@app.post("/api/customers/{customer_id}/simulate-demand")
def simulate_demand(
    customer_id: int,
    payload: DemandSimulationRequest,
    db: Session = Depends(get_db)
):
    # ------------------------------------------------------------------ #
    # 1. Validate customer + requested parts belong to this customer
    # ------------------------------------------------------------------ #
    customer = db.query(Customer).filter(Customer.id == customer_id).first()
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")

    requested_part_ids = [d["part_id"] for d in payload.demands]
    extra_qty_map      = {d["part_id"]: d["extra_qty"] for d in payload.demands}

    customer_parts = db.query(PartMaster).filter(
        PartMaster.id.in_(requested_part_ids),
        PartMaster.customer_id == customer_id
    ).all()

    if not customer_parts:
        raise HTTPException(status_code=404, detail="No valid parts found for this customer")

    part_codes     = [p.part_code for p in customer_parts]
    our_part_map   = {p.id: p for p in customer_parts}          # part_id → PartMaster

    # ------------------------------------------------------------------ #
    # 2. Find all common parts across other customers (same part_code)
    # ------------------------------------------------------------------ #
    all_parts_with_code = db.query(PartMaster).filter(
        PartMaster.part_code.in_(part_codes)
    ).all()

    # part_code → list of parts (including ours + others)
    parts_by_code = defaultdict(list)
    for p in all_parts_with_code:
        parts_by_code[p.part_code].append(p)

    all_part_ids = [p.id for p in all_parts_with_code]

    # ------------------------------------------------------------------ #
    # 3. Batch fetch components for ALL parts (ours + common)
    # ------------------------------------------------------------------ #
    all_components = db.query(Component).filter(
        Component.part_id.in_(all_part_ids)
    ).all()

    component_ids      = [c.id for c in all_components]
    comp_map           = {c.id: c for c in all_components}
    comp_by_part       = defaultdict(list)   # part_id → [components]
    comp_supplier_map  = {c.id: c.supplier_id for c in all_components}

    for c in all_components:
        comp_by_part[c.part_id].append(c)

    # ------------------------------------------------------------------ #
    # 4. Batch fetch current inventory (all suppliers, all components)
    # ------------------------------------------------------------------ #
    inventory_records = db.query(
        Inventory.component_id,
        Inventory.supplier_id,
        Inventory.stock
    ).filter(Inventory.component_id.in_(component_ids))

    inventory_records = filter_by_month(
        inventory_records, Inventory, payload.month
    ).all()

    # component_id → { supplier_id: stock }
    inv_map = defaultdict(dict)
    for inv in inventory_records:
        inv_map[inv.component_id][inv.supplier_id] = float(inv.stock)

    # total available stock per component across all suppliers
    total_stock_map = {
        cid: sum(stocks.values())
        for cid, stocks in inv_map.items()
    }

    # ------------------------------------------------------------------ #
    # 5. Batch fetch ALL existing allocations for affected components
    # ------------------------------------------------------------------ #
    allocation_records = db.query(Allocation).filter(
        Allocation.component_id.in_(component_ids)
    )
    allocation_records = filter_by_month(
        allocation_records, Allocation, payload.month
    ).all()

    # component_id → { part_id: allocation }
    alloc_map = defaultdict(dict)
    for alloc in allocation_records:
        alloc_map[alloc.component_id][alloc.part_id] = alloc

    # total already allocated per component across all parts/customers
    total_allocated_map = defaultdict(float)
    for alloc in allocation_records:
        total_allocated_map[alloc.component_id] += float(alloc.allocated_qty)

    # free stock = total inventory - already committed to everyone
    free_stock_map = {
        cid: max(0.0, total_stock_map.get(cid, 0.0) - total_allocated_map.get(cid, 0.0))
        for cid in component_ids
    }

    # ------------------------------------------------------------------ #
    # 6. Fetch other customer info for readable response
    # ------------------------------------------------------------------ #
    other_customer_ids = {
        p.customer_id for p in all_parts_with_code
        if p.customer_id != customer_id
    }
    other_customers = db.query(Customer).filter(
        Customer.id.in_(other_customer_ids)
    ).all()
    customer_name_map = {c.id: c.name for c in other_customers}
    customer_name_map[customer_id] = customer.name

    # ------------------------------------------------------------------ #
    # 7. Run simulation — pure Python from here, no more DB hits
    # ------------------------------------------------------------------ #
    simulation_results = []

    for our_part in customer_parts:
        extra_parts_qty  = extra_qty_map[our_part.id]
        components       = comp_by_part.get(our_part.id, [])

        part_can_fulfill = True
        component_results = []

        for comp in components:
            # How much extra raw material is needed for the extra demand
            new_demand   = float(comp.quantity_per_part) * extra_parts_qty
            free_stock   = free_stock_map.get(comp.id, 0.0)
            can_cover    = free_stock >= new_demand
            shortfall    = max(0.0, new_demand - free_stock)

            if not can_cover:
                part_can_fulfill = False

            # --- Impact on other customers sharing same part_code ---
            other_parts_same_code = [
                p for p in parts_by_code[our_part.part_code]
                if p.customer_id != customer_id
            ]

            impacted_customers = []
            for other_part in other_parts_same_code:
                other_comps = comp_by_part.get(other_part.id, [])

                # find matching component (same sap_code or name)
                matching_comp = next(
                    (oc for oc in other_comps if oc.sap_code == comp.sap_code),
                    None
                )
                if not matching_comp:
                    continue

                other_alloc = alloc_map.get(matching_comp.id, {}).get(other_part.id)

                # simulate: after we take new_demand from free stock,
                # what's left for this other customer?
                stock_after_our_demand = max(0.0, free_stock - new_demand)
                their_required         = float(other_alloc.required_qty) if other_alloc else 0.0
                their_allocated        = float(other_alloc.allocated_qty) if other_alloc else 0.0
                their_new_shortage     = max(0.0, their_required - min(their_allocated, stock_after_our_demand))

                # determine status flip
                original_status  = other_alloc.status if other_alloc else "unknown"
                if their_new_shortage <= 0:
                    simulated_status = "green"
                else:
                    alt_stock = sum(
                        s for sid, s in inv_map.get(matching_comp.id, {}).items()
                        if sid != comp_supplier_map.get(matching_comp.id)
                    )
                    simulated_status = "yellow" if alt_stock >= their_new_shortage else "red"

                status_changed = original_status != simulated_status

                impacted_customers.append({
                    "customer_id":       other_part.customer_id,
                    "customer_name":     customer_name_map.get(other_part.customer_id, "Unknown"),
                    "part_id":           other_part.id,
                    "part_name":         other_part.name,
                    "original_status":   original_status,
                    "simulated_status":  simulated_status,
                    "status_changed":    status_changed,
                    "their_shortage_after": round(their_new_shortage, 2)
                })

            component_results.append({
                "component_id":    comp.id,
                "component_name":  comp.name,
                "sap_code":        comp.sap_code,
                "uom":             comp.uom,
                "qty_per_part":    float(comp.quantity_per_part),
                "new_demand":      round(new_demand, 2),
                "free_stock":      round(free_stock, 2),
                "can_cover":       can_cover,
                "shortfall":       round(shortfall, 2),
                "impacted_customers": impacted_customers
            })

        simulation_results.append({
            "part_id":          our_part.id,
            "part_name":        our_part.name,
            "part_code":        our_part.part_code,
            "extra_qty_demanded": extra_parts_qty,
            "can_fulfill":      part_can_fulfill,
            "components":       component_results,

            # summary counts for quick UI rendering
            "summary": {
                "total_components":     len(component_results),
                "components_ok":        sum(1 for c in component_results if c["can_cover"]),
                "components_shortfall": sum(1 for c in component_results if not c["can_cover"]),
                "customers_impacted":   len({
                    ic["customer_id"]
                    for c in component_results
                    for ic in c["impacted_customers"]
                    if ic["status_changed"]
                })
            }
        })

    return {
        "customer_id":   customer_id,
        "customer_name": customer.name,
        "month":         payload.month,
        "simulation":    simulation_results
    }


@app.get("/api/customers/{customer_id}/parts/{part_id}/components-commonality")
def get_components_commonality_bulk(
    customer_id: int,
    part_id: int,
    month: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    # ------------------------------------------------------------------ #
    # 1. Verify part belongs to customer
    # ------------------------------------------------------------------ #
    base_part = db.query(PartMaster).filter(
        PartMaster.id == part_id,
        PartMaster.customer_id == customer_id
    ).first()

    if not base_part:
        raise HTTPException(status_code=404, detail="Part not found or unauthorized access")

    # ------------------------------------------------------------------ #
    # 2. Get all components for this part
    # ------------------------------------------------------------------ #
    our_components = db.query(Component).filter(
        Component.part_id == part_id
    ).all()

    if not our_components:
        return []

    sap_codes        = [c.sap_code for c in our_components if c.sap_code]
    our_comp_map     = {c.id: c for c in our_components}
    our_comp_by_sap  = {c.sap_code: c for c in our_components}  # sap_code → our component

    # ------------------------------------------------------------------ #
    # 3. Find ALL components across all parts/customers sharing sap_codes
    #    excluding our own components
    # ------------------------------------------------------------------ #
    matching_components = db.query(
        Component.id,
        Component.name.label("component_name"),
        Component.sap_code,
        Component.supplier_id,
        Component.quantity_per_part,
        PartMaster.id.label("part_id"),
        PartMaster.name.label("part_name"),
        PartMaster.part_code,
        Customer.id.label("customer_id"),
        Customer.name.label("customer_name")
    ).join(PartMaster, Component.part_id == PartMaster.id)\
     .join(Customer, PartMaster.customer_id == Customer.id)\
     .filter(
         Component.sap_code.in_(sap_codes),
         Component.id.notin_([c.id for c in our_components])  # exclude our own
     ).all()

    if not matching_components:
        # return our components with empty common lists
        return _build_empty_response(our_components)

    matched_comp_ids  = [r.id for r in matching_components]
    matched_part_ids  = [r.part_id for r in matching_components]

    # ------------------------------------------------------------------ #
    # 4. Batch fetch allocations for all matched components
    # ------------------------------------------------------------------ #
    allocation_query = db.query(Allocation).filter(
        Allocation.component_id.in_(matched_comp_ids),
        Allocation.part_id.in_(matched_part_ids)
    )
    allocations = filter_by_month(allocation_query, Allocation, month).all()

    # (component_id, part_id) → allocation
    alloc_map = {
        (a.component_id, a.part_id): a
        for a in allocations
    }

    # ------------------------------------------------------------------ #
    # 5. Batch fetch inventory for all matched components
    #    (primary supplier stock only — same logic as original API)
    # ------------------------------------------------------------------ #
    inventory_query = db.query(
        Inventory.component_id,
        Inventory.supplier_id,
        Inventory.stock,
        Inventory.last_updated
    ).filter(Inventory.component_id.in_(matched_comp_ids))

    inventory_records = filter_by_month(inventory_query, Inventory, month).all()

    # component_id → { supplier_id: stock }
    inv_map = defaultdict(dict)
    for inv in inventory_records:
        inv_map[inv.component_id][inv.supplier_id] = {
            "stock": float(inv.stock),
            "last_updated": inv.last_updated.isoformat() if inv.last_updated else None
        }

    # ------------------------------------------------------------------ #
    # 6. Group matched components by sap_code in memory
    # ------------------------------------------------------------------ #
    common_by_sap = defaultdict(list)  # sap_code → [matched rows]
    for row in matching_components:
        alloc    = alloc_map.get((row.id, row.part_id))
        pri_inv  = inv_map.get(row.id, {}).get(row.supplier_id, {})

        common_by_sap[row.sap_code].append({
            "component_id":     row.id,
            "component_name":   row.component_name,
            "sap_code":         row.sap_code,
            "part_id":          row.part_id,
            "part_name":        row.part_name,
            "part_code":        row.part_code,
            "customer_id":      row.customer_id,
            "customer_name":    row.customer_name,
            "quantity_per_part": float(row.quantity_per_part),
            "allocation": {
                "allocation_id":  alloc.id,
                "required_qty":   float(alloc.required_qty),
                "allocated_qty":  float(alloc.allocated_qty),
                "shortage_qty":   float(alloc.shortage_qty),
                "status":         alloc.status
            } if alloc else None,
            "inventory_stock":  pri_inv.get("stock", 0.0),
            "last_updated":     pri_inv.get("last_updated")
        })

    # ------------------------------------------------------------------ #
    # 7. Build final response — one entry per our component
    # ------------------------------------------------------------------ #
    result = []
    for comp in our_components:
        common = common_by_sap.get(comp.sap_code, [])

        # unique customers where this component is also used
        shared_customers = list({
            c["customer_name"] for c in common
        })

        # how many of the common usages have a shortage
        shortage_count = sum(
            1 for c in common
            if c["allocation"] and c["allocation"]["shortage_qty"] > 0
        )

        result.append({
            "component_id":     comp.id,
            "component_name":   comp.name,
            "sap_code":         comp.sap_code,
            "uom":              comp.uom,
            "quantity_per_part": float(comp.quantity_per_part),
            "is_common":        len(common) > 0,
            "common_count":     len(common),
            "shared_customers": shared_customers,
            "shortage_count":   shortage_count,   # how many common usages are under shortage
            "common_in":        common
        })

    return result


# ------------------------------------------------------------------ #
# helper for when no matches found
# ------------------------------------------------------------------ #
def _build_empty_response(components):
    return [
        {
            "component_id":      comp.id,
            "component_name":    comp.name,
            "sap_code":          comp.sap_code,
            "uom":               comp.uom,
            "quantity_per_part": float(comp.quantity_per_part),
            "is_common":         False,
            "common_count":      0,
            "shared_customers":  [],
            "shortage_count":    0,
            "common_in":         []
        }
        for comp in components
    ]



# ================================================================== #
# API 1 — Overview stat cards
# GET /api/suppliers/overview
# ================================================================== #
@app.get("/api/suppliers/overview")
def get_suppliers_overview(
    month: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    # All suppliers
    suppliers = db.query(Supplier).all()
    supplier_ids = [s.id for s in suppliers]
    supplier_map = {s.id: s.name for s in suppliers}

    # Latest performance per supplier (most recent date per supplier)
    latest_perf_subq = db.query(
        SupplierPerformance.supplier_id,
        func.max(SupplierPerformance.date).label("max_date")
    ).group_by(SupplierPerformance.supplier_id).subquery()

    latest_perfs = db.query(SupplierPerformance).join(
        latest_perf_subq,
        (SupplierPerformance.supplier_id == latest_perf_subq.c.supplier_id) &
        (SupplierPerformance.date == latest_perf_subq.c.max_date)
    ).all()

    total     = len(suppliers)
    avg_quality  = round(sum(p.quality_score  for p in latest_perfs) / len(latest_perfs), 2) if latest_perfs else 0
    avg_delivery = round(sum(p.delivery_score for p in latest_perfs) / len(latest_perfs), 2) if latest_perfs else 0
    avg_risk     = round(sum(p.risk_score     for p in latest_perfs) / len(latest_perfs), 2) if latest_perfs else 0
    avg_ontime   = round(sum(p.ontime_percentage for p in latest_perfs) / len(latest_perfs), 2) if latest_perfs else 0

    RISK_THRESHOLD = 60  # anything below = at risk
    at_risk = [
        {
            "supplier_id":   p.supplier_id,
            "supplier_name": supplier_map.get(p.supplier_id),
            "risk_score":    float(p.risk_score)
        }
        for p in latest_perfs if float(p.risk_score) < RISK_THRESHOLD
    ]

    return {
        "total_suppliers":    total,
        "avg_quality_score":  avg_quality,
        "avg_delivery_score": avg_delivery,
        "avg_risk_score":     avg_risk,
        "avg_ontime_pct":     avg_ontime,
        "at_risk_count":      len(at_risk),
        "at_risk_suppliers":  at_risk,
        "suppliers": [
            {"id": s.id, "name": s.name} for s in suppliers
        ]
    }


# ================================================================== #
# API 2 — Performance trends + radar data
# GET /api/suppliers/performance-trends?month=2026-03
# ================================================================== #
@app.get("/api/suppliers/performance-trends")
def get_performance_trends(
    month: Optional[str] = Query(None),
    supplier_ids: Optional[str] = Query(None),  # comma-separated: "1,2,3"
    db: Session = Depends(get_db)
):
    query = db.query(SupplierPerformance).join(
        Supplier, SupplierPerformance.supplier_id == Supplier.id
    )

    # filter by specific suppliers if passed
    if supplier_ids:
        ids = [int(i) for i in supplier_ids.split(",")]
        query = query.filter(SupplierPerformance.supplier_id.in_(ids))

    # filter by month range — show last 6 months if no month passed
    if month:
        year, mon = map(int, month.split("-"))
        from datetime import date
        start = date(year, mon, 1)
        end   = date(year, mon, 28)  # safe upper bound
        query = query.filter(
            SupplierPerformance.date >= start,
            SupplierPerformance.date <= end
        )

    records = query.order_by(
        SupplierPerformance.supplier_id,
        SupplierPerformance.date
    ).all()

    suppliers = db.query(Supplier).all()
    supplier_map = {s.id: s.name for s in suppliers}

    # --- Trend data: grouped by supplier for line chart ---
    trend_map = defaultdict(list)
    for r in records:
        trend_map[r.supplier_id].append({
            "date":             str(r.date),
            "quality_score":    float(r.quality_score),
            "delivery_score":   float(r.delivery_score),
            "risk_score":       float(r.risk_score),
            "ontime_percentage": float(r.ontime_percentage)
        })

    trends = [
        {
            "supplier_id":   sid,
            "supplier_name": supplier_map.get(sid, "Unknown"),
            "data":          data_points
        }
        for sid, data_points in trend_map.items()
    ]

    # --- Radar data: latest scores per supplier for radar chart ---
    latest_by_supplier = {}
    for r in records:
        # keep latest date per supplier
        if r.supplier_id not in latest_by_supplier or \
           r.date > latest_by_supplier[r.supplier_id].date:
            latest_by_supplier[r.supplier_id] = r

    radar = [
        {
            "supplier_id":      sid,
            "supplier_name":    supplier_map.get(sid, "Unknown"),
            "quality_score":    float(r.quality_score),
            "delivery_score":   float(r.delivery_score),
            "risk_score":       float(r.risk_score),
            "ontime_percentage": float(r.ontime_percentage),
            # composite = simple average of all 4
            "composite_score":  round(
                (float(r.quality_score) + float(r.delivery_score) +
                 float(r.risk_score) + float(r.ontime_percentage)) / 4, 2
            )
        }
        for sid, r in latest_by_supplier.items()
    ]

    return {
        "trends": trends,   # → line chart
        "radar":  radar     # → radar chart
    }


# ================================================================== #
# API 3 — Allocation + shortage summary per supplier
# GET /api/suppliers/allocation-summary?month=2026-03
# ================================================================== #
@app.get("/api/suppliers/allocation-summary")
def get_allocation_summary(
    month: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    suppliers    = db.query(Supplier).all()
    supplier_map = {s.id: s.name for s in suppliers}

    # All allocations filtered by month
    alloc_query = db.query(Allocation)
    alloc_query = filter_by_month(alloc_query, Allocation, month)
    allocations = alloc_query.all()

    # All inventory filtered by month
    inv_query = db.query(
        Inventory.supplier_id,
        Inventory.component_id,
        Inventory.stock
    )
    inv_query    = filter_by_month(inv_query, Inventory, month)
    inventories  = inv_query.all()

    # Components count per supplier
    components   = db.query(Component).all()
    comp_count   = defaultdict(set)   # supplier_id → set of component_ids
    for c in components:
        if c.supplier_id:
            comp_count[c.supplier_id].add(c.id)

    # Aggregate allocation per supplier
    alloc_agg = defaultdict(lambda: {
        "total_required":  0.0,
        "total_allocated": 0.0,
        "total_shortage":  0.0,
        "status_counts":   {"green": 0, "yellow": 0, "red": 0}
    })
    for a in allocations:
        sid = a.supplier_id
        alloc_agg[sid]["total_required"]  += float(a.required_qty  or 0)
        alloc_agg[sid]["total_allocated"] += float(a.allocated_qty or 0)
        alloc_agg[sid]["total_shortage"]  += float(a.shortage_qty  or 0)
        status = (a.status or "red").lower()
        if status in alloc_agg[sid]["status_counts"]:
            alloc_agg[sid]["status_counts"][status] += 1

    # Aggregate stock per supplier
    stock_agg = defaultdict(float)
    for inv in inventories:
        stock_agg[inv.supplier_id] += float(inv.stock or 0)

    # Build response
    result = []
    total_shortage_all = sum(v["total_shortage"] for v in alloc_agg.values())

    for s in suppliers:
        agg   = alloc_agg.get(s.id, {
            "total_required": 0.0, "total_allocated": 0.0,
            "total_shortage": 0.0, "status_counts": {"green": 0, "yellow": 0, "red": 0}
        })
        stock = stock_agg.get(s.id, 0.0)
        shortage = agg["total_shortage"]

        result.append({
            "supplier_id":        s.id,
            "supplier_name":      s.name,
            "total_stock":        round(stock, 2),
            "components_supplied": len(comp_count.get(s.id, set())),
            "total_required":     round(agg["total_required"],  2),
            "total_allocated":    round(agg["total_allocated"], 2),
            "total_shortage":     round(shortage, 2),
            "fulfillment_rate":   round(
                (agg["total_allocated"] / agg["total_required"] * 100)
                if agg["total_required"] > 0 else 100.0, 2
            ),
            "shortage_share_pct": round(                        # → donut slice size
                (shortage / total_shortage_all * 100)
                if total_shortage_all > 0 else 0.0, 2
            ),
            "status_counts":      agg["status_counts"]          # → stacked bar
        })

    # sort by shortage descending — worst suppliers first
    result.sort(key=lambda x: x["total_shortage"], reverse=True)
    return result


# ================================================================== #
# API 4 — Leaderboard + heatmap + component coverage
# GET /api/suppliers/leaderboard?month=2026-03
# ================================================================== #
@app.get("/api/suppliers/leaderboard")
def get_supplier_leaderboard(
    month: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    suppliers    = db.query(Supplier).all()
    supplier_map = {s.id: s.name for s in suppliers}

    # Latest perf this month
    perf_query = db.query(SupplierPerformance)
    perf_query = filter_by_month(perf_query, SupplierPerformance, month)
    curr_perfs = perf_query.all()

    # Previous month perf for delta calculation
    prev_perfs = []
    if month:
        year, mon = map(int, month.split("-"))
        prev_mon  = 12 if mon == 1 else mon - 1
        prev_year = year - 1 if mon == 1 else year
        prev_month_str = f"{prev_year}-{prev_mon:02d}"
        prev_query = db.query(SupplierPerformance)
        prev_query = filter_by_month(prev_query, SupplierPerformance, prev_month_str)
        prev_perfs = prev_query.all()

    # Component count per supplier (for bubble/bar chart)
    components   = db.query(Component).all()
    comp_by_sup  = defaultdict(set)
    for c in components:
        if c.supplier_id:
            comp_by_sup[c.supplier_id].add(c.id)

    # Map prev scores
    prev_map = defaultdict(list)
    for p in prev_perfs:
        prev_map[p.supplier_id].append(p)

    def composite(p):
        return round(
            (float(p.quality_score) + float(p.delivery_score) +
             float(p.risk_score) + float(p.ontime_percentage)) / 4, 2
        )

    def prev_composite(sid):
        records = prev_map.get(sid, [])
        if not records:
            return None
        return round(sum(composite(p) for p in records) / len(records), 2)

    # Group current by supplier → average if multiple records in month
    curr_map = defaultdict(list)
    for p in curr_perfs:
        curr_map[p.supplier_id].append(p)

    leaderboard = []
    heatmap     = []

    for s in suppliers:
        records = curr_map.get(s.id, [])
        if not records:
            continue

        avg_quality  = round(sum(float(p.quality_score)       for p in records) / len(records), 2)
        avg_delivery = round(sum(float(p.delivery_score)       for p in records) / len(records), 2)
        avg_risk     = round(sum(float(p.risk_score)           for p in records) / len(records), 2)
        avg_ontime   = round(sum(float(p.ontime_percentage)    for p in records) / len(records), 2)
        comp_score   = round((avg_quality + avg_delivery + avg_risk + avg_ontime) / 4, 2)
        prev_score   = prev_composite(s.id)
        delta        = round(comp_score - prev_score, 2) if prev_score is not None else None

        leaderboard.append({
            "supplier_id":        s.id,
            "supplier_name":      s.name,
            "composite_score":    comp_score,
            "delta_vs_last_month": delta,       # +/- change → show arrow up/down
            "trend":              "up" if delta and delta > 0 else
                                  "down" if delta and delta < 0 else "flat",
            "components_count":   len(comp_by_sup.get(s.id, set()))
        })

        # heatmap row — each score mapped to a colour band for the UI
        def band(score):
            if score >= 80:   return "green"
            elif score >= 60: return "yellow"
            else:             return "red"

        heatmap.append({
            "supplier_id":    s.id,
            "supplier_name":  s.name,
            "quality":        {"value": avg_quality,  "band": band(avg_quality)},
            "delivery":       {"value": avg_delivery, "band": band(avg_delivery)},
            "risk":           {"value": avg_risk,     "band": band(avg_risk)},
            "ontime":         {"value": avg_ontime,   "band": band(avg_ontime)},
            "composite":      {"value": comp_score,   "band": band(comp_score)},
        })

    # sort leaderboard best → worst
    leaderboard.sort(key=lambda x: x["composite_score"], reverse=True)
    for i, row in enumerate(leaderboard):
        row["rank"] = i + 1

    # component coverage — for bubble/bar chart
    coverage = [
        {
            "supplier_id":      s.id,
            "supplier_name":    s.name,
            "components_count": len(comp_by_sup.get(s.id, set()))
        }
        for s in suppliers
    ]
    coverage.sort(key=lambda x: x["components_count"], reverse=True)

    return {
        "leaderboard": leaderboard,   # → ranked list with delta arrows
        "heatmap":     heatmap,       # → color-coded score table
        "coverage":    coverage       # → bar/bubble chart
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
