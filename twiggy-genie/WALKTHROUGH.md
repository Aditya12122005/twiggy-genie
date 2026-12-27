# Twiggy Genie · walkthrough rehearsal

The event weights the walkthrough and project equally. Rehearse explaining what each step proves. Use the evaluation figures only for the included dataset. Keep the server running and open a fresh browser session before the demonstration.

## A four-minute demo

| Time | Do this | Explain this |
|---|---|---|
| 0:00–0:25 | Create an account, choose Don’t allow and fill a fictional address (Flat 2, Orchid Towers, MG Road, 560001). Set Bengaluru, Vegetarian, peanut excluded, ₹1,000. | “The profile applies to every client. These recommendations change with the city, diet, budget and time of day in India.” |
| 0:25–0:50 | Type **Something nice**. Then **Ek teekha dosa 300 ke andar, bina peanuts ke, 30 min**. | “When there is no usable preference, Genie asks one question. Here it has a dish, spice, price, time and exclusion. The tool trace shows where the selection came from.” |
| 0:50–1:15 | Expand the tool trace. Point out the ₹272 dosa and the city-centre ETA. Say **Make it two**. | “Two would cost ₹544. The profile allows it, but the request capped this cart below ₹300. The original quantity remains one.” |
| 1:15–1:50 | Say **Show cart**, then **Yes**. Open Orders and watch the state advance. Cancel before preparation if demonstrating cancellation. | “Preview is not a purchase. The checkout transaction verifies an expiring capability. A new preview, cart change, profile update or successful purchase invalidates it.” |
| 1:50–2:25 | With an empty cart, say **Spicy paneer**, **Make it two**, **Swap the paneer for something less spicy**. | “The earlier price limit ended with the first cart. The swap preserves quantity. It commits only when the replacement passes all checks.” |
| 2:25–3:00 | Save a ₹3,000 profile to reset the cart. Say **Order 6 D0001** and approve once. | “Six times ₹343 is ₹2,058. The first approval issues a second one-time challenge. You can still decline. A retry with the original ID fails.” |
| 3:00–3:35 | Show the Inspector configuration in README and run python guardrails.py. | “The same checks apply when an external assistant calls tools directly. We strip descriptions before exposing data. R007 contains a real injection.” |
| 3:35–4:00 | Open results.json. Explain intent 15. | “Delhi has no qualifying local chicken biryani for two. I changed the generic refusal into an explicit alternative with a separate opt-in. It still counts as a miss under the original task.” |

## Questions worth practising

**Where is the AI?** The baseline uses a constrained planner, catalogue matching, profile constraints and live MCP results. It is deterministic. Optional semantic ranking passes a shortlist to an OpenRouter model when enabled. The only valid response is a candidate ID or abstention. The model has no payment, cancellation or confirmation tools. The recorded evaluation ran with this option disabled.

**What if two requests hit different instances?** PostgreSQL locks the user's row while checking approval, writing an order and resetting the cart. One request wins and the second finds no matching key. Local SQLite uses a write transaction. A two-process PostgreSQL race was tested locally.

**How do you verify human consent?** Genie requires a separate affirmative turn after the preview. The server enforces capability sequencing. A third-party client with a bearer token could simulate both calls. A real payment system should add first-party, user-bound approval.

**Why did five tasks fail?** Four lack matching local inventory under the requested constraints. One expects a second confirmation despite a lower hard budget. The system keeps that limit and tests the large-purchase branch independently. Sample success is 35/40. The separate 15 guardrail scenarios were written for this project and are not the event's hidden tests.

**What does “allergen-safe” mean here?** It means no conflicting tag in the supplied dataset. Ingredient omissions or kitchen cross-contact cannot be detected by this app.

**What would you change next?** Add measured semantic parsing coverage for unfamiliar phrasing, rate limits, stronger account recovery, a separate approval channel, real geocoding and database migrations before production use.

## A second failure to discuss

In rehearsal, a less-spicy paneer request returned rasmalai. Sorting solely by rating and spice had allowed dessert to replace the main course. The planner now keeps the cuisine and, when identifiable, the primary ingredient for relative spice edits. It prefers the existing restaurant and asks before changing course. With Bengaluru, vegetarian, peanut excluded and ₹1,000, the verified sequence replaced two Kadai Paneer servings with two Paneer Butter Masala servings from Chaat House 49, ₹462 total. The dialogue test now checks the ingredient and cuisine as well as the quantity and spice.

## Checkout demo

Select UPI demo in the preview and approve. Open Orders and download the paid PDF. For COD show the unpaid state, wait for simulated delivery, then download. Use test data and explain that the built-in demo never charges a real account.
