import os

from playwright.sync_api import sync_playwright

from evaluate import server

os.environ.update(
    GOOGLE_CLIENT_ID="test-client", GOOGLE_MAPS_BROWSER_KEY="test-browser-key"
)
with server() as (h, _), sync_playwright() as pw:
    b = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
    for width in (390, 1366):
        p = b.new_page(viewport={"width": width, "height": 800})
        errors = []
        p.on("pageerror", lambda e, errors=errors: errors.append(str(e)))
        p.set_default_timeout(5000)
        p.route(
            "https://accounts.google.com/gsi/client",
            lambda r: r.fulfill(
                content_type="text/javascript",
                body="""window.google={accounts:{id:{initialize:o=>window.cb=o.callback,renderButton:el=>{const btn=document.createElement('button');btn.innerText='Mock Google';btn.onclick=()=>window.cb({credential:'invalid'});el.appendChild(btn)}}}}""",
            ),
        )
        p.route(
            "https://maps.googleapis.com/**",
            lambda r: r.fulfill(
                content_type="text/javascript",
                body="""google.maps={Map:class {constructor(el,opts){this.c=opts.center}getCenter(){return {toJSON:()=>this.c}}setCenter(p){this.c=p}setZoom(z){}},Geocoder:class{async geocode(q){return {results:[{formatted_address:'MG Road',geometry:{location:{toJSON:()=>({lat:12.973,lng:77.61})}},address_components:[{types:['postal_code'],long_name:'560001'},{types:['sublocality_level_1'],long_name:'MG Road'}]}]}}}}""",
            ),
        )
        p.goto(str(h.base_url))

        def click(t, p=p):
            p.get_by_role("button", name=t, exact=True).click()

        click("Mock Google")
        p.locator(".googleArea [role=status]").wait_for()
        click("Create account")
        p.locator("[name=email]").fill(f"user{width}@example.org")
        p.locator("[name=password]").fill("testing12345")
        click("Create account")
        p.get_by_role("button", name="Don’t allow").click()
        click("Choose on Google Maps")
        p.get_by_label("Search Google Maps").fill("MG Road")
        click("Find on map")
        p.get_by_text("MG Road", exact=True).wait_for()
        click("Use this pin")
        assert p.locator("[name=pincode]").input_value() == "560001"
        assert p.locator("[name=locality]").input_value() == "MG Road"
        assert p.locator("[name=lat]").input_value() == "12.973000"
        assert p.evaluate("document.documentElement.scrollWidth") == width
        assert not errors, errors
        print("PASS mock login error, map search and pin", width)
