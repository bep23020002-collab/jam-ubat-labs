// "I've taken it": the phone remembers which times of day were taken, so grandma (or her helper) can see it, a second
// dose is not taken by mistake (a pharmacist's worry: a forgotten morning tablet taken twice at night), and the family
// can see how the week went. Kept only on this phone, for the last 14 days.
(function () {
  "use strict";

  const KEY = "jamubat.taken.v2";
  const OLD_KEY = "jamubat.taken.v1";   // {day, slots}: today only (13 Dec 2026)
  const KEEP_DAYS = 14;
  const pad = (n) => String(n).padStart(2, "0");
  const dayOf = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  const timeOf = (d) => `${pad(d.getHours())}:${pad(d.getMinutes())}`;
  const addDays = (d, n) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);

  // {"2026-12-14": {"morning": "08:05"}, ...}
  function readAll(store) {
    let days = {};
    try {
      const saved = JSON.parse(store.getItem(KEY) || "null");
      if (saved && saved.days && typeof saved.days === "object") days = saved.days;
      const old = JSON.parse(store.getItem(OLD_KEY) || "null");
      if (old && old.day && old.slots && !days[old.day]) days[old.day] = old.slots;
    } catch (e) { /* storage blocked or damaged: start empty */ }
    return days;
  }

  function writeAll(store, days, date) {
    const oldest = dayOf(addDays(date, -(KEEP_DAYS - 1)));
    const kept = {};
    for (const [day, slots] of Object.entries(days)) if (day >= oldest && Object.keys(slots).length) kept[day] = slots;
    try {
      store.setItem(KEY, JSON.stringify({ days: kept }));
      return true;
    } catch (e) {
      return false;
    }
  }

  // {slot: "08:12"} for that day; {} when nothing was marked.
  function load(store, date) {
    return { ...(readAll(store)[dayOf(date)] || {}) };
  }

  // -> {taken: "08:12", saved} the first time that day; {already: "08:12"} when this time of day was taken already.
  function mark(store, slot, date) {
    const days = readAll(store);
    const today = days[dayOf(date)] || {};
    if (today[slot]) return { already: today[slot] };
    today[slot] = timeOf(date);
    days[dayOf(date)] = today;
    return { taken: today[slot], saved: writeAll(store, days, date) };
  }

  // "Pressed by mistake": forget that day's mark for this time of day.
  function undo(store, slot, date) {
    const days = readAll(store);
    const today = days[dayOf(date)] || {};
    delete today[slot];
    days[dayOf(date)] = today;
    writeAll(store, days, date);
  }

  // The last 7 days (oldest first), counting only days since the clock started and, today, only the times already
  // due (from 60 minutes before). slots: the times of day that have medicine, e.g. {morning: "08:00", evening: "19:00"},
  // or a function (date) -> those times on that date (some medicines are taken only on some days of the week).
  // -> {taken, due, days: [{day, taken, due}]}
  function week(store, date, slots, startDay) {
    const days = readAll(store);
    const nowMin = date.getHours() * 60 + date.getMinutes();
    const minutes = (hhmm) => { const [h, m] = String(hhmm).split(":").map(Number); return h * 60 + m; };
    const out = { taken: 0, due: 0, days: [] };
    for (let i = 6; i >= 0; i--) {
      const d = addDays(date, -i);
      const day = dayOf(d);
      if (startDay && day < startDay) continue;
      const marks = days[day] || {};
      let due = 0;
      let taken = 0;
      for (const [slot, hhmm] of Object.entries(typeof slots === "function" ? slots(d) : slots)) {
        const isDue = i > 0 || minutes(hhmm) - 60 <= nowMin || marks[slot];
        if (!isDue) continue;
        due += 1;
        if (marks[slot]) taken += 1;
      }
      out.days.push({ day, taken, due });
      out.taken += taken;
      out.due += due;
    }
    return out;
  }

  // The manual "Tell the family" WhatsApp link under "Taken at 08:05": not once the family link has told them
  // (sent, or already told), so the person is not asked to do it again (Codex UX review, 16 Dec). Kept while sending,
  // when it failed or the link ended, and on a phone with no family link at all.
  function tellByHand(familyStatus) {
    return familyStatus !== "sent" && familyStatus !== "already";
  }

  window.JamTaken = { load, mark, undo, week, dayOf, tellByHand };
})();
