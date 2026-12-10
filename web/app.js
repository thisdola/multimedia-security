"use strict";
const STALE_AFTER = 10; // seconds
const ICONS = {
  good: "M4 12.5l5 5L20 6.5",
  bad: "M6 6l12 12M18 6L6 18",
  warn: "M12 4l9 16H3zM12 10v4M12 17v.5",
  idle: "M12 3a9 9 0 100 18 9 9 0 000-18zM12 8v5l3 2",
};
const $ = (id) => document.getElementById(id);
const clock = (ms) => new Date(ms).toLocaleString();

// only touch the page when something differs, so screen readers hear changes once
function setText(element, text) {
  if (element.textContent !== text) element.textContent = text;
}

function seal(prefix, state, verdict, detail) {
  $(prefix + "-seal").dataset.state = state;
  $(prefix + "-seal").querySelector("path").setAttribute("d", ICONS[state]);
  setText($(prefix + "-verdict"), verdict);
  setText($(prefix + "-detail"), detail);
}

function ago(seconds) {
  if (seconds < 90) return `${Math.max(0, Math.round(seconds))} seconds ago`;
  if (seconds < 5400) return `${Math.round(seconds / 60)} minutes ago`;
  return `${Math.round(seconds / 3600)} hours ago`;
}

let paused = false;
let shown;
let logged = "";
let historyCam; // "all" or a camera folder name for the movement history; undefined until cameras are known
let camera; // the folder name of the camera being shown; undefined until the server says
const withCamera = (path, cam = camera) => (cam === undefined ? path : `${path}?cam=${encodeURIComponent(cam)}`);
const niceName = (name) => name.replace(/_(\d+)$/, ":$1") || "Camera";
const labels = new Map(); // camera folder name -> the name given to it on the dashboard
const turns = new Map(); // camera folder name -> degrees clockwise its pictures are shown turned

function thumb(image) { // a dark frame, so a turned picture has dark bars like the big one
  const frame = document.createElement("span");
  frame.className = "thumb";
  frame.append(image);
  return frame;
}

function turn(image, cam) {
  const degrees = turns.get(cam) || 0;
  image.style.setProperty("--turn", `${degrees}deg`);
  image.style.setProperty("--fit", degrees % 180 ? "0.75" : "1");
}
const displayName = (name) => labels.get(name) || niceName(name);

async function showPicture(received) {
  if (received === shown) return;
  const asked = camera;
  const response = await fetch(withCamera("/latest.png"));
  if (!response.ok || asked !== camera) return;
  const old = $("live-image").src;
  $("live-image").src = URL.createObjectURL(await response.blob());
  if (old) URL.revokeObjectURL(old);
  $("live-image").hidden = false;
  $("empty").hidden = true;
  shown = received;
}

function showLive(picture) {
  if (!picture) return seal("live", "idle", "Waiting", "Nothing received.");
  if (!picture.genuine) return seal("live", "bad", "Not genuine", "The saved picture has no valid signature.");
  if (picture.age > STALE_AFTER) {
    return seal("live", "warn", "Not live", `Genuine, but nothing new since ${ago(picture.age)}. Check that the camera and client are running.`);
  }
  seal("live", "good", "Genuine and live", `Taken ${clock(picture.taken_ms)}.`);
}

function showEvents(events) {
  const key = JSON.stringify(events);
  if (key === logged) return;
  logged = key;
  $("no-events").hidden = events.length > 0;
  $("events").replaceChildren(...events.map((event) => {
    const item = document.createElement("li");
    item.dataset.kind = event.kind;
    const time = document.createElement("time");
    time.textContent = clock(event.time * 1000);
    const message = document.createElement("span");
    message.textContent = event.message;
    item.append(time, message);
    return item;
  }));
}

const kept = new Map(); // capture time -> list item, so pictures are not loaded again

const NAMES = { person: "Person", cat: "Cat", dog: "Dog", car: "Car" };
let peopleOnly = false;
let selecting = false; // choosing pictures to delete instead of opening them
const selected = new Map(); // `${camera}/${taken}` -> {camera, taken}

function historyItem({ taken, camera: cam, label: seen }) {
  const item = document.createElement("li");
  item.dataset.key = `${cam}/${taken}`;
  item.dataset.camera = cam;
  item.dataset.taken = taken;
  const button = document.createElement("button");
  button.type = "button";
  const picture = document.createElement("img");
  picture.src = withCamera(`/history/${taken}.png`, cam);
  turn(picture, cam);
  picture.alt = "";
  picture.loading = "lazy";
  const label = document.createElement("span");
  label.textContent = clock(taken);
  const what = document.createElement("strong");
  what.textContent = NAMES[seen] || "Movement";
  label.prepend(what);
  if (tiles.size > 1) {
    const where = document.createElement("small");
    where.textContent = displayName(cam);
    label.append(where);
  }
  button.append(thumb(picture), label);
  button.setAttribute("aria-label", `${what.textContent}, ${displayName(cam)}: check the picture from ${clock(taken)}`);
  button.addEventListener("click", async () => {
    if (selecting) return toggleSelected(item.dataset.key, { camera: cam, taken });
    const response = await fetch(picture.src);
    if (!response.ok) return;
    $("check-title").scrollIntoView({ block: "start" });
    checkFile(new File([await response.blob()], `${taken}.png`), { camera: cam, taken });
  });
  item.append(button);
  return item;
}

function showSelection() {
  const count = selected.size;
  $("selection").hidden = !selecting;
  $("select-mode").setAttribute("aria-pressed", String(selecting));
  setText($("selected-count"), `${count} selected`);
  setText($("ask-count"), `Delete ${count} ${count === 1 ? "picture" : "pictures"}`);
  $("delete-selected").disabled = count === 0;
  if (count === 0) askDeleteMany(false);
  for (const [key, item] of kept) {
    const on = selected.has(key);
    item.toggleAttribute("data-selected", on);
    const button = item.firstElementChild;
    if (selecting) button.setAttribute("aria-pressed", String(on));
    else button.removeAttribute("aria-pressed");
  }
}

function toggleSelected(key, picture) {
  if (!selected.delete(key)) selected.set(key, picture);
  askDeleteMany(false); // the count changed, so ask again
  showSelection();
}

function askDeleteMany(asking) {
  $("delete-selected").hidden = asking;
  $("delete-many-ask").hidden = !asking;
  if (asking) $("delete-many-no").focus();
}

$("select-mode").addEventListener("click", () => {
  selecting = !selecting;
  if (!selecting) selected.clear();
  $("select-note").hidden = true;
  askDeleteMany(false);
  showSelection();
  setText($("history-note"), historyNote.text());
});
$("select-all").addEventListener("click", () => {
  for (const [key, item] of kept) selected.set(key, { camera: item.dataset.camera, taken: Number(item.dataset.taken) });
  askDeleteMany(false);
  showSelection();
});
$("select-none").addEventListener("click", () => {
  selected.clear();
  showSelection();
});
$("delete-selected").addEventListener("click", () => askDeleteMany(true));
$("delete-many-no").addEventListener("click", () => {
  askDeleteMany(false);
  $("delete-selected").focus();
});
$("delete-many-yes").addEventListener("click", async () => {
  const chosen = new Map(selected);
  const note = $("select-note");
  try {
    const response = await fetch("/api/delete", {
      method: "POST",
      headers: { "Content-Type": "application/octet-stream" },
      body: JSON.stringify({ pictures: [...chosen.values()] }),
    });
    if (!response.ok) {
      note.textContent = (await response.json()).error;
      note.hidden = false;
      askDeleteMany(false);
      return;
    }
    const result = await response.json();
    for (const key of chosen.keys()) { // gone now, not at the next refresh
      kept.delete(key);
      selected.delete(key);
      $("history").querySelector(`[data-key="${CSS.escape(key)}"]`)?.remove();
    }
    if (checked && chosen.has(`${checked.camera}/${checked.taken}`)) {
      latestCheck++; // a check still running must not show the picture again
      checked = null;
      $("result").hidden = true;
      $("remove").hidden = true;
    }
    const left = result.busy ? ` ${result.busy} could not be deleted because they are in use; try again.` : "";
    note.textContent = `${result.deleted} ${result.deleted === 1 ? "picture was" : "pictures were"} deleted. This cannot be undone.${left}`;
    note.hidden = false;
  } catch {
    note.textContent = "Could not delete. Make sure dashboard.py is running.";
    note.hidden = false;
  }
  askDeleteMany(false);
  showSelection();
});

const historyNote = {
  total: 0,
  shown: 0,
  text() {
    if (this.total === 0) {
      return peopleOnly ? "No pictures with a person in them." : "Pictures are kept here when something moves in view.";
    }
    const what = selecting ? "Choose the pictures to delete." : "Select one to check it.";
    return `Showing ${this.shown} of ${this.total}. ${what} All are kept on this computer.`;
  },
};

function showHistory(entries, total) {
  historyNote.total = total;
  historyNote.shown = entries.length;
  setText($("history-note"), historyNote.text());
  const key = (e) => `${e.camera}/${e.taken}`;
  if (entries.map(key).join() === [...kept.keys()].join()) return;
  const items = entries.map((e) => [key(e), kept.get(key(e)) || historyItem(e)]);
  kept.clear();
  for (const [taken, item] of items) kept.set(taken, item);
  $("history").replaceChildren(...kept.values());
  for (const key of selected.keys()) if (!kept.has(key)) selected.delete(key); // scrolled out of the list
  showSelection();
}

const tiles = new Map(); // camera folder name -> {item, image, name, state, received}

function tile(name) {
  const item = document.createElement("li");
  const button = document.createElement("button");
  button.type = "button";
  const image = document.createElement("img");
  image.alt = "";
  const text = document.createElement("span");
  const title = document.createElement("strong");
  const state = document.createElement("em");
  text.append(title, state);
  button.append(thumb(image), text);
  button.addEventListener("click", () => selectCamera(name));
  item.append(button);
  return { item, button, image, title, state };
}

function selectCamera(name) {
  if (name === camera) return;
  $("rename-form").hidden = true;
  camera = name;
  shown = undefined;
  $("live-image").hidden = true;
  $("empty").hidden = false;
  for (const [key, t] of tiles) t.button.setAttribute("aria-pressed", String(key === camera));
}

function showFilter(cameras) {
  $("filter-label").hidden = cameras.length < 2;
  const names = ["all", ...cameras.map((c) => c.name)];
  if (!names.includes(historyCam) && cameras.length > 1) historyCam = "all";
  const select = $("camera-filter");
  const texts = names.map((name) => (name === "all" ? "All cameras" : displayName(name)));
  if ([...select.options].map((o) => o.value + o.textContent).join() !== names.map((n, i) => n + texts[i]).join()) {
    select.replaceChildren(...names.map((name) => {
      const option = document.createElement("option");
      option.value = name;
      option.textContent = name === "all" ? "All cameras" : displayName(name);
      return option;
    }));
  }
  if (cameras.length > 1) select.value = historyCam;
}

$("rotate").addEventListener("click", async () => {
  const target = camera;
  if (target === undefined) return;
  const before = turns.get(target) || 0;
  const next = (before + 90) % 360;
  if (next) turns.set(target, next);
  else turns.delete(target);
  turn($("live-image"), target); // at once; the next refresh confirms it
  for (const item of kept.values()) if (item.dataset.camera === target) turn(item.querySelector("img"), target);
  const tile = tiles.get(target);
  if (tile) turn(tile.image, target);
  try {
    const response = await fetch("/api/rotate", {
      method: "POST",
      headers: { "Content-Type": "application/octet-stream" },
      body: JSON.stringify({ camera: target, degrees: next }),
    });
    if (!response.ok) throw new Error();
  } catch { // not saved, so go back
    if (before) turns.set(target, before);
    else turns.delete(target);
    turn($("live-image"), target);
    for (const item of kept.values()) if (item.dataset.camera === target) turn(item.querySelector("img"), target);
    if (tile) turn(tile.image, target);
  }
});

$("rename").addEventListener("click", () => {
  $("rename-input").value = labels.get(camera) || "";
  $("rename-input").placeholder = niceName(camera);
  $("rename-note").hidden = true;
  $("rename-form").hidden = false;
  $("rename-input").focus();
});
$("rename-cancel").addEventListener("click", () => {
  $("rename-form").hidden = true;
  $("rename").focus();
});
$("rename-form").addEventListener("keydown", (event) => {
  if (event.key === "Escape") $("rename-cancel").click();
});
$("rename-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const target = camera;
  const note = $("rename-note");
  try {
    const response = await fetch("/api/rename", {
      method: "POST",
      headers: { "Content-Type": "application/octet-stream" },
      body: JSON.stringify({ camera: target, name: $("rename-input").value }),
    });
    if (!response.ok) {
      note.textContent = (await response.json()).error;
      note.hidden = false;
      return;
    }
    $("rename-form").hidden = true; // the next refresh shows the new name, within a second
    $("rename").focus();
  } catch {
    note.textContent = "Could not save. Make sure dashboard.py is running.";
    note.hidden = false;
  }
});

$("camera-filter").addEventListener("change", () => {
  historyCam = $("camera-filter").value; // the next refresh shows it, within a second
  kept.clear();
  $("history").replaceChildren();
});

async function showTiles(cameras) {
  $("cameras").hidden = cameras.length < 2;
  $("rename").hidden = cameras.length < 2;
  const turned = new Map(cameras.filter((c) => c.rotation).map((c) => [c.name, c.rotation]));
  if (JSON.stringify([...turned]) !== JSON.stringify([...turns])) {
    turns.clear();
    for (const [name, degrees] of turned) turns.set(name, degrees);
    for (const item of kept.values()) turn(item.querySelector("img"), item.dataset.camera);
  }
  turn($("live-image"), camera);
  const given = new Map(cameras.filter((c) => c.label).map((c) => [c.name, c.label]));
  if (JSON.stringify([...given]) !== JSON.stringify([...labels])) { // renamed: the list shows the old names
    labels.clear();
    for (const [name, label] of given) labels.set(name, label);
    kept.clear();
    $("history").replaceChildren();
  }
  setText($("live-title"), cameras.length < 2 ? "Latest picture" : `Latest picture: ${displayName(camera)}`);
  if (cameras.map((c) => c.name).join() !== [...tiles.keys()].join()) {
    const old = new Map(tiles);
    tiles.clear();
    for (const { name } of cameras) tiles.set(name, old.get(name) || tile(name));
    $("tiles").replaceChildren(...[...tiles.values()].map((t) => t.item));
  }
  for (const { name, picture } of cameras) {
    const t = tiles.get(name);
    t.button.setAttribute("aria-pressed", String(name === camera));
    const [state, text] = !picture ? ["idle", "Waiting"]
      : !picture.genuine ? ["bad", "Not genuine"]
      : picture.age > STALE_AFTER ? ["warn", "Not live"] : ["good", "Live"];
    t.item.dataset.state = state;
    setText(t.title, displayName(name));
    turn(t.image, name);
    setText(t.state, text);
    if (picture && picture.received !== t.received) {
      t.received = picture.received;
      const response = await fetch(withCamera("/latest.png", name));
      if (response.ok) {
        const old = t.image.src;
        t.image.src = URL.createObjectURL(await response.blob());
        if (old) URL.revokeObjectURL(old);
      }
    }
  }
}

async function refresh() {
  try {
    const wanted = peopleOnly;
    const asked = camera;
    const filter = historyCam;
    const query = new URLSearchParams();
    if (asked !== undefined) query.set("cam", asked);
    if (filter !== undefined) query.set("filter", filter);
    if (wanted) query.set("people", "");
    const response = await fetch(`/api/status?${query}`);
    if (!response.ok) { // the camera we were showing is gone
      camera = undefined;
      return setTimeout(refresh, 1000);
    }
    const status = await response.json();
    if (camera === undefined) camera = status.camera;
    showEvents(status.events);
    await showTiles(status.cameras);
    showFilter(status.cameras);
    // with several cameras the first answer was for the camera shown only; the next one has the filter
    const settled = filter !== undefined || status.cameras.length < 2;
    if (settled && wanted === peopleOnly && filter === historyCam) showHistory(status.history, status.history_total);
    if (!paused && asked === camera) {
      if (status.picture) await showPicture(status.picture.received);
      showLive(status.picture);
    }
  } catch {
    seal("live", "bad", "Dashboard stopped", "Start dashboard.py again, then reload this page.");
  }
  setTimeout(refresh, document.hidden ? 5000 : 1000);
}

// all the pictures the list is filtered to (not only those shown), as a ZIP of the signed originals
$("export").addEventListener("click", async () => {
  const query = new URLSearchParams({ filter: historyCam === undefined ? "all" : historyCam });
  if (peopleOnly) query.set("people", "");
  $("export").disabled = true;
  $("export").textContent = "Preparing...";
  const note = $("export-note");
  note.hidden = true;
  try {
    const response = await fetch(`/api/export?${query}`);
    if (!response.ok) {
      note.textContent = (await response.json()).error;
      note.hidden = false;
      return;
    }
    const link = document.createElement("a");
    link.href = URL.createObjectURL(await response.blob());
    link.download = /filename="([^"]+)"/.exec(response.headers.get("Content-Disposition"))?.[1] || "pictures.zip";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 10_000);
  } catch {
    note.textContent = "Could not export. Make sure dashboard.py is running.";
    note.hidden = false;
  } finally {
    $("export").disabled = false;
    $("export").textContent = "Export ZIP";
  }
});

$("people").addEventListener("click", () => {
  peopleOnly = !peopleOnly; // the next refresh shows it, within a second
  $("people").setAttribute("aria-pressed", String(peopleOnly));
});

$("pause").addEventListener("click", () => {
  paused = !paused;
  $("pause").setAttribute("aria-pressed", String(paused));
  $("pause").textContent = paused ? "Resume updates" : "Pause updates";
  if (paused) seal("live", "idle", "Paused", "The picture is not updating.");
});

const VERDICTS = {
  signed: (r) => ["good", "Genuine", `Unchanged since your camera took it, ${clock(r.taken_ms)}.`],
  edited: (r) => ["bad", "Edited", `${r.changed} of ${r.total} blocks were changed, shown in red. Taken ${clock(r.taken_ms)}.`],
  unproven: () => ["warn", "Cannot be verified", "It has your camera's watermark, but that can be copied onto any picture, so it proves nothing."],
  stripped: () => ["warn", "Signature missing", "Re-saving in another program usually does this. Someone who has secret.key could also have made it."],
  unsigned: () => ["bad", "Not signed", "Changed after capture, or not from your camera."],
  unknown: () => ["bad", "Not recognised", "No signature or watermark from your camera was found."],
};

let latestCheck = 0;

let checked = null; // {camera, taken} when the picture being checked is one saved in the history

function askDelete(asking) {
  $("delete").hidden = asking;
  $("delete-ask").hidden = !asking;
  if (asking) $("delete-no").focus();
}

$("delete").addEventListener("click", () => askDelete(true));
$("delete-no").addEventListener("click", () => {
  askDelete(false);
  $("delete").focus();
});
$("delete-yes").addEventListener("click", async () => {
  const target = checked;
  if (!target) return;
  const note = $("delete-note");
  try {
    const response = await fetch("/api/delete", {
      method: "POST",
      headers: { "Content-Type": "application/octet-stream" },
      body: JSON.stringify(target),
    });
    if (target !== checked) return; // another picture was chosen meanwhile
    if (!response.ok) {
      note.textContent = (await response.json()).error;
      note.hidden = false;
      askDelete(false);
      return;
    }
    const key = `${target.camera}/${target.taken}`;
    kept.delete(key);
    $("history").querySelector(`[data-key="${CSS.escape(key)}"]`)?.remove(); // gone now, not at the next refresh
    latestCheck++; // a check still running must not show the picture again
    checked = null;
    $("result").hidden = true;
    $("remove").hidden = true;
    note.textContent = "The picture was deleted. This cannot be undone.";
    note.hidden = false;
  } catch {
    note.textContent = "Could not delete. Make sure dashboard.py is running.";
    note.hidden = false;
    askDelete(false);
  }
});

async function checkFile(file, source = null) {
  if (!file) return;
  const number = ++latestCheck;
  checked = source;
  $("remove").hidden = !source;
  $("delete-note").hidden = true;
  askDelete(false);
  $("result").hidden = false;
  $("result-image").src = "";
  $("result-image").alt = "";
  seal("result", "idle", "Checking", file.name);
  let view;
  let picture = "";
  try {
    const response = await fetch("/api/verify", {
      method: "POST",
      headers: { "Content-Type": "application/octet-stream", "X-File-Name": encodeURIComponent(file.name) },
      body: file,
    });
    const result = await response.json();
    if (!response.ok) {
      view = ["bad", "Could not check", result.error];
    } else {
      view = VERDICTS[result.verdict](result);
      picture = result.map || await new Promise((done) => {
        const reader = new FileReader();
        reader.onload = () => done(reader.result);
        reader.readAsDataURL(file);
      });
    }
  } catch {
    view = ["bad", "Could not check", "Choose a picture smaller than 10 MB, and make sure dashboard.py is running."];
  }
  if (number !== latestCheck) return; // a newer file was chosen meanwhile
  if (picture) {
    $("result-image").src = picture;
    $("result-image").alt = `The checked picture, ${file.name}`;
  }
  $("result-image").parentElement.hidden = !picture;
  seal("result", ...view);
}

$("file").addEventListener("change", () => {
  checkFile($("file").files[0]);
  $("file").value = ""; // so the same file can be checked again
});
for (const type of ["dragover", "dragleave", "drop"]) {
  $("drop").addEventListener(type, (event) => {
    event.preventDefault();
    $("drop").classList.toggle("over", type === "dragover");
    if (type === "drop") checkFile(event.dataTransfer.files[0]);
  });
}

seal("live", "idle", "Waiting", "Nothing received.");
refresh();
