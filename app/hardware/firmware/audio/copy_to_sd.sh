#!/usr/bin/env bash
# Copies the 24 voice clips to an EMPTY FAT32 TF card for the DY-SV19T, in play order.
# The module plays "track 5" as the 5th sound file it finds on the card (copy order), not by file name,
# and macOS adds hidden "._" files that the module would count as sounds. This script avoids both.
# Usage: ./copy_to_sd.sh /Volumes/NAME_OF_THE_CARD
set -euo pipefail
card="${1:?Give the card, e.g. /Volumes/NO\ NAME}"
cd "$(dirname "$0")/sd_card"
[ -d "$card" ] || { echo "Not found: $card"; exit 1; }
if find "$card" -mindepth 1 -maxdepth 1 ! -name ".*" | grep -q .; then
  echo "The card is not empty. Use an empty card (or erase it as MS-DOS (FAT32) in Disk Utility first)."; exit 1
fi
touch "$card/.metadata_never_index"            # no Spotlight files on the card
for f in $(ls *.mp3 | sort); do
  cp -X "$f" "$card/$f"                         # -X: no extra attributes, so no "._" file
  sync
done
dot_clean -m "$card" 2>/dev/null || true
find "$card" -name "._*" -delete 2>/dev/null || true
echo "Copied: $(ls "$card"/*.mp3 | wc -l | tr -d ' ') clips. Eject the card before taking it out."
