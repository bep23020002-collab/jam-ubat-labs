#!/usr/bin/env bash
# Makes the voice clips from lines.tsv with the Mac's voices, then ../jamubat_button/clips.h.
# Replace a clip with a family member's own voice (any dialect): record it, save it as audio/<lang>/<name>.mp3, run the last step only.
set -euo pipefail
cd "$(dirname "$0")"
while IFS=$'\t' read -r lang voice name text; do
  mkdir -p "$lang"
  say -v "$voice" -r 165 -o /tmp/jamubat-clip.aiff "$text"
  ffmpeg -y -v error -i /tmp/jamubat-clip.aiff -ar 22050 -ac 1 \
    -af "silenceremove=start_periods=1:start_threshold=-50dB,areverse,silenceremove=start_periods=1:start_threshold=-50dB,areverse,volume=1.6" \
    -c:a libmp3lame -b:a 48k "$lang/$name.mp3"
done < lines.tsv
python3 - <<'PY'
from pathlib import Path
langs, names = ["zh", "ms", "en"], ["morning", "noon", "evening", "bedtime", "taken", "already", "notyet", "synced"]
out = ["// Voice clips (MP3, 22 kHz mono), made on a Mac with `say` from audio/lines.tsv. Made by audio/make_clips.sh.",
       "#pragma once", "#include <stdint.h>", "#include <stddef.h>", ""]
table = []
for lang in langs:
    for name in names:
        data = Path(lang, f"{name}.mp3").read_bytes()
        var = f"clip_{lang}_{name}"
        rows = [", ".join(f"0x{b:02x}" for b in data[i:i + 24]) for i in range(0, len(data), 24)]
        out.append(f"static const uint8_t {var}[] = {{\n  " + ",\n  ".join(rows) + "\n};")
        table.append(f'  {{"{lang}", "{name}", {var}, sizeof({var})}},')
out += ["", "struct Clip { const char *lang; const char *name; const uint8_t *data; size_t len; };",
        "static const Clip CLIPS[] = {", *table, "};", f"static const size_t CLIP_COUNT = {len(table)};", ""]
Path("../jamubat_button/clips.h").write_text("\n".join(out))
PY
