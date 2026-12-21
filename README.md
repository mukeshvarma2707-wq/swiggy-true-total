# Swiggy True-Total Budget Finder

Reverse-checkout campus meal discovery prototype built with **FastAPI** and **Swiggy's live MCP server (`https://mcp.swiggy.com/food`)** via OAuth 2.1 PKCE. Instead of surfacing low base menu prices that inflate at checkout, it filters strictly by the **final payable UPI amount** (packaging, delivery, platform fees, GST, and coupons already applied).

## Key Features
* **Exact UPI Wallet Cap:** Filters meals guaranteed to stay at or below the user's final all-in budget (e.g., `₹160` or `₹200`).
* **Anti-Clickbait Shield:** Audits live and calibrated campus dishes and blocks "hidden fee traps" whose base menu price looks `<= cap` but crosses the budget at checkout.
* **MOV Combo Arbitrage:** Pairs slightly over-budget solo items with low-cost add-ons (e.g., Masala Chaas) to unlock Minimum Order Value coupons and bring the final payable bill back under the cap.
* **Swiggy Margin X-Ray (Judge View):** Toggle on the UI showing positive net contribution margin (`< 2.2 km` hyperlocal routing + merchant-funded MOV unlocks).
* **Live Swiggy MCP + Deterministic Guardrail:** Connects directly to `https://mcp.swiggy.com/food` (`get_addresses`, `search_menu`) with self-healing token retry and local session caching (`data/.swiggy_live_cache.json`).

## Tech Stack
* **Backend:** Python 3.12, FastAPI, Uvicorn, Pydantic, MCP Python SDK (`streamable_http_client` + OAuth 2.1 PKCE)
* **Frontend:** HTML/CSS/JS served by FastAPI (`frontend/`)

## Local Setup & Run

1. **Clone the repository and enter the folder:**
   ```powershell
   git clone [https://github.com/mukeshvarma2707-wq/swiggy-true-total.git](https://github.com/mukeshvarma2707-wq/swiggy-true-total.git)
   cd swiggy-true-total