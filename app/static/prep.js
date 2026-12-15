let catalog = { stations: {}, trains: [] },
  sample = false,
  trips = [];
function node(tag, text, cls = "") {
  const el = document.createElement(tag);
  el.className = cls;
  el.textContent = text;
  return el;
}
function action(text, handler) {
  const button = node("button", text);
  button.type = "button";
  button.onclick = handler;
  return button;
}
function item(title, note, ...buttons) {
  const row = node("div", "", "item");
  const info = node("div", ""),
    actions = node("div", "", "actions");
  info.append(node("b", title), node("small", note));
  actions.append(...buttons);
  row.append(info, actions);
  return row;
}
function stationName(value) {
  const normalized = value.trim().toLowerCase();
  return (
    Object.entries(catalog.stations).find(([name, codes]) =>
      [name, ...codes].some((x) => x.toLowerCase() === normalized),
    )?.[0] || value.trim()
  );
}
function compare() {
  const from = stationName(fields.source.value),
    to = stationName(fields.destination.value);
  const selected =
    sample && catalog.trains.find((t) => t.number === fields.train.value);
  fields.origin_date.readOnly = !!selected;
  $("selection").textContent = selected ? "Mock · " + selected.name : "";
  if (selected && fields.journey_date.value) {
    const start = new Date(fields.journey_date.value + "T00:00:00Z");
    start.setUTCDate(start.getUTCDate() - selected.days);
    fields.origin_date.value = start.toISOString().slice(0, 10);
    $("selection").textContent += " · starts " + fields.origin_date.value;
    if (!selected.classes.includes(fields.travel_class.value))
      $("selection").textContent += " · class unsupported";
  }
  const term = $("filter").value.toLowerCase().trim();
  const order = $("order").value;
  const score = (t) =>
    order === "fast"
      ? 0
      : Number(
          order === "morning"
            ? !/^(0[6-9]|1[01])/.test(t.departure)
            : parseInt(t.departure) < 17,
        );
  const matches = catalog.trains
    .filter(
      (t) =>
        (!from || t.source === from) &&
        (!to || t.destination === to) &&
        t.classes.includes(fields.travel_class.value) &&
        (t.name + " " + t.number).toLowerCase().includes(term),
    )
    .sort((a, b) => score(a) - score(b) || a.minutes - b.minutes);
  const list = $("matches");
  list.replaceChildren();
  if (!catalog.trains.length) {
    list.textContent = "Sample timetable unavailable. Enter a train manually.";
    return;
  }
  if (!from && !to && !term) {
    list.textContent = "Enter a route above or search by train name or number.";
    return;
  }
  if (!matches.length)
    list.textContent =
      "No sample matches. Change the route, class or filter, or enter a train manually.";
  matches.forEach((t, i) => {
    const active = selected?.number === t.number;
    const row = item(
      t.number + " · " + t.name,
      t.source +
        " → " +
        t.destination +
        " · " +
        t.departure +
        " IST · " +
        Math.floor(t.minutes / 60) +
        "h " +
        (t.minutes % 60) +
        "m · " +
        (t.days
          ? "Starts at Demo Junction the previous day"
          : "Starts on boarding day") +
        " · " +
        t.classes.join(" / "),
      action(
        active ? "Selected ✓" : i === 0 ? "Select top match" : "Select",
        () => {
          dirty();
          fill({
            mock: true,
            train: t.number,
            source: t.source,
            destination: t.destination,
          });
          log("Sample train selected · " + t.number);
          form.scrollIntoView({ block: "center" });
        },
      ),
    );
    row.classList.toggle("selected", active);
    list.append(row);
  });
}
$("filter").oninput = $("order").onchange = compare;
$("example").onclick = () => {
  dirty();
  $("filter").value = "";
  fill({
    source: "New Delhi",
    destination: "Mumbai Central",
    train: "",
    origin_date: null,
  });
};
function current() {
  if (!$("state").classList.contains("good")) return;
  return trips.find(
    ({ journey: j }) =>
      !!j.mock === sample &&
      Object.entries(j).every(
        ([k, v]) => k === "mock" || fields[k].value === String(v ?? ""),
      ),
  );
}
function resetReview() {
  $("verified").checked = $("review").checked = false;
  renderPeople();
}
function readiness() {
  const trip = current(),
    count = selectedIds().length,
    expected = Number(fields.passengers.value);
  const checks = [
    [!!trip, "Journey saved"],
    [!!fields.train.value, "Train number selected"],
    [!!target && target > now(), "Tatkal opening ahead"],
    [
      !!vault && count === expected,
      `Passengers selected · ${count} / ${expected}`,
    ],
  ];
  $("checks").replaceChildren(
    ...checks.map(([ok, label]) =>
      node("div", (ok ? "✓  " : "○  ") + label, "check"),
    ),
  );
  const ready =
    checks.every(([ok]) => ok) && $("review").checked && $("verified").checked;
  badge(
    "ready",
    ready ? (sample ? "Demo ready" : "Prepared") : "Incomplete",
    ready,
  );
  $("advice").textContent = sample
    ? "Mock schedule only. Verify a real train on IRCTC before booking."
    : ready
      ? "Preparation complete. Confirm availability on IRCTC."
      : "Save your journey, select passengers and complete the checklist.";
}
$("verified").onchange = $("review").onchange = readiness;
function displayDate(iso) {
  return (
    new Date(iso).toLocaleString("en-IN", {
      ...zone,
      dateStyle: "medium",
      timeStyle: "short",
    }) + " IST"
  );
}
function drawTrips() {
  $("upcoming").replaceChildren();
  $("past").replaceChildren();
  for (const { id, journey: j, opens } of [...trips].sort(
    (a, b) => Date.parse(a.opens || 0) - Date.parse(b.opens || 0),
  )) {
    const load = action("Load", () => {
      dirty();
      fill(j);
      badge("state", "Saved", true);
      renderPeople();
      $("dashboard").scrollIntoView();
    });
    const remove = action("Remove", async () => {
      if (!confirm("Remove this saved journey and its reminders?")) return;
      try {
        const r = await fetch("/api/journeys/" + id, { method: "DELETE" });
        if (!r.ok && r.status !== 404) throw Error();
        if (current()?.id === id) dirty();
        await refreshTrips();
      } catch {
        $("scheduleError").textContent =
          "Unable to remove journey. Check your connection.";
      }
    });
    const name = j.mock
      ? catalog.trains.find((t) => t.number === j.train)?.name
      : "";
    const row = item(
      (j.mock ? "Mock · " : "") +
        j.source +
        " → " +
        j.destination +
        " · " +
        j.travel_class,
      [
        j.train,
        name,
        "Board " + j.journey_date,
        "Start " + (j.origin_date || j.journey_date),
        opens ? "Opening " + displayDate(opens) : "No Tatkal for 1A",
      ]
        .filter(Boolean)
        .join(" · "),
      load,
      remove,
    );
    $(opens && Date.parse(opens) > now() ? "upcoming" : "past").append(row);
  }
  if (!$("upcoming").childElementCount)
    $("upcoming").textContent =
      "No upcoming openings. Save a journey to schedule reminders.";
  $("other").hidden = !$("past").childElementCount;
}
let refreshVersion = 0;
async function refreshTrips() {
  const token = ++refreshVersion;
  $("refresh").textContent = "Loading…";
  try {
    const data = await api("journeys");
    if (token !== refreshVersion) return;
    trips = data;
    if ($("state").classList.contains("good") && !current()) dirty();
    $("scheduleError").textContent = "";
    drawTrips();
    renderPeople();
    checkAlerts();
  } catch {
    $("scheduleError").textContent =
      "Cannot refresh schedule. Check the server and retry.";
  } finally {
    if (token === refreshVersion) $("refresh").textContent = "Refresh";
  }
}
$("refresh").onclick = refreshTrips;
async function startPlanner() {
  try {
    catalog = await api("catalog");
    for (const [name, codes] of Object.entries(catalog.stations)) {
      for (const value of new Set([name, ...codes]))
        $("stations").append(new Option([name, ...codes].join(" · "), value));
    }
  } catch {
    log("Sample routes unavailable");
  }
  await init();
  compare();
  await refreshTrips();
  setInterval(refreshTrips, 60000);
  let past = false;
  setInterval(() => {
    checkAlerts();
    const elapsed = !!target && target <= now();
    if (past !== elapsed) {
      past = elapsed;
      readiness();
      drawTrips();
    }
  }, 1000);
}
window.addEventListener("DOMContentLoaded", startPlanner);
