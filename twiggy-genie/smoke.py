"""Exercise a deployed, simulated Twiggy service using a fresh eval user."""

import asyncio
import sys

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def smoke(base):
    async with httpx.AsyncClient(
        base_url=base.rstrip("/"), timeout=45, trust_env=False
    ) as http:
        home = (await http.get("/")).raise_for_status()
        assert "/web/assets/" in home.text
        assert (
            (await http.get("/web/plate.webp"))
            .headers["content-type"]
            .startswith("image/")
        )
        assert (await http.post("/mcp")).status_code == 401
        profile = {
            "city": "Bengaluru",
            "diet": "veg",
            "allergens": ["peanut"],
            "budget": 500,
        }
        token = (
            (await http.post("/api/eval/token", json=profile))
            .raise_for_status()
            .json()["token"]
        )
        http.headers["Authorization"] = "Bearer " + token
        async with (
            streamable_http_client(base.rstrip("/") + "/mcp", http_client=http) as (
                r,
                w,
                _,
            ),
            ClientSession(r, w) as session,
        ):
            await session.initialize()
            tools = (await session.list_tools()).tools
            assert len(tools) >= 8 and all(
                t.outputSchema and t.inputSchema for t in tools
            )

            async def call(name, **args):
                res = await session.call_tool(name, args)
                assert not res.isError, name
                return res.structuredContent

            assert (
                await session.call_tool("add_to_cart", {"dish_id": "D0010"})
            ).isError
            assert (
                await session.call_tool("add_to_cart", {"dish_id": "D0002"})
            ).isError
            await call("add_to_cart", dish_id="D0001")
            assert (
                await session.call_tool("add_to_cart", {"dish_id": "D0001"})
            ).isError
            assert (await session.call_tool("place_order", {})).isError
            preview = await call("preview_order")
            assert preview["total"] == 343
            key = preview["confirmation_id"]
            oid = (await call("place_order", confirmation_id=key))["order_id"]
            assert (
                await session.call_tool("place_order", {"confirmation_id": key})
            ).isError
            assert (await call("track_order", order_id=oid))["status"] in (
                "PLACED",
                "ACCEPTED",
            )
            assert (await call("cancel_order", order_id=oid))["status"] == "CANCELLED"
            print(
                f"PASS · {len(tools)} typed MCP tools · auth, cart, guardrails, checkout, replay, tracking and cancellation"
            )


if __name__ == "__main__":
    asyncio.run(smoke(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"))
