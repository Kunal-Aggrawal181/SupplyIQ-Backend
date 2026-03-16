from sqlalchemy import Column, Integer, String, Float, Text, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship
from database import Base


class Kpi(Base):
    __tablename__ = "kpis"
    id = Column(Integer, primary_key=True, default=1)
    totalParts = Column(Integer)
    greenParts = Column(Integer)
    yellowParts = Column(Integer)
    redParts = Column(Integer)
    totalDispatchValue = Column(String)
    dispatchChange = Column(String)
    avgOnTime = Column(String)
    activeSuppliers = Column(Integer)
    openAlerts = Column(Integer)


class Customer(Base):
    __tablename__ = "customers"
    id = Column(String, primary_key=True)
    name = Column(String)
    shortName = Column(String)
    code = Column(String)
    color = Column(String)
    totalParts = Column(Integer)
    green = Column(Integer)
    yellow = Column(Integer)
    red = Column(Integer)
    totalValue = Column(String)
    onTime = Column(String)
    project = Column(String)
    contactPerson = Column(String)


class Part(Base):
    __tablename__ = "parts"
    id = Column(Integer, primary_key=True, autoincrement=True)
    customerId = Column(String, ForeignKey("customers.id"))
    sno = Column(Integer)
    itemCode = Column(String)
    project = Column(String)
    supplier = Column(String)
    desc = Column(String)
    opening = Column(Float)
    scheduleN = Column(Float)
    dispatched = Column(Float)
    perDayPlan = Column(Float)
    tillDatePlan = Column(Float)
    gap = Column(Float)
    balance = Column(Float)
    pct = Column(Float)
    status = Column(String)
    leadTime = Column(Integer)
    unitCost = Column(Float)
    moq = Column(Integer)


class Supplier(Base):
    __tablename__ = "suppliers"
    id = Column(String, primary_key=True)
    name = Column(String)
    score = Column(Float)
    leadTime = Column(String)
    unitCost = Column(String)
    quality = Column(Integer)
    delivery = Column(Integer)
    cost = Column(Integer)
    risk = Column(String)
    riskScore = Column(Integer)
    response = Column(Integer)
    activeOrders = Column(Integer)
    partsSupplied = Column(Integer)
    onTimePct = Column(Integer)
    color = Column(String)
    status = Column(String)


class SupplierDeliveryTrend(Base):
    __tablename__ = "supplier_delivery_trend"
    id = Column(Integer, primary_key=True, autoincrement=True)
    month = Column(String)
    lil = Column(Integer)
    osram = Column(Integer)
    sup_c = Column(Integer)
    sup_x = Column(Integer)


class AiAlert(Base):
    __tablename__ = "ai_alerts"
    id = Column(String, primary_key=True)
    severity = Column(String)
    category = Column(String)
    title = Column(String)
    desc = Column(Text)
    affectedCustomer = Column(String)
    affectedParts = Column(Text)   # JSON string
    currentSupplier = Column(String)
    altSupplier = Column(String)
    altSupplierId = Column(String)
    altMatch = Column(Integer)
    costImpact = Column(String)
    leadTimeImpact = Column(String)
    source = Column(String)
    confidence = Column(Integer)
    ts = Column(String)


class Action(Base):
    __tablename__ = "actions"
    id = Column(Integer, primary_key=True, autoincrement=True)
    type = Column(String)
    label = Column(String)
    alertId = Column(String, nullable=True)
    alertTitle = Column(String, nullable=True)
    action = Column(String, nullable=True)
    fromSupplier = Column(String, nullable=True)
    toSupplier = Column(String, nullable=True)
    affectedParts = Column(Text, nullable=True)  # JSON string
    customer = Column(String, nullable=True)
    partCode = Column(String, nullable=True)
    partDesc = Column(String, nullable=True)
    supplierId = Column(String, nullable=True)
    quantity = Column(Integer, nullable=True)
    ts = Column(String)


# ── BOM / Component Breakdown ──────────────────────────────────────────────────

class ComponentCategory(Base):
    """A section/group in the BOM, e.g. 'AAEL HL HB + Driver'.

    Optionally linked to a specific Part via (customer_id, part_item_code).
    One part can have multiple categories; one category belongs to one part.
    """
    __tablename__ = "component_categories"
    __table_args__ = (
        # Same category name is allowed across different parts
        UniqueConstraint("customer_id", "part_item_code", "name", name="uq_cat_per_part"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String, nullable=False)
    # Link to an existing Part row (optional – existing standalone categories stay valid)
    customer_id = Column(String, ForeignKey("customers.id"), nullable=True)
    part_item_code = Column(String, nullable=True)   # matches Part.itemCode
    created_at = Column(String)

    items = relationship(
        "ComponentItem",
        back_populates="category",
        cascade="all, delete-orphan",
    )


class ComponentItem(Base):
    """One logical BOM line item, e.g. 'Cap_100nf 50V 0603'."""
    __tablename__ = "component_items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    category_id = Column(Integer, ForeignKey("component_categories.id"), nullable=False)
    sr_no = Column(Integer, nullable=True)
    item_description = Column(String, nullable=False)
    # reference_designators stored as JSON array string, e.g. '["C2","C9","C12"]'
    reference_designators = Column(Text, nullable=True)
    quantity_per_pcb = Column(Float, nullable=False)
    uom = Column(String, nullable=False, default="NOS")
    created_at = Column(String)

    category = relationship("ComponentCategory", back_populates="items")
    alternate_parts = relationship(
        "ComponentAlternatePart",
        back_populates="component_item",
        cascade="all, delete-orphan",
    )
    sap_codes = relationship(
        "ComponentSapCode",
        back_populates="component_item",
        cascade="all, delete-orphan",
    )


class ComponentAlternatePart(Base):
    """An approved vendor/alternate for a ComponentItem."""
    __tablename__ = "component_alternate_parts"
    __table_args__ = (
        # Prevent the same part number being listed twice under one item
        UniqueConstraint("component_item_id", "mfr_part_no", name="uq_item_mfr_part"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    component_item_id = Column(Integer, ForeignKey("component_items.id"), nullable=False)
    manufacturer = Column(String, nullable=False)
    mfr_part_no = Column(String, nullable=False)

    component_item = relationship("ComponentItem", back_populates="alternate_parts")


class ComponentSapCode(Base):
    """One SAP code linked to a ComponentItem (supports multiple SAP codes)."""
    __tablename__ = "component_sap_codes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    component_item_id = Column(Integer, ForeignKey("component_items.id"), nullable=False)
    sap_code = Column(String, nullable=False)

    component_item = relationship("ComponentItem", back_populates="sap_codes")
