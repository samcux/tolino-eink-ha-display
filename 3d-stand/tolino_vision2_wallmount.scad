// ============================================================================
// Tolino Vision 2 – Wandhalterung (Einschub von oben, verdeckter 90°-Micro-USB)
// ============================================================================
// Support-frei druckbar flach auf der Rückwand (Z = 0) auf Anycubic Kobra S1.
//
// Features:
//   - Einschub von oben: U-Führung links/rechts/unten, E-Ink-Display 100% frei
//   - Verdeckter 90°-Micro-USB-Winkelstecker (nach hinten) im unteren Sockel
//   - Kabelauslass nach hinten (Wandbohrung / Unterputzdose) UND optionaler
//     flacher Kabelkanal an der Rückseite nach unten
//   - 2 versenkte Schraublöcher (60 mm Abstand = Standard-Unterputzdose)
// ============================================================================

$fn = 48;

// --- Tolino Vision 2 Maße (mm) ---
tolino_w        = 114.0;   // Gerätebreite
tolino_t        = 8.1;     // Gerätedicke
tolino_h        = 163.0;   // Gerätehöhe

// --- Wandhalter-Parameter (mm) ---
clearance_w     = 1.2;     // Seitliches Spiel
clearance_t     = 0.8;     // Spiel in der Dicke
wall_side       = 4.5;     // Seitenwand-Stärke
back_plate_t    = 4.5;     // Rückwand-Stärke
front_bezel_t   = 3.0;     // Stärke der vorderen Halteleiste
side_lip_w      = 4.5;     // Überlappung links/rechts (< 10mm Displayrand!)
bottom_lip_h    = 14.0;    // Überlappung unten (< 22mm Displayrand!)
plug_box_h      = 22.0;    // Verdeckte Höhe unter Tolino für 90°-Winkelstecker
holder_h        = 135.0;   // Gesamthöhe der Halterung (lässt Power/Licht oben frei)
corner_r        = 4.0;

// --- Verdeckter Micro-USB-Winkelstecker & Kabelauslass ---
plug_cavity_w   = 28.0;    // Breite der Steckerkammer mittig
cable_slot_w    = 11.0;    // Breite des Kabelkanals nach hinten / unten
cable_slot_d    = 5.0;     // Tiefe des hinteren Aufputz-Kabelkanals nach unten

// --- Schraublöcher (60 mm Standard-UP-Dosenabstand, horizontal oder vertikal) ---
screw_d         = 4.5;     // Durchgangsloch für 4mm Holz-/Universalschraube
screw_head_d    = 8.6;     // Senkkopf-Durchmesser
screw_spacing   = 60.0;    // Abstand Mitte-Mitte

// --- Abgeleitete Maße ---
slot_w          = tolino_w + clearance_w;
slot_t          = tolino_t + clearance_t;
outer_w         = slot_w + 2 * wall_side;
total_depth     = back_plate_t + slot_t + front_bezel_t;

// Drucklage: Rückwand liegt flach auf Z = 0, Halter wächst in +Z (total_depth),
// Y = 0 ist Unterkante, Y = holder_h ist Oberkante.
module wall_mount() {
    difference() {
        // 1. Kompakter, gerader Grundkörper (exakt konstante Breite outer_w)
        hull() {
            for (x = [-outer_w/2 + corner_r, outer_w/2 - corner_r],
                 y = [corner_r, holder_h - corner_r]) {
                translate([x, y, 0])
                    cylinder(h = total_depth, r = corner_r);
            }
        }

        // 2. Tolino-Einschubfach (von oben Y = holder_h offen bis Y = plug_box_h)
        translate([-slot_w/2, plug_box_h, back_plate_t])
            cube([slot_w, holder_h - plug_box_h + 2, slot_t]);

        // 3. Großes Sichtfenster vorne (lässt das gesamte Display & Home-Bereich frei!)
        win_w = slot_w - 2 * side_lip_w;
        translate([-win_w/2, plug_box_h + bottom_lip_h, back_plate_t + slot_t - 0.5])
            cube([win_w, holder_h - (plug_box_h + bottom_lip_h) + 2, front_bezel_t + 2]);

        // 4. Verdeckte Micro-USB-Winkelstecker-Kammer mittig unter dem Tolino
        //    (von hinten Z = 0 offen bis in den Tolino-Slot, vorne durch Blende verdeckt!)
        translate([-plug_cavity_w/2, 4.0, -1])
            cube([plug_cavity_w, plug_box_h - 4.0 + 1.0, back_plate_t + slot_t + 1.0]);

        // 5. Optionaler flacher Kabelauslass nach unten (falls Aufputz-Verlegung statt Wandloch)
        translate([-cable_slot_w/2, -1, -1])
            cube([cable_slot_w, 8.0, cable_slot_d + 1]);

        // 6. Zwei versenkte Schraublöcher in der Rückwand (60 mm Abstand, mittig in Y)
        screw_y = plug_box_h + (holder_h - plug_box_h) * 0.55;
        for (sx = [-screw_spacing/2, screw_spacing/2]) {
            translate([sx, screw_y, -1])
                cylinder(h = back_plate_t + 2, d = screw_d);
            // Senkung auf der Innenseite (Z = back_plate_t), damit Schraubenkopf bündig sitzt
            translate([sx, screw_y, back_plate_t - 2.6])
                cylinder(h = 3.0, d1 = screw_d, d2 = screw_head_d);
        }
    }
}

wall_mount();
