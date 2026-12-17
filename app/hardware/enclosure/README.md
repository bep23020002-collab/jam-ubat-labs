# Jam Ubat button box (demo only)

A box for the hardware demo: ESP32 + small speaker + button + light. Mr. Thoni (13 Dec 2026): fine "as long as it's just for demo purposes and not for selling the product".

Files: `jamubat_box.scad` (change the numbers at the top), `base.stl`, `lid.stl`, `cap.stl` (big button), `plate.stl` (holds the small switch), `preview.png`, `assembly.png`, `lid_top.png`.

- Outside: about 102 x 66 x 42 mm (base) + 2.4 mm lid. Inside: 98 x 62 x 40 mm.
- Lid: speaker grille on the left for our 50 mm speaker (8 ohm 1 W; glue it under the grille with hot glue or double-sided tape), a 30 mm printed big button with a tick on it, 5 mm light above it, "Jam Ubat" engraved under it.
- Big button: the printed cap goes into the lid hole from inside (its cone stops it), and its peg presses a small tactile switch. The switch is glued into the pocket of the plate; the plate screws onto the two posts under the lid (M2.5 or small self-tapping screws). Wires go through the slots. Set for our 6x6x5 mm 4-pin switch (`switch_w = 6`, `switch_h = 5`); for a 12x12x7.3 switch use 12 and 7.3. If the button feels loose or doesn't click, change `stem_len` by 0.5 mm and print the cap again (18 min).
- No big button: set `big_button = false` and `button_hole` (7 for a bare 6x6 button, 24 for an arcade button).
- Base: USB cable hole 12 x 8 mm on the right short side (put the ESP32's USB end there), 4 screw posts for M3 self-tapping screws, small sound holes in the floor.

Before printing, measure your parts and change these numbers if needed: `speaker_d`, `button_hole` (7 for a bare 6x6 button, 24 for an arcade button), `usb_w`/`usb_h`/`usb_z`, `inner_h` (room for the ESP32 with wires).

Print: PLA, 0.2 mm layers, 15 % infill, no supports. Base open side up; lid top face down on the bed (the name is mirrored for this). PrusaSlicer's default profile estimates about 4 h (base) + 1 h 40 min (lid) + 18 min (cap) + 14 min (plate); a fast printer needs much less. Print the cap and plate first and try the click before printing the big parts.
Export again after a change: `openscad -o base.stl -D 'part="base"' jamubat_box.scad` (and the same with "lid").

**14 Dec: lid v2 (`gcode/JU_LID2.gcode`, about 1 h 53 min, same settings).** The printed 30 mm cap would not go into the
first lid's 30.6 mm hole (the lid prints top face down, so the hole's first layers spread inwards). Lid v2: hole 31.4 mm
(0.7 mm each side) with a bevel on its top edge, and the two posts 1 mm longer: with the switch in the plate's pocket
(pocket side up, against the posts) the cap's peg now stops 0.3 mm above the switch instead of pressing it 0.7 mm.
Keep the cap and plate you printed. See `button-section.png`.
