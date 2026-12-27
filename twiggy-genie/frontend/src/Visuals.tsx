import { useEffect, useRef, type ReactNode } from "react";
import { X } from "lucide-react";
import { base, cuisines, type Dish } from "./api";
export const short = (s: string) => s.split(" (")[0];
const grids = [
  [
    "Paneer Butter Masala",
    "Masala Dosa",
    "Hyderabadi Chicken Biryani",
    "Veg Hakka Noodles",
    "Gulab Jamun",
    "Bhel Puri",
    "Quinoa Salad",
    "Fish Fry",
    "Veg Thali",
  ],
  [
    "Dabeli",
    "Chilli Paneer",
    "Rasmalai",
    "Aloo Paratha",
    "Dal Makhani",
    "Idli Sambar",
    "Medu Vada",
    "Pav Bhaji",
    "Fruit Custard",
  ],
  [
    "Chole Bhature",
    "Chocolate Brownie",
    "Veg Manchurian",
    "Pani Puri",
    "Peanut Chikki",
    "Jeera Rice",
    "Millet Khichdi",
    "Lemon Rice",
    "Rava Upma",
  ],
  [
    "Butter Chicken",
    "Chettinad Chicken",
    "Chicken Kathi Roll",
    "Egg Biryani",
    "Egg Fried Rice",
    "Grilled Chicken Bowl",
    "Crab Masala",
    "Fish Fry",
    "Kung Pao Chicken",
  ],
  [
    "Kadai Paneer",
    "Paneer Tikka Salad",
    "Prawn Curry",
    "Rogan Josh",
    "Schezwan Fried Rice",
    "Sprouts Chaat",
    "Vada Pav",
    "Paneer Biryani",
    "Mutton Biryani",
  ],
];
export function FoodArt({ dish }: { dish: Dish }) {
  const name = short(dish.name)
    .replace("Mysore Masala Dosa", "Masala Dosa")
    .replace("Veg Dum Biryani", "Paneer Biryani");
  const grid = grids.findLastIndex((xs) => xs.includes(name));
  const i =
    grid < 0
      ? Math.max(0, cuisines.indexOf(dish.cuisine))
      : grids[grid].indexOf(name);
  const file = grid <= 0 ? "cuisines.webp" : "food" + grid + ".webp";

  return (
    <div
      className="food"
      aria-hidden
      style={{
        backgroundImage: "url(" + base + file + ")",
        backgroundPosition: (i % 3) * 50 + "% " + Math.floor(i / 3) * 50 + "%",
      }}
    />
  );
}
export function Dialog({
  children,
  close,
}: {
  children: ReactNode;
  close: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  return (
    <dialog
      ref={ref}
      onCancel={close}
      onClick={(e) => {
        if (e.target === ref.current) close();
      }}
    >
      <div className="sheet">
        <button className="x circle" aria-label="Close" onClick={close}>
          <X />
        </button>
        {children}
      </div>
    </dialog>
  );
}
export function EmptyBag() {
  return (
    <svg viewBox="0 0 156 125" className="emptyArt" aria-hidden>
      <ellipse cx="78" cy="114" rx="55" ry="6" fill="#f5ede4" />
      <circle cx="78" cy="65" r="53" fill="#fff4e8" />
      <g strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
        <path d="M53 54Q40 7 63 13T75 54" fill="#ffbc62" stroke="#eb9336" />
        <path d="M50 27l9 -6m-6 18 11 -7" stroke="#fff6df" />
        <path
          d="M84 51Q72 25 92 25q9 0 6 11 20-19 23-6 3 12-26 26"
          fill="#83b98c"
          stroke="#4a9270"
        />
        <path d="M90 53L110 34" stroke="#397956" />
        <path d="M40 45h74l7 61-17 7H48z" fill="#ff9155" stroke="#d96932" />
        <path d="M40 45l63 4 1 64-56-2z" fill="#ffdfb9" stroke="#e3864c" />
        <path d="M57 60q4 32 30 16 5-5 5-15" fill="none" stroke="#b3532d" />
        <path
          d="M23 55v10m-5-5h10M129 68v14m-7-7h14M81 5v9m-5-4h10"
          stroke="#f6973b"
        />
      </g>
    </svg>
  );
}
