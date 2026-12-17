// Grandma's button (a demo device: ESP32 + speaker + one big button, hardware/ in the repo).
// For a grandparent who can't use a phone: the family sends today's medicine times to it by Bluetooth, it speaks at
// each time, and she presses it after taking her medicine. Web Bluetooth works in Chrome on Android and computers,
// not on iPhone. Nothing goes through a server.
(function () {
  "use strict";

  const SERVICE = "8f3a0001-6a75-4d2a-9b1e-4a616d556274";
  const CLOCK = "8f3a0002-6a75-4d2a-9b1e-4a616d556274";   // we write the clock here (JSON)
  const LOG = "8f3a0003-6a75-4d2a-9b1e-4a616d556274";     // the button tells what was taken today (JSON)
  const SLOTS = ["morning", "noon", "evening", "bedtime"];
  const SPOKEN = ["zh", "ms", "en"];                       // the button's voices; other languages use English

  const supported = () => typeof navigator !== "undefined" && !!navigator.bluetooth;

  // What the button needs: the phone's local time (seconds, as if it were UTC: the button has no time zone),
  // the language, and the time of each time of day that has medicine today (null = none).
  function payload(plan, date, lang) {
    const clock = window.JamNow.activeClock(plan, date);
    const slots = {};
    for (const s of SLOTS) slots[s] = (clock[s] || []).length ? plan.slot_times[s] : null;
    return {
      now: Math.floor(date.getTime() / 1000) - date.getTimezoneOffset() * 60,
      lang: SPOKEN.includes(lang) ? lang : "en",
      slots,
    };
  }

  // Ask the person to pick the button, send the clock, read back what was taken today. -> {sent, taken}
  async function send(plan, lang) {
    const device = await navigator.bluetooth.requestDevice({ filters: [{ services: [SERVICE] }] });
    const server = await device.gatt.connect();
    try {
      const service = await server.getPrimaryService(SERVICE);
      const clockChar = await service.getCharacteristic(CLOCK);
      const sent = payload(plan, new Date(), lang);
      const bytes = new TextEncoder().encode(JSON.stringify(sent));
      await (clockChar.writeValueWithResponse ? clockChar.writeValueWithResponse(bytes) : clockChar.writeValue(bytes));
      let taken = {};
      try {
        const logChar = await service.getCharacteristic(LOG);
        const value = await logChar.readValue();
        taken = JSON.parse(new TextDecoder().decode(value)).taken || {};
      } catch (e) { /* an older button without the log: the clock was still sent */ }
      return { sent, taken };
    } finally {
      if (device.gatt.connected) device.gatt.disconnect();
    }
  }

  window.JamButton = { supported, payload, send, SERVICE, CLOCK, LOG };
})();
