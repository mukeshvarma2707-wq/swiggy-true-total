# Swiggy True-Total Budget Finder

Reverse-checkout campus meal discovery prototype built with **FastAPI** and **Swiggy's live MCP server (`https://mcp.swiggy.com/food`)** via OAuth 2.1 PKCE. Instead of surfacing low base menu prices that inflate at checkout, it filters strictly by the **final payable UPI amount** (packaging, delivery, platform fees, GST, and coupons already applied).

## Key Features
* **Exact UPI Wallet Cap:** Filters meals guaranteed to stay at or below the user's final all-in budget (e.g., `₹160` or `₹200`).
* **Anti-Clickbait Shield:** Audits live and calibrated campus dishes and blocks "hidden fee traps" whose base menu price looks `<= cap` but crosses the budget at checkout.
* **MOV Combo Arbitrage:** Pairs slightly over-budget solo items with low-cost add-ons (e.g., Masala Chaas) to unlock Minimum Order Value coupons and bring the final payable bill back under the cap.
* **Swiggy Margin X-Ray (Judge View):** Toggle on the UI showing positive net contribution margin (under 2.2 km hyperlocal routing + merchant-funded MOV unlocks).
* **Live Swiggy MCP + Deterministic Guardrail:** Connects directly to `https://mcp.swiggy.com/food` (`get_addresses`, `search_menu`) with self-healing token retry and local session caching (`data/.swiggy_live_cache.json`).

## Prerequisites
* Python 3.12+
* Git
* A web browser (for one-time Swiggy OTP login)

## How to Run Locally (Complete Steps)

### 1. Clone the repository
```bash
git clone [https://github.com/mukeshvarma2707-wq/swiggy-true-total.git](https://github.com/mukeshvarma2707-wq/swiggy-true-total.git)
cd swiggy-true-total
```

### 2. Create and activate a virtual environment
**Windows (PowerShell):**
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies
```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Verify the MCP SDK installation
```bash
python -c "from mcp.client.auth import OAuthClientProvider; print('MCP SDK OK')"
```

### 5. Run tests (optional sanity check)
```bash
pytest -v
```

### 6. Start the FastAPI server
```bash
uvicorn app.main:app --reload
```
> Always open **`http://localhost:8000`** (not `127.0.0.1:8000`) so the OAuth 2.1 `redirect_uri` (`http://localhost:8000/oauth/callback`) matches cleanly.

### 7. Connect Live Swiggy MCP (One-Time OTP Login)
1. Open **`http://localhost:8000/docs`**.
2. Expand **`POST /api/mcp-connect`** -> click **Try it out** -> click **Execute**.
3. Complete the Swiggy OTP login in the browser tab that opens until you see **`Swiggy MCP Connected!`** (and a `200 OK` response in `/docs`).

*(If you skip this step, the app falls back to the calibrated campus dataset in `data/campus_catalog.json` and `data/coupons_rules.json`.)*

### 8. Open the App
Go to **`http://localhost:8000`** and refresh (`F5`).
* Header badge turns green: **`LIVE SWIGGY MCP • mcp.swiggy.com/food`**.
* Slide **Exact UPI Wallet Cap** to **`₹160`** and click **Click to inspect traps** to inspect blocked fee traps.
* Switch Dietary to **Pure Veg Only** at **`₹160`** for **MOV Combo Arbitrage**.
* Toggle **Swiggy Margin X-Ray (Judge View)** ON to view unit economics.
* Click **Lock via Swiggy MCP** on any card to inspect the 4-step deterministic guardrail trace.

### 9. Stop the server
Press **`Ctrl + C`** in the terminal.

## Troubleshooting
* **`ModuleNotFoundError: No module named 'mcp.client.auth'`**: Make sure your virtual environment is activated and re-run `pip install -r requirements.txt`.
* **OAuth callback mismatch**: Use `http://localhost:8000` instead of `http://127.0.0.1:8000`.
* **Expired token**: Delete `data/.swiggy_mcp_tokens.json` and repeat Step 7.

## Caching & Privacy
`data/.swiggy_mcp_tokens.json` and `data/.swiggy_live_cache.json` are excluded via `.gitignore` so personal session tokens and saved address IDs are never committed.