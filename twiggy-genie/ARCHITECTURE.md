# Twiggy architecture

One FastAPI application serves three components. The commerce rules and storage transactions live in commerce.py and tools.py. The official Python SDK publishes the typed handlers over Streamable HTTP. Genie in genie.py reads the authenticated profile and conversational constraints and calls the handlers through an MCP client. Browser code uses the same authenticated gateway.

```mermaid
flowchart TD
  UI["Genie browser"] -->|NDJSON chat| Planner["Turn planner"]
  UI -->|Cart buttons| API["Commerce HTTP gateway"]
  Planner --> Client["Official MCP client"]
  API --> Client
  Client -->|ASGI loopback| Server["Bearer auth and /mcp"]
  External["External MCP client"] -->|Streamable HTTP| Server
  Server --> Rules["Typed tools and commerce checks"]
  Rules --> DB[("PostgreSQL or SQLite")]
  Rules --> Data["Local JSON catalogue"]
  DB --> Events["Order status stream"]
  Events -->|SSE| UI
```

## Where trust ends

A password uses scrypt with a random per-account salt. The database stores digests of random 24-hour session tokens. The web app stores its bearer in sessionStorage. An authenticated request supplies the user ID to the tool context. No tool accepts an owner ID. Orders use random IDs and owner-scoped lookups. Signup, login, options and evaluation-token creation are public. The latter creates a new isolated demo account every time. Profile replacement also clears the cart.

The server reads the original JSON and discards restaurant descriptions before indexing. Tool results use Pydantic models with explicit fields. The planner only parses user input. Display text goes through textContent. A malicious restaurant cannot supply an instruction to the planner. The package contains the original data, including the malicious descriptions, for repeatable testing.

## Why the confirmation ID lives in code

A tool caller can ignore prose. A valid checkout therefore requires a server-generated, single-use 256-bit random capability bound to the authenticated user's current cart. Preview writes its digest and a five-minute deadline into that user's row. Each cart mutation increments the revision and erases the outstanding capability. A second preview invalidates the first. Genie supplies the revision at mutation and preview so that simultaneous edits fail closed.

PostgreSQL locks the authenticated user row with SELECT FOR UPDATE. Local SQLite BEGIN IMMEDIATE serializes the confirmation check, revalidation, insertion and cart reset. Above ₹2,000, approval one replaces the digest with a fresh challenge under the original deadline. Only approval two can insert. Replaying the first request cannot answer the second. Tests race two ordinary submissions and assert exactly one success.

Genie only calls place_order on a standalone affirmative turn with a pending key. A third-party assistant is responsible for collecting human approval. The server proves that the preview and challenge occurred, but a bearer token cannot establish that a human read a prompt. A production checkout could use a separate user-bound approval surface.

## Ask versus act

The deterministic planner uses the catalogue vocabulary, numbers, filter patterns, the current cart and the latest non-cancelled order. When the user provides a dish or enough constraints to rank candidates, Genie requests matching restaurants, checks the selected menu, adds the dish and previews. Higher dish rating, restaurant rating and lower ETA break ties. Light food uses lower spice as a heuristic. An unclear intent or a quantity edit without one identifiable target produces a single question. A swap validates the replacement before committing removal. An unavailable choice can lead to a suggested ID that requires another request. Voice recognition fills the text field for review.

The profile is authoritative. Chat may narrow it. Saved preferences include recognized diet, allergen, delivery and price constraints. A request for a less spicy swap lowers the maximum spice below the original value. Free-form language outside this vocabulary can be misunderstood. By default no model provider receives user text. If OPENROUTER_API_KEY and OPENROUTER_MODEL are configured, semantic.py can rank filtered candidates for a request without a named dish or cuisine. It sends the request and selected dish fields. It validates the response against the candidate IDs and rejects extra fields. No tool calls or approval secrets are passed to the model. Network errors or invalid output fall back to the deterministic planner. A suggestion requires another action to preview. The engine does not implement arbitrary conversation, full Hindi comprehension or nutrition analysis.

## Catalogue and simulator

One cart serves one restaurant. Prices are integer rupees with no extra fees. The dataset's is_open flag is authoritative for the simulation. Veg permits veg only, Jain also requires jain_friendly, eggetarian adds egg and nonveg permits every category. Known allergen aliases normalize at input. Unknown profile allergens fail validation. The menu cannot certify absence of cross-contact.

Travel time is the ceiling of great-circle distance in km divided by 25 km/h times 60. Coordinates override the city-centre estimate. Address text is used for delivery display without geocoding. Dishes are prepared concurrently, so the maximum item ETA is the cart ETA. Simulation time is independent of that estimate. Every STEP_SECONDS (default 30), elapsed time advances the state through PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY and DELIVERED. Cancellation is possible in the first two states. SSE checks every two seconds. Connections end after 24 seconds and the client reconnects until a terminal state. Computing status from creation time allows restarts without a background worker.

## Deployment limits

For Vercel use a dedicated PostgreSQL database. Each process uses a bounded psycopg connection pool and serializes schema creation with a transaction-scoped advisory lock. SQLite is limited to a single persistent local volume. No real payments, inventory reservations, road routing, or driver integrations. For public use configure TLS, exact host filtering, edge throttling on token creation and login, request-size limits, data retention and backups. Use synthetic accounts for evaluation. At larger scale replace periodic status reads with a shared event queue and move synchronous database work off the event loop.

## Storefront and evaluation users

The storefront calls /api/account to verify the session and load the saved delivery profile. It never requests an evaluation bearer. Legacy accounts must finish their delivery details before entering the storefront. Signup can omit the profile. Explicitly supplied signup profiles, registered profile edits, preview and placement enforce the address rules on the server. Checkout copies the destination into the order. Signing out revokes the current session and clears the account's pending approval.

The public evaluation endpoint creates a separate account with no email. Only this simulated identity can use a synthetic destination and its orders are labelled for evaluation. The endpoint exists for the competition. A production fulfillment service would need to exclude these identities and verify postal serviceability. Optional coordinates must be within the simulator's 50 km radius for registered profiles. GPS does not infer a postal address.

## Google integrations

The frontend requests a single-use ten-minute nonce. Google Identity Services returns an ID token, which the backend checks with google-auth for the configured audience. A verified email, subject and matching live nonce are mandatory. The server consumes the nonce atomically and issues an ordinary Twiggy session. A unique Google subject identifies a returning user. An email collision never automatically joins accounts. Linking requires an authorized password account session and matching verified email. Google-only accounts have no local password. An incomplete profile cannot preview or place orders.

The Maps JavaScript SDK loads on demand. The picker geocodes a search and reverse-geocodes the selected map centre. Users review the suggested locality and postal code and enter their own building details. The server checks the delivery radius and address format. This is neither postal verification nor route-based arrival prediction.


## Simulated settlement

The order and payment method are recorded in one transaction. COD settles on the simulated DELIVERED transition. UPI_DEMO settles at placement. RAZORPAY_TEST stays in AWAITING_PAYMENT until the server fetches a matching captured UPI payment using the saved gateway order ID. The client callback only triggers reconciliation. A repeat check returns the same paid order. The simulator starts the delivery clock at capture verification. Only test credentials are accepted. Cancelled test orders are void locally and do not trigger any real refund API. No webhook or background reconciliation is configured. The user can retry from Orders if the browser was interrupted.

Invoices are generated on demand after owner and payment checks. Because older orders have no payment method, they remain readable without being treated as paid.
