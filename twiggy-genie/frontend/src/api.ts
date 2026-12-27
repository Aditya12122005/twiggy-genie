export type Profile = {
  city: string;
  diet: string;
  allergens: string[];
  budget: number;
  address: string;
  locality: string;
  pincode: string;
  lat: number | null;
  lng: number | null;
};
export type Dish = {
  id: string;
  restaurant_id: string;
  restaurant_name: string;
  cuisine: string;
  name: string;
  price: number;
  rating: number;
  veg_type: string;
  eta_minutes: number;
  spice_level: number;
  allergens: string[];
  jain_friendly: boolean;
};
export type Cart = {
  conflicts: string[];
  exclusions: string[];
  items: (Dish & { quantity: number })[];
  revision: number;
  total: number;
  budget: number;
  eta_minutes: number;
};
export type Order = {
  payment_method: "RAZORPAY_TEST" | "COD" | "UPI_DEMO" | "LEGACY";
  payment_status: "PAID" | "DUE" | "REFUNDED" | "VOID" | "UNAVAILABLE";
  cart: Cart;
  order_id: string;
  status: string;
  address: string;
  created_at: number;
};
export type Result = {
  restaurants: {
    best_match: Dish;
    id: string;
    name: string;
    rating: number;
    cuisine: string;
  }[];
};
export type Options = {
  razorpayTest: boolean;
  googleClient: string;
  mapsKey: string;
  centers: Record<string, [number, number]>;
  linked?: boolean;
  cities: string[];
  allergens: string[];
};
export type ChatEvent = {
  outcome?: string;
  ms?: number;
  receipt?: ReceiptData;
  checks?: { diet: string; exclusions: string[]; cap: number; spice: number };
  kind?: string;
  tool?: string;
  args?: Record<string, unknown>;
  delta?: string;
  confirmation_id?: string;
  order_id?: string;
  alternative?: string;
};
export const base = import.meta.env.BASE_URL;
export const diets: Record<string, string> = {
  veg: "Vegetarian",
  nonveg: "Non-vegetarian",
  jain: "Jain",
  eggetarian: "Eggetarian",
};
export const cuisines = [
  "North Indian",
  "South Indian",
  "Biryani",
  "Chinese",
  "Desserts",
  "Street Food",
  "Healthy",
  "Seafood",
];
export async function request(
  path: string,
  body?: unknown,
  method = body ? "POST" : "GET",
  signal?: AbortSignal,
) {
  const token = sessionStorage.token;
  const r = await fetch("/api/" + path, {
    method,
    headers: {
      "Content-Type": "application/json",
      Authorization: "Bearer " + (sessionStorage.token || ""),
    },
    body: body ? JSON.stringify(body) : undefined,
    signal,
  });
  if (!r.ok) {
    if (
      r.status === 401 &&
      path !== "login" &&
      !path.startsWith("google/") &&
      token &&
      token === sessionStorage.token
    ) {
      sessionStorage.removeItem("token");
      sessionStorage.removeItem("registered");
      location.reload();
    }
    const e = await r.json().catch(() => ({}));
    throw Error(
      typeof e.detail === "string"
        ? e.detail
        : e.detail?.[0]?.msg || "Unable to reach Twiggy. Try again.",
    );
  }
  return r;
}
export async function json<T>(
  path: string,
  body?: unknown,
  method?: string,
): Promise<T> {
  return (await request(path, body, method)).json();
}
export const tool = <T>(name: string, args: unknown = {}) =>
  json<T>("tools/" + name, args);
export async function lines(r: Response, fn: (line: string) => void) {
  if (!r.body) throw Error("Empty response");
  const reader = r.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += value;
    const rows = buffer.split("\n");
    buffer = rows.pop()!;
    for (const row of rows) if (row) fn(row);
  }
}
export async function init(profile: Profile, options: Options) {
  return Promise.all([
    profile,
    options,
    tool<Cart>("view_cart"),
    tool<Result>("search_restaurants"),
    tool<{ orders: Order[] }>("recent_orders"),
  ]);
}
export type ReceiptData = {
  server_time: number;
  items: Cart["items"];
  total: number;
  eta: number;
  destination: string;
  expires: number;
  second: boolean;
};
