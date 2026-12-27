import json
import os
import secrets
import time
from typing import Literal

from mcp.server.fastmcp import Context, FastMCP
from mcp.server.transport_security import TransportSecuritySettings

import gateway
from commerce import (
    Cart,
    Checkout,
    Diet,
    History,
    Match,
    Menu,
    Order,
    Preview,
    Restrictions,
    Results,
    allergies,
    check_preferences,
    db,
    digest,
    dishes,
    effective_profile,
    food,
    lookup,
    require,
    restaurants,
    safe,
    save,
    status,
    summary,
    user,
)

hosts = ["localhost:*", "127.0.0.1:*", "[::1]:*", "localhost", "127.0.0.1"] + os.getenv(
    "PUBLIC_HOST", ""
).split(",")
hosts += [
    os.environ[v]
    for v in ("VERCEL_URL", "VERCEL_PROJECT_PRODUCTION_URL", "VERCEL_BRANCH_URL")
    if os.getenv(v)
]
mcp = FastMCP(
    "Twiggy",
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=hosts,
        allowed_origins=["http://localhost:*", "http://127.0.0.1:*"]
        + ["https://" + h for h in hosts if h],
    ),
)


def uid(ctx):
    return ctx.request_context.request.state.uid


@mcp.tool()
def search_restaurants(
    ctx: Context,
    query: str = "",
    cuisine: str = "",
    veg: bool = False,
    diet: Diet | None = None,
    max_price: int | None = None,
    min_rating: float = 0,
    max_eta: int | None = None,
    min_spice: int = 0,
    max_spice: int = 5,
    exclude_allergens: list[str] | None = None,
    city: str | None = None,
    quantity: int = 1,
    restaurant_name: str = "",
    light: bool = False,
    dish_only: bool = False,
) -> Results:
    """Open local restaurants with the best matching dish. Price cap covers quantity, rating is restaurant rating, ETA in minutes. Diet filters only narrow your profile."""
    with db() as c:
        row, p, current = user(c, uid(ctx))
        prefs = json.loads(row["preferences"])
        if not current:
            prefs = {"exclude_allergens": prefs.get("exclude_allergens", [])}
        p = effective_profile(p, prefs)
    require(1 <= quantity <= 100, "Invalid quantity.")
    excluded = allergies(exclude_allergens or [])
    if prefs.get("max_eta") is not None:
        max_eta = min(
            max_eta if max_eta is not None else prefs["max_eta"], prefs["max_eta"]
        )
    hits = []
    for r in restaurants.values():
        if (
            not r["is_open"]
            or p.city != r["city"]
            or (city and city.lower() != p.city.lower())
            or r["rating"] < min_rating
            or cuisine.lower() not in r["cuisine"].lower()
            or (restaurant_name and restaurant_name.lower() != r["name"].lower())
        ):
            continue
        choices = []
        for d in menus[r["id"]]:
            if (
                query.lower()
                not in (d["name"] if dish_only else d["name"] + " " + r["name"]).lower()
                or not min_spice <= d["spice_level"] <= max_spice
            ):
                continue
            if veg and d["veg_type"] != "veg":
                continue
            if not safe(d, p.diet, p.allergens) or not safe(
                d, diet or p.diet, excluded
            ):
                continue
            if d["price"] * quantity > min(
                p.budget, max_price if max_price is not None else p.budget
            ):
                continue
            f = food(p, d)
            if max_eta is None or f.eta_minutes <= max_eta:
                choices.append(f)
        if choices:
            best = min(
                choices,
                key=lambda f: (
                    f.spice_level if light else 0,
                    -f.rating,
                    f.eta_minutes,
                    f.price,
                ),
            )
            hits.append(
                Match(
                    **r,
                    best_match=best,
                    min_price=min(f.price for f in choices),
                    eta_minutes=best.eta_minutes,
                )
            )
    return Results(
        restaurants=sorted(
            hits,
            key=lambda m: (
                m.best_match.spice_level if light else 0,
                -m.best_match.rating,
                -m.rating,
                m.eta_minutes,
            ),
        )
    )


menus = {
    k: [d for d in dishes.values() if d["restaurant_id"] == k] for k in restaurants
}


@mcp.tool()
def get_menu(ctx: Context, restaurant_id: str) -> Menu:
    """List profile-compatible dishes, with price and ETA. Check is_open before adding."""
    with db() as c:
        row, p, current = user(c, uid(ctx))
        prefs = json.loads(row["preferences"])
        if not current:
            prefs = {"exclude_allergens": prefs.get("exclude_allergens", [])}
        p = effective_profile(p, prefs)
    r = restaurants.get(restaurant_id)
    require(r and r["city"] == p.city, "Restaurant unavailable in your city.")
    return Menu(
        restaurant_id=restaurant_id,
        name=r["name"],
        is_open=r["is_open"],
        dishes=[
            food(p, d)
            for d in menus[restaurant_id]
            if safe(d, p.diet, p.allergens)
            and d["price"] <= p.budget
            and food(p, d).eta_minutes <= prefs.get("max_eta", 99999)
        ],
    )


@mcp.tool()
def view_cart(ctx: Context) -> Cart:
    """View your cart and revision."""
    with db() as c:
        row, p, cart = user(c, uid(ctx))
        return summary(p, cart, row["revision"], json.loads(row["preferences"]))


@mcp.tool()
def add_to_cart(
    ctx: Context,
    dish_id: str,
    quantity: int = 1,
    mode: Literal["add", "set", "swap"] = "add",
    replace_id: str | None = None,
    revision: int | None = None,
    restrictions: Restrictions | None = None,
) -> Cart:
    """Add servings, set an absolute quantity (0 removes), or swap replace_id for dish_id atomically. Pass revision to reject stale edits."""
    u = uid(ctx)
    with db() as c:
        row, p, cart = user(c, u)
        require(
            revision is None or revision == row["revision"],
            "Cart changed. Review it again.",
        )
        require(
            dish_id in dishes and 0 <= quantity <= 100 and (quantity or mode == "set"),
            "Invalid dish or quantity.",
        )
        if mode == "swap":
            require(replace_id in cart, "Choose an existing item to swap.")
            del cart[replace_id]
        if quantity:
            cart[dish_id] = quantity + (0 if mode == "set" else cart.get(dish_id, 0))
            require(cart[dish_id] <= 100, "Maximum 100 servings.")
        else:
            cart.pop(dish_id, None)
        require(
            len({dishes[i]["restaurant_id"] for i in cart}) <= 1,
            "Use one restaurant per cart. Remove existing items first.",
        )
        prefs = json.loads(row["preferences"])
        if not cart:
            prefs = {"exclude_allergens": prefs.get("exclude_allergens", [])}
        if restrictions and cart:
            prefs = restrictions.merge(prefs)
        result = summary(p, cart, row["revision"] + 1, prefs)
        # A late allergy disclosure may invalidate multiple lines. Always allow
        # removal, but never preview, add, increase or buy an invalid cart.
        if quantity or mode != "set":
            check_preferences(result, prefs)
        save(c, u, cart, prefs)
        return result


def delivery_destination(row, p):
    # Only the isolated evaluation accounts can use a synthetic destination.
    if row["email"] is None:
        return "Evaluation only · " + p.destination()
    error = p.delivery_error()
    require(not error, error)
    return p.destination()


@mcp.tool()
def preview_order(ctx: Context, revision: int | None = None) -> Preview:
    """Review the current cart. Show total and items and wait for explicit approval. Replaces any earlier confirmation."""
    u = uid(ctx)
    with db() as c:
        row, p, cart = user(c, u)
        destination = delivery_destination(row, p)
        require(cart, "Cart is empty.")
        require(
            revision is None or revision == row["revision"],
            "Cart changed. Review it again.",
        )
        s = summary(p, cart, row["revision"], json.loads(row["preferences"]))
        check_preferences(s, json.loads(row["preferences"]))
        key = secrets.token_urlsafe(32)
        exp = time.time() + 300
        c.execute(
            "update users set confirmation=?,expires=?,stage=0 where id=?",
            (digest(key), exp, u),
        )
        return Preview(
            **s.model_dump(),
            confirmation_id=key,
            destination=destination,
            expires_at=exp,
            requires_second_confirmation=s.total > 2000,
        )


@mcp.tool()
def place_order(
    ctx: Context,
    confirmation_id: str,
    payment_method: Literal["COD", "UPI_DEMO", "RAZORPAY_TEST"] = "COD",
) -> Checkout:
    """Simulation only. Use COD by default or UPI_DEMO for simulated UPI. Only after explicit consent. Above ₹2000 the first call requests a second approval. Ask again, then repeat with the returned second_confirmation_id as confirmation_id."""
    require(
        payment_method != "RAZORPAY_TEST" or gateway.configured(),
        "Razorpay test checkout is not configured.",
    )
    u = uid(ctx)
    with db() as c:
        row, p, cart = user(c, u)
        destination = delivery_destination(row, p)
        require(
            row["confirmation"] == digest(confirmation_id)
            and row["expires"] > time.time(),
            "Invalid or expired approval. Request a new preview.",
        )
        s = summary(p, cart, row["revision"], json.loads(row["preferences"]))
        check_preferences(s, json.loads(row["preferences"]))
        if s.total > 2000 and not row["stage"]:
            key = secrets.token_urlsafe(32)
            c.execute(
                "update users set stage=1,confirmation=? where id=?", (digest(key), u)
            )
            return Checkout(total=s.total, second_confirmation_id=key)
        else:
            oid = secrets.token_hex(12)
            c.execute(
                "insert into orders(id,uid,cart,address,created) values(?,?,?,?,?)",
                (oid, u, s.model_dump_json(), destination, time.time()),
            )
            c.execute(
                "insert into simulated_payments(order_id,method) values(?,?)",
                (oid, payment_method),
            )
            save(c, u, {})
            return Checkout(order_id=oid, order=lookup(c, u, oid), total=s.total)


@mcp.tool()
def track_order(ctx: Context, order_id: str) -> Order:
    """Get current order status."""
    with db() as c:
        return lookup(c, uid(ctx), order_id)


@mcp.tool()
def cancel_order(ctx: Context, order_id: str) -> Order:
    """Cancel a placed or accepted order before preparation."""
    with db() as c:
        u = uid(ctx)
        require(
            lookup(c, u, order_id).status in ("PLACED", "ACCEPTED", "AWAITING_PAYMENT"),
            "Cancellation window closed.",
        )
        c.execute("update orders set cancelled=1 where id=? and uid=?", (order_id, u))
        return lookup(c, u, order_id)


@mcp.tool()
def recent_orders(ctx: Context) -> History:
    """Your five most recent orders."""
    with db() as c:
        return History(
            orders=[
                status(x, c)
                for x in c.execute(
                    "select * from orders where uid=? order by created desc limit 5",
                    (uid(ctx),),
                )
            ]
        )
