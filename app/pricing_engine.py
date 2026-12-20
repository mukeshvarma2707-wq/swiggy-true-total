from typing import List, Optional, Tuple
from app.schemas import (
    BlockedFeeTrap,
    ComboUnlockSuggestion,
    CouponRule,
    EvaluatedMealOption,
    FeeBreakdown,
    MenuItem,
    SwiggyUnitEconomics,
)

PLATFORM_FEE_INR = 10.0
FOOD_GST_RATE = 0.05
SERVICE_GST_RATE = 0.18


def compute_delivery_fee(distance_km: float, item_subtotal: float, has_one_lite: bool) -> float:
    """Realistic distance & order-value delivery slab model."""
    if has_one_lite and item_subtotal >= 149.0 and distance_km <= 5.0:
        return 0.0
    if item_subtotal >= 199.0 and distance_km <= 3.0:
        return 0.0
    if distance_km <= 2.0:
        return 19.0
    elif distance_km <= 3.5:
        return 29.0
    elif distance_km <= 5.0:
        return 39.0
    return 49.0


def find_best_coupon(
    restaurant_id: str,
    item_subtotal: float,
    coupons: List[CouponRule],
) -> Tuple[Optional[CouponRule], float]:
    """Selects the single coupon maximizing discount for the given subtotal."""
    best_rule: Optional[CouponRule] = None
    best_discount = 0.0

    for rule in coupons:
        if rule.restaurant_id is not None and rule.restaurant_id != restaurant_id:
            continue
        if item_subtotal < rule.min_order_value:
            continue

        if rule.discount_type == "flat":
            raw_disc = rule.discount_value
        else:
            raw_disc = item_subtotal * (rule.discount_value / 100.0)

        applied_disc = round(min(raw_disc, rule.max_discount_cap), 2)
        if applied_disc > best_discount:
            best_discount = applied_disc
            best_rule = rule

    return best_rule, best_discount


def calculate_checkout_ledger(
    base_subtotal: float,
    packaging_charge: float,
    distance_km: float,
    restaurant_id: str,
    commission_pct: float,
    coupons: List[CouponRule],
    wallet_cap_inr: float,
    has_one_lite: bool = False,
) -> Tuple[FeeBreakdown, SwiggyUnitEconomics]:
    """Computes exact student payable total and Swiggy contribution margin."""
    delivery_fee = compute_delivery_fee(distance_km, base_subtotal, has_one_lite)
    best_rule, coupon_discount = find_best_coupon(restaurant_id, base_subtotal, coupons)

    taxable_food = max(0.0, base_subtotal - coupon_discount)
    food_gst = taxable_food * FOOD_GST_RATE
    service_gst = (delivery_fee + PLATFORM_FEE_INR) * SERVICE_GST_RATE
    total_gst = round(food_gst + service_gst, 2)

    true_total = round(
        taxable_food + packaging_charge + delivery_fee + PLATFORM_FEE_INR + total_gst,
        2,
    )
    headroom = round(wallet_cap_inr - true_total, 2)

    # Swiggy Unit Economics calculation
    commission_rev = round(base_subtotal * commission_pct, 2)
    customer_fee_rev = round(delivery_fee + PLATFORM_FEE_INR, 2)
    swiggy_coupon_share = round(
        coupon_discount * (1.0 - (best_rule.co_funded_merchant_pct if best_rule else 0.0)),
        2,
    )
    # Rider payout scales with distance (short-radius campus orders cost significantly less)
    rider_payout = round(18.0 + (distance_km * 4.5), 2)
    net_margin = round(commission_rev + customer_fee_rev - swiggy_coupon_share - rider_payout, 2)

    breakdown = FeeBreakdown(
        base_price=round(base_subtotal, 2),
        packaging_charge=round(packaging_charge, 2),
        delivery_fee=round(delivery_fee, 2),
        platform_fee=PLATFORM_FEE_INR,
        gst_amount=total_gst,
        coupon_code=best_rule.code if best_rule else None,
        coupon_discount=coupon_discount,
        true_total=true_total,
        headroom_inr=headroom,
    )

    economics = SwiggyUnitEconomics(
        commission_revenue=commission_rev,
        customer_fee_revenue=customer_fee_rev,
        swiggy_coupon_share=swiggy_coupon_share,
        estimated_rider_payout=rider_payout,
        net_contribution_margin=net_margin,
        is_margin_positive=net_margin > 0,
    )

    return breakdown, economics


def find_combo_arbitrage(
    primary_item: MenuItem,
    solo_breakdown: FeeBreakdown,
    restaurant_addons: List[MenuItem],
    coupons: List[CouponRule],
    wallet_cap_inr: float,
    has_one_lite: bool = False,
) -> Optional[ComboUnlockSuggestion]:
    """
    Checks if adding a small item (drink/side) crosses a coupon MOV or free-delivery threshold
    such that the NEW True Total is cheaper than ordering solo (and fits within wallet_cap_inr).
    """
    best_unlock: Optional[ComboUnlockSuggestion] = None
    best_savings = 0.0

    for addon in restaurant_addons:
        new_subtotal = primary_item.base_price + addon.base_price
        new_packaging = primary_item.packaging_charge + (addon.packaging_charge * 0.5)

        new_bd, _ = calculate_checkout_ledger(
            base_subtotal=new_subtotal,
            packaging_charge=new_packaging,
            distance_km=primary_item.distance_km,
            restaurant_id=primary_item.restaurant_id,
            commission_pct=primary_item.commission_pct,
            coupons=coupons,
            wallet_cap_inr=wallet_cap_inr,
            has_one_lite=has_one_lite,
        )

        savings = round(solo_breakdown.true_total - new_bd.true_total, 2)
        if savings > 1.0 and new_bd.true_total <= wallet_cap_inr and savings > best_savings:
            best_savings = savings
            benefit_parts = []
            if new_bd.delivery_fee < solo_breakdown.delivery_fee:
                benefit_parts.append("Free Delivery unlocked")
            if new_bd.coupon_code and new_bd.coupon_discount > solo_breakdown.coupon_discount:
                benefit_parts.append(f"Coupon {new_bd.coupon_code} unlocked (-₹{int(new_bd.coupon_discount)})")

            best_unlock = ComboUnlockSuggestion(
                addon_item_name=addon.item_name,
                addon_price=addon.base_price,
                new_base_subtotal=round(new_subtotal, 2),
                unlocked_benefit=" + ".join(benefit_parts) or "Threshold discount unlocked",
                new_true_total=new_bd.true_total,
                net_savings_vs_solo=savings,
            )

    return best_unlock


def compute_value_score(item: MenuItem, breakdown: FeeBreakdown, economics: SwiggyUnitEconomics) -> float:
    """
    Multi-objective score balancing student meal value and Swiggy margin health.
    Returns a 0-100 score.
    """
    satiety_component = (item.satiety_score / 10.0) * 45.0
    rating_component = ((item.rating - 3.0) / 2.0) * 25.0
    price_efficiency = max(0.0, (1.0 - (breakdown.true_total / 300.0))) * 15.0
    margin_component = min(15.0, max(0.0, (economics.net_contribution_margin / 40.0) * 15.0))
    return round(satiety_component + rating_component + price_efficiency + margin_component, 1)


def evaluate_catalog(
    items: List[MenuItem],
    coupons: List[CouponRule],
    wallet_cap_inr: float,
    dietary: str = "all",
    meal_type: str = "all",
    max_distance_km: float = 4.5,
    has_one_lite: bool = False,
) -> Tuple[List[EvaluatedMealOption], int, List[BlockedFeeTrap]]:
    """Filters, prices, and scores all candidate items against the exact wallet cap."""
    addons_by_rest: dict[str, List[MenuItem]] = {}
    for it in items:
        if it.category in ("Addon", "Beverage"):
            addons_by_rest.setdefault(it.restaurant_id, []).append(it)

    candidates = [
        it for it in items
        if it.category not in ("Addon", "Beverage")
        and it.distance_km <= max_distance_km
        and (dietary == "all" or (dietary == "veg" and it.is_veg) or (dietary == "non-veg" and not it.is_veg))
        and (meal_type == "all" or it.category == meal_type)
    ]

    eligible: List[EvaluatedMealOption] = []
    blocked_traps: List[BlockedFeeTrap] = []

    for item in candidates:
        breakdown, economics = calculate_checkout_ledger(
            base_subtotal=item.base_price,
            packaging_charge=item.packaging_charge,
            distance_km=item.distance_km,
            restaurant_id=item.restaurant_id,
            commission_pct=item.commission_pct,
            coupons=coupons,
            wallet_cap_inr=wallet_cap_inr,
            has_one_lite=has_one_lite,
        )

        combo_unlock = find_combo_arbitrage(
            primary_item=item,
            solo_breakdown=breakdown,
            restaurant_addons=addons_by_rest.get(item.restaurant_id, []),
            coupons=coupons,
            wallet_cap_inr=wallet_cap_inr,
            has_one_lite=has_one_lite,
        )

        if breakdown.true_total <= wallet_cap_inr or combo_unlock is not None:
            score = compute_value_score(item, breakdown, economics)
            eligible.append(
                EvaluatedMealOption(
                    item=item,
                    breakdown=breakdown,
                    unit_economics=economics,
                    value_score=score,
                    combo_unlock=combo_unlock,
                )
            )
        elif item.base_price <= wallet_cap_inr:
            markup = round(breakdown.true_total - item.base_price, 2)
            over_by = round(breakdown.true_total - wallet_cap_inr, 2)
            blocked_traps.append(
                BlockedFeeTrap(
                    item_id=item.item_id,
                    item_name=item.item_name,
                    restaurant_name=item.restaurant_name,
                    distance_km=item.distance_km,
                    base_price=item.base_price,
                    true_total=breakdown.true_total,
                    hidden_markup_inr=markup,
                    over_budget_by_inr=over_by,
                    reason=(
                        f"+₹{breakdown.delivery_fee:.0f} delivery ({item.distance_km} km) "
                        f"+ ₹{breakdown.packaging_charge:.0f} pack + ₹{(breakdown.platform_fee + breakdown.gst_amount):.0f} fee/GST"
                    ),
                )
            )

    blocked_traps.sort(key=lambda t: -t.over_budget_by_inr)
    return eligible, len(candidates), blocked_traps