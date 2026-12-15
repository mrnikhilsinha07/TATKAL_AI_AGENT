const storageKey = "tatkal.profiles.v1",
  encoder = new TextEncoder();
let vault = null,
  key = null,
  salt = null,
  editing = null,
  snapshot = null,
  busy = false;
const randomBytes = (n) => crypto.getRandomValues(new Uint8Array(n));
function cancelEdit() {
  editing = null;
  $("profile").reset();
  $("store").textContent = "Add passenger";
  $("cancel").hidden = true;
}
function lock() {
  key = vault = salt = snapshot = null;
  cancelEdit();
  $("private").hidden = $("lock").hidden = true;
  $("unlock").hidden = false;
  $("unlock").reset();
  $("profileError").textContent = "";
  try {
    const exists = !!localStorage.getItem(storageKey);
    $("confirmLabel").hidden = exists;
    $("confirmSecret").required = !exists;
    $("access").textContent = exists
      ? "Unlock profiles"
      : "Create encrypted storage";
  } catch {
    $("profileError").textContent = "Allow browser storage to use profiles.";
  }
  resetReview();
}
async function writeVault(next) {
  const iv = randomBytes(12);
  const cipher = await crypto.subtle.encrypt(
    { name: "AES-GCM", iv },
    key,
    encoder.encode(JSON.stringify(next)),
  );
  if (!key || localStorage.getItem(storageKey) !== snapshot)
    throw Error("Storage changed");
  const encoded = JSON.stringify({
    salt: [...salt],
    iv: [...iv],
    cipher: [...new Uint8Array(cipher)],
  });
  localStorage.setItem(storageKey, encoded);
  snapshot = encoded;
  vault = next;
}
$("unlock").onsubmit = async (event) => {
  event.preventDefault();
  if (busy) return;
  busy = true;
  $("access").disabled = true;
  $("access").textContent = "Unlocking…";
  $("profileError").textContent = "";
  try {
    snapshot = localStorage.getItem(storageKey);
    const stored = JSON.parse(snapshot);
    if (!stored && $("secret").value !== $("confirmSecret").value) {
      $("confirmSecret").value = "";
      $("access").textContent = "Create encrypted storage";
      $("profileError").textContent =
        "Passphrases differ. Confirm the same passphrase.";
      return;
    }
    $("confirmSecret").value = "";
    salt = stored ? new Uint8Array(stored.salt) : randomBytes(16);
    const material = await crypto.subtle.importKey(
      "raw",
      encoder.encode($("secret").value),
      "PBKDF2",
      false,
      ["deriveKey"],
    );
    $("secret").value = "";
    key = await crypto.subtle.deriveKey(
      { name: "PBKDF2", salt, iterations: 600000, hash: "SHA-256" },
      material,
      { name: "AES-GCM", length: 256 },
      false,
      ["encrypt", "decrypt"],
    );
    if (stored) {
      const raw = await crypto.subtle.decrypt(
        { name: "AES-GCM", iv: new Uint8Array(stored.iv) },
        key,
        new Uint8Array(stored.cipher),
      );
      if (!key || localStorage.getItem(storageKey) !== snapshot)
        throw Error("Storage changed");
      vault = JSON.parse(new TextDecoder().decode(raw));
    } else await writeVault({ people: [], assignments: {} });
    $("private").hidden = $("lock").hidden = false;
    $("unlock").hidden = true;
    renderPeople();
  } catch {
    lock();
    $("profileError").textContent =
      "Cannot unlock. Check your passphrase, browser storage and secure connection.";
  } finally {
    busy = false;
    $("access").disabled = false;
  }
};
function assignmentKey(trip) {
  return trip ? JSON.stringify([trip.id, trip.journey]) : "";
}
function selectedIds() {
  return vault?.assignments[assignmentKey(current())] || [];
}
async function update(change) {
  if (!vault || busy) {
    renderPeople();
    return;
  }
  busy = true;
  $("profileError").textContent = "";
  try {
    const next = structuredClone(vault);
    change(next);
    await writeVault(next);
    $("review").checked = false;
    cancelEdit();
  } catch {
    $("profileError").textContent =
      "Could not save changes. Check browser storage and unlock again.";
  } finally {
    busy = false;
    renderPeople();
  }
}
function renderPeople() {
  $("people").replaceChildren();
  readiness();
  if (!vault) return;
  const trip = current(),
    ids = selectedIds();
  for (const person of vault.people) {
    const { id, fullName, age, gender, berth } = person;
    const select = node("input", "");
    select.type = "checkbox";
    select.checked = ids.includes(id);
    select.setAttribute("aria-label", "Select " + fullName);
    select.disabled =
      !trip || (!select.checked && ids.length >= trip.journey.passengers);
    select.onchange = () =>
      update((next) => {
        next.assignments[assignmentKey(trip)] = select.checked
          ? [...ids, id]
          : ids.filter((x) => x !== id);
      });
    const edit = action("Edit", () => {
      editing = id;
      for (const field of $("profile").elements)
        if (field.name) field.value = person[field.name];
      $("store").textContent = "Save changes";
      $("cancel").hidden = false;
      $("profile").elements.fullName.focus();
    });
    const remove = action("Delete", () => {
      if (confirm("Delete this passenger from all journeys?"))
        update((next) => {
          next.people = next.people.filter((p) => p.id !== id);
          for (const list of Object.values(next.assignments))
            if (list.includes(id)) list.splice(list.indexOf(id), 1);
        });
    });
    $("people").append(
      item(fullName, [age, gender, berth].join(" · "), select, edit, remove),
    );
  }
}
$("profile").onsubmit = (e) => {
  e.preventDefault();
  const data = Object.fromEntries(new FormData(e.target));
  data.fullName = data.fullName.trim();
  if (!/^\p{L}[\p{L}\p{M} .’'-]*$/u.test(data.fullName)) {
    $("profileError").textContent = "Enter a passenger name.";
    return;
  }
  update((next) => {
    if (editing)
      Object.assign(
        next.people.find((p) => p.id === editing),
        data,
      );
    else next.people.push({ ...data, id: crypto.randomUUID() });
  });
};
$("cancel").onclick = cancelEdit;
$("lock").onclick = lock;
window.addEventListener("storage", (e) => {
  if (e.key === storageKey || !e.key) lock();
});
window.addEventListener("pagehide", lock);
lock();

// Clear decrypted records even if an unattended tab stays open.
let lastInteraction = Date.now();
for (const event of ["keydown", "pointerdown"])
  document.addEventListener(event, () => {
    lastInteraction = Date.now();
  });
function checkVaultTimeout() {
  if (vault && Date.now() - lastInteraction >= 10 * 60 * 1000) lock();
}
document.addEventListener("visibilitychange", checkVaultTimeout);
setInterval(checkVaultTimeout, 15000);
