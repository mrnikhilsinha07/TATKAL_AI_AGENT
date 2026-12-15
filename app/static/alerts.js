const historyKey = "tatkal.alerts.v1",
  optIn = "tatkal.desktop";
function desktopEnabled() {
  return (
    "Notification" in window &&
    Notification.permission === "granted" &&
    localStorage.getItem(optIn) === "yes"
  );
}
function showAlerts() {
  try {
    const supported = "Notification" in window;
    const enabled = desktopEnabled();
    $("notify").disabled = !supported;
    $("notify").textContent = enabled
      ? "Disable desktop alerts"
      : "Enable desktop alerts";
    $("notice").textContent = !supported
      ? "Desktop notifications unavailable in this browser."
      : Notification.permission === "denied"
        ? "Notifications blocked. Allow them in browser site settings."
        : enabled
          ? "Desktop alerts enabled."
          : "In-page reminders only.";
    const history = JSON.parse(localStorage.getItem(historyKey) || "[]");
    $("history").replaceChildren(
      ...history.map((h) =>
        item(h.message, displayDate(h.at) + " · " + h.delivery),
      ),
    );
    if (!history.length) $("history").textContent = "No reminders yet.";
  } catch {
    $("notice").textContent = "Enable browser storage for reminders.";
  }
}
$("notify").onclick = async () => {
  try {
    const allowed =
      !desktopEnabled() &&
      (await Notification.requestPermission()) === "granted";
    localStorage.setItem(optIn, allowed ? "yes" : "no");
    showAlerts();
  } catch {
    $("notice").textContent =
      "Unable to enable alerts. Check browser permissions.";
  }
};
function checkAlerts() {
  try {
    const history = JSON.parse(localStorage.getItem(historyKey) || "[]");
    const instant = now();
    for (const { journey: j, opens } of trips) {
      const remaining = Date.parse(opens) - instant;
      if (!(remaining > 0 && remaining <= 900000)) continue;
      const minutes = Math.ceil(remaining / 60000);
      if (![15, 5, 1].includes(minutes)) continue;
      const id = JSON.stringify([
        j.train,
        j.source,
        j.destination,
        j.travel_class,
        opens,
        minutes,
        j.mock,
      ]);
      if (history.some((h) => h.id === id)) continue;
      const message =
        (j.mock ? "Mock · " : "") +
        j.source +
        " → " +
        j.destination +
        " · " +
        j.travel_class +
        (j.train ? " · " + j.train : "") +
        " · Tatkal opens in " +
        minutes +
        " min";
      let delivery = "In page";
      if (desktopEnabled()) {
        try {
          new Notification("Tatkal reminder", { body: message, tag: id });
          delivery = "Desktop requested";
        } catch {
          delivery = "Desktop unavailable · in page";
        }
      }
      history.unshift({ id, message, delivery, at: instant });
      localStorage.setItem(historyKey, JSON.stringify(history.slice(0, 200)));
      log(message);
      showAlerts();
    }
  } catch {
    $("notice").textContent =
      "Reminder storage unavailable. Check browser settings.";
  }
}
window.addEventListener("storage", (e) => {
  if ([historyKey, optIn].includes(e.key)) showAlerts();
});
showAlerts();
