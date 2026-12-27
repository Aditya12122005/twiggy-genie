import { useEffect, useRef, useState } from "react";
import { json, type Options } from "./api";
import { MapPin, Search } from "lucide-react";

const scripts = new Map<string, Promise<void>>();
function load(src: string) {
  if (!scripts.has(src)) {
    scripts.set(
      src,
      new Promise<void>((resolve, reject) => {
        const script = document.createElement("script");
        script.src = src;
        script.async = true;
        script.onload = () => resolve();
        script.onerror = () => {
          scripts.delete(src);
          reject(Error("Cannot load Google."));
        };
        document.head.appendChild(script);
      }),
    );
  }
  return scripts.get(src)!;
}
type Credential = { credential: string };
type Point = { lat: number; lng: number };
type Component = { types: string[]; long_name: string };
type Place = {
  formatted_address: string;
  address_components: Component[];
  geometry: { location: { toJSON: () => Point } };
};
type MapView = {
  getCenter: () => { toJSON: () => Point };
  setCenter: (p: Point) => void;
  setZoom: (n: number) => void;
};
type Services = {
  accounts: {
    id: {
      initialize: (o: {
        client_id: string;
        nonce: string;
        callback: (r: Credential) => void;
      }) => void;
      renderButton: (el: HTMLElement, o: object) => void;
    };
  };
  maps: {
    Map: new (el: HTMLElement, opts: object) => MapView;
    Geocoder: new () => {
      geocode: (query: object) => Promise<{ results: Place[] }>;
    };
  };
};
const google = () => (window as Window & { google?: Services }).google!;
export function GoogleButton({
  client,
  link,
  restart,
}: {
  client: string;
  link: boolean;
  restart: () => void;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [status, set] = useState(""),
    [attempt, retry] = useState(0),
    [done, finish] = useState(false);
  useEffect(() => {
    let active = true;
    const el = ref.current!;
    async function start() {
      const [, challenge] = await Promise.all([
        load("https://accounts.google.com/gsi/client"),
        json<{ nonce: string }>("google/nonce", {}),
      ]);
      if (!active) return;
      google().accounts.id.initialize({
        client_id: client,
        nonce: challenge.nonce,
        callback: async ({ credential }) => {
          if (!active) return;
          el.replaceChildren();
          set("Verifying…");
          try {
            const auth = await json<{ token: string }>(
              link ? "google/link" : "google/login",
              { credential },
            );
            if (!active) return;
            if (link) {
              finish(true);
              set("Google account linked.");
              return;
            }
            sessionStorage.token = auth.token;
            restart();
          } catch (e) {
            if (active) set((e as Error).message);
          }
        },
      });
      google().accounts.id.renderButton(el, {
        theme: "outline",
        size: "large",
        shape: "pill",
        text: "continue_with",
        width: Math.min(340, el.clientWidth),
      });
    }
    start().catch(() => {
      if (active) set("Google is unavailable. You can use email instead.");
    });
    return () => {
      active = false;
      el.replaceChildren();
    };
  }, [client, link, attempt, restart]);
  return (
    <div className="googleArea">
      {link && !done && <p>Link Google with your Twiggy email</p>}
      <div ref={ref} />
      {status && <p role="status">{status}</p>}
      {status && !done && status !== "Verifying…" && (
        <button
          className="link"
          type="button"
          onClick={() => {
            set("");
            retry(attempt + 1);
          }}
        >
          Retry Google
        </button>
      )}
      {!link && <small>or use email</small>}
    </div>
  );
}

function loadMaps(key: string) {
  return load(
    "https://maps.googleapis.com/maps/api/js?" +
      new URLSearchParams({
        key: key,
        v: "weekly",
        region: "IN",
        language: "en",
      }),
  );
}

export async function reverseGPS(key: string, location: Point) {
  await loadMaps(key);
  const { results } = await new (google().maps.Geocoder)().geocode({
    location,
  });
  const part = (kind: string) =>
    results[0]?.address_components.find((c) => c.types.includes(kind))
      ?.long_name || "";
  return {
    area:
      part("sublocality_level_1") ||
      part("neighborhood") ||
      part("sublocality"),
    pin: part("postal_code"),
    street: part("route"),
  };
}

export function LocationPicker({
  opts,
  city,
  coords,
  select,
}: {
  opts: Options;
  city: string;
  coords: string[];
  select: (p: Point, area: string, pin: string) => void;
}) {
  const [open, toggle] = useState(false),
    [warning, set] = useState(""),
    [query, type] = useState(""),
    [ready, enable] = useState(false),
    [busy, lock] = useState(false);
  const node = useRef<HTMLDivElement>(null),
    map = useRef<MapView | null>(null);
  const [lat, lng] = opts.centers[city];
  useEffect(() => {
    if (!open) return;
    let live = true;
    enable(false);
    set("");
    loadMaps(opts.mapsKey)
      .then(() => {
        if (!live) return;
        map.current = new (google().maps.Map)(node.current!, {
          center: coords[0]
            ? { lat: +coords[0], lng: +coords[1] }
            : { lat, lng },
          zoom: coords[0] ? 17 : 12,
          disableDefaultUI: true,
          zoomControl: true,
          gestureHandling: "greedy",
          clickableIcons: false,
        });
        enable(true);
      })
      .catch(() => {
        if (live) set("Map unavailable. Enter your address manually.");
      });
    return () => {
      live = false;
      map.current = null;
    };
  }, [open, city, coords[0], coords[1], opts.mapsKey, lat, lng]);
  async function lookup(search: boolean) {
    const view = map.current;
    if (!view || busy) return;
    set("");
    lock(true);
    try {
      const location = view.getCenter().toJSON();
      const { results } = await new (google().maps.Geocoder)().geocode(
        search
          ? {
              address: query + ", " + city + ", India",
              componentRestrictions: { country: "IN" },
            }
          : { location },
      );
      if (view !== map.current) return;
      const place = results[0];
      if (!place) throw Error();
      const point = search ? place.geometry.location.toJSON() : location;
      const km = Math.hypot(
        (point.lat - lat) * 111,
        (point.lng - lng) * 111 * Math.cos((lat * Math.PI) / 180),
      );
      if (km > 50) {
        set(
          "Outside our delivery zone. Choose a location closer to " +
            city +
            ".",
        );
        return;
      }
      if (search) {
        view.setCenter(point);
        view.setZoom(17);
        set(place.formatted_address);
        return;
      }
      const part = (key: string) =>
        place.address_components.find((c) => c.types.includes(key))
          ?.long_name || "";
      select(
        point,
        part("sublocality_level_1") ||
          part("neighborhood") ||
          part("sublocality"),
        part("postal_code"),
      );
      toggle(false);
    } catch {
      set(
        "Couldn’t find this location. Try a nearby landmark or enter the address manually.",
      );
    } finally {
      lock(false);
    }
  }
  return (
    <div className="mapPicker">
      <button type="button" className="link" onClick={() => toggle(!open)}>
        <MapPin size={16} />
        {open
          ? "Close map"
          : coords[0]
            ? "Adjust pin on Google Maps"
            : "Choose on Google Maps"}
      </button>
      {open && (
        <>
          <div className="row">
            <input
              aria-label="Search Google Maps"
              placeholder={"Search in " + city}
              value={query}
              onChange={(e) => type(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  if (query.trim()) lookup(true);
                }
              }}
            />
            <button
              type="button"
              disabled={!ready || busy || !query.trim()}
              onClick={() => lookup(true)}
              aria-label="Find on map"
            >
              <Search size={18} />
            </button>
          </div>
          <div className="mapView">
            <div ref={node} />
            {ready && <MapPin color="#a72704" fill="#ff7549" size={32} />}
          </div>
          <small role="status">
            {warning ||
              "Move the map until the pin is over your delivery entrance."}
          </small>
          <button
            type="button"
            className="primary"
            disabled={!ready || busy}
            onClick={() => lookup(false)}
          >
            {busy ? "Finding address…" : "Use this pin"}
          </button>
        </>
      )}
    </div>
  );
}
