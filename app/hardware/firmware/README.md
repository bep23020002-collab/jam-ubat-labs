# Jam Ubat button: firmware (demo only)

For grandparents who can't use a phone. The family makes the medicine clock in the Jam Ubat app; the box lights up and
speaks at each medicine time; grandma presses the big button when she has taken it. Pressing again for the same time
says "this one is already taken, don't take it again". Mr. Thoni (13 Dec 2026): fine for demo purposes, not for selling.

## Parts (what we have)
- ESP32-S3 DevKitC board (S3-N16R8).
- **DY-SV19T MP3 module**: has its own amplifier (speaker straight on SPK+/SPK−) and a TF card slot. The 24 voice clips go on the card (see below). `USE_DY_SV19T 1` in the sketch (the default).
  - Instead, a MAX98357A I2S amplifier also works: set `USE_DY_SV19T 0`; then the clips are built into the ESP32's flash (clips.h) and no card is needed. Wiring: GPIO6 BCLK, GPIO7 LRC, GPIO15 DIN, 5Vin VIN, G GND.
- Speaker (4–8 ohm), with its two wires on SPK+ and SPK−.
- A 6x6x5 mm tactile switch under the printed big button; or just use the board's BOOT button.
- A 5 mm LED + 220 ohm resistor for the light on the lid; one 220 ohm to 1k resistor for CON3.
- Female–female jumper wires, USB-C cable + power bank, an empty TF card (FAT32, up to 32 GB).

## Wiring with the DY-SV19T
| ESP32-S3 board | To |
|---|---|
| GPIO17 (TX) | module RX/IO2 (on the DY-SV19T; RX/IO1 on the SV17F/SV5W) |
| GPIO18 (RX) | module TX/IO1 (on the DY-SV19T; TX/IO0 on the SV17F/SV5W) |
| 5Vin | module 5V_VDD (see the IN-OUT note below) |
| G | module GND, CON1, CON2 |
| 3V3 | 220 ohm to 1k resistor → module CON3 (10k is too weak on the SV19T) |
| GPIO4 | button, other leg to G |
| GPIO5 | 220 ohm → LED long leg; LED short leg → G |
**5V for the module (14 Dec, found on our board):** our ESP32-S3 clone (YD-ESP32-S3 type, "IN-OUT" printed next to the RGB light) gives NO 5 V on its 5Vin pin from USB until the IN-OUT pads are bridged with solder (measured by others: about 1.8 V). With 1.8 V the module only clicks once and does nothing. Either bridge IN-OUT, or feed the module's 5V_VDD from another 5 V source (power bank / USB charger) with its GND joined to the ESP32's G. After bridging, never connect another 5 V supply to 5Vin while USB is plugged in.

The DY-SV19T's own pin names (printed on its back): top row GND, CON1, CON2, CON3/BUSY, 5V_VDD, ..., SPK; bottom row TX/IO1, RX/IO2, IO3, IO4, ONE_LINE/IO5, IO6, IO7, IO8, USBDM, USBDP (IO1 to IO8, not IO0 to IO7).

CON1 = low, CON2 = low, CON3 = high puts the DY module in serial (UART) mode, 9600 baud (tried on our SV19T on 14 Dec: works with a 220 ohm–1k pull-up on CON3). The module's logic is 3.3 V, the same as the ESP32. Speaker on SPK+ and SPK−. Don't use GPIO35–37 (the PSRAM uses them on N16R8 boards).

## The TF card
**What finally made it work (14 Dec, measured):** the DY-SV19T has a weak pull-DOWN inside on CON3 (about 40k). With a 10k pull-up, CON3 sat at 2.67 V, just under the 2.7 V the module needs to read "high" at power-on, so it never entered serial mode and ignored every command (and its TX stayed silent). With 220 ohm to 1k from 3V3 to CON3 it reads high, enters serial mode and answers the state query (`AA 01 01 00 AC` = stopped). So: CON3 gets 220 ohm to 1k, NOT 10k. Unplug and replug after changing CON pins (they are read only at power-on).
Quick checks that helped: with CON3 = low and CON2 = high (I/O mode) touching TX/IO1 to GND plays track 1 without any ESP32, which proves module, card and speaker.
The card: we also re-partitioned it to a 512 MB FAT32 first partition (as it was when it worked in an older project); whether a 16 GB FAT32 partition also works was not tested after the CON3 fix. On a Mac:
`diskutil partitionDisk /dev/diskN MBR FAT32 JAMUBAT 512M "Free Space" FREE R` (check diskN with `diskutil list` first: this erases that card), then the copy script below.

The module plays "track 5" as the 5th sound file it finds on the card (the order they were copied), not by name, and macOS adds hidden "._" files that it would count too. So copy with the script, onto an empty FAT32 card:
```
hardware/firmware/audio/copy_to_sd.sh "/Volumes/NO NAME"
```
Tracks: 1–8 Chinese, 9–16 Malay, 17–24 English, each in this order: morning, noon, evening, bedtime, taken, already taken, not yet, clock updated.

## Flash it
Arduino IDE: board "ESP32S3 Dev Module", Flash Size 16MB, PSRAM "OPI PSRAM", Partition Scheme "Huge APP (3MB No OTA)". Needs the ArduinoJson library. Plug into the port marked COM/UART (or USB with "USB CDC On Boot" enabled).
Or on this Mac:
```
arduino-cli compile --upload -p /dev/cu.usbmodem* --fqbn "esp32:esp32:esp32s3:FlashSize=16M,PSRAM=opi,PartitionScheme=huge_app" jamubat_button
```
If it doesn't upload: hold BOOT, press RST, let go of BOOT, upload again.
USB console (the commands for testing the module, and `n` for WiFi): `arduino-cli monitor -p /dev/cu.usbmodem* -c baudrate=115200`, then type a letter and Enter.

## WiFi (16 Dec): the time from the internet; from 17 Dec, telling the family
With WiFi the button takes the time from the internet (Malaysia, UTC+8), so it rings on time without a phone. That
matters because an iPhone can't send the time: Chrome on iPhone has no Web Bluetooth. The phone's Bluetooth time stays
the fallback, and everything else over Bluetooth (the times, the language, the taken log) works as before. WiFi never
holds up the button or the voice: with no WiFi, or a wrong password, the button works exactly as before and quietly
tries again every 30 s.

Set it up in 3 steps:
1. **Phone hotspot on.** iPhone: Settings > Personal Hotspot > Allow Others to Join, and turn on **Maximize
   Compatibility** (the ESP32 only has 2.4 GHz WiFi); stay on that screen while the button connects. Android: set the
   hotspot band to 2.4 GHz.
2. **Type the name and password into `jamubat_button/secrets.h`**, between the quotes (if the file is missing, copy
   `secrets.example.h` to `secrets.h` first). Copy the name exactly: an iPhone called "Alvin’s iPhone" has a curly ’.
   git ignores `secrets.h`: it is never committed.
3. **Flash it** (above), open the console and type `n`. It should say `wifi: connected` and `internet time: synced`.
   At power-up the light blinks while it connects (at most 20 s) and stays on for 1 s once connected.

At the venue use the phone hotspot, not the venue WiFi: venue WiFi often has a login page the button can't get past.
If `n` says "hotspot not found" (NO_AP_FOUND): hotspot on, Maximize Compatibility on, name exact. AUTH_FAIL or
4WAY_HANDSHAKE_TIMEOUT: the password. The console never prints the WiFi name, the password, the URL or the key.

**Telling the family (17 Dec, OFF by default).** It uses the phone's WhatsApp alert API (branch `whatsapp-taken`,
REDEPLOY.md "Turn on the WhatsApp alert"), so first deploy that and make a family link on the Family page. Then in
`secrets.h`:
- `TAKEN_HOOK_ON 1`
- `TAKEN_URL "https://sdznitpy0i.execute-api.ap-southeast-5.amazonaws.com/prod/family-link/<link id>/taken"`. The link id
  (22 letters, digits, - and _) is the one in grandma's clock link. It is not shown on screen: on the browser that made
  the link, the DevTools console gives it with `JSON.parse(localStorage["jamubat.familyLink"]).id`. Use the same id as
  grandma's phone, so the phone and the button together send only one WhatsApp per time of day.
- `TAKEN_TOKEN`: the API key (sent as `x-api-key`): the demo key (REDEPLOY.md "Turn on the abuse limits") or the page's key.

The first "taken" press for a time of day then POSTs `{"slot": "morning", "time": "08:05"}`: no medicine names, no
personal data. A second press ("already taken") sends nothing. The call runs in its own task (up to 5 tries in 2.5
minutes), so the button never waits for it. The server's certificate is checked against Amazon Root CA 1
(`amazon_root_ca1.h`; our API Gateway's chain was checked against it on 16 Dec). The console line and `n` show the
answer: `200 sent` = the family was told; `200 already` = told earlier today (by the phone or the button), no second
WhatsApp; `200 failed:send` = WhatsApp refused, the button tries again; `200 failed:limit` = the day's cap; `403` = the
API key; `404` = the alert is off on the server (or a wrong URL); `410` = the link ended or was removed.

## Use
- On power-up the light flashes green twice (then blinks while WiFi connects, if set up). Default times before the phone sends anything: morning 08:00, evening 19:00 (it only rings on time once it knows the time, from the internet over WiFi or from the phone, because the board has no battery clock).
- Hold the button 2 s: the next medicine time rings now (for the demo). Then press once: "noted". Press again: "already taken, don't take it again".
- The phone sends the clock by Bluetooth (device "Jam Ubat Button"): write JSON to characteristic 8f3a0002-…:
  `{"now": <local time in seconds, as if UTC>, "lang": "zh" | "ms" | "en", "slots": {"morning": "08:00", "noon": null, "evening": "19:00", "bedtime": "22:00"}}`.
  Once the internet time has come in over WiFi, `now` is not used (the times and language still are).
  Characteristic 8f3a0003-… (read/notify) gives today's `{"taken": {"morning": "08:05"}}`.
- Voices: Chinese (Tingting), Malay (Amira), English (Daniel), made on a Mac (`audio/make_clips.sh`). A family member's own voice in any dialect can replace any clip.
- **Finale (18 Dec): English on stage.** `STAGE_LANG "en"` in the sketch makes the button always speak English (Daniel, tracks 17-24: "Time for your morning medicine. Please take it, then press the button." / "Okay, noted." / "You have already taken this medicine. Don't take it again."), whatever the phone sends or the board saved. Set it to `""` to follow the phone's language again. The 14 Dec backup video is in Chinese.
- **Finale: always "morning" on stage.** `STAGE_SLOT 0` makes the 2-s hold ring "morning" and a press with nothing ringing count as "morning", whatever the time (with the normal logic the slot due at 10:00-11:15 would be evening, or "not medicine time yet"), and the box never rings by itself. With its own family link, the stage press sends the button's WhatsApp, as long as nobody presses the button on 18 Dec before the demo. `-1` = normal.
- **Volume 24 (17 Dec):** at 30 with WiFi on, sentences sometimes stopped after ~0.5 s (the speaker's current pulls the 5 V down; with the speaker unplugged the module always played to the end). 24 plus WiFi transmit power 13 dBm plays every sentence smoothly (Alvin, 17 Dec 14:0x).

Built and compiled on 13 Dec 2026 (arduino-esp32 3.3.11): DY-SV19T version 0.63 MB, MAX98357A version 1.18 MB, of 3 MB. Not yet tried on the real board or module.
With WiFi, internet time and the taken hook (16 Dec, same core): DY-SV19T version 1.16 MB (37 %), MAX98357A version 1.72 MB (54 %), of 3 MB.
**Tested on the board, 17 Dec 01:10** (DY-SV19T, volume 30, iPhone hotspot): WiFi, internet time (Malaysia), English voice ring → "Okay, noted." → "already taken", and the taken hook: the WhatsApp reached the family phone. Lessons: the console is on the COM port (the native USB port only shows the chip's start-up lines); an iPhone hides its hotspot when nothing is connected and the Personal Hotspot screen is closed (NO_AP_FOUND); sentences cut off after 0.5 s were a speaker-wire problem (with the speaker unplugged the module played to the end).
