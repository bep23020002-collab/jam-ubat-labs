// Read the medicine clock aloud with the phone's own voice (Web Speech API).
// Runs only in the browser: nothing is sent to a server, nothing is stored, and it costs nothing on AWS.
// This file only builds the sentences and picks a voice; app.js plays them.
(function () {
  "use strict";

  const SLOT_ORDER = ["morning", "noon", "evening", "bedtime"];

  // Voice language tags to look for, best first. Phones report them as "zh-CN", "zh_CN" or "in-ID".
  const VOICE_LANGS = {
    zh: ["zh-CN", "zh-SG", "zh-MY", "zh-TW", "zh-HK", "zh", "cmn"],
    ms: ["ms-MY", "ms"],
    en: ["en-MY", "en-SG", "en-GB", "en-US", "en"],
    ta: ["ta-MY", "ta-SG", "ta-IN", "ta"],
    id: ["id-ID", "in-ID", "id", "in"],
    tl: ["fil-PH", "tl-PH", "fil", "tl"],
  };

  // "08:00" -> "8:00" and "22:00" -> "10:00": the time-of-day word before it already says morning or night.
  function spokenTime(hhmm) {
    const match = /^(\d{1,2}):(\d{2})$/.exec(String(hhmm || ""));
    if (!match) return String(hhmm || "");
    const hour = Number(match[1]) % 12 || 12;
    return `${hour}:${match[2]}`;
  }

  // Labels print names in capitals; a voice may spell "METFORMIN" letter by letter, so say "Metformin".
  // "500mg" -> "500 mg" so the number and the unit are read apart.
  function spokenName(text) {
    return String(text || "")
      .replace(/\b([A-Z])([A-Z]{3,})\b/g, (_, first, rest) => first + rest.toLowerCase())
      .replace(/(\d)([A-Za-zµ])/g, "$1 $2");
  }

  const join = (parts) => parts.filter(Boolean).join(", ");
  const end = (text) => (/[.。!?！？]$/.test(text) ? text : `${text}.`);

  // The sentences to read, in clock order. Each one says which time of day it belongs to,
  // so the page can light up that block while it is read. onlySlot reads one time of day.
  // h: { title(m), dose(m), course(m), reasons(m) } give the same words the clock shows.
  function build(plan, t, h, onlySlot) {
    const meds = Object.fromEntries(plan.medicines.map((m) => [m.number, m]));
    const items = [];
    const medLine = (m, details, slot) =>
      items.push({ slot, text: end(join([t.say.med(t.colours[m.colour], m.number), spokenName(h.title(m)), ...details])) });

    if (!onlySlot) items.push({ slot: null, text: end(t.clockTitle) });
    for (const slot of SLOT_ORDER) {
      if (onlySlot && slot !== onlySlot) continue;
      const numbers = plan.clock[slot] || [];
      if (!numbers.length && !onlySlot) continue; // the whole clock skips empty times
      items.push({ slot, text: end(join([t.slots[slot], spokenTime(plan.slot_times[slot])])) });
      if (!numbers.length) items.push({ slot, text: end(t.noMed) });
      for (const n of numbers) {
        const m = meds[n];
        medLine(m, [spokenName(h.dose(m)), m.meal ? t.meal[m.meal] : null, h.days ? h.days(m) : null, h.course(m)], slot);
      }
    }
    if (onlySlot) return items;

    if (plan.as_needed.length) {
      items.push({ slot: null, text: end(t.asNeededTitle) });
      items.push({ slot: null, text: end(t.asNeededNote) });
      for (const n of plan.as_needed) {
        const m = meds[n];
        medLine(m, [spokenName(h.dose(m)), m.max_times_per_day ? t.maxTimes(m.max_times_per_day) : null,
          m.meal ? t.meal[m.meal] : null], null);
      }
    }
    if ((plan.not_daily || []).length) {
      items.push({ slot: null, text: end(t.notDailyTitle) });
      items.push({ slot: null, text: end(t.notDailyNote) });
      for (const n of plan.not_daily) {
        const m = meds[n];
        medLine(m, [spokenName(h.dose(m)), m.frequency_text ? `${t.labelSays}${m.frequency_text}` : null], null);
      }
    }
    if (plan.check.length) {
      items.push({ slot: null, text: end(t.checkTitle) });
      for (const n of plan.check) medLine(meds[n], h.reasons(meds[n]), null);
    }
    if (plan.medicines.some((m) => m.traditional) && plan.medicines.some((m) => !m.traditional)) {
      items.push({ slot: null, text: end(t.herbNote) });
    }
    return items;
  }

  // The phone's best voice for a clock language, or null when it has none.
  function pickVoice(voices, code) {
    const norm = (v) => String(v.lang || "").replace(/_/g, "-").toLowerCase();
    for (const want of VOICE_LANGS[code] || [code]) {
      const w = want.toLowerCase();
      const found = (voices || []).filter((v) => norm(v) === w || norm(v).startsWith(`${w}-`));
      if (found.length) return found.find((v) => v.localService) || found[0];
    }
    return null;
  }

  const langFor = (code) => (VOICE_LANGS[code] || [code])[0];

  // "2026-12-09" -> "9 December 2026" / "2026年12月9日": a voice would read "9/12/2026" as 12 September.
  function spokenDate(iso, code) {
    const d = new Date(`${iso}T00:00:00`);
    if (Number.isNaN(d.getTime())) return String(iso || "");
    try {
      return d.toLocaleDateString(langFor(code), { day: "numeric", month: "long", year: "numeric" });
    } catch (e) {
      return d.toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
    }
  }

  window.JamSpeech = { build, pickVoice, langFor, spokenTime, spokenName, spokenDate };
})();
