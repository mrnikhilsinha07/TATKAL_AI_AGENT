// Keep the current conversation in this page only. Model and budget are
// non-sensitive preferences, separate from the encrypted passenger vault.
let conversation = {};
const preferencesKey = "tatkal.agent.settings.v1";
let savedSettings = {};
try {
  savedSettings =
    JSON.parse(localStorage.getItem(preferencesKey) || "{}") || {};
} catch {}
$("preference").value = savedSettings.preference || "fast";
$("budget").value = savedSettings.budget || "";
function saveSettings() {
  savedSettings = {
    preference: $("preference").value,
    budget: $("budget").value,
    model: $("model").value,
  };
  try {
    localStorage.setItem(preferencesKey, JSON.stringify(savedSettings));
  } catch {
    $("memoryMessage").textContent =
      "Preferences are available only for this session.";
  }
}
$("budget").onchange = $("preference").onchange = saveSettings;
$("model").onchange = () => {
  saveSettings();
  loadModels().catch(() => badge("mode", "Offline"));
};
$("newChat").onclick = () => {
  conversation = {};
  $("messages").replaceChildren();
  $("ideas").hidden = false;
  $("chat").reset();
  revision++;
  say("New chat. Your saved journeys and form are unchanged.");
};
async function loadModels(status) {
  const { models, default: preferred } = status || (await api("models"));
  const choice = savedSettings.model || "";
  const selected = choice || preferred;
  const installed = selected !== "rules" && models.includes(selected);
  $("model").replaceChildren(
    new Option("Default · " + preferred, ""),
    new Option("Local rules", "rules"),
  );
  for (const name of new Set([...models, choice]))
    if (name && name !== "rules")
      $("model").append(
        new Option(name + (models.includes(name) ? "" : " (offline)"), name),
      );
  $("model").value = choice;
  badge("mode", installed ? "Ollama" : "Local rules", installed);
  $("modelNote").textContent = installed
    ? "Using " + selected + " with local validation."
    : selected === "rules"
      ? "Using deterministic local rules."
      : "Ollama model unavailable. Using local rules.";
  $("mode").title = $("modelNote").textContent;
}
const taskLabels = {
  plan_journey: "Plan journey",
  select_passengers: "Select passengers",
  search_trains: "Rank trains",
  reserve_simulated: "Run simulator",
  observe: "Check seats & approval",
  evaluate: "Verify ticket",
};
function showPlan(run) {
  const tasks =
    run.tasks ||
    Object.keys(taskLabels).map((name) => ({ name, status: "pending" }));
  $("planSteps").replaceChildren(
    ...tasks.map(({ name, status }, index) => {
      const step = node("div", "", "task " + status);
      step.append(
        node("span", index + 1 + ". " + taskLabels[name]),
        node("small", status),
      );
      return step;
    }),
  );
  $("engine").textContent = run.model
    ? [
        run.model,
        run.preference,
        run.budget ? run.budget + " credit limit" : "",
      ]
        .filter(Boolean)
        .join(" · ")
    : "";
  const list = $("rankings");
  list.replaceChildren();
  if (!run.recommendations?.length) return;
  list.append(node("h3", "Recommendation scores · simulated"));
  for (const t of run.recommendations) {
    const row = node("details", "", "rank");
    const headline = node("summary", "");
    const label =
      t.number === run.number
        ? "Selected"
        : !t.eligible
          ? t.over
            ? "Over budget"
            : "Unavailable"
          : "Eligible";
    headline.append(
      node("b", t.score + "/100"),
      " " + t.number + " · " + t.name + " — " + label,
    );
    row.append(
      headline,
      node("p", t.reason),
      node(
        "small",
        Object.entries(t.parts)
          .map(([key, value]) => key + " +" + value)
          .join(" · "),
      ),
    );
    row.open = t.number === run.number;
    list.append(row);
  }
}
function showAnalytics(stats) {
  $("analytics").replaceChildren(
    ...Object.entries(stats).map(([key, value]) => {
      const tile = node("div", "");
      tile.append(
        node("b", value.toLocaleString()),
        node("small", key === "credits" ? "Test credits spent" : key),
      );
      return tile;
    }),
  );
}
$("clearMemory").onclick = async () => {
  if (
    !confirm(
      "Clear saved journeys, simulator tickets, decisions, logs, screenshots and seat counts for this database? This also resets preferences, reminders and test profiles in this browser. Encrypted passenger profiles are kept. This cannot be undone.",
    )
  )
    return;
  try {
    await api("simulation/clear", { confirm: true });
    for (const key of [
      preferencesKey,
      "tatkal.test-roster.v1",
      historyKey,
      optIn,
    ])
      localStorage.removeItem(key);
    location.reload();
  } catch (e) {
    $("memoryMessage").textContent = e.message;
  }
};
