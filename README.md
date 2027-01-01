# Tolino Vision 2 – E-Ink Home Assistant Display

Turn an old **Tolino Vision 2** (Android 4.4.2, 6" E-Ink Carta `758×1024`, ~$15–25 second-hand) into a silent, crisp, **0.7 W** always-on Home Assistant dashboard with:

- **Split-screen architecture:** Native Android header (`88 px`) renders the date, a vector battery icon (with charge bolt), and a **live 1-minute clock** locally via `ACTION_TIME_TICK` (zero server traffic, no full-screen flash).
- **6 rotating E-Ink views (5-minute steps, 30-minute cycle, tap to switch + manual tap counter in HA):**
  1. **Weather & 48h Trend** (`:00 / :30`) – Outdoor sensor + trend arrow, wind compass, pressure, sunrise/sunset, `-24h history | NOW | +24h forecast` chart, 3-day forecast, and 6-room indoor climate.
  2. **House Climate & Mold Risk** (`:05 / :35`) – Dew-point gap, indoor vs. outdoor absolute humidity (`Δ Abs.`), ventilation hints, an objective **living-room 3-day average** (excluding cold spots), and a **smart Home Assistant AI summary** (`ai_task`) with AI timestamp & optional `input_text` history (0 tokens when everything is normal, cold spots omitted unless flagged).
  3. **Electricity & Energy** (`:10 / :40`) – Live total power, base-load share, 24h peak, monthly cost projection vs. installment, visual `L1/L2/L3` phase current bars (`A` + `%`), 24h Watt curve, and 7-day `kWh` bars.
  4. **Heating & Gas** (`:15 / :45`) – Boiler/burner live status via [BSB-LAN](https://github.com/fredlcore/BSB-LAN), KPI cards (gas today `m³`/`kWh`/`€`, burner starts & avg runtime, flow/return temp with decimals, DHW & pressure), stacked 24h boiler/return & modulation charts, paired 7-day gas + outdoor-temp bars, and a daily 72h AI evaluation with self-tagged HA `input_text` history.
  5. **Network & Guest Wi-Fi** (`:20 / :50`) – Scannable **Guest Wi-Fi QR code**, live non-IoT Wi-Fi client list (AP, channel, signal) from OpenWrt, and 24h [OpenObserve](https://github.com/openobserve/openobserve) AI analysis (802.11r FT vs. full roaming count, AP/channel transitions, auth failures, guest logins, DFS radar events) with 72h HA `input_text` history.
  6. **14-Day Calendar & Waste Pickups** (`:25 / :55`) – Large ISO week number, rolling 14-day (2-week) preview with Monday `KW`/`W` badges, holidays, and optional Home Assistant [`waste_collection_schedule`](https://github.com/mampfes/hacs_waste_collection_schedule) pickup badges (0 AI tokens).
- **Hardware Battery Protection (~0.7 W USB Power-Path Bypass):** A tiny root daemon toggles the Ricoh RC5T619 PMIC (`/sys/bus/i2c/devices/2-0032/chgctl1`) between `0x20` (stop charging at `≥ 50%`) and `0x23` (resume at `≤ 40%`). When set to `0x20`, the PMIC powers the device directly from USB while keeping the Li-Po battery safely parked at ~50% with zero discharge cycles!
- **Persistent Root, Wireless ADB (`:5555`) & Self-Healing ADB Watchdog:** Patches your stock `boot.img` so root Wireless ADB survives every reboot, and `boot-patch/install-recovery.sh` automatically restarts `adbd` if a stale/half-open single-client TCP socket ever hangs port `5555`.
- **3D-Printable Stand (`3d-stand/`):** Support-free parametric OpenSCAD & STL stand with a hidden 90° rear-exit Micro-USB plug cavity.

## Preview (All 6 Full-Screen Views incl. Native Header)

| Weather & 48h Trend | House Climate & Mold Risk | Electricity & Phase Load |
| :---: | :---: | :---: |
| ![Weather View](docs/images/weather.png) | ![Climate View](docs/images/climate.png) | ![Energy View](docs/images/energy.png) |

| Heating & Gas (72h AI) | Network & Guest Wi-Fi QR | 14-Day Calendar & Waste |
| :---: | :---: | :---: |
| ![Heating View](docs/images/heating.png) | ![Network View](docs/images/network.png) | ![Calendar View](docs/images/calendar.png) |

### 3D-Printable Mounts (Hidden 90° Micro-USB Plug)

| Table Stand (Front) | Table Stand (Rear Tunnel) | Wall Mount (Front) | Wall Mount (Rear Plug Cavity) |
| :---: | :---: | :---: | :---: |
| ![Stand Front](3d-stand/preview_front.png) | ![Stand Back](3d-stand/preview_back.png) | ![Wall Mount Front](3d-stand/wallmount_front.png) | ![Wall Mount Back](3d-stand/wallmount_back.png) |

---

## Repository Layout

```text
├── config.example.yaml          # Central config (HA entities, rooms, language DE/EN, AI task)
├── .env.example                 # Home Assistant URL & Long-Lived Access Token
├── requirements.txt             # Pillow + PyYAML
├── renderers/
│   ├── common.py                # Shared HA API, config & font helpers
│   ├── weather.py               # 758×936 weather + 48h trend + wind compass + 3d/indoor
│   ├── climate.py               # 758×936 9-spot mold risk + dew-point + HA AI summary
│   └── calendar_view.py         # 758×936 weekly ISO calendar + daily HA AI quote
├── android-app/                 # Native Android 4.4.2 Kiosk Home Launcher (~21 KB APK)
│   ├── AndroidManifest.xml
│   ├── build.sh                 # Zero-Gradle build script (javac + dx + aapt + apksigner)
│   └── src/com/tolino/einkdisplay/
├── boot-patch/                  # Stock boot.img patcher (Root ADB + Wireless ADB + 40-50% Bypass + Watchdog)
│   ├── charge_limit.sh
│   ├── install-recovery.sh      # Optional persistent /system/etc/install-recovery.sh ADB watchdog
│   └── patch_boot.sh
├── ha/
│   ├── webhook_automation.yaml  # Receives Tolino battery/PMIC telemetry -> MQTT
│   └── dashboard_preview.yaml   # 3-column clickable preview card for HA Sections dashboards
├── systemd/                     # Example 15-min weather/climate & daily calendar timers
└── 3d-stand/                    # Parametric OpenSCAD + ready-to-print STL for Tolino Vision 2
```

---

## Quick Start

### 1. Configure & Run the Renderers
```bash
cp .env.example .env && chmod 600 .env
cp config.example.yaml config.yaml
pip install -r requirements.txt
```
Edit `.env` (`HA_URL`, `HA_TOKEN`) and `config.yaml` (your sensor entity IDs, room names, `language: "en"` or `"de"`, and optional `ai.task_entity`).

Test rendering locally:
```bash
python3 renderers/weather.py -o /path/to/ha/www/tolino_weather.png
python3 renderers/climate.py -o /path/to/ha/www/tolino_climate.png
python3 renderers/calendar_view.py -o /path/to/ha/www/tolino_calendar.png
```
Expose those three PNGs via Home Assistant's `/config/www/` directory (`/local/tolino_*.png`) and schedule them using the timers in `systemd/` (weather at `:00/:15/:30/:45`, climate at `:05/:20/:35/:50`, calendar daily at `00:05`).

### 2. Build & Install the Android 4.4 Kiosk Launcher
Requires `openjdk-11-jdk-headless`, `aapt`, `apksigner`, `dx`, and `android-23/android.jar` (standard Debian/Ubuntu `android-sdk` packages):
```bash
cd android-app
HA_BASE_URL="http://homeassistant.local:8123" ./build.sh
adb install -r TolinoDisplay.apk
```
Configure the Tolino for always-on kiosk mode:
```bash
adb shell settings put global stay_on_while_plugged_in 7
adb shell settings put global wifi_sleep_policy 2
adb shell settings put system screen_off_timeout -1
adb shell settings put system screen_brightness 0
adb shell settings put global policy_control immersive.full=com.tolino.einkdisplay
```
Optionally disable the stock Tolino reader (`pm disable de.telekom.epub` with root) so `TolinoDisplay` becomes the sole Android Home launcher.

### 3. (Optional) Root, Persistent Wireless ADB & 40–50% Hardware Charge Limit
1. Enter Fastboot on the Tolino Vision 2: power off, hold **Light + Power**. *(Use a USB 2.0 hub if your PC's USB 3.x xHCI controller fails to enumerate the i.MX6SL.)*
2. Temporarily boot TWRP for `ntx_6sl` (e.g. [`Ryogo-X/tolino_ntx_6sl_twrp`](https://github.com/Ryogo-X/tolino_ntx_6sl_twrp)) and back up your stock boot partition:
   ```bash
   fastboot boot twrp.img
   adb shell dd if=/dev/block/mmcblk0p1 of=/tmp/boot_stock.img bs=4096
   adb pull /tmp/boot_stock.img
   ```
3. Patch your own `boot_stock.img` and flash it:
   ```bash
   cd boot-patch
   ./patch_boot.sh /path/to/boot_stock.img /path/to/twrp.img boot_patched.img
   fastboot flash boot boot_patched.img
   fastboot reboot
   ```
After reboot, the Tolino exposes root ADB on `<tolino-ip>:5555` and keeps the battery safely parked at 40–50% via the Ricoh RC5T619 power-path bypass (~0.7 W wall draw).

### 4. Home Assistant Integration
- Import `ha/webhook_automation.yaml` to receive live battery %, charging state, and PMIC register status (`chgctl1`) from the Tolino without storing any HA token on the e-reader.
- Paste `ha/dashboard_preview.yaml` into a Home Assistant Sections dashboard to preview all 3 E-Ink views side-by-side (clickable to 100% resolution).

### 5. 3D-Print the Stand or Wall Mount
- **Table Stand (`3d-stand/tolino_vision2_stand.stl`):** Slice flat on the base (`Z = 0`), **no supports required**, `0.2 mm` layer height, 15–20% infill (PLA/PETG).
- **Wall Mount (`3d-stand/tolino_vision2_wallmount.stl`):** Slide-in from top, hidden 90° Micro-USB plug cavity with rear exit + optional bottom cable channel, two countersunk screw holes (`60 mm` standard junction-box spacing). Slice upright standing on the bottom edge (`Z = 0`, 5 mm brim recommended), **no supports required**.

---

## Related Projects
- **[`samcux/BSB-LAN`](https://github.com/samcux/BSB-LAN)** ([`README_METERS.md`](https://github.com/samcux/BSB-LAN/blob/master/README_METERS.md)) — ESP32 BSB-LAN fork providing the heating, SML electricity (KAIFA), gas, and water meter data via native Home Assistant MQTT Auto-Discovery (plus 3D-printed sensor mounts).

---

## License
MIT – see [LICENSE](LICENSE).
