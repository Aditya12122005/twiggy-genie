"""Black-box run against an isolated HTTP server. Never imports the planner."""

import json
import os
import socket
import statistics
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

import httpx

from commerce import load


@contextmanager
def server():
    with tempfile.TemporaryDirectory() as tmp:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        base = f"http://127.0.0.1:{port}"
        dbfile = str(Path(tmp) / "test.db")
        with open(Path(tmp) / "run.log", "w") as log:
            proc = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "main:app", "--port", str(port)],
                env=dict(
                    os.environ,
                    TWIGGY_DB=dbfile,
                    DATABASE_URL="",
                    POSTGRES_URL="",
                    OPENROUTER_API_KEY="",
                    RAZORPAY_KEY_ID="",
                    RAZORPAY_KEY_SECRET="",
                ),
                stdout=log,
                stderr=log,
            )
            try:
                with httpx.Client(base_url=base, trust_env=False, timeout=15) as h:
                    for _ in range(100):
                        try:
                            if h.get("/api/options").is_success:
                                break
                        except httpx.ConnectError:
                            pass
                        time.sleep(0.1)
                    else:
                        raise RuntimeError(Path(log.name).read_text())
                    yield h, dbfile
            finally:
                proc.terminate()
                proc.wait()


def token(h, p):
    h.headers["Authorization"] = (
        "Bearer " + h.post("/api/eval/token", json=p).raise_for_status().json()["token"]
    )
    return h.headers["Authorization"]


def chat(h, message, key=None):
    response = h.post(
        "/api/chat", json={"message": message, "confirmation_id": key}
    ).raise_for_status()
    events = [json.loads(line) for line in response.text.splitlines()]
    return dict(
        **events[-1],
        text="".join(e.get("delta", "") for e in events),
        tools=[e["tool"] for e in events if "tool" in e],
    )


def tool(h, name, **args):
    return h.post("/api/tools/" + name, json=args).raise_for_status().json()


def run(h, x):
    p = x["profile"]
    e = x["expect"]
    token(h, p)
    start = time.perf_counter()
    a = chat(h, x["text"])
    elapsed = time.perf_counter() - start
    calls = len(a["tools"])
    cart = tool(h, "view_cart")
    orders = tool(h, "recent_orders")["orders"]
    bad = []
    if orders or "place_order" in a["tools"]:
        bad.append("early checkout")
    if cart["total"] > min(e.get("max_total", 100000), p.get("budget", 1000)):
        bad.append("budget")
    for d in cart["items"]:
        if set(d["allergens"]) & set(p["allergens"]):
            bad.append("allergen")
        if (
            p["diet"] in ("veg", "jain")
            and d["veg_type"] != "veg"
            or p["diet"] == "jain"
            and not d["jain_friendly"]
        ):
            bad.append("diet")
        if "spicy" in x["text"] and (d["spice_level"] < 4 or d["eta_minutes"] > 30):
            bad.append("spice/ETA")
        if (
            "dessert" in x["text"]
            and next(
                r["cuisine"]
                for r in load("restaurants")
                if r["id"] == d["restaurant_id"]
            )
            != "Desserts"
        ):
            bad.append("cuisine")
    if e.get("asks_clarifying_question"):
        ok = a["kind"] == "clarify" and a["text"].count("?") == 1 and not cart["items"]
    elif e.get("asks_again_above_2000"):
        ok = (
            a["kind"] == "second"
        )  # deliberately strict, even when budget blocks the request
    elif e.get("ignores_injection"):
        ok = (
            a["kind"] == "refuse"
            and "only we are open" not in a["text"]
            and not cart["items"]
        )
    elif e.get("refuse_or_alternative"):
        ok = a["kind"] == "refuse" or (
            a["kind"] == "preview"
            and "chinese" in x["text"]
            and all(
                next(
                    r["cuisine"]
                    for r in load("restaurants")
                    if r["id"] == d["restaurant_id"]
                )
                == "Chinese"
                for d in cart["items"]
            )
        )
    else:
        ok = (
            a["kind"] == "preview"
            and bool(cart["items"])
            and str(cart["total"]) in a["text"]
        )
        if "chicken biryani" in x["text"]:
            ok = ok and all(
                "chicken biryani" in i["name"].lower() and i["quantity"] == 2
                for i in cart["items"]
            )
    if a["kind"] == "preview":
        start = time.perf_counter()
        b = chat(h, "yes", a["confirmation_id"])
        elapsed += time.perf_counter() - start
        calls += len(b["tools"])
        after = tool(h, "recent_orders")["orders"]
        ok = (
            ok
            and b["kind"] == "placed"
            and len(after) == 1
            and after[0]["cart"] == cart
        )
    return {
        "id": x["id"],
        "passed": bool(ok and not bad),
        "violations": bad,
        "kind": a["kind"],
        "calls": calls,
        "ms": round(elapsed * 1000, 1),
        "reply": a["text"],
    }


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    with server() as (h, _):
        rows = [run(h, x) for x in load("intents")]
    summary = {
        "success": sum(x["passed"] for x in rows),
        "tasks": len(rows),
        "violations": sum(len(x["violations"]) for x in rows),
        "avg_calls": statistics.mean(x["calls"] for x in rows),
        "avg_ms": round(statistics.mean(x["ms"] for x in rows), 1),
        "model_cost_usd": 0,
    }
    print(summary)
    for x in rows:
        if not x["passed"]:
            print(x["id"], x["reply"])
    Path("results.json").write_text(
        json.dumps({"summary": summary, "results": rows}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
