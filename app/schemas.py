from typing import List, Literal, Optional
from pydantic import BaseModel, Field


class MenuItem(BaseModel):
    item_id: str
    restaurant_id: str
    restaurant_name: str
    distance_km: float
    prep_time_mins: int
    rating: float
    commission_pct: float = 0.22
    item_name: str
    category: Literal["Meal", "Combo", "Snack", "Beverage", "Addon"]
    is_veg: bool
    base_price: float
    packaging_charge: float
    satiety_score: int = Field(ge=1, le=10, description="1-10 scale of how filling the meal is")


class CouponRule(BaseModel):
    code: str
    restaurant_id: Optional[str] = None
    description: str
    discount_type: Literal["percent", "flat"]
    discount_value: float
    max_discount_cap: float
    min_order_value: float
    co_funded_merchant_pct: float = 0.60


class FeeBreakdown(BaseModel):
    base_price: float
    packaging_charge: float
    delivery_fee: float
    platform_fee: float
    gst_amount: float
    coupon_code: Optional[str] = None
    coupon_discount: float
    true_total: float
    headroom_inr: float


class SwiggyUnitEconomics(BaseModel):
    commission_revenue: float
    customer_fee_revenue: float
    swiggy_coupon_share: float
    estimated_rider_payout: float
    net_contribution_margin: float
    is_margin_positive: bool


class ComboUnlockSuggestion(BaseModel):
    addon_item_name: str
    addon_price: float
    new_base_subtotal: float
    unlocked_benefit: str
    new_true_total: float
    net_savings_vs_solo: float


class EvaluatedMealOption(BaseModel):
    item: MenuItem
    breakdown: FeeBreakdown
    unit_economics: SwiggyUnitEconomics
    value_score: float
    combo_unlock: Optional[ComboUnlockSuggestion] = None


class BlockedFeeTrap(BaseModel):
    item_id: str
    item_name: str
    restaurant_name: str
    distance_km: float
    base_price: float
    true_total: float
    hidden_markup_inr: float
    over_budget_by_inr: float
    reason: str


class BudgetQueryRequest(BaseModel):
    wallet_cap_inr: float = Field(gt=49, le=1000, description="Exact max UPI payable amount")
    dietary: Literal["all", "veg", "non-veg"] = "all"
    meal_type: Literal["all", "Meal", "Combo", "Snack"] = "all"
    max_distance_km: float = Field(default=4.5, gt=0.5, le=10.0)
    has_swiggy_one_lite: bool = False
    sort_by: Literal["value_score", "lowest_price", "highest_satiety"] = "value_score"


class BudgetDiscoveryResponse(BaseModel):
    wallet_cap_inr: float
    data_source: str
    total_items_scanned: int
    eligible_count: int
    hidden_fee_traps_filtered_out: int
    blocked_traps: List[BlockedFeeTrap]
    recommendations: List[EvaluatedMealOption]