// Jam Ubat web page. No build step, no external libraries.
// All text from the model is shown with textContent, never innerHTML.
(() => {
  "use strict";

  const CFG = window.APP_CONFIG || {};
  const API = String(CFG.apiUrl || "").replace(/\/$/, "");
  // The stage demo phone may carry its own key (frontend/demokey.js: #demokey=<key>, #demokey=clear); else the public one.
  let demoKeyChange = null;
  try {
    demoKeyChange = window.JamDemoKey.take(location.hash, localStorage);
    if (demoKeyChange) history.replaceState(null, "", location.pathname + location.search);   // never left in the address bar
  } catch (e) { /* storage blocked: the public key is used */ }
  // Pasted into a tab where the app is already open, only the # part changes and the page does not load again.
  window.addEventListener("hashchange", () => { if (location.hash.startsWith("#demokey=")) location.reload(); });
  const KEY = (() => {
    try { return window.JamDemoKey.key(String(CFG.apiKey || ""), localStorage); } catch (e) { return String(CFG.apiKey || ""); }
  })();
  const MAX_PHOTOS = 10;
  const MAX_SIDE = 1600;
  const SLOTS = ["morning", "noon", "evening", "bedtime"];
  const EN_FIX_AS_NEEDED = (n) => `When needed, at most ${n} a day`;
  const EN_FIX_WHEN_NEEDED = "When needed (no reminder)";
  // The usual times (same as the server's), and the range each time of day may be moved within.
  const USUAL_TIMES = { morning: "08:00", noon: "13:00", evening: "19:00", bedtime: "22:00" };
  const TIME_RANGE = { morning: ["04:00", "11:00"], noon: ["10:30", "16:00"], evening: ["15:30", "21:30"], bedtime: ["19:00", "23:59"] };
  const TIMES_KEY = "jamubat.times.v1";
  const COLOUR_EMOJI = { red: "🔴", blue: "🔵", green: "🟢", orange: "🟠", purple: "🟣" };
  const SLOT_EMOJI = { morning: "🌅", noon: "☀️", evening: "🌙", bedtime: "🛏️" };
  const $ = (s) => document.querySelector(s);
  const SVG_NS = "http://www.w3.org/2000/svg";
  const ICONS = {
    morning: '<path d="M4 20h24M8 20a8 8 0 0 1 16 0" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/><path d="M16 5v4M6 9l2.5 2.5M26 9l-2.5 2.5" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/><path d="M8 25h16" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/>',
    noon: '<circle cx="16" cy="16" r="6" fill="none" stroke="currentColor" stroke-width="2.4"/><path d="M16 3v4M16 25v4M3 16h4M25 16h4M6.8 6.8l2.8 2.8M22.4 22.4l2.8 2.8M6.8 25.2l2.8-2.8M22.4 9.6l2.8-2.8" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/>',
    evening: '<path d="M21 5a11 11 0 1 0 6 15A9 9 0 0 1 21 5z" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linejoin="round"/>',
    bedtime: '<path d="M4 24V9M4 18h24v6M4 18v-4h8a4 4 0 0 1 4 4" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/><path d="M20 6h5l-5 5h5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>',
  };
  function slotIcon(slot) {
    const svg = document.createElementNS(SVG_NS, "svg");
    svg.setAttribute("viewBox", "0 0 32 32");
    svg.setAttribute("aria-hidden", "true");
    svg.innerHTML = ICONS[slot]; // fixed icons above, never model text
    return svg;
  }

  const state = {
    refills: {},       // the family's own refill dates: {"NAME|strength": "YYYY-MM-DD"}
    photos: [],        // {src, base64, format, demo, status, error, label}
    used: [],          // photos that were read, in medicine-number order
    labels: [],
    plan: null,
    notes: {},
    history: [],
    confirmed: {},
    lang: $("#lang input:checked").value,
    busy: false,
  };

  if (!API) $("#notConnected").hidden = false;

  // ---------- small helpers ----------
  function el(tag, attrs = {}, ...children) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v === null || v === undefined || v === false) continue;
      if (k === "class") node.className = v;
      else if (k === "text") node.textContent = v;
      else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
      else node.setAttribute(k, v === true ? "" : v);
    }
    for (const c of children.flat()) {
      if (c === null || c === undefined || c === false) continue;
      node.append(c instanceof Node ? c : document.createTextNode(String(c)));
    }
    return node;
  }
  const T = () => window.I18N[state.lang];
  const EN = () => window.I18N.en;
  // The family's set-up and review pages: Chinese and Malay when chosen, otherwise English.
  const RV = () => (["zh", "ms"].includes(state.lang) ? T() : EN());
  const U = () => RV().ui;
  const localToday = () => new Date().toLocaleDateString("en-CA"); // YYYY-MM-DD
  function fmtDate(iso) {
    if (!iso) return "";
    const [y, m, d] = iso.split("-");
    return `${d}/${m}/${y}`;
  }
  function fmtAmount(x) {
    const whole = Math.floor(x);
    const frac = { 0.25: "¼", 0.5: "½", 0.75: "¾" }[Math.round((x - whole) * 100) / 100];
    if (frac) return (whole ? String(whole) : "") + frac;
    return String(Math.round(x * 100) / 100);
  }
  function doseText(med, t = T()) {
    if (med.dose_unit === "application") return t.unit.application; // a cream: no number, just "apply on the skin"
    if (med.dose_amount === null || med.dose_amount === undefined) return "";
    let unit = t.unit[med.dose_unit] || t.unit.other;
    if (Array.isArray(unit)) unit = med.dose_amount <= 1 ? unit[0] : unit[1];
    return `${fmtAmount(med.dose_amount)} ${unit}`;
  }
  const medTitle = (m, t = T()) => `${m.name || t.medicine(m.number)}${m.strength ? " " + m.strength : ""}`;
  const badge = (m, t = T()) => el("span", { class: `badge c-${m.colour}`, title: t.colours[m.colour], text: m.number });
  const byNumber = () => Object.fromEntries(state.plan.medicines.map((m) => [m.number, m]));
  // Traditional (e.g. Chinese herbal) and modern medicines together: tell the doctor or pharmacist first.
  const herbMix = (plan) => plan.medicines.some((m) => m.traditional) && plan.medicines.some((m) => !m.traditional);

  function reasons(m, t = T()) {
    // Several labels in one photo: only one was read; the one next step is a photo of each label.
    if (m.notes.includes("several_labels")) return [t.reasonSeveral];
    const out = [];
    // No directions on the photo at all: one clear next step instead of "dose unclear, times unclear, ...".
    const noDirections = m.notes.includes("no_directions");
    if (noDirections) out.push(t.reasonNoDirections);
    const covered = ["dose_amount", "dose_unit", "times_per_day", "strength", "quantity", "dispensed_date"];
    for (const note of m.notes) {
      if (noDirections && covered.includes(note.split(":")[1])) continue;
      const [kind, field] = note.split(":");
      if (kind === "unclear" || kind === "missing") {
        out.push(t.reason[field] || (field === "max_times_per_day" ? t.reasonMaxTimes
          : field === "dose_unit" ? t.reasonDoseUnit : t.reason.missing));
      }
      if (kind === "too_many_times") out.push(t.reason.too_many);
      if (kind === "often_weekly") out.push(t.reasonOftenWeekly);
      if (kind === "times_mismatch") out.push(t.reasonTimesMismatch);
      if (kind === "course_done") out.push(t.reasonCourseDone(fmtDate(m.course_end)));
      if (kind === "unknown_unit") out.push(t.reason.unit);
    }
    return out.length ? [...new Set(out)] : [t.reason.missing];
  }
  function courseNote(m, t = T()) {
    const note = m.notes.find((n) => n.startsWith("course:"));
    return note && m.course_end ? t.course(Number(note.split(":")[1]), fmtDate(m.course_end)) : null;
  }

  function setStatus(kind, ...content) {
    const box = $("#runStatus");
    box.className = `notice ${kind}`;
    box.replaceChildren(...content);
    box.hidden = content.length === 0;
  }
  function setBusy(busy) {
    state.busy = busy;
    $("#goBtn").disabled = busy || state.photos.length === 0;
    $("#demoBtn").disabled = busy;
    $("#demoFiveBtn").disabled = busy;
    $("#fileInput").disabled = busy;
    $("#cameraInput").disabled = busy;
    $("#lang").disabled = busy;
    renderThumbs();
  }

  // Every failure ends in a short "try again" message, never a raw error. API Gateway gives up at 29 s (504);
  // the page stops waiting at 35 s in case the phone's connection hangs.
  const API_WAIT_MS = 35000;
  async function api(path, body, method = "POST") {
    const known = U().errors;
    if (!API) throw new Error(known.offline);
    const stop = new AbortController();
    const timer = setTimeout(() => stop.abort(), API_WAIT_MS);
    let resp;
    try {
      resp = await fetch(API + path, {
        method,
        headers: { "Content-Type": "application/json", "x-api-key": KEY },
        body: method === "GET" ? undefined : JSON.stringify(body || {}),
        signal: stop.signal,
      });
    } catch (e) {
      throw new Error(stop.signal.aborted ? known[504] : known.network);
    } finally {
      clearTimeout(timer);
    }
    let data = {};
    try { data = await resp.json(); } catch (e) { /* not JSON */ }
    if (!resp.ok) {
      // Server errors and time-outs: our own words in the chosen language. 4xx: the server's reason (photo too large).
      const own = resp.status >= 500 ? known[resp.status] : null;
      const error = new Error(own || data.error || known[resp.status] || `${known[502]} (${resp.status})`);
      error.status = resp.status;
      throw error;
    }
    return data;
  }

  // ---------- photos ----------
  function loadImage(url) {
    return new Promise((resolve, reject) => {
      const img = new Image();
      img.onload = () => resolve(img);
      img.onerror = () => reject(new Error("Can't open this photo. Please use a JPG or PNG photo."));
      img.src = url;
    });
  }
  async function shrinkPhoto(file) {
    const url = URL.createObjectURL(file);
    try {
      const img = await loadImage(url);
      const scale = Math.min(1, MAX_SIDE / Math.max(img.naturalWidth, img.naturalHeight));
      const canvas = document.createElement("canvas");
      canvas.width = Math.round(img.naturalWidth * scale);
      canvas.height = Math.round(img.naturalHeight * scale);
      const ctx = canvas.getContext("2d");
      ctx.fillStyle = "#fff";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
      const dataUrl = canvas.toDataURL("image/jpeg", 0.85);
      return { src: dataUrl, base64: dataUrl.split(",")[1], format: "jpeg", demo: false, status: "ready" };
    } finally {
      URL.revokeObjectURL(url);
    }
  }
  function blobToBase64(blob) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result).split(",")[1]);
      reader.onerror = reject;
      reader.readAsDataURL(blob);
    });
  }
  async function demoPhoto(i) {
    return samplePhoto(`demo/label-${i}.jpg`);
  }
  // 17 Dec: the stage laptop is the organisers' (no files of ours on it), so the several-labels test photo (made-up
  // labels, eval/multi/five.jpg) is a sample too: one tap shows the "several labels" hold on any computer.
  async function samplePhoto(src) {
    const blob = await (await fetch(src)).blob();
    return { src, base64: await blobToBase64(blob), format: "jpeg", demo: true, status: "ready" };
  }

  function renderThumbs() {
    const box = $("#thumbs");
    box.replaceChildren(...state.photos.map((p, i) => {
      let status;
      const u = U();
      if (p.status === "reading") status = el("div", { class: "status" }, el("span", { class: "spinner" }), ` ${u.photoReading}`);
      else if (p.status === "done") status = el("div", { class: "status", text: `✓ ${(p.label && p.label.drug_name) || u.photoRead}` });
      else if (p.status === "error") status = el("div", { class: "status", text: `⚠ ${p.error}` });
      else status = el("div", { class: "status", text: p.demo ? u.photoSample(i + 1) : u.photoN(i + 1) });
      // A second photo of the box, for a label that doesn't print the strength (mg).
      const boxBtn = state.busy || p.demo ? null : el("button", {
        class: "box-btn", type: "button", title: p.extra ? u.boxRemove : u.boxTitle,
        onclick: () => { if (p.extra) { delete p.extra; p.label = null; p.status = "ready"; renderThumbs(); } else { boxFor = p; $("#boxInput").click(); } },
      }, p.extra ? u.boxPhotoDone : u.boxPhoto);
      return el("div", { class: "thumb" },
        el("img", { src: p.src, alt: `Label photo ${i + 1}` }),
        p.extra ? el("img", { class: "box-img", src: p.extra.src, alt: `Box photo ${i + 1}` }) : null,
        status,
        boxBtn,
        state.busy ? null : el("button", { class: "x", type: "button", title: "Remove", "aria-label": `Remove photo ${i + 1}`,
          onclick: () => removePhoto(p) }, "✕"));
    }));
    $("#goBtn").disabled = state.busy || state.photos.length === 0;
  }

  // Two ways in: "Take a photo" opens the camera straight away (the doctor's request, 15 Dec); "Choose photos" opens the album.
  async function addPhotoFiles(event) {
    const files = [...event.target.files];
    event.target.value = "";
    if (state.photos.some((p) => p.demo)) state.photos = [];
    const room = MAX_PHOTOS - state.photos.length;
    if (files.length > room) setStatus("warn", U().tooMany(MAX_PHOTOS, room));
    for (const file of files.slice(0, Math.max(room, 0))) {
      try {
        state.photos.push(await shrinkPhoto(file));
      } catch (e) {
        setStatus("warn", e.message);
      }
    }
    renderThumbs();
  }
  $("#fileInput").addEventListener("change", addPhotoFiles);
  $("#cameraInput").addEventListener("change", addPhotoFiles);

  let boxFor = null;
  let backFor = null;
  $("#boxInput").addEventListener("change", async (event) => {
    const file = event.target.files[0];
    event.target.value = "";
    if (backFor) {
      const p = backFor;
      backFor = null;
      if (file) await readWithBack(p, file);
      return;
    }
    if (!file || !boxFor || !state.photos.includes(boxFor)) return;
    try {
      const shrunk = await shrinkPhoto(file);
      boxFor.extra = { src: shrunk.src, base64: shrunk.base64, format: shrunk.format };
      boxFor.label = null;   // the box photo changes what is read: read this one again
      boxFor.status = "ready";   // Codex T13, 17 Dec: a "done" photo with no reading broke the thumbnails and froze the buttons
    } catch (e) {
      setStatus("warn", e.message);
    }
    boxFor = null;
    renderThumbs();
  });

  // Take a medicine off the clock (the doctor stopped it, or a wrong photo). The others stay.
  async function removeMedicine(i) {
    if (state.busy || !state.labels[i]) return;
    const photo = state.used[i];
    state.labels.splice(i, 1);
    state.used.splice(i, 1);
    state.usedBefore = state.used;
    if (photo) {
      const k = state.photos.indexOf(photo);
      if (k >= 0) state.photos.splice(k, 1);
    }
    const confirmed = {};
    for (const [n, v] of Object.entries(state.confirmed)) {
      const index = Number(n) - 1;
      if (index < i) confirmed[index + 1] = v;
      else if (index > i) confirmed[index] = v;
    }
    state.confirmed = confirmed;
    if (!state.labels.length) {
      try { localStorage.removeItem(SAVE_KEY); } catch (e) { /* storage blocked */ }
      window.location.reload();
      return;
    }
    setBusy(true);
    try {
      await makePlan();
      setStatus("ok", "✓ Removed from the clock. The other medicines stay.");
    } catch (e) {
      setStatus("warn", e.message);
    }
    setBusy(false);
  }
  function removePhoto(p) {
    const index = state.used.indexOf(p);
    if (index >= 0 && state.plan) {
      if (window.confirm(U().removePhotoAsk)) removeMedicine(index);
      return;
    }
    state.photos.splice(state.photos.indexOf(p), 1);
    setBusy(false);
  }

  // The front of a box had no directions: read the front and the back together, then rebuild the clock.
  async function readWithBack(p, file) {
    const index = state.used.indexOf(p);
    if (index < 0 || state.busy) return;
    setBusy(true);
    setStatus("info", el("span", { class: "spinner" }), " Reading the front and the back of the box together…");
    try {
      const shrunk = await shrinkPhoto(file);
      p.extra = { src: shrunk.src, base64: shrunk.base64, format: shrunk.format };
      const result = await api("/read-label", { image_base64: p.base64, format: p.format,
        extra: [{ image_base64: p.extra.base64, format: p.extra.format }] });
      p.label = result.label;
      state.labels[index] = JSON.parse(JSON.stringify(result.label));
      delete state.confirmed[index + 1];
      await makePlan();
      setStatus("ok", "✓ Read again with the back of the box. Please check what it says below.");
    } catch (e) {
      setStatus("warn", e.message);
    }
    setBusy(false);
    renderThumbs();
  }

  $("#demoBtn").addEventListener("click", async () => {
    // The samples make a new clock: never replace a family's real clock without asking.
    if (state.labels.some((l) => !l._demo) && !window.confirm(U().replaceAsk)) return;
    setBusy(true);
    setStatus("info", el("span", { class: "spinner" }), ` ${U().loadingSamples}`);
    $("#runStatus").scrollIntoView({ block: "center", behavior: "smooth" });
    try {
      state.photos = await Promise.all([1, 2, 3, 4, 5].map(demoPhoto));
    } catch (e) {
      setStatus("warn", U().sampleLoadFail);
      setBusy(false);
      return;
    }
    setBusy(false);
    run();
  });
  $("#demoFiveBtn").addEventListener("click", async () => {
    if (state.labels.some((l) => !l._demo) && !window.confirm(U().replaceAsk)) return;
    setBusy(true);
    setStatus("info", el("span", { class: "spinner" }), ` ${U().loadingSamples}`);
    $("#runStatus").scrollIntoView({ block: "center", behavior: "smooth" });
    try {
      state.photos = [await samplePhoto("demo/five-in-one.jpg")];
    } catch (e) {
      setStatus("warn", U().sampleLoadFail);
      setBusy(false);
      return;
    }
    setBusy(false);
    run();
  });

  // ---------- main flow ----------
  async function run() {
    if (!state.photos.length || state.busy) return;
    setBusy(true);
    const started = performance.now();
    state.history = [];
    $("#chat").replaceChildren();
    // Cheaper and faster (16 Dec): only photos that have no reading yet go to the AI: new ones, a retaken one, one
    // whose box photo was added or removed, or one that failed. Before, every press read every photo again
    // (retaking 1 of 5 labels = 10 AI calls; now 2). Each photo is still read twice (the reading and the check).
    const toRead = state.photos.filter((p) => !p.label || p.status !== "done");
    for (const p of toRead) { p.status = "ready"; p.error = null; p.label = null; }
    setStatus("info", el("span", { class: "spinner" }),
      ` ${toRead.length ? U().reading(toRead.length, CFG.trial ? "Claude" : "Amazon Bedrock") : U().building}`);
    $("#runStatus").scrollIntoView({ block: "center", behavior: "smooth" });   // so it never looks frozen

    await Promise.all(toRead.map(async (p) => {
      p.status = "reading";
      renderThumbs();
      try {
        const body = { image_base64: p.base64, format: p.format };
        if (p.extra) body.extra = [{ image_base64: p.extra.base64, format: p.extra.format }];
        const result = await api("/read-label", body);
        p.label = result.label;
        p.status = "done";
      } catch (e) {
        p.status = "error";
        p.error = e.message;
      }
      renderThumbs();
    }));

    state.used = state.photos.filter((p) => p.status === "done");
    const failed = state.photos.length - state.used.length;
    if (!state.used.length) {
      setStatus("warn", U().noneRead);
      setBusy(false);
      return;
    }
    // Medicines already on the clock whose photo is no longer on this page (a saved clock: photos are never kept)
    // stay; the new photos are added after them. Sample labels never mix with real ones.
    const readNow = state.used;
    const demo = readNow.some((p) => p.demo);
    const keep = [];
    if (!demo) {
      state.labels.forEach((label, i) => {
        const photo = (state.usedBefore || [])[i];
        if (!label._demo && !(photo && state.photos.includes(photo))) keep.push({ label, number: i + 1 });
      });
    }
    if (keep.length + readNow.length > 10) {
      setStatus("warn", U().upTo10(keep.length));
      setBusy(false);
      return;
    }
    const confirmed = {};
    keep.forEach((k, j) => { if (state.confirmed[k.number]) confirmed[j + 1] = true; });
    state.confirmed = confirmed;
    state.labels = [...keep.map((k) => k.label),
      ...readNow.map((p) => ({ ...JSON.parse(JSON.stringify(p.label)), _demo: !!p.demo }))];
    state.used = [...keep.map(() => null), ...readNow];
    state.usedBefore = state.used;
    if (!keep.length) state.startedAt = localToday();   // a new clock starts its week today
    try {
      setStatus("info", el("span", { class: "spinner" }), ` ${U().building}`);
      await makePlan();
      const seconds = ((performance.now() - started) / 1000).toFixed(1);
      const u = U();
      const parts = [u.done(seconds, toRead.length || readNow.length)];
      if (keep.length) parts.push(u.kept(keep.length));
      if (failed) parts.push(u.failed(failed));
      setStatus(failed ? "warn" : "ok", parts.join(""));
      setView("setup");
      $("#stepReview").scrollIntoView({ behavior: "smooth", block: "start" });
      if (!tourSeen().review) setTimeout(() => startTour("review"), 700);
    } catch (e) {
      setStatus("warn", e.message);
    }
    setBusy(false);
  }
  $("#goBtn").addEventListener("click", run);
  // full = the whole walkthrough ("How to use"); otherwise the short first-time one.
  const homeTour = (full) => startTour("home", () => setView("home"), full ? TOUR.home : TOUR.homeShort);
  $("#openToday").addEventListener("click", () => {
    if (window.JamTour.active()) window.JamTour.end(true);
    setView("home");
    if (!tourSeen().home) setTimeout(() => homeTour(false), 350);
  });

  async function makePlan() {
    const result = await api("/plan", { labels: state.labels, language: state.lang, today: localToday() });
    state.plan = result.plan;
    applyTimes(state.plan);
    applyRefills(state.plan);
    state.notes = result.notes || {};
    // An undated medicine starts the day it is first put on the clock; keep that day, so opening the clock again
    // tomorrow does not move its course end or refill date.
    state.plan.medicines.forEach((m, i) => {
      const label = state.labels[i];
      if (label && !label.dispensed_date && !label.start_date && m.start) label.start_date = m.start;
    });
    renderAll();
    saveClock();
  }

  // ---------- The family's own medicine times ----------
  // A tester: "some people take their medicine early, around 6 to 7 am; noon could be later, around 2 pm".
  // The family moves the four times of day; the medicines and doses do not change. Kept on this phone only.
  function loadTimes() {
    try {
      const saved = JSON.parse(localStorage.getItem(TIMES_KEY) || "null");
      if (!saved) return null;
      const ok = SLOTS.every((s) => /^\d{2}:\d{2}$/.test(saved[s] || ""));
      return ok ? saved : null;
    } catch (e) { return null; }
  }
  function applyTimes(plan) {
    if (plan) plan.slot_times = { ...plan.slot_times, ...(loadTimes() || {}) };
  }
  // ---------- The family's own refill dates ----------
  // A tester: the refill date couldn't be changed (no quantity on the label, or the clinic gave another date).
  // The date the family types replaces the worked-out one everywhere: Refill tab, calendar alarm, WhatsApp message.
  const refillKey = (m) => `${String(m.name || `#${m.number}`).toUpperCase()}|${m.strength || ""}`;
  function applyRefills(plan) {
    if (!plan) return;
    for (const m of plan.medicines) {
      if (!("refill_by_auto" in m)) m.refill_by_auto = m.refill_by || null;
      const own = state.refills[refillKey(m)];
      m.refill_by = own || m.refill_by_auto;
      m.refill_manual = !!own;
    }
  }
  function setRefill(m, value) {
    if (/^\d{4}-\d{2}-\d{2}$/.test(value || "")) state.refills[refillKey(m)] = value;
    else delete state.refills[refillKey(m)];
    applyRefills(state.plan);
    renderRefill();
    renderWhatsApp();
    saveClock();
  }

  function timesProblem(times, t) {
    for (const s of SLOTS) {
      const [lo, hi] = TIME_RANGE[s];
      if (!times[s] || times[s] < lo || times[s] > hi) return t.times.range(t.slots[s]);
    }
    for (let i = 1; i < SLOTS.length; i++) if (times[SLOTS[i]] <= times[SLOTS[i - 1]]) return t.times.order;
    return null;
  }
  function timesControl(t) {
    const current = state.plan.slot_times;
    const inputs = {};
    const msg = el("p", { class: "times-msg", role: "status" });
    const rows = SLOTS.map((s) => {
      inputs[s] = el("input", { type: "time", step: "300", value: current[s], min: TIME_RANGE[s][0], max: TIME_RANGE[s][1],
        "aria-label": t.slots[s] });
      return el("label", { class: "times-row" }, slotIcon(s), el("span", { text: t.slots[s] }), inputs[s]);
    });
    const apply = (times) => {
      if (times) localStorage.setItem(TIMES_KEY, JSON.stringify(times));
      else localStorage.removeItem(TIMES_KEY);
      state.plan.slot_times = { ...USUAL_TIMES, ...(times || {}) };
      renderAll();
      saveClock();
      const box = document.querySelector("#printable .times-box");
      if (box) {
        box.open = true;
        const note = box.querySelector(".times-msg");
        if (note) { note.className = "times-msg ok"; note.textContent = `✓ ${t.times.hint}`; }
      }
    };
    return el("details", { class: "times-box no-print" },
      el("summary", { text: t.times.btn }),
      el("p", { class: "hint", text: t.times.note }),
      rows,
      el("div", { class: "row" },
        el("button", { type: "button", onclick: () => {
          const times = Object.fromEntries(SLOTS.map((s) => [s, inputs[s].value]));
          const problem = timesProblem(times, t);
          if (problem) { msg.className = "times-msg warn"; msg.textContent = problem; return; }
          apply(times);
        } }, t.times.save),
        el("button", { type: "button", class: "link-btn", onclick: () => apply(null) }, t.times.reset)),
      msg);
  }

  // ---------- Saved on this phone ----------
  // The finished clock is kept in this phone's browser only (localStorage), never on our servers, so it is still there
  // tomorrow, also without internet. Label photos are not kept. "Delete from this phone" removes it.
  const SAVE_KEY = "jamubat.clock.v1";
  let installPrompt = null;
  let saveFailed = false;
  function saveClock() {
    saveFailed = false;
    try {
      localStorage.setItem(SAVE_KEY, JSON.stringify({
        v: 1, savedAt: new Date().toISOString(), lang: state.lang,
        plan: state.plan, labels: state.labels, notes: state.notes, confirmed: state.confirmed, refills: state.refills,
        startedAt: state.startedAt,
      }));
    } catch (e) { saveFailed = true; }   // storage full or blocked: the clock still works until the page closes
    renderSaved();
  }
  // Codex T15, 17 Dec: a saved or sent clock that is valid JSON but the wrong shape (plan {} with no medicines) broke
  // the start of the app on every reload. Such a clock is ignored, like broken JSON.
  function clockShapeOk(c) {
    return !!(c && c.plan && typeof c.plan === "object" && Array.isArray(c.plan.medicines) && Array.isArray(c.labels));
  }
  function loadClock() {
    try {
      const saved = JSON.parse(localStorage.getItem(SAVE_KEY) || "null");
      return saved && saved.v === 1 && clockShapeOk(saved) ? saved : null;
    } catch (e) { return null; }
  }
  function renderSaved() {
    const bar = $("#savedBar");
    if (bar && saveFailed) {
      bar.hidden = false;
      bar.replaceChildren(el("p", { class: "save-failed" }, el("b", { text: U().saveFailedB }), U().saveFailed));
      return;
    }
    const saved = loadClock();
    if (!bar || !saved) { if (bar) bar.hidden = true; return; }
    const when = new Date(saved.savedAt);
    const stamp = `${fmtDate(when.toLocaleDateString("en-CA"))} ${when.toTimeString().slice(0, 5)}`;
    const iPhone = /iPhone|iPad|iPod/.test(navigator.userAgent) && !window.navigator.standalone;
    bar.hidden = false;
    bar.replaceChildren(
      el("p", {}, el("b", { text: U().savedOn(stamp) }),
        U().keptHere(!!(navigator.serviceWorker && navigator.serviceWorker.controller))),
      el("div", { class: "row" },
        installPrompt ? el("button", { type: "button", onclick: async () => {
          installPrompt.prompt();
          await installPrompt.userChoice.catch(() => null);
          installPrompt = null;
          renderSaved();
        } }, U().addHome) : null,
        el("button", { type: "button", class: "danger", onclick: startOver }, U().startOver)),
      ...(iPhone ? [el("p", { class: "hint", text: U().iPhone })] : []));
  }
  // Delete the saved clock from this phone and start again (asks first). Also on Today, the first page (Alvin, 16 Dec:
  // starting again shouldn't need Family > the bottom of the page, e.g. between demo runs).
  function startOver() {
    if (window.confirm(U().startOverAsk)) {
      localStorage.removeItem(SAVE_KEY);
      window.location.reload();
    }
  }
  window.addEventListener("beforeinstallprompt", (event) => {
    event.preventDefault();          // show our own button instead, next to the saved clock
    installPrompt = event;
    renderSaved();
  });

  // First-time walkthrough (testers: "the first time is hard"; a guide card seen again and again is annoying).
  // Part 1 on the first visit (language, photos, samples, make); part 2 the first time a clock appears. Once each;
  // "How to use" shows them again.
  const TOUR_KEY = "jamubat.tour.v1";
  // Part 1 on the first visit; "review" the first time labels are read; "home" the first time Today opens: it walks
  // through Today, the whole-day clock and every Family section (Alvin: first-time users couldn't find things).
  const TOUR = {
    // What opens by itself is ONE step with one "Got it" (Alvin's aunt, 15 Dec: Next / Back / Skip confused her).
    // "How to use" still shows the full walkthroughs (introFull, home).
    intro: [{ sel: 'label[for="cameraInput"]', key: "photos" }],
    introFull: [{ sel: 'label[for="cameraInput"]', key: "photos" }, { sel: "#demoBtn", key: "sample" }, { sel: "#goBtn", key: "make" }],
    clock: [],
    review: [{ sel: "#reviewTally", key: "reviewOne" }],   // check first, then the button at the bottom
    home: [
      { sel: "#todayNow > *", key: "now", before: () => setView("home") },
      { sel: "#today .day-list", key: "dayList" },
      { sel: "#today .today-actions button", key: "fullBtn" },
      { sel: "#clockLang", key: "fullClock", before: () => setView("clock") },
      { sel: "#today .today-actions button:last-child", key: "familyBtn", before: () => setView("home") },
      { sel: "#famWeek", key: "famWeek", before: () => setView("family") },
      { sel: "#famAsk > summary", key: "famAsk" },   // first on Family (mentor, 17 Dec: make Ask easier to find)
      { sel: "#famShare > summary", key: "famShare" },
      { sel: "#famMeds > summary", key: "famMeds" },
      { sel: "#famRemind > summary", key: "famRemind" },
      { sel: '#stepOutput [data-go="home"]', key: "back" },
    ],
    // What opens by itself the first time: 3 steps. Wilson (14 Dec): 11 taps before he could see the clock was
    // "kacau"; the full walkthrough above is still on "How to use" on Today.
    homeShort: [{ sel: "#todayNow > *", key: "now", before: () => setView("home") }],
  };
  function tourSeen() {
    try { return JSON.parse(localStorage.getItem(TOUR_KEY) || "{}") || {}; } catch (e) { return {}; }
  }
  function markTour(part) {
    try { localStorage.setItem(TOUR_KEY, JSON.stringify({ ...tourSeen(), [part]: true })); } catch (e) { /* storage blocked */ }
  }
  const tourUi = () => {
    const t = T().tour;
    return { text: (key) => t.steps[key] || EN().tour.steps[key], next: t.next, back: t.back, skip: t.skip, done: t.done };
  };
  function startTour(part, then, steps = TOUR[part]) {
    window.JamTour.run(steps, tourUi, () => { markTour(part); if (then) then(); });
  }

  function renderTourLabel() { $("#guideBtn").textContent = T().tour.reopen; }
  $("#guideBtn").addEventListener("click", () => {
    if (state.view !== "setup") setView("setup");
    startTour("intro", null, TOUR.introFull);
  });
  // Using the control the tour points at ends the first part.
  for (const selector of ["#demoBtn", "#demoFiveBtn", "#goBtn", "#fileInput", "#cameraInput"]) {
    $(selector).addEventListener(selector.endsWith("Input") ? "change" : "click", () => {
      if (window.JamTour.active()) window.JamTour.end(true);
    });
  }

  $("#lang").addEventListener("change", async () => {
    state.lang = $("#lang input:checked").value;
    try { localStorage.setItem(LANG_KEY, state.lang); } catch (e) { /* storage blocked */ }
    renderTourLabel();
    window.JamTour.refresh();
    renderChips();
    renderTrial();
    if (!state.plan) return;
    setBusy(true);
    try {
      await makePlan();
    } catch (e) {
      renderAll();          // fixed phrases still switch language; printed notes stay as printed
      setStatus("warn", e.message);
    }
    setBusy(false);
  });

  // The daily home (testers: "something is missing, it isn't easy"): when a clock exists, opening the app shows
  // today first: what to take now, "I've taken it", and how the day is going. Setting up is one tap away.
  const DATE_LANG = { zh: "zh-CN", ms: "ms-MY", en: "en-GB", ta: "ta-IN", id: "id-ID", tl: "fil-PH" };
  // ---------- Medicines taken only on some days ----------
  // A doctor (15 Dec): "Medicine A (Mon, Wed, Fri), Medicine B (Sat and Sun)". The family chooses the days; the plan
  // keeps them as m.days (0 = Monday). Today, the "now" card, alarms and the pill box follow them.
  function dayNames(days, long, code = state.lang) {
    const fmt = new Intl.DateTimeFormat(DATE_LANG[code] || "en-GB", { weekday: long ? "long" : "short" });
    return days.map((d) => fmt.format(new Date(2024, 0, 1 + d))).join(code === "zh" ? "、" : ", ");   // 1 Jan 2024: a Monday
  }
  const daysNote = (m, t = T(), long = false, code = state.lang) =>
    (Array.isArray(m.days) && m.days.length ? t.onlyDays(dayNames(m.days, long, code)) : null);
  // The times of day that have medicine on a date: {morning: "08:00", ...}.
  function timesOn(date) {
    const clock = window.JamNow.activeClock(state.plan, date);
    return Object.fromEntries(SLOTS.filter((s) => (clock[s] || []).length).map((s) => [s, state.plan.slot_times[s]]));
  }
  async function setDays(m, days) {
    const label = state.labels[m.number - 1];
    if (!label) return;
    label.days = days && days.length && days.length < 7 ? days : null;
    await makePlan();
  }
  // "📅 Which days?" -> seven day buttons -> Save. tt: the phrases of the page it sits on; code: their language.
  function daysControl(m, tt, code = state.lang) {
    const wrap = el("div", { class: "days-control" });
    const show = () => wrap.replaceChildren(el("button", { type: "button", class: "link-btn days-btn", onclick: edit },
      m.days && m.days.length ? `${daysNote(m, tt, false, code)} ✎`
        : m.status === "not_daily" ? tt.daysPick : `${tt.daysPick} (${tt.everyDay})`));
    const edit = () => {
      const chosen = new Set(m.days || []);
      const fmt = new Intl.DateTimeFormat(DATE_LANG[code] || "en-GB", { weekday: "short" });
      const picks = [0, 1, 2, 3, 4, 5, 6].map((d) => {
        const b = el("button", { type: "button", class: "day-pick", "aria-pressed": String(chosen.has(d)) },
          fmt.format(new Date(2024, 0, 1 + d)));
        b.addEventListener("click", () => {
          if (chosen.has(d)) chosen.delete(d); else chosen.add(d);
          b.setAttribute("aria-pressed", String(chosen.has(d)));
        });
        return b;
      });
      const save = el("button", { type: "button", class: "primary" }, tt.daysSave);
      save.addEventListener("click", async () => {
        save.disabled = true;
        try { await setDays(m, [...chosen].sort((a, b) => a - b)); } catch (e) { save.disabled = false; window.alert(e.message); }
      });
      wrap.replaceChildren(el("div", { class: "days-edit" },
        el("p", { class: "hint", text: tt.daysHint }),
        el("div", { class: "day-picks" }, picks),
        el("div", { class: "row" }, save, el("button", { type: "button", onclick: show }, tt.daysCancel))));
    };
    show();
    return wrap;
  }
  // Four views (a tester: "the UI is too busy"): home = grandma's screen; clock = the whole day (printable);
  // family = everything for the family, in sections that stay closed; setup = photos and checking.
  state.view = "setup";
  function setView(view) {
    if (!state.plan && view !== "setup") view = "setup";
    state.view = view;
    state.home = view === "home";
    $("#today").hidden = view !== "home";
    $("#clockView").hidden = view !== "clock";
    $("#stepOutput").hidden = view !== "family";
    $("#stepInput").hidden = view !== "setup";
    $("#stepReview").hidden = view !== "setup" || !state.plan;
    if (view === "home") renderToday();
    if (view === "family") renderFamily();
    if (view !== "setup") window.scrollTo({ top: 0, behavior: "auto" });
  }
  function setHome(on) { setView(on ? "home" : "family"); }
  for (const b of document.querySelectorAll('[data-go="home"]')) b.addEventListener("click", () => setView("home"));
  // The clock language can be changed from Today too (Alvin, 14 Dec: the first page you see should let you pick the
  // language; before, a saved clock opened on Today with no way to switch except inside "whole day").
  const LANG_NAMES = { ms: "Bahasa Melayu", zh: "中文", ta: "தமிழ்", en: "English", id: "Bahasa Indonesia", tl: "Tagalog" };
  // First page on a new phone (Alvin, 14 Dec): only the language buttons, before anything else. After a choice the
  // set-up page (and its guide) opens in that language; the choice is kept, and can be changed later on Today,
  // in "whole day" or in step 1.
  const LANG_KEY = "jamubat.lang.v1";
  const LANG_EN = { zh: "Chinese", ta: "Tamil" };
  function showLangGate() {
    $("#langGate").hidden = false;
    $("#stepInput").hidden = true;
    $("#langChoices").replaceChildren(...Object.entries(LANG_NAMES).map(([code, name]) =>
      el("button", { type: "button", class: "lang-choice", lang: code, onclick: () => chooseFirstLang(code) },
        el("span", { text: name }), LANG_EN[code] ? el("small", { lang: "en", text: LANG_EN[code] }) : null)));
  }
  function chooseFirstLang(code) {
    const radio = document.querySelector(`#lang input[value="${code}"]`);
    if (radio) radio.checked = true;
    $("#lang").dispatchEvent(new Event("change", { bubbles: true }));   // translates the page and keeps the choice
    $("#langGate").hidden = true;
    setView("setup");
    window.scrollTo({ top: 0, behavior: "auto" });
    if (!tourSeen().intro) setTimeout(() => startTour("intro"), 300);
  }
  function pickLang(code) {
    const radio = document.querySelector(`#lang input[value="${code}"]`);
    if (!radio || radio.checked) return;
    radio.checked = true;
    $("#lang").dispatchEvent(new Event("change", { bubbles: true }));
  }
  function langSelect() {
    const select = el("select", { class: "lang-select", "aria-label": U().langLegend, onchange: (e) => pickLang(e.target.value) },
      Object.entries(LANG_NAMES).map(([code, name]) => el("option", { value: code, text: name })));
    select.value = state.lang;
    return el("label", { class: "lang-pick" }, el("span", { "aria-hidden": "true", text: "🌐" }), select);
  }

  function renderToday() {
    const box = $("#today");
    if (!box || !state.home || !state.plan) return;
    const t = T();
    const now = new Date();
    const clock = window.JamNow.activeClock(state.plan, now);
    const taken = window.JamTaken.load(localStorage, now);
    const pick = window.JamNow.pick(state.plan, now);
    const minutes = (hhmm) => { const [h, m] = String(hhmm).split(":").map(Number); return h * 60 + m; };
    const nowMin = now.getHours() * 60 + now.getMinutes();
    const meds = byNumber();
    const slots = SLOTS.filter((s) => (clock[s] || []).length);
    const done = slots.filter((s) => taken[s]).length;
    const rows = slots.map((s) => {
      const at = minutes(state.plan.slot_times[s]);
      let status;
      if (taken[s]) {
        // A mark pressed by mistake can be removed.
        status = el("button", { type: "button", class: "day-chip done", onclick: () => {
          if (window.confirm(t.family.undoAsk)) { window.JamTaken.undo(localStorage, s, new Date()); renderClock(); renderToday(); }
        } }, t.taken.done(taken[s]));
      } else if (pick && pick.kind === "now" && pick.slot === s) {
        status = el("span", { class: "day-chip now", text: t.today.now });
      } else if (nowMin > at + 120) {
        // Taken late, or taken but not pressed: it can still be marked, so the day and the week stay true.
        status = el("button", { type: "button", class: "day-chip missed", onclick: () => {
          window.JamTaken.mark(localStorage, s, new Date());
          renderClock();
          renderToday();
        } }, t.family.late);
      } else {
        status = el("span", { class: "day-chip later", text: t.today.later });
      }
      return el("li", { class: `day-row day-${s}` },
        el("span", { class: "day-time", text: state.plan.slot_times[s] }),
        el("span", { class: "day-what" }, el("b", { text: t.slots[s] }), " ",
          clock[s].map((n) => badge(meds[n]))),
        status);
    });
    const dateText = now.toLocaleDateString(DATE_LANG[state.lang] || "en-GB", { weekday: "long", day: "numeric", month: "long" });
    box.setAttribute("lang", state.lang);
    box.replaceChildren(...[
      el("div", { class: "today-top" }, langSelect()),
      el("div", { class: "today-head" },
        el("div", {}, el("h2", { text: t.today.title }), el("div", { class: "today-date", text: dateText }),
          el("div", { class: "row tight" },
            el("button", { type: "button", class: "guide-link", onclick: () => homeTour(true) }, t.tour.reopen),
            el("button", { type: "button", class: "guide-link", onclick: startOver }, U().startOver))),
        canSpeak ? speakButton(null) : null),
      sampleTag(t),
      el("div", { id: "todayNow" }),
      slots.length
        ? el("div", { class: "day" },
            el("div", { class: "day-count", text: t.today.count(done, slots.length) }),
            el("p", { class: "hint day-legend", text: t.today.legend }),
            el("ol", { class: "day-list" }, rows))
        : el("p", { class: "hint", text: t.today.none }),
      el("div", { class: "today-actions" },
        el("button", { type: "button", onclick: () => setView("clock") }, t.today.full),
        // Shereena (15 Dec) couldn't find how to add one more medicine without starting again: the same add flow as
        // Family > "➕ Add a medicine", one tap from Today. Removing a medicine stays in Family.
        el("button", { type: "button", class: "add-med", onclick: startAddMedicine }, t.fam.add),
        el("button", { type: "button", onclick: () => setView("family") }, t.fam.btn))].filter(Boolean));
    renderNow();
  }
  setInterval(() => { if (state.home) renderToday(); }, 5 * 60 * 1000);

  // The family view: the week first, then four closed sections and Ask. The render functions for the clock, refill,
  // WhatsApp and Ask still fill their own boxes; this only adds the labels, the week and the medicine list.
  function renderFamily() {
    if (!state.plan) return;
    const t = T();
    const now = new Date();
    $("#familyTitle").textContent = t.fam.title;
    $("#famMeds > summary").textContent = t.fam.meds;
    $("#famRemind > summary").textContent = t.fam.remind;
    $("#icsSteps").replaceChildren(...t.icsSteps.map((step) => el("li", { text: step })));   // before the download
    $("#famShare > summary").textContent = t.fam.share;
    $("#famAsk > summary").textContent = t.fam.ask;
    $("#askNote").textContent = t.askNote;   // right under the Ask box, all 6 languages
    $("#askInput").placeholder = t.askPh;
    $("#askBtn").textContent = t.askBtn;
    $("#addMedBtn").textContent = t.fam.add;
    $("#checkMedBtn").textContent = t.fam.check;
    $("#sendGrandmaBtn").textContent = t.family.send;
    renderFamilyAlert();
    const clock = window.JamNow.activeClock(state.plan, now);
    const slots = SLOTS.filter((s) => (clock[s] || []).length);
    $("#famWeek").replaceChildren(...[
      sampleTag(t),
      slots.length ? weekStrip(t, now, slots) : null,
      slots.length ? el("p", { class: "hint", text: t.family.localNote }) : null,
      slots.length ? el("a", { class: "btn primary", style: "margin-top:10px", target: "_blank", rel: "noopener",
        href: `https://wa.me/?text=${encodeURIComponent(daySummary(t, now, slots))}` }, t.family.summaryBtn) : null,
    ].filter(Boolean));
    $("#famWeek").hidden = !slots.length;
    const label = (m) => m.status === "scheduled" ? m.slots.map((s) => `${state.plan.slot_times[s]} ${t.slots[s]}`).join(" · ")
      : m.status === "as_needed" ? t.wa.when : m.status === "not_daily" ? t.waNotDaily : t.wa.check;
    const canPickDays = (m) => m.status === "scheduled" || m.status === "not_daily";
    $("#medsList").replaceChildren(...state.plan.medicines.map((m, i) => el("div", { class: "med-line" },
      badge(m),
      el("div", {}, el("div", { class: "med-what" }, el("b", { text: medTitle(m) }), doseText(m) ? ` · ${doseText(m)}` : ""),
        el("div", { class: "med-when", text: label(m) })),
      el("button", { type: "button", class: "link-btn remove-med", onclick: () => {
        if (window.confirm(`${medTitle(m)}: ${t.fam.removeAsk}`)) removeMedicine(i);
      } }, t.fam.remove),
      canPickDays(m) ? daysControl(m, t) : null)));
  }
  // Adding one more medicine keeps the ones already on the clock: the set-up page, at the photo step.
  function startAddMedicine() {
    setView("setup");
    $("#stepInput").scrollIntoView({ behavior: "smooth", block: "start" });
    setTimeout(() => $('label[for="cameraInput"]').focus({ preventScroll: true }), 400);
  }
  $("#addMedBtn").addEventListener("click", startAddMedicine);
  $("#checkMedBtn").addEventListener("click", () => {
    setView("setup");
    $("#stepReview").scrollIntoView({ behavior: "smooth", block: "start" });
  });
  $("#sendGrandmaBtn").addEventListener("click", () => sendToGrandma());

  // The whole-day view: title, a language switch (the pitch shows the same clock in another language), pill box.
  $("#clockLang").replaceChildren(...Object.entries(LANG_NAMES).map(([code, name]) => el("option", { value: code, text: name })));
  $("#clockLang").addEventListener("change", (event) => pickLang(event.target.value));
  // A clock made from the 5 made-up sample labels says so on every daily screen, so it is never taken for a prescription.
  function sampleTag(t) {
    return state.labels.length && state.labels.every((l) => l._demo)
      ? el("span", { class: "sample-tag", text: t.sample }) : null;
  }

  function renderClockView() {
    const t = T();
    $("#clockViewTitle").textContent = "";   // the clock below carries its own title and the sample tag (also printed)
    $("#clockLang").value = state.lang;
    $("#famPillbox > summary").textContent = t.fam.pillbox;
    $("#printBtn").textContent = t.printClock;
  }

  // How the last 7 days went (a reviewer: the pilot needs a number, "taken 11 of 14 this week", not set-up time).
  function weekStrip(t, now, slots) {
    if (!window.JamTaken.week) return null;   // a phone still holding the older taken.js: no week until it updates
    const w = window.JamTaken.week(localStorage, now, timesOn, state.startedAt);
    if (!w.due) return null;
    const short = (day) => new Date(`${day}T12:00:00`).toLocaleDateString(DATE_LANG[state.lang] || "en-GB", { weekday: "short" });
    return el("div", { class: "week-strip" },
      el("div", { class: "week-total", text: t.family.week(w.taken, w.due) }),
      el("div", { class: "week-days" }, w.days.map((d) => el("div", {
        class: "week-day " + (!d.due ? "none" : d.taken === d.due ? "full" : d.taken ? "part" : "zero"),
        title: `${d.day}: ${d.taken}/${d.due}`,
      }, el("span", { class: "wd", text: short(d.day) }), el("span", { class: "wn", text: d.due ? `${d.taken}/${d.due}` : "–" })))));
  }

  // A message for the family group: today's times, taken or not yet, and the week.
  function daySummary(t, now, slots) {
    const taken = window.JamTaken.load(localStorage, now);
    const dateText = now.toLocaleDateString(DATE_LANG[state.lang] || "en-GB", { weekday: "long", day: "numeric", month: "long" });
    const lines = [t.family.summaryTitle(dateText)];
    for (const s of slots) {
      lines.push(`${SLOT_EMOJI[s]} ${state.plan.slot_times[s]} ${t.slots[s]}: ${taken[s] ? `✓ ${taken[s]}` : t.family.notYet}`);
    }
    // No tap is not the same as not taken (Codex UX review, 16 Dec): say so when a time is not recorded.
    if (slots.some((s) => !taken[s])) lines.push(t.family.notYetNote);
    const w = window.JamTaken.week ? window.JamTaken.week(localStorage, now, timesOn, state.startedAt) : { due: 0 };
    if (w.due) lines.push("", t.family.week(w.taken, w.due));
    return lines.join("\n");
  }

  // ---------- Send the clock to Grandma's phone ----------
  // The pharmacist: "we both download it, I set it for her". The child sets it up, then sends one WhatsApp link;
  // opening it on grandma's phone saves the clock there and opens Today. No server: the clock travels inside the
  // link (compressed, after the #, which the browser never sends to a server).
  const toB64url = (bytes) => {
    let bin = "";
    for (const b of bytes) bin += String.fromCharCode(b);
    return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  };
  const fromB64url = (text) => {
    const bin = atob(text.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((text.length + 3) % 4));
    return Uint8Array.from(bin, (c) => c.charCodeAt(0));
  };
  async function packClock() {
    const json = JSON.stringify({ v: 1, lang: state.lang, plan: state.plan, labels: state.labels, notes: state.notes,
      confirmed: state.confirmed, refills: state.refills, startedAt: state.startedAt, times: loadTimes(),
      familyLink: (loadFamilyLink() || {}).id });
    if (typeof CompressionStream === "undefined") return `j${toB64url(new TextEncoder().encode(json))}`;
    const zipped = await new Response(new Blob([json]).stream().pipeThrough(new CompressionStream("gzip"))).arrayBuffer();
    return `z${toB64url(new Uint8Array(zipped))}`;
  }
  async function unpackClock(text) {
    const bytes = fromB64url(text.slice(1));
    const json = text[0] === "z"
      ? await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"))).text()
      : new TextDecoder().decode(bytes);
    const data = JSON.parse(json);
    if (!data || data.v !== 1 || !data.plan || !Array.isArray(data.labels)) throw new Error("not a clock");
    return data;
  }
  async function sendToGrandma() {
    if (!state.plan) return;
    const t = T();
    // The trial version only opens from an invite link, so a fresh phone gets the invite too.
    const invite = CFG.invite ? `?code=${encodeURIComponent(CFG.invite)}` : "";
    const url = `${location.origin}${location.pathname}${invite}#clock=${await packClock()}`;
    const wa = `https://wa.me/?text=${encodeURIComponent(t.family.sendMsg(url))}`;
    // After the wait above a phone may block a new window: then open WhatsApp in this tab.
    const opened = window.open(wa, "_blank");
    if (opened) opened.opener = null; else location.href = wa;
  }
  // ---------- WhatsApp alert to the family (.kiro/specs/whatsapp-taken-alert; only when the stack switch is on) ----------
  // The family phone keeps {id, token, expires, recipient}; the patient's phone keeps only the id (from the clock
  // link). A press sends the time of day and the time; the server alone knows the recipient's number.
  const FAMILY_LINK_KEY = "jamubat.familyLink";
  const FAMILY_TAKER_KEY = "jamubat.familyTaker";
  const FAMILY_STATUS_KEY = "jamubat.familyStatus";
  let familyInfo = null;   // the promise of GET /family-link, once per page load
  const readJson = (key) => { try { return JSON.parse(localStorage.getItem(key) || "null"); } catch (e) { return null; } };
  const loadFamilyLink = () => readJson(FAMILY_LINK_KEY);
  const todayKey = () => { const d = new Date(); return `${d.getFullYear()}-${d.getMonth() + 1}-${d.getDate()}`; };
  function familyStatus(slot) {
    const saved = readJson(FAMILY_STATUS_KEY) || {};
    return saved.day === todayKey() ? (saved.slots || {})[slot] : null;
  }
  function saveFamilyStatus(slot, status) {
    const saved = readJson(FAMILY_STATUS_KEY) || {};
    const slots = saved.day === todayKey() ? saved.slots || {} : {};
    slots[slot] = status;
    try { localStorage.setItem(FAMILY_STATUS_KEY, JSON.stringify({ day: todayKey(), slots })); } catch (e) { /* blocked */ }
  }
  async function tellFamily(slot, time) {
    const id = localStorage.getItem(FAMILY_TAKER_KEY);
    if (!id || !API) return;
    saveFamilyStatus(slot, "sending");
    renderToday();
    let status = "failed";
    try {
      status = (await api(`/family-link/${encodeURIComponent(id)}/taken`, { slot, time })).status || "failed";
    } catch (e) {
      if (e.status === 410 || e.status === 404) { status = "ended"; localStorage.removeItem(FAMILY_TAKER_KEY); }
    }
    saveFamilyStatus(slot, status);
    renderClock();
    renderToday();
  }
  // Under "Taken at 08:05": told, already told, not told yet (+ Try again), or the link has ended.
  function familyStatusLine(slot, at, t) {
    const status = familyStatus(slot);
    if (!status || !localStorage.getItem(FAMILY_TAKER_KEY) && status !== "ended") return null;
    const a = t.alert;
    const text = { sending: a.sending, sent: a.sent, already: a.already, failed: a.failed, ended: a.ended }[status];
    return el("div", { class: `family-status ${status}`, role: "status" }, text || "",
      status === "failed" ? el("button", { type: "button", class: "link-btn", onclick: () => tellFamily(slot, at) }, a.retry) : null);
  }
  // For the medicine button's secrets.h (hardware/firmware/jamubat_button): the link ID only, never the token that
  // removes the link. The button posts {"slot","time"} to /family-link/<id>/taken like the patient's phone.
  function buttonLinkLine(id, a) {
    const copy = el("button", { type: "button", class: "link-btn", onclick: async () => {
      try {
        await navigator.clipboard.writeText(id);
        copy.textContent = a.copied;
      } catch (e) {   // no clipboard (old browser, not https): select the text so it can be copied by hand
        const range = document.createRange();
        range.selectNodeContents(code);
        window.getSelection().removeAllRanges();
        window.getSelection().addRange(range);
      }
      setTimeout(() => { copy.textContent = a.copy; }, 2000);
    } }, a.copy);
    const code = el("code", { text: id });
    return el("p", { class: "button-link" }, `${a.buttonId}: `, code, " ", copy);
  }
  // Once the family link is made, sending the clock to the patient's phone is the next step (Codex UX review, 16 Dec):
  // the existing send button moves into the link box under "Next: ..."; without a link it stays in its own row.
  const SEND_BTN = $("#sendGrandmaBtn");
  const SEND_ROW = SEND_BTN.parentElement;
  function sendButtonHome() {
    SEND_ROW.append(SEND_BTN);
    SEND_ROW.hidden = false;
  }
  function renderFamilyAlert() {
    const box = $("#familyAlert");
    if (!API) { box.hidden = true; return; }
    familyInfo = familyInfo || api("/family-link", null, "GET").catch(() => ({ on: false }));
    familyInfo.then((info) => {
      const t = T();
      const a = t.alert;
      box.hidden = !info.on;
      if (!info.on) { sendButtonHome(); return; }
      const link = loadFamilyLink();
      if (link && link.id) {
        box.replaceChildren(el("h3", { text: a.title }),
          el("p", { class: "hint", text: a.linked(link.recipient || info.recipient, fmtDate(link.expires)) }),
          el("div", { class: "next-step" }, el("p", { class: "next-title", text: a.next }), SEND_BTN,
            el("p", { class: "hint", text: a.accept })),
          buttonLinkLine(link.id, a),
          el("button", { type: "button", onclick: async () => {
            if (!window.confirm(a.removeAsk)) return;
            try { await api(`/family-link/${encodeURIComponent(link.id)}`, { token: link.token }, "DELETE"); }
            catch (e) { if (e.status !== 410) { window.alert(e.message); return; } }
            localStorage.removeItem(FAMILY_LINK_KEY);
            window.alert(a.removed);
            renderFamilyAlert();
          } }, a.remove));
        SEND_ROW.hidden = true;
        return;
      }
      sendButtonHome();
      const who = el("input", { type: "checkbox", id: "consentRecipient" });
      const taker = el("input", { type: "checkbox", id: "consentTaker" });
      const go = el("button", { type: "button", class: "primary", disabled: true, onclick: async () => {
        go.disabled = true;
        go.textContent = a.linking;
        try {
          const made = await api("/family-link", { consent_recipient: true, consent_taker: true });
          localStorage.setItem(FAMILY_LINK_KEY, JSON.stringify(made));
          renderFamilyAlert();
        } catch (e) {
          window.alert(`${a.linkFail} ${e.message}`);
          go.disabled = false;
          go.textContent = a.link;
        }
      } }, a.link);
      const update = () => { go.disabled = !(who.checked && taker.checked); };
      who.addEventListener("change", update);
      taker.addEventListener("change", update);
      box.replaceChildren(el("h3", { text: a.title }),
        el("p", { class: "hint", text: a.intro(info.recipient) }),
        el("label", { class: "consent" }, who, " ", a.consentRecipient(info.recipient)),
        el("label", { class: "consent" }, taker, " ", a.consentTaker),
        el("p", { class: "hint", text: a.privacy(info.days || 30) }),
        el("div", { class: "row" }, go));
    });
  }

  // Opening a sent link: save that clock on this phone (asking first), then open Today.
  async function importSharedClock(packed) {
    history.replaceState(null, "", location.pathname + location.search);
    let data;
    try {
      data = await unpackClock(packed);
      if (!clockShapeOk(data)) throw new Error("bad clock");
    } catch (e) {
      window.alert((window.I18N[state.lang] || window.I18N.en).family.badLink);
      return;
    }
    const t = window.I18N[data.lang] || window.I18N.en;
    if (!window.confirm(t.family.openAsk)) return;
    if (loadClock() && !window.confirm(t.family.replaceAsk)) return;
    try {
      localStorage.setItem(SAVE_KEY, JSON.stringify({ v: 1, savedAt: new Date().toISOString(), lang: data.lang,
        plan: data.plan, labels: data.labels, notes: data.notes || {}, confirmed: data.confirmed || {},
        refills: data.refills || {}, startedAt: data.startedAt }));
      if (data.times) localStorage.setItem(TIMES_KEY, JSON.stringify(data.times));
      // WhatsApp alert: this phone now reports "I've taken it" to that family link (only its id, never a number).
      if (data.familyLink) localStorage.setItem(FAMILY_TAKER_KEY, data.familyLink);
      else localStorage.removeItem(FAMILY_TAKER_KEY);
      // The patient's phone: no set-up walkthroughs ("How to use" on Today still shows the guide).
      localStorage.setItem(TOUR_KEY, JSON.stringify({ intro: true, clock: true, review: true, home: true }));
    } catch (e) { /* storage blocked: nothing to open */ }
    window.location.reload();
  }

  // The set-up page's own words, in Chinese or Malay when chosen (the trial wording below overrides the photo hint).
  function renderSetupText() {
    const u = U();
    $(".masthead p").textContent = u.tagline;
    $("#stepInput .step-head h2").textContent = u.step1;
    $("#lang legend").textContent = u.langLegend;
    $("#photoHint").textContent = u.hint;
    $('label[for="cameraInput"]').textContent = u.takePhoto;
    $('label[for="fileInput"]').textContent = u.addPhotos;
    $("#demoBtn").textContent = u.samples;
    $("#demoFiveBtn").textContent = u.samplesFive || "Try: 5 labels in 1 photo";
    $("#goBtn").textContent = u.make;
    $("#stepReview .step-head h2").textContent = u.step2;
  }

  // Trial version (not on AWS): say plainly where photos go and which AI reads them.
  function renderTrial() {
    renderSetupText();
    $("#aiCheck").textContent = T().aiCheck;   // in the chosen language, all 6
    if (!CFG.trial) return;
    const tt = T().trial;
    $("#photoHint").textContent = tt.hint;
    $("#photoNote").textContent = tt.note;
    $("#aiCredit").textContent = tt.credit;
  }

  function renderAll() {
    renderReview();
    renderClock();
    renderWeek();
    renderRefill();
    renderWhatsApp();
    renderChips();
    renderClockView();
    setView(state.view);
  }

  // ---------- 2. review (for the family member, in English) ----------
  function renderReview() {
    const box = $("#review");
    const meds = state.plan.medicines;
    $("#openToday").textContent = T().today.open;
    box.replaceChildren(...meds.map((m, i) => {
      const label = state.labels[i];
      const photo = state.used[i];
      const en = RV();
      const u = en.ui;
      const dl = el("dl", { class: "kv" });
      const add = (k, v) => dl.append(el("dt", { text: k }), el("dd", { text: v === null || v === undefined || v === "" ? "—" : v }));
      add(u.fields.medicine, label.drug_name);
      add(u.fields.strength, label.strength);
      add(u.fields.each, doseText(label, en));
      add(u.fields.often, label.not_daily
        ? u.notEveryDay(label.evidence.frequency_text || u.seeLabel)
        : label.as_needed
        ? u.onlyNeeded(label.max_times_per_day)
        : label.times_per_day ? u.timesDay(label.times_per_day) : null);
      add(u.fields.printed, label.printed_times.length ? label.printed_times.map((s) => en.slots[s]).join(u.sumSep) : u.notPrinted);
      add(u.fields.food, label.meal ? en.meal[label.meal] : null);
      add(u.fields.course, label.duration_days ? u.days(label.duration_days) : null);
      add(u.fields.qty, label.quantity);
      add(u.fields.date, fmtDate(label.dispensed_date));

      // Short status chips: where it goes on the clock, or why it doesn't.
      const info = [];
      if (m.status !== "check" && label.unclear_fields.length) {
        const names = label.unclear_fields.map((f) => u.fieldNames[f] || f.replace(/_/g, " ")).join(u.sumSep);
        info.push(el("div", { class: "notice warn", text: u.unclear(names) }));
      }
      if (state.confirmed[m.number]) info.push(el("div", { class: "notice ok", text: u.filled }));
      if (m.status === "scheduled") {
        info.push(el("div", { class: "notice ok", text: u.onClock(m.slots.map((s) => en.slots[s]).join(u.sumSep), m.notes.includes("default_times")) }));
      } else if (m.status === "not_daily") {
        // A tester: "not all medicine follow a similar pattern, like 2 or 4 times a week, or once a month".
        // A daily clock can't show that (and methotrexate taken daily can kill), so it gets its own box.
        info.push(el("div", { class: "notice info as-needed-note" },
          el("b", { text: u.notDailyB }),
          u.notDailyBox(en.notDailyTitle, m.frequency_text),
          el("button", { type: "button", class: "link-btn", onclick: () => showBox(".box.notdaily") }, u.showMe)));
      } else if (m.status === "as_needed") {
        // A friend's first real test: "I cannot add it to the clock". When-needed medicines are kept off the
        // fixed times on purpose; say so here and show where they are.
        info.push(el("div", { class: "notice info as-needed-note" },
          el("b", { text: u.asNeededB }),
          u.asNeededBox(en.asNeededTitle, m.max_times_per_day),
          el("button", { type: "button", class: "link-btn", onclick: showAsNeeded }, u.showMe)));
      } else {
        const why = reasons(m, en).join(", ");
        info.push(el("div", { class: "notice warn",
          text: ["course_done", "no_directions", "several_labels"].some((n) => m.notes.includes(n)) ? u.plain(why) : u.ask(why) }));
        if (byHours(label)) info.push(el("div", { class: "notice info", text: u.interval(label.evidence.frequency_text) }));
        // No directions on the front of a box (a tester's cold medicine): read it again with the back of the box.
        const photo = state.used[m.number - 1];
        if (m.notes.includes("no_directions") && photo && !photo.demo) {
          info.push(el("button", { type: "button", class: "back-btn", onclick: () => { backFor = photo; $("#boxInput").click(); } },
            u.backPhoto));
        }
        // Several labels: filling in fields would not help; it stays off the clock until each label has its own photo.
        const fix = m.notes.includes("several_labels") ? null : fixForm(m, label);
        if (fix) info.push(fix);
      }
      // Only some days of the week (a doctor's comment): the family chooses them; a "once a week" label goes on the
      // clock only after that.
      if (m.status === "scheduled" || m.status === "not_daily") {
        info.push(daysControl(m, en, ["zh", "ms"].includes(state.lang) ? state.lang : "en"));
      }
      // Removing is the last thing on the card (a reviewer: as the first button it looked like the thing to do).
      info.push(el("button", { type: "button", class: "link-btn remove-med", onclick: () => {
        if (window.confirm(u.removeAsk(medTitle(m, en)))) removeMedicine(i);
      } }, u.remove));
      return el("div", { class: `item status-${m.status}` },
        el("div", {}, badge(m, en), photo ? el("img", { src: photo.src, alt: `Label ${m.number}` }) : null),
        el("div", {},
          el("div", { class: "r-title", text: medTitle(m, en) }),
          el("div", { class: "r-sum", text: reviewSummary(label, en) }),
          info,
          el("details", { open: m.status === "check" ? true : null },
            el("summary", {}, u.details), dl)));
    }));
    // One line above "open today's clock": how many made it onto the clock, so none seems lost.
    const u = U();
    const on = meds.filter((m) => m.status === "scheduled").length;
    const needed = meds.filter((m) => m.status === "as_needed" || m.status === "not_daily").length;
    $("#reviewTally").textContent = `${u.pending(on, needed, meds.length - on - needed)} ${u.checkEach}`;
  }

  function reviewSummary(label, en) {
    const u = en.ui;
    const low = (text) => (u.lower ? text.toLowerCase() : text);
    const parts = [];
    const dose = doseText(label, en);
    if (dose) parts.push(dose);
    if (label.not_daily) parts.push(u.sumNotEveryDay(label.evidence.frequency_text || u.seeLabel));
    else if (label.as_needed) parts.push(u.sumNeeded(label.max_times_per_day));
    else if (label.times_per_day) parts.push(u.sumTimes(label.times_per_day));
    if (label.printed_times.length) parts.push(label.printed_times.map((s) => low(en.slots[s])).join(u.sumJoin));
    if (label.meal) parts.push(low(en.meal[label.meal]));
    if (label.duration_days) parts.push(u.sumDays(label.duration_days));
    return parts.length ? parts.join(u.sumSep) : u.nothing;
  }

  // The family settles a name the MOH-list check could not confirm. Jam Ubat never picks one itself.
  function nameChoice(m, label, read, suggestion) {
    const pick = async (name) => {
      label.drug_name = name;
      label.unclear_fields = label.unclear_fields.filter((f) => f !== "drug_name");
      label.confirmed_fields = [...new Set([...(label.confirmed_fields || []), "drug_name"])];
      state.confirmed[m.number] = true;
      setBusy(true);
      try { await makePlan(); } catch (e) { setStatus("warn", e.message); }
      setBusy(false);
    };
    const f = U().fix;
    const other = el("input", { type: "text", maxlength: "80", placeholder: f.namePh, "aria-label": f.medName });
    return el("div", { class: "fix" },
      el("div", { text: f.nameAsk(read, suggestion) }),
      el("div", { class: "row" },
        el("button", { class: "primary", type: "button", onclick: () => pick(suggestion) }, f.itIs(suggestion)),
        el("button", { type: "button", onclick: () => pick(read) }, f.labelRight(read))),
      el("div", { class: "row" }, other,
        el("button", { type: "button", onclick: () => other.value.trim() && pick(other.value.trim().toUpperCase()) }, f.useName)));
  }

  // Pills are counted, liquids are measured: the family picks how this dose is counted.
  const UNITS = [["tablet", "tablets"], ["capsule", "capsules"], ["ml", "ml"], ["puff", "puffs"]];
  const FORM_UNIT = { capsule: "capsule", liquid: "ml", inhaler: "puff" };
  const unitFor = (label) => (UNITS.some(([u]) => u === label.dose_unit) ? label.dose_unit : FORM_UNIT[label.form] || "tablet");

  // "Every 8 hours" and the like (same rule as backend/jam_ubat/schema.py): it can't be put on morning/noon/evening/
  // bedtime without wrong gaps, so it stays off the clock and the form does not ask "how many times a day".
  const EVERY_N_HOURS = /(setiap|tiap|every|each)\s*\d+\s*(([-–—~]|to|hingga|ke|atau|or)\s*\d+\s*)?(jam|hours?|hrs?)\b|\bq\s*\d+(\s*[-–—~]\s*\d+)?\s*h\b|\d+\s*[-–—]?\s*hourly|每\s*([0-9]+|[一二两三四五六七八九十]+)(\s*[-–—~至到]\s*([0-9]+|[一二两三四五六七八九十]+))?\s*(个|個)?\s*(小时|小時)/i;
  const byHours = (label) => !label.as_needed && EVERY_N_HOURS.test((label.evidence && label.evidence.frequency_text) || "");
  // Known issue (c), 17 Dec: a label that prints WHEN NECESSARY / PRN / jika perlu but was read without "when needed"
  // must not be fillable as "1 time a day". When the copied dose, how-often or time words say "when needed", the
  // fill-in list offers only the when-needed choices (no reminder), never a daily schedule.
  const WHEN_NEEDED_WORDS = /\b(when|if|as)\s+(needed|necessary|required)\b|\bp\.?\s?r\.?\s?n\b|\b(jika|bila|apabila|kalau)\s+(perlu|sakit)\b|\bkung\s+kailangan\b|需要时|需要時|必要时|必要時|有需要/i;
  const printedWhenNeeded = (label) => {
    const e = label.evidence || {};
    return WHEN_NEEDED_WORDS.test([e.dose_text, e.frequency_text, e.times_text].filter(Boolean).join(" "));
  };

  function fixForm(m, label) {
    const unclear = label.unclear_fields;
    const hint = label.formulary || {};
    if (unclear.includes("drug_name") && hint.read_name && hint.suggestion) return nameChoice(m, label, hint.read_name, hint.suggestion);
    const needName = !label.drug_name || unclear.includes("drug_name");
    const needStrength = !label.strength && unclear.includes("strength");
    const needDose = label.dose_amount === null && label.dose_unit !== "application";
    const needTimes = !label.as_needed && label.times_per_day === null && !byHours(label);
    if (!needName && !needStrength && !needDose && !needTimes) return null;

    const f = U().fix;
    const fields = [];
    let nameIn, strengthIn, doseIn, unitIn, timesIn;
    if (needName) {
      nameIn = el("input", { type: "text", maxlength: "80", placeholder: f.namePh });
      fields.push(el("label", { class: "field" }, f.medName, nameIn));
    }
    if (needStrength) {
      // Strengths on the MOH list are offered as suggestions to pick or type over; nothing is filled in.
      const listId = `str-${m.number}`;
      strengthIn = el("input", { type: "text", maxlength: "60", placeholder: f.strengthPh, list: listId });
      fields.push(el("label", { class: "field" }, f.strength, strengthIn,
        el("datalist", { id: listId }, ...(hint.listed_strengths || []).map((s) => el("option", { value: s })))));
    }
    if (needDose) {
      // No example number: a reviewer worried "e.g. 1" would be typed in just to finish.
      doseIn = el("input", { type: "number", min: "0.25", max: "30", step: "0.25", placeholder: f.eachPh });
      unitIn = el("select", { "aria-label": f.countedIn }, ...UNITS.map(([unit]) => el("option", { value: unit, text: U().units[unit] })));
      unitIn.value = unitFor(label);
      fields.push(el("label", { class: "field" }, f.each, el("div", { class: "row tight" }, doseIn, unitIn)));
    }
    if (needTimes) {
      // No default: an untouched form must not quietly confirm "once a day". "When needed, at most N a day" is for
      // labels like "1-2 times daily, when needed" (Shereena, 15 Dec: which of 1/2/3/4 do I pick?); plain "When needed"
      // is for a label that gives no number. Either way: no fixed time, no alarm, never a guessed schedule.
      timesIn = el("select", {}, el("option", { value: "", text: f.choose }),
        ...(printedWhenNeeded(label) ? [] : [1, 2, 3, 4].map((n) => el("option", { value: n, text: f.times(n) }))),
        el("option", { value: "prn", text: f.whenNeeded || EN_FIX_WHEN_NEEDED }),
        ...[1, 2, 3, 4].map((n) => el("option", { value: `prn-${n}`, text: (f.asNeeded || EN_FIX_AS_NEEDED)(n) })));
      fields.push(el("label", { class: "field" }, f.often, timesIn));
    }
    const note = el("div", { class: "hint" });
    const strengthNote = needStrength && hint.read_strength
      ? el("div", { text: f.far(hint.read_strength, (hint.listed_strengths || []).join(", ")) })
      : null;
    const form = el("form", { class: "fix" },
      strengthNote,
      el("div", { text: f.pharmacist }),
      el("div", { class: "row" }, fields, el("button", { class: "primary", type: "submit" }, f.update)),
      note);
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (needName) {
        const n = nameIn.value.trim();
        if (!n) { note.textContent = f.needName; return; }
        label.drug_name = n.toUpperCase();
      }
      if (needDose) {
        const v = Number(doseIn.value);
        if (!(v > 0 && v <= (unitIn.value === "ml" ? 30 : 20))) { note.textContent = f.needDose; return; }
        label.dose_amount = v;
        label.dose_unit = unitIn.value;
      }
      if (needStrength) {
        const s = strengthIn.value.trim();
        if (!s) { note.textContent = f.needStrength; return; }
        label.strength = s;
      }
      let whenNeeded = false;
      if (needTimes) {
        if (!timesIn.value) { note.textContent = f.needTimes; return; }
        if (timesIn.value.startsWith("prn")) {
          whenNeeded = true;
          label.as_needed = true;
          label.times_per_day = null;
          // "prn" (no number on the label): no most-times-a-day is made up; the clock says to ask the pharmacist.
          label.max_times_per_day = timesIn.value === "prn" ? null : Number(timesIn.value.slice(4));
        } else {
          label.times_per_day = Number(timesIn.value);
        }
      }
      const filled = [needName && "drug_name", needDose && "dose_amount", needDose && "dose_unit", needTimes && "times_per_day",
        needStrength && "strength", whenNeeded && "as_needed", whenNeeded && label.max_times_per_day && "max_times_per_day"].filter(Boolean);
      label.unclear_fields = unclear.filter((f) => !filled.includes(f));
      label.confirmed_fields = [...new Set([...(label.confirmed_fields || []), ...filled])];
      state.confirmed[m.number] = true;
      setBusy(true);
      try { await makePlan(); } catch (e) { note.textContent = e.message; }
      setBusy(false);
    });
    return form;
  }

  // ---------- 3. outputs (in the chosen clock language) ----------
  // "how" is one instruction or a list of them; each gets its own line ("1 tablet" / "After food").
  function medRow(m, how, notes = []) {
    const lines = (Array.isArray(how) ? how : [how]).filter(Boolean);
    return el("div", { class: "med" }, badge(m),
      el("div", {},
        el("div", { class: "name", text: medTitle(m) }),
        lines.map((line) => el("div", { class: "how", text: line })),
        notes.map((n) => el("div", { class: "note", text: n }))));
  }

  function aboutList() {
    const t = T();
    const items = [];
    for (const m of state.plan.medicines) {
      const translated = state.notes[String(m.number)];
      const label = state.labels[m.number - 1];
      const indication = translated ? translated.indication : label.indication;
      const warnings = translated ? translated.warnings : label.warnings;
      if (!indication && !(warnings && warnings.length)) continue;
      items.push(medRow(m, indication || "", warnings || []));
    }
    return items.length ? el("div", { class: "box about" }, el("h3", { text: t.aboutTitle }), items) : null;
  }

  // ---------- read the clock aloud (the phone's own voice; nothing is sent anywhere) ----------
  const canSpeak = "speechSynthesis" in window && "SpeechSynthesisUtterance" in window;
  const SPEAKER = '<path d="M5 12h5l7-6v20l-7-6H5z" fill="currentColor"/><path d="M21 11a6 6 0 0 1 0 10M24 7a11 11 0 0 1 0 18" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/>';
  const STOP = '<rect x="8" y="8" width="16" height="16" rx="3" fill="currentColor"/>';
  let voices = [];
  let speakRun = 0;          // a new reading (or Stop) makes older sentences' events do nothing
  let speakingButton = null;
  if (canSpeak) {
    const loadVoices = () => { voices = window.speechSynthesis.getVoices(); };
    loadVoices();
    if (window.speechSynthesis.addEventListener) window.speechSynthesis.addEventListener("voiceschanged", loadVoices);
    else window.speechSynthesis.onvoiceschanged = loadVoices;
  }

  function fixedIcon(paths) {
    const svg = document.createElementNS(SVG_NS, "svg");
    svg.setAttribute("viewBox", "0 0 32 32");
    svg.setAttribute("aria-hidden", "true");
    svg.innerHTML = paths; // fixed icons above, never model text
    return svg;
  }
  // slot null: the big button that reads the whole clock; otherwise the round button on that time of day.
  function speakButton(slot) {
    const t = T();
    const button = el("button", {
      type: "button", class: slot ? "speak speak-slot no-print" : "speak speak-all",
      "aria-label": slot ? `${t.say.slot}: ${t.slots[slot]}` : null, "aria-pressed": "false",
      onclick: () => (speakingButton === button ? stopSpeaking() : speak(slot, button)),
    });
    button.dataset.slot = slot || "";
    showSpeaking(button, false);
    return button;
  }
  function showSpeaking(button, on) {
    const t = T();
    button.setAttribute("aria-pressed", String(on));
    button.classList.toggle("on", on);
    button.replaceChildren(fixedIcon(on ? STOP : SPEAKER));
    if (!button.dataset.slot) button.append(on ? t.say.stop : t.say.listen);
  }
  function lightSlot(slot) {
    for (const block of document.querySelectorAll("#printable .slot")) {
      block.classList.toggle("speaking", Boolean(slot) && block.classList.contains(`slot-${slot}`));
    }
  }
  function stopSpeaking() {
    speakRun++;
    if (canSpeak) window.speechSynthesis.cancel();
    if (speakingButton) showSpeaking(speakingButton, false);
    speakingButton = null;
    lightSlot(null);
  }
  // Called straight from the click (no await first): phones only allow speech that starts from a tap.
  function speak(slot, button) {
    if (!state.plan) return;
    stopSpeaking();
    const run = speakRun;
    const t = T();
    const items = window.JamSpeech.build(state.plan, t, {
      title: (m) => medTitle(m),
      dose: (m) => doseText(m),
      reasons: (m) => reasons(m),
      days: (m) => (daysNote(m, t, true) || "").replace("📅 ", "") || null,
      course: (m) => {
        const note = m.notes.find((n) => n.startsWith("course:"));
        return note && m.course_end ? t.course(Number(note.split(":")[1]), window.JamSpeech.spokenDate(m.course_end, state.lang)) : null;
      },
    }, slot);
    play(items, button, run);
  }

  // Plays sentences one by one with the phone's voice for the clock language. Used by the clock and by chat answers.
  function play(items, button, run) {
    if (!items.length) return;
    const voice = window.JamSpeech.pickVoice(voices, state.lang);
    const note = $("#voiceNote");
    if (note) note.hidden = Boolean(voice) || voices.length === 0; // no list yet: we cannot tell, so say nothing
    speakingButton = button;
    showSpeaking(button, true);
    items.forEach((item, i) => {
      const u = new SpeechSynthesisUtterance(item.text);
      u.lang = voice ? voice.lang : window.JamSpeech.langFor(state.lang);
      if (voice) u.voice = voice;
      u.rate = 0.9; // a little slower than normal, for older listeners
      u.onstart = () => { if (run === speakRun) lightSlot(item.slot); };
      if (i === items.length - 1) u.onend = u.onerror = () => { if (run === speakRun) stopSpeaking(); };
      window.speechSynthesis.speak(u);
    });
  }

  // Open the clock and point at the "only when needed" box.
  function showAsNeeded() { showBox(".box.when"); }
  function showBox(selector) {
    setView("clock");
    const box = document.querySelector(`#printable ${selector}`);
    if (!box) return;
    box.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "center" });
    box.classList.add("flash");
    setTimeout(() => box.classList.remove("flash"), 2500);
  }

  function renderClock() {
    stopSpeaking();
    const t = T();
    const plan = state.plan;
    const meds = byNumber();
    const clock = el("div", { class: "clock", lang: state.lang }, el("h2", { text: t.clockTitle }), sampleTag(t));   // printed too
    if (canSpeak) {
      clock.append(el("div", { class: "speak-row no-print" }, speakButton(null),
        el("p", { class: "hint voice-note", id: "voiceNote", hidden: true, text: t.say.noVoice })));
    }
    $("#timesBox").replaceChildren(timesControl(t));
    for (const slot of SLOTS) {
      const numbers = plan.clock[slot];
      const list = el("div", { class: "meds" });
      if (!numbers.length) list.append(el("div", { class: "how", text: t.noMed }));
      for (const n of numbers) {
        const m = meds[n];
        const notes = [];
        if (m.notes.includes("default_times")) notes.push(t.defaultTimes);
        const onDays = daysNote(m, t);
        if (onDays) notes.push(onDays);
        const course = courseNote(m);
        if (course) notes.push(course);
        list.append(medRow(m, [doseText(m), m.meal ? t.meal[m.meal] : null], notes));
      }
      const takenAt = numbers.length ? window.JamTaken.load(localStorage, new Date())[slot] : null;
      clock.append(el("div", { class: `slot slot-${slot}` + (numbers.length ? "" : " empty") },
        el("div", { class: "when" }, slotIcon(slot),
          el("span", { class: "time", text: plan.slot_times[slot] }),
          el("span", { class: "label", text: t.slots[slot] }),
          takenAt ? el("span", { class: "taken-chip no-print", text: t.taken.done(takenAt) }) : null,
          canSpeak && numbers.length ? speakButton(slot) : null),
        list));
    }
    if (herbMix(plan)) clock.append(el("div", { class: "box herb", role: "note", text: t.herbNote }));
    if (plan.as_needed.length) {
      clock.append(el("div", { class: "box when" }, el("h3", { text: t.asNeededTitle }),
        el("p", { class: "when-note", text: t.asNeededNote }),
        plan.as_needed.map((n) => {
          const m = meds[n];
          return medRow(m, [doseText(m), m.max_times_per_day ? t.maxTimes(m.max_times_per_day) : t.maxAsk,
            m.meal ? t.meal[m.meal] : null]);
        })));
    }
    if ((plan.not_daily || []).length) {
      clock.append(el("div", { class: "box when notdaily" }, el("h3", { text: t.notDailyTitle }),
        el("p", { class: "when-note", text: t.notDailyNote }),
        plan.not_daily.map((n) => {
          const m = meds[n];
          return medRow(m, [doseText(m), m.frequency_text ? `${t.labelSays}"${m.frequency_text}"` : null,
            m.meal ? t.meal[m.meal] : null]);
        })));
    }
    if (plan.check.length) {
      clock.append(el("div", { class: "box check" }, el("h3", { text: t.checkTitle }),
        plan.check.map((n) => medRow(meds[n], reasons(meds[n])))));
    }
    clock.append(el("p", { class: "sticker-hint", text: t.stickerHint }));
    const about = aboutList();
    if (about) clock.append(about);
    $("#printable").replaceChildren(clock);
    renderNow();
  }

  // The big "What do I take now?" card at the top of the clock, for grandma: the time of day that is now (or next),
  // with its medicines and a read-aloud button. Refreshed every few minutes while the page is open.
  function renderNow() {
    for (const id of ["#nowCard", "#todayNow"]) renderNowInto($(id));
  }
  function renderNowInto(box) {
    if (!box || !state.plan) return;
    const t = T();
    const pick = window.JamNow.pick(state.plan, new Date());
    if (!pick) { box.replaceChildren(); return; }
    const meds = byNumber();
    const { slot, kind } = pick;
    box.replaceChildren(el("div", { class: `now-card slot-${slot}` },
      el("div", { class: "now-head" },
        el("div", {},
          el("div", { class: "now-kind", text: t.nowCard[kind] }),
          el("div", { class: "now-when" }, el("span", { class: "time", text: state.plan.slot_times[slot] }), " ",
            el("span", { class: "label", text: t.slots[slot] }))),
        canSpeak ? speakButton(slot) : null),
      el("div", { class: "meds" }, window.JamNow.activeClock(state.plan, pick.day || new Date())[slot].map((n) => {
        const m = meds[n];
        return medRow(m, [doseText(m), m.meal ? t.meal[m.meal] : null]);
      })),
      kind === "now" ? takenControl(slot, t) : null));
  }

  // "I've taken it" (a pharmacist's idea): only for the time of day that is now. Once pressed, the card says when,
  // and that this time's medicine must not be taken again. "Pressed by mistake" undoes it.
  function takenControl(slot, t, warning) {
    const at = window.JamTaken.load(localStorage, new Date())[slot];
    if (!at) {
      return el("button", {
        type: "button", class: "taken-btn",
        onclick: () => {
          const result = window.JamTaken.mark(localStorage, slot, new Date());
          renderClock();
          renderToday();
          if (result.already) showTakenWarning(slot, result.already);
          else if (result.taken) tellFamily(slot, result.taken);
        },
      }, t.taken.btn);
    }
    return el("div", { class: "taken-done" + (warning ? " again" : ""), role: "status" },
      el("div", { class: "taken-at", text: t.taken.done(at) }),
      el("div", { class: "taken-dont", text: warning ? t.taken.again(at) : t.taken.dont }),
      familyStatusLine(slot, at, t),
      // Same condition as the status line above: hidden only when that line says the family was told.
      window.JamTaken.tellByHand(localStorage.getItem(FAMILY_TAKER_KEY) ? familyStatus(slot) : null) ? el("a", { class: "btn tell-family", target: "_blank", rel: "noopener",
        href: `https://wa.me/?text=${encodeURIComponent(t.family.took(t.slots[slot], at))}` }, t.family.tell) : null,
      el("button", {
        type: "button", class: "taken-undo",
        onclick: () => { window.JamTaken.undo(localStorage, slot, new Date()); renderClock(); renderToday(); },
      }, t.taken.undo));
  }
  function showTakenWarning(slot, at) {
    for (const box of document.querySelectorAll("#nowCard .taken-done, #todayNow .taken-done")) {
      box.replaceWith(takenControl(slot, T(), true));
    }
  }
  setInterval(renderNow, 5 * 60 * 1000);

  function renderWeek() {
    const t = T();
    const plan = state.plan;
    const meds = byNumber();
    const head = el("tr", {}, el("th"), plan.week.map((d) =>
      el("th", { class: d.date === plan.today ? "today" : null }, t.weekdays[d.weekday], el("br"), fmtDate(d.date).slice(0, 5))));
    const rows = SLOTS.map((slot) => el("tr", { class: `slot-${slot}` },
      el("th", {}, plan.slot_times[slot], el("br"), t.slots[slot]),
      plan.week.map((d) => el("td", { class: d.date === plan.today ? "today" : null },
        d.slots[slot].map((n) => badge(meds[n]))))));
    $("#weekOut").replaceChildren(
      el("h2", { class: "panel-title", text: t.pillboxTitle }),
      el("p", { class: "hint", text: t.stickerHint }),
      el("div", { class: "week" }, el("table", {}, el("thead", {}, head), el("tbody", {}, rows))));
  }

  function renderRefill() {
    const t = T();
    const plan = state.plan;
    const rows = [];
    const name = (m, extra) => el("td", {}, badge(m), " ", medTitle(m), extra ? el("div", { class: "refill-sub", text: extra }) : null);
    for (const m of plan.medicines) {
      if (m.course_end) {
        rows.push(el("tr", {}, name(m), el("td", { text: `${t.courseEnds}: ${fmtDate(m.course_end)}` })));
        continue;
      }
      const now = m.refill_by && m.refill_by <= plan.today;
      const date = el("input", { type: "date", class: "refill-date", value: m.refill_by || "",
        "aria-label": `${t.refillBy}: ${medTitle(m)}`, onchange: (event) => setRefill(m, event.target.value) });
      rows.push(el("tr", {}, name(m, m.run_out ? `${t.runOut} ${fmtDate(m.run_out)}` : null),
        el("td", {}, date,
          now ? el("div", { class: "refill-now", text: `⚠️ ${t.refillNow}` }) : null,
          m.refill_manual ? el("button", { type: "button", class: "link-btn", onclick: () => setRefill(m, "") }, t.refillEdit.reset) : null)));
    }
    $("#refillOut").replaceChildren(
      el("h2", { class: "panel-title", text: t.refillTitle }),
      el("p", { class: "hint", text: t.refillEdit.note }),
      rows.length
        ? el("table", { class: "refill-table" }, el("thead", {}, el("tr", {}, el("th"), el("th", { text: t.refillBy }))), el("tbody", {}, rows))
        : el("p", { class: "hint", text: "—" }));
  }

  function whatsAppText() {
    const t = T();
    const plan = state.plan;
    const meds = byNumber();
    const lines = [t.wa.title, ""];
    for (const slot of SLOTS) {
      if (!plan.clock[slot].length) continue;
      lines.push(`${SLOT_EMOJI[slot]} ${plan.slot_times[slot]} ${t.slots[slot]}`);
      for (const n of plan.clock[slot]) {
        const m = meds[n];
        lines.push(`  ${COLOUR_EMOJI[m.colour]}${n} ${medTitle(m)} – ${[doseText(m), m.meal ? t.meal[m.meal] : null, daysNote(m, t), courseNote(m)].filter(Boolean).join(", ")}`);
      }
    }
    if (plan.as_needed.length) {
      lines.push("", `🤒 ${t.wa.when}`);
      for (const n of plan.as_needed) {
        const m = meds[n];
        lines.push(`  ${COLOUR_EMOJI[m.colour]}${n} ${medTitle(m)} – ${[doseText(m), m.max_times_per_day ? t.maxTimes(m.max_times_per_day) : t.maxAsk].filter(Boolean).join(", ")}`);
      }
    }
    if ((plan.not_daily || []).length) {
      lines.push("", `📅 ${t.waNotDaily}`);
      for (const n of plan.not_daily) {
        const m = meds[n];
        lines.push(`  ${COLOUR_EMOJI[m.colour]}${n} ${medTitle(m)} – ${[doseText(m), m.frequency_text ? `${t.labelSays}"${m.frequency_text}"` : null].filter(Boolean).join(", ")}`);
      }
    }
    if (plan.check.length) {
      lines.push("", `⚠️ ${t.wa.check}`);
      for (const n of plan.check) lines.push(`  ${COLOUR_EMOJI[meds[n].colour]}${n} ${medTitle(meds[n])} – ${reasons(meds[n]).join(", ")}`);
    }
    const refills = plan.medicines.filter((m) => m.refill_by);
    if (refills.length) {
      lines.push("", `🛒 ${t.wa.refill}`);
      for (const m of refills) {
        lines.push(`  ${COLOUR_EMOJI[m.colour]}${m.number} ${medTitle(m)}: ${m.refill_by <= plan.today ? t.refillNow : `${t.refillBy} ${fmtDate(m.refill_by)}`}`);
      }
    }
    if (herbMix(plan)) lines.push("", `🌿 ${t.herbNote}`);
    lines.push("", t.wa.closing);
    return lines.join("\n");
  }
  function renderWhatsApp() {
    const text = whatsAppText();
    $("#waText").value = text;
    $("#waLink").href = `https://wa.me/?text=${encodeURIComponent(text)}`;
  }
  $("#copyBtn").addEventListener("click", async () => {
    const text = $("#waText").value;
    try { await navigator.clipboard.writeText(text); } catch (e) { $("#waText").select(); document.execCommand("copy"); }
    $("#copyBtn").textContent = "Copied";
    setTimeout(() => { $("#copyBtn").textContent = "Copy message"; }, 1500);
  });
  $("#printBtn").addEventListener("click", () => window.print());

  // Phone alarms: a calendar file the phone imports. Built here in the browser.
  // iPhone and iPad: Safari offers "Add All" to the Calendar app only for a calendar file that comes from the web
  // server (one saved from the page goes to the Files app), so there the file goes to the server and straight back
  // (backend/calendar_echo.py: nothing stored, no AI). Only where the server offers it (CFG.calendarUrl).
  const IOS = /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  // Apps that open links inside themselves (Facebook, Instagram, LINE, WeChat, the Google app) can't add to Calendar.
  const IN_APP = /FBAN|FBAV|Instagram|Line\/|WhatsApp|MicroMessenger|GSA\//.test(navigator.userAgent);
  function calendarFromServer(text) {
    const form = document.createElement("form");
    form.method = "POST";
    form.action = CFG.calendarUrl;
    form.acceptCharset = "utf-8";
    form.hidden = true;
    const field = document.createElement("textarea");
    field.name = "ics";
    field.value = text;
    form.append(field);
    document.body.append(form);
    form.submit();
    form.remove();
  }
  $("#icsBtn").addEventListener("click", () => {
    if (!state.plan) return;
    const t = T();
    const { text, events } = window.buildIcs(state.plan, t, {
      title: (m) => medTitle(m),
      describe: (m) => `${t.colours[m.colour]} ${m.number}: ${medTitle(m)} – ${[doseText(m), m.meal ? t.meal[m.meal] : null, daysNote(m, t)].filter(Boolean).join(", ")}`,
    });
    if (!events) {
      setStatus("warn", "There is nothing to put on the calendar yet: no medicine is on the clock.");
      return;
    }
    if (IOS && CFG.calendarUrl) {
      $("#icsHint").textContent = IN_APP
        ? "This page is open inside another app. Open it in Safari, then tap the button again."
        : "iPhone: on the next screen, tap \u201cAdd All\u201d. If nothing opens, open this page in Safari and tap again.";
      calendarFromServer(text);
      $("#icsBtn").textContent = "Opening Calendar\u2026";
      setTimeout(() => { $("#icsBtn").textContent = "Add alarms to phone calendar"; }, 4000);
      return;
    }
    const url = URL.createObjectURL(new Blob([text], { type: "text/calendar;charset=utf-8" }));
    const link = el("a", { href: url, download: "jam-ubat-alarms.ics" });
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 5000);
    $("#icsBtn").textContent = `Calendar file ready (${events} alarm${events > 1 ? "s" : ""})`;
    setTimeout(() => { $("#icsBtn").textContent = "Add alarms to phone calendar"; }, 4000);
  });

  // Grandma's button: send today's times to the demo device by Bluetooth (Chrome on Android or a computer).
  if (window.JamButton && window.JamButton.supported()) $("#buttonBox").hidden = false;
  $("#buttonBtn").addEventListener("click", async () => {
    if (!state.plan) return;
    const t = T();
    const status = $("#buttonStatus");
    const button = $("#buttonBtn");
    button.disabled = true;
    status.textContent = "Choose \"Jam Ubat Button\" in the list…";
    try {
      const { sent, taken } = await window.JamButton.send(state.plan, state.lang);
      const times = SLOTS.filter((s) => sent.slots[s]).map((s) => `${t.slots[s]} ${sent.slots[s]}`).join(", ");
      const done = SLOTS.filter((s) => taken[s]).map((s) => `${t.slots[s]} ${taken[s]}`).join(", ");
      status.textContent = `✓ Sent to the button: ${times || "no medicine times today"}.` +
        (sent.lang !== state.lang ? " The button speaks English for this language." : "") +
        (done ? ` Taken today on the button: ${done}.` : "");
    } catch (error) {
      status.textContent = error && error.name === "NotFoundError"
        ? "No button was chosen. Turn the button on, keep it near the phone, and try again."
        : `Could not reach the button (${(error && error.message) || error}). Turn it off and on, then try again.`;
    } finally {
      button.disabled = false;
    }
  });

  // A chat answer read aloud, sentence by sentence (a caregiver asked for an "Alexa-like" voice).
  function speakAnswer(text, button) {
    stopSpeaking();
    const run = speakRun;
    const items = text.split(/(?<=[.!?。！？])\s+|\n+/).map((t) => t.replace(/^•\s*/, "").trim()).filter(Boolean)
      .map((t) => ({ slot: null, text: t }));
    play(items, button, run);
  }
  function answerSpeakButton(text) {
    const t = T();
    const button = el("button", {
      type: "button", class: "speak speak-answer", "aria-label": t.say.listen, "aria-pressed": "false",
      onclick: () => (speakingButton === button ? stopSpeaking() : speakAnswer(text, button)),
    });
    button.dataset.slot = "answer"; // icon only, like the round buttons on the clock
    showSpeaking(button, false);
    return button;
  }

  // ---------- Ask Jam Ubat ----------
  function renderChips() {
    $("#chips").replaceChildren(...T().chips.map((q) => el("button", { type: "button", onclick: () => ask(q) }, q)));
    renderMic();
  }

  // ---------- Speaking mode: ask by voice, hear the answer (a caregiver asked for it) ----------
  // The phone's own speech recognition (Web Speech API). The browser sends the voice to its speech service;
  // Jam Ubat itself keeps no recording. Where the browser has none, the button stays hidden and typing still works.
  const REC_LANG = { zh: "zh-CN", ms: "ms-MY", en: "en-GB", ta: "ta-IN", id: "id-ID", tl: "fil-PH" };
  const MIC = '<rect x="12" y="3" width="8" height="16" rx="4" fill="currentColor"/><path d="M7.5 14.5a8.5 8.5 0 0 0 17 0M16 23v5M11 28h10" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/>';
  let recognition = null;
  const speechRecognizer = () => window.SpeechRecognition || window.webkitSpeechRecognition;
  function renderMic() {
    const has = Boolean(speechRecognizer());
    $("#micBtn").hidden = !has;
    $("#micNote").hidden = !has;
    if (!has) return;
    $("#micNote").textContent = T().say.micNote;
    showMic(Boolean(recognition));
  }
  function showMic(on) {
    const t = T();
    const button = $("#micBtn");
    button.classList.toggle("on", on);
    button.setAttribute("aria-pressed", String(on));
    button.replaceChildren(fixedIcon(MIC), on ? t.say.listening : t.say.mic);
  }
  function listen() {
    if (recognition) { recognition.stop(); return; }          // tap again to stop listening
    const Recognizer = speechRecognizer();
    if (!Recognizer || !state.plan) return;
    stopSpeaking();
    const t = T();
    const rec = new Recognizer();
    rec.lang = REC_LANG[state.lang] || "en-GB";
    rec.interimResults = true;                                  // show the words while the person speaks
    rec.continuous = false;                                     // one question, then send it
    rec.maxAlternatives = 1;
    let heard = "";
    let failed = null;
    rec.onresult = (event) => {
      heard = [...event.results].map((r) => r[0].transcript).join(" ").trim();
      $("#askInput").value = heard;
    };
    rec.onerror = (event) => { failed = event.error; };
    rec.onend = () => {
      recognition = null;
      showMic(false);
      if (heard) { ask(heard, true); return; }
      const blocked = failed === "not-allowed" || failed === "service-not-allowed";
      $("#chat").append(el("div", { class: "bubble assistant", text: blocked ? t.say.micBlocked : t.say.noSpeech }));
    };
    recognition = rec;
    showMic(true);
    try { rec.start(); } catch (e) { recognition = null; showMic(false); }
  }
  $("#micBtn").addEventListener("click", listen);

  async function ask(question, spoken = false) {
    question = question.trim();
    if (!question || !state.plan) return;
    const chat = $("#chat");
    chat.append(el("div", { class: "bubble user", text: question }));
    const waiting = el("div", { class: "bubble assistant" }, el("span", { class: "spinner" }));
    chat.append(waiting);
    $("#askInput").value = "";
    try {
      const result = await api("/ask", {
        question, labels: state.labels, language: state.lang, history: state.history.slice(-10), plan: state.plan,
      });
      // Plain text only: drop markdown markers the model sometimes adds.
      const answer = result.text.replace(/\*\*(.+?)\*\*/g, "$1").replace(/^#{1,6}\s+/gm, "").replace(/^\s*[-*]\s+/gm, "• ");
      waiting.textContent = answer;
      if (canSpeak) {
        const button = answerSpeakButton(answer);
        waiting.append(button);
        if (spoken) speakAnswer(answer, button);              // asked by voice: answer by voice, no tap needed
      }
      // A question Guardrails blocked is not sent again as history.
      if (!result.blocked) state.history.push({ role: "user", text: question }, { role: "assistant", text: result.text });
    } catch (e) {
      waiting.textContent = `⚠ ${e.message}`;
    }
  }
  $("#askForm").addEventListener("submit", (event) => { event.preventDefault(); ask($("#askInput").value); });

  for (const id of ["fileInput", "cameraInput"]) {
    document.querySelector(`label[for="${id}"]`).addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") { event.preventDefault(); $(`#${id}`).click(); }
    });
  }

  renderChips();
  renderThumbs();

  if (demoKeyChange) {
    window.alert({ saved: "Demo key saved on this phone (this browser only). Open #demokey=clear to remove it.",
                   cleared: "Demo key removed from this phone. The normal key is used.",
                   invalid: "That demo key does not look right. Nothing was changed." }[demoKeyChange]);
  }
  if (location.hash.startsWith("#clock=")) importSharedClock(location.hash.slice(7));
  const saved = loadClock();
  if (saved) {
    const radio = document.querySelector(`#lang input[value="${saved.lang}"]`);
    if (radio) { radio.checked = true; state.lang = saved.lang; }
    state.plan = saved.plan;
    state.refills = saved.refills || {};
    state.startedAt = saved.startedAt || saved.plan.today;
    applyTimes(state.plan);
    applyRefills(state.plan);
    state.labels = saved.labels;
    state.notes = saved.notes || {};
    state.confirmed = saved.confirmed || {};
    state.used = [];                 // photos are never kept
    state.usedBefore = [];
    state.plan.clock = window.JamNow.activeClock(state.plan, new Date(), true);   // a course that ended since is not shown
    state.view = "home";
    renderAll();
    renderSaved();
    // Refresh today's dates (week, refills) from the saved labels; offline, the saved clock simply stays.
    if (navigator.onLine && API) makePlan().catch(() => {});
  }
  let chosenLang = null;
  try { chosenLang = localStorage.getItem(LANG_KEY); } catch (e) { /* storage blocked */ }
  if (!saved && chosenLang) {
    const radio = document.querySelector(`#lang input[value="${chosenLang}"]`);
    if (radio) { radio.checked = true; state.lang = chosenLang; renderChips(); }
  }
  renderTrial();
  renderTourLabel();
  if (!saved && !chosenLang) showLangGate();
  else if (!saved && !tourSeen().intro) setTimeout(() => startTour("intro"), 300);   // a returning family doesn't need it
  else if (saved && !tourSeen().home) setTimeout(() => homeTour(false), 600);   // a clock made before the full guide existed
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(() => {});
})();
