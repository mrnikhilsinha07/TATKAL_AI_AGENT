const $ = (id) => document.getElementById(id),
  form = $("journey"),
  fields = form.elements;
const zone = { timeZone: "Asia/Kolkata" },
  day = (d) => d.toLocaleDateString("sv-SE", zone);
let offset = 0,
  target = null,
  version = 0,
  revision = 0;
const now = () => new Date(Date.now() + offset);
const time = () => now().toLocaleTimeString("en-GB", zone);
function log(message) {
  const li = document.createElement("li"),
    stamp = document.createElement("time");
  stamp.textContent = time() + " IST";
  li.append(message, stamp);
  $("logs").prepend(li);
}
$("clear").onclick = () => $("logs").replaceChildren();
function badge(id, text, good = false) {
  $(id).textContent = text;
  $(id).classList.toggle("good", good);
}
async function api(path, data) {
  const r = await fetch(
    "/api/" + path,
    data
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(data),
        }
      : {},
  );
  if (r.status >= 500 && r.status !== 503)
    throw Error("Server error. Check the local server and retry.");
  const result = await r.json();
  if (!r.ok) {
    const d = result.detail;
    throw Error(
      typeof d === "string" ? d : d[0].msg.replace("Value error, ", ""),
    );
  }
  return result;
}
function tick() {
  $("clock").textContent = time();
  fields.journey_date.min = day(now());
  const s = Math.max(0, Math.ceil((target - now()) / 1000));
  const parts = [s / 86400, (s / 3600) % 24, (s / 60) % 60, s % 60];
  document
    .querySelectorAll("#timer strong")
    .forEach(
      (el, i) =>
        (el.textContent = target
          ? String(Math.floor(parts[i])).padStart(2, "0")
          : "–"),
    );
  if (target && s === 0)
    $("opening").textContent = "Opening time has passed. Check IRCTC manually.";
}
async function countdown() {
  const id = ++version;
  const start = fields.origin_date.value || fields.journey_date.value;
  fields.origin_date.max = fields.journey_date.value;
  target = null;
  tick();
  readiness();
  if (!start) {
    $("opening").textContent = "Select a journey date";
    return;
  }
  try {
    const data = await api(
      "countdown?" +
        new URLSearchParams({ start, travel_class: fields.travel_class.value }),
    );
    if (version !== id) return;
    offset = Date.parse(data.now) - Date.now();
    target = data.opens ? new Date(data.opens) : null;
    $("opening").textContent = target
      ? (sample ? "Mock · Opens " : "Opens ") +
        target.toLocaleDateString("en-IN", {
          ...zone,
          weekday: "short",
          day: "numeric",
          month: "short",
        }) +
        " at " +
        target.toLocaleTimeString("en-US", {
          ...zone,
          hour: "numeric",
          minute: "2-digit",
        }) +
        " IST · " +
        fields.travel_class.value
      : "Tatkal is unavailable for First AC (1A)";
    tick();
    readiness();
  } catch (e) {
    if (id === version) $("opening").textContent = "Countdown unavailable";
  }
}
function dirty() {
  revision++;
  resetReview();
  badge("state", "Draft");
  $("error").textContent = "";
}
form.oninput = (e) => {
  const key = e.target.name;
  if (["source", "destination", "train"].includes(key)) {
    if (sample && key !== "train") fields.train.value = "";
    if (sample) fields.origin_date.value = "";
    sample = false;
  }
  dirty();
  compare();
  if (key !== "passengers") countdown();
};
$("swap").onclick = () => {
  const a = fields.source,
    b = fields.destination;
  [a.value, b.value] = [b.value, a.value];
  dirty();
  fill({ train: "", origin_date: null });
};
function fill(data) {
  if ("train" in data) sample = data.mock === true;
  for (const [key, value] of Object.entries(data))
    if (key !== "mock") fields[key].value = value ?? "";
  compare();
  form.querySelector("details").open = !!fields.origin_date.value;
  countdown();
}
form.onsubmit = async (e) => {
  e.preventDefault();
  const data = Object.fromEntries(new FormData(form));
  if (sample) data.mock = true;
  data.passengers = Number(data.passengers);
  data.origin_date ||= null;
  const token = revision;
  const submit = form.querySelector(".primary");
  submit.disabled = true;
  submit.lastChild.textContent = " Saving…";
  $("error").textContent = "";
  try {
    const saved = await api("journey", data);
    log("Journey preferences saved. No reservation made.");
    if (token === revision) {
      fill(saved);
      badge("state", "Saved", true);
    }
    await refreshTrips();
  } catch (err) {
    $("error").textContent = err.message;
    log("Could not save journey");
  } finally {
    submit.disabled = false;
    submit.lastChild.textContent = " Save journey";
  }
};
function say(text, mine = false) {
  const div = document.createElement("div");
  div.className = mine ? "bubble mine" : "bubble";
  div.textContent = text;
  $("messages").append(div);
  $("messages").scrollTop = $("messages").scrollHeight;
  return div;
}
const chat = $("chat"),
  input = chat.querySelector("input");
for (const btn of $("ideas").querySelectorAll("button"))
  btn.onclick = () => {
    input.value = btn.textContent.trim();
    chat.requestSubmit();
  };
chat.onsubmit = async (e) => {
  e.preventDefault();
  const message = input.value.trim();
  if (!message || input.disabled) return;
  $("ideas").hidden = true;
  say(message, true);
  const pending = say("Reading journey…");
  input.value = "";
  input.disabled = true;
  const token = revision;
  try {
    const {
      fields: patch,
      mode,
      context,
      missing,
    } = await api("chat", {
      message,
      model: $("model").value || null,
      context: conversation,
    });
    const { budget, preference, ...data } = patch;
    badge("mode", mode, mode === "Ollama");
    if (token !== revision) {
      pending.textContent =
        "Your form changed. Send the request again to apply it.";
      return;
    }
    if (!Object.keys(patch).length) {
      pending.textContent =
        "Try “Patna to Delhi tomorrow in sleeper”. I can prepare details but can’t check live availability.";
      return;
    }
    conversation = context;
    if (budget) $("budget").value = budget;
    if (preference) $("preference").value = preference;
    if (preference || budget) saveSettings();
    if (data.source || data.destination || data.journey_date)
      data.origin_date = null;
    if (data.source || data.destination) data.train ??= "";
    dirty();
    fill(data);
    pending.textContent =
      "Updated " +
      Object.entries(patch)
        .filter(([, v]) => v)
        .map(([k, v]) => k.replace("_", " ") + " to " + v)
        .join(", ") +
      (missing.length
        ? ". Please provide " +
          missing.map((x) => x.replace("_", " ")).join(", ") +
          "."
        : ". Review your journey before saving or using it in the agent.");
    log("Journey draft updated using " + mode);
  } catch (err) {
    pending.textContent =
      err instanceof TypeError
        ? "Connection lost. Check the local server and try again."
        : err.message;
  } finally {
    input.disabled = false;
    input.focus();
    $("messages").scrollTop = $("messages").scrollHeight;
  }
};
async function statusCheck() {
  try {
    const s = await api("status");
    offset = Date.parse(s.now) - Date.now();
    await loadModels(s);
    showHealth(s);
  } catch (error) {
    showHealth(null, error.message);
    badge("mode", "Offline");
  }
}
async function init() {
  await statusCheck();
  tick();
  setInterval(tick, 1000);
  setInterval(statusCheck, 60000);
  const today = day(now());
  if (!revision)
    fields.journey_date.value = day(new Date(now().getTime() + 172800000));
  try {
    const saved = await api("journey");
    if (!revision && saved && saved.journey_date >= today) {
      fill(saved);
      badge("state", "Saved", true);
      log("Saved journey restored");
      return;
    }
    if (saved && saved.journey_date < today)
      log("Previous journey expired. Select a new date.");
  } catch {
    log("Could not load saved preferences");
  }
  countdown();
  log("Planner ready · " + $("mode").textContent);
}
