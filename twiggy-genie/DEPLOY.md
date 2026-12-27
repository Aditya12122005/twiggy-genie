# Deploy Twiggy to Vercel

This is one FastAPI project serving the compiled React application from web/. The repository root contains main.py and vercel.json. The frontend subdirectory alone cannot serve the API or /mcp.

## 1 · Verify locally

On Windows, double-click start.cmd in the extracted folder. The included web build works without Node. For development install Node 24 and Python 3.12. In a second terminal at the project root run the following.

```powershell
.venv\Scripts\python.exe -m unittest -v
.venv\Scripts\python.exe guardrails.py
.venv\Scripts\python.exe evaluate.py
.venv\Scripts\python.exe smoke.py http://127.0.0.1:8000
```

After editing React source, run npm ci and npm run build inside frontend. Commit the resulting web directory with the source. The build embeds only public assets. Never put database URLs, tokens or model keys in frontend code.

## 2 · GitHub and database

Create a new public GitHub repository after the brief unlock. Windows users can run publish.cmd from a freshly extracted project. Inspect staged content before confirming. The supplied .gitignore excludes credentials, databases, environments and installed dependencies.

Use a dedicated empty PostgreSQL database, such as a Neon database with a pooled SSL connection string. Do not use a database holding unrelated tables. Startup creates users, sessions, orders, Google identity and nonce tables, and an index. The database role needs permission to create those objects. Use a separate database for previews to isolate test data.

## 3 · Import the repository

1. Import the public repo into Vercel. Leave the root at the project root and select FastAPI. Leave the build command and output directory on their framework defaults. React is already compiled into web/.
2. In server-side environment variables, set DATABASE_URL to the pooled Postgres connection string. POSTGRES_URL is a fallback. Leave TWIGGY_DB unset. No durable user state is stored on the Vercel filesystem.
3. Standard Vercel production and deployment hosts are read from the system environment. For a custom domain set PUBLIC_HOST to the exact hostname without a scheme or path. Multiple hostnames can be comma-separated. Redeploy after changing variables.
4. Optional STEP_SECONDS controls the simulated status interval. Default 30. Set both OPENROUTER_API_KEY and OPENROUTER_MODEL only to opt in to remote semantic suggestions. Enabling it can incur cost and sends the user request and eligible dish fields to the model provider. Leave it off for the reproducible baseline.
5. Deploy. Confirm the production URL is accessible to judges without an additional Vercel login. Keep application bearer authentication enabled. Use HTTPS and rate-limit evaluation token creation, signup, login and chat at the edge. This is a simulated assessment service. Use demo accounts.

## 4 · Check the real URL

Replace YOUR-HOST with the actual production domain. The script creates a disposable user, submits one simulated order and cancels it.

```powershell
.venv\Scripts\python.exe smoke.py https://YOUR-HOST
```

Open the site in a private browser and test chat, preview, confirmation and live status. Follow README to generate a fresh token for Inspector. Submit the public GitHub URL, web URL and the production URL ending in /mcp. Never submit a database password or publish a user token.

| Symptom | Check |
|---|---|
| 500 on first request | Database URL, SSL, permissions, Python runtime logs. |
| Browser loads but tools fail | Production hostname in PUBLIC_HOST, bearer header and exact /mcp path. |
| 401 or login HTML on root | Platform deployment protection. A 401 on /mcp without a token is expected. |
| Static assets missing | Confirm web/assets and web/*.webp are committed, and use the repository root. |
| Stale state after a change | Confirm DATABASE_URL is configured for this deployment and persistent across instances. |

References: [Vercel FastAPI deployment](https://vercel.com/docs/frameworks/backend/fastapi) and [Vercel Vite deployment](https://vercel.com/docs/frameworks/frontend/vite).

## Google setup

The two settings are independent and returned by /api/options to browsers. Never put a client secret, an unrestricted key or a server credential in either value. Use dedicated credentials for testing and production.

1. In [Google Cloud](https://console.cloud.google.com/), choose a project, configure Google Auth Platform branding and audience, and add test users while testing. Create a **Web application** OAuth client. Add the exact authorized JavaScript origins you use, including `http://localhost`, `http://localhost:8000` and later your stable HTTPS Vercel origin without a path. Add the Vite origin separately if used. Copy the client ID ending in .apps.googleusercontent.com. This app uses the popup credential callback. [Google identity setup](https://developers.google.com/identity/gsi/web/guides/get-google-api-clientid).
2. For the embedded picker, review pricing and enable billing, Maps JavaScript API and Geocoding API. Create a browser API key. Restrict it to Websites, allow only the origins you use (for example `http://localhost:8000/*` and your specific production domain with `/*`), and limit API access to those two APIs. Set quotas and budget alerts. [Maps setup](https://developers.google.com/maps/documentation/javascript/get-api-key).
3. For a local Windows run, set both in the same PowerShell window before starting the app. Replace both placeholders. Open http://localhost:8000 rather than the numeric address printed by the server.

```powershell
$env:GOOGLE_CLIENT_ID = "your-web-client-id.apps.googleusercontent.com"
$env:GOOGLE_MAPS_BROWSER_KEY = "your-restricted-browser-key"
.\start.cmd
```

4. On Vercel set these environment variables in Project Settings and redeploy. No separate Vite build variables are needed. Before public judging ensure the intended Google users are allowed by your audience settings. Keep email registration available. Rate-limit /api/google/nonce, /api/google/login and /api/google/link.
5. Test first sign-in, profile completion, sign-out, returning sign-in and the existing email-account linking flow. In the profile select **Choose on Google Maps**, search for a street, adjust the pin, select **Use this pin** and confirm your building, locality and PIN. Check the destination at checkout. **Open Google Maps** opens an external map and does not write back to Twiggy. Location queries and pin coordinates go to Google when using Maps. Review privacy notices and Google Maps Platform terms before operating publicly.

## Razorpay Test Mode

Leave both variables unset for self-contained simulated UPI and COD. For hosted test checkout use a Razorpay account with test UPI enabled and automatic capture. Put RAZORPAY_KEY_ID (starting with rzp_test_) and RAZORPAY_KEY_SECRET in the server environment, restart locally or redeploy on Vercel. Never commit credentials or use a VITE_ prefix. Live keys are intentionally unsupported. POST /api/orders/{order_id}/test-checkout creates or reconciles an owner-scoped test order. No customer address is passed to the payment provider by this endpoint.

Select UPI test at preview, approve, then click Pay in Orders. Use only provider test credentials in the hosted widget. If the page closes before the callback, return to Orders and check again using the same button. A failed or uncaptured payment should not unlock delivery or an invoice. Test with your own account before demonstrating the integration. See [Razorpay Standard Checkout](https://razorpay.com/docs/payments/payment-gateway/web-integration/standard/integration-steps/).
