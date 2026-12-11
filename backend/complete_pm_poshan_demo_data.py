"""
Supplemental, idempotent PM POSHAN demo-data seeder.
 
Run from the backend folder:
    python complete_pm_poshan_demo_data.py
 
IMPORTANT:
- Generates synthetic demonstration records, not verified real-world data.
- Does not intentionally delete or overwrite existing records.
- Uses the existing PostgreSQL schema.
- Does not create users, OTPs, real attendance claims, or government-admin accounts.
- Prices, quantities, nutrition, seasonal availability, and menu guidance
  must be validated before operational use.
"""
 
from datetime import date, datetime, timedelta
from decimal import Decimal
 
from sqlalchemy import inspect, text
 
from database import SessionLocal
 
from models import (
    School,
    Organization,
    Enrollment,
    Calendar,
    Implementation,
    MealPlan,
    Delivery,
    MealPlanItem,
    Verification,
    Attendance,
    Wastage,
    Unit,
    GovernmentAuthority,
    OrganizationSchoolAssignment,
    OrganizationSchoolPerformance,
    Supplier,
    SupplierIngredient,
    AdministrativeUnit,
    SchoolBudget,
    Ingredient,
    Inventory,
    InventoryTransaction,
    IngredientPrice,
    IngredientAvailability,
    Kitchen,
    KitchenCapacity,
    Meal,
    ProcurementOrder,
    ProcurementItem,
)
 
 
TODAY = date.today()
YEAR_START = date(TODAY.year, 4, 1)
YEAR_END = date(TODAY.year + 1, 3, 31)
 
DEMO_STATES = [
    ("Maharashtra", "Pune", "Haveli"),
    ("Karnataka", "Bengaluru Urban", "Bengaluru South"),
    ("Tamil Nadu", "Chennai", "Ambattur"),
    ("Gujarat", "Ahmedabad", "Daskroi"),
    ("Odisha", "Khordha", "Bhubaneswar"),
]
 
# Indicative demonstration prices.
# These are not live market prices.
PRICE_PER_KG = {
    "Rice": 42,
    "Wheat": 34,
    "Jowar": 45,
    "Ragi": 48,
    "Toor dal": 125,
    "Moong dal": 115,
    "Chana dal": 85,
    "Soybean": 75,
    "Potato": 28,
    "Carrot": 40,
    "Pumpkin": 30,
    "Spinach": 35,
    "Drumstick leaves": 40,
    "Tomato": 35,
    "Onion": 32,
    "Groundnut oil": 160,
    "Jaggery": 55,
    "Banana": 45,
    "Peas": 65,
    "Cabbage": 28,
}
 
 
def get_or_create(db, model, filters, values):
    """
    Return (object, created).
 
    Existing records matching filters are preserved.
    New records are flushed so their primary keys are available.
    """
    obj = db.query(model).filter_by(**filters).first()
 
    if obj is not None:
        return obj, False
 
    obj = model(**values)
    db.add(obj)
    db.flush()
 
    return obj, True
 
 
def get_ingredient_name(ingredient):
    """Support the Python attribute name used by the existing model."""
 
    return (
        getattr(ingredient, "name", None)
        or getattr(ingredient, "ingredient_name", None)
        or ""
    )
 
 
def get_price_for_ingredient(ingredient):
    """Return a demonstration price for an ingredient."""
 
    ingredient_name = get_ingredient_name(ingredient)
 
    unit = (getattr(ingredient, "unit", None) or "kg").strip().lower()
 
    if unit in ("litre", "liter", "l"):
        if "oil" in ingredient_name.lower():
            return Decimal("160.00")
 
        return Decimal("40.00")
 
    return Decimal(
        str(PRICE_PER_KG.get(ingredient_name, 50))
    ).quantize(Decimal("0.01"))
 
 
def season_for_month(month):
    if month in (3, 4, 5):
        return "summer"
 
    if month in (6, 7, 8, 9):
        return "monsoon"
 
    return "winter"
 
 
def main():
    db = SessionLocal()
 
    counts = {}
 
    try:
        # ---------------------------------------------------------
        # 0. Validate required existing data.
        # ---------------------------------------------------------
 
        schools = (
            db.query(School)
            .order_by(School.school_id)
            .all()
        )
 
        organizations = (
            db.query(Organization)
            .order_by(Organization.organization_id)
            .all()
        )
 
        ingredients = (
            db.query(Ingredient)
            .order_by(Ingredient.ingredient_id)
            .all()
        )
 
        meals = (
            db.query(Meal)
            .order_by(Meal.meal_id)
            .all()
        )
 
        assignments = (
            db.query(OrganizationSchoolAssignment)
            .order_by(OrganizationSchoolAssignment.assignment_id)
            .all()
        )
 
        if not schools:
            raise RuntimeError(
                "No schools found. Seed the school data first."
            )
 
        if not organizations:
            raise RuntimeError(
                "No organizations found. Seed the organization data first."
            )
 
        if not ingredients:
            raise RuntimeError(
                "No ingredients found. Run the ingredient seed script first."
            )
 
        if not meals:
            raise RuntimeError(
                "No meals found. Run the meal seed script first."
            )
 
        # Check that the database contains the columns expected by
        # the actual ingredient-price and supplier-ingredient tables.
        inspector = inspect(db.get_bind())
 
        required_columns = {
            "supplier_ingredient": {
                "supplier_ingredient_id",
                "supplier_id",
                "ingredient_id",
            },
            "ingredient_price": {
                "price_id",
                "supplier_ingredient_id",
                "price_per_unit",
                "effective_date",
                "expiry_date",
            },
            "ingredient_availability": {
                "availability_id",
                "ingredient_id",
                "organization_id",
                "region",
                "available_quantity",
                "available_from",
                "available_until",
                "availability_status",
            },
            "procurement_item": {
                "item_id",
                "order_id",
                "ingredient_id",
                "quantity",
                "unit_price",
                "total_price",
            },
        }
 
        for table_name, expected_columns in required_columns.items():
            actual_columns = {
                column["name"]
                for column in inspector.get_columns(table_name)
            }
 
            missing_columns = expected_columns - actual_columns
 
            if missing_columns:
                raise RuntimeError(
                    f"Table '{table_name}' is missing expected columns: "
                    f"{sorted(missing_columns)}"
                )
 
        # The wastage foreign key references meal_implementation,
        # not implementation, so we need its columns for the lookup.
        meal_impl_columns = {
            column["name"]
            for column in inspector.get_columns("meal_implementation")
        }
 
        def find_meal_impl_column(prefix):
            return next(
                (c for c in sorted(meal_impl_columns) if c.startswith(prefix)),
                None,
            )
 
        # meal_implementation has no school_id. It links to a school
        # through meal_plan_item -> meal_plan.
        MI_ITEM_COL = find_meal_impl_column("meal_plan_item")
        MI_DISPATCHED_COL = find_meal_impl_column("meals_dispatch")
 
        mi_required = {
            "implementation_id",
            "organization_id",
            "preparation_date",
            "meals_planned",
            "meals_prepared",
            "dispatch_date",
            "delivery_date",
            "status",
        }
        mi_missing = mi_required - meal_impl_columns
 
        if MI_ITEM_COL is None or MI_DISPATCHED_COL is None or mi_missing:
            raise RuntimeError(
                "Table 'meal_implementation' is missing expected columns: "
                f"{sorted(mi_missing)} item_col={MI_ITEM_COL} "
                f"dispatched_col={MI_DISPATCHED_COL}"
            )
 
        # Reuse an existing status value if there is one, in case the
        # column has a CHECK constraint.
        existing_status_row = db.execute(
            text("SELECT status FROM meal_implementation LIMIT 1")
        ).first()
        MI_STATUS = (
            existing_status_row[0]
            if existing_status_row and existing_status_row[0]
            else "demo_completed"
        )
 
        # Primary-key attribute name of MealPlanItem (not assumed).
        item_mapper = inspect(MealPlanItem)
        item_pk_column = item_mapper.primary_key[0]
        ITEM_PK_ATTR = item_mapper.get_property_by_column(item_pk_column).key
 
        # ---------------------------------------------------------
        # 1. Administrative units and demonstration authorities.
        # ---------------------------------------------------------
 
        for state, district, block in DEMO_STATES:
 
            get_or_create(
                db,
                Unit,
                {
                    "unit_name": state,
                    "unit_type": "STATE",
                },
                {
                    "unit_name": state,
                    "unit_type": "STATE",
                },
            )
 
            state_unit, _ = get_or_create(
                db,
                AdministrativeUnit,
                {
                    "unit_name": state,
                    "unit_type": "STATE",
                    "parent_unit_id": None,
                },
                {
                    "unit_name": state,
                    "unit_type": "STATE",
                },
            )
 
            district_unit, _ = get_or_create(
                db,
                AdministrativeUnit,
                {
                    "unit_name": district,
                    "unit_type": "DISTRICT",
                    "parent_unit_id": state_unit.unit_id,
                },
                {
                    "unit_name": district,
                    "unit_type": "DISTRICT",
                    "parent_unit_id": state_unit.unit_id,
                },
            )
 
            get_or_create(
                db,
                AdministrativeUnit,
                {
                    "unit_name": block,
                    "unit_type": "BLOCK",
                    "parent_unit_id": district_unit.unit_id,
                },
                {
                    "unit_name": block,
                    "unit_type": "BLOCK",
                    "parent_unit_id": district_unit.unit_id,
                },
            )
 
        counts["administrative_units"] = (
            db.query(AdministrativeUnit).count()
        )
 
        for state, _, _ in DEMO_STATES:
 
            authority_name = f"DEMO PM POSHAN authority - {state}"
 
            get_or_create(
                db,
                GovernmentAuthority,
                {
                    "authority_name": authority_name,
                },
                {
                    "authority_name": authority_name,
                    "department": "Demonstration data only",
                    "authority_type": "State-level demo authority",
                    "contact": None,
                    "email": None,
                    "status": "demo",
                },
            )
 
        counts["government_authorities"] = (
            db.query(GovernmentAuthority).count()
        )
 
        # ---------------------------------------------------------
        # 2. Demonstration kitchens and capacities.
        # ---------------------------------------------------------
 
        for index, organization in enumerate(organizations):
 
            organization_name = (
                getattr(organization, "organization_name", None)
                or "Organization"
            )
 
            kitchen, _ = get_or_create(
                db,
                Kitchen,
                {
                    "organization_id": organization.organization_id,
                },
                {
                    "organization_id": organization.organization_id,
                    "kitchen_name": f"DEMO Kitchen - {organization_name}",
                    "location": getattr(organization, "address", None),
                    "status": "demo_active",
                },
            )
 
            get_or_create(
                db,
                KitchenCapacity,
                {
                    "kitchen_id": kitchen.kitchen_id,
                },
                {
                    "kitchen_id": kitchen.kitchen_id,
                    "capacity_per_day": 500 + (index % 6) * 100,
                    "storage_capacity": Decimal("250.000"),
                    "preparation_time_hours": Decimal("3.00"),
                    "delivery_capacity_schools": 1 + (index % 3),
                    "recorded_at": datetime.now(),
                },
            )
 
        counts["kitchens"] = db.query(Kitchen).count()
        counts["kitchen_capacity"] = db.query(KitchenCapacity).count()
 
        # ---------------------------------------------------------
        # 3. Suppliers, supplier-ingredient links, prices,
        #    availability, and inventory.
        # ---------------------------------------------------------
 
        suppliers = []
 
        for index, (state, district, block) in enumerate(
            DEMO_STATES,
            start=1,
        ):
 
            supplier_name = f"DEMO Local Food Supplier {index:02d}"
 
            supplier, _ = get_or_create(
                db,
                Supplier,
                {
                    "supplier_name": supplier_name,
                },
                {
                    "supplier_name": supplier_name,
                    "location": f"{block}, {district}, {state}, India",
                    "contact": None,
                    "email": None,
                    "delivery_capacity": 1000 + index * 100,
                    "delivery_time": 2 + index % 3,
                    "reliability_score": Decimal(str(80 + index)),
                    "status": "demo",
                },
            )
 
            suppliers.append(supplier)
 
        counts["suppliers"] = db.query(Supplier).count()
 
        supplier_ingredient_links_created = 0
        ingredient_prices_created = 0
        ingredient_availability_created = 0
        inventory_created = 0
        inventory_transactions_created = 0
 
        for organization_index, organization in enumerate(organizations):
 
            supplier = suppliers[organization_index % len(suppliers)]
 
            for ingredient in ingredients:
 
                price = get_price_for_ingredient(ingredient)
 
                # The actual schema links supplier and ingredient
                # through supplier_ingredient.
                supplier_ingredient, link_created = get_or_create(
                    db,
                    SupplierIngredient,
                    {
                        "supplier_id": supplier.supplier_id,
                        "ingredient_id": ingredient.ingredient_id,
                    },
                    {
                        "supplier_id": supplier.supplier_id,
                        "ingredient_id": ingredient.ingredient_id,
                        "rate": price,
                        "minimum_order_quantity": Decimal("1.000"),
                        "available_quantity": Decimal("500.000"),
                        "delivery_time": (
                            getattr(supplier, "delivery_time", None) or 2
                        ),
                    },
                )
 
                if link_created:
                    supplier_ingredient_links_created += 1
 
                # ingredient_price has supplier_ingredient_id,
                # not organization_id / ingredient_id / supplier_id.
                _, price_created = get_or_create(
                    db,
                    IngredientPrice,
                    {
                        "supplier_ingredient_id": (
                            supplier_ingredient.supplier_ingredient_id
                        ),
                        "effective_date": TODAY,
                    },
                    {
                        "supplier_ingredient_id": (
                            supplier_ingredient.supplier_ingredient_id
                        ),
                        "price_per_unit": price,
                        "effective_date": TODAY,
                        "expiry_date": None,
                    },
                )
 
                if price_created:
                    ingredient_prices_created += 1
 
                # Ingredient availability is organization-specific.
                organization_region = (
                    getattr(organization, "region", None)
                    or getattr(organization, "state", None)
                )
 
                _, availability_created = get_or_create(
                    db,
                    IngredientAvailability,
                    {
                        "organization_id": organization.organization_id,
                        "ingredient_id": ingredient.ingredient_id,
                        "available_from": YEAR_START,
                        "available_until": YEAR_END,
                    },
                    {
                        "organization_id": organization.organization_id,
                        "ingredient_id": ingredient.ingredient_id,
                        "region": organization_region,
                        "available_quantity": Decimal("500.000"),
                        "available_from": YEAR_START,
                        "available_until": YEAR_END,
                        "availability_status": "available",
                    },
                )
 
                if availability_created:
                    ingredient_availability_created += 1
 
                # Preserve existing inventory quantities.
                inventory, inventory_was_created = get_or_create(
                    db,
                    Inventory,
                    {
                        "organization_id": organization.organization_id,
                        "ingredient_id": ingredient.ingredient_id,
                    },
                    {
                        "organization_id": organization.organization_id,
                        "ingredient_id": ingredient.ingredient_id,
                        "current_quantity": Decimal("100.000"),
                        "reserved_quantity": Decimal("0.000"),
                        "reorder_level": Decimal("20.000"),
                        "expiry_date": TODAY + timedelta(days=120),
                        "storage_location": "DEMO dry/cold storage",
                        "updated_at": datetime.now(),
                    },
                )
 
                if inventory_was_created:
                    inventory_created += 1
 
                    db.add(
                        InventoryTransaction(
                            inventory_id=inventory.inventory_id,
                            transaction_type="restock",
                            quantity=Decimal("100.000"),
                            date=TODAY,
                            reference_id=None,
                        )
                    )
 
                    inventory_transactions_created += 1
 
        counts["supplier_ingredient_links_created"] = (
            supplier_ingredient_links_created
        )
        counts["ingredient_prices_created"] = ingredient_prices_created
        counts["ingredient_availability_created"] = (
            ingredient_availability_created
        )
        counts["inventory_created"] = inventory_created
        counts["inventory_transactions_created"] = (
            inventory_transactions_created
        )
 
        counts["supplier_ingredient_total"] = (
            db.query(SupplierIngredient).count()
        )
        counts["ingredient_prices_total"] = db.query(IngredientPrice).count()
        counts["ingredient_availability_total"] = (
            db.query(IngredientAvailability).count()
        )
        counts["inventory_total"] = db.query(Inventory).count()
        counts["inventory_transactions_total"] = (
            db.query(InventoryTransaction).count()
        )
 
        # ---------------------------------------------------------
        # 4. School budgets and procurement orders.
        # ---------------------------------------------------------
 
        budgets_created = 0
 
        for school in schools:
 
            assignment = next(
                (
                    item
                    for item in assignments
                    if item.school_id == school.school_id
                ),
                None,
            )
 
            if assignment is None:
                continue
 
            _, budget_created = get_or_create(
                db,
                SchoolBudget,
                {
                    "organization_id": assignment.organization_id,
                    "school_id": school.school_id,
                    "budget_period_start": YEAR_START,
                    "budget_period_end": YEAR_END,
                },
                {
                    "organization_id": assignment.organization_id,
                    "school_id": school.school_id,
                    "budget_period_start": YEAR_START,
                    "budget_period_end": YEAR_END,
                    "allocated_amount": Decimal("150000.00"),
                    "budget_type": "annual_demo",
                    "status": "demo_active",
                    "created_at": datetime.now(),
                },
            )
 
            if budget_created:
                budgets_created += 1
 
        counts["school_budgets_created"] = budgets_created
        counts["school_budgets_total"] = db.query(SchoolBudget).count()
 
        procurement_orders_created = 0
        procurement_items_created = 0
 
        for organization_index, organization in enumerate(organizations):
 
            supplier = suppliers[organization_index % len(suppliers)]
 
            order, order_created = get_or_create(
                db,
                ProcurementOrder,
                {
                    "organization_id": organization.organization_id,
                    "order_date": TODAY,
                },
                {
                    "organization_id": organization.organization_id,
                    "supplier_id": supplier.supplier_id,
                    "order_date": TODAY,
                    "expected_delivery_date": TODAY + timedelta(days=3),
                    "status": "demo_received",
                },
            )
 
            if order_created:
                procurement_orders_created += 1
 
                for ingredient in ingredients[:5]:
 
                    unit_price = get_price_for_ingredient(ingredient)
 
                    quantity = Decimal("25.000")
                    total_price = quantity * unit_price
 
                    db.add(
                        ProcurementItem(
                            order_id=order.order_id,
                            ingredient_id=ingredient.ingredient_id,
                            quantity=quantity,
                            unit_price=unit_price,
                            total_price=total_price,
                        )
                    )
 
                    procurement_items_created += 1
 
        counts["procurement_orders_created"] = procurement_orders_created
        counts["procurement_items_created"] = procurement_items_created
        counts["procurement_orders_total"] = db.query(ProcurementOrder).count()
        counts["procurement_items_total"] = db.query(ProcurementItem).count()
 
        # ---------------------------------------------------------
        # 5. Calendar, meal plans, delivery, attendance, and wastage.
        # ---------------------------------------------------------
 
        meal_by_region = {}
 
        for meal in meals:
            meal_region = (
                getattr(meal, "region", None) or ""
            ).strip().lower()
 
            meal_by_region.setdefault(meal_region, []).append(meal)
 
        calendar_created = 0
        meal_plans_created = 0
        meal_plan_items_created = 0
        deliveries_created = 0
        verifications_created = 0
        attendance_created = 0
        wastage_created = 0
        wastage_skipped = 0
        meal_implementations_created = 0
 
        schools_skipped_no_assignment = 0
 
        for school in schools:
 
            # meal_plan.assignment_id is NOT NULL, so a school with no
            # organization assignment cannot get a meal plan, delivery,
            # or wastage record. Skip it instead of inventing an assignment.
            if not any(
                item.school_id == school.school_id for item in assignments
            ):
                schools_skipped_no_assignment += 1
                print(
                    f"Skipping school {school.school_id}: "
                    f"no organization_school_assignment row."
                )
                continue
 
            enrollment_rows = (
                db.query(Enrollment)
                .filter_by(school_id=school.school_id)
                .all()
            )
 
            student_total = sum(
                (row.boys_count or 0) + (row.girls_count or 0)
                for row in enrollment_rows
            )
 
            student_total = max(student_total, 40)
 
            school_location = (
                getattr(school, "location", "") or ""
            ).lower()
 
            school_region = (
                getattr(school, "region", "") or ""
            ).lower()
 
            state_match = next(
                (
                    state
                    for state, _, _ in DEMO_STATES
                    if state.lower() in school_location
                    or state.lower() == school_region
                ),
                None,
            )
 
            candidate_meals = (
                meal_by_region.get((state_match or "").lower(), [])
                or [
                    meal
                    for meal in meals
                    if (
                        getattr(meal, "region", "") or ""
                    ).lower() in ("all", "india", "")
                ]
                or meals
            )
 
            target_season = season_for_month(TODAY.month)
 
            target_meal = next(
                (
                    meal
                    for meal in candidate_meals
                    if (
                        getattr(meal, "season", None) or "all"
                    ).lower() in ("all", target_season)
                ),
                candidate_meals[0],
            )
 
            # Current-month weekdays are synthetic demo working days.
            for day_number in range(1, TODAY.day + 1):
 
                current_day = date(TODAY.year, TODAY.month, day_number)
 
                if current_day.weekday() >= 5:
                    continue
 
                _, created = get_or_create(
                    db,
                    Calendar,
                    {
                        "school_id": school.school_id,
                        "date": current_day,
                    },
                    {
                        "school_id": school.school_id,
                        "date": current_day,
                        "day_type": "demo_working_day",
                    },
                )
 
                if created:
                    calendar_created += 1
 
            assignment = next(
                (
                    item
                    for item in assignments
                    if item.school_id == school.school_id
                ),
                None,
            )
 
            estimated_cost_per_student = Decimal(
                str(getattr(target_meal, "estimated_cost", None) or 8)
            )
 
            total_cost = (
                estimated_cost_per_student * Decimal(student_total)
            ).quantize(Decimal("0.01"))
 
            plan, plan_created = get_or_create(
                db,
                MealPlan,
                {
                    "school_id": school.school_id,
                    "start_date": TODAY,
                    "end_date": TODAY,
                },
                {
                    "school_id": school.school_id,
                    "assignment_id": (
                        assignment.assignment_id if assignment else None
                    ),
                    "start_date": TODAY,
                    "end_date": TODAY,
                    "total_budget": total_cost,
                    "expected_students": student_total,
                    "status": "demo_planned",
                },
            )
 
            if plan_created:
                meal_plans_created += 1
 
                db.add(
                    MealPlanItem(
                        meal_plan_id=plan.meal_plan_id,
                        meal_id=target_meal.meal_id,
                        date=TODAY,
                        expected_students=student_total,
                        quantity_required=Decimal(str(student_total)),
                        estimated_cost=total_cost,
                    )
                )
 
                meal_plan_items_created += 1
 
            implementation, _ = get_or_create(
                db,
                Implementation,
                {
                    "school_id": school.school_id,
                },
                {
                    "school_id": school.school_id,
                },
            )
 
            delivery, delivery_created_flag = get_or_create(
                db,
                Delivery,
                {
                    "implementation_id": implementation.implementation_id,
                    "planned_date": TODAY,
                },
                {
                    "implementation_id": implementation.implementation_id,
                    "planned_date": TODAY,
                    "dispatch_date": TODAY,
                    "received_date": TODAY,
                    "shortage_quantity": 0,
                    "delay_days": 0,
                    "delivery_status": "demo_received",
                },
            )
 
            if delivery_created_flag:
                deliveries_created += 1
 
            _, verification_created = get_or_create(
                db,
                Verification,
                {
                    "delivery_id": delivery.delivery_id,
                },
                {
                    "delivery_id": delivery.delivery_id,
                    "date": TODAY,
                    "photo": None,
                    "received_status": "demo_verified",
                    "served_status": "demo_served",
                    "remarks": (
                        "Synthetic demo verification; "
                        "no real photo evidence."
                    ),
                },
            )
 
            if verification_created:
                verifications_created += 1
 
            # Attendance is synthetic and is added only when no
            # matching school/date/grade record exists.
            for enrollment in enrollment_rows:
 
                grade = str(enrollment.class_grade)
 
                enrolled_count = (
                    (enrollment.boys_count or 0)
                    + (enrollment.girls_count or 0)
                )
 
                existing_attendance = (
                    db.query(Attendance)
                    .filter_by(
                        school_id=school.school_id,
                        date=TODAY,
                        class_grade=grade,
                    )
                    .first()
                )
 
                if existing_attendance is not None:
                    continue
 
                present_count = max(
                    0,
                    min(enrolled_count, int(enrolled_count * 0.90)),
                )
 
                db.add(
                    Attendance(
                        school_id=school.school_id,
                        date=TODAY,
                        class_grade=grade,
                        present_count=present_count,
                        register_photo=None,
                        verification_status="synthetic_demo",
                    )
                )
 
                attendance_created += 1
 
            # -----------------------------------------------------
            # Wastage.
            #
            # The wastage foreign key references meal_implementation,
            # not implementation, so look up a real row there instead
            # of using the ID from the implementation table.
            # -----------------------------------------------------
            meal_implementation_id = None
 
            plan_item = (
                db.query(MealPlanItem)
                .filter_by(meal_plan_id=plan.meal_plan_id)
                .order_by(MealPlanItem.date)
                .first()
            )
 
            if plan_item is not None:
                plan_item_id = getattr(plan_item, ITEM_PK_ATTR)
 
                row = db.execute(
                    text(
                        f"""
                        SELECT implementation_id
                        FROM meal_implementation
                        WHERE {MI_ITEM_COL} = :item_id
                        ORDER BY implementation_id
                        LIMIT 1
                        """
                    ),
                    {"item_id": plan_item_id},
                ).first()
 
                if row:
                    meal_implementation_id = row[0]
                else:
                    impl_org_id = (
                        assignment.organization_id
                        if assignment
                        else organizations[0].organization_id
                    )
 
                    inserted = db.execute(
                        text(
                            f"""
                            INSERT INTO meal_implementation (
                                organization_id,
                                {MI_ITEM_COL},
                                preparation_date,
                                meals_planned,
                                meals_prepared,
                                {MI_DISPATCHED_COL},
                                dispatch_date,
                                delivery_date,
                                status
                            )
                            VALUES (
                                :org_id,
                                :item_id,
                                :today,
                                :planned,
                                :prepared,
                                :dispatched,
                                :today,
                                :today,
                                :status
                            )
                            RETURNING implementation_id
                            """
                        ),
                        {
                            "org_id": impl_org_id,
                            "item_id": plan_item_id,
                            "today": TODAY,
                            "planned": student_total,
                            "prepared": student_total,
                            "dispatched": student_total,
                            "status": MI_STATUS,
                        },
                    ).first()
 
                    meal_implementation_id = inserted[0]
                    meal_implementations_created += 1
 
            if meal_implementation_id is not None:
                _, wastage_created_flag = get_or_create(
                    db,
                    Wastage,
                    {
                        "implementation_id": meal_implementation_id,
                        "date": TODAY,
                    },
                    {
                        "implementation_id": meal_implementation_id,
                        "date": TODAY,
                        "prepared_quantity": Decimal(str(student_total)),
                        "served_quantity": Decimal(
                            str(round(student_total * 0.96, 3))
                        ),
                        "leftover_quantity": Decimal(
                            str(round(student_total * 0.04, 3))
                        ),
                        "reason": (
                            "Synthetic demo estimate; "
                            "replace with measured data."
                        ),
                    },
                )
 
                if wastage_created_flag:
                    wastage_created += 1
            else:
                wastage_skipped += 1
                print(
                    f"Skipping wastage for school {school.school_id}: "
                    f"no meal plan item found."
                )
 
        counts["schools_skipped_no_assignment"] = (
            schools_skipped_no_assignment
        )
        counts["calendar_created"] = calendar_created
        counts["meal_plans_created"] = meal_plans_created
        counts["meal_plan_items_created"] = meal_plan_items_created
        counts["deliveries_created"] = deliveries_created
        counts["verifications_created"] = verifications_created
        counts["attendance_created"] = attendance_created
        counts["meal_implementations_created"] = meal_implementations_created
        counts["wastage_created"] = wastage_created
        counts["wastage_skipped_no_meal_implementation"] = wastage_skipped
 
        counts["calendar_total"] = db.query(Calendar).count()
        counts["implementations_total"] = db.query(Implementation).count()
        counts["meal_plans_total"] = db.query(MealPlan).count()
        counts["meal_plan_items_total"] = db.query(MealPlanItem).count()
        counts["deliveries_total"] = db.query(Delivery).count()
        counts["verifications_total"] = db.query(Verification).count()
        counts["attendance_total"] = db.query(Attendance).count()
        counts["wastage_total"] = db.query(Wastage).count()
        counts["performance_total"] = (
            db.query(OrganizationSchoolPerformance).count()
        )
 
        # ---------------------------------------------------------
        # 6. Feedback.
        # ---------------------------------------------------------
 
        # Feedback is intentionally not fabricated as real user
        # feedback. The application's feedback workflow remains
        # responsible for creating feedback records.
 
        # ---------------------------------------------------------
        # 7. Commit and print results.
        # ---------------------------------------------------------
 
        db.commit()
 
        print("\nSupplemental PM POSHAN demo-data seeding completed.")
        print(
            "WARNING: All generated records are synthetic "
            "demonstration data."
        )
        print(
            "Existing records matching the seeder's lookup keys "
            "were preserved."
        )
 
        print("\nRecord counts:")
 
        for key, value in counts.items():
            print(f"{key}: {value}")
 
    except Exception:
        db.rollback()
 
        print(
            "\nSeeding failed. The current transaction was rolled back."
        )
 
        raise
 
    finally:
        db.close()
 
 
if __name__ == "__main__":
    main()
 