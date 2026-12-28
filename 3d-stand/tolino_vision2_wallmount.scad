// ============================================================================
// Tolino Vision 2 – Kompakte Wandhalterung (1-teilig, stehend, 0% Supports)
// ============================================================================
// Drucklage: Aufrecht stehend auf Z = 0 (nur 78 mm hoch -> kaum Hebel!).
// Zwei integrierte, abbrechbare Stabilisierungs-Finnen (links/rechts am Fuß)
// verhindern Wackeln/Ablösen auf schnellen CoreXY-Druckern (z. B. Kobra S1)
// und lassen sich nach dem Druck sauber abbrechen.
// ============================================================================

$fn = 48;

// --- Tolino Vision 2 Maße (mm) ---
tolino_w        = 114.0;   // Gerätebreite
tolino_t        = 8.1;     // Gerätedicke

// --- Wandhalter-Parameter (mm) ---
clearance_w     = 1.2;     // Seitliches Spiel
clearance_t     = 0.8;     // Spiel in der Dicke
wall_side       = 4.5;     // Seitenwand-Stärke
back_plate_t    = 4.5;     // Rückwand-Stärke
front_bezel_t   = 3.0;     // Stärke der vorderen Halteleiste
side_lip_w      = 4.5;     // Überlappung links/rechts (< 10mm Displayrand!)
bottom_lip_h    = 14.0;    // Überlappung unten (< 22mm Displayrand!)
plug_box_h      = 24.0;    // Verdeckte Höhe unter Tolino für 90°-Winkelstecker
holder_h        = 78.0;    // Kompakte Gesamthöhe (niedriger Schwerpunkt, vibrationsarm!)
corner_r        = 3.0;     // Vertikale Außenrundung

// --- Verdeckter Micro-USB-Winkelstecker & Kabelauslass ---
plug_cavity_w   = 26.0;    // Breite der Steckerkammer mittig
cable_slot_w    = 11.0;    // Breite des optionalen unteren Kabelkanals
cable_slot_h    = 8.0;     // Höhe des unteren Aufputz-Kabelauslasses

// --- Schraublöcher (60 mm Standard-UP-Dosenabstand) ---
screw_d         = 4.5;     // Durchgangsloch für 4mm Schraube
screw_head_d    = 8.6;     // Senkkopf-Durchmesser
screw_spacing   = 60.0;    // Abstand Mitte-Mitte

// --- Abbrechbare Druck-Stabilisatoren (auf true lassen zum Drucken) ---
add_breakaway_fins = true;
fin_t              = 1.2;  // Stärke der Finne
fin_span_y         = 20.0; // Ausladung nach vorne & hinten (Gesamtstandfläche ~56 mm!)
fin_h              = 36.0; // Höhe des Stützdreiecks
fin_gap            = 0.35; // Sollbruch-Abstand zum Hauptkörper (nur an 2 Stegen verbunden)

// --- Abgeleitete Maße ---
slot_w          = tolino_w + clearance_w;
slot_t          = tolino_t + clearance_t;
outer_w         = slot_w + 2 * wall_side;
total_depth     = back_plate_t + slot_t + front_bezel_t;

module wall_mount_core() {
    difference() {
        // 1. Kompakter, aufrechter Grundkörper (konstante Breite outer_w)
        hull() {
            for (x = [-outer_w/2 + corner_r, outer_w/2 - corner_r],
                 y = [corner_r, total_depth - corner_r]) {
                translate([x, y, 0])
                    cylinder(h = holder_h, r = corner_r);
            }
        }

        // 2. Tolino-Einschubfach (von oben offen bis Z = plug_box_h)
        translate([-slot_w/2, back_plate_t, plug_box_h])
            cube([slot_w, slot_t, holder_h - plug_box_h + 2]);

        // 3. Großes Sichtfenster vorne
        win_w = slot_w - 2 * side_lip_w;
        translate([-win_w/2, back_plate_t + slot_t - 0.5, plug_box_h + bottom_lip_h])
            cube([win_w, front_bezel_t + 2, holder_h - (plug_box_h + bottom_lip_h) + 2]);

        // 4. Verdeckte Micro-USB-Winkelstecker-Kammer mit 45°-Spitzgiebeldach (0% Support)
        cavity_rect_h = plug_box_h - (plug_cavity_w / 2) + 4.0;
        translate([-plug_cavity_w/2, -1, -1])
            cube([plug_cavity_w, back_plate_t + slot_t + 1.0, cavity_rect_h + 1]);

        translate([0, -1, cavity_rect_h])
            rotate([-90, 0, 0])
                linear_extrude(height = back_plate_t + slot_t + 1.0)
                    polygon([
                        [-plug_cavity_w/2, 0],
                        [ plug_cavity_w/2, 0],
                        [ 0, -plug_cavity_w/2]
                    ]);

        // USB-Durchbruch direkt unter der Tolino-Buchse
        translate([-8.0, back_plate_t - 0.5, plug_box_h - 6.0])
            cube([16.0, slot_t + 0.5, 8.0]);

        // 5. Optionaler flacher Aufputz-Kabelauslass nach unten-hinten
        translate([-cable_slot_w/2, -1, -1])
            cube([cable_slot_w, back_plate_t + 2.0, cable_slot_h + 1]);

        // 6. Zwei versenkte Schraublöcher in der Rückwand (60 mm Abstand)
        screw_z = plug_box_h + (holder_h - plug_box_h) * 0.55;
        for (sx = [-screw_spacing/2, screw_spacing/2]) {
            translate([sx, -1, screw_z])
                rotate([-90, 0, 0])
                    cylinder(h = back_plate_t + 2, d = screw_d);
            translate([sx, back_plate_t - 2.6, screw_z])
                rotate([-90, 0, 0])
                    cylinder(h = 3.0, d1 = screw_d, d2 = screw_head_d);
        }
    }
}

module breakaway_fins() {
    // Zwei dünne Stütz-Finnen links & rechts für maximale Betthaftung gegen Vibrationen.
    // Mit 0.35mm Spalt + 2 kleinen Abriss-Stegen (0.6mm) -> nach dem Druck einfach abknipsen!
    for (sx = [-1, 1]) {
        fx = sx * (outer_w/2 + fin_gap + fin_t/2);
        // Dreieckige Finne nach vorne & hinten
        translate([fx - fin_t/2, 0, 0])
            rotate([90, 0, 90])
                linear_extrude(height = fin_t)
                    polygon([
                        [-fin_span_y, 0],
                        [total_depth + fin_span_y, 0],
                        [total_depth, fin_h],
                        [0, fin_h]
                    ]);

        // Zwei winzige Sollbruch-Verbindungsstege zum Hauptkörper
        for (bz = [2.0, fin_h - 4.0]) {
            translate([sx * (outer_w/2) - (sx < 0 ? fin_gap + 0.8 : 0.4), total_depth/2 - 3.0, bz])
                cube([fin_gap + 1.2, 6.0, 2.0]);
        }
    }
}

wall_mount_core();
if (add_breakaway_fins) {
    breakaway_fins();
}
