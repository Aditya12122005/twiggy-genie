import { GoogleButton, LocationPicker, reverseGPS } from "./Google";
import { MapPin, LocateFixed, Navigation, PencilLine } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { json, diets, type Profile, type Options } from "./api";
export function ProfileForm({
  p,
  opts,
  initial = "profile",
  restart,
  onboarding = false,
}: {
  p: Profile;
  opts: Options;
  initial?: string;
  restart: () => void;
  onboarding?: boolean;
}) {
  const [mode, set] = useState(initial),
    [error, fail] = useState(""),
    [wait, load] = useState(false);
  const [coords, locate] = useState([String(p.lat ?? ""), String(p.lng ?? "")]);
  const [finding, search] = useState(false);
  const [city, choose] = useState(p.city),
    [area, setArea] = useState(p.locality),
    [pin, setPin] = useState(p.pincode);
  const [ask, showAsk] = useState(onboarding),
    [tracking, track] = useState(false),
    [note, notice] = useState("");
  const generation = useRef(0),
    watch = useRef<number | null>(null);
  function stop() {
    generation.current++;
    if (watch.current !== null) navigator.geolocation.clearWatch(watch.current);
    watch.current = null;
  }
  function finish() {
    stop();
    track(false);
    search(false);
    showAsk(false);
  }
  useEffect(() => {
    const hide = () => {
      if (document.hidden) {
        finish();
        notice("Location updates paused. Use current location to restart.");
      }
    };
    if (tracking || finding)
      document.addEventListener("visibilitychange", hide);
    return () => document.removeEventListener("visibilitychange", hide);
  }, [tracking, finding]);
  useEffect(() => () => stop(), []);
  function gps(live: boolean) {
    stop();
    const id = generation.current;
    fail("");
    notice("");
    const fallback = (reason: string) => {
      if (id !== generation.current) return;
      finish();
      notice(reason + " Enter your address manually.");
    };
    if (!navigator.geolocation) return fallback("Location unavailable.");
    search(true);
    track(live);
    let first = true;
    const success = async ({ coords }: GeolocationPosition) => {
      if (id !== generation.current) return;
      const lat = coords.latitude,
        lng = coords.longitude;
      const distances = Object.entries(opts.centers)
        .map(([name, [a, b]]) => ({
          name,
          km: Math.hypot(
            (lat - a) * 111,
            (lng - b) * 111 * Math.cos((a * Math.PI) / 180),
          ),
        }))
        .sort((a, b) => a.km - b.km);
      const nearest = distances[0];
      if (nearest.km > 50)
        return fallback("Your location is outside our six delivery areas.");
      choose(nearest.name);
      locate([lat.toFixed(6), lng.toFixed(6)]);
      showAsk(false);
      search(false);
      if (!first) return;
      first = false;
      notice(
        "Located in " +
          nearest.name +
          " · accuracy about " +
          Math.round(coords.accuracy) +
          " m. Check your delivery details.",
      );
      if (opts.mapsKey) {
        try {
          const result = await reverseGPS(opts.mapsKey, { lat, lng });
          if (id !== generation.current) return;
          setArea(result.area);
          setPin(result.pin);
          notice(
            [result.street, nearest.name].filter(Boolean).join(", ") +
              ". Confirm your building and address below.",
          );
        } catch {
          if (id === generation.current)
            notice(
              "GPS found " +
                nearest.name +
                ". Enter your street, locality and PIN.",
            );
        }
      }
    };
    const denied = () => fallback("Location unavailable or permission denied.");
    const options = { timeout: 10000, enableHighAccuracy: true, maximumAge: 0 };
    if (live)
      watch.current = navigator.geolocation.watchPosition(
        success,
        denied,
        options,
      );
    else navigator.geolocation.getCurrentPosition(success, denied, options);
  }
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    finish();
    load(true);
    fail("");
    const form = new FormData(e.currentTarget);
    const data = Object.fromEntries(form.entries());
    const profile = {
      ...data,
      allergens: form.getAll("allergens"),
      lat: data.lat || null,
      lng: data.lng || null,
    };
    try {
      if (mode === "profile") await json("profile", profile, "PUT");
      else {
        const { email, password } = profile as Record<string, unknown>;
        const auth = await json<{ token: string }>(mode, {
          email,
          password,
        });
        sessionStorage.token = auth.token;
        sessionStorage.registered = "1";
      }
      restart();
    } catch (e) {
      fail((e as Error).message);
      load(false);
    }
  }
  if (ask)
    return (
      <div className="locationChoice">
        <span className="locIcon">
          <MapPin size={29} />
        </span>
        <h2>Where should we deliver?</h2>
        <p>
          Use your location to find nearby restaurants and estimate delivery
          times.
        </p>
        <button type="button" disabled={finding} onClick={() => gps(true)}>
          <Navigation />
          <span>
            While using the app
            <small>Update until you save, leave or hide this screen.</small>
          </span>
        </button>
        <button type="button" disabled={finding} onClick={() => gps(false)}>
          <LocateFixed />
          <span>
            Only this once<small>Get your current position once.</small>
          </span>
        </button>
        <button
          type="button"
          onClick={() => {
            finish();
            locate(["", ""]);
            notice("");
          }}
        >
          <PencilLine />
          <span>
            Don’t allow<small>Enter your address manually.</small>
          </span>
        </button>
        <p role="status">
          {finding
            ? "Finding your location…"
            : "Your browser may also ask for permission. Saving an address saves the selected pin for future orders."}
        </p>
        {opts.mapsKey && (
          <small>
            Google Maps uses the selected coordinates to suggest your locality
            and PIN.
          </small>
        )}
      </div>
    );
  return (
    <>
      <h2>
        {mode === "profile"
          ? onboarding
            ? "Delivery details"
            : "Your preferences"
          : mode === "login"
            ? "Welcome back"
            : "Create account"}
      </h2>
      {mode !== "profile" && opts.googleClient && (
        <GoogleButton
          client={opts.googleClient}
          link={false}
          restart={restart}
        />
      )}
      <form onSubmit={submit} className="prefs">
        {mode !== "profile" && (
          <>
            <label>
              Email
              <input name="email" type="email" required />
            </label>
            <label>
              Password
              <input
                autoComplete={
                  mode === "login" ? "current-password" : "new-password"
                }
                name="password"
                type="password"
                minLength={10}
                required
                placeholder="10 or more characters"
              />
            </label>
          </>
        )}
        {mode === "profile" && (
          <>
            {note && (
              <div className="addressNote" role="status">
                {note}
              </div>
            )}
            {tracking && (
              <button type="button" className="link" onClick={finish}>
                Stop location updates
              </button>
            )}
            <div className="pair">
              <label>
                City
                <select
                  onChange={(e) => {
                    finish();
                    notice("");
                    choose(e.target.value);
                    locate(["", ""]);
                    setPin("");
                    setArea("");
                  }}
                  name="city"
                  value={city}
                >
                  {opts.cities.map((x) => (
                    <option key={x}>{x}</option>
                  ))}
                </select>
              </label>
              <label>
                Budget (₹)
                <input
                  name="budget"
                  required
                  type="number"
                  min="1"
                  max="100000"
                  defaultValue={p.budget}
                />
              </label>
            </div>
            <div className="deliveryBlock">
              <div
                className="row"
                style={{ justifyContent: "space-between", flexWrap: "wrap" }}
              >
                <b>Deliver to</b>
                <a
                  className="mapExternal"
                  target="_blank"
                  rel="noopener noreferrer"
                  href={
                    "https://www.google.com/maps/search/?api=1&query=" +
                    encodeURIComponent(
                      coords[0]
                        ? coords.join(",")
                        : [area, city, pin, "India"].filter(Boolean).join(", "),
                    )
                  }
                >
                  Open Google Maps ↗
                </a>
              </div>
              {opts.mapsKey && (
                <LocationPicker
                  opts={opts}
                  city={city}
                  coords={coords}
                  select={(point, locality, code) => {
                    finish();
                    notice("");
                    locate([point.lat.toFixed(6), point.lng.toFixed(6)]);
                    setArea(locality);
                    setPin(code);
                  }}
                />
              )}
              <label>
                House or flat, building and street
                <input
                  name="address"
                  autoComplete="address-line1"
                  required
                  minLength={4}
                  defaultValue={p.address === "City centre" ? "" : p.address}
                  placeholder="Flat 2, Orchid Towers, 12th Cross"
                  maxLength={300}
                />
              </label>
              <div className="pair">
                <label>
                  Locality
                  <input
                    onChangeCapture={finish}
                    name="locality"
                    autoComplete="address-line2"
                    placeholder="Indiranagar"
                    required
                    minLength={3}
                    value={area}
                    onChange={(e) => setArea(e.target.value)}
                    maxLength={120}
                  />
                </label>
                <label>
                  PIN code
                  <input
                    onChangeCapture={finish}
                    name="pincode"
                    autoComplete="postal-code"
                    required
                    inputMode="numeric"
                    pattern="[1-9][0-9]{5}"
                    maxLength={6}
                    placeholder="560038"
                    value={pin}
                    onChange={(e) => setPin(e.target.value)}
                  />
                </label>
              </div>
              <div className="row">
                <button
                  type="button"
                  className="link"
                  disabled={finding}
                  onClick={() => {
                    finish();
                    showAsk(true);
                  }}
                >
                  {finding
                    ? "Locating…"
                    : coords[0]
                      ? "Use current GPS"
                      : "Use my location for ETA"}
                </button>
                {coords[0] && (
                  <button
                    type="button"
                    onClick={() => {
                      finish();
                      notice("");
                      locate(["", ""]);
                    }}
                  >
                    Clear location
                  </button>
                )}
              </div>
              <small>
                {coords[0]
                  ? "Location selected. Check your flat, street, locality and PIN before saving."
                  : "GPS is optional. Without it, travel time is estimated from the city centre."}
              </small>
              {["lat", "lng"].map((key, i) => (
                <input key={key} name={key} type="hidden" value={coords[i]} />
              ))}
            </div>
            <label>
              Diet
              <select name="diet" defaultValue={p.diet}>
                {Object.entries(diets).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </select>
            </label>
            <b>Allergens to exclude</b>
            <div className="tags">
              {opts.allergens.map((a) => (
                <label key={a}>
                  <input
                    type="checkbox"
                    name="allergens"
                    defaultChecked={p.allergens.includes(a)}
                    value={a}
                  />
                  {a.replace("_", " ")}
                </label>
              ))}
            </div>
            <small>
              Based on listed ingredients. Cross-contact cannot be ruled out.
              {mode === "profile" ? "Saving resets your cart." : ""}
            </small>
          </>
        )}
        {error && <p role="alert">{error}</p>}
        <button className="primary" disabled={wait || finding}>
          {mode === "profile"
            ? onboarding
              ? "Save and continue"
              : "Save preferences"
            : mode === "login"
              ? "Sign in"
              : "Create account"}
        </button>
        {initial === "profile" ? (
          <button
            type="button"
            onClick={async () => {
              try {
                await json("logout", {});
                sessionStorage.removeItem("token");
                sessionStorage.removeItem("registered");
                restart();
              } catch (e) {
                fail((e as Error).message);
              }
            }}
          >
            Sign out
          </button>
        ) : (
          <div className="center switcher">
            <small>
              {mode === "login" ? "New to Twiggy?" : "Already registered?"}
            </small>
            {mode !== "login" && (
              <button
                type="button"
                onClick={() => {
                  fail("");
                  set("login");
                }}
              >
                Sign in
              </button>
            )}
            {mode !== "signup" && (
              <button
                type="button"
                onClick={() => {
                  fail("");
                  set("signup");
                }}
              >
                Create account
              </button>
            )}
          </div>
        )}
      </form>
      {mode === "profile" && opts.googleClient && !opts.linked && (
        <GoogleButton client={opts.googleClient} link restart={restart} />
      )}
    </>
  );
}
