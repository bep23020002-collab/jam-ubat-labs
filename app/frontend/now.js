// Which time of day to show in the big "What do I take now?" card, from the phone's clock.
// Only times of day that have medicine count. A time is "now" from 60 minutes before it until 120 minutes after it;
// otherwise the card shows the next one today, or the first one tomorrow.
(function () {
  "use strict";

  const SLOT_ORDER = ["morning", "noon", "evening", "bedtime"];
  const BEFORE = 60;   // minutes before a medicine time that it already counts as "now"
  const AFTER = 120;   // minutes after it that it still counts as "now" (a late dose is still today's dose)

  const minutes = (hhmm) => {
    const [h, m] = String(hhmm || "").split(":").map(Number);
    return Number.isFinite(h) && Number.isFinite(m) ? h * 60 + m : null;
  };

  // Today's clock without medicines whose course has ended since the plan was made (a saved clock opened days later,
  // also without internet), and without medicines not taken on this day of the week (days: 0 = Monday; a doctor's
  // example: "A on Mon, Wed, Fri; B on Sat and Sun"). allDays: keep those (for the whole-day chart).
  function activeClock(plan, date, allDays) {
    const pad = (n) => String(n).padStart(2, "0");
    const today = `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
    const weekday = (date.getDay() + 6) % 7;
    const off = new Set((plan.medicines || []).filter((m) => (m.course_end && m.course_end < today)
      || (!allDays && Array.isArray(m.days) && m.days.length && !m.days.includes(weekday))).map((m) => m.number));
    const out = {};
    for (const s of Object.keys(plan.clock || {})) out[s] = plan.clock[s].filter((n) => !off.has(n));
    return out;
  }

  // -> {slot, kind: "now" | "next" | "tomorrow", day} or null when nothing is on the clock today or tomorrow.
  // day: the date whose medicines the card shows (tomorrow's can differ when some are taken only on some days).
  function pick(plan, date) {
    const nowMin = date.getHours() * 60 + date.getMinutes();
    const slotsOn = (day) => {
      const clock = activeClock(plan, day);
      return SLOT_ORDER
        .filter((s) => (clock[s] || []).length && minutes(plan.slot_times[s]) !== null)
        .map((s) => ({ slot: s, at: minutes(plan.slot_times[s]) }));
    };
    const slots = slotsOn(date);
    const current = slots.filter((s) => nowMin >= s.at - BEFORE && nowMin <= s.at + AFTER).pop();
    if (current) return { slot: current.slot, kind: "now", day: date };
    const next = slots.find((s) => s.at > nowMin);
    if (next) return { slot: next.slot, kind: "next", day: date };
    const tomorrow = new Date(date.getFullYear(), date.getMonth(), date.getDate() + 1, 12);
    const first = slotsOn(tomorrow)[0];
    return first ? { slot: first.slot, kind: "tomorrow", day: tomorrow } : null;
  }

  window.JamNow = { pick, activeClock };
})();
