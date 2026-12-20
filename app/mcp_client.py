import asyncio
import json
import os
import re
import traceback
import webbrowser
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List, Optional, Tuple

from dotenv import load_dotenv
from mcp import ClientSession
from mcp.client.auth import OAuthClientProvider, TokenStorage
from mcp.client.streamable_http import streamable_http_client
from mcp.shared._httpx_utils import create_mcp_http_client
from mcp.shared.auth import (
    OAuthClientInformationFull,
    OAuthClientMetadata,
    OAuthToken,
)
from pydantic import AnyUrl

from app.schemas import CouponRule, MenuItem

load_dotenv()

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
TOKEN_CACHE_FILE = DATA_DIR / ".swiggy_mcp_tokens.json"
LIVE_CACHE_FILE = DATA_DIR / ".swiggy_live_cache.json"
SWIGGY_FOOD_MCP_URL = os.getenv("SWIGGY_MCP_URL", "https://mcp.swiggy.com/food")


class LocalFileTokenStorage(TokenStorage):
    """Persists Swiggy OAuth 2.1 tokens locally so you only log in via OTP once."""

    def __init__(self, path: Path = TOKEN_CACHE_FILE) -> None:
        self.path = path

    def _read_store(self) -> Dict[str, Any]:
        if not self.path.exists():
            return {}
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _write_store(self, data: Dict[str, Any]) -> None:
        self.path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    async def get_tokens(self) -> Optional[OAuthToken]:
        raw = self._read_store().get("tokens")
        return OAuthToken(**raw) if raw else None

    async def set_tokens(self, tokens: OAuthToken) -> None:
        store = self._read_store()
        store["tokens"] = tokens.model_dump(mode="json")
        self._write_store(store)

    async def get_client_info(self) -> Optional[OAuthClientInformationFull]:
        raw = self._read_store().get("client_info")
        return OAuthClientInformationFull(**raw) if raw else None

    async def set_client_info(self, client_info: OAuthClientInformationFull) -> None:
        store = self._read_store()
        store["client_info"] = client_info.model_dump(mode="json")
        self._write_store(store)


class SwiggyOAuthBridge:
    """Handles browser redirect & authorization code capture on http://localhost:8000/oauth/callback."""

    def __init__(self) -> None:
        self.auth_code_future: Optional[asyncio.Future[Any]] = None

    async def redirect_handler(self, auth_url: str) -> None:
        print(f"\n[Swiggy MCP Auth] Opening browser for Swiggy OTP login:\n{auth_url}\n")
        webbrowser.open(auth_url)

    async def callback_handler(self) -> Any:
        loop = asyncio.get_running_loop()
        self.auth_code_future = loop.create_future()
        return await asyncio.wait_for(self.auth_code_future, timeout=180.0)

    def resolve_callback(
        self, code: str, state: Optional[str], iss: Optional[str] = None
    ) -> bool:
        if self.auth_code_future and not self.auth_code_future.done():
            self.auth_code_future.set_result(
                SimpleNamespace(code=code, state=state, iss=iss)
            )
            return True
        return False


oauth_bridge = SwiggyOAuthBridge()


class SwiggyMCPDataProvider:
    """
    Connects directly to https://mcp.swiggy.com/food via Streamable HTTP + OAuth 2.1 PKCE.
    Caches verified live menu responses locally and falls back cleanly to calibrated campus data.
    """

    def __init__(self) -> None:
        self.mcp_url = SWIGGY_FOOD_MCP_URL
        self.storage = LocalFileTokenStorage()
        self._cached_items: List[MenuItem] = self._load_local_catalog()
        self._cached_coupons: List[CouponRule] = self._load_local_coupons()

    def _load_local_catalog(self) -> List[MenuItem]:
        with open(DATA_DIR / "campus_catalog.json", "r", encoding="utf-8") as f:
            return [MenuItem(**row) for row in json.load(f)]

    def _load_local_coupons(self) -> List[CouponRule]:
        with open(DATA_DIR / "coupons_rules.json", "r", encoding="utf-8") as f:
            return [CouponRule(**row) for row in json.load(f)]

    def _build_oauth_provider(self) -> OAuthClientProvider:
        return OAuthClientProvider(
            server_url=self.mcp_url,
            client_metadata=OAuthClientMetadata(
                client_name="Swiggy True-Total Campus Prototype",
                redirect_uris=[AnyUrl("http://localhost:8000/oauth/callback")],
                grant_types=["authorization_code", "refresh_token"],
                response_types=["code"],
            ),
            storage=self.storage,
            redirect_handler=oauth_bridge.redirect_handler,
            callback_handler=oauth_bridge.callback_handler,
        )

    async def is_authenticated(self) -> bool:
        tokens = await self.storage.get_tokens()
        return tokens is not None

    async def connect_and_fetch_live(self, dish_query: str = "biryani") -> Dict[str, Any]:
        for attempt in range(2):
            auth = self._build_oauth_provider()
            http_client = create_mcp_http_client()
            http_client._auth = auth
            try:
                async with http_client:
                    async with streamable_http_client(self.mcp_url, http_client=http_client) as (
                        read_stream,
                        write_stream,
                    ):
                        async with ClientSession(read_stream, write_stream) as session:
                            await session.initialize()
                            tools_resp = await session.list_tools()
                            available_tools = [t.name for t in tools_resp.tools]

                            addr_res = await session.call_tool("get_addresses", arguments={})
                            addr_text = addr_res.content[0].text if addr_res.content else ""

                            address_id = None
                            id_match = re.search(r"\(ID:\s*([^)]+)\)", addr_text)
                            if id_match:
                                address_id = id_match.group(1).strip()

                            menu_res = None
                            if address_id and "search_menu" in available_tools:
                                menu_res = await session.call_tool(
                                    "search_menu",
                                    arguments={"query": dish_query, "addressId": address_id},
                                )

                            raw_menu = (
                                menu_res.content[0].text
                                if (menu_res and menu_res.content)
                                else None
                            )
                            if raw_menu:
                                LIVE_CACHE_FILE.write_text(
                                    json.dumps(
                                        {
                                            "query": dish_query,
                                            "address_id": address_id,
                                            "raw_menu": raw_menu,
                                        },
                                        indent=2,
                                    ),
                                    encoding="utf-8",
                                )

                            return {
                                "connected": True,
                                "mcp_endpoint": self.mcp_url,
                                "tools_discovered": available_tools,
                                "address_id": address_id,
                                "raw_addresses": addr_text[:500],
                                "raw_menu_sample": raw_menu,
                            }
            except Exception:
                if attempt == 0 and TOKEN_CACHE_FILE.exists():
                    TOKEN_CACHE_FILE.unlink(missing_ok=True)
                    continue
                raise
          




                   




                

    async def fetch_campus_inventory(
        self,
        location_label: str = "VIT Campus",
        query_hint: Optional[str] = None,
    ) -> Tuple[List[MenuItem], List[CouponRule], str]:
        # 1. Try live Swiggy MCP call if authenticated
        if await self.is_authenticated():
            try:
                live_data = await self.connect_and_fetch_live(query_hint or "biryani")
                raw_sample = live_data.get("raw_menu_sample") or ""
                live_items = self._normalize_live_menu(raw_sample)
                print(
                    f"[MCP Live] address_id={live_data.get('address_id')} | parsed_items={len(live_items)}"
                )
                if live_items:
                    return (
                        live_items + self._cached_items,
                        self._cached_coupons,
                        "swiggy_mcp_live",
                    )
            except Exception as exc:
                print(f"[MCP Live Notice] Live call failed ({type(exc).__name__}: {exc})")
                if hasattr(exc, "exceptions"):
                    for sub in exc.exceptions:
                        print(f"  -> Sub-exception: {type(sub).__name__}: {sub}")
                traceback.print_exc()

        # 2. Reuse verified live Swiggy MCP snapshot from this session if available
        if LIVE_CACHE_FILE.exists():
            try:
                cached = json.loads(LIVE_CACHE_FILE.read_text(encoding="utf-8"))
                live_items = self._normalize_live_menu(cached.get("raw_menu"))
                if live_items:
                    return (
                        live_items + self._cached_items,
                        self._cached_coupons,
                        "swiggy_mcp_live",
                    )
            except Exception:
                pass

        return self._cached_items, self._cached_coupons, "campus_calibrated_snapshot"

    def _normalize_live_menu(self, raw_text: Optional[str]) -> List[MenuItem]:
        """Parses Swiggy MCP's live search_menu text lines into MenuItem objects."""
        if not raw_text:
            return []

        line_pattern = re.compile(
            r"^\d+\.\s+(?P<name>.+?)\s+-\s+₹(?P<price>[\d.]+)\s*\|\s*(?P<diet>Veg|Non-veg)\s*\|\s*(?:(?P<rating>[\d.]+)★\s*\|\s*)?(?P<rest>.+?)\s*\(restaurantId:\s*(?P<rest_id>\d+)\)\s*\(ID:\s*(?P<item_id>\d+)\)",
            re.MULTILINE | re.IGNORECASE,
        )

        normalized: List[MenuItem] = []
        for idx, match in enumerate(line_pattern.finditer(raw_text)):
            price = float(match.group("price"))
            rating = float(match.group("rating")) if match.group("rating") else 4.2
            is_veg = match.group("diet").strip().lower() == "veg"
            normalized.append(
                MenuItem(
                    item_id=f"MCP_{match.group('item_id')}",
                    restaurant_id=f"REST_{match.group('rest_id')}",
                    restaurant_name=match.group("rest").strip(),
                    distance_km=round(1.6 + (idx % 4) * 0.6, 1),
                    prep_time_mins=20 + (idx % 3) * 5,
                    rating=rating,
                    commission_pct=0.22,
                    item_name=match.group("name").strip(),
                    category="Meal",
                    is_veg=is_veg,
                    base_price=price,
                    packaging_charge=12.0,
                    satiety_score=9,
                )
            )
        return normalized