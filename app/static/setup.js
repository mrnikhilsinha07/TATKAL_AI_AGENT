function showHealth(status, error) {
  const online = Boolean(status?.database);
  $("localHealth").classList.toggle("healthy", online);
  $("localHealth").textContent = online
    ? "Local server online · Encrypted journeys"
    : error?.startsWith("Journey data")
      ? error
      : "Local system unavailable · Check the launcher";
  $("apiState").textContent = online ? "Online" : "Check server";
  $("dbState").textContent = online ? "Encrypted" : "Check database";
  $("aiState").textContent =
    online && status.models.length
      ? status.models.length + " available"
      : "Local rules available";
  if (status) {
    const chosen =
      $("wizard").open && $("welcomeStep").hidden
        ? $("setupModel").value
        : $("model").value;
    $("setupModel").replaceChildren(
      ...Array.from($("model").options, (option) => option.cloneNode(true)),
    );
    $("setupModel").value = chosen;
    if ($("setupModel").selectedIndex < 0) $("setupModel").value = "rules";
  }
  $("setupHint").textContent = status?.models.length
    ? "Choose an installed model or use local rules."
    : "No local models detected. Local rules will handle requests.";
}

(() => {
  const dialog = $("wizard"),
    setupKey = "tatkal.onboarded.v1";
  const steps = [
    ["welcomeStep", "Your local travel planner"],
    ["modelStep", "Choose an assistant"],
    ["safetyStep", "Practise safely"],
  ];
  let step;
  function display(index) {
    step = index;
    steps.forEach(([id], i) => ($(id).hidden = i !== step));
    $("stepNumber").textContent = "STEP 0" + (step + 1) + " / 03";
    $("wizardTitle").textContent = steps[step][1];
    $("setupBack").hidden = step === 0;
    $("setupNext").textContent = step === 2 ? "Open dashboard" : "Continue";
    $("wizardTitle").focus();
  }
  function open() {
    if ($("setupModel").options.length > 1)
      $("setupModel").value = $("model").value;
    dialog.showModal();
    display(0);
  }
  $("systemSetup").onclick = open;
  $("checkAgain").onclick = $("scanModels").onclick = async (event) => {
    const button = event.currentTarget;
    button.disabled = true;
    await statusCheck();
    button.disabled = false;
  };
  $("dismissSetup").onclick = () => dialog.close();
  $("setupBack").onclick = () => display(step - 1);
  $("setupNext").onclick = () => {
    if (step < 2) return display(step + 1);
    $("model").value = $("setupModel").value;
    $("model").dispatchEvent(new Event("change"));
    try {
      localStorage.setItem(setupKey, "done");
    } catch {}
    dialog.close();
  };
  const links = Array.from(document.querySelectorAll("nav a"));
  function highlight() {
    const current =
      links
        .filter(
          (link) =>
            document.querySelector(link.hash).getBoundingClientRect().top <=
            140,
        )
        .pop() || links[0];
    for (const link of links) {
      link.classList.toggle("active", link === current);
      if (link === current) link.setAttribute("aria-current", "location");
      else link.removeAttribute("aria-current");
    }
  }
  window.addEventListener("scroll", highlight, { passive: true });
  highlight();
  try {
    if (!localStorage.getItem(setupKey)) open();
  } catch {
    open();
  }
})();
