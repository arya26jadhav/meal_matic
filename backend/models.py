from datetime import datetime
from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    Text,
    Boolean,
    Numeric,
    ForeignKey,
    Date
)

from database import Base


class User(Base):
    __tablename__ = "users"

    user_id = Column(Integer, primary_key=True, index=True)
    name = Column(String(150), nullable=True)
    email = Column(String(150), unique=True, index=True, nullable=False)
    contact = Column(String(20), nullable=True)
    photo = Column(Text, nullable=True)
    password_hash = Column(Text, nullable=True)
    role = Column(String(50), nullable=True)
    status = Column(String(30), nullable=True)
    created_at = Column(DateTime, nullable=True)
    last_login = Column(DateTime, nullable=True)


class LoginOTP(Base):
    __tablename__ = "login_otps"

    id = Column(Integer, primary_key=True, index=True)

    user_id = Column(
        Integer,
        ForeignKey("users.user_id", ondelete="CASCADE"),
        nullable=False
    )

    otp_hash = Column(Text, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    created_at = Column(DateTime, nullable=True)
    attempts = Column(Integer, default=0)
    is_used = Column(Boolean, default=False)


class School(Base):
    __tablename__ = "school"

    school_id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=True, unique=True)

    school_name = Column(String(200), nullable=False)
    udise_code = Column(String(50), nullable=True)
    school_type = Column(String(100), nullable=True)
    location = Column(Text, nullable=True)
    region = Column(String(100), nullable=True)   # state/region used for regional menu rules
    school_contact = Column(String(20), nullable=True)
    school_email = Column(String(150), nullable=True)
    headmaster_name = Column(String(150), nullable=True)
    headmaster_contact = Column(String(20), nullable=True)
    headmaster_email = Column(String(150), nullable=True)
    unit_id = Column(Integer, nullable=True)
    latitude = Column(Numeric(10, 7), nullable=True)
    longitude = Column(Numeric(10, 7), nullable=True)
    status = Column(String(30), nullable=True)

    enrollment_file_path = Column(Text, nullable=True)
    enrollment_uploaded_at = Column(DateTime, nullable=True)


class Organization(Base):
    __tablename__ = "organization"

    organization_id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=True, unique=True)

    organization_name = Column(String(200), nullable=False)
    organization_type = Column(String(100), nullable=True)
    registration_number = Column(String(100), nullable=True)
    address = Column(Text, nullable=True)
    organization_contact = Column(String(20), nullable=True)
    organization_email = Column(String(150), nullable=True)
    contact_person_name = Column(String(150), nullable=True)
    contact_person_contact = Column(String(20), nullable=True)
    contact_person_email = Column(String(150), nullable=True)
    unit_id = Column(Integer, nullable=True)
    status = Column(String(30), nullable=True)


class Enrollment(Base):
    __tablename__ = "enrollment"

    enrollment_id = Column(Integer, primary_key=True, index=True)
    school_id = Column(Integer, ForeignKey("school.school_id", ondelete="CASCADE"), nullable=False)

    academic_year = Column(String(20), nullable=False)
    class_grade = Column(String(50), nullable=False)
    age_group = Column(String(50), nullable=True)
    boys_count = Column(Integer, default=0)
    girls_count = Column(Integer, default=0)


class Calendar(Base):
    __tablename__ = "calendar"

    calendar_id = Column(Integer, primary_key=True, index=True)
    school_id = Column(Integer, ForeignKey("school.school_id", ondelete="CASCADE"), nullable=False)

    date = Column(Date, nullable=False)
    day_type = Column(String(50), nullable=False)


class Implementation(Base):
    __tablename__ = "implementation"

    implementation_id = Column(Integer, primary_key=True, index=True)
    school_id = Column(Integer, ForeignKey("school.school_id", ondelete="CASCADE"), nullable=False)

class MealPlan(Base):
    __tablename__ = "meal_plan"

    meal_plan_id = Column(Integer, primary_key=True, index=True)

    school_id = Column(
        Integer,
        ForeignKey("school.school_id", ondelete="CASCADE"),
        nullable=False
    )

    assignment_id = Column(Integer, nullable=True)
    start_date = Column(Date, nullable=True)
    end_date = Column(Date, nullable=True)
    total_budget = Column(Numeric(14, 2), nullable=True)
    expected_students = Column(Integer, nullable=True)
    status = Column(String(50), nullable=True)
    inputs_snapshot = Column(Text, nullable=True)


class Delivery(Base):
    __tablename__ = "delivery"

    delivery_id = Column(Integer, primary_key=True, index=True)
    implementation_id = Column(Integer, ForeignKey("implementation.implementation_id", ondelete="CASCADE"), nullable=False)
    planned_date = Column(Date, nullable=True)
    dispatch_date = Column(Date, nullable=True)
    received_date = Column(Date, nullable=True)
    shortage_quantity = Column(Integer, nullable=True)
    delay_days = Column(Integer, nullable=True)
    delivery_status = Column(String(50), nullable=True)


class MealPlanItem(Base):
    __tablename__ = "meal_plan_item"

    meal_plan_item_id = Column(Integer, primary_key=True, index=True)
    meal_plan_id = Column(Integer, ForeignKey("meal_plan.meal_plan_id", ondelete="CASCADE"), nullable=False)
    meal_id = Column(Integer, nullable=True)
    date = Column(Date, nullable=True)
    expected_students = Column(Integer, nullable=True)
    quantity_required = Column(Numeric(14, 3), nullable=True)
    estimated_cost = Column(Numeric(14, 2), nullable=True)


class Verification(Base):
    __tablename__ = "verification"

    verification_id = Column(Integer, primary_key=True, index=True)
    delivery_id = Column(Integer, ForeignKey("delivery.delivery_id", ondelete="CASCADE"), nullable=True)
    meal_plan_item_id = Column(Integer, ForeignKey("meal_plan_item.meal_plan_item_id", ondelete="CASCADE"), nullable=True)
    date = Column(Date, nullable=True)
    photo = Column(Text, nullable=True)
    received_status = Column(String(50), nullable=True)
    served_status = Column(String(50), nullable=True)
    remarks = Column(Text, nullable=True)
    ai_score = Column(Numeric(5, 2), nullable=True)
    ai_status = Column(String(30), nullable=True)
    ai_result = Column(Text, nullable=True)
    photo_hash = Column(String(64), nullable=True)


class Feedback(Base):
    __tablename__ = "feedback"

    feedback_id = Column(Integer, primary_key=True, index=True)
    meal_plan_item_id = Column(Integer, ForeignKey("meal_plan_item.meal_plan_item_id", ondelete="CASCADE"), nullable=False)
    date = Column(Date, nullable=True)
    taste_rating = Column(Numeric(3, 2), nullable=True)
    quality_rating = Column(Numeric(3, 2), nullable=True)
    quantity_rating = Column(Numeric(3, 2), nullable=True)
    issues = Column(Text, nullable=True)


class Attendance(Base):
    __tablename__ = "attendance"

    attendance_id = Column(Integer, primary_key=True, index=True)
    school_id = Column(Integer, ForeignKey("school.school_id", ondelete="CASCADE"), nullable=False)
    date = Column(Date, nullable=False)
    class_grade = Column(String(50), nullable=False)      # length assumed
    present_count = Column(Integer, nullable=False)
    register_photo = Column(Text, nullable=True)
    verification_status = Column(String(30), nullable=True)  # length assumed


class Wastage(Base):
    __tablename__ = "wastage"

    wastage_id = Column(Integer, primary_key=True, index=True)
    implementation_id = Column(Integer, ForeignKey("implementation.implementation_id", ondelete="CASCADE"), nullable=False)
    date = Column(Date, nullable=False)
    prepared_quantity = Column(Numeric(14, 3), nullable=True)   # precision assumed
    served_quantity = Column(Numeric(14, 3), nullable=True)
    leftover_quantity = Column(Numeric(14, 3), nullable=True)
    reason = Column(Text, nullable=True)


class Unit(Base):
    __tablename__ = "unit"

    unit_id = Column(Integer, primary_key=True, index=True)
    unit_name = Column(String(150), nullable=False)
    unit_type = Column(String(50), nullable=True)  # e.g. "DISTRICT", "BLOCK"


class GovernmentAuthority(Base):
    __tablename__ = "government_authority"

    government_id = Column(Integer, primary_key=True, index=True)
    authority_name = Column(String(200), nullable=False)
    department = Column(String(150), nullable=True)
    authority_type = Column(String(100), nullable=True)
    contact = Column(String(20), nullable=True)
    email = Column(String(150), nullable=True)
    status = Column(String(30), nullable=True)


class GovernmentAdminProfile(Base):
    __tablename__ = "government_admin_profile"

    admin_id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=True, unique=True)
    government_id = Column(Integer, ForeignKey("government_authority.government_id", ondelete="CASCADE"), nullable=False)
    unit_id = Column(Integer, ForeignKey("unit.unit_id", ondelete="SET NULL"), nullable=True)
    department = Column(String(150), nullable=True)
    administrative_level = Column(String(50), nullable=True)


from sqlalchemy.orm import relationship


class OrganizationSchoolAssignment(Base):
    __tablename__ = "organization_school_assignment"

    assignment_id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey("organization.organization_id", ondelete="CASCADE"), nullable=False)
    school_id = Column(Integer, ForeignKey("school.school_id", ondelete="CASCADE"), nullable=False)
    operation_start_date = Column(Date, nullable=False)
    operation_end_date = Column(Date, nullable=True)
    service_status = Column(String(30), nullable=False, default="active")

    organization = relationship("Organization", backref="school_assignments")


class OrganizationSchoolPerformance(Base):
    __tablename__ = "organization_school_performance"

    performance_id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey("organization.organization_id", ondelete="CASCADE"), nullable=False)
    school_id = Column(Integer, ForeignKey("school.school_id", ondelete="CASCADE"), nullable=False)
    period_start = Column(Date, nullable=False)
    period_end = Column(Date, nullable=False)
    nutrition_score = Column(Numeric(5, 2), nullable=True)
    quality_score = Column(Numeric(5, 2), nullable=True)
    punctuality_score = Column(Numeric(5, 2), nullable=True)
    wastage_score = Column(Numeric(5, 2), nullable=True)
    overall_score = Column(Numeric(5, 2), nullable=True)

    organization = relationship("Organization", backref="school_performances")



class Supplier(Base):
    __tablename__ = "supplier"

    supplier_id = Column(Integer, primary_key=True, index=True)
    supplier_name = Column(String(150), nullable=False)
    location = Column(Text, nullable=True)
    contact = Column(String(20), nullable=True)
    email = Column(String(150), nullable=True)
    delivery_capacity = Column(Integer, nullable=True)
    delivery_time = Column(Integer, nullable=True)
    reliability_score = Column(Numeric(5, 2), nullable=True)
    status = Column(String(30), nullable=True)







class AdministrativeUnit(Base):
    # Maps to the already-existing, already-seeded "administrative_unit"
    # table (State -> District -> Block hierarchy). School.unit_id has a
    # real FK constraint pointing here at the DB level, even though
    # nothing in the ORM referenced it until now.
    __tablename__ = "administrative_unit"

    unit_id = Column(Integer, primary_key=True, index=True)
    unit_name = Column(String(150), nullable=False)
    unit_type = Column(String(50), nullable=True)  # STATE / DISTRICT / BLOCK
    parent_unit_id = Column(Integer, ForeignKey("administrative_unit.unit_id"), nullable=True)


class SupplyDelivery(Base):
    __tablename__ = "supply_delivery"

    delivery_id = Column(Integer, primary_key=True, index=True)

    implementation_id = Column(
        Integer,
        ForeignKey("implementation.implementation_id"),
        nullable=False
    )

    planned_date = Column(Date, nullable=True)
    dispatch_date = Column(Date, nullable=True)
    received_date = Column(Date, nullable=True)

    shortage_quantity = Column(Integer, nullable=True, default=0)
    delay_days = Column(Integer, nullable=True, default=0)

    delivery_status = Column(String(30), nullable=True)


# ============================================================
# BUDGET DOMAIN
# "Organization Portal - Input Data": Budget Allocation (per
# school, per period) + Budget Rules, tracked via transactions
# so allocated / spent / remaining / utilization% can be derived.
# ============================================================

class SchoolBudget(Base):
    __tablename__ = "school_budget"

    budget_id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey("organization.organization_id", ondelete="CASCADE"), nullable=False)
    school_id = Column(Integer, ForeignKey("school.school_id", ondelete="CASCADE"), nullable=False)

    budget_period_start = Column(Date, nullable=False)
    budget_period_end = Column(Date, nullable=False)
    allocated_amount = Column(Numeric(14, 2), nullable=False)
    budget_type = Column(String(30), nullable=True, default="monthly")  # daily/monthly/period
    status = Column(String(30), nullable=True, default="active")
    created_at = Column(DateTime, nullable=True)

    organization = relationship("Organization", backref="school_budgets")


class BudgetTransaction(Base):
    __tablename__ = "budget_transaction"

    transaction_id = Column(Integer, primary_key=True, index=True)
    budget_id = Column(Integer, ForeignKey("school_budget.budget_id", ondelete="CASCADE"), nullable=False)

    date = Column(Date, nullable=False)
    transaction_type = Column(String(30), nullable=False)  # spend/refund/adjustment
    amount = Column(Numeric(14, 2), nullable=False)
    description = Column(Text, nullable=True)

    budget = relationship("SchoolBudget", backref="transactions")


# ============================================================
# INGREDIENT + INVENTORY DOMAIN
# ============================================================

class Ingredient(Base):
    __tablename__ = "ingredient"

    ingredient_id = Column(Integer, primary_key=True, index=True)
    name = Column("ingredient_name", String(150), nullable=False)
    category = Column(String(100), nullable=True)
    unit = Column(String(20), nullable=False)
    piece_weight_g = Column(Numeric(8, 2), nullable=True)
    is_allowed = Column(Boolean, nullable=False, default=True, server_default="true")
    description = Column(Text, nullable=True)
    status = Column(String(30), nullable=True)


class IngredientNutrition(Base):
    __tablename__ = "ingredient_nutrition"

    nutrition_id = Column(Integer, primary_key=True, index=True)
    ingredient_id = Column(Integer, ForeignKey("ingredient.ingredient_id", ondelete="CASCADE"), nullable=False, unique=True)

    calories = Column(Numeric(10, 2), nullable=True)
    protein = Column(Numeric(10, 2), nullable=True)
    fat = Column(Numeric(10, 2), nullable=True)
    carbohydrates = Column(Numeric(10, 2), nullable=True)
    iron = Column(Numeric(10, 2), nullable=True)
    calcium = Column(Numeric(10, 2), nullable=True)


class Inventory(Base):
    __tablename__ = "inventory"

    inventory_id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey("organization.organization_id", ondelete="CASCADE"), nullable=False)
    ingredient_id = Column(Integer, ForeignKey("ingredient.ingredient_id", ondelete="CASCADE"), nullable=False)

    current_quantity = Column(Numeric(14, 3), nullable=True, default=0)
    reserved_quantity = Column(Numeric(14, 3), nullable=True, default=0)
    reorder_level = Column(Numeric(14, 3), nullable=True)
    expiry_date = Column(Date, nullable=True)
    storage_location = Column(String(150), nullable=True)
    updated_at = Column(DateTime, nullable=True)


class InventoryTransaction(Base):
    __tablename__ = "inventory_transaction"

    transaction_id = Column(Integer, primary_key=True, index=True)
    inventory_id = Column(Integer, ForeignKey("inventory.inventory_id", ondelete="CASCADE"), nullable=False)

    transaction_type = Column(String(30), nullable=False)  # restock/consume/adjustment/wastage
    quantity = Column(Numeric(14, 3), nullable=False)
    date = Column(Date, nullable=False)
    reference_id = Column(Integer, nullable=True)  # e.g. procurement_item_id or meal_plan_item_id


# ============================================================
# PRICE + AVAILABILITY DOMAIN
# ============================================================

class SupplierIngredient(Base):
    __tablename__ = "supplier_ingredient"

    supplier_ingredient_id = Column(Integer, primary_key=True, index=True)
    supplier_id = Column(Integer, ForeignKey("supplier.supplier_id"), nullable=False)
    ingredient_id = Column(Integer, ForeignKey("ingredient.ingredient_id"), nullable=False)
    rate = Column(Numeric(12, 2), nullable=True)
    minimum_order_quantity = Column(Numeric(14, 3), nullable=True)
    available_quantity = Column(Numeric(14, 3), nullable=True)
    delivery_time = Column(Integer, nullable=True)


class IngredientPrice(Base):
    __tablename__ = "ingredient_price"

    price_id = Column(Integer, primary_key=True, index=True)
    supplier_ingredient_id = Column(
        Integer,
        ForeignKey("supplier_ingredient.supplier_ingredient_id"),
        nullable=False,
    )
    price_per_unit = Column(Numeric(12, 2), nullable=False)
    effective_date = Column(Date, nullable=False)
    expiry_date = Column(Date, nullable=True)


class IngredientAvailability(Base):
    __tablename__ = "ingredient_availability"

    availability_id = Column(Integer, primary_key=True, index=True)
    ingredient_id = Column(Integer, ForeignKey("ingredient.ingredient_id"), nullable=False)
    # The supplied PostgreSQL schema has no FK constraint on organization_id.
    organization_id = Column(Integer, nullable=False)
    region = Column(String(150), nullable=True)
    available_quantity = Column(Numeric(14, 3), nullable=True)
    available_from = Column(Date, nullable=True)
    available_until = Column(Date, nullable=True)
    availability_status = Column(String(50), nullable=True)


# ============================================================
# KITCHEN DOMAIN
# ============================================================

class Kitchen(Base):
    __tablename__ = "kitchen"

    kitchen_id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey("organization.organization_id", ondelete="CASCADE"), nullable=False)

    kitchen_name = Column(String(150), nullable=False)
    location = Column(Text, nullable=True)
    status = Column(String(30), nullable=True, default="active")


class KitchenCapacity(Base):
    __tablename__ = "kitchen_capacity"

    capacity_id = Column(Integer, primary_key=True, index=True)
    kitchen_id = Column(Integer, ForeignKey("kitchen.kitchen_id", ondelete="CASCADE"), nullable=False)

    capacity_per_day = Column(Integer, nullable=True)       # meals/day
    storage_capacity = Column(Numeric(14, 3), nullable=True)  # kg
    preparation_time_hours = Column(Numeric(5, 2), nullable=True)
    delivery_capacity_schools = Column(Integer, nullable=True)
    recorded_at = Column(DateTime, nullable=True)


# ============================================================
# MEAL / RECIPE DOMAIN
# ============================================================

class Meal(Base):
    __tablename__ = "meal"

    meal_id = Column(Integer, primary_key=True, index=True)
    meal_name = Column(String(150), nullable=False)
    meal_type = Column(String(50), nullable=True)
    region = Column(String(100), nullable=True)
    season = Column(String(30), nullable=True, default="all")
    preparation_time = Column(Integer, nullable=True)
    estimated_cost = Column(Numeric(12, 2), nullable=True)


class MealIngredient(Base):
    __tablename__ = "meal_ingredient"

    meal_ingredient_id = Column(Integer, primary_key=True, index=True)
    meal_id = Column(Integer, ForeignKey("meal.meal_id", ondelete="CASCADE"), nullable=False)
    ingredient_id = Column(Integer, ForeignKey("ingredient.ingredient_id", ondelete="CASCADE"), nullable=False)
    unit = Column(String(30), nullable=False, default="kg")
    quantity_per_student = Column(Numeric(10, 3), nullable=False)


# ============================================================
# PROCUREMENT DOMAIN
# ============================================================

class ProcurementOrder(Base):
    __tablename__ = "procurement_order"

    order_id = Column(Integer, primary_key=True, index=True)
    organization_id = Column(Integer, ForeignKey("organization.organization_id", ondelete="CASCADE"), nullable=False)
    supplier_id = Column(Integer, ForeignKey("supplier.supplier_id", ondelete="SET NULL"), nullable=True)

    order_date = Column(Date, nullable=False)
    expected_delivery_date = Column(Date, nullable=True)
    status = Column(String(30), nullable=True, default="pending")  # pending/dispatched/received/cancelled

    items = relationship("ProcurementItem", backref="order", cascade="all, delete-orphan",
                         order_by="ProcurementItem.item_id")


class ProcurementItem(Base):
    __tablename__ = "procurement_item"

    item_id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("procurement_order.order_id", ondelete="CASCADE"), nullable=False)
    ingredient_id = Column(Integer, ForeignKey("ingredient.ingredient_id", ondelete="CASCADE"), nullable=False)

    quantity = Column(Numeric(14, 3), nullable=False)
    unit_price = Column(Numeric(12, 2), nullable=True)
    total_price = Column(Numeric(14, 2), nullable=True)

class SchoolOrganizationFeedback(Base):
    __tablename__ = "school_organization_feedback"

    feedback_id = Column(Integer, primary_key=True, index=True)
    school_id = Column(Integer, ForeignKey("school.school_id", ondelete="CASCADE"), nullable=False, index=True)
    organization_id = Column(Integer, ForeignKey("organization.organization_id", ondelete="CASCADE"), nullable=False, index=True)
    overall_rating = Column(Integer, nullable=False)
    service_support_rating = Column(Integer, nullable=False)
    food_delivery_rating = Column(Integer, nullable=False)
    timeliness_rating = Column(Integer, nullable=False)
    comments = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    school = relationship("School")
    organization = relationship("Organization")


# ============================================================
# GOVERNMENT NUTRITION NORMS
# ============================================================

class MealNutritionTarget(Base):
    __tablename__ = "meal_nutrition_target"

    target_id = Column(Integer, primary_key=True, index=True)
    scheme_name = Column(String(80), nullable=False, default="PM POSHAN")
    effective_from = Column(Date, nullable=True)
    effective_to = Column(Date, nullable=True)
    school_stage = Column(String(30), nullable=False)  # bal_vatika_primary / primary / upper_primary
    calories_kcal = Column(Numeric(8, 2), nullable=False)
    protein_g = Column(Numeric(8, 2), nullable=False)
    food_grains_g = Column(Numeric(8, 2), nullable=False, default=0)
    pulses_g = Column(Numeric(8, 2), nullable=False, default=0)
    vegetables_g = Column(Numeric(8, 2), nullable=False, default=0)
    oil_fat_g = Column(Numeric(8, 2), nullable=False, default=0)
    iron_mg = Column(Numeric(8, 2), nullable=True)
    calcium_mg = Column(Numeric(8, 2), nullable=True)
    salt_condiments_note = Column(Text, nullable=False, default="As per need under applicable guidance")
    source_name = Column(String(200), nullable=True)
    source_url = Column(Text, nullable=False, default="")
    verified_at = Column(Date, nullable=True)
    status = Column(String(24), nullable=False, default="official_reference")


class NutritionMicronutrientNorm(Base):
    __tablename__ = "nutrition_micronutrient_norm"

    norm_id = Column(Integer, primary_key=True, index=True)
    scheme_name = Column(String(80), nullable=False, default="ICMR-NIN RDA")
    age_bracket = Column(String(20), nullable=False)  # 4-6, 7-9, 10-12, 13-15
    gender = Column(String(10), nullable=False)       # boys, girls
    iron_rda_mg = Column(Numeric(8, 2), nullable=False)
    calcium_rda_mg = Column(Numeric(8, 2), nullable=False)
    meal_share = Column(Numeric(5, 3), nullable=False, default=0.300)
    iron_meal_mg = Column(Numeric(8, 2), nullable=False)
    calcium_meal_mg = Column(Numeric(8, 2), nullable=False)
    source_name = Column(String(200), nullable=True)
    source_url = Column(Text, nullable=False, default="")
    status = Column(String(24), nullable=False, default="official_reference")


class StateProfile(Base):
    __tablename__ = "state_profile"

    state_id = Column(Integer, primary_key=True, index=True)
    state_code = Column(String(20), nullable=True, unique=True)
    state_name = Column(String(100), nullable=False, unique=True)
    is_union_territory = Column(Boolean, nullable=False, default=False)
    official_menu_source_url = Column(Text, nullable=True)
    source_checked_at = Column(Date, nullable=True)
    menu_approval_status = Column(String(24), nullable=False, default="not_verified")
    notes = Column(Text, nullable=True)


class IngredientRegionSeason(Base):
    __tablename__ = "ingredient_region_season"

    id = Column(Integer, primary_key=True, index=True)
    ingredient_id = Column(Integer, ForeignKey("ingredient.ingredient_id", ondelete="CASCADE"), nullable=False)
    state_id = Column(Integer, ForeignKey("state_profile.state_id", ondelete="CASCADE"), nullable=False)
    season_name = Column(String(20), nullable=False)  # summer, monsoon, winter, all_year
    available_from_month = Column(Integer, nullable=True)
    available_to_month = Column(Integer, nullable=True)
    availability_level = Column(String(20), nullable=False, default="seasonal")  # common, seasonal, limited, unknown, unavailable
    source_url = Column(Text, nullable=True)
    evidence_status = Column(String(24), nullable=False, default="needs_local_validation")


class IngredientDietaryTag(Base):
    __tablename__ = "ingredient_dietary_tag"

    id = Column(Integer, primary_key=True, index=True)
    ingredient_id = Column(Integer, ForeignKey("ingredient.ingredient_id", ondelete="CASCADE"), nullable=False)
    tag_type = Column(String(30), nullable=False)   # allergen, dietary, religious
    tag_value = Column(String(60), nullable=False)  # e.g. peanuts, dairy, eggs, non_vegetarian, pork, beef
    notes = Column(Text, nullable=True)


class SchoolDietaryRestriction(Base):
    __tablename__ = "school_dietary_restriction"

    restriction_id = Column(Integer, primary_key=True, index=True)
    school_id = Column(Integer, ForeignKey("school.school_id", ondelete="CASCADE"), nullable=False)
    restriction_type = Column(String(30), nullable=False)   # allergen, dietary, religious
    restriction_value = Column(String(60), nullable=False)  # e.g. vegetarian_only, peanuts, eggs, dairy, pork, beef
    is_active = Column(Boolean, nullable=False, default=True, server_default="true")


class IngredientSubstitution(Base):
    __tablename__ = "ingredient_substitution"

    substitution_id = Column(Integer, primary_key=True, index=True)
    meal_id = Column(Integer, ForeignKey("meal.meal_id", ondelete="CASCADE"), nullable=True)
    original_ingredient_id = Column(Integer, ForeignKey("ingredient.ingredient_id"), nullable=False)
    substitute_ingredient_id = Column(Integer, ForeignKey("ingredient.ingredient_id"), nullable=False)
    state_id = Column(Integer, ForeignKey("state_profile.state_id"), nullable=True)
    season_name = Column(String(20), nullable=True)
    original_quantity_g = Column(Numeric(10, 3), nullable=False)
    substitute_quantity_g = Column(Numeric(10, 3), nullable=False)
    reason = Column(String(40), nullable=False, default="supply_shortage")
    nutrition_delta_kcal = Column(Numeric(10, 3), nullable=True)
    nutrition_delta_protein_g = Column(Numeric(10, 3), nullable=True)
    allergen_warning = Column(Text, nullable=True)
    requires_approval = Column(Boolean, nullable=False, default=True)
    approval_status = Column(String(24), nullable=False, default="proposed")
    source_url = Column(Text, nullable=True)
