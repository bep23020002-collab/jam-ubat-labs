// Jam Ubat button box: a demo enclosure for the ESP32 + speaker + button + light.
// Change the numbers below to fit your parts, then: Design > Render, File > Export STL.
// part = "base", "lid", "cap" (the big button), "plate" (holds the small switch under the lid) or "both" (a picture).
// The big button: a printed cap goes through the lid and presses a small tactile switch held by the plate.

part = "both";

/* [Box inside, mm] */
inner_w = 98;     // long side (room for the 50 mm speaker and the big button side by side)
inner_d = 62;     // short side
inner_h = 40;     // depth of the base: the ESP32-S3 board standing on its jumper-wire plugs (~20 mm) fits under the button plate
wall    = 2.2;
floor_t = 2.0;
corner  = 6;      // corner radius

/* [Lid] */
lid_t   = 2.4;    // lid thickness
lip_h   = 4;      // lip that goes inside the base
fit     = 0.35;   // gap for the lip; bigger = looser

/* [Speaker, on the lid, left] */
speaker_d     = 50;    // speaker diameter (ours: 50 mm, 8 ohm 1 W): glue it under the grille
grille_hole   = 2.4;
grille_pitch  = 4.6;

/* [Button and light, on the lid, right] */
big_button  = true;    // true: printed big cap + plate; false: just a hole for a bought button
button_hole = 12.6;    // used when big_button = false: 12x12 button with a cap; 7 for a bare 6x6; 24 for an arcade button
led_hole    = 5.2;     // 5 mm LED

/* [Big printed button] */
cap_d     = 30;        // the part you press
hole_gap  = 0.7;       // room around the cap in the lid's hole, each side. 14 Dec: 0.3 was too tight on the
                       // Ender-3 V2 (the lid prints top face down, so the hole's first layers spread inwards)
hole_chamfer = 0.6;    // bevel on the hole's top edge, for the same reason
cap_rise  = 3;         // how far it stands above the lid
stem_len  = 2;         // the peg under the cap that presses the switch
switch_w  = 6;         // the small tactile switch: 6 (6x6, ours) or 12 (12x12)
switch_h  = 5;         // its height from the plate to the top of its plunger (ours: 6x6x5 mm; 12x12x7.3)
plate_t   = 2;
plate_screw = 2.4;     // M2.5 / small self-tapping screw
label       = "Jam Ubat";

/* [Cable] */
usb_w = 13;            // hole for the USB-C plug, on the short side
usb_h = 10;
usb_z = 12;            // height of the hole's bottom above the floor (board on its jumper plugs: USB-C at about 17 mm)

/* [Screws] */
post_d   = 7;
screw_d  = 2.6;        // M3 self-tapping into the post
head_d   = 6;

$fn = 48;

outer_w = inner_w + 2 * wall;
outer_d = inner_d + 2 * wall;

module rounded(w, d, h, r) {
    linear_extrude(h) offset(r) offset(-r) square([w, d], center = true);
}

post_xy = [for (sx = [-1, 1], sy = [-1, 1]) [sx * (inner_w / 2 - post_d / 2), sy * (inner_d / 2 - post_d / 2)]];

btn_x = inner_w / 2 - 22;   // the lid prints upside down, so y is flipped: on the box the light is above the button
btn_y = 2;
led_y = -20;
cone  = 2.5;                 // the cap's stop under the lid (a cone, so it prints without supports)
flange_t = 1.0;
z_act   = lid_t + cone + flange_t + stem_len + 0.3;   // top of the switch plunger, measured from the top of the lid
z_plate = z_act + switch_h;                           // where the switch's base sits (bottom of the plate's pocket)
pocket  = 1;                                          // the switch sits 1 mm deep in the plate
z_post  = z_plate - pocket;                           // the posts end here: the plate's pocket side touches them.
                                                      // 14 Dec: they ended at z_plate - plate_t, 1 mm short, which
                                                      // left the switch pressed 0.7 mm by the cap at rest
plate_posts = [[btn_x - 15, btn_y + 15], [btn_x + 15, btn_y - 15]];
plate_w = 36;
echo(str("cap peg tip ", lid_t + cone + flange_t + stem_len, " mm, switch plunger top ", z_post + pocket - switch_h,
          " mm, posts end ", z_post, " mm under the top of the lid; hole ", cap_d + 2 * hole_gap, " mm for a ", cap_d, " mm cap"));

// The big button, printed top face down. On the box it stands cap_rise above the lid.
module cap() {
    body = cap_rise + lid_t;
    difference() {
        union() {
            cylinder(d = cap_d, h = body);
            translate([0, 0, body]) cylinder(d1 = cap_d, d2 = cap_d + 5, h = cone);
            translate([0, 0, body + cone]) cylinder(d = cap_d + 5, h = flange_t);
            translate([0, 0, body + cone + flange_t]) cylinder(d = 5, h = stem_len);
        }
        // a tick engraved on the top, so the button says "taken"
        translate([0, 0, -0.01]) linear_extrude(0.8) mirror([0, 1, 0]) scale(cap_d / 30) translate([0, -2])
            polygon([[-9, 1], [-6.5, 3.5], [-3, 0], [6.5, 9.5], [9, 7], [-3, -5]]);
    }
}

// Holds the small switch facing the cap. Screws to the two posts under the lid.
module plate() {
    difference() {
        translate([-plate_w / 2, -plate_w / 2, 0]) cube([plate_w, plate_w, plate_t]);
        // the switch sits in this pocket (glue it), its legs and wires go through the slots
        translate([-(switch_w + 0.4) / 2, -(switch_w + 0.4) / 2, plate_t - 1]) cube([switch_w + 0.4, switch_w + 0.4, 2]);
        for (sx = [-1, 1]) translate([sx * (switch_w / 2 + 0.2) - 1.5, -(switch_w + 2) / 2, -1]) cube([3, switch_w + 2, plate_t + 2]);
        for (p = [[-15, 15], [15, -15]]) translate([p[0], p[1], -1]) cylinder(d = plate_screw + 0.6, h = plate_t + 2);
    }
}

module base() {
    difference() {
        union() {
            difference() {
                rounded(outer_w, outer_d, floor_t + inner_h, corner);
                translate([0, 0, floor_t]) rounded(inner_w, inner_d, inner_h + 1, corner - wall);
            }
            for (p = post_xy) translate([p[0], p[1], 0]) cylinder(d = post_d, h = floor_t + inner_h - lip_h - 0.5);
        }
        for (p = post_xy) translate([p[0], p[1], floor_t]) cylinder(d = screw_d, h = inner_h);
        // USB cable, short side on the right (put the ESP32's USB end here)
        translate([outer_w / 2 - wall - 1, -usb_w / 2, floor_t + usb_z]) cube([wall + 2, usb_w, usb_h]);
        // small sound holes in the floor too, so the box is not muffled on a soft table
        for (i = [-2:2]) translate([-inner_w / 4 + i * 5, 0, -1]) cylinder(d = 2, h = floor_t + 2);
    }
}

module lid() {
    spk_x = -inner_w / 2 + speaker_d / 2 + 2.5;
    difference() {
        union() {
            rounded(outer_w, outer_d, lid_t, corner);
            // lip that fits inside the base, with notches around the posts
            difference() {
                translate([0, 0, lid_t]) rounded(inner_w - 2 * fit, inner_d - 2 * fit, lip_h, corner - wall);
                translate([0, 0, lid_t - 1]) rounded(inner_w - 2 * fit - 2.4, inner_d - 2 * fit - 2.4, lip_h + 2, corner - wall - 1.2);
                for (p = post_xy) translate([p[0], p[1], lid_t - 1]) cylinder(d = post_d + 1, h = lip_h + 2);
            }
            // two posts under the lid for the switch plate
            if (big_button) for (p = plate_posts) translate([p[0], p[1], lid_t]) cylinder(d = 6, h = z_post - lid_t);
        }
        if (big_button) for (p = plate_posts) translate([p[0], p[1], lid_t + 1]) cylinder(d = plate_screw - 0.4, h = z_plate);
        // speaker grille: holes inside the speaker circle
        n = floor(speaker_d / 2 / grille_pitch);
        for (i = [-n : n], j = [-n : n])
            if (norm([i, j]) * grille_pitch < speaker_d / 2 - 3)
                translate([spk_x + i * grille_pitch, j * grille_pitch, -1]) cylinder(d = grille_hole, h = lid_t + 2, $fn = 16);
        // button and light
        translate([btn_x, btn_y, -1]) cylinder(d = big_button ? cap_d + 2 * hole_gap : button_hole, h = lid_t + lip_h + 2);
        if (big_button) translate([btn_x, btn_y, -0.01])   // the top face prints on the bed: bevel its edge
            cylinder(d1 = cap_d + 2 * hole_gap + 2 * hole_chamfer, d2 = cap_d + 2 * hole_gap, h = hole_chamfer);
        translate([btn_x, led_y, -1]) cylinder(d = led_hole, h = lid_t + 2);
        // screws through the lid
        for (p = post_xy) translate([p[0], p[1], -1]) cylinder(d = screw_d + 0.6, h = lid_t + lip_h + 2);
        for (p = post_xy) translate([p[0], p[1], -0.01]) cylinder(d = head_d, h = 1.2);
        // name under the button, engraved on the top (the side on the print bed; mirrored so it reads right on the box)
        translate([btn_x - 5, 24, -0.01]) mirror([0, 1, 0]) linear_extrude(0.8)
            text(label, size = 5, halign = "center", valign = "center", font = "Liberation Sans:style=Bold");
    }
}

if (part == "base") base();
else if (part == "lid") lid();
else if (part == "cap") cap();
else if (part == "plate") plate();
else if (part == "both") {
    translate([-outer_w / 2 - 6, 0, 0]) base();
    translate([outer_w / 2 + 6, 0, 0]) lid();
    if (big_button) {
        translate([0, -outer_d / 2 - cap_d / 2 - 10, 0]) cap();
        translate([cap_d + 16, -outer_d / 2 - cap_d / 2 - 10, 0]) plate();
    }
}

// All four parts on one print bed (Creality Ender-3 V2: 220 x 220 mm), each the right way up for printing.
if (part == "all") {
    translate([-50, 40, 0]) base();
    translate([-50, -40, 0]) lid();
    translate([60, 40, 0]) cap();
    translate([60, -40, 0]) plate();
}

// Check how it fits: part = "assembly" shows the lid the right way up with the button and plate in place.
if (part == "assembly") {
    rotate([180, 0, 0]) {
        lid();
        translate([btn_x, btn_y, -cap_rise]) cap();
        translate([btn_x, btn_y, z_post + plate_t]) mirror([0, 0, 1]) plate();   // pocket side up, against the posts
    }
}
