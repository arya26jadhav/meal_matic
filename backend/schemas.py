from pydantic import BaseModel, Field
from datetime import date
from decimal import Decimal
from typing import Optional


class SchoolAssignmentCreate(BaseModel):
    school_id: int
    operation_start_date: date
    operation_end_date: Optional[date] = None
    service_status: str = "active"
    # optional: [{"category": "ROTI", "details": "..."}]; empty = full meal service
    services: Optional[list[dict]] = None


class SchoolAssignmentOut(SchoolAssignmentCreate):
    assignment_id: int
    organization_id: int

    class Config:
        from_attributes = True


class SchoolPerformanceCreate(BaseModel):
    school_id: int
    period_start: date
    period_end: date
    nutrition_score: Optional[Decimal] = Field(None, ge=0, le=100)
    quality_score: Optional[Decimal] = Field(None, ge=0, le=100)
    punctuality_score: Optional[Decimal] = Field(None, ge=0, le=100)
    wastage_score: Optional[Decimal] = Field(None, ge=0, le=100)
    overall_score: Optional[Decimal] = Field(None, ge=0, le=100)


class SchoolPerformanceOut(SchoolPerformanceCreate):
    performance_id: int
    organization_id: int

    class Config:
        from_attributes = True


class SupplierCreate(BaseModel):
    supplier_name: str
    location: Optional[str] = None
    contact: Optional[str] = None
    email: Optional[str] = None
    delivery_capacity: Optional[int] = None
    delivery_time: Optional[int] = None
    reliability_score: Optional[Decimal] = Field(
        None, ge=0, le=100
    )
    status: Optional[str] = "active"


class SupplierUpdate(BaseModel):
    supplier_name: Optional[str] = None
    location: Optional[str] = None
    contact: Optional[str] = None
    email: Optional[str] = None
    delivery_capacity: Optional[int] = None
    delivery_time: Optional[int] = None
    reliability_score: Optional[Decimal] = Field(
        None, ge=0, le=100
    )
    status: Optional[str] = None


class SupplierOut(SupplierCreate):
    supplier_id: int

    class Config:
        from_attributes = True


class SupplyDeliveryCreate(BaseModel):
    implementation_id: int
    planned_date: Optional[date] = None
    dispatch_date: Optional[date] = None
    received_date: Optional[date] = None
    shortage_quantity: Optional[int] = 0
    delay_days: Optional[int] = 0
    delivery_status: Optional[str] = "planned"


class SupplyDeliveryUpdate(BaseModel):
    planned_date: Optional[date] = None
    dispatch_date: Optional[date] = None
    received_date: Optional[date] = None
    shortage_quantity: Optional[int] = None
    delay_days: Optional[int] = None
    delivery_status: Optional[str] = None


class SupplyDeliveryOut(SupplyDeliveryCreate):
    delivery_id: int

    class Config:
        from_attributes = True


# ============================================================
# BUDGET
# ============================================================

class SchoolBudgetCreate(BaseModel):
    school_id: int
    budget_period_start: date
    budget_period_end: date
    allocated_amount: Decimal = Field(..., gt=0)
    budget_type: Optional[str] = "monthly"
    status: Optional[str] = "active"


class SchoolBudgetUpdate(BaseModel):
    budget_period_start: Optional[date] = None
    budget_period_end: Optional[date] = None
    allocated_amount: Optional[Decimal] = Field(None, gt=0)
    budget_type: Optional[str] = None
    status: Optional[str] = None


class SchoolBudgetOut(SchoolBudgetCreate):
    budget_id: int
    organization_id: int

    class Config:
        from_attributes = True


class BudgetTransactionCreate(BaseModel):
    date: date
    transaction_type: str  # spend/refund/adjustment
    amount: Decimal
    description: Optional[str] = None


class BudgetTransactionOut(BudgetTransactionCreate):
    transaction_id: int
    budget_id: int

    class Config:
        from_attributes = True


class BudgetSummaryOut(BaseModel):
    budget_id: int
    school_id: int
    allocated_amount: Decimal
    spent_amount: Decimal
    remaining_amount: Decimal
    utilization_percent: Decimal


# ============================================================
# INGREDIENT / NUTRITION / INVENTORY
# ============================================================

class IngredientCreate(BaseModel):
    name: str
    category: Optional[str] = None
    unit: Optional[str] = None
    piece_weight_g: Optional[float] = None
    is_allowed: Optional[bool] = True
    description: Optional[str] = None
    status: Optional[str] = None


class IngredientUpdate(BaseModel):
    name: Optional[str] = None
    category: Optional[str] = None
    unit: Optional[str] = None
    piece_weight_g: Optional[float] = None
    is_allowed: Optional[bool] = None
    description: Optional[str] = None
    status: Optional[str] = None


class IngredientOut(IngredientCreate):
    ingredient_id: int

    class Config:
        from_attributes = True


class IngredientNutritionCreate(BaseModel):
    ingredient_id: int
    calories: Optional[Decimal] = None
    protein: Optional[Decimal] = None
    fat: Optional[Decimal] = None
    carbohydrates: Optional[Decimal] = None
    iron: Optional[Decimal] = None
    calcium: Optional[Decimal] = None


class IngredientNutritionOut(IngredientNutritionCreate):
    nutrition_id: int

    class Config:
        from_attributes = True


class InventoryCreate(BaseModel):
    ingredient_id: int
    current_quantity: Optional[Decimal] = 0
    reserved_quantity: Optional[Decimal] = 0
    reorder_level: Optional[Decimal] = None
    expiry_date: Optional[date] = None
    storage_location: Optional[str] = None


class InventoryUpdate(BaseModel):
    current_quantity: Optional[Decimal] = None
    reserved_quantity: Optional[Decimal] = None
    reorder_level: Optional[Decimal] = None
    expiry_date: Optional[date] = None
    storage_location: Optional[str] = None


class InventoryOut(InventoryCreate):
    inventory_id: int
    organization_id: int

    class Config:
        from_attributes = True


class InventoryTransactionCreate(BaseModel):
    transaction_type: str  # restock/consume/adjustment/wastage
    quantity: Decimal
    date: date
    reference_id: Optional[int] = None


class InventoryTransactionOut(InventoryTransactionCreate):
    transaction_id: int
    inventory_id: int

    class Config:
        from_attributes = True


# ============================================================
# PRICE / AVAILABILITY
# ============================================================

class IngredientPriceCreate(BaseModel):
    ingredient_id: int
    supplier_id: Optional[int] = None
    supplier_ingredient_id: Optional[int] = None
    price_per_unit: Decimal = Field(..., gt=0)
    effective_date: date
    expiry_date: Optional[date] = None


class IngredientPriceUpdate(BaseModel):
    price_per_unit: Optional[Decimal] = Field(default=None, gt=0)
    effective_date: Optional[date] = None
    expiry_date: Optional[date] = None


class IngredientPriceOut(IngredientPriceCreate):
    price_id: int
    organization_id: int

    class Config:
        from_attributes = True


class IngredientAvailabilityCreate(BaseModel):
    ingredient_id: int
    supplier_id: Optional[int] = None
    region: Optional[str] = None
    is_available: Optional[bool] = True
    availability_status: Optional[str] = None
    available_quantity: Optional[Decimal] = 0
    available_from: Optional[date] = None
    available_until: Optional[date] = None


class IngredientAvailabilityUpdate(BaseModel):
    region: Optional[str] = None
    is_available: Optional[bool] = None
    availability_status: Optional[str] = None
    available_quantity: Optional[Decimal] = None
    available_from: Optional[date] = None
    available_until: Optional[date] = None


class IngredientAvailabilityOut(IngredientAvailabilityCreate):
    availability_id: int
    organization_id: int

    class Config:
        from_attributes = True


# ============================================================
# KITCHEN
# ============================================================

class KitchenCreate(BaseModel):
    kitchen_name: str
    location: Optional[str] = None
    status: Optional[str] = "active"


class KitchenUpdate(BaseModel):
    kitchen_name: Optional[str] = None
    location: Optional[str] = None
    status: Optional[str] = None


class KitchenOut(KitchenCreate):
    kitchen_id: int
    organization_id: int

    class Config:
        from_attributes = True


class KitchenCapacityCreate(BaseModel):
    capacity_per_day: Optional[int] = None
    storage_capacity: Optional[Decimal] = None
    preparation_time_hours: Optional[Decimal] = None
    delivery_capacity_schools: Optional[int] = None


class KitchenCapacityOut(KitchenCapacityCreate):
    capacity_id: int
    kitchen_id: int

    class Config:
        from_attributes = True


# ============================================================
# MEAL / RECIPE
# ============================================================

class MealCreate(BaseModel):
    meal_name: str
    meal_type: Optional[str] = None
    region: Optional[str] = None
    preparation_time: Optional[int] = None
    estimated_cost: Optional[Decimal] = None


class MealUpdate(BaseModel):
    meal_name: Optional[str] = None
    meal_type: Optional[str] = None
    region: Optional[str] = None
    preparation_time: Optional[int] = None
    estimated_cost: Optional[Decimal] = None


class MealOut(MealCreate):
    meal_id: int
    season: Optional[str] = "all"
    calculated_cost: Optional[Decimal] = None
    nutrition_per_student: Optional[dict] = None

    class Config:
        from_attributes = True


class MealIngredientCreate(BaseModel):
    ingredient_id: int
    quantity_per_student: Decimal = Field(..., gt=0)
    unit: Optional[str] = "kg"


class MealIngredientUpdate(BaseModel):
    ingredient_id: Optional[int] = None
    quantity_per_student: Optional[Decimal] = Field(None, gt=0)
    unit: Optional[str] = None


class MealIngredientOut(MealIngredientCreate):
    meal_ingredient_id: int
    meal_id: int
    ingredient_name: Optional[str] = None
    category: Optional[str] = None
    stock_kg: Optional[float] = None
    purchasable_kg: Optional[float] = None
    in_stock: Optional[bool] = None
    purchasable: Optional[bool] = None
    price_per_unit: Optional[float] = None
    nutrition_per_100g: Optional[dict] = None

    class Config:
        from_attributes = True


# ============================================================
# PROCUREMENT
# ============================================================

class ProcurementItemCreate(BaseModel):
    ingredient_id: int
    quantity: Decimal = Field(..., gt=0)
    unit_price: Optional[Decimal] = None


class ProcurementItemOut(ProcurementItemCreate):
    item_id: int
    order_id: int
    total_price: Optional[Decimal] = None

    class Config:
        from_attributes = True


class ProcurementOrderCreate(BaseModel):
    supplier_id: Optional[int] = None
    order_date: date
    expected_delivery_date: Optional[date] = None
    status: Optional[str] = "pending"
    items: list[ProcurementItemCreate] = Field(default_factory=list)


class ProcurementOrderUpdate(BaseModel):
    expected_delivery_date: Optional[date] = None
    status: Optional[str] = None


class ProcurementOrderOut(BaseModel):
    order_id: int
    organization_id: int
    supplier_id: Optional[int] = None
    order_date: date
    expected_delivery_date: Optional[date] = None
    status: Optional[str] = None
    items: list[ProcurementItemOut] = Field(default_factory=list)

    class Config:
        from_attributes = True