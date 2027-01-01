#!/usr/bin/env python3
"""E-Ink house climate, mold-risk & smart AI summary renderer driven by config.yaml."""

from __future__ import annotations

import argparse
import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageFont

from common import (
    REPO_ROOT,
    fmt_num,
    font_path,
    ha_request,
    load_config,
    load_env,
    wrap_text,
)

AI_CACHE_PATH = REPO_ROOT / "output" / "climate_ai_cache.json"

STRINGS = {
    "de": {
        "title": "HAUSKLIMA & SCHIMMEL", "outdoor": "Außen", "abs": "Abs.", "rain": "Regen",
        "spot": "MESSPUNKT", "temp": "TEMP", "rh": "rF", "dp": "TP-ABST.", "dabs": "Δ ABS.", "status": "STATUS",
        "danger": "GEFAHR", "warn": "WARNUNG", "check": "PRÜFEN", "all_ok": "ALLES OK", "ok": "OK",
        "air_now": "Stoßlüften", "heat": "Heizen", "air": "Lüften",
        "ai_title": "KI-AUSWERTUNG · {d}-TAGE-VERGLEICH",
        "no_ai_title": "WOHNRÄUME · {d}-TAGE-VERGLEICH",
        "living_avg": "Wohnräume Ø",
        "all_normal": "Alle Wohnräume liegen im normalen {d}-Tage-Bereich – kein Lüftungsbedarf.",
        "updated": "Stand: {ts}",
    },
    "en": {
        "title": "HOUSE CLIMATE & MOLD RISK", "outdoor": "Outdoor", "abs": "Abs.", "rain": "Rain",
        "spot": "SENSOR", "temp": "TEMP", "rh": "RH", "dp": "DP-GAP", "dabs": "Δ ABS.", "status": "STATUS",
        "danger": "DANGER", "warn": "WARNING", "check": "CHECK", "all_ok": "ALL OK", "ok": "OK",
        "air_now": "Air Now", "heat": "Heat", "air": "Air",
        "ai_title": "AI SUMMARY · {d}-DAY COMPARISON",
        "no_ai_title": "LIVING ROOMS · {d}-DAY COMPARISON",
        "living_avg": "Living Rooms Ø",
        "all_normal": "All living rooms are within the normal {d}-day range – no ventilation needed.",
        "updated": "Updated: {ts}",
    },
}


def abs_humidity(t_c: float, rh_pct: float) -> float:
    return (6.112 * math.exp((17.67 * t_c) / (t_c + 243.5)) * rh_pct * 2.1674) / (273.15 + t_c)


def dew_point(t_c: float, rh_pct: float) -> float:
    alpha = ((17.625 * t_c) / (243.04 + t_c)) + math.log(max(rh_pct, 0.1) / 100.0)
    return (243.04 * alpha) / (17.625 - alpha)


def fetch_climate_data(cfg: dict[str, Any], env: dict[str, str]) -> dict[str, Any]:
    ha_url, token = env["HA_URL"], env["HA_TOKEN"]
    wcfg = cfg.get("weather", {})
    ccfg = cfg.get("climate", {})
    lang = cfg.get("display", {}).get("language", "de")
    t_str = STRINGS.get(lang, STRINGS["en"])
    tz = ZoneInfo(cfg.get("display", {}).get("timezone", "Europe/Berlin"))
    baseline_days = int(ccfg.get("baseline_days", 3))

    state_map = {s["entity_id"]: s for s in ha_request(ha_url, token, "/api/states")}

    def fval(eid: str | None) -> float | None:
        st = state_map.get(eid) if eid else None
        if not st:
            return None
        try:
            return float(st["state"])
        except (ValueError, TypeError):
            return None

    t_out = fval(wcfg.get("outdoor_temp")) or 10.0
    h_out = fval(wcfg.get("outdoor_humidity")) or 80.0
    a_out = abs_humidity(t_out, h_out)
    weather_st = (state_map.get(wcfg.get("entity", "weather.forecast_home")) or {}).get("state", "")
    is_rain = weather_st in ("rainy", "pouring", "lightning-rainy", "snowy-rainy")

    spots = ccfg.get("spots", [])[:9]
    eids = [eid for sp in spots for eid in (sp.get("temp"), sp.get("humidity")) if eid]
    avg_map: dict[str, float] = {}
    if eids:
        start_utc = (datetime.now(timezone.utc) - timedelta(days=baseline_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
        try:
            hist = ha_request(
                ha_url,
                token,
                f"/api/history/period/{start_utc}?filter_entity_id={','.join(eids)}&minimal_response=1&no_attributes=1",
            )
            for series in hist:
                if not series or not series[0].get("entity_id"):
                    continue
                eid = series[0]["entity_id"]
                vals = []
                for item in series:
                    try:
                        vals.append(float(item["state"]))
                    except (ValueError, TypeError, KeyError):
                        continue
                if vals:
                    avg_map[eid] = sum(vals) / len(vals)
        except Exception:
            pass

    rows = []
    worst = 0
    for sp in spots:
        te, he = sp.get("temp"), sp.get("humidity")
        t, h = fval(te), fval(he)
        if t is None or h is None:
            rows.append({"name": sp["name"], "is_cold": bool(sp.get("cold_spot")), "valid": False})
            continue

        dp = dew_point(t, h)
        diff_dp = round(t - dp, 1)
        da = round(abs_humidity(t, h) - a_out, 1)

        if h >= 80 or diff_dp <= 1.5:
            lvl, risk = 3, t_str["danger"]
        elif h >= 75 or diff_dp <= 2.5:
            lvl, risk = 2, t_str["warn"]
        elif h >= 68:
            lvl, risk = 1, t_str["check"]
        else:
            lvl, risk = 0, t_str["ok"]

        if h >= 75 or diff_dp <= 2.5:
            tip = t_str["air_now"] if da >= 0.5 else t_str["heat"]
        elif h >= 68 and da >= 1.0:
            tip = t_str["air"]
        else:
            tip = t_str["ok"]

        worst = max(worst, lvl)
        t_avg = avg_map.get(te) if te else None
        h_avg = avg_map.get(he) if he else None
        rows.append({
            "name": sp["name"], "is_cold": bool(sp.get("cold_spot")), "valid": True,
            "temp": t, "hum": h, "diff_dp": diff_dp, "da": da,
            "level": lvl, "risk": risk, "tip": tip,
            "t_avg": t_avg, "h_avg": h_avg,
            "dt_base": round(t - t_avg, 1) if t_avg is not None else None,
            "dh_base": round(h - h_avg, 1) if h_avg is not None else None,
        })

    # Objective living-room averages (strictly excluding cold spots)
    living = [r for r in rows if r.get("valid") and not r["is_cold"]]
    living_t_now = (sum(r["temp"] for r in living) / len(living)) if living else None
    living_h_now = (sum(r["hum"] for r in living) / len(living)) if living else None
    t_base_vals = [r["t_avg"] for r in living if r.get("t_avg") is not None]
    h_base_vals = [r["h_avg"] for r in living if r.get("h_avg") is not None]
    living_t_base = (sum(t_base_vals) / len(t_base_vals)) if t_base_vals else None
    living_h_base = (sum(h_base_vals) / len(h_base_vals)) if h_base_vals else None
    living_dt = round(living_t_now - living_t_base, 1) if (living_t_now is not None and living_t_base is not None) else None
    living_dh = round(living_h_now - living_h_base, 1) if (living_h_now is not None and living_h_base is not None) else None

    return {
        "now": datetime.now(tz), "baseline_days": baseline_days,
        "t_out": t_out, "h_out": h_out, "a_out": a_out,
        "is_rain": is_rain, "worst_level": worst, "rows": rows,
        "living_t_now": living_t_now, "living_h_now": living_h_now,
        "living_dt": living_dt, "living_dh": living_dh,
    }


def fetch_ai_summary(data: dict[str, Any], cfg: dict[str, Any], env: dict[str, str], force_new: bool = False) -> tuple[str, bool, float | None]:
    """Return (summary_text, used_ai, ai_timestamp).

    Skips calling HA ai_task completely when all cold spots & living rooms are OK
    and living-room temperature/humidity are within normal baseline bounds.
    """
    ai_cfg = cfg.get("ai", {})
    ccfg = cfg.get("climate", {})
    task_eid = ai_cfg.get("task_entity", "")
    hist_eid = ai_cfg.get("climate_history_entity", "")
    ttl = int(ai_cfg.get("climate_cache_seconds", 3600))
    lang = cfg.get("display", {}).get("language", "de")
    t_str = STRINGS.get(lang, STRINGS["en"])
    days = data["baseline_days"]

    temp_shift_avg_k = float(ccfg.get("temp_shift_avg_k", 0.6))
    temp_shift_room_k = float(ccfg.get("temp_shift_room_k", 1.0))
    hum_shift_room_pct = float(ccfg.get("hum_shift_room_pct", 6.0))

    valid_rows = [r for r in data["rows"] if r.get("valid")]
    cold_alerts = [r for r in valid_rows if r["is_cold"] and (r["level"] >= 1 or r["tip"] != t_str["ok"])]
    living_rows = [r for r in valid_rows if not r["is_cold"]]
    living_alerts = [r for r in living_rows if r["level"] >= 1 or r["tip"] != t_str["ok"]]

    has_alert = bool(cold_alerts or living_alerts)
    avg_dt = data.get("living_dt")
    has_avg_shift = avg_dt is not None and abs(avg_dt) >= temp_shift_avg_k
    shifted_rooms = [
        r for r in living_rows
        if (r["dt_base"] is not None and abs(r["dt_base"]) >= temp_shift_room_k)
        or (r["dh_base"] is not None and abs(r["dh_base"]) >= hum_shift_room_pct)
    ]
    has_temp_shift = has_avg_shift or bool(shifted_rooms)

    if not has_alert and not has_temp_shift:
        return (t_str["all_normal"].format(d=days), False, None)

    shift_bucket = round(avg_dt * 2) / 2 if avg_dt is not None else 0.0
    sig = (
        "|".join(f"{r['name']}:{r.get('risk')}:{r.get('tip')}" for r in data["rows"])
        + f"|avg:{shift_bucket:+.1f}|sh:{','.join(r['name'] for r in shifted_rooms)}"
    )
    now_ts = data["now"].timestamp()

    if not force_new and AI_CACHE_PATH.exists():
        try:
            cached = json.loads(AI_CACHE_PATH.read_text(encoding="utf-8"))
            if cached.get("sig") == sig and (now_ts - float(cached.get("ts", 0))) < ttl and cached.get("summary"):
                return (str(cached["summary"]), True, float(cached.get("ts") or now_ts))
        except Exception:
            pass

    summary = ""
    if task_eid:
        lines = [f"Outdoor: {data['t_out']:.1f}°C, {data['h_out']:.0f}%, Abs {data['a_out']:.1f} g/m³"]
        if data.get("living_t_now") is not None:
            lines.append(
                f"Living rooms avg (excluding cold spots): {data['living_t_now']:.1f}°C "
                f"(dT vs {days}d avg: {data['living_dt']:+.1f}K), "
                f"{data['living_h_now']:.0f}% RH (dRH: {data['living_dh']:+.0f}%)"
            )
        lines.append(f"Living rooms (current vs {days}d avg):")
        for r in living_rows:
            d = []
            if r["dt_base"] is not None:
                d.append(f"dT={r['dt_base']:+.1f}K")
            if r["dh_base"] is not None:
                d.append(f"dRH={r['dh_base']:+.0f}%")
            lines.append(f"- {r['name']}: {r['temp']:.1f}°C, {r['hum']:.0f}%, dAbs={r['da']:+.1f}, Risk={r['risk']}, Tip={r['tip']} {' '.join(d)}")

        if cold_alerts:
            lines.append("FLAGGED cold spots (only these currently have a risk):")
            for r in cold_alerts:
                lines.append(f"- {r['name']}: {r['temp']:.1f}°C, {r['hum']:.0f}%, DP-gap {r['diff_dp']:.1f}K, dAbs={r['da']:+.1f}, Risk={r['risk']}, Tip={r['tip']}")

        if lang == "de":
            cold_rule = (
                "- Erwähne die auffälligen kalten Punkte konkret mit Maßnahme (Stoßlüften/Heizen).\n"
                if cold_alerts
                else "- Alle kalten Punkte/Außenwände sind unauffällig: erwähne KEINE Laibungen oder Außenwände!\n"
            )
            prompt = (
                "Du bist ein sachlicher, lockerer Hausklima-Assistent für ein E-Ink-Display im Wohnbereich. "
                "Sprich die Bewohner IMMER locker per Du oder Ihr an (niemals Sie, keine Personennamen!). "
                "Nenne immer die exakten Raumnamen aus der Liste. "
                f"Fasse die Lage in GENAU 1 bis 2 sehr kurzen, klaren deutschen Sätzen (max. 165 Zeichen, keine Emojis, kein Markdown) zusammen:\n"
                f"{cold_rule}"
                f"- Ordne die aktuelle Wohntemperatur objektiv gegen den {days}-Tage-Schnitt ein.\n"
                "- Kein Fülltext, keine Floskeln.\n\n" + "\n".join(lines)
            )
        else:
            cold_rule = (
                "- State the flagged cold spots and recommended action (air out / heat).\n"
                if cold_alerts
                else "- All cold spots / outer walls are fine: do NOT mention window reveals or outer walls!\n"
            )
            prompt = (
                "You are a concise home-climate assistant for an E-Ink wall display. "
                "Always use exact room names from the list, no personal names, no emojis, no markdown. "
                f"Summarize the situation in EXACTLY 1 to 2 short English sentences (max 165 chars):\n"
                f"{cold_rule}"
                f"- Objectively compare living-room temperatures against the {days}-day average.\n\n" + "\n".join(lines)
            )

        try:
            res = ha_request(env["HA_URL"], env["HA_TOKEN"], "/api/services/ai_task/generate_data?return_response=true", {
                "entity_id": task_eid, "task_name": "tolino_climate_summary", "instructions": prompt,
            })
            summary = str(res.get("service_response", {}).get("data", "")).replace("**", "").replace("*", "").strip('"„“ \n')
        except Exception:
            summary = ""

    if not summary:
        bad = [r["name"] for r in (cold_alerts + living_alerts)]
        if lang == "de":
            summary = f"Erhöhte Feuchte an {', '.join(bad[:2])} – bitte kurz stoßlüften." if bad else f"Wohnräume im Schnitt {avg_dt:+.1f} K zum {days}-Tage-Schnitt."
        else:
            summary = f"Elevated humidity at {', '.join(bad[:2])} – short cross-ventilation recommended." if bad else f"Living rooms average {avg_dt:+.1f} K vs. {days}-day mean."

    if hist_eid:
        try:
            ha_request(env["HA_URL"], env["HA_TOKEN"], "/api/services/input_text/set_value", {
                "entity_id": hist_eid, "value": summary[:255],
            })
        except Exception:
            pass

    AI_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    AI_CACHE_PATH.write_text(json.dumps({"ts": now_ts, "sig": sig, "summary": summary}, ensure_ascii=False, indent=2), encoding="utf-8")
    return (summary, True, now_ts)


def render_climate_image(data: dict[str, Any], summary: str, cfg: dict[str, Any], used_ai: bool = True, ai_ts: float | None = None) -> Image.Image:
    dcfg = cfg.get("display", {})
    width, height = int(dcfg.get("width", 758)), int(dcfg.get("height", 936))
    lang = dcfg.get("language", "de")
    t = STRINGS.get(lang, STRINGS["en"])
    days = data["baseline_days"]

    img = Image.new("L", (width, height), 255)
    draw = ImageDraw.Draw(img)

    f_title = ImageFont.truetype(font_path(cfg, "Bold"), 33)
    f_sub = ImageFont.truetype(font_path(cfg, "Regular"), 22)
    f_badge = ImageFont.truetype(font_path(cfg, "Bold"), 21)
    f_th = ImageFont.truetype(font_path(cfg, "Bold"), 16)
    f_name_b = ImageFont.truetype(font_path(cfg, "Bold"), 22)
    f_name = ImageFont.truetype(font_path(cfg, "Regular"), 22)
    f_val_b = ImageFont.truetype(font_path(cfg, "Bold"), 23)
    f_val = ImageFont.truetype(font_path(cfg, "Regular"), 22)
    f_pill = ImageFont.truetype(font_path(cfg, "Bold"), 16)
    f_sec = ImageFont.truetype(font_path(cfg, "Bold"), 17)
    f_stat = ImageFont.truetype(font_path(cfg, "Bold"), 21)
    f_ai = ImageFont.truetype(font_path(cfg, "SemiBold"), 29)
    f_ai_sm = ImageFont.truetype(font_path(cfg, "SemiBold"), 25)
    f_ts = ImageFont.truetype(font_path(cfg, "Regular"), 17)

    pad = 30
    draw.text((pad, 16), t["title"], font=f_title, fill=0)
    out_line = f"{t['outdoor']}: {fmt_num(data['t_out'], 1, '°C', lang)}  ·  {fmt_num(data['h_out'], 0, '%', lang)}  ·  {t['abs']} {fmt_num(data['a_out'], 1, ' g/m³', lang)}"
    if data["is_rain"]:
        out_line += f"  ·  {t['rain']}"
    draw.text((pad, 58), out_line, font=f_sub, fill=65)

    wl = data["worst_level"]
    b_txt, b_fill, b_fg = (
        (t["danger"], 0, 255) if wl >= 3 else
        (t["warn"], 0, 255) if wl == 2 else
        (t["check"], 230, 0) if wl == 1 else
        (t["all_ok"], 244, 0)
    )
    bx2 = width - pad
    bx1 = bx2 - draw.textlength(b_txt, font=f_badge) - 30
    draw.rounded_rectangle((bx1, 18, bx2, 62), radius=10, fill=b_fill, outline=0, width=2)
    draw.text((bx1 + 15, 26), b_txt, font=f_badge, fill=b_fg)
    draw.line((pad, 96, width - pad, 96), fill=180, width=2)

    col_name, col_temp_r, col_hum_r, col_dp_r, col_da_r, col_stat_x1, col_stat_x2 = pad + 8, 354, 436, 524, 606, 618, width - pad
    draw.text((col_name, 106), t["spot"], font=f_th, fill=85)
    for lbl, rx in [(t["temp"], col_temp_r), (t["rh"], col_hum_r), (t["dp"], col_dp_r), (t["dabs"], col_da_r)]:
        draw.text((rx - draw.textlength(lbl, font=f_th), 106), lbl, font=f_th, fill=85)
    draw.text(((col_stat_x1 + col_stat_x2 - draw.textlength(t["status"], font=f_th)) / 2, 106), t["status"], font=f_th, fill=85)
    draw.line((pad, 130, width - pad, 130), fill=0, width=2)

    row_y, row_h = 136, 56
    prev_cold = True
    for idx, r in enumerate(data["rows"]):
        y1 = row_y + idx * row_h
        if idx > 0:
            is_boundary = prev_cold and not r["is_cold"]
            draw.line((pad, y1, width - pad, y1), fill=120 if is_boundary else 220, width=2 if is_boundary else 1)
        prev_cold = r["is_cold"]
        if r["is_cold"]:
            draw.rectangle((pad, y1 + 1, width - pad, y1 + row_h - 1), fill=246)

        cy = y1 + 13
        draw.text((col_name, cy), r["name"], font=f_name_b if r["is_cold"] else f_name, fill=0)
        if not r.get("valid"):
            draw.text((col_temp_r - 20, cy), "–", font=f_val, fill=100)
            continue

        tt, ht = fmt_num(r["temp"], 1, "°", lang), fmt_num(r["hum"], 0, "%", lang)
        dpt, dat = fmt_num(r["diff_dp"], 1, "K", lang), fmt_num(r["da"], 1, "", lang, signed=True)
        draw.text((col_temp_r - draw.textlength(tt, font=f_val), cy), tt, font=f_val, fill=0)
        draw.text((col_hum_r - draw.textlength(ht, font=f_val_b), cy), ht, font=f_val_b, fill=0)
        draw.text((col_dp_r - draw.textlength(dpt, font=f_val), cy), dpt, font=f_val, fill=60)
        draw.text((col_da_r - draw.textlength(dat, font=f_val), cy), dat, font=f_val, fill=60)

        lvl, tip = r["level"], r["tip"]
        p_txt, p_bg, p_fg, p_out = (
            (tip.upper(), 0, 255, 0) if lvl >= 2 else
            ((tip.upper() if tip != t["ok"] else t["check"]), 230, 0, 0) if lvl == 1 else
            (t["ok"], 255, 50, 170)
        )
        py1, py2 = y1 + 12, y1 + row_h - 12
        draw.rounded_rectangle((col_stat_x1, py1, col_stat_x2, py2), radius=7, fill=p_bg, outline=p_out, width=2 if lvl >= 1 else 1)
        draw.text(((col_stat_x1 + col_stat_x2 - draw.textlength(p_txt, font=f_pill)) / 2, py1 + 6), p_txt, font=f_pill, fill=p_fg)

    ai_y1, ai_y2 = 666, 916
    draw.rounded_rectangle((pad, ai_y1, width - pad, ai_y2), radius=14, fill=244, outline=0, width=2)
    sec_lbl = (t["ai_title"] if used_ai else t["no_ai_title"]).format(d=days)
    draw.text((pad + 20, ai_y1 + 14), sec_lbl, font=f_sec, fill=70)
    if used_ai and ai_ts is not None:
        tz = ZoneInfo(dcfg.get("timezone", "Europe/Berlin"))
        ai_lbl = f"{'KI' if lang == 'de' else 'AI'}: {datetime.fromtimestamp(ai_ts, tz=tz).strftime('%d.%m. %H:%M')}"
        draw.text((width - pad - 20 - draw.textlength(ai_lbl, font=f_ts), ai_y1 + 14), ai_lbl, font=f_ts, fill=85)

    if data.get("living_t_now") is not None:
        stat_txt = (
            f"{t['living_avg']}: {fmt_num(data['living_t_now'], 1, ' °C', lang)} "
            f"({fmt_num(data['living_dt'], 1, ' K', lang, signed=True)})  ·  "
            f"{fmt_num(data['living_h_now'], 0, ' % ' + t['rh'], lang)} "
            f"({fmt_num(data['living_dh'], 0, ' %', lang, signed=True)})"
        )
        draw.text((pad + 20, ai_y1 + 44), stat_txt, font=f_stat, fill=0)
        draw.line((pad + 20, ai_y1 + 76, width - pad - 20, ai_y1 + 76), fill=190, width=1)
        area_top = ai_y1 + 84
    else:
        area_top = ai_y1 + 44

    max_w = (width - 2 * pad) - 44
    font_s = f_ai if used_ai else f_ai_sm
    s_lines = wrap_text(draw, summary, font_s, max_w)
    if len(s_lines) > 3:
        font_s = f_ai_sm
        s_lines = wrap_text(draw, summary, font_s, max_w)
    line_h = 39 if font_s == f_ai else 34
    area_bot = ai_y2 - 34
    sy = area_top + max(0, (area_bot - area_top - len(s_lines) * line_h) / 2)
    for idx, line in enumerate(s_lines):
        draw.text((pad + 22, sy + idx * line_h), line, font=font_s, fill=0 if used_ai else 55)

    ts_fmt = "%d.%m.%Y %H:%M" if lang == "de" else "%Y-%m-%d %H:%M"
    ts_lbl = t["updated"].format(ts=data["now"].strftime(ts_fmt))
    draw.text((width - pad - 20 - draw.textlength(ts_lbl, font=f_ts), ai_y2 - 28), ts_lbl, font=f_ts, fill=90)

    return img.point(lambda p: (p // 17) * 17)


def main() -> None:
    parser = argparse.ArgumentParser(description="Render E-Ink house climate & smart AI summary PNG")
    parser.add_argument("-o", "--output", default="output/tolino_climate.png")
    parser.add_argument("--config", default=None)
    parser.add_argument("--env", default=None)
    parser.add_argument("--new-ai", action="store_true")
    args = parser.parse_args()

    cfg = load_config(args.config)
    env = load_env(args.env)
    data = fetch_climate_data(cfg, env)
    summary, used_ai, ai_ts = fetch_ai_summary(data, cfg, env, force_new=args.new_ai)
    img = render_climate_image(data, summary, cfg, used_ai=used_ai, ai_ts=ai_ts)
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, format="PNG", optimize=True)
    print(f"Rendered {out}")


if __name__ == "__main__":
    main()
