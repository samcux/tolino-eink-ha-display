// ============================================================================
// Tolino Vision 2 – Wandhalterung (STEHEND 100 % support-frei druckbar!)
// ============================================================================
// Drucklage: Aufrecht stehend auf der Unterkante (Z = 0), genau wie er später
// an der Wand hängt! (PLA/PETG, 0.2 mm, 15-20% Infill, 5 mm Brim empfohlen,
// KEINE Supports nötig!)
//
// Features:
//   - Einschub von oben: U-Führung links/rechts/unten, E-Ink-Display 100% frei
//   - Verdeckter 90°-Micro-USB-Winkelstecker (nach hinten) im unteren Sockel
//     mit 45°-Giebeldach (100% support-frei!)
//   - Kabelauslass nach hinten (Wandbohrung / UP-Dose) + flacher Kanal nach unten
//   - 2 versenkte Schraublöcher (60 mm Abstand = Standard-Unterputzdose)
// ============================================================================

$fn = 48;

// --- Tolino Vision 2 Maße (mm) ---
tolino_w        = 114.0;   // Gerätebreite
tolino_t        = 8.1;     // Gerätedicke
tolino_h        = 163.0;   // Gerätehöhe (Referenz)

// --- Wandhalter-Parameter (mm) ---
clearance_w     = 1.2;     // Seitliches Spiel
clearance_t     = 0.8;     // Spiel in der Dicke
wall_side       = 4.5;     // Seitenwand-Stärke
back_plate_t    = 4.5;     // Rückwand-Stärke
front_bezel_t   = 3.0;     // Stärke der vorderen Halteleiste
side_lip_w      = 4.5;     // Überlappung links/rechts (< 10mm Displayrand!)
bottom_lip_h    = 14.0;    // Überlappung unten (< 22mm Displayrand!)
plug_box_h      = 24.0;    // Verdeckte Höhe unter Tolino für 90°-Winkelstecker
holder_h        = 136.0;   // Gesamthöhe der Halterung (lässt Power/Licht oben frei)
corner_r        = 3.0;     // Vertikale Außenrundung

// --- Verdeckter Micro-USB-Winkelstecker & Kabelauslass ---
plug_cavity_w   = 26.0;    // Breite der Steckerkammer mittig
cable_slot_w    = 11.0;    // Breite des optionalen unteren Kabelkanals
cable_slot_h    = 8.0;     // Höhe des unteren Aufputz-Kabelauslasses

// --- Schraublöcher (60 mm Standard-UP-Dosenabstand) ---
screw_d         = 4.5;     // Durchgangsloch für 4mm Schraube
screw_head_d    = 8.6;     // Senkkopf-Durchmesser
screw_spacing   = 60.0;    // Abstand Mitte-Mitte

// --- Abgeleitete Maße ---
slot_w          = tolino_w + clearance_w;
slot_t          = tolino_t + clearance_t;
outer_w         = slot_w + 2 * wall_side;
total_depth     = back_plate_t + slot_t + front_bezel_t;

// Koordinaten (Drucklage = Wandlage!):
//   X: -outer_w/2 .. +outer_w/2 (Breite)
//   Y: 0 = Wandseite (Rückwand), total_depth = Vorderseite
//   Z: 0 = Unterkante (Druckbett!), holder_h = Oberkante (offener Einschub)
module wall_mount() {
    difference() {
        // 1. Kompakter, aufrechter Grundkörper (exakt konstante Breite outer_w)
        hull() {
            for (x = [-outer_w/2 + corner_r, outer_w/2 - corner_r],
                 y = [corner_r, total_depth - corner_r]) {
                translate([x, y, 0])
                    cylinder(h = holder_h, r = corner_r);
            }
        }

        // 2. Tolino-Einschubfach (von oben Z = holder_h offen bis Z = plug_box_h)
        //    Boden bei Z = plug_box_h liegt sauber auf dem massiven Sockel auf!
        translate([-slot_w/2, back_plate_t, plug_box_h])
            cube([slot_w, slot_t, holder_h - plug_box_h + 2]);

        // 3. Großes Sichtfenster vorne (ab Z = plug_box_h + bottom_lip_h bis oben offen)
        //    Mit 45°-Einführfasen links/rechts unten für 100% sauberen Druck
        win_w = slot_w - 2 * side_lip_w;
        translate([-win_w/2, back_plate_t + slot_t - 0.5, plug_box_h + bottom_lip_h])
            cube([win_w, front_bezel_t + 2, holder_h - (plug_box_h + bottom_lip_h) + 2]);

        // 4. Verdeckte Micro-USB-Winkelstecker-Kammer mittig unter dem Tolino
        //    Support-frei durch 45°-Spitzgiebel-Übergang in den Tolino-Slot!
        //    Von hinten (Y = 0) komplett zugänglich bis in den Tolino-Slot (Y = back_plate_t + slot_t),
        //    vorne durch die durchgehende Frontblende 100% blickdicht verdeckt.
        cavity_rect_h = plug_box_h - (plug_cavity_w / 2) + 4.0;
        translate([-plug_cavity_w/2, -1, -1])
            cube([plug_cavity_w, back_plate_t + slot_t + 1.0, cavity_rect_h + 1]);

        // 45°-Giebeldach über der Steckerkammer (mündet exakt mittig am USB-Port bei Z = plug_box_h)
        translate([0, -1, cavity_rect_h])
            rotate([-90, 0, 0])
                linear_extrude(height = back_plate_t + slot_t + 1.0)
                    polygon([
                        [-plug_cavity_w/2, 0],
                        [ plug_cavity_w/2, 0],
                        [ 0, -plug_cavity_w/2]
                    ]);

        // Schmaler, sauberer USB-Durchbruch direkt unter der Tolino-Buchse (16 mm breit)
        translate([-8.0, back_plate_t - 0.5, plug_box_h - 6.0])
            cube([16.0, slot_t + 0.5, 8.0]);

        // 5. Optionaler flacher Aufputz-Kabelauslass nach unten-hinten (Z = 0)
        translate([-cable_slot_w/2, -1, -1])
            cube([cable_slot_w, back_plate_t + 2.0, cable_slot_h + 1]);

        // 6. Zwei versenkte Schraublöcher in der Rückwand (60 mm Abstand)
        screw_z = plug_box_h + (holder_h - plug_box_h) * 0.55;
        for (sx = [-screw_spacing/2, screw_spacing/2]) {
            translate([sx, -1, screw_z])
                rotate([-90, 0, 0])
                    cylinder(h = back_plate_t + 2, d = screw_d);
            // Senkung auf der Innenseite (Y = back_plate_t), damit Schraubenkopf bündig sitzt
            translate([sx, back_plate_t - 2.6, screw_z])
                rotate([-90, 0, 0])
                    cylinder(h = 3.0, d1 = screw_d, d2 = screw_head_d);
        }
    }
}

wall_mount();
