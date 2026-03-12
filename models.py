from sqlalchemy import Column, Integer, String, Float, Text, ForeignKey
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
