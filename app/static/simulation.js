(() => {
  const path = "/api/simulation/runs",
    rosterKey = "tatkal.test-roster.v1";
  const fixtures = ["A", "B", "C", "D"].map((letter, i) => ({
    alias: "Test " + letter,
    age: 23 + i * 5,
    gender: i % 2 ? "Male" : "Female",
    berth: "No preference",
    enabled: true,
  }));
  function roster() {
    return Array.from($("fixtures").children, (row, i) => {
      const [enabled, age, gender, berth] =
        row.querySelectorAll("input,select");
      return {
        alias: fixtures[i].alias,
        age: Number(age.value),
        gender: gender.value,
        berth: berth.value,
        enabled: enabled.checked,
      };
    });
  }
  function saveProfiles() {
    const profiles = roster();
    if (
      profiles.some(
        (p) => !Number.isInteger(p.age) || p.age < 1 || p.age > 120,
      ) ||
      !profiles.some((p) => p.enabled)
    )
      throw Error("Enable at least one test passenger and check ages (1–120).");
    localStorage.setItem(rosterKey, JSON.stringify(profiles));
    $("rosterTitle").textContent =
      profiles.filter((p) => p.enabled).length +
      " test profiles enabled · auto-select";
    return profiles.filter((p) => p.enabled).map(({ enabled, ...p }) => p);
  }
  function drawRoster() {
    let saved;
    try {
      saved = JSON.parse(localStorage.getItem(rosterKey));
    } catch {}
    fixtures.forEach((profile, i) => {
      const row = node("div", "", "fixture"),
        p = saved?.[i] || profile;
      for (const [field, heading] of Object.entries({
        enabled: profile.alias,
        age: "Age",
        gender: "Gender",
        berth: "Berth",
      })) {
        const label = node("label", heading);
        let control;
        if (field === "age" || field === "enabled") {
          control = node("input", "");
          control.type = field === "age" ? "number" : "checkbox";
          if (field === "enabled") control.checked = p.enabled;
          else {
            control.min = 1;
            control.max = 120;
            control.required = true;
            control.value = p.age;
          }
        } else {
          control = $("profile").elements[field].cloneNode(true);
          control.removeAttribute("name");
          control.value = p[field];
        }
        label.append(control);
        row.append(label);
      }
      $("fixtures").append(row);
    });
    try {
      saveProfiles();
    } catch {
      $("simError").textContent = "Check test profiles and browser storage.";
    }
  }
  drawRoster();
  $("saveRoster").onclick = () => {
    try {
      saveProfiles();
      $("simError").textContent = "";
      $("roster").open = false;
    } catch (e) {
      $("simError").textContent = e.message;
    }
  };
  $("demoTrip").onclick = () => {
    $("instruction").value =
      "New Delhi to Mumbai tomorrow in 3A for two passengers";
  };
  $("draftTrip").onclick = () => {
    if (!form.reportValidity()) return;
    $("instruction").value = [
      fields.source.value,
      "to",
      fields.destination.value,
      "on",
      fields.journey_date.value,
      "in",
      fields.travel_class.value,
      "for",
      fields.passengers.value,
      "passengers",
      sample ? "train " + fields.train.value : "",
    ]
      .join(" ")
      .trim();
  };
  let active = null,
    latest = [],
    selected = null,
    decisions = false,
    signature = "",
    loading = false,
    timer;
  const titles = {
    running: "Running",
    waiting: "Approval required",
    paying: "Mock checkout",
    confirmed: "Confirmed",
    failed: "Failed",
    stopped: "Stopped",
  };
  function view(run) {
    showPlan(run);
    $("percent").textContent = run.progress + "%";
    $("runProgress").value = run.progress;
    $("runTitle").textContent = titles[run.status];
    $("approval").hidden = !(active === run.id && run.status === "waiting");
    const summary = $("runSummary"),
      j = run.trip;
    summary.replaceChildren();
    if (j) {
      summary.append(
        node(
          "div",
          j.source +
            " → " +
            j.destination +
            " · " +
            j.journey_date +
            " · " +
            j.travel_class,
        ),
      );
      if (run.party) summary.append(node("div", run.party.join(", ")));
    }
    if (run.train)
      summary.append(
        node(
          "div",
          run.number + " · " + run.train + " · " + run.departure + " IST",
        ),
        node("b", run.fare + " test credits"),
      );
    if (run.pnr) summary.append(node("div", "Simulated PNR · " + run.pnr));
    if (run.reason) summary.append(node("div", run.reason));
    $("shots").replaceChildren(
      ...run.frames.map((stage) =>
        action(stage, () => {
          $("preview").src = "/api/simulation/frames/" + run.id + "/" + stage;
          $("viewer").showModal();
        }),
      ),
    );
    const events = $("events");
    events.replaceChildren(
      ...run.events
        .filter((e) => !decisions || e.decision)
        .map((e) => {
          const line = node("div", "");
          line.append(
            node("time", new Date(e.time).toLocaleTimeString("en-GB", zone)),
            e.text,
          );
          return line;
        }),
    );
    if (!events.childElementCount) events.textContent = "No decisions yet.";
    events.scrollTop = events.scrollHeight;
  }
  $("dismiss").onclick = () => $("viewer").close();
  function render() {
    const run = latest.find((r) => r.id === (active || selected)) || latest[0];
    const next = JSON.stringify([active, run, decisions, latest.length]);
    if (signature === next) return;
    signature = next;
    $("startAgent").disabled = !!active || loading;
    $("stopAgent").disabled = $("emergency").disabled = !active;
    badge(
      "runState",
      active ? titles[run?.status] || "Starting" : "Idle",
      !active,
    );
    if (run) view(run);
    $("pastRuns").replaceChildren(
      ...latest.map((r) =>
        item(
          titles[r.status] + " · " + (r.pnr || r.reason || r.scenario),
          [
            displayDate(r.started),
            r.trip?.source,
            r.trip?.destination,
            r.number,
          ]
            .filter(Boolean)
            .join(" · "),
          action("Inspect", () => {
            if (active) {
              $("simError").textContent =
                "Finish the current run to inspect history.";
              return;
            }
            selected = r.id;
            render();
            $("simulation").scrollIntoView();
          }),
        ),
      ),
    );
    if (!latest.length) $("pastRuns").textContent = "No simulations yet.";
  }
  for (const id of ["eventsTab", "decisionsTab"])
    $(id).onclick = () => {
      decisions = id === "decisionsTab";
      $("eventsTab").setAttribute("aria-pressed", String(!decisions));
      $("decisionsTab").setAttribute("aria-pressed", String(decisions));
      render();
    };
  let generation = 0,
    revisionTag = "";
  async function poll() {
    clearTimeout(timer);
    const token = ++generation;
    try {
      const response = await fetch(path, {
        headers: revisionTag ? { "If-None-Match": revisionTag } : {},
      });
      if (token !== generation) return;
      if (response.status === 304) {
        if ($("simError").textContent.startsWith("Agent unavailable"))
          $("simError").textContent = "";
        return;
      }
      if (!response.ok) throw Error("Agent unavailable");
      const data = await response.json();
      if (token !== generation) return;
      if ($("simError").textContent.startsWith("Agent unavailable"))
        $("simError").textContent = "";
      revisionTag = response.headers.get("ETag");
      active = data.active;
      latest = data.runs;
      showAnalytics(data.analytics);
      $("clearMemory").disabled = !!active || loading;
      if (!latest.length && $("runProgress").value > 0) location.reload();
      render();
    } catch {
      $("simError").textContent = "Agent unavailable. Reconnecting…";
    } finally {
      if (token === generation) timer = setTimeout(poll, active ? 450 : 5000);
    }
  }
  async function post(command, data) {
    $("simError").textContent = "";
    try {
      const r = await fetch(
        command ? path + "/" + active + "/" + command : path,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(data),
        },
      );
      if (!r.ok) {
        const d = (await r.json()).detail;
        throw Error(
          typeof d === "string"
            ? d
            : "Check your journey instruction and test profiles.",
        );
      }
      selected = null;
    } catch (e) {
      $("simError").textContent = e.message;
    } finally {
      revisionTag = "";
      loading = false;
      signature = "";
      await poll();
    }
  }
  $("launch").onsubmit = (e) => {
    e.preventDefault();
    if (active || loading) return;
    try {
      const profiles = saveProfiles();
      saveSettings();
      loading = true;
      $("startAgent").disabled = true;
      badge("runState", "Starting");
      post("", {
        message: $("instruction").value,
        preference: $("preference").value,
        model: $("model").value || null,
        budget: $("budget").value ? Number($("budget").value) : null,
        scenario: $("scenario").value,
        profiles,
      });
    } catch (e) {
      $("simError").textContent = e.message;
      $("roster").open = true;
    }
  };
  $("stopAgent").onclick = () => post("stop", {});
  $("emergency").onclick = () => post("emergency", {});
  $("approve").onclick = () => {
    $("approval").hidden = true;
    post("approve", { confirm: true });
  };
  showPlan({});
  poll();
})();
