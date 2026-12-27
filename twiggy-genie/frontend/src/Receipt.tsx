import { useEffect, useState } from "react";
import {
  Clock3,
  MapPin,
  ReceiptText,
  TimerReset,
  ShieldCheck,
} from "lucide-react";
import type { ReceiptData } from "./api";
import { FoodArt } from "./Visuals";

export function Receipt({
  data,
  active,
}: {
  data: ReceiptData;
  active: boolean;
}) {
  return (
    <div className="receipt">
      <div className="receiptHead">
        <ReceiptText size={17} />
        {active ? "Review your order" : "Order preview"}
        <span>
          <Clock3 size={14} />
          {data.eta} min
        </span>
      </div>
      <h3>{data.items[0].restaurant_name}</h3>
      {data.items.map((d) => (
        <div key={d.id} className="plateLine">
          <div className="thumb">
            <FoodArt dish={d} />
          </div>
          <div>
            <b>{d.name}</b>
            <small>
              {d.quantity} × ₹{d.price} · Spice {d.spice_level}/5
            </small>
            {d.allergens.length > 0 && (
              <small className="contains">
                Contains {d.allergens.join(", ").replaceAll("_", " ")}
              </small>
            )}
          </div>
          <b>₹{d.quantity * d.price}</b>
        </div>
      ))}
      <div className="destination">
        <MapPin size={15} />
        {data.destination}
      </div>
      <div className="receiptTotal">
        Total <b>₹{data.total}</b>
      </div>
      {data.second && (
        <div className="double">
          <ShieldCheck size={16} />
          Two approvals required above ₹2,000
        </div>
      )}
    </div>
  );
}
export function Countdown({
  deadline,
  expire,
}: {
  deadline: number;
  expire: () => void;
}) {
  const [seconds, set] = useState(Math.ceil(deadline - Date.now() / 1000));
  useEffect(() => {
    const tick = () => {
      const s = Math.ceil(deadline - Date.now() / 1000);
      set(s);
      if (s <= 0) expire();
    };
    tick();
    const timer = setInterval(tick, 1000);
    return () => clearInterval(timer);
  }, [deadline, expire]);
  return seconds > 0 ? (
    <small className="countdown">
      <TimerReset size={14} />
      Review expires in {Math.floor(seconds / 60)}:
      {String(seconds % 60).padStart(2, "0")}
    </small>
  ) : null;
}
