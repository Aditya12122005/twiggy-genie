import { PaymentChoice, PaymentStatus, type Method } from "./Payments";
import { Receipt, Countdown } from "./Receipt";
import { FoodArt, Dialog, EmptyBag, short } from "./Visuals";
import { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  MapPin,
  ChevronDown,
  Sparkles,
  Compass,
  ReceiptText,
  UserRound,
  ShoppingBag,
  ArrowUp,
  Mic,
  Clock3,
  Star,
  Plus,
  Minus,
  Leaf,
  Flame,
  ArrowRight,
  ArrowLeft,
  ShieldCheck,
  SlidersHorizontal,
  Check,
  Search,
  Volume2,
  VolumeX,
  Bike,
  RotateCcw,
  ChevronRight,
  AudioLines,
  Trash2,
  Utensils,
  Wallet,
  Dessert,
  LoaderCircle,
} from "lucide-react";
import "@fontsource-variable/plus-jakarta-sans";
import {
  request,
  lines,
  tool,
  diets,
  base,
  init,
  json,
  type Options,
  type Profile,
  type Dish,
  type Result,
  type Order,
  type Cart,
  type ChatEvent,
} from "./api";
import { ProfileForm } from "./ProfileForm";
import "./style.css";
import "./ordering.css";
type Start = Awaited<ReturnType<typeof init>>;
type Msg = {
  by: "me" | "genie";
  text: string;
  steps: ChatEvent[];
  kind?: string;
  checks?: ChatEvent["checks"];
  receipt?: ChatEvent["receipt"];
  alternative?: string;
};
const pages = ["Genie", "Explore", "Orders"],
  icons = [Sparkles, Compass, ReceiptText];
const stages = [
  "PLACED",
  "ACCEPTED",
  "PREPARING",
  "OUT_FOR_DELIVERY",
  "DELIVERED",
];
const pretty = (s: string) =>
  s[0] + s.slice(1).toLowerCase().replaceAll("_", " ");

const sum = (c: Cart) => c.items.reduce((n, x) => n + x.quantity, 0);
const hour = Number(
  new Date().toLocaleTimeString("en-GB", {
    hour: "2-digit",
    timeZone: "Asia/Kolkata",
    hourCycle: "h23",
  }),
);
const meal =
  hour < 6
    ? "late-night"
    : hour < 11
      ? "breakfast"
      : hour < 16
        ? "lunch"
        : hour < 19
          ? "evening"
          : "dinner";
const priority =
  hour < 11
    ? ["South Indian", "Healthy", "Street Food"]
    : hour >= 16 && hour < 19
      ? ["Street Food", "Chinese", "Desserts"]
      : ["North Indian", "Biryani", "Chinese", "South Indian"];
const Voice =
  (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
function App({ data }: { data: Start }) {
  const [p, opts, initial, result, history] = data;
  const [method, setMethod] = useState<Method>("COD");
  const [cart, setCart] = useState(initial),
    [orders, setOrders] = useState(history.orders),
    [page, go] = useState(0),
    [messages, setMessages] = useState<Msg[]>([]),
    [input, type] = useState(""),
    [pending, approve] = useState(""),
    [busy, lock] = useState(false),
    [modal, show] = useState(""),
    [error, fail] = useState(""),
    [voice, speak] = useState(false),
    [listening, listen] = useState(false),
    [query, search] = useState(""),
    [filter, select] = useState("All"),
    [restaurants, setResults] = useState(result.restaurants),
    [menu, setMenu] = useState<Dish[]>([]),
    [selected, choose] = useState<Dish>(),
    [catalog, refresh] = useState(result.restaurants),
    [fast, setFast] = useState(false),
    [affordable, setAffordable] = useState(false),
    [topRated, setTopRated] = useState(false),
    [sortBy, sort] = useState("Top picks"),
    [deadline, expires] = useState(0),
    [expired, markExpired] = useState(false),
    [offset, shift] = useState(0);
  const thread = useRef<HTMLDivElement>(null),
    composer = useRef<HTMLInputElement>(null);
  const picks = [...catalog]
    .sort(
      (a, b) =>
        ((priority.indexOf(a.cuisine) + 10) % 10) -
        ((priority.indexOf(b.cuisine) + 10) % 10),
    )
    .filter((r, i, arr) => i === arr.findIndex((x) => x.cuisine === r.cuisine));
  const shown = Array.from(
    { length: Math.min(3, picks.length) },
    (_, i) => picks[(offset + i) % picks.length],
  );
  const close = () => show("");
  const active = orders
    .filter((o) => stages.slice(0, 4).includes(o.status))
    .map((o) => o.order_id)
    .join(",");
  useEffect(() => {
    let node = thread.current;
    if (node) node.scrollTop = node.scrollHeight;
  }, [messages, page, pending, busy, cart.revision]);
  useEffect(() => {
    if (!error) return;
    const timer = setTimeout(() => fail(""), 5200);
    return () => clearTimeout(timer);
  }, [error]);
  useEffect(() => {
    if (!active) return;
    const control = new AbortController();
    async function watch(id: string) {
      let last = orders.find((o) => o.order_id === id)?.status;
      while (!control.signal.aborted) {
        try {
          await lines(
            await request("events/" + id, undefined, "GET", control.signal),
            (line) => {
              if (!line.startsWith("data: ")) return;
              const state = line.slice(6).trim();
              if (last === state) return;
              last = state;
              setOrders((old) =>
                old.map((o) =>
                  o.order_id === id
                    ? {
                        ...o,
                        status: state,
                        payment_status:
                          o.payment_method === "LEGACY"
                            ? o.payment_status
                            : state === "DELIVERED"
                              ? "PAID"
                              : state === "CANCELLED"
                                ? o.payment_method !== "UPI_DEMO"
                                  ? "VOID"
                                  : "REFUNDED"
                                : o.payment_status,
                      }
                    : o,
                ),
              );
              setMessages((old) =>
                old.length
                  ? [
                      ...old,
                      {
                        by: "genie",
                        steps: [],
                        text: "Order #" + id.slice(-5) + " · " + pretty(state),
                      },
                    ]
                  : old,
              );
            },
          );
        } catch {
          if (control.signal.aborted) return;
        }
        if (last === "DELIVERED" || last === "CANCELLED") return;
        await new Promise((r) => setTimeout(r, 1200));
      }
    }
    active.split(",").forEach(watch);
    return () => control.abort();
  }, [active]);
  useEffect(() => {
    if (page !== 1) return;
    let stale = false;
    const timer = setTimeout(
      () =>
        tool<Result>("search_restaurants", {
          query: query.trim(),
          max_eta: fast ? 30 : undefined,
          max_price: affordable ? 249 : undefined,
          min_rating: topRated ? 4.5 : 0,
          cuisine: filter === "All" ? "" : filter,
        })
          .then((r) => {
            if (!stale) setResults(r.restaurants);
          })
          .catch((e) => fail(e.message)),
      180,
    );
    return () => {
      stale = true;
      clearTimeout(timer);
    };
  }, [
    page,
    query,
    filter,
    fast,
    affordable,
    topRated,
    cart.revision,
    cart.exclusions.join(","),
  ]);
  useEffect(() => {
    let here = true;
    tool<Result>("search_restaurants")
      .then((r) => {
        if (here) refresh(r.restaurants);
      })
      .catch((e) => fail(e.message));
    return () => {
      here = false;
    };
  }, [cart.revision, cart.exclusions.join(",")]);
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [page]);
  const visible = [...restaurants].sort((a, b) =>
    sortBy === "Fastest"
      ? a.best_match.eta_minutes - b.best_match.eta_minutes
      : sortBy === "Lowest price"
        ? a.best_match.price - b.best_match.price
        : sortBy === "Restaurant rating"
          ? b.rating - a.rating
          : 0,
  );
  function resetFilters() {
    setFast(false);
    setAffordable(false);
    setTopRated(false);
    select("All");
    sort("Top picks");
    search("");
  }
  const expiry = () => {
    approve("");
    markExpired(true);
  };
  const canReview = !!cart.items.length && !cart.conflicts.length;
  const expireSoon = pending && deadline > 0;

  async function run(fn: () => Promise<void>) {
    if (busy) return;
    lock(true);
    fail("");
    try {
      await fn();
    } catch (e) {
      fail((e as Error).message);
      try {
        setCart(await tool<Cart>("view_cart"));
      } catch {}
    } finally {
      lock(false);
    }
  }
  function send(text: string) {
    if (!text.trim() || busy) return;
    const key = pending;
    markExpired(false);
    close();
    go(0);
    type("");
    approve("");
    let msg: Msg = { by: "genie", text: "", steps: [] };
    setMessages((old) => [...old, { by: "me", text, steps: [] }, msg]);
    run(async () => {
      try {
        await lines(
          await request("chat", {
            message: text,
            confirmation_id: key || null,
            payment_method: method,
          }),
          (s) => {
            const e: ChatEvent = JSON.parse(s);
            msg = {
              ...msg,
              text: msg.text + (e.delta || ""),
              steps: e.tool
                ? [...msg.steps, e]
                : e.outcome
                  ? msg.steps.map((step, n) =>
                      n === msg.steps.length - 1 ? { ...step, ...e } : step,
                    )
                  : msg.steps,
              kind: e.kind || msg.kind,
              receipt: e.receipt || msg.receipt,
              checks: e.checks || msg.checks,
              alternative: e.alternative || msg.alternative,
            };
            if (e.receipt) setMethod("COD");
            if (e.receipt)
              expires(
                Date.now() / 1000 + e.receipt.expires - e.receipt.server_time,
              );
            if (e.confirmation_id) approve(e.confirmation_id);
            setMessages((old) => {
              const index =
                old.indexOf(old.findLast((x) => x.by === "me")!) + 1;
              return old.map((v, i) => (i === index ? msg : v));
            });
          },
        );
        if (msg.kind === "placed" && method === "RAZORPAY_TEST") go(2);
        if (voice && msg.text)
          speechSynthesis.speak(new SpeechSynthesisUtterance(msg.text));
        setCart(await tool<Cart>("view_cart"));
        if (["placed", "status"].includes(msg.kind || ""))
          setOrders((await tool<{ orders: Order[] }>("recent_orders")).orders);
      } catch (e) {
        setMessages((old) =>
          old.map((m) =>
            m === msg
              ? {
                  ...m,
                  text: "I lost the connection. Please check your orders before retrying.",
                }
              : m,
          ),
        );
        throw e;
      }
    });
  }
  function edit(d: Dish, n: number, mode = "add") {
    run(async () => {
      const c = await tool<Cart>("add_to_cart", {
        dish_id: d.id,
        quantity: n,
        mode,
        revision: cart.revision,
      });
      setCart(c);
      markExpired(false);
      approve("");
      if (mode === "add") {
        show("cart");
        if (window.innerWidth > 900) {
          close();
          window.scrollTo({ top: 0, behavior: "smooth" });
        }
      }
    });
  }
  function openMenu(d: Dish) {
    run(async () => {
      setMenu(
        (
          await tool<{ dishes: Dish[] }>("get_menu", {
            restaurant_id: d.restaurant_id,
          })
        ).dishes,
      );
      choose(d);
      show("menu");
    });
  }
  function mic() {
    if (listening) return;
    const r = new Voice();
    r.lang = "en-IN";
    r.onresult = (e: any) => {
      type(e.results[0][0].transcript);
      composer.current?.focus();
    };
    r.onend = () => listen(false);
    r.onerror = () =>
      fail("Microphone unavailable. You can type your request.");
    r.start();
    listen(true);
  }
  const entry = (
    <form
      className="composer"
      onSubmit={(e) => {
        e.preventDefault();
        send(input);
      }}
    >
      <Sparkles className="accent" size={23} />
      <input
        ref={composer}
        placeholder={
          listening
            ? "Listening…"
            : messages.length
              ? "Reply to Genie…"
              : window.innerWidth < 550
                ? "Try “Spicy dosa under ₹300”"
                : "Try “Something spicy under ₹300, no peanuts”"
        }
        value={input}
        onChange={(e) => type(e.target.value)}
        maxLength={600}
        aria-label="Message Genie"
      />
      {Voice && (
        <button
          type="button"
          className="circle"
          aria-label="Voice input"
          onClick={mic}
        >
          {listening ? <AudioLines className="accent" /> : <Mic size={21} />}
        </button>
      )}
      <button
        className="send circle"
        aria-label="Send message"
        disabled={busy || !input.trim()}
      >
        {busy ? <LoaderCircle className="spin" /> : <ArrowUp />}
      </button>
    </form>
  );
  const suggestions = [
    ["Something spicy", "Something spicy under ₹" + p.budget, Flame],
    ["In 30 min", "Something within 30 minutes", Clock3],
    ["Something sweet", "A dessert", Dessert],
    ["My usual", "My usual", RotateCcw],
  ] as const;
  const prompts = (
    <div className="prompts">
      {suggestions.map(([name, t, I]) => (
        <button key={name} disabled={busy} onClick={() => send(t)}>
          <I size={16} />
          {name}
        </button>
      ))}
    </div>
  );
  function card(d: Dish) {
    return (
      <article key={d.id} className="card">
        <button
          className="photo"
          onClick={() => openMenu(d)}
          aria-label={"View " + d.restaurant_name + " menu"}
        >
          <FoodArt dish={d} />
          <span className="dishKind">
            {d.jain_friendly
              ? "Jain"
              : d.veg_type === "veg"
                ? "Veg"
                : d.veg_type === "egg"
                  ? "Egg"
                  : "Non-veg"}
          </span>
          <span className="time">
            <Clock3 size={13} />
            {d.eta_minutes} min
          </span>
        </button>
        <div className="info">
          <div className="row">
            <span
              title={d.veg_type}
              aria-label={d.veg_type}
              className={"dot " + d.veg_type}
            />
            <b className="clip" title={d.name}>
              {short(d.name)}
            </b>
            <span className="rating">
              <Star size={13} fill="currentColor" />
              {d.rating.toFixed(1)}
            </span>
          </div>
          <button className="restaurant" onClick={() => openMenu(d)}>
            {d.restaurant_name}
            <ChevronRight size={13} />
          </button>
          <div className="flavour">
            <Flame size={13} />
            {d.spice_level > 3
              ? "Spicy"
              : d.spice_level > 1
                ? "Medium"
                : "Mild"}{" "}
            · {d.cuisine}
          </div>
          <div className="row bottom">
            <b>₹{d.price}</b>
            <button className="add" disabled={busy} onClick={() => edit(d, 1)}>
              Add <Plus size={15} />
            </button>
          </div>
        </div>
      </article>
    );
  }
  const basket = (
    <div className="basket panel">
      <div className="row">
        <ShoppingBag size={23} />
        <h2>Your cart</h2>
        <span className="badge">
          {sum(cart)} {sum(cart) === 1 ? "item" : "items"}
        </span>
      </div>
      {cart.items.length ? (
        <>
          <p>{cart.items[0].restaurant_name}</p>
          {cart.items.map((d) => (
            <div key={d.id} className="line">
              <div className="row">
                <div className="thumb">
                  <FoodArt dish={d} />
                </div>
                <div>
                  <b>{d.name}</b>
                  <small>₹{d.price} each</small>
                </div>
              </div>
              {cart.conflicts.includes(d.id) && (
                <strong role="alert">
                  Remove this item · Allergen conflict
                </strong>
              )}
              <div className="row">
                <small>₹{d.price * d.quantity}</small>
                {cart.conflicts.includes(d.id) ? (
                  <button
                    className="link"
                    disabled={busy}
                    onClick={() => edit(d, 0, "set")}
                  >
                    <Trash2 size={15} />
                    Remove all
                  </button>
                ) : (
                  <div className="counter">
                    <button
                      disabled={busy}
                      aria-label="Decrease"
                      onClick={() => edit(d, d.quantity - 1, "set")}
                    >
                      {d.quantity === 1 ? <Trash2 /> : <Minus />}
                    </button>
                    {d.quantity}
                    <button
                      aria-label="Increase"
                      title={
                        cart.total + d.price > cart.budget
                          ? "Would exceed your current limit"
                          : "Increase quantity"
                      }
                      disabled={busy || cart.total + d.price > cart.budget}
                      onClick={() => edit(d, d.quantity + 1, "set")}
                    >
                      <Plus />
                    </button>
                  </div>
                )}
              </div>
            </div>
          ))}
          <div className="row total">
            Total <b>₹{cart.total}</b>
          </div>
          <progress max={cart.budget} value={cart.total} />
          <small>
            ₹{cart.budget - cart.total} left of ₹{cart.budget} ·{" "}
            {cart.eta_minutes} min
          </small>
          {cart.conflicts.length > 0 ? (
            <p className="alert">Remove the flagged items before checkout.</p>
          ) : pending ? (
            <button
              className="primary"
              disabled={busy}
              onClick={() => {
                close();
                go(0);
                thread.current?.scrollTo(0, thread.current.scrollHeight);
              }}
            >
              View confirmation <ArrowRight />
            </button>
          ) : (
            <button
              className="primary"
              disabled={busy || !canReview}
              onClick={() => send("Show cart")}
            >
              Review order <ArrowRight />
            </button>
          )}
          {canReview && (
            <button className="addMore" onClick={() => openMenu(cart.items[0])}>
              {" "}
              <Plus size={15} />
              Add from this restaurant
            </button>
          )}
        </>
      ) : (
        <div className="empty">
          <EmptyBag />
          <h3>Your cart is empty</h3>
          <p>
            Ask Genie for a recommendation
            <br />
            or add a dish to get started.
          </p>
        </div>
      )}
      <div className="safe">
        <ShieldCheck size={17} />
        You confirm before we order
      </div>
    </div>
  );
  const profile = (
    <div className="panel preferences">
      <div className="row">
        <SlidersHorizontal size={19} />
        <h3>Preferences</h3>
        <button className="link" onClick={() => show("profile")}>
          Edit
        </button>
      </div>
      <div className="row">
        <Leaf />
        Diet<b>{diets[p.diet]}</b>
      </div>
      <div className="row">
        <Wallet />
        Profile budget<b>₹{p.budget}</b>
      </div>
      <div className="row">
        <ShieldCheck />
        Allergens
        <b>{cart.exclusions.join(", ").replaceAll("_", " ") || "None set"}</b>
      </div>
    </div>
  );
  const conversation = (
    <div className="panel conversation">
      <div className="row">
        <Sparkles className="accent" />
        <h2>Genie</h2>
        <div className="grow" />
        {"speechSynthesis" in window && (
          <button
            className="circle"
            aria-label="Toggle spoken replies"
            title="Spoken replies"
            onClick={() => {
              speak(!voice);
              speechSynthesis.cancel();
            }}
          >
            {voice ? <Volume2 /> : <VolumeX />}
          </button>
        )}
        <button
          className="link"
          disabled={busy}
          onClick={() => {
            setMessages([]);
            approve("");
          }}
        >
          New chat
        </button>
      </div>
      <div className="thread" ref={thread} aria-live="polite">
        {messages.map((m, i) => (
          <div key={i} className={"message " + m.by}>
            {m.steps.length > 0 && (
              <details>
                <summary>
                  {m.steps.length} tool{" "}
                  {m.steps.length === 1 ? "call" : "calls"} ·{" "}
                  {m.steps.some((step) => !step.outcome)
                    ? "Working…"
                    : "View activity"}
                </summary>
                {m.steps.map((s, j) => (
                  <div key={j}>
                    <div className="stepSummary">
                      <b>{s.tool?.replaceAll("_", " ")}</b>
                      <span>
                        {s.outcome ?? "Running"}{" "}
                        {s.ms != null ? " · " + s.ms + " ms" : ""}
                      </span>
                    </div>
                    {Object.keys(s.args || {}).length > 0 && (
                      <pre>{JSON.stringify(s.args, null, 2)}</pre>
                    )}
                  </div>
                ))}
              </details>
            )}
            {m.receipt ? (
              <Receipt
                data={m.receipt}
                active={
                  !!pending && i === messages.findLastIndex((v) => !!v.kind)
                }
              />
            ) : (
              <div className="bubble">{m.text || "Checking your request…"}</div>
            )}
            {m.checks && (
              <div className="proof">
                <span>
                  <Check />
                  {diets[m.checks.diet]}
                </span>
                <span>
                  <Check />
                  Within ₹{m.checks.cap}
                </span>
                <span>
                  <Flame />
                  Spice {m.checks.spice}/5
                </span>
                {m.checks.exclusions.map((a) => (
                  <span key={a}>
                    <ShieldCheck />
                    Excludes {a.replace("_", " ")}
                  </span>
                ))}
              </div>
            )}
            {i === messages.findLastIndex((v) => !!v.kind) && pending && (
              <>
                {m.kind === "second" ? (
                  <b>
                    {method === "COD"
                      ? "Cash on delivery"
                      : opts.razorpayTest
                        ? "UPI test · No charge"
                        : "UPI demo · No charge"}
                  </b>
                ) : (
                  <PaymentChoice
                    test={opts.razorpayTest}
                    method={method}
                    choose={setMethod}
                    disabled={busy}
                  />
                )}
                <div className="actions">
                  <button
                    disabled={busy}
                    className="primary"
                    onClick={() => send("yes")}
                  >
                    <Check />
                    {m.kind === "second"
                      ? "Yes, confirm again"
                      : method === "COD"
                        ? "Yes, place order"
                        : opts.razorpayTest
                          ? "Yes, continue to test UPI"
                          : "Yes, simulate UPI & order"}
                  </button>
                  <button disabled={busy} onClick={() => send("no")}>
                    No thanks
                  </button>
                </div>
                {expireSoon && (
                  <Countdown deadline={deadline} expire={expiry} />
                )}
              </>
            )}
            {m.kind === "placed" && (
              <button className="link" onClick={() => go(2)}>
                View orders & invoices <ArrowRight size={15} />
              </button>
            )}
            {i === messages.length - 1 && m.alternative && (
              <button className="link" onClick={() => send(m.alternative!)}>
                Preview alternative <ArrowRight size={15} />
              </button>
            )}
          </div>
        ))}
      </div>
      {expired && (
        <button className="expired" onClick={() => send("Show cart")}>
          Review expired · Refresh order preview
        </button>
      )}
      {cart.items.length > 0 && (
        <div className="prompts">
          {["Make it two", "Less spicy", "Show cart"].map((t) => (
            <button key={t} onClick={() => send(t)} disabled={busy}>
              {t}
            </button>
          ))}
        </div>
      )}
      {entry}
    </div>
  );
  return (
    <>
      <header>
        <div className="wrap row">
          <button
            className="logo"
            disabled={busy}
            onClick={() => {
              go(0);
              setMessages([]);
              approve("");
            }}
          >
            <img src={base + "brand.svg"} alt="" />
            twiggy
          </button>
          <button className="location" onClick={() => show("profile")}>
            <MapPin size={18} />
            {p.city}
            <ChevronDown size={14} />
          </button>
          <nav>
            {pages.map((name, i) => {
              const I = icons[i];
              return (
                <button
                  className={page === i ? "active" : ""}
                  key={i}
                  onClick={() => {
                    go(i);
                    if (i === 0)
                      requestAnimationFrame(() => composer.current?.focus());
                  }}
                >
                  <I size={18} />
                  {name}
                </button>
              );
            })}
          </nav>
          <button
            className="avatar"
            title="Account and preferences"
            aria-label="Account and preferences"
            onClick={() => show("profile")}
          >
            <UserRound size={20} />
            <span>Account</span>
          </button>
          <button
            aria-label="Open cart"
            className="mobileCart"
            onClick={() => show("cart")}
          >
            <ShoppingBag />
            {sum(cart)}
          </button>
        </div>
      </header>
      <main className="wrap">
        <section>
          {page === 0 &&
            (!messages.length ? (
              <>
                <div className="hero">
                  <div className="plate">
                    <img
                      src={base + "plate.webp"}
                      alt="Masala dosa with chutneys"
                    />
                  </div>
                  <div className="eyebrow">
                    <Sparkles size={17} fill="currentColor" />
                    Hi, I’m Genie
                  </div>
                  <h1>
                    What are you
                    <br />
                    <em>craving today?</em>
                  </h1>
                  <p>Tell me your taste, budget and dietary needs.</p>
                  {entry}
                </div>
                {prompts}
                <div className="sectionTitle row">
                  <div>
                    <h2>Picked for you</h2>
                    <p>
                      Personalised {meal} picks in {p.city}
                    </p>
                  </div>
                  <div className="grow" />
                  {picks.length > 3 && (
                    <>
                      <button
                        className="circle outline"
                        aria-label="Previous picks"
                        onClick={() =>
                          shift((offset + picks.length - 1) % picks.length)
                        }
                      >
                        <ArrowLeft />
                      </button>
                      <button
                        className="circle outline"
                        aria-label="Next picks"
                        onClick={() => shift((offset + 1) % picks.length)}
                      >
                        <ArrowRight />
                      </button>
                    </>
                  )}
                </div>
                <div className="cards">
                  {shown.map((r) => card(r.best_match))}
                </div>
                {!shown.length && <p>No matches. Check your preferences.</p>}
                <button className="more link" onClick={() => go(1)}>
                  Explore all restaurants <ArrowRight size={17} />
                </button>
              </>
            ) : (
              conversation
            ))}
          {page === 1 && (
            <>
              <h2>Explore {p.city}</h2>
              <p>Tap a dish to see the restaurant’s menu.</p>
              <div className="search">
                <Search />
                <input
                  value={query}
                  onChange={(e) => search(e.target.value)}
                  placeholder="Search dishes or restaurants"
                  aria-label="Search dishes or restaurants"
                />
              </div>
              <div className="prompts filters">
                {[
                  "All",
                  ...new Set(result.restaurants.map((r) => r.cuisine)),
                ].map((s) => (
                  <button
                    key={s}
                    className={s === filter ? "selected" : ""}
                    onClick={() => select(s)}
                  >
                    {s}
                  </button>
                ))}
              </div>
              <div className="browseTools">
                <div className="facets">
                  {(
                    [
                      ["In 30 min", fast, setFast],
                      ["Under ₹250", affordable, setAffordable],
                      ["4.5+ restaurants", topRated, setTopRated],
                    ] as const
                  ).map(([label, on, toggle]) => (
                    <button
                      aria-pressed={on}
                      key={label}
                      onClick={() => toggle(!on)}
                    >
                      {on && <Check size={13} />}
                      {label}
                    </button>
                  ))}
                </div>
                <select
                  value={sortBy}
                  onChange={(e) => sort(e.target.value)}
                  aria-label="Sort results"
                >
                  {[
                    "Top picks",
                    "Fastest",
                    "Lowest price",
                    "Restaurant rating",
                  ].map((v) => (
                    <option key={v}>{v}</option>
                  ))}
                </select>
              </div>
              <div className="row resultCount">
                <b>
                  {visible.length}{" "}
                  {visible.length === 1 ? "restaurant" : "restaurants"}
                </b>
                <button className="link" onClick={resetFilters}>
                  Reset filters
                </button>
              </div>
              <div className="cards">
                {visible.map((r) => card(r.best_match))}
              </div>
              {!restaurants.length && (
                <p>No matches within your preferences.</p>
              )}
            </>
          )}
          {page === 2 && (
            <>
              <div className="row ordersTop">
                <h2>Recent orders</h2>
                <button
                  className="link"
                  onClick={() => {
                    go(0);
                    requestAnimationFrame(() => composer.current?.focus());
                  }}
                >
                  <Sparkles size={16} /> Ask Genie
                </button>
              </div>
              <p>Your latest five simulated deliveries</p>
              {!orders.length && (
                <div className="panel empty">
                  <Utensils />
                  <h3>No orders yet</h3>
                  <button className="link" onClick={() => go(1)}>
                    Browse menus
                  </button>
                </div>
              )}
              {orders.map((o) => (
                <article className="panel order" key={o.order_id}>
                  <div className="row">
                    <Bike />
                    <h3>{pretty(o.status)}</h3>
                    <span className="badge">#{o.order_id.slice(-5)}</span>
                  </div>
                  {o.status !== "CANCELLED" &&
                    o.status !== "AWAITING_PAYMENT" && (
                      <div className="road">
                        {stages.map((s, i) => (
                          <div
                            key={s}
                            className={
                              i <= stages.indexOf(o.status) ? "done" : ""
                            }
                          >
                            {pretty(s)}
                          </div>
                        ))}
                      </div>
                    )}
                  <h3>
                    {o.cart.items[0].restaurant_name} · ₹{o.cart.total}
                  </h3>
                  {o.cart.items.map((d) => (
                    <p key={d.id}>
                      {d.quantity} × {d.name}
                    </p>
                  ))}
                  <small>
                    {new Date(o.created_at * 1000).toLocaleString()} ·{" "}
                    {o.address}
                  </small>
                  <PaymentStatus
                    order={o}
                    update={(updated) =>
                      setOrders((old) =>
                        old.map((x) =>
                          x.order_id === updated.order_id ? updated : x,
                        ),
                      )
                    }
                  />
                  {["PLACED", "ACCEPTED", "AWAITING_PAYMENT"].includes(
                    o.status,
                  ) && (
                    <button
                      className="link"
                      disabled={busy}
                      onClick={() => {
                        choose(o.cart.items[0]);
                        show("cancel" + o.order_id);
                      }}
                    >
                      Cancel order
                    </button>
                  )}
                </article>
              ))}
            </>
          )}
          <footer>
            Simulated orders and payments · Illustrative food photos
          </footer>
        </section>
        <aside>
          {active && (
            <button className="live" onClick={() => go(2)}>
              <Bike />{" "}
              {pretty(
                orders.find((o) => o.order_id === active.split(",")[0])!.status,
              )}
              <ChevronRight />
            </button>
          )}
          {basket}
          {profile}
        </aside>
      </main>
      {modal && (
        <Dialog close={close}>
          {error && (
            <div className="inlineError" role="alert">
              {error}
            </div>
          )}
          {modal === "profile" ? (
            <ProfileForm p={p} opts={opts} restart={boot} />
          ) : modal === "cart" ? (
            <>
              {basket}
              {profile}
            </>
          ) : modal.startsWith("cancel") ? (
            <>
              <h2>Cancel this order?</h2>
              <p>
                {selected?.restaurant_name} · #{modal.slice(-5)}
              </p>
              <button
                className="primary"
                onClick={() => {
                  const id = modal.slice(6);
                  close();
                  run(async () => {
                    const order = await tool<Order>("cancel_order", {
                      order_id: id,
                    });
                    setOrders((old) =>
                      old.map((o) => (o.order_id === id ? order : o)),
                    );
                  });
                }}
              >
                Confirm cancellation
              </button>
            </>
          ) : (
            <>
              <h2>{selected?.restaurant_name}</h2>
              <p>
                {selected?.cuisine} · {p.city}
              </p>
              {menu.length === 0 && <p>No dishes match your current limits.</p>}
              {menu
                .slice()
                .sort(
                  (a, b) =>
                    Number(b.id === selected?.id) -
                    Number(a.id === selected?.id),
                )
                .map((d) => (
                  <div className="row menuLine" key={d.id}>
                    <div className="thumb">
                      <FoodArt dish={d} />
                    </div>
                    <div className="grow">
                      <b>
                        {d.name} · ₹{d.price}
                      </b>
                      <small>
                        {d.veg_type} · {d.eta_minutes} min · Spice{" "}
                        {d.spice_level}/5
                      </small>
                      <small>
                        {d.allergens.length
                          ? "Contains " + d.allergens.join(", ")
                          : "No listed allergens"}
                      </small>
                    </div>
                    <button
                      className="add"
                      disabled={busy || d.price + cart.total > cart.budget}
                      onClick={() => edit(d, 1)}
                    >
                      Add <Plus size={15} />
                    </button>
                  </div>
                ))}
            </>
          )}
        </Dialog>
      )}
      {error && !modal && (
        <div className="toast" role="alert">
          {error}
        </div>
      )}
    </>
  );
}
const root = createRoot(document.getElementById("root")!);
const defaults: Profile = {
  city: "Bengaluru",
  diet: "veg",
  budget: 500,
  allergens: [],
  address: "",
  locality: "",
  pincode: "",
  lat: null,
  lng: null,
};
async function boot() {
  root.render(
    <div className="loading">
      <LoaderCircle className="spin" /> Opening Twiggy…
    </div>,
  );
  try {
    const opts = await json<Options>("options");
    const account = sessionStorage.token
      ? await json<{
          profile: Profile;
          needs_address: boolean;
          linked: boolean;
        }>("account")
      : null;
    opts.linked = account?.linked;
    if (!account || account.needs_address) {
      root.render(
        <div className="welcome">
          <div className="welcomeArt">
            <div className="logo row">
              <img src={base + "brand.svg"} alt="" />
              twiggy
            </div>
            <h1>
              What are you
              <br />
              <em>craving today?</em>
            </h1>
            <p>Tell Genie your tastes, budget and dietary needs.</p>
            <img
              className="meal"
              src={base + "plate.webp"}
              alt="Masala dosa with chutneys"
            />
          </div>
          <div className="access">
            <ProfileForm
              onboarding={!!account}
              p={account?.profile ?? defaults}
              opts={opts}
              initial={account ? "profile" : "login"}
              restart={boot}
            />
            <p className="sim">Simulated deliveries · No real charges</p>
          </div>
        </div>,
      );
      return;
    }
    const data = await init(account.profile, opts);
    root.render(<App data={data} />);
  } catch (e) {
    root.render(
      <div className="loading">
        {(e as Error).message}
        <button className="link" onClick={boot}>
          Retry
        </button>
      </div>,
    );
  }
}
boot();
