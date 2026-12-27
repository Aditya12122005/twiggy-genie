import hashlib
import json
import math
import os
import re
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, Field, field_validator, model_validator

DATA = Path(__file__).parent / "data/twiggy_genie_v1"


def load(name):
    return json.loads((DATA / (name + ".json")).read_text())


restaurants = {
    r["id"]: {k: v for k, v in r.items() if k != "description"}
    for r in load("restaurants")
}
dishes = {d["id"]: d for d in load("dishes")}
centers = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.076, 72.8777),
    "Delhi": (28.6139, 77.209),
    "Chennai": (13.0827, 80.2707),
    "Hyderabad": (17.385, 78.4867),
    "Pune": (18.5204, 73.8567),
}
allergy_names = {a for d in dishes.values() for a in d["allergens"]}
aliases = {
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "milk": "dairy",
    "lactose": "dairy",
    "eggs": "egg",
    "tree_nuts": "tree_nut",
    "soya": "soy",
    "wheat": "gluten",
    "prawns": "shellfish",
    "cashew": "tree_nut",
    "almond": "tree_nut",
    "cashews": "tree_nut",
    "almonds": "tree_nut",
    "pistachios": "tree_nut",
    "walnuts": "tree_nut",
    "walnut": "tree_nut",
    "soybeans": "soy",
    "shrimp": "shellfish",
    "prawn": "shellfish",
}


def allergies(values):
    result = set()
    for v in values:
        key = re.sub(r"[ -]+", "_", v.strip().lower())
        if key in ["nut", "nuts"]:
            result.update(["peanut", "tree_nut"])
        elif aliases.get(key, key) in allergy_names:
            result.add(aliases.get(key, key))
        else:
            raise ValueError("Unsupported allergen: " + key)
    return sorted(result)


Diet = Literal["veg", "jain", "eggetarian", "nonveg"]


class Profile(BaseModel):
    diet: Diet
    allergens: list[str] = []
    city: str
    budget: int = Field(1000, gt=0, le=100000)
    address: str = Field("City centre", min_length=1, max_length=300)
    locality: str = Field("", max_length=120)
    pincode: str = Field("", max_length=6)
    lat: float | None = Field(None, ge=-90, le=90)
    lng: float | None = Field(None, ge=-180, le=180)

    @field_validator("allergens")
    @classmethod
    def normalize(cls, v):
        return allergies(v)

    @model_validator(mode="after")
    def check(self):
        if self.city.lower() == "bangalore":
            self.city = "Bengaluru"
        self.city = self.city.title()
        if self.city not in centers or (self.lat is None) != (self.lng is None):
            raise ValueError(
                "Select a supported city and supply both coordinates or neither"
            )
        return self

    def delivery_error(self):
        line, area = self.address.strip(), self.locality.strip()
        if (
            len(line) < 4
            or not any(c.isalpha() for c in line)
            or re.sub(r"[^a-z]", "", line.lower())
            in {
                "citycentre",
                "citycenter",
                "home",
                "test",
                "address",
                "unknown",
                self.city.lower(),
            }
            or line.casefold() == area.casefold()
        ):
            return (
                "Enter a house, flat or building and street in your delivery address."
            )
        if (
            len(area) < 3
            or not any(c.isalpha() for c in area)
            or area.casefold() == self.city.casefold()
        ):
            return "Enter your neighbourhood or locality."
        if not re.fullmatch(r"[1-9][0-9]{5}", self.pincode):
            return "Enter a six-digit Indian PIN code."
        if (
            self.lat is not None
            and distance(self.lat, self.lng, *centers[self.city]) > 50
        ):
            return "Coordinates are outside the 50 km delivery area. Check the city or clear GPS."
        return ""

    def destination(self):
        return ", ".join(
            x.strip()
            for x in (self.address, self.locality, self.city, self.pincode)
            if x.strip()
        )


class Restrictions(BaseModel):
    """Only allow tighter constraints on an existing cart."""

    max_price: int | None = None
    max_eta: int | None = None
    diet: Diet | None = None
    veg: bool = False
    exclude_allergens: list[str] = []

    def merge(self, existing):
        merged = dict(existing)
        merged["exclude_allergens"] = allergies(
            list(existing.get("exclude_allergens", [])) + self.exclude_allergens
        )
        if self.veg:
            merged["veg"] = True
        for field in ("max_price", "max_eta"):
            value = getattr(self, field)
            if value is not None:
                merged[field] = min(existing.get(field, value), value)
        order = ["nonveg", "eggetarian", "veg", "jain"]
        if self.diet:
            merged["diet"] = max(
                self.diet, existing.get("diet", "nonveg"), key=order.index
            )
        return merged


class Food(BaseModel):
    cuisine: str = ""
    restaurant_name: str = ""
    id: str
    restaurant_id: str
    name: str
    price: int
    veg_type: str
    jain_friendly: bool
    allergens: list[str]
    rating: float
    spice_level: int
    prep_minutes: int
    eta_minutes: int


class Match(BaseModel):
    id: str
    name: str
    city: str
    rating: float
    cuisine: str
    is_open: bool
    eta_minutes: int
    min_price: int
    best_match: Food


class Results(BaseModel):
    restaurants: list[Match]


class Menu(BaseModel):
    restaurant_id: str
    name: str
    is_open: bool
    dishes: list[Food]


class Item(Food):
    quantity: int


class Cart(BaseModel):
    exclusions: list[str] = []
    conflicts: list[str] = []
    items: list[Item]
    total: int
    eta_minutes: int
    budget: int
    revision: int


class Preview(Cart):
    destination: str
    confirmation_id: str
    expires_at: float
    requires_second_confirmation: bool


class Order(BaseModel):
    payment_method: Literal["COD", "UPI_DEMO", "RAZORPAY_TEST", "LEGACY"]
    payment_status: Literal["DUE", "PAID", "VOID", "REFUNDED", "UNAVAILABLE"]
    order_id: str
    cart: Cart
    status: str
    created_at: float
    address: str


class Checkout(BaseModel):
    order_id: str | None = None
    order: Order | None = None
    second_confirmation_id: str | None = None
    total: int


class History(BaseModel):
    orders: list[Order]


class Rule(ValueError):
    pass


def require(ok, msg):
    if not ok:
        raise Rule(msg)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


# Keep local installations zero-config. A hosted instance must have durable storage.
PG_URL = os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL")
pool = (
    ConnectionPool(
        PG_URL,
        min_size=0,
        max_size=4,
        timeout=10,
        open=False,
        kwargs={
            "row_factory": dict_row,
            "prepare_threshold": None,
            "connect_timeout": 8,
        },
    )
    if PG_URL
    else None
)
integrity_errors = (sqlite3.IntegrityError, psycopg.IntegrityError)


class Postgres:
    def __init__(self, connection):
        self.connection = connection

    def execute(self, sql, params=()):
        # Internal statements use positional bindings, never string-interpolated values.
        return self.connection.execute(sql.replace("?", "%s"), params)

    def executescript(self, schema):
        schema = schema.replace(
            "id INTEGER PRIMARY KEY,email", "id SERIAL PRIMARY KEY,email"
        ).replace(" REAL", " DOUBLE PRECISION")
        self.connection.execute("SELECT pg_advisory_xact_lock(727819)")
        for ddl in schema.split(";"):
            if ddl.strip():
                self.connection.execute(ddl)


@contextmanager
def db():
    if pool:
        with pool.connection() as connection:
            yield Postgres(connection)
        return
    c = sqlite3.connect(os.getenv("TWIGGY_DB", "twiggy.db"), timeout=10)
    c.row_factory = sqlite3.Row
    try:
        with c:
            c.execute("BEGIN IMMEDIATE")
            yield c
    finally:
        c.close()


def init():
    if pool:
        pool.open()
    elif os.getenv("VERCEL") and not os.getenv("TWIGGY_DB"):
        raise RuntimeError("Connect Postgres and set DATABASE_URL before deploying.")
    with db() as c:
        c.executescript("""
 CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,email TEXT UNIQUE, password TEXT,profile TEXT NOT NULL,cart TEXT DEFAULT '{}',revision INTEGER DEFAULT 0,confirmation TEXT,expires REAL,stage INTEGER DEFAULT 0,preferences TEXT DEFAULT '{}');
 CREATE TABLE IF NOT EXISTS google_accounts(subject TEXT PRIMARY KEY,uid INTEGER UNIQUE NOT NULL REFERENCES users);
 CREATE TABLE IF NOT EXISTS google_nonces(challenge TEXT PRIMARY KEY,expires DOUBLE PRECISION NOT NULL);
 CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,uid INTEGER REFERENCES users,expires REAL);
 CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY,uid INTEGER REFERENCES users,cart TEXT,address TEXT,created REAL,cancelled INTEGER DEFAULT 0);
 CREATE TABLE IF NOT EXISTS test_checkout(order_id TEXT PRIMARY KEY REFERENCES orders,gateway_id TEXT UNIQUE NOT NULL,payment_id TEXT UNIQUE,paid_at DOUBLE PRECISION);
 CREATE TABLE IF NOT EXISTS simulated_payments(order_id TEXT PRIMARY KEY REFERENCES orders,method TEXT NOT NULL);
 CREATE INDEX IF NOT EXISTS history ON orders(uid,created);
 """)


def user(c, uid):
    lock = " FOR UPDATE" if isinstance(c, Postgres) else ""
    row = c.execute("select * from users where id=?" + lock, (uid,)).fetchone()
    return row, Profile.model_validate_json(row["profile"]), json.loads(row["cart"])


def distance(lat, lng, other_lat, other_lng):
    a, b = map(math.radians, [lat, other_lat])
    h = (
        math.sin((a - b) / 2) ** 2
        + math.cos(a) * math.cos(b) * math.sin(math.radians(lng - other_lng) / 2) ** 2
    )
    return 2 * 6371 * math.asin(math.sqrt(min(1, h)))


def eta(p, r, d):
    lat, lng = centers[p.city] if p.lat is None else (p.lat, p.lng)
    return d["prep_minutes"] + math.ceil(
        distance(lat, lng, r["lat"], r["lng"]) * 60 / 25
    )


def safe(d, diet, excluded):
    return not set(excluded).intersection(d["allergens"]) and (
        diet == "nonveg"
        or (diet == "eggetarian" and d["veg_type"] != "nonveg")
        or (d["veg_type"] == "veg" and (diet != "jain" or d["jain_friendly"]))
    )


def food(p, d):
    r = restaurants[d["restaurant_id"]]
    return Food(
        **d, cuisine=r["cuisine"], restaurant_name=r["name"], eta_minutes=eta(p, r, d)
    )


def effective_profile(p, prefs):
    """Intersect saved settings with active conversational limits for discovery."""
    order = ["nonveg", "eggetarian", "veg", "jain"]
    diet = max(
        p.diet,
        prefs.get("diet", "nonveg"),
        "veg" if prefs.get("veg") else "nonveg",
        key=order.index,
    )
    return p.model_copy(
        update={
            "budget": min(p.budget, prefs.get("max_price", p.budget)),
            "diet": diet,
            "allergens": sorted(set(p.allergens + prefs.get("exclude_allergens", []))),
        }
    )


def summary(p, cart, revision, prefs=None):
    effective = effective_profile(p, prefs or {})
    items = []
    for k, q in cart.items():
        d = dishes[k]
        r = restaurants[d["restaurant_id"]]
        require(
            r["city"] == p.city and r["is_open"],
            "Restaurant closed or outside your city.",
        )
        require(
            safe(d, p.diet, p.allergens), "Dish conflicts with your diet or allergens."
        )
        items.append(Item(**food(p, d).model_dump(), quantity=q))
    total = sum(i.quantity * i.price for i in items)
    require(
        total <= p.budget,
        f"Total ₹{total} exceeds your ₹{p.budget} budget. Reduce quantity or edit your profile.",
    )
    return Cart(
        items=items,
        total=total,
        budget=effective.budget,
        exclusions=effective.allergens,
        conflicts=[
            i.id for i in items if set(i.allergens).intersection(effective.allergens)
        ],
        revision=revision,
        eta_minutes=max((i.eta_minutes for i in items), default=0),
    )


def check_preferences(cart, prefs):
    require(
        cart.total <= prefs.get("max_price", cart.budget),
        "Cart exceeds the requested price limit.",
    )
    require(
        cart.eta_minutes <= prefs.get("max_eta", 99999),
        "Cart exceeds the requested delivery time.",
    )
    for i in cart.items:
        require(
            safe(
                i.model_dump(),
                prefs.get("diet", "nonveg"),
                prefs.get("exclude_allergens", []),
            )
            and (not prefs.get("veg") or i.veg_type == "veg"),
            "Cart conflicts with requested restrictions.",
        )


def save(c, u, cart, preferences=None):
    c.execute(
        "update users set cart=?,revision=revision+1,confirmation=NULL,stage=0,preferences=? where id=?",
        (json.dumps(cart), json.dumps(preferences or {}), u),
    )


def status(row, c):
    states = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    step = max(
        0, int((time.time() - row["created"]) / float(os.getenv("STEP_SECONDS", "30")))
    )
    payment = c.execute(
        "select method from simulated_payments where order_id=?", (row["id"],)
    ).fetchone()
    method = payment["method"] if payment else "LEGACY"
    waiting = False
    if method == "RAZORPAY_TEST":
        checkout = c.execute(
            "select paid_at from test_checkout where order_id=?", (row["id"],)
        ).fetchone()
        paid = checkout and checkout["paid_at"]
        waiting = not paid
        step = (
            max(0, int((time.time() - paid) / float(os.getenv("STEP_SECONDS", "30"))))
            if paid
            else 0
        )
        state = "VOID" if row["cancelled"] else ("PAID" if paid else "DUE")
    elif not payment:
        state = "UNAVAILABLE"
    elif row["cancelled"]:
        state = "REFUNDED" if method == "UPI_DEMO" else "VOID"
    elif method == "UPI_DEMO" or step >= 4:
        state = "PAID"
    else:
        state = "DUE"
    return Order(
        payment_method=method,
        payment_status=state,
        order_id=row["id"],
        cart=Cart.model_validate_json(row["cart"]),
        address=row["address"],
        created_at=row["created"],
        status="CANCELLED"
        if row["cancelled"]
        else "AWAITING_PAYMENT"
        if waiting
        else states[min(step, 4)],
    )


def lookup(c, u, oid):
    lock = " FOR UPDATE" if isinstance(c, Postgres) else ""
    row = c.execute(
        "select * from orders where uid=? and id=?" + lock, (u, oid)
    ).fetchone()
    require(row, "Order not found.")
    return status(row, c)
