"""Optional Playwright smoke test using isolated local storage and a disposable DB."""

import json
import os
import sqlite3

from playwright.sync_api import sync_playwright

from evaluate import server


def check(browser, base, width, db):
    page = browser.new_page(viewport={"width": width, "height": 800})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on(
        "request",
        lambda req: errors.append(req.url) if "/api/eval/token" in req.url else None,
    )
    page.set_default_timeout(8000)
    page.goto(base)

    def click(t):
        page.get_by_role("button", name=t, exact=True).click()

    def fill(k, v):
        page.locator(f'[name="{k}"]').fill(v)

    email = f"test{width}@example.org"

    def credentials():
        fill("email", email)
        fill("password", "testing12345")

    def order():
        page.locator(".composer input").fill("spicy dosa under 300")
        page.locator(".send").click()
        page.locator(".actions .primary:enabled").wait_for()
        page.get_by_text(
            "Flat 2, Orchid Towers, MG Road, Bengaluru, 560001", exact=False
        ).first.wait_for()

    click("Create account")
    credentials()
    assert not page.locator("[name=address]").count()
    click("Create account")
    page.locator(".locationChoice").wait_for()
    if width == 390:
        page.context.grant_permissions(["geolocation"])
        page.context.set_geolocation({"latitude": 12.9716, "longitude": 77.5946})
        page.get_by_role("button", name="Only this once").click()
        page.locator("[name=lat]").wait_for(state="attached")
        assert page.locator("[name=lat]").input_value() == "12.971600"
    else:
        page.get_by_role("button", name="Don’t allow").click()
    fill("address", "Flat 2, Orchid Towers")
    fill("locality", "MG Road")
    fill("pincode", "560001")
    click("Save and continue")
    order()
    if width == 390:
        page.get_by_text("UPI demo", exact=False).first.click()
    page.locator(".actions .primary").click()
    page.get_by_text("Order placed for", exact=False).wait_for()
    if width == 390:
        click("Orders")
        with page.expect_download() as dl:
            click("Download invoice")
        with open(dl.value.path(), "rb") as pdf:
            assert pdf.read(5) == b"%PDF-"
    page.locator(".avatar").click()
    click("Sign out")
    page.wait_for_selector(".welcome")
    with sqlite3.connect(db) as c:
        c.execute("update orders set created=created-1000")
        if width == 390:
            raw = json.loads(
                c.execute(
                    "select profile from users where email=?", (email,)
                ).fetchone()[0]
            )
            raw.pop("locality")
            raw.pop("pincode")
            raw["address"] = "City centre"
            c.execute(
                "update users set profile=? where email=?", (json.dumps(raw), email)
            )
    credentials()
    click("Sign in")
    if width == 390:
        page.get_by_role("button", name="While using the app").click()
        click("Stop location updates")
        fill("address", "Flat 2, Orchid Towers")
        fill("locality", "MG Road")
        fill("pincode", "560001")
        click("Save and continue")
    click("Orders")
    page.locator(".order").get_by_text("Delivered", exact=True).first.wait_for()
    page.get_by_text("Download invoice").wait_for()
    assert "560001" in page.locator(".order").first.inner_text()
    click("Genie" if width == 1366 else "Ask Genie")
    order()
    assert not errors, errors
    print("PASS re-login and new preview", width)
    page.close()


if __name__ == "__main__":
    with server() as (h, path), sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        for width in (1366, 390):
            check(browser, str(h.base_url), width, path)
        browser.close()
