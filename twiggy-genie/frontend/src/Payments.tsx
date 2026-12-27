import { Banknote, Smartphone, Download } from "lucide-react";
import { json, request, type Order } from "./api";
import { useState } from "react";

export type Method = "COD" | "UPI_DEMO" | "RAZORPAY_TEST";
type CheckoutData = {
  key: string;
  amount: number;
  currency: string;
  order_id: string;
  paid?: Order;
};
type Razorpay = new (opts: object) => { open: () => void };
async function launch(order: Order, update: (o: Order) => void) {
  const check = () =>
    json<CheckoutData>("orders/" + order.order_id + "/test-checkout", {});
  const data = await check();
  if (data.paid) {
    update(data.paid);
    return;
  }
  const sdk = () => (window as Window & { Razorpay?: Razorpay }).Razorpay;
  if (!sdk())
    await new Promise<void>((resolve, reject) => {
      const script = document.createElement("script");
      script.src = "https://checkout.razorpay.com/v1/checkout.js";
      script.onload = () => resolve();
      script.onerror = () => reject(Error("Could not load test checkout."));
      document.head.appendChild(script);
    });
  const Widget = sdk();
  if (!Widget) throw Error("Checkout unavailable.");
  await new Promise<void>((resolve, reject) => {
    new Widget({
      ...data,
      name: "Twiggy · Test",
      description: "UPI test payment",
      theme: { color: "#ed491f" },
      config: {
        display: {
          blocks: {
            upi: { name: "Test UPI", instruments: [{ method: "upi" }] },
          },
          sequence: ["block.upi"],
          preferences: { show_default_blocks: false },
        },
      },
      modal: { ondismiss: () => resolve() },
      handler: () =>
        check()
          .then((r) => {
            if (!r.paid)
              throw Error(
                "Awaiting capture. Retry to check payment before paying again.",
              );
            update(r.paid);
            resolve();
          })
          .catch(reject),
    }).open();
  });
}

export function PaymentChoice({
  method,
  test,
  choose,
  disabled,
}: {
  method: Method;
  test: boolean;
  choose: (m: Method) => void;
  disabled: boolean;
}) {
  return (
    <fieldset className="paymentChoice" disabled={disabled}>
      <legend>Payment method</legend>
      <div>
        {(["COD", test ? "RAZORPAY_TEST" : "UPI_DEMO"] as const).map((m) => (
          <label key={m}>
            <input
              type="radio"
              name="method"
              value={m}
              checked={method === m}
              onChange={() => choose(m)}
            />
            {m === "COD" ? <Banknote /> : <Smartphone />}
            <span>
              {m === "COD"
                ? "Cash on delivery"
                : test
                  ? "UPI test"
                  : "UPI demo"}
              <small>
                {m === "COD"
                  ? "Pay at your door"
                  : test
                    ? "Razorpay"
                    : "Simulate payment"}
              </small>
            </span>
          </label>
        ))}
      </div>
      <small>
        {method === "COD"
          ? "Invoice available at simulated delivery."
          : test
            ? "Continue in Orders to pay with Razorpay Test Mode. No real charge."
            : "No money moves. Confirm to simulate UPI and generate a PDF invoice."}
      </small>
    </fieldset>
  );
}
export function PaymentStatus({
  order,
  update,
}: {
  order: Order;
  update: (o: Order) => void;
}) {
  const [error, fail] = useState(""),
    [busy, lock] = useState(false);
  if (order.payment_method === "LEGACY") return null;
  const test = order.payment_method === "RAZORPAY_TEST";
  async function download() {
    fail("");
    lock(true);
    try {
      const response = await request("orders/" + order.order_id + "/invoice");
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement("a");
      link.href = url;
      link.download = "Twiggy-" + order.order_id + ".pdf";
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 30000);
    } catch (e) {
      fail((e as Error).message);
    } finally {
      lock(false);
    }
  }
  return (
    <div className="paymentStatus">
      <b>
        {order.payment_method === "COD"
          ? "Cash on delivery"
          : test
            ? "Razorpay UPI test"
            : "UPI demo"}{" "}
        ·{" "}
        {
          {
            UNAVAILABLE: "Unavailable",
            PAID: "Paid",
            DUE: test ? "Awaiting payment" : "Due at delivery",
            VOID: "Cancelled",
            REFUNDED: test ? "Cancelled · test payment only" : "Demo refunded",
          }[order.payment_status]
        }
      </b>
      {test && order.payment_status === "DUE" && (
        <button
          className="primary"
          disabled={busy}
          onClick={async () => {
            fail("");
            lock(true);
            try {
              await launch(order, update);
            } catch (e) {
              fail((e as Error).message);
            } finally {
              lock(false);
            }
          }}
        >
          {busy ? "Checking…" : "Pay ₹" + order.cart.total + " · Test UPI"}
        </button>
      )}
      {order.payment_status === "PAID" && (
        <button className="link" disabled={busy} onClick={download}>
          <Download size={15} />
          Download invoice
        </button>
      )}
      {error && <small role="alert">{error}</small>}
    </div>
  );
}
