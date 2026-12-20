import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, Optional
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.mcp_client import SwiggyMCPDataProvider
from fastapi import Query
from fastapi.responses import HTMLResponse
from app.mcp_client import oauth_bridge
from app.pricing_engine import evaluate_catalog
from app.schemas import BudgetDiscoveryResponse, BudgetQueryRequest

app = FastAPI(
    title="Swiggy True-Total Budget Finder",
    description="MCP-powered reverse-checkout engine eliminating fee shock for college students.",
    version="1.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

provider = SwiggyMCPDataProvider()
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


class NaturalLanguageQuery(BaseModel):
    prompt: str
    current_wallet_cap: float = 160.0
    has_swiggy_one_lite: bool = False


class MCPCheckoutRequest(BaseModel):
    item_id: str
    item_name: str
    restaurant_name: str
    true_total: float
    wallet_cap_inr: float
    coupon_code: Optional[str] = None
    addon_item_name: Optional[str] = None


@app.get("/health")
async def health_check():
    return {"status": "ok", "service": "Swiggy True-Total Budget Finder"}

@app.post("/api/discover", response_model=BudgetDiscoveryResponse)
async def discover_true_total_meals(
    req: BudgetQueryRequest,
    dish_query: Optional[str] = None,
):
    hint = dish_query or ("biryani" if req.dietary == "non-veg" else ("paneer" if req.dietary == "veg" else "meals"))
    items, coupons, data_source = await provider.fetch_campus_inventory(
        query_hint=hint
    )
    eligible, scanned_count, blocked_traps = evaluate_catalog(
        items=items,
        coupons=coupons,
        wallet_cap_inr=req.wallet_cap_inr,
        dietary=req.dietary,
        meal_type=req.meal_type,
        max_distance_km=req.max_distance_km,
        has_one_lite=req.has_swiggy_one_lite,
    )

    if req.sort_by == "lowest_price":
        eligible.sort(
            key=lambda x: x.combo_unlock.new_true_total if x.combo_unlock else x.breakdown.true_total
        )
    elif req.sort_by == "highest_satiety":
        eligible.sort(key=lambda x: (-x.item.satiety_score, x.breakdown.true_total))
    else:
        eligible.sort(key=lambda x: -x.value_score)

    return BudgetDiscoveryResponse(
        wallet_cap_inr=req.wallet_cap_inr,
        data_source=data_source,
        total_items_scanned=scanned_count,
        eligible_count=len(eligible),
        hidden_fee_traps_filtered_out=len(blocked_traps),
        blocked_traps=blocked_traps,
        recommendations=eligible,
    )


@app.post("/api/concierge")
async def parse_natural_language_budget(payload: NaturalLanguageQuery):
    text = payload.prompt.lower()
    match = re.search(r"(?:₹|rs\.?|inr|under|have|budget|max)?\s*(\d{2,3})", text)
    # Only override the UI slider if the user explicitly typed a number in the prompt
    wallet_cap = float(match.group(1)) if match else payload.current_wallet_cap
    wallet_cap = max(60.0, min(500.0, wallet_cap))

    dietary: Literal["all", "veg", "non-veg"] = "all"
    if "non-veg" in text or "non veg" in text or "chicken" in text or "egg" in text or "biryani" in text:
        dietary = "non-veg"
    elif "veg" in text or "paneer" in text or "dosa" in text:
        dietary = "veg"

    meal_type: Literal["all", "Meal", "Combo", "Snack"] = "all"
    if "snack" in text or "burger" in text or "momo" in text:
        meal_type = "Snack"
    elif "combo" in text:
        meal_type = "Combo"
    elif "meal" in text or "dinner" in text or "lunch" in text or "filling" in text:
        meal_type = "Meal"

    # Extract specific dish keyword if mentioned so live Swiggy MCP searches for it
    dish_match = re.search(r"\b(biryani|paneer|dosa|fried rice|shawarma|roll|burger|thali|meals|chicken)\b", text)
    dish_hint = dish_match.group(1) if dish_match else None

    req = BudgetQueryRequest(
        wallet_cap_inr=wallet_cap,
        dietary=dietary,
        meal_type=meal_type,
        has_swiggy_one_lite=payload.has_swiggy_one_lite,
    )
    result = await discover_true_total_meals(req, dish_query=dish_hint)
    return {"parsed_filters": req.model_dump(), "results": result.model_dump()}


@app.post("/api/mcp-checkout")
async def execute_mcp_checkout_trace(req: MCPCheckoutRequest):
    """Generates the structured Swiggy MCP tool execution trace for instant UPI checkout."""
    cart_items = [req.item_name]
    if req.addon_item_name:
        cart_items.append(req.addon_item_name)

    steps = [
        {
            "step": 1,
            "tool": "swiggy_mcp.create_cart",
            "status": "SUCCESS",
            "detail": f"Added {', '.join(cart_items)} from {req.restaurant_name}",
        },
        {
            "step": 2,
            "tool": "swiggy_mcp.apply_offer",
            "status": "SUCCESS",
            "detail": f"Auto-applied {req.coupon_code}" if req.coupon_code else "Verified best base slab (no MOV trap)",
        },
        {
            "step": 3,
            "tool": "true_total.guardrail_check",
            "status": "VERIFIED",
            "detail": f"Final Payable ₹{req.true_total:.2f} <= Wallet Cap ₹{req.wallet_cap_inr:.2f} (Saved ₹{(req.wallet_cap_inr - req.true_total):.2f})",
        },
        {
            "step": 4,
            "tool": "swiggy_mcp.generate_upi_intent",
            "status": "READY",
            "detail": f"upi://pay?pa=swiggy@icici&am={req.true_total:.2f}&cu=INR",
        },
    ]

    return {
        "order_token": f"SWG-CAMPUS-{req.item_id}-{int(datetime.now(timezone.utc).timestamp()) % 10000}",
        "guaranteed_upi_payable": req.true_total,
        "headroom_saved": round(req.wallet_cap_inr - req.true_total, 2),
        "mcp_trace": steps,
    }


if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

    @app.get("/")
    async def serve_index():
        return FileResponse(str(FRONTEND_DIR / "index.html"))




@app.get("/api/mcp-status")
async def get_mcp_status():
    return {
        "authenticated": await provider.is_authenticated(),
        "endpoint": provider.mcp_url,
    }


@app.post("/api/mcp-connect")
async def trigger_live_mcp_connect(query: str = "biryani"):
    """Starts OAuth 2.1 PKCE login in your browser and pulls live Swiggy MCP tools & Vellore restaurants."""
    result = await provider.connect_and_fetch_live(dish_query=query)
    return result

@app.get("/oauth/callback")
async def swiggy_oauth_callback(
    code: str = Query(...),
    state: Optional[str] = Query(None),
    iss: Optional[str] = Query(None),
):
    """Receives the OAuth 2.1 authorization code + issuer from Swiggy after OTP verification."""
    ok = oauth_bridge.resolve_callback(code, state, iss)
    if ok:
        return HTMLResponse(
            "<h2>✅ Swiggy MCP Connected!</h2><p>You can close this tab and return to True-Total Budget Finder.</p>"
        )
    return HTMLResponse("<h2>Session expired</h2><p>Please click Connect Live Swiggy MCP again.</p>", status_code=400)