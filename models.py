from sqlalchemy import Column, Integer, String, Float, Text, ForeignKey, Date, DateTime, Numeric
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from database import Base


class Customer(Base):
    __tablename__ = "customer"
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String)
    code = Column(String, unique=True)
    date = Column(Date)
    created_at = Column(DateTime, server_default=func.now())

    parts = relationship("PartMaster", back_populates="customer")


class Supplier(Base):
    __tablename__ = "supplier"
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String)
    date = Column(Date)
    created_at = Column(DateTime, server_default=func.now())

    components = relationship("Component", back_populates="supplier")
    mpns = relationship("Mpn", back_populates="supplier")
    inventories = relationship("Inventory", back_populates="supplier")
    performances = relationship("SupplierPerformance", back_populates="supplier")
    allocations = relationship("Allocation", back_populates="supplier")


class PartMaster(Base):
    __tablename__ = "part_master"
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String)
    customer_id = Column(Integer, ForeignKey("customer.id"))
    part_code = Column(String)
    unit_cost = Column(Numeric)
    priority = Column(Integer)
    date = Column(Date)
    created_at = Column(DateTime, server_default=func.now())

    customer = relationship("Customer", back_populates="parts")
    components = relationship("Component", back_populates="part")
    planning = relationship("PartPlanning", back_populates="part")
    actions = relationship("ActionTable", back_populates="part")
    allocations = relationship("Allocation", back_populates="part")


class Component(Base):
    __tablename__ = "component"
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String)
    part_id = Column(Integer, ForeignKey("part_master.id"))
    supplier_id = Column(Integer, ForeignKey("supplier.id"))
    category = Column(String)
    uom = Column(String)
    sap_code = Column(String)
    quantity_per_part = Column(Numeric)
    date = Column(Date)
    created_at = Column(DateTime, server_default=func.now())

    part = relationship("PartMaster", back_populates="components")
    supplier = relationship("Supplier", back_populates="components")
    mpns = relationship("Mpn", back_populates="component")
    inventories = relationship("Inventory", back_populates="component")
    allocations = relationship("Allocation", back_populates="component")


class Mpn(Base):
    __tablename__ = "mpn"
    id = Column(Integer, primary_key=True, autoincrement=True)
    supplier_id = Column(Integer, ForeignKey("supplier.id"))
    component_id = Column(Integer, ForeignKey("component.id"))
    mpn = Column(String)
    date = Column(Date)
    created_at = Column(DateTime, server_default=func.now())

    supplier = relationship("Supplier", back_populates="mpns")
    component = relationship("Component", back_populates="mpns")


class PartPlanning(Base):
    __tablename__ = "part_planning"
    id = Column(Integer, primary_key=True, autoincrement=True)
    part_id = Column(Integer, ForeignKey("part_master.id"))
    date = Column(Date)
    opening_stock = Column(Numeric)
    schedule_qty = Column(Numeric)
    dispatched_qty = Column(Numeric)
    per_day_plan = Column(Numeric)
    till_date_plan = Column(Numeric)
    created_at = Column(DateTime, server_default=func.now())

    part = relationship("PartMaster", back_populates="planning")


class Inventory(Base):
    __tablename__ = "inventory"
    id = Column(Integer, primary_key=True, autoincrement=True)
    supplier_id = Column(Integer, ForeignKey("supplier.id"))
    component_id = Column(Integer, ForeignKey("component.id"))
    stock = Column(Numeric)
    date = Column(Date)
    last_updated = Column(DateTime)
    created_at = Column(DateTime, server_default=func.now())

    supplier = relationship("Supplier", back_populates="inventories")
    component = relationship("Component", back_populates="inventories")


class SupplierPerformance(Base):
    __tablename__ = "supplier_performance"
    id = Column(Integer, primary_key=True, autoincrement=True)
    supplier_id = Column(Integer, ForeignKey("supplier.id"))
    date = Column(Date)
    quality_score = Column(Numeric)
    delivery_score = Column(Numeric)
    risk_score = Column(Numeric)
    ontime_percentage = Column(Numeric)
    created_at = Column(DateTime, server_default=func.now())

    supplier = relationship("Supplier", back_populates="performances")


class ActionTable(Base):
    __tablename__ = "action_table"
    id = Column(Integer, primary_key=True, autoincrement=True)
    part_id = Column(Integer, ForeignKey("part_master.id"))
    action_steps = Column(Text)
    date = Column(Date)
    created_at = Column(DateTime, server_default=func.now())

    part = relationship("PartMaster", back_populates="actions")


class Allocation(Base):
    __tablename__ = "allocation"
    id = Column(Integer, primary_key=True, autoincrement=True)
    date = Column(Date)
    part_id = Column(Integer, ForeignKey("part_master.id"))
    component_id = Column(Integer, ForeignKey("component.id"))
    supplier_id = Column(Integer, ForeignKey("supplier.id"))
    required_qty = Column(Numeric)
    allocated_qty = Column(Numeric)
    shortage_qty = Column(Numeric)
    status = Column(String)
    created_at = Column(DateTime, server_default=func.now())

    part = relationship("PartMaster", back_populates="allocations")
    component = relationship("Component", back_populates="allocations")
    supplier = relationship("Supplier", back_populates="allocations")
