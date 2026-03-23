
import json
from datetime import datetime
from sqlalchemy.orm import Session
from database import SessionLocal, engine, Base
from models import (
    Customer, Supplier, PartMaster, Component, Mpn,
    PartPlanning, Inventory,
    SupplierPerformance, ActionTable, Allocation
)

def str_to_date(s):
    if not s: return None
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except:
        return None

def str_to_datetime(s):
    if not s: return None
    try:
        return datetime.fromisoformat(s)
    except:
        return datetime.now()

def push_to_db():
    print("Recreating tables...")
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    
    print("Loading JSON...")
    with open("backend/seed_data/seed_v2.json", "r") as f:
        data = json.load(f)
    
    db = SessionLocal()
    try:
        # Customers
        print(f"Pushing {len(data['customers'])} customers...")
        for c in data['customers']:
            db.add(Customer(id=c['id'], name=c['name'], code=c['code'], date=str_to_date(c['date'])))
        db.commit()
        
        # Suppliers
        print(f"Pushing {len(data['suppliers'])} suppliers...")
        for s in data['suppliers']:
            db.add(Supplier(id=s['id'], name=s['name'], date=str_to_date(s['date'])))
        db.commit()
        
        # Part Master
        print(f"Pushing {len(data['part_master'])} parts...")
        for pm in data['part_master']:
            db.add(PartMaster(
                id=pm['id'], name=pm['name'], customer_id=pm['customer_id'],
                part_code=pm['part_code'], unit_cost=pm['unit_cost'],
                priority=pm['priority'], date=str_to_date(pm['date'])
            ))
        db.commit()
        
        # Components
        print(f"Pushing {len(data['components'])} components...")
        comp_mappings = []
        for c in data['components']:
            comp_mappings.append({
                "id": c['id'], "name": c['name'], "part_id": c['part_id'],
                "supplier_id": c['supplier_id'], "category": c['category'],
                "uom": c['uom'], "sap_code": c['sap_code'],
                "quantity_per_part": c.get("quantity_per_part"),
                "date": str_to_date(c['date'])
            })
        db.bulk_insert_mappings(Component, comp_mappings)
        db.commit()
        
        # MPNs
        print("Pushing MPNs...")
        db.bulk_insert_mappings(Mpn, [{**m, "date": str_to_date(m['date'])} for m in data['mpns']])
        db.commit()
        
        # Part Planning
        print("Pushing Part Planning...")
        db.bulk_insert_mappings(PartPlanning, [{**p, "date": str_to_date(p['date'])} for p in data['part_planning']])
        db.commit()
        
        # Inventory
        print("Pushing Inventory...")
        db.bulk_insert_mappings(Inventory, [
            {**i, "date": str_to_date(i['date']), "last_updated": str_to_datetime(i['last_updated'])} 
            for i in data['inventory']
        ])
        db.commit()
        
        # Supplier Performance
        print("Pushing Supplier Performance...")
        db.bulk_insert_mappings(SupplierPerformance, [{**sp, "date": str_to_date(sp['date'])} for sp in data['supplier_performance']])
        db.commit()
        
        # Action Table
        print("Pushing Action Table...")
        db.bulk_insert_mappings(ActionTable, [{**a, "date": str_to_date(a['date'])} for a in data['action_table']])
        db.commit()
        
        # Allocation
        print("Pushing Allocations...")
        db.bulk_insert_mappings(Allocation, [{**al, "date": str_to_date(al['date'])} for al in data['allocation']])
        db.commit()
        
        print("Successfully seeded database.")
    except Exception as e:
        print(f"Error: {e}")
        db.rollback()
    finally:
        db.close()

if __name__ == "__main__":
    push_to_db()
