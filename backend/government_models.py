"""
New tables for the Government Portal (School Allocation is stored in the
existing organization_school_assignment table, so it needs nothing new).

Imported from main.py *before* Base.metadata.create_all() so these tables
are created automatically - no changes to models.py and no migration needed,
because none of the existing tables are altered.
"""
from datetime import datetime

from sqlalchemy import (
    Column, Integer, String, DateTime, Text, Numeric, ForeignKey, UniqueConstraint,
)

from database import Base


class DistrictBudget(Base):
    """Total budget a district has for one fiscal year (fiscal_year = start year, e.g. 2026 = Apr 2026 - Mar 2027)."""
    __tablename__ = "district_budget"

    district_budget_id = Column(Integer, primary_key=True, index=True)
    unit_id = Column(Integer, ForeignKey("administrative_unit.unit_id", ondelete="CASCADE"), nullable=False)
    fiscal_year = Column(Integer, nullable=False)
    total_amount = Column(Numeric(16, 2), nullable=False, default=0)
    updated_by = Column(Integer, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(DateTime, nullable=True, default=datetime.utcnow)

    __table_args__ = (UniqueConstraint("unit_id", "fiscal_year", name="uq_district_budget_unit_year"),)


class GovernmentSchoolBudget(Base):
    """Budget the government sets for a school (draft until submitted)."""
    __tablename__ = "government_school_budget"

    gov_budget_id = Column(Integer, primary_key=True, index=True)
    school_id = Column(Integer, ForeignKey("school.school_id", ondelete="CASCADE"), nullable=False)
    fiscal_year = Column(Integer, nullable=False)
    allocated_amount = Column(Numeric(14, 2), nullable=False)
    status = Column(String(20), nullable=False, default="draft")  # draft / submitted
    updated_by = Column(Integer, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True)
    updated_at = Column(DateTime, nullable=True, default=datetime.utcnow)

    __table_args__ = (UniqueConstraint("school_id", "fiscal_year", name="uq_gov_school_budget_school_year"),)


class GovernmentDocument(Base):
    """Nutrition guidelines, state rules and other documents uploaded by government admins."""
    __tablename__ = "government_document"

    document_id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    doc_type = Column(String(50), nullable=False)       # Nutrition Guideline / State Rules / Other
    state = Column(String(100), nullable=False, default="All India")
    original_filename = Column(String(255), nullable=False)
    stored_path = Column(Text, nullable=False)
    file_ext = Column(String(10), nullable=False)       # pdf / doc / docx
    file_size_bytes = Column(Integer, nullable=False)
    uploaded_by = Column(Integer, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True)
    uploaded_at = Column(DateTime, nullable=False, default=datetime.utcnow)
