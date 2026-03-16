"""
Seed the database with initial data.
Run once: python seed.py
Skips seeding if data already exists.
"""
import json
from database import engine, SessionLocal
from models import Base, Kpi, Customer, Part, Supplier, SupplierDeliveryTrend, AiAlert

Base.metadata.create_all(bind=engine)

db = SessionLocal()

# ── Guard: skip if already seeded ─────────────────────────
if db.query(Kpi).count() > 0:
    print("Database already seeded. Skipping.")
    db.close()
    exit()

# ── KPIs ──────────────────────────────────────────────────
db.add(Kpi(
    id=1,
    totalParts=34, greenParts=15, yellowParts=11, redParts=8,
    totalDispatchValue="₹126.9L", dispatchChange="+5.1%",
    avgOnTime="83%", activeSuppliers=4, openAlerts=3,
))

# ── Base dispatch parts (Honda) ───────────────────────────
DISPATCH_PARTS = [
    dict(sno=1,  itemCode="61025856", project="SOP", supplier="LIL",  desc="AC PANEL CPH0572D / AUTO A/C SW - NH900L1-K511",          opening=120,  scheduleN=120,  dispatched=0,    perDayPlan=5,  tillDatePlan=5,  gap=-5,   balance=120,   pct=0,       status="red",    leadTime=21, unitCost=142, moq=500),
    dict(sno=2,  itemCode="61035830", project="SOP", supplier="LIL",  desc="CONTL ASSY AUTO A/C - 79600-31X-J411-NH892L",              opening=62,   scheduleN=62,   dispatched=90,   perDayPlan=3,  tillDatePlan=3,  gap=87,   balance=-28,   pct=338.71,  status="green",  leadTime=14, unitCost=138, moq=500),
    dict(sno=3,  itemCode="61035831", project="SOP", supplier="LIL",  desc="CONTL ASSY AUTO A/C - 79600-31X K511-M1-TYPEV",            opening=1379, scheduleN=180,  dispatched=0,    perDayPlan=8,  tillDatePlan=8,  gap=-8,   balance=180,   pct=0,       status="red",    leadTime=18, unitCost=145, moq=200),
    dict(sno=4,  itemCode="61025857", project="SOP", supplier="LIL",  desc="CONTL ASSY AUTO A/C - J41/CPH0572E",                       opening=4423, scheduleN=120,  dispatched=60,   perDayPlan=5,  tillDatePlan=5,  gap=55,   balance=60,    pct=1150,    status="yellow", leadTime=14, unitCost=142, moq=500),
    dict(sno=5,  itemCode="61025855", project="SOP", supplier="LIL",  desc="CONTL ASSY AUTO A/C - K41/CPH0572C",                       opening=0,    scheduleN=0,    dispatched=0,    perDayPlan=0,  tillDatePlan=0,  gap=0,    balance=0,     pct=0,       status="green",  leadTime=14, unitCost=142, moq=500),
    dict(sno=6,  itemCode="61039987", project="SOP", supplier="LIL",  desc="CPH0572A/ICS2770 79600-32N K511 M1-NH1071L",               opening=0,    scheduleN=1530, dispatched=1290, perDayPlan=67, tillDatePlan=67, gap=1223, balance=240,   pct=1939.22, status="yellow", leadTime=12, unitCost=149, moq=300),
    dict(sno=7,  itemCode="61038819", project="SOP", supplier="Osram",desc="LED 7960031X K412M1",                                      opening=3350, scheduleN=1230, dispatched=60,   perDayPlan=53, tillDatePlan=53, gap=7,    balance=1170,  pct=112.2,   status="yellow", leadTime=16, unitCost=135, moq=800),
    dict(sno=8,  itemCode="61038820", project="SOP", supplier="LIL",  desc="7960031X K512M1-NH9000L1",                                 opening=0,    scheduleN=0,    dispatched=990,  perDayPlan=0,  tillDatePlan=0,  gap=990,  balance=-990,  pct=0,       status="green",  leadTime=10, unitCost=128, moq=500),
    dict(sno=9,  itemCode="61038931", project="SOP", supplier="LIL",  desc="7960031X K512M1-TYPEV",                                    opening=0,    scheduleN=0,    dispatched=180,  perDayPlan=0,  tillDatePlan=0,  gap=180,  balance=-180,  pct=0,       status="green",  leadTime=10, unitCost=130, moq=200),
    dict(sno=10, itemCode="61038932", project="SOP", supplier="LIL",  desc="7960031X J412M1 (Variant A)",                              opening=0,    scheduleN=0,    dispatched=0,    perDayPlan=0,  tillDatePlan=0,  gap=0,    balance=0,     pct=0,       status="green",  leadTime=14, unitCost=132, moq=500),
    dict(sno=11, itemCode="61038933", project="SOP", supplier="LIL",  desc="7960031X J412M1 (Variant B)",                              opening=285,  scheduleN=28,   dispatched=0,    perDayPlan=1,  tillDatePlan=1,  gap=-1,   balance=28,    pct=0,       status="red",    leadTime=21, unitCost=140, moq=100),
]

# ── Customers ─────────────────────────────────────────────
honda = Customer(id="CUST-HCI", name="Honda Cars India", shortName="Honda", code="HCI", color="#6366f1", totalParts=11, green=5, yellow=3, red=3, totalValue="₹42.8L", onTime="82%", project="SOP", contactPerson="Rajesh Mehta")
maruti = Customer(id="CUST-MSIL", name="Maruti Suzuki India Ltd", shortName="Maruti", code="MSIL", color="#0ea5e9", totalParts=8, green=5, yellow=2, red=1, totalValue="₹31.2L", onTime="93%", project="SOP", contactPerson="Anita Sharma")
tata = Customer(id="CUST-TML", name="Tata Motors Ltd", shortName="Tata", code="TML", color="#f59e0b", totalParts=7, green=2, yellow=3, red=2, totalValue="₹24.5L", onTime="71%", project="SOP", contactPerson="Vikram Patel")
kia = Customer(id="CUST-KIA", name="Kia India", shortName="Kia", code="KIA", color="#22c55e", totalParts=8, green=3, yellow=3, red=2, totalValue="₹28.4L", onTime="85%", project="SOP", contactPerson="Suresh Kumar")
db.add_all([honda, maruti, tata, kia])

# ── Honda parts (all 11 base parts) ──────────────────────
for p in DISPATCH_PARTS:
    db.add(Part(customerId="CUST-HCI", **p))

# ── Maruti parts ──────────────────────────────────────────
def _base(idx): return DISPATCH_PARTS[idx]

maruti_parts = [
    dict(**{**_base(1), "itemCode": "62011001", "desc": "HVAC CONTROL MODULE - BALENO",   "status": "green",  "supplier": "LIL",   "pct": 98}),
    dict(**{**_base(5), "itemCode": "62011002", "desc": "AUTO A/C CONTROLLER - SWIFT",    "status": "green",  "supplier": "Osram", "pct": 104}),
    dict(**{**_base(7), "itemCode": "62011003", "desc": "LED PANEL UNIT - DZIRE",          "status": "green",  "supplier": "LIL",   "pct": 100}),
    dict(**{**_base(8), "itemCode": "62011004", "desc": "TEMP SENSOR ASSY - ERTIGA",       "status": "green",  "supplier": "LIL",   "pct": 99}),
    dict(**{**_base(4), "itemCode": "62011005", "desc": "BLOWER CONTROL - IGNIS",          "status": "green",  "supplier": "LIL",   "pct": 96}),
    dict(**{**_base(3), "itemCode": "62011006", "desc": "DISPLAY MODULE - CIAZ",           "status": "yellow", "supplier": "Osram", "pct": 55,  "gap": 22}),
    dict(**{**_base(6), "itemCode": "62011007", "desc": "CONTROL PANEL - VITARA",          "status": "yellow", "supplier": "LIL",   "pct": 72,  "gap": 14}),
    dict(**{**_base(0), "itemCode": "62011008", "desc": "PCB ASSY - FRONX",               "status": "red",    "supplier": "LIL",   "pct": 0,   "gap": -6}),
]
for i, p in enumerate(maruti_parts, start=1):
    db.add(Part(customerId="CUST-MSIL", sno=i, **{k: v for k, v in p.items() if k != "sno"}))

# ── Tata parts ────────────────────────────────────────────
tata_parts = [
    dict(**{**_base(1), "itemCode": "63021001", "desc": "A/C CONTROL MODULE - NEXON EV",  "status": "green",  "supplier": "LIL",   "pct": 110}),
    dict(**{**_base(8), "itemCode": "63021002", "desc": "CLIMATE CTRL - HARRIER",          "status": "green",  "supplier": "Osram", "pct": 102}),
    dict(**{**_base(3), "itemCode": "63021003", "desc": "THERMAL MGT UNIT - PUNCH EV",     "status": "yellow", "supplier": "LIL",   "pct": 68,  "gap": 30}),
    dict(**{**_base(6), "itemCode": "63021004", "desc": "LED CLUSTER - SAFARI",            "status": "yellow", "supplier": "Osram", "pct": 45,  "gap": 18}),
    dict(**{**_base(5), "itemCode": "63021005", "desc": "HVAC ECU - TIGOR EV",             "status": "yellow", "supplier": "LIL",   "pct": 80,  "gap": 9}),
    dict(**{**_base(0), "itemCode": "63021006", "desc": "COMPRESSOR CTRL - ALTROZ",        "status": "red",    "supplier": "LIL",   "pct": 5,   "gap": -12}),
    dict(**{**_base(2), "itemCode": "63021007", "desc": "AMBIENT LIGHT MODULE - CURVV",    "status": "red",    "supplier": "Osram", "pct": 0,   "gap": -8}),
]
for i, p in enumerate(tata_parts, start=1):
    db.add(Part(customerId="CUST-TML", sno=i, **{k: v for k, v in p.items() if k != "sno"}))

# ── Kia parts ─────────────────────────────────────────────
# scheduleN values 400–550 give a visible plan-vs-forecast gap (~8–11 units/month)
kia_parts = [
    dict(sno=1, itemCode="64031001", project="SOP", supplier="LIL",   desc="A/C CONTROL MODULE - SELTOS",   opening=480, scheduleN=480, dispatched=500, perDayPlan=22, tillDatePlan=22, gap=478,  balance=-20,  pct=104, status="green",  leadTime=14, unitCost=142, moq=300),
    dict(sno=2, itemCode="64031002", project="SOP", supplier="Osram", desc="LED CLUSTER UNIT - SONET",       opening=360, scheduleN=360, dispatched=375, perDayPlan=16, tillDatePlan=16, gap=359,  balance=-15,  pct=104, status="green",  leadTime=12, unitCost=149, moq=200),
    dict(sno=3, itemCode="64031003", project="SOP", supplier="LIL",   desc="HVAC DISPLAY MODULE - CARENS",   opening=540, scheduleN=540, dispatched=555, perDayPlan=25, tillDatePlan=25, gap=530,  balance=-15,  pct=103, status="green",  leadTime=16, unitCost=138, moq=400),
    dict(sno=4, itemCode="64031004", project="SOP", supplier="LIL",   desc="THERMAL MGT CTRL - EV6",        opening=420, scheduleN=420, dispatched=310, perDayPlan=19, tillDatePlan=19, gap=38,   balance=110,  pct=74,  status="yellow", leadTime=18, unitCost=145, moq=200),
    dict(sno=5, itemCode="64031005", project="SOP", supplier="Osram", desc="AMBIENT LIGHT CTRL - CARNIVAL",  opening=500, scheduleN=500, dispatched=380, perDayPlan=23, tillDatePlan=23, gap=20,   balance=120,  pct=76,  status="yellow", leadTime=14, unitCost=149, moq=300),
    dict(sno=6, itemCode="64031006", project="SOP", supplier="LIL",   desc="COMPRESSOR MODULE - SPORTAGE",   opening=460, scheduleN=460, dispatched=330, perDayPlan=21, tillDatePlan=21, gap=15,   balance=130,  pct=72,  status="yellow", leadTime=16, unitCost=142, moq=200),
    dict(sno=7, itemCode="64031007", project="SOP", supplier="LIL",   desc="PCB CONTROL UNIT - NIRO EV",    opening=400, scheduleN=400, dispatched=0,   perDayPlan=18, tillDatePlan=18, gap=-18,  balance=400,  pct=0,   status="red",    leadTime=21, unitCost=140, moq=100),
    dict(sno=8, itemCode="64031008", project="SOP", supplier="Osram", desc="SENSOR ASSY - EV9",              opening=550, scheduleN=550, dispatched=28,  perDayPlan=25, tillDatePlan=25, gap=-22,  balance=522,  pct=5,   status="red",    leadTime=20, unitCost=149, moq=200),
]
for p in kia_parts:
    db.add(Part(customerId="CUST-KIA", **p))

# ── Suppliers ─────────────────────────────────────────────
db.add_all([
    Supplier(id="LIL",   name="LIL Electronics",    score=8.2, leadTime="14 days", unitCost="₹142/u", quality=82, delivery=80, cost=85, risk="Low",    riskScore=80, response=75, activeOrders=18, partsSupplied=62, onTimePct=82, color="#6366f1", status="active"),
    Supplier(id="Osram", name="Osram GmbH",          score=9.1, leadTime="12 days", unitCost="₹149/u", quality=95, delivery=91, cost=80, risk="Low",    riskScore=92, response=88, activeOrders=11, partsSupplied=34, onTimePct=91, color="#10b981", status="active"),
    Supplier(id="SUP-C", name="Supplier C Pvt Ltd",  score=7.4, leadTime="18 days", unitCost="₹138/u", quality=72, delivery=74, cost=88, risk="Medium", riskScore=65, response=70, activeOrders=7,  partsSupplied=21, onTimePct=74, color="#f59e0b", status="active"),
    Supplier(id="SUP-X", name="Supplier X Corp",     score=5.8, leadTime="22 days", unitCost="₹135/u", quality=48, delivery=62, cost=90, risk="High",   riskScore=38, response=55, activeOrders=4,  partsSupplied=12, onTimePct=58, color="#ef4444", status="watch"),
])

# ── Supplier delivery trend ───────────────────────────────
trend_data = [
    ("Oct", 88, 92, 76, 65),
    ("Nov", 85, 93, 74, 60),
    ("Dec", 82, 94, 78, 58),
    ("Jan", 84, 91, 80, 62),
    ("Feb", 80, 92, 72, 55),
    ("Mar", 82, 91, 74, 48),
]
for month, lil, osram, sup_c, sup_x in trend_data:
    db.add(SupplierDeliveryTrend(month=month, lil=lil, osram=osram, sup_c=sup_c, sup_x=sup_x))

# ── AI Alerts ─────────────────────────────────────────────
db.add_all([
    AiAlert(
        id="ALERT-001", severity="critical", category="Supply Disruption",
        title="Taiwan MLCC Semiconductor Shortage",
        desc="Global multi-layer ceramic capacitor (MLCC) shortage detected via industry feeds. LIL's IC procurement pipeline is at risk within 30 days. 3 parts for Honda Cars India are directly impacted.",
        affectedCustomer="Honda Cars India",
        affectedParts=json.dumps(["61025856", "61035831", "61038933"]),
        currentSupplier="LIL", altSupplier="Osram", altSupplierId="Osram",
        altMatch=94, costImpact="+₹8,200", leadTimeImpact="-3 days",
        source="Industry News Feed + ML Risk Model", confidence=87,
        ts="Mar 06, 09:14 AM",
    ),
    AiAlert(
        id="ALERT-002", severity="warning", category="Logistics",
        title="JNPT Port Congestion — 7-Day Delay Risk",
        desc="Jawaharlal Nehru Port (JNPT) reporting major congestion due to container vessel backlog. Inbound raw material shipments from LIL for Maruti Suzuki order may face 5–7 day delays.",
        affectedCustomer="Maruti Suzuki India Ltd",
        affectedParts=json.dumps(["62011006", "62011007"]),
        currentSupplier="LIL", altSupplier="Supplier C Pvt Ltd", altSupplierId="SUP-C",
        altMatch=78, costImpact="+₹4,100", leadTimeImpact="+2 days",
        source="Port Authority API + Logistics Partner", confidence=79,
        ts="Mar 06, 08:45 AM",
    ),
    AiAlert(
        id="ALERT-003", severity="info", category="Demand Signal",
        title="Q2 Seasonal Demand Surge Predicted — +18%",
        desc="ML forecasting model predicts 18% demand increase for April–June based on 3-year seasonal pattern and CRM pipeline data. Pre-buying recommended for critical LED components.",
        affectedCustomer="All Customers",
        affectedParts=json.dumps(["61025857", "61039987", "62011006"]),
        currentSupplier="LIL", altSupplier="LIL (Bulk Pre-Buy)", altSupplierId="LIL",
        altMatch=98, costImpact="-₹12,000 (bulk discount)", leadTimeImpact="0 days",
        source="ML Demand Model + CRM Pipeline", confidence=92,
        ts="Mar 05, 11:30 PM",
    ),
])

db.commit()
db.close()
print("✅ Database seeded successfully.")
