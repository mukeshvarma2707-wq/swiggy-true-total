from app.mcp_client import SwiggyMCPDataProvider
from app.pricing_engine import evaluate_catalog


def test_hidden_fee_traps_and_combo_arbitrage():
    provider = SwiggyMCPDataProvider()
    items = provider._cached_items
    coupons = provider._cached_coupons

    eligible, scanned, traps = evaluate_catalog(
        items=items,
        coupons=coupons,
        wallet_cap_inr=160.0,
        dietary="all",
        meal_type="all",
        max_distance_km=4.5,
        has_one_lite=False,
    )

    assert scanned > 0
    # Items like ₹145 biryani at 4.1 km must be caught as hidden fee traps at ₹160 cap
    assert len(traps) >= 1
    assert all(
        (
            card.combo_unlock.new_true_total
            if card.combo_unlock
            else getattr(card.breakdown, "true_total_inr", getattr(card.breakdown, "final_payable_inr", 0.0))
        ) <= 160.0
        for card in eligible
    )
    # Verify Paneer Tikka Roll (₹139 base) triggers Combo Arbitrage unlock with Masala Chaas (₹20)
    paneer_matches = [m for m in eligible if m.item.item_id == "VIT_103"]
    assert len(paneer_matches) == 1
    assert paneer_matches[0].combo_unlock is not None
    assert paneer_matches[0].combo_unlock.new_true_total <= 160.0
    assert paneer_matches[0].combo_unlock.net_savings_vs_solo > 2.0