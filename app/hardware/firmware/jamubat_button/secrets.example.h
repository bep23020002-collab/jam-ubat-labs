// Copy this file to secrets.h in this same folder and fill it in there. secrets.h is git-ignored: never commit it.
// Without secrets.h (or with an empty WIFI_SSID) the button builds and works offline, exactly as before WiFi.

// The phone hotspot (2.4 GHz: on an iPhone turn on "Maximize Compatibility"). Copy the name exactly, including
// spaces and apostrophes (an iPhone's "Alvin’s iPhone" uses a curly ’, not ').
#define WIFI_SSID ""
#define WIFI_PASSWORD ""

// From 17 Dec: when grandma presses "taken", also tell the family (the same "taken" API the phone's WhatsApp alert uses).
// OFF until the alert is deployed. Sends only {"slot": "morning", "time": "08:05"}: no medicine names, no personal data.
// Use the SAME link id as grandma's phone: then the phone and the button together send one WhatsApp per time of day.
#define TAKEN_HOOK_ON 0
#define TAKEN_URL ""                    // https://sdznitpy0i.execute-api.ap-southeast-5.amazonaws.com/prod/family-link/<link id>/taken
#define TAKEN_TOKEN ""                  // the API key: the demo key (REDEPLOY.md "Turn on the abuse limits") or the page's key
#define TAKEN_TOKEN_HEADER "x-api-key"  // the header the API key goes in
