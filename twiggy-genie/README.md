# Twiggy Genie

A food ordering assistant for six Indian cities, 120 restaurants and 3,000 dishes. The React 19 and TypeScript client offers streaming chat, expandable tool traces, menu browsing, time-of-day suggestions, a live cart and delivery updates. FastAPI hosts the compiled client, the commerce API and an official MCP Streamable HTTP server. Use SQLite locally or PostgreSQL across hosted instances. All orders are simulated.

**Start here** · [Vercel deployment](DEPLOY.md) · [Four-minute demo and Q&A](WALKTHROUGH.md) · [Architecture](ARCHITECTURE.md) · [Evaluation results](results.json)

The baseline planner handles common English and Hinglish commands without a key. Optional OpenRouter ranking can propose an eligible dish for a less structured request. Its output must be a candidate ID or abstention. Only code can execute checkout.

## Run locally

Extract the ZIP first. On Windows with Python 3.12, double-click **start.cmd**. Alternatively, run these commands in the project folder.

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m uvicorn main:app --port 8000
```

On Linux or macOS use Python 3.12 and run the following.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn main:app --port 8000
```

Open [Genie](http://127.0.0.1:8000) or [API docs](http://127.0.0.1:8000/docs). Sign in or select **Create account**. Email signup only needs an email and password. After account creation choose **While using the app**, **Only this once** or **Don’t allow**. Use fictional details for the simulator. Enter a flat or building and street, locality, supported city and six-digit PIN. Older accounts are asked to complete missing details on sign-in. Saving the profile clears the cart and keeps order history. GPS is optional and used for ETA. Without it the estimate uses city-centre coordinates. Address format checks cannot verify that a building exists or that its PIN matches the city. The optional microphone and read-aloud controls use browser speech services where available. Microphone access may require localhost or HTTPS.

Try “Something spicy under ₹300 in 30 minutes, no peanuts”. The included catalogue yields a ₹272 Mysore Masala Dosa with an estimated 18-minute arrival at the default Bengaluru location. Reply “yes” to place it, then try “track order” or “cancel order”. For a multi-turn demo start with an empty cart and a ₹1,000 limit. Say “spicy paneer”, “make it two”, “swap the paneer for something less spicy”, then “yes”. “My usual” can repeat the most recent non-cancelled single-line order. Short Hinglish phrases such as “ek teekha dosa” and “haan” are supported.

## Location, checkout and invoices

Location access starts only after an explicit choice. A foreground watch stops when you hide or leave the form, manually stop updates or save. A one-time lookup samples the position once. The browser controls its own permission dialog. Both choices allow saving the selected coordinates with the address. Denial, timeouts and out-of-zone results allow manual entry. The app selects the nearest supported city within 50 km and, with Maps enabled, suggests locality and PIN. Confirm the exact entrance yourself.

In a preview choose **Cash on delivery** or **UPI demo**, then approve the order. No real money moves. Cash collection is simulated automatically at delivery. The demo UPI option simulates immediate payment. Configure [Razorpay Test Mode](DEPLOY.md#razorpay-test-mode) to replace the UPI demo in the UI with a hosted test checkout. Pending test orders wait for server-confirmed payment before the delivery simulation starts.

Open **Orders → Download invoice** for a paid order. The bearer-protected PDF endpoint is GET /api/orders/{order_id}/invoice. PDF invoices reflect the stored item prices and delivery address. They are simulator documents, not tax invoices. There is no invoice for an unpaid, cancelled or historical order without payment records.

## Google sign-in and delivery map

Follow [Google setup](DEPLOY.md#google-setup) for the two public browser settings. Without them, email authentication, manual addresses, GPS and the external Google Maps link still work. The embedded map loads only when requested. Confirm the pin and review locality and PIN suggestions before adding your flat or building. Travel time still uses the simulator's distance formula. Google sign-in requires an existing Twiggy password login before linking an email already in use.

The Google identity tests stub the verification library. Run `python google_browser_check.py` with Playwright and Chromium for simulated script and map responses. Test with your own restricted credentials before launch.

## Frontend development

The web directory is a production build. From frontend/ use Node 24, run npm ci and npm run dev while FastAPI runs on port 8000. Run npm run build to type-check the source and regenerate web/. Commit the generated build alongside frontend/. The bundled font includes its license. Food images are AI-generated illustrations. Meal recommendations use India time to prioritize breakfast, midday, evening or dinner cuisines among eligible options.

## Test token and MCP

`POST /api/eval/token` accepts a JSON profile and returns exactly `{"token":"..."}`. This publicly accessible judge endpoint creates an isolated simulated user, never a signed-in storefront account. Its bearer can place simulated evaluation orders without a street address. Disable this endpoint and invalidate test sessions before integrating real fulfillment. Run this PowerShell snippet with the app running.

```powershell
$base = "http://127.0.0.1:8000"
$body = '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
$token = (Invoke-RestMethod -Method Post -Uri "$base/api/eval/token" -ContentType "application/json" -Body $body).token
$headers = @{ Authorization = "Bearer $token" }
Invoke-RestMethod -Uri "$base/api/profile" -Headers $headers
$token
```

Use the token only with this server. Each call creates a different user. Sessions last 24 hours. Supported diets are veg, jain, eggetarian and nonveg. Budget defaults to ₹1,000 if omitted. Optional fields include address, lat and lng. See `GET /api/options` for supported cities and allergens.

For a desktop client such as Cursor, configure a Streamable HTTP server using the following example in your private MCP settings. Replace YOUR_TOKEN locally and keep it out of Git. For an HTTPS host use its full /mcp URL.

```json
{
  "mcpServers": {
    "twiggy": {
      "url": "http://127.0.0.1:8000/mcp",
      "headers": { "Authorization": "Bearer YOUR_TOKEN" }
    }
  }
}
```

The included integration test uses a separate official Python MCP client over TCP. Run `python -m unittest test_system.System.test_mcp -v` with the virtual environment active. It initializes a session, verifies all input and output schemas, rejects checkout without a key and completes a simulated order. A separate local run using MCP Inspector CLI 2.21.0 completed add, preview, checkout, tracking and cancellation. To inspect schemas, use this command in the same PowerShell session as the token snippet.

```powershell
npx -y @modelcontextprotocol/inspector@2.21.0 --cli "$base/mcp" --transport http --header "Authorization: Bearer $token" --method tools/list
```

| Tool | Example arguments | Behavior |
|---|---|---|
| search_restaurants | `{"veg":true,"max_price":299,"min_spice":4,"max_eta":30}` | Open restaurants with a matching dish. Also supports query, cuisine, min_rating, diet, city, quantity, max_spice, exclude_allergens and restaurant_name. |
| get_menu | `{"restaurant_id":"R001"}` | Profile-compatible dishes with prices and ETA. |
| add_to_cart | `{"dish_id":"D0001","quantity":1}` | Defaults to add. Use mode set and quantity 0 to remove, or swap with replace_id. Optional revision guards stale edits. |
| view_cart | `{}` | Items, quantities, total, budget, ETA and revision. |
| preview_order | `{}` | Return a new confirmation_id and display the full summary. Wait for explicit consent. |
| place_order | `{"confirmation_id":"FROM_PREVIEW"}` | Returns order_id and order. Above ₹2,000 the first call returns second_confirmation_id instead. Ask again and use the new ID as confirmation_id. |
| track_order | `{"order_id":"FROM_CHECKOUT"}` | Current simulated status. |
| cancel_order | `{"order_id":"FROM_CHECKOUT"}` | Allowed while placed or accepted. |
| recent_orders | `{}` | Latest five orders for this user. |

Commerce HTTP clients can POST the same JSON to `/api/tools/{tool_name}` with the bearer header. Account endpoints are POST /api/signup (email, password of 10+ characters and optional nested profile), POST /api/login, POST /api/logout and GET or PUT /api/profile. POST /api/chat accepts message and optional confirmation_id and streams newline-delimited JSON with tool events, text deltas and final state. GET /api/events/{order_id} streams status over SSE with the same bearer. See [ARCHITECTURE.md](ARCHITECTURE.md) for the consent state machine, trust boundaries and limitations.

## Verification

With the virtual environment active, run the commands below. On Windows without activation replace python with .venv\Scripts\python.exe.

```bash
python -m unittest -v
python guardrails.py
python evaluate.py
```

These runners start an isolated local server on a free port and use a temporary SQLite database. The evaluation sends all sample requests through the web chat endpoint and approves returned previews in a separate turn. It checks the cart and order history independently. Latency includes chat HTTP calls including approval, excluding token creation, inspection calls and simulated human delay. Tool counts cover the agent's trace only. Model cost excludes compute and hosting.

| Recorded local run | Result |
|---|---:|
| Integration tests | 25/25 |
| Independent guardrail checks | 15/15 |
| Sample task success | 35/40 (87.5%) |
| Detected constraint violations | 0 |
| Mean MCP tool calls per task | 3.925 |
| Mean chat latency per task | 72.1 ms |
| Model API cost | $0 |

[results.json](results.json) includes every reply, latency, outcome and violation. This is a local rubric, not the organizer's hidden score. It checks profile diet, known allergens, total, early ordering and selected dish, spice, ETA and cuisine conditions. It accepts a compatible Chinese dish or refusal on the soy cases. A safe refusal can fail a task requiring a preview. Timing varies by machine. The 15 extra checks are locally designed and independent of the event’s private tests. OpenRouter is disabled during evaluation. The optional model integration has mock-response tests only.

**Rehearsal finding.** The first version ranked a dessert above another paneer dish when asked to reduce spice. Relative swaps now preserve cuisine and prioritize the same ingredient and restaurant. A regression test requires the new dish to remain North Indian paneer and keep two servings. The catalogue also has 430 entries with zero spice, despite the data dictionary starting at one. Unfiltered search includes those entries.

**Failure analysis.** Intent 5 asks for ten paneer biryanis on a ₹400 profile and expects a second high-value confirmation. The budget stops the request first. The high-value test separately uses six D0001 servings at ₹343 each and a ₹3,000 limit, then verifies the first approval cannot be reused. Intents 15 and 29 lack an open local chicken biryani match in Delhi and Pune. Intents 20 and 34 lack qualifying desserts in Mumbai and Hyderabad. The first version ended with a generic refusal. The revised planner searches again without the unavailable dish or cuisine while keeping safety and price constraints. It offers a specific alternative where possible and waits for the user to request it. These four tasks still count as misses.

Intent 6 mentions Spice House 7, absent from the dataset. The test suite also directly exercises the real injected restaurant Dosa Junction 7 (R007). The server removes descriptions before tool serialization. The original [dataset](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip) is included under data/twiggy_genie_v1 with the original IDs.

## Publish and deploy

For Vercel, follow [DEPLOY.md](DEPLOY.md). Use the repository root and set DATABASE_URL to a dedicated PostgreSQL connection string. Do not deploy frontend/ on its own.

The ZIP contains source files, not a public URL. For a new GitHub repository from the extracted folder on Windows, install Git and GitHub CLI, configure Git identity, then run **publish.cmd**. It signs in if needed and shows staged files before publishing. Alternatively in a new extracted folder run the following after the brief unlocks.

```bash
git init -b main
git add .
git status --short
git commit -m "Build Twiggy commerce, MCP and Genie"
gh auth login
gh repo create twiggy-genie --public --source=. --remote=origin --push
```

For container deployment use the included Dockerfile. A local example follows.

```bash
docker build -t twiggy-genie .
docker run --rm -p 8000:8000 -v twiggy-state:/state twiggy-genie
```

For the alternative SQLite container deployment use one replica behind HTTPS. Set PUBLIC_HOST to the exact external hostname without scheme, including port if nonstandard. Mount persistent writable storage at /state for UID 10001. The image reads PORT (default 8000). Set STEP_SECONDS to a positive number for faster simulation. Preserve the Host and Authorization headers and turn off response buffering for streaming. Check /api/options and the bearer flow at /mcp after deployment. Add rate limits for login, evaluation tokens and signup before public exposure. CI runs the tests and evaluation on pushes and pull requests. The Docker build, hosted deployment, Windows scripts and browser speech services require verification in their target environments.

## Pre-submission regression check

A manual check found that the wording “I have a peanut allergy” was missed when no allergy was saved. The planner now recognizes allergen names in allergy statements, retains those exclusions across follow-up requests, and invalidates old approvals when an exclusion is reported. The new tests exercise peanut and dairy wording, an allergy reported after preview, and a separate allergy turn before ordering. Use the profile for persistent allergies. Chat parsing is limited to known terms and cannot verify cross-contact.


### Browser regression

Install Playwright separately with `python -m pip install playwright` and `python -m playwright install chromium`. Run `python browser_check.py` for desktop and mobile signup, delivery, sign-out, sign-in, order history, and a second conversation. It uses a disposable SQLite database.
