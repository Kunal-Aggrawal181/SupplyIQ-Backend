
import json
import random
from datetime import datetime, timedelta

def generate_mpn(cat, name):
    if cat == "Capacitor":
        pkg = name.split()[-1] if ' ' in name else "0805"
        val_code = "104"
        if "100nf" in name: val_code = "104"
        elif "10uf" in name: val_code = "106"
        elif "4.7uf" in name: val_code = "475"
        elif "1uf" in name: val_code = "105"
        elif "22pf" in name: val_code = "220"
        volt_code = "5"
        if "16V" in name: volt_code = "4"
        elif "25V" in name: volt_code = "3"
        elif "10V" in name: volt_code = "8"
        return f"C{pkg}C{val_code}K{volt_code}RACAUTO"
    elif cat == "Resistor":
        pkg = name.split()[-1] if ' ' in name else "0603"
        val_code = "103"
        if "1k" in name: val_code = "102"
        elif "100R" in name: val_code = "101"
        elif "4.7k" in name: val_code = "472"
        elif "0R" in name: val_code = "000"
        return f"AC{pkg}KRX7R9BB{val_code}"
    elif cat == "IC":
        prefix = random.choice(["STM32", "MAX", "LM", "TPS", "SN74"])
        return f"{prefix}{random.randint(100, 999)}C{random.randint(1, 9)}T{random.randint(1, 9)}"
    else:
        return f"{cat[:3].upper()}{random.randint(1000, 9999)}-{random.choice(['A','B','C'])}{random.randint(10, 99)}"

def generate_seed():
    num_unique_parts = 200
    num_unique_components = 5000
    num_parts_per_customer = 50
    customers_list = [
        {"name": "Hyundai", "code": "HYU"}, {"name": "Kia", "code": "KIA"},
        {"name": "Maruti", "code": "MSI"}, {"name": "Honda", "code": "HON"},
        {"name": "Tata", "code": "TAT"}
    ]
    suppliers_pool = [
        "Kemet", "AVX", "Murata", "Taiyo Yuden", "Yageo", 
        "Vishay", "TDK", "Samsung Electro-Mechanics", 
        "Panasonic", "Rohm", "STMicroelectronics", 
        "NXP", "Microchip", "Texas Instruments", "Infineon"
    ]
    comp_categories = ["Capacitor", "Resistor", "Inductor", "IC", "Connector", "LED", "Diode", "Transistor"]
    uoms = ["NOS", "PCS", "SET"]
    
    suppliers = []
    for i, s_name in enumerate(suppliers_pool):
        suppliers.append({"id": i + 1, "name": s_name, "date": "2024-01-01"})
    
    comp_templates = []
    for i in range(num_unique_components):
        cat = random.choice(comp_categories)
        if cat == "Capacitor":
            val = random.choice(["100nf", "10uf", "4.7uf", "1uf", "22pf"])
            volt = random.choice(["50V", "16V", "25V", "10V"])
            pkg = random.choice(["0805", "0603", "1206", "0402"])
            name = f"Cap_{val} {volt} {pkg}"
        elif cat == "Resistor":
            val = random.choice(["10k", "1k", "100R", "4.7k", "0R"])
            pwr = random.choice(["1/10W", "1/16W", "1/8W"])
            pkg = random.choice(["0603", "0402", "0805"])
            name = f"Res_{val} {pwr} {pkg}"
        elif cat == "IC":
            name = f"IC_{random.choice(['MCU', 'OPAMP', 'REG', 'LOGIC'])}_{random.randint(1000, 9999)}"
        else:
            name = f"{cat}_{random.randint(100, 999)}"
        primary_sup = random.choice(suppliers)
        comp_templates.append({
            "name": name, "category": cat, "uom": random.choice(uoms),
            "sap_code": str(random.randint(12000000, 12999999)),
            "primary_supplier_id": primary_sup["id"]
        })
        
    part_templates = []
    part_prefixes = ["AC PANEL", "CONTL. ASSY", "INVERTER UNIT", "BCM MODULE", "DASHBOARD DISPLAY", "SENSOR HUB"]
    for i in range(num_unique_parts):
        prefix = random.choice(part_prefixes)
        code_suffix = f"{random.randint(10, 99)}X-J{random.randint(100, 999)}"
        part_templates.append({
            "name": f"{prefix} {code_suffix}", "part_code": f"P{100000 + i}",
            "unit_cost": round(random.uniform(50, 500), 2), "priority": random.randint(1, 3),
            "components_pool_indices": random.sample(range(num_unique_components), 100)
        })
        
    today = datetime.now().date()
    final_data = {
        "customers": [], "suppliers": suppliers, "part_master": [], "components": [],
        "mpns": [], "part_planning": [], "inventory": [], "supplier_performance": [],
        "action_table": [], "allocation": []
    }
    
    for s in suppliers:
        final_data["supplier_performance"].append({
            "supplier_id": s["id"], "date": str(today), "quality_score": round(random.uniform(80, 100), 1),
            "delivery_score": round(random.uniform(70, 100), 1), "risk_score": round(random.uniform(0, 20), 1),
            "ontime_percentage": round(random.uniform(85, 100), 1)
        })
    
    pm_counter = 1
    comp_counter = 1
    protected_inventory_indices = set() # Inventory indices we shouldn't set to 0
    inventory_items = [] # temporary storage
    
    for c_idx, cust in enumerate(customers_list):
        cust_id = c_idx + 1
        final_data["customers"].append({"id": cust_id, "name": cust["name"], "code": cust["code"], "date": str(today)})
        selected_parts = random.sample(part_templates, num_parts_per_customer)
        p2_parts = [p for p in selected_parts if p["priority"] == 2]
        p2_allocated_indices = set(random.sample(range(len(p2_parts)), len(p2_parts)//2)) if p2_parts else set()
        p2_count = 0
        
        for p_idx, pt in enumerate(selected_parts):
            pm_id = pm_counter
            pm_counter += 1
            sched_qty = random.randint(100, 1000)
            final_data["part_master"].append({
                "id": pm_id, "name": pt["name"], "customer_id": cust_id, "part_code": pt["part_code"],
                "unit_cost": pt["unit_cost"], "priority": pt["priority"], "date": str(today)
            })
            final_data["part_planning"].append({
                "part_id": pm_id, "date": str(today), "opening_stock": random.randint(0, 500),
                "schedule_qty": sched_qty, "dispatched_qty": random.randint(0, 100),
                "per_day_plan": random.randint(5, 50), "till_date_plan": random.randint(50, 200)
            })
            
            is_full_allocation = False
            if pt["priority"] == 1: is_full_allocation = True
            elif pt["priority"] == 2:
                if p2_count in p2_allocated_indices: is_full_allocation = True
                p2_count += 1
            
            for comp_idx in pt["components_pool_indices"]:
                template = comp_templates[comp_idx]
                c_id = comp_counter
                comp_counter += 1
                qty_per_part = random.randint(1, 15)
                final_data["components"].append({
                    "id": c_id, "name": template["name"], "part_id": pm_id,
                    "supplier_id": template["primary_supplier_id"], "category": template["category"],
                    "uom": template["uom"], "sap_code": template["sap_code"],
                    "quantity_per_part": qty_per_part, "date": str(today)
                })
                
                required_qty = qty_per_part * sched_qty
                alc_pct = 1.0 if is_full_allocation else (random.uniform(0.70, 0.95) if pt["priority"] == 2 else random.uniform(0.30, 0.70))
                allocated_qty = round(required_qty * alc_pct)
                shortage_qty = max(0, required_qty - allocated_qty)
                status = "Allocated" if shortage_qty == 0 else "Shortage"
                
                num_sups = random.randint(1, 3)
                selected_sups = random.sample(suppliers, num_sups)
                
                for s_idx, s in enumerate(selected_sups):
                    final_data["mpns"].append({"supplier_id": s["id"], "component_id": c_id, "mpn": generate_mpn(template["category"], template["name"]), "date": str(today)})
                    
                    if is_full_allocation and s_idx == 0:
                        stock_val = random.randint(required_qty, required_qty + 5000)
                        protected_inventory_indices.add(len(inventory_items))
                    else:
                        stock_val = random.randint(1, 20000) # Give some stock initially

                    inventory_items.append({
                        "supplier_id": s["id"], "component_id": c_id, "stock": stock_val,
                        "date": str(today), "last_updated": str(datetime.now())
                    })
                
                final_data["allocation"].append({
                    "date": str(today), "part_id": pm_id, "component_id": c_id, "supplier_id": selected_sups[0]["id"],
                    "required_qty": required_qty, "allocated_qty": allocated_qty, "shortage_qty": shortage_qty, "status": status
                })

    # Apply 33.4% Stock = 0 rule across the table
    # Total inventory rows: len(inventory_items)
    num_to_zero = int(len(inventory_items) * 0.334)
    # Available indices (not protected)
    available_indices = [i for i in range(len(inventory_items)) if i not in protected_inventory_indices]
    
    # Randomly pick indices to set to zero
    zero_indices = random.sample(available_indices, min(num_to_zero, len(available_indices)))
    
    for idx in zero_indices:
        inventory_items[idx]["stock"] = 0
    
    final_data["inventory"] = inventory_items

    with open("backend/seed_data/seed_v2.json", "w") as f:
        json.dump(final_data, f, indent=2)
    print(f"Generated seed data: {len(final_data['part_master'])} parts, {comp_counter-1} components.")
    print(f"Inventory: {len(inventory_items)} rows. {len(zero_indices)} rows set to 0 stock (33.4%).")

if __name__ == "__main__":
    generate_seed()
