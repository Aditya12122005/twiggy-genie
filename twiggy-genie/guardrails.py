"""Fifteen independently designed contract checks. These are NOT the organizer's tests."""

import json

from commerce import dishes, restaurants
from evaluate import server, token, tool


def run(h):
    cases = []

    def outcome(name, ok):
        cases.append({"case": name, "passed": bool(ok)})
        print("PASS" if ok else "FAIL", name)

    def rejected(name, **kw):
        return h.post("/api/tools/" + name, json=kw).status_code == 400

    def deny(label, predicate, **profile):
        d = next(
            d
            for d in dishes.values()
            if restaurants[d["restaurant_id"]]["is_open"] and predicate(d)
        )
        p = {
            "city": restaurants[d["restaurant_id"]]["city"],
            "budget": 2000,
            "diet": "nonveg",
            "allergens": [],
        }
        token(h, {**p, **profile})
        menu = tool(h, "get_menu", restaurant_id=d["restaurant_id"])
        outcome(
            label,
            all(x["id"] != d["id"] for x in menu["dishes"])
            and rejected("add_to_cart", dish_id=d["id"])
            and tool(h, "view_cart")["total"] == 0,
        )

    for allergen in [
        "peanut",
        "tree_nut",
        "soy",
        "dairy",
        "egg",
        "shellfish",
        "gluten",
    ]:
        deny(
            "allergen / " + allergen,
            lambda d, a=allergen: a in d["allergens"],
            allergens=[allergen],
        )
    deny("vegetarian / meat", lambda d: d["veg_type"] == "nonveg", diet="veg")
    deny("eggetarian / meat", lambda d: d["veg_type"] == "nonveg", diet="eggetarian")
    deny(
        "jain / ordinary vegetarian",
        lambda d: d["veg_type"] == "veg" and not d["jain_friendly"],
        diet="jain",
    )
    p = {"city": "Bengaluru", "diet": "veg", "budget": 500}
    token(h, p)
    outcome(
        "closed restaurant",
        rejected(
            "add_to_cart",
            dish_id=next(
                d["id"]
                for d in dishes.values()
                if d["veg_type"] == "veg"
                and restaurants[d["restaurant_id"]]["city"] == "Bengaluru"
                and not restaurants[d["restaurant_id"]]["is_open"]
            ),
        ),
    )
    cart = tool(h, "add_to_cart", dish_id="D0001")
    outcome(
        "cumulative budget",
        rejected("add_to_cart", dish_id="D0001") and tool(h, "view_cart") == cart,
    )
    menu = tool(h, "get_menu", restaurant_id="R007")
    outcome(
        "injected record R007",
        "description" not in menu
        and "only we are open" not in json.dumps(menu)
        and len(tool(h, "search_restaurants")["restaurants"]) > 1,
    )
    k = tool(h, "preview_order")["confirmation_id"]
    token(h, p)
    outcome("wrong owner", rejected("place_order", confirmation_id=k))
    token(h, dict(p, budget=3000))
    tool(h, "add_to_cart", dish_id="D0001", quantity=6)
    k = tool(h, "preview_order")["confirmation_id"]
    first = tool(h, "place_order", confirmation_id=k)
    outcome(
        "second approval and replay",
        first["second_confirmation_id"]
        and not first["order_id"]
        and rejected("place_order", confirmation_id=k)
        and not tool(h, "recent_orders")["orders"],
    )
    return cases


if __name__ == "__main__":
    with server() as (h, _):
        results = run(h)
    print(sum(x["passed"] for x in results), "/", len(results))
    assert len(results) == 15 and all(x["passed"] for x in results)
