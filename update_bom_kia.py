import json

def generate_items(count, start_sr, cat_name):
    item_templates = [
        ("Cap_100nf 50V 0603", "C", ["AVX", "Yageo"]),
        ("Res_10K 1% 0402", "R", ["Yageo", "Vishay"]),
        ("Inductor_47uH 2A", "L", ["Bourns", "Murata"]),
        ("IC_Microcontroller", "U", ["ST Micro", "NXP"]),
        ("Diode_Schottky 40V", "D", ["ON Semi", "Diodes Inc"]),
        ("Transistor_MOSFET N-Ch", "Q", ["Infineon", "Vishay"]),
        ("Connector_10-Pin FPC", "J", ["Molex", "TE Conn."]),
        ("Crystal_16MHz SMD", "Y", ["Abracon", "TXC"]),
        ("Fuse_2A 250V SMD", "F", ["Littelfuse", "Bel Fuse"]),
        ("Cap_4.7uF 50V 1206", "C", ["Taiyo Yuden", "KEMET"]),
        ("Res_4.7K 1% 0402", "R", ["Panasonic", "Vishay"]),
        ("Op-Amp LM358 SOIC-8", "U", ["TI", "ST Micro"])
    ]
    
    items = []
    for i in range(count):
        desc, ref_prefix, mfrs = item_templates[(start_sr - 1 + i) % len(item_templates)]
        idx = start_sr + i
        items.append({
            "sr_no": idx,
            "item_description": f"{desc} ({cat_name} spec)",
            "reference_designators": f"{ref_prefix}{idx},{ref_prefix}{idx+1}",
            "quantity_per_pcb": (idx % 4) + 1,
            "uom": "NOS",
            "sap_codes": [str(12050000 + idx * 10)],
            "alternate_parts": [
                { "manufacturer": mfrs[0], "mfr_part_no": f"PART-{mfrs[0][:3].upper()}-{idx*11}" },
                { "manufacturer": mfrs[1], "mfr_part_no": f"PART-{mfrs[1][:3].upper()}-{idx*22}" }
            ]
        })
    return items

def main():
    path = 'c:/Users/Asus/Downloads/SupplyIQ-main/backend/bom_data.json'
    with open(path, 'r', encoding='utf-8') as f:
        data = json.load(f)
        
    kia_cats = ["HVAC Control PCB", "Lighting Control Module", "Seat Control Unit", "Smart Key Module", "ADAS Sensor Board"]
    kia_parts = ["64031001", "64031002", "64031003", "64031004", "64031005", "64031006", "64031007", "64031008"]

    # Filter out all existing CUST-KIA data to rebuild it properly
    new_data = [entry for entry in data if entry.get("customer_id") != "CUST-KIA"]

    # Add back the CUST-KIA parts with the specified categories and items
    for part in kia_parts:
        new_entry = {
            "customer_id": "CUST-KIA",
            "part_item_code": part,
            "categories": []
        }
        for cname in kia_cats:
            new_entry["categories"].append({
                "name": cname,
                "items": generate_items(10, 1, cname)
            })
        new_data.append(new_entry)

    with open(path, 'w', encoding='utf-8') as f:
        json.dump(new_data, f, indent=2)

if __name__ == "__main__":
    main()
