"""Razorpay Test Mode only. No client-supplied payment outcome is trusted."""

import os
import re
import time

import httpx
from fastapi import HTTPException, Request

from commerce import Rule, db, lookup


def configured():
    return os.getenv("RAZORPAY_KEY_ID", "").startswith("rzp_test_") and bool(
        os.getenv("RAZORPAY_KEY_SECRET")
    )


def provider(path, body=None):
    if not configured():
        raise HTTPException(503, "Test checkout is not configured.")
    try:
        result = (
            httpx.request(
                "POST" if body else "GET",
                "https://api.razorpay.com/v1/" + path,
                auth=(os.environ["RAZORPAY_KEY_ID"], os.environ["RAZORPAY_KEY_SECRET"]),
                json=body,
                timeout=8,
            )
            .raise_for_status()
            .json()
        )
        if not isinstance(result, dict):
            raise TypeError()
        return result
    except (TypeError, ValueError, httpx.HTTPError):
        raise HTTPException(
            502, "Could not reach Razorpay test checkout. Retry from Orders."
        )


def pending(c, uid, oid):
    try:
        order = lookup(c, uid, oid)
    except Rule:
        raise HTTPException(404, "Order not found.")
    if order.payment_method != "RAZORPAY_TEST" or order.status == "CANCELLED":
        raise HTTPException(409, "This order does not accept a test payment.")
    return order


def checkout(request: Request, order_id: str):
    uid = request.state.uid
    with db() as c:
        order = pending(c, uid, order_id)
        if order.payment_status == "PAID":
            return {"paid": order}
        amount = order.cart.total * 100
        existing = c.execute(
            "select gateway_id from test_checkout where order_id=?", (order_id,)
        ).fetchone()
    if not existing:
        result = provider(
            "orders", {"amount": amount, "currency": "INR", "receipt": order_id}
        )
        if (
            not re.fullmatch(r"order_[a-zA-Z0-9]+", result.get("id", ""))
            or result.get("amount") != amount
            or result.get("currency") != "INR"
        ):
            raise HTTPException(502, "Invalid test checkout response.")
        with db() as c:
            pending(c, uid, order_id)
            c.execute(
                "insert into test_checkout(order_id,gateway_id) values(?,?) on conflict(order_id) do nothing",
                (order_id, result["id"]),
            )
            gid = c.execute(
                "select gateway_id from test_checkout where order_id=?", (order_id,)
            ).fetchone()["gateway_id"]
    else:
        gid = existing["gateway_id"]
        # Reconcile independently, even if the browser lost the checkout callback.
        attempts = provider(f"orders/{gid}/payments").get("items", [])
        for pay in attempts:
            if (
                pay.get("order_id") == gid
                and pay.get("status") == "captured"
                and pay.get("currency") == "INR"
                and pay.get("amount") == amount
                and pay.get("method") == "upi"
                and pay.get("id")
                and not pay.get("amount_refunded")
            ):
                with db() as c:
                    pending(c, uid, order_id)
                    c.execute(
                        "update test_checkout set payment_id=?,paid_at=? where order_id=? and payment_id is null",
                        (pay["id"], time.time(), order_id),
                    )
                    return {"paid": lookup(c, uid, order_id)}
    return {
        "key": os.environ["RAZORPAY_KEY_ID"],
        "amount": amount,
        "currency": "INR",
        "order_id": gid,
    }
