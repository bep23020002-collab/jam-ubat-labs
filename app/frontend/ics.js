// Builds a calendar file (.ics) so the phone rings at each medicine time.
// Built in the browser and nothing is stored. On an iPhone the finished file makes one trip to our server and
// straight back, because Safari adds to Calendar only from the server (backend/calendar_echo.py).
// Times are "floating" local times, so the phone rings at 08:00 wherever it is.
(function () {
  "use strict";

  const SLOT_ORDER = ["morning", "noon", "evening", "bedtime"];
  const DAYS = 30;          // repeat for 30 days, then make a new clock after the refill
  const REFILL_TIME = "09:00";
  const REPEAT_MINUTES = 10;  // the second reminder, in case the first one was missed

  const ymd = (iso) => iso.replace(/-/g, "");
  function addDays(iso, n) {
    const d = new Date(iso + "T00:00:00Z");
    d.setUTCDate(d.getUTCDate() + n);
    return d.toISOString().slice(0, 10);
  }
  const pad = (n) => String(n).padStart(2, "0");
  // The phone's own date and time, as the page and the calendar see them.
  const localDay = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  const localTime = (d) => `${pad(d.getHours())}:${pad(d.getMinutes())}`;
  const utcStamp = (now) => now.toISOString().replace(/[-:]/g, "").replace(/\.\d{3}/, "");
  const esc = (text) => String(text)
    .replace(/\\/g, "\\\\").replace(/;/g, "\\;").replace(/,/g, "\\,").replace(/\r?\n/g, "\\n");

  // RFC 5545: lines are at most 75 octets; longer ones continue on the next line after a space.
  function fold(line) {
    const enc = new TextEncoder();
    const parts = [];
    let current = "";
    let bytes = 0;
    for (const ch of line) {
      const size = enc.encode(ch).length;
      const limit = parts.length ? 74 : 75;
      if (bytes + size > limit) {
        parts.push(current);
        current = "";
        bytes = 0;
      }
      current += ch;
      bytes += size;
    }
    parts.push(current);
    return parts.join("\r\n ");
  }

  /**
   * plan: the /plan result. t: the I18N phrases for the chosen clock language.
   * opts.describe(med) -> one line about a medicine. opts.title(med) -> its name and strength.
   */
  function buildIcs(plan, t, opts) {
    const now = opts.now || new Date();
    const start = plan.today;
    const meds = Object.fromEntries(plan.medicines.map((m) => [m.number, m]));
    const lines = [
      "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Jam Ubat//Medicine Clock//EN",
      "CALSCALE:GREGORIAN", "METHOD:PUBLISH", "X-WR-CALNAME:Jam Ubat",
    ];
    let count = 0;

    // again: text for a second alarm 10 minutes later (a tester asked for a repeat reminder).
    function addEvent(summary, description, date, time, until, again, byday) {
      count += 1;
      lines.push(
        "BEGIN:VEVENT",
        `UID:jam-ubat-${ymd(start)}-${count}-${Math.random().toString(36).slice(2, 10)}@jamubat`,
        `DTSTAMP:${utcStamp(now)}`,
        `DTSTART:${ymd(date)}T${time.replace(":", "")}00`,
        "DURATION:PT15M",
      );
      if (until) lines.push(byday ? `RRULE:FREQ=WEEKLY;BYDAY=${byday};UNTIL=${ymd(until)}T235959`
        : `RRULE:FREQ=DAILY;UNTIL=${ymd(until)}T235959`);
      lines.push(
        `SUMMARY:${esc(summary)}`,
        `DESCRIPTION:${esc(description)}`,
        "BEGIN:VALARM", "ACTION:DISPLAY", `DESCRIPTION:${esc(summary)}`, "TRIGGER:PT0M", "END:VALARM",
      );
      if (again) {
        lines.push("BEGIN:VALARM", "ACTION:DISPLAY", `DESCRIPTION:${esc(again)}`, `TRIGGER:PT${REPEAT_MINUTES}M`, "END:VALARM");
      }
      lines.push("END:VEVENT");
    }

    // One daily alarm per time of day. Medicines with a short course get their own alarm that stops on the last day;
    // medicines taken only on some days (0 = Monday) get a weekly alarm on those days.
    const lastDefault = addDays(start, DAYS - 1);
    const BYDAY = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"];
    const weekday = (iso) => (new Date(iso + "T00:00:00Z").getUTCDay() + 6) % 7;
    for (const slot of SLOT_ORDER) {
      const groups = {};
      for (const n of plan.clock[slot] || []) {
        const m = meds[n];
        const last = m.course_end && m.course_end < lastDefault ? m.course_end : lastDefault;
        const days = Array.isArray(m.days) && m.days.length ? m.days.join(",") : "";
        const key = `${last}|${days}`;
        (groups[key] = groups[key] || []).push(m);
      }
      for (const [key, group] of Object.entries(groups)) {
        const [last, days] = key.split("|");
        let first = start;
        if (days) {
          const on = days.split(",").map(Number);
          while (!on.includes(weekday(first)) && first <= last) first = addDays(first, 1);
        }
        if (last < first) continue;
        addEvent(t.alarm.title(t.slots[slot], plan.slot_times[slot]),
          group.map(opts.describe).join("\n"), first, plan.slot_times[slot], last, t.alarm.again,
          days ? days.split(",").map((d) => BYDAY[Number(d)]).join(",") : null);
      }
    }

    // One reminder on each refill date. A refill that is already due rings at the next 09:00 still ahead
    // (today before 09:00, otherwise tomorrow): a one-time alarm set in the past never rings.
    const today = localDay(now);
    const firstRefillDay = localTime(now) < REFILL_TIME ? today : addDays(today, 1);
    for (const m of plan.medicines) {
      if (!m.refill_by) continue;
      const date = m.refill_by < firstRefillDay ? firstRefillDay : m.refill_by;
      addEvent(t.alarm.refill(opts.title(m)), t.alarm.refillNote, date, REFILL_TIME, null);
    }

    lines.push("END:VCALENDAR");
    return { text: lines.map(fold).join("\r\n") + "\r\n", events: count };
  }

  window.buildIcs = buildIcs;
})();
