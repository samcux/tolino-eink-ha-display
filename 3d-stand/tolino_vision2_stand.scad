// ============================================================================
// Tolino Vision 2 – Tischständer (gerade Seiten, verdeckter 90°-Micro-USB)
// ============================================================================
// Support-frei druckbar auf Anycubic Kobra S1 (PLA/PETG, 0.2 mm, 15% Infill).
// Exakt parallele, gerade Außenkanten von unten bis oben.
// ============================================================================

$fn = 48;

// --- Tolino Vision 2 Maße (mm) ---
tolino_w        = 114.0;   // Gerätebreite
tolino_t        = 8.1;     // Gerätedicke
tolino_h        = 163.0;   // Gerätehöhe (Referenz)

// --- Spiel & Ständer-Parameter (mm / Grad) ---
clearance_w     = 1.2;     // Seitliches Spiel (gesamt)
clearance_t     = 0.8;     // Spiel in der Dicke
tilt_deg        = 18;      // Neigung nach hinten (15-20° optimal zum Ablesen)

wall            = 4.0;     // Seitenwand- & Frontblenden-Stärke
front_lip_h     = 12.0;    // Vorderkante über Tolino-Unterkante (< 22mm Displayrand!)
back_support_h  = 92.0;    // Höhe der Rückenstütze
base_h          = 24.0;    // Sockelhöhe unter Tolino-Unterkante (Platz für Winkelstecker)
base_depth      = 78.0;    // Standfuß-Tiefe für hohe Kippsicherheit
rear_h          = 18.0;    // Höhe der hinteren Sockelkante (geschlossener Kabeltunnel)
corner_r        = 4.0;     // Außenrundung am Sockel
top_r           = 8.0;     // Obere Eckenrundung der Rückenstütze

// --- Verdeckter Micro-USB-Winkelstecker & Kabelkanal ---
plug_cavity_w   = 28.0;    // Breite der Steckerkammer mittig unter dem USB-Port
plug_cavity_h   = 20.0;    // Höhe der Steckerkammer
cable_exit_w    = 11.0;    // Breite des hinteren Kabelauslasses
cable_exit_h    = 8.0;     // Rechteck-Höhe (+ 45°-Giebel = 13.5mm < 18mm!)

// --- Abgeleitete Maße ---
slot_w          = tolino_w + clearance_w;
slot_t          = tolino_t + clearance_t;
outer_w         = slot_w + 2 * wall;  // Konstante Gesamtbreite überall!

slot_origin_y   = 10.0;
slot_origin_z   = base_h;

module stand_body() {
    difference() {
        union() {
            // 1. Gerader, fließender Grundsockel mit exakt konstanter Breite outer_w
            hull() {
                // Vordere Unterkante
                translate([-outer_w/2 + corner_r, corner_r, 0])
                    cylinder(h = 1.0, r = corner_r);
                translate([ outer_w/2 - corner_r, corner_r, 0])
                    cylinder(h = 1.0, r = corner_r);

                // Vordere Oberkante der Frontblende (exakt geneigt, gleiche Breite outer_w)
                translate([0, slot_origin_y, slot_origin_z])
                    rotate([-tilt_deg, 0, 0]) {
                        translate([-outer_w/2 + corner_r, -wall + corner_r, front_lip_h - 1])
                            cylinder(h = 1.0, r = corner_r);
                        translate([ outer_w/2 - corner_r, -wall + corner_r, front_lip_h - 1])
                            cylinder(h = 1.0, r = corner_r);
                    }

                // Übergang zur Rückenstütze (gleiche Breite outer_w)
                translate([0, slot_origin_y, slot_origin_z])
                    rotate([-tilt_deg, 0, 0]) {
                        translate([-outer_w/2 + corner_r, slot_t + 6.5 - corner_r, front_lip_h + 10])
                            cylinder(h = 1.0, r = corner_r);
                        translate([ outer_w/2 - corner_r, slot_t + 6.5 - corner_r, front_lip_h + 10])
                            cylinder(h = 1.0, r = corner_r);
                    }

                // Hintere Standfuß-Kante (gleiche Breite outer_w)
                translate([-outer_w/2 + corner_r, base_depth - corner_r, 0])
                    cylinder(h = rear_h, r = corner_r);
                translate([ outer_w/2 - corner_r, base_depth - corner_r, 0])
                    cylinder(h = rear_h, r = corner_r);
            }

            // 2. Exakt gerade Rückenstütze (volle Breite outer_w von unten bis oben!)
            translate([0, slot_origin_y, slot_origin_z])
                rotate([-tilt_deg, 0, 0])
                    translate([0, slot_t, -6])
                        hull() {
                            // Unten exakt outer_w breit (kein Einzug mehr!)
                            translate([-outer_w/2, 0, 0])
                                cube([outer_w, 6.5, 20]);
                            // Oben exakt outer_w breit mit sauber gerundeten oberen Ecken
                            translate([-outer_w/2 + top_r, 0, back_support_h - top_r])
                                rotate([-90, 0, 0])
                                    cylinder(h = 6.5, r = top_r);
                            translate([ outer_w/2 - top_r, 0, back_support_h - top_r])
                                rotate([-90, 0, 0])
                                    cylinder(h = 6.5, r = top_r);
                        }
        }

        // 3. Exakter Tolino-Aufnahmeschlitz (geneigt um tilt_deg)
        translate([0, slot_origin_y, slot_origin_z])
            rotate([-tilt_deg, 0, 0])
                translate([-slot_w/2, 0, 0])
                    cube([slot_w, slot_t, tolino_h]);

        // 4. Verdeckte Micro-USB-Winkelstecker-Kammer direkt unter der mittigen Buchse
        translate([0, slot_origin_y, slot_origin_z])
            rotate([-tilt_deg, 0, 0])
                translate([-plug_cavity_w/2, -0.5, -plug_cavity_h - 4])
                    cube([plug_cavity_w, slot_t + 26.0, plug_cavity_h + 6.0]);

        // 5. Untere Einfädel-Kammer im Sockel
        translate([-plug_cavity_w/2, slot_origin_y + 1, -1])
            cube([plug_cavity_w, 28.0, base_h - 3]);

        // 6. Geschlossener hinterer Kabeltunnel mit 45°-Dachfase (100% support-frei)
        translate([-cable_exit_w/2, slot_origin_y + 10, -1])
            cube([cable_exit_w, base_depth, cable_exit_h + 1]);

        translate([0, slot_origin_y + 10, cable_exit_h])
            rotate([-90, 0, 0])
                linear_extrude(height = base_depth)
                    polygon([
                        [-cable_exit_w/2, 0],
                        [ cable_exit_w/2, 0],
                        [ 0, -cable_exit_w/2]
                    ]);

        // 7. Sauberer flacher Boden-Cut bei Z = 0
        translate([-outer_w, -50, -50])
            cube([2*outer_w, 200, 50]);
    }
}

stand_body();
