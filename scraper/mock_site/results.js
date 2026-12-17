// AIRIX Fare Lab results page. Quotes come from fares.js, written by
// backend/generate_data.py: the same fare model, flights and seat
// availability as the demonstration data. asof is the collection date being
// simulated; the booking horizon is the departure date minus asof.
//
// Collector contract: each [data-testid=flight-card] has one airline-name
// ("Name · CODE"), one fare-price, flight-times, and sold-out when sold out.
// No other element carries these test ids.
(function () {
  const FARES = window.AIRIX_SITE_FARES || {};
  const RULES = window.AIRIX_SITE_RULES || { airport_charges: {}, gst_rate: 0.05, fuel_share: 0.1 };
  const params = new URLSearchParams(window.location.search);
  const from = params.get("from") || "DEL";
  const to = params.get("to") || "BOM";
  const asof = params.get("asof") || Object.keys(FARES).sort()[0] || "";
  const date = params.get("date") || asof;
  const NAMES = { DEL: "Delhi", BOM: "Mumbai", BLR: "Bengaluru", CCU: "Kolkata", HYD: "Hyderabad", MAA: "Chennai" };
  const DAY_MS = 86400000;

  const $ = (id) => document.getElementById(id);
  const rupees = (n) => "₹" + n.toLocaleString("en-IN");
  const isoDay = (iso, add) => new Date(Date.parse(iso + "T00:00:00Z") + add * DAY_MS).toISOString().slice(0, 10);
  const longDate = (iso, opts) => new Date(iso + "T00:00:00Z").toLocaleDateString("en-IN",
    Object.assign({ day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }, opts || {}));
  const horizonOf = (iso) => Math.round((Date.parse(iso) - Date.parse(asof)) / DAY_MS);
  const quotesFor = (iso) => ((FARES[asof] || {})[from + "-" + to] || {})[String(horizonOf(iso))] || [];

  // Round half to even, as the collector's fare split does.
  function roundHalfEven(x) {
    const r = Math.round(x);
    return Math.abs(x % 1) === 0.5 && r % 2 !== 0 ? r - 1 : r;
  }
  function split(total) {
    const airport = RULES.airport_charges[from] || 0;
    const airline = roundHalfEven((total - airport) / (1 + RULES.gst_rate));
    return { airline: airline, gst: total - airport - airline, airport: airport, total: total };
  }

  // Cosmetic details, fixed per flight code so pages are reproducible.
  function hash(text) {
    let h = 0;
    for (let i = 0; i < text.length; i++) h = (h * 31 + text.charCodeAt(i)) % 100000;
    return h;
  }
  const pad = (n) => String(n).padStart(2, "0");
  function flightOf(q) {
    const h = hash(q[1]);
    const depMin = (5 + (h % 18)) * 60 + [0, 15, 30, 45][h % 4];
    const duration = 90 + (h % 40);
    const arr = (depMin + duration) % 1440;
    const initials = q[0].split(/\s+/).map((w) => w[0]).join("").slice(0, 2).toUpperCase();
    return {
      airline: q[0], code: q[1], fare: q[2], soldOut: q[3] === 1, initials: initials,
      depMin: depMin, duration: duration,
      dep: pad(Math.floor(depMin / 60)) + ":" + pad(depMin % 60),
      arr: pad(Math.floor(arr / 60)) + ":" + pad(arr % 60),
      band: depMin < 540 ? "early" : depMin < 1020 ? "day" : "evening",
    };
  }

  // Header
  $("route-title").textContent = (NAMES[from] || from) + " to " + (NAMES[to] || to);
  $("route-sub").textContent = from + " → " + to + " · " + longDate(date, { weekday: "short" }) + " · one adult, economy";
  $("modify").href = "index.html?" + new URLSearchParams({ asof: asof }).toString();
  $("home").href = $("modify").href;

  // Date strip: only the departure dates that have fares for this route on
  // the collection date, with the lowest available fare on each.
  const strip = $("strip");
  const horizons = Object.keys((FARES[asof] || {})[from + "-" + to] || {}).map(Number).sort((a, b) => a - b);
  horizons.forEach(function (h) {
    const day = isoDay(asof, h);
    const quotes = quotesFor(day);
    const available = quotes.filter((q) => q[3] !== 1).map((q) => q[2]);
    const a = document.createElement("a");
    a.href = "results.html?" + new URLSearchParams({ from: from, to: to, date: day, asof: asof }).toString();
    if (day === date) a.setAttribute("aria-current", "date");
    const label = document.createElement("span");
    label.textContent = longDate(day, { weekday: "short", year: undefined });
    const fare = document.createElement("span");
    fare.className = "day-fare";
    fare.textContent = available.length ? "from " + rupees(Math.min.apply(null, available)) : "sold out";
    a.append(label, fare);
    strip.append(a);
  });

  const flights = quotesFor(date).map(flightOf);

  // Carrier filter, from the flights shown.
  const carriers = Array.from(new Set(flights.map((f) => f.airline))).sort();
  carriers.forEach(function (name) {
    const lab = document.createElement("label");
    lab.className = "check";
    const box = document.createElement("input");
    box.type = "checkbox"; box.name = "carrier"; box.value = name; box.checked = true;
    lab.append(box, " " + name);
    $("carriers").append(lab);
  });

  function card(f, i) {
    const el = document.createElement("article");
    el.className = "card flight-card";
    el.setAttribute("data-testid", "flight-card");
    el.setAttribute("data-sold-out", f.soldOut ? "true" : "false");

    const left = document.createElement("div");
    left.className = "carrier";
    const mono = document.createElement("span");
    mono.className = "mono"; mono.setAttribute("aria-hidden", "true"); mono.textContent = f.initials;
    const info = document.createElement("div");
    const times = document.createElement("div");
    times.className = "times"; times.setAttribute("data-testid", "flight-times");
    times.textContent = f.dep + " → " + f.arr;
    const name = document.createElement("div");
    name.className = "meta"; name.setAttribute("data-testid", "airline-name");
    name.textContent = f.airline + " · " + f.code;
    const dur = document.createElement("div");
    dur.className = "meta";
    dur.textContent = Math.floor(f.duration / 60) + "h " + (f.duration % 60) + "m · Non-stop";
    info.append(times, name, dur);
    left.append(mono, info);

    const right = document.createElement("div");
    right.className = "price-box";
    const price = document.createElement("div");
    price.className = "price"; price.setAttribute("data-testid", "fare-price");
    price.textContent = rupees(f.fare);
    right.append(price);
    if (f.soldOut) {
      const so = document.createElement("span");
      so.className = "badge"; so.setAttribute("data-testid", "sold-out"); so.textContent = "Sold out";
      right.append(so);
    }
    const toggle = document.createElement("button");
    toggle.type = "button"; toggle.className = "btn"; toggle.textContent = "View fare";
    toggle.setAttribute("aria-expanded", "false");
    toggle.setAttribute("aria-controls", "drawer-" + i);
    right.append(toggle);

    const parts = split(f.fare);
    const drawer = document.createElement("div");
    drawer.className = "drawer hidden"; drawer.id = "drawer-" + i;
    const dl = document.createElement("dl");
    [["Base fare (incl. fuel surcharge)", parts.airline], ["GST 5 %", parts.gst],
      ["Airport charges (" + from + ")", parts.airport], ["Total", parts.total]].forEach(function (row, k) {
      const dt = document.createElement("dt"); dt.textContent = row[0];
      const dd = document.createElement("dd"); dd.textContent = rupees(row[1]);
      if (k === 3) { dt.className = "total"; dd.className = "total"; }
      dl.append(dt, dd);
    });
    drawer.append(dl);
    toggle.addEventListener("click", function () {
      const open = toggle.getAttribute("aria-expanded") === "true";
      toggle.setAttribute("aria-expanded", open ? "false" : "true");
      toggle.textContent = open ? "View fare" : "Hide fare";
      drawer.classList.toggle("hidden", open);
    });

    el.append(left, right, drawer);
    return el;
  }

  function render() {
    const sort = $("sort").value;
    const bands = Array.from(document.querySelectorAll("input[name=band]:checked")).map((b) => b.value);
    const chosen = Array.from(document.querySelectorAll("input[name=carrier]:checked")).map((b) => b.value);
    const shown = flights
      .filter((f) => bands.indexOf(f.band) >= 0 && chosen.indexOf(f.airline) >= 0)
      .sort(function (a, b) {
        if (sort === "fastest") return a.duration - b.duration || a.fare - b.fare;
        if (sort === "earliest") return a.depMin - b.depMin || a.fare - b.fare;
        return a.fare - b.fare || a.depMin - b.depMin;
      });
    const list = $("flight-list");
    list.replaceChildren.apply(list, shown.map(card));
    list.classList.toggle("hidden", shown.length === 0);
    $("empty").classList.toggle("hidden", shown.length !== 0);
    $("count-text").textContent = shown.length + (shown.length === 1 ? " flight" : " flights") +
      (shown.length !== flights.length ? " of " + flights.length : "") + " · fares as seen on " + longDate(asof);
  }

  document.querySelectorAll("#sort, input[name=band], input[name=carrier]").forEach(function (el) {
    el.addEventListener("change", render);
  });

  // A short load delay, as on a live site: the collector must wait for the results.
  setTimeout(function () {
    $("loading").classList.add("hidden");
    render();
  }, 300);
})();
