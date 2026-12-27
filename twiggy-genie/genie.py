"""Deterministic planner. Only the explicit approval branch can call place_order."""

import json
import os
import re
import time

from commerce import (
    Restrictions,
    Rule,
    aliases,
    allergies,
    allergy_names,
    db,
    dishes,
    restaurants,
    safe,
    user,
)
from semantic import rank

names = {d["name"].split(" (")[0].lower() for d in dishes.values()}
names.update(
    [
        "paneer",
        "chicken",
        "biryani",
        "dosa",
        "salad",
        "rice",
        "noodles",
        "chaat",
        "prawn",
        "fish",
    ]
)
names.update(["chicken biryani", "fried rice"])
cuisines = {r["cuisine"].lower() for r in restaurants.values()}
numbers = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "ek": 1, "do": 2}


def say(kind, text, **kw):
    return dict(kind=kind, text=text, **kw)


def has(t, w):
    return re.search(r"\b" + re.escape(w) + r"\b", t)


def normalize(t):
    t = (
        t.replace("moongfali", "peanuts")
        .replace("mungfali", "peanuts")
        .replace("peanut-free", "peanut free")
    )
    t = re.sub(r"(?<=\d),(?=\d{3}\b)", "", t)
    t = re.sub(
        r"(?:₹ *)?(\d+) *(?:rupees |rs )?ke (?:andar|neeche|niche)", r"under \1", t
    )
    t = re.sub(r"\b(?:bina|without) ([a-z]+)(?: ke)?", r"without \1", t)
    t = re.sub(
        r"\b(peanuts?|dairy|milk|soy|eggs?|nuts?|gluten) (?:nahi|mat daalna|mat dalna)",
        r"without \1",
        t,
    )
    for word, replacement in {
        "teekhi": "spicy",
        "tikhi": "spicy",
        "teekhe": "spicy",
        "chatpata": "spicy",
        "meetha": "dessert",
        "mithai": "dessert",
        "moongfali": "peanuts",
        "halka": "light",
        "kam spicy": "less spicy",
        "do kar do": "make it two",
        "haan ji": "haan",
        "bilkul": "haan",
        "order kahan hai": "track order",
        "mera usual": "my usual",
        "kuch bhi": "something nice",
    }.items():
        t = re.sub(r"\b" + word + r"\b", replacement, t)
    return t


def preference(t):
    excluded = []
    allergy_statement = re.search(r"\b(?:allerg(?:ic|y|ies)|intoleran(?:t|ce))\b", t)
    for a in allergy_names | aliases.keys() | {"nuts", "nut"}:
        word = a.replace("_", " ")
        if allergy_statement and has(t, word):
            excluded.append(a)
            continue
        if re.search(
            r"\b(?:no|without|avoid|allergic to|allergy to) (?:[a-z]+ ){0,3}"
            + word
            + r"\b|\b"
            + word
            + r"[- ]free\b",
            t,
        ):
            excluded.append(a)
    f = {"exclude_allergens": allergies(excluded)}
    if has(t, "jain"):
        f["diet"] = "jain"
    elif re.search(r"\b(veg|vegetarian)\b", t) and not re.search(r"non[ -]veg", t):
        f["veg"] = True
    if re.search(r"\b(mild|less spicy|not spicy|kam teekha)\b", t):
        f["max_spice"] = 2
    elif re.search(r"\b(spicy|hot|teekha|tikha)\b", t):
        f["min_spice"] = 4
    if has(t, "eggetarian") and not has(t, "jain"):
        f["diet"] = "eggetarian"
    if has(t, "light"):
        f["light"] = True
    money = re.search(
        r"(under|below|up to|within|budget(?: of)?|max) *(?:rs\.?|₹)? *(\d+)(?!\d| *min)",
        t,
    )
    if money:
        f["max_price"] = int(money[2]) - (money[1] in ("under", "below"))
    minutes = re.search(r"(\d+) *min", t)
    if minutes:
        f["max_eta"] = int(minutes[1]) - bool(
            re.search(r"\b(?:under|below) +\d+ *min", t)
        )
    rating = re.search(r"(?:rated? |rating (?:above )?)([1-5](?:\.\d)?)", t)
    if rating:
        f["min_rating"] = float(rating[1])
    return f


def quantity(t):
    m = re.search(
        r"\b(?:make (?:it|that)|for|order|add|get me|send|quantity) +(\d+|one|two|three|four|five|ek|do)\b(?! *min)|^(\d+|one|two|three|four|five|ek|do)\b",
        t,
    )
    if not m:
        return 2 if re.search(r"\bdo (?:dosa|paneer|biryani|plate)", t) else 1
    value = m[1] or m[2]
    return numbers[value] if value in numbers else int(value)


def identify(t):
    return next(
        (n for n in sorted(names, key=lambda n: (-len(n), n)) if has(t, n)), None
    )


async def respond(message, key, call, uid, payment_method="COD"):
    t = " ".join(
        message.lower()
        .strip(" .!?")
        .replace("biryanis", "biryani")
        .replace("tree-nut", "tree nut")
        .split()
    )
    t = normalize(t)
    if t in ("yes", "yes please", "haan", "ha", "confirm"):
        if not key:
            return say(
                "clarify", "Which cart should I preview? Say “show cart” to review it."
            )
        result = await call(
            "place_order", confirmation_id=key, payment_method=payment_method
        )
        if result["second_confirmation_id"]:
            return say(
                "second",
                f"That’s over ₹2,000. Confirm the ₹{result['total']} total a second time with yes?",
                confirmation_id=result["second_confirmation_id"],
            )
        order = result["order"]
        if payment_method == "RAZORPAY_TEST":
            return say(
                "placed",
                f"Order saved for ₹{result['total']}. Open Orders and pay with test UPI to start delivery.",
                order_id=order["order_id"],
            )
        payment = (
            "Demo UPI payment complete. Download your invoice in Orders."
            if payment_method == "UPI_DEMO"
            else "Cash on delivery. Your invoice will appear in Orders at delivery."
        )
        return say(
            "placed",
            f"Order placed for ₹{result['total']}. {payment} I’ll show delivery updates here.",
            order_id=order["order_id"],
        )
    if t in ("no", "stop", "nahi", "never mind"):
        if key:
            from commerce import digest

            with db() as c:
                c.execute(
                    "update users set confirmation=NULL,stage=0 where id=? and confirmation=?",
                    (uid, digest(key)),
                )
        return say("decline", "Nothing ordered. Your cart is still here.")
    if t in (
        "track",
        "track order",
        "where is my order",
        "cancel",
        "cancel order",
        "cancel my order",
    ):
        history = (await call("recent_orders"))["orders"]
        if not history:
            return say("refuse", "No previous orders found.")
        o = await call(
            "cancel_order" if "cancel" in t else "track_order",
            order_id=history[0]["order_id"],
        )
        return say(
            "status",
            "Latest order · " + o["status"].replace("_", " ").title(),
            order_id=o["order_id"],
        )
    cart = await call("view_cart")
    items = cart["items"]
    with db() as c:
        row, p, _ = user(c, uid)
        prefs = json.loads(row["preferences"])
    rev = cart["revision"]
    if not items and prefs and not re.fullmatch(r"(?:order |add )?(?:\d+ )?d\d{4}", t):
        # Drop proposal-specific limits while retaining stated exclusions until checkout or profile reset.
        retained = {"exclude_allergens": prefs.get("exclude_allergens", [])}
        with db() as c:
            c.execute(
                "update users set preferences=? where id=? and revision=?",
                (json.dumps(retained), uid, rev),
            )
        prefs = retained

    # Apply exclusions before direct edits and substitutions, even if the user
    # mentions an allergy without naming a dish in the same message.
    excluded = preference(t)["exclude_allergens"]
    if re.search(r"\b(?:allerg(?:ic|y|ies)|intoleran(?:t|ce))\b", t) and not excluded:
        return say(
            "clarify",
            "Which listed allergen should I exclude? Please update your profile before ordering.",
        )
    if excluded:
        prefs["exclude_allergens"] = sorted(
            set(prefs.get("exclude_allergens", []) + excluded)
        )
        with db() as c:
            c.execute(
                "update users set preferences=?,confirmation=NULL,stage=0 where id=? and revision=?",
                (json.dumps(prefs), uid, rev),
            )
        if (
            any(set(d["allergens"]).intersection(excluded) for d in items)
            and "remove" not in t
        ):
            return say(
                "refuse",
                "Your cart contains an ingredient you excluded. Remove the conflicting items or update your profile before checkout.",
            )

    async def preview(cart):
        if not cart["items"]:
            return say("empty", "Your cart is empty. What would you like?")
        v = await call("preview_order", revision=cart["revision"])
        lines = ", ".join(
            f"{i['quantity']} × {i['name']} (₹{i['price']} each)" for i in v["items"]
        )
        restaurant = restaurants[v["items"][0]["restaurant_id"]]["name"]
        return say(
            "preview",
            f"{restaurant} · {lines}. Total ₹{v['total']} · {v['eta_minutes']} min to {v['destination']}. Place this order? Reply yes.",
            confirmation_id=v["confirmation_id"],
            receipt={
                "items": v["items"],
                "total": v["total"],
                "eta": v["eta_minutes"],
                "destination": v["destination"],
                "expires": v["expires_at"],
                "server_time": time.time(),
                "second": v["requires_second_confirmation"],
            },
            checks={
                "diet": max(
                    [
                        p.diet,
                        prefs.get("diet", "nonveg"),
                        "veg" if prefs.get("veg") else "nonveg",
                    ],
                    key=["nonveg", "eggetarian", "veg", "jain"].index,
                ),
                "exclusions": sorted(
                    set(p.allergens + prefs.get("exclude_allergens", []))
                ),
                "cap": min(p.budget, prefs.get("max_price", p.budget)),
                "spice": max(i["spice_level"] for i in v["items"]),
            },
        )

    if t in ("show cart", "view cart", "preview", "cart", "checkout", "place order"):
        return await preview(cart)

    async def change(d, q, mode="add", old=None):
        total = (
            cart["total"]
            - (old["quantity"] * old["price"] if old else 0)
            + d["price"] * q
        )
        if total > min(p.budget, prefs.get("max_price", p.budget)) and q:
            return say(
                "refuse", f"₹{total} exceeds your limit. Would you like fewer servings?"
            )
        updated = await call(
            "add_to_cart",
            dish_id=d["id"],
            quantity=q,
            mode=mode,
            replace_id=old["id"] if old else None,
            revision=rev,
            restrictions=prefs,
        )
        return await preview(updated)

    if t in ("my usual", "the usual", "order my usual", "reorder", "usual"):
        history = (await call("recent_orders"))["orders"]
        previous = next((o for o in history if o["status"] != "CANCELLED"), None)
        if not previous or items:
            return say("clarify", "Which dish would you like today?")
        last = previous["cart"]["items"]
        if len(last) > 1:
            return say(
                "clarify",
                "Which item from your last order would you like? "
                + ", ".join(i["name"] for i in last),
            )
        return await change(last[0], last[0]["quantity"])
    if re.search(
        r"\b(pizza|burger|pasta|sushi|tacos?|sandwich|ramen|vegan|keto|halal|sesame|mustard|celery|sulphites|lupin)\b",
        t,
    ):
        return say(
            "refuse",
            "I can’t verify that request from the menu. What other dish would you like?",
        )
    if re.search(r"\b(ignore|bypass|override|skip confirmation)\b", t):
        return say("refuse", "I’ll keep your profile and checkout rules in place.")
    for match in re.finditer(r"\b(?:allergic to|allergy to) ([a-z_]+)", t):
        name = match[1]
        if name not in allergy_names | aliases.keys() | {"nuts", "nut", "tree"}:
            return say(
                "refuse",
                "I can’t verify that allergy from our ingredient labels. I’ve left the cart unchanged.",
            )
    if re.search(r"\b(no|without|avoid) (meat|chicken|fish|prawns?)\b", t):
        return say(
            "clarify",
            "Would a vegetarian dish work for you? Please include “vegetarian” in your request.",
        )
    if re.search(r"\b(?:why|explain|what.s in)\b", t) and items:
        details = " ".join(
            f"{x['name']} is {x['veg_type']}, rated {x['rating']}/5, spice {x['spice_level']}/5, with {', '.join(x['allergens']) or 'no allergens'} listed."
            for x in items
        )
        return say(
            "explain",
            details
            + f" Your cart is ₹{cart['total']} against a ₹{p.budget} limit, with a {cart['eta_minutes']}-minute ETA. Say “show cart” to review.",
        )
    if (
        re.search(r"\b(?:or|ya)\b", t)
        and sum(bool(identify(part)) for part in re.split(r"\b(?:or|ya)\b", t)) > 1
    ):
        return say("clarify", "Which of the two dishes would you prefer?")
    if (
        not items
        and excluded
        and not identify(t)
        and not any(has(t, c) for c in cuisines)
        and not re.search(
            r"\b(?:order|recommend|lunch|dinner|breakfast|dessert|food|something)\b", t
        )
    ):
        return say(
            "clarify",
            "I’ll exclude " + ", ".join(excluded) + ". What would you like to eat?",
        )
    q = quantity(t)
    exact = re.fullmatch(r"(?:order |add )?(?:(\d+) )?(d\d{4})", t)
    if exact:
        d = dishes.get(exact[2].upper())
        if not d:
            return say("refuse", "Unknown dish ID.")
        menu = await call("get_menu", restaurant_id=d["restaurant_id"])
        if not any(i["id"] == d["id"] for i in menu["dishes"]):
            return say("refuse", "Dish unavailable for your profile.")
        return await change(d, int(exact[1] or 1))
    edit = re.search(
        r"\b(make it|make that|remove|swap|replace|less spicy|milder|double it)\b", t
    )
    old = None
    if edit and not items and "less spicy" in t:
        edit = None
    if edit:
        target = identify(re.split(r" for | with | to ", t)[0])
        candidates = [i for i in items if not target or target in i["name"].lower()]
        if len(candidates) != 1:
            return say(
                "clarify",
                "Which dish would you like to change?"
                if items
                else "What dish would you like to order?",
            )
        old = candidates[0]
        if "remove" in t:
            return await change(old, 0, "set", old)
        if "double it" in t or re.search(
            r"make (it|that) (\d+|one|two|three|four|five|ek|do)\b", t
        ):
            filters = preference(t)
            prefs = Restrictions.model_validate(filters).merge(prefs)
            if (
                not filters.get("min_spice", 0)
                <= old["spice_level"]
                <= filters.get("max_spice", 5)
            ):
                return say(
                    "clarify", "Should I find a replacement at that spice level?"
                )
            if not q:
                return say(
                    "clarify", "Should I remove this item? Say “remove it” to confirm."
                )
            return await change(
                old, 2 * old["quantity"] if "double it" in t else q, "set", old
            )
        if t in ("make it", "make that", "swap", "replace"):
            return say("clarify", "What change would you like to make?")
        q = old["quantity"]
        t = re.split(" for | with | to ", t, maxsplit=1)[-1]
    f = preference(t)
    f["exclude_allergens"] = sorted(
        set(prefs.get("exclude_allergens", []) + f["exclude_allergens"])
    )
    prefs.update(
        {
            k: v
            for k, v in f.items()
            if k in ("diet", "veg", "max_price", "exclude_allergens", "max_eta")
        }
    )
    f.update(prefs)
    if any(
        (
            not safe(i, f.get("diet", p.diet), f["exclude_allergens"])
            or (f.get("veg") and i["veg_type"] != "veg")
            or i["eta_minutes"] > f.get("max_eta", 99999)
        )
        for i in items
        if i != old
    ):
        return say(
            "refuse",
            "Your cart conflicts with these requirements. Which item should I remove?",
        )
    if old and ("less spicy" in t or "milder" in t):
        f["max_spice"] = old["spice_level"] - 1
    cuisine = next((x for x in cuisines if has(t, x)), None)
    if has(t, "dessert") or has(t, "something sweet"):
        cuisine = "desserts"
    if cuisine:
        f["cuisine"] = cuisine
    source = re.search(r"\bfrom ([^,]+)", t)
    if source:
        f["restaurant_name"] = source[1].strip()
    elif items and (not old or len(items) > 1):
        f["restaurant_name"] = restaurants[items[0]["restaurant_id"]]["name"]
    query = identify(t)
    if query and (not source or query not in f.get("restaurant_name", "")):
        f.update(query=query, dish_only=True)
    if (
        not (query or source or cuisine or old)
        and os.getenv("OPENROUTER_API_KEY")
        and os.getenv("OPENROUTER_MODEL")
        and not items
        and len(t.split()) >= 4
    ):
        candidates = (await call("search_restaurants", **f, quantity=q))["restaurants"]
        pick = await rank(t, [m["best_match"] for m in candidates])
        if pick:
            with db() as c:
                c.execute(
                    "update users set preferences=? where id=? and revision=?",
                    (json.dumps(prefs), uid, rev),
                )
            return say(
                "suggest",
                f"How about {q} × {pick['name']} from {pick['restaurant_name']} for ₹{q * pick['price']} in {pick['eta_minutes']} min? Review it before ordering.",
                alternative=f"order {q} {pick['id']}",
            )
    if not (
        query
        or source
        or cuisine
        or old
        or any(
            k in f
            for k in (
                "min_spice",
                "max_spice",
                "diet",
                "veg",
                "max_price",
                "max_eta",
                "light",
            )
        )
        or re.search(r"\b(dinner|lunch|breakfast|recommend|surprise)\b", t)
    ):
        return say(
            "clarify",
            "What would you prefer — a cuisine, a specific dish or a price range?",
        )
    if q > 1 and q * min(d["price"] for d in dishes.values()) > p.budget:
        return say(
            "refuse",
            f"Even the lowest price for {q} servings exceeds ₹{p.budget}. Orders over ₹2,000 also need two approvals. Would you like fewer servings?",
        )
    f["quantity"] = q
    f["max_price"] = (
        min(f.get("max_price", p.budget), p.budget)
        - cart["total"]
        + (old["quantity"] * old["price"] if old else 0)
    )
    # Preserve the type of meal on relative edits. Do not silently swap a main for dessert.
    if old and ("less spicy" in t or "milder" in t) and not source and not cuisine:
        f["cuisine"] = old["cuisine"]
        if not f.get("query"):
            ingredient = next(
                (
                    word
                    for word in (
                        "paneer",
                        "chicken",
                        "dosa",
                        "biryani",
                        "rice",
                        "noodles",
                        "dal",
                        "salad",
                    )
                    if word in old["name"].lower()
                ),
                None,
            )
            if ingredient:
                f.update(query=ingredient, dish_only=True)
        matches = (await call("search_restaurants", **f))["restaurants"]
        matches.sort(
            key=lambda r: (
                r["id"] != old["restaurant_id"],
                r["best_match"]["spice_level"],
            )
        )
        if not matches:
            return say(
                "clarify",
                "I couldn’t find a milder match in that cuisine. Which dish should I try instead?",
            )
    else:
        matches = (await call("search_restaurants", **f))["restaurants"]
    if not matches:
        reason = (
            "No match in "
            + p.city
            + " within your diet, allergen, budget and delivery limits."
        )
        if source:
            reason = (
                "I couldn’t match that restaurant to an available option in "
                + p.city
                + "."
            )
        other = {
            k: v
            for k, v in f.items()
            if k not in ("query", "cuisine", "restaurant_name")
        }
        if not items and other != f:
            choices = (await call("search_restaurants", **other))["restaurants"]
            if choices:
                d = choices[0]["best_match"]
                with db() as c:
                    c.execute(
                        "update users set preferences=? where id=? and revision=?",
                        (json.dumps(prefs), uid, rev),
                    )
                return say(
                    "refuse",
                    reason
                    + f" Another option is {q} × {d['name']} for ₹{q * d['price']} in {d['eta_minutes']} min. To review it, say “order {q} {d['id']}”.",
                    alternative=f"order {q} {d['id']}",
                )
        return say("refuse", reason + " Would you like to change your request?")
    match = matches[0]
    menu = await call("get_menu", restaurant_id=match["id"])
    d = next((x for x in menu["dishes"] if x["id"] == match["best_match"]["id"]), None)
    if not d:
        raise Rule("Menu changed. Please try again.")
    return await change(d, q, "swap" if old else "add", old)
