#!/usr/bin/env python3
"""E-Ink rolling 7-day calendar + HA waste collection + daily AI quote renderer driven by config.yaml."""

from __future__ import annotations

import argparse
import json
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageFont

from common import (
    REPO_ROOT,
    font_path,
    ha_request,
    load_config,
    load_env,
    wrap_text,
)

QUOTE_CACHE_PATH = REPO_ROOT / "output" / "daily_quote.json"

STRINGS = {
    "de": {
        "kw": "KW",
        "wd_short": ["MO", "DI", "MI", "DO", "FR", "SA", "SO"],
        "wd_full": ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"],
        "months": ["", "Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"],
        "preview": "Vorschau: {s} – {e}",
        "day_of": "Tag {d} / {t}  ·  noch {l} Tage",
        "waste_hdr": "Müll: {when} · {items}",
        "waste_none": "Müll: keine Termine geladen",
        "next_7d": "NÄCHSTE 7 TAGE · TERMINE & MÜLL",
        "next_7d_no_waste": "NÄCHSTE 7 TAGE",
        "today": "HEUTE",
        "tomorrow": "MORGEN",
        "quote_title": "SPRUCH DES TAGES",
    },
    "en": {
        "kw": "W",
        "wd_short": ["MO", "TU", "WE", "TH", "FR", "SA", "SU"],
        "wd_full": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
        "months": ["", "January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
        "preview": "Preview: {s} – {e}",
        "day_of": "Day {d} / {t}  ·  {l} days left",
        "waste_hdr": "Waste: {when} · {items}",
        "waste_none": "Waste: no pickups loaded",
        "next_7d": "NEXT 7 DAYS · SCHEDULE & WASTE",
        "next_7d_no_waste": "NEXT 7 DAYS",
        "today": "TODAY",
        "tomorrow": "TOMORROW",
        "quote_title": "QUOTE OF THE DAY",
    },
}


def easter_sunday(year: int) -> date:
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = ((h + l - 7 * m + 114) % 31) + 1
    return date(year, month, day)


def holidays_for_year(year: int, lang: str) -> dict[date, str]:
    ea = easter_sunday(year)
    if lang == "de":
        return {
            date(year, 1, 1): "Neujahr", date(year, 1, 6): "Hl. Drei Könige",
            ea - timedelta(days=2): "Karfreitag", ea: "Ostersonntag", ea + timedelta(days=1): "Ostermontag",
            date(year, 5, 1): "Tag der Arbeit", ea + timedelta(days=39): "Christi Himmelfahrt",
            ea + timedelta(days=49): "Pfingstsonntag", ea + timedelta(days=50): "Pfingstmontag",
            date(year, 10, 3): "Tag der Dt. Einheit", date(year, 10, 31): "Reformationstag",
            date(year, 11, 1): "Allerheiligen", date(year, 12, 24): "Heiligabend",
            date(year, 12, 25): "1. Weihnachtstag", date(year, 12, 26): "2. Weihnachtstag",
            date(year, 12, 31): "Silvester",
        }
    return {
        date(year, 1, 1): "New Year's Day", ea - timedelta(days=2): "Good Friday",
        ea: "Easter Sunday", ea + timedelta(days=1): "Easter Monday",
        date(year, 5, 1): "May Day", date(year, 12, 24): "Christmas Eve",
        date(year, 12, 25): "Christmas Day", date(year, 12, 26): "Boxing Day",
        date(year, 12, 31): "New Year's Eve",
    }


def fetch_waste_schedule(today: date, cfg: dict[str, Any], env: dict[str, str]) -> dict[date, list[str]]:
    """Read upcoming waste pickups from HA waste_collection_schedule sensors (YYYY-MM-DD attributes)."""
    sensors = cfg.get("calendar", {}).get("waste_sensors", []) or []
    by_date: dict[date, list[str]] = {}
    for item in sensors:
        eid = item.get("entity")
        label = item.get("label")
        if not eid or not label:
            continue
        try:
            st = ha_request(env["HA_URL"], env["HA_TOKEN"], f"/api/states/{eid}")
            attrs = st.get("attributes", {})
            for k in attrs.keys():
                if len(k) == 10 and k[4] == "-" and k[7] == "-":
                    try:
                        d = date.fromisoformat(k)
                    except ValueError:
                        continue
                    if d >= today:
                        by_date.setdefault(d, [])
                        if label not in by_date[d]:
                            by_date[d].append(label)
        except Exception:
            continue
    return by_date


def fetch_daily_quote(today: date, cfg: dict[str, Any], env: dict[str, str], force_new: bool = False) -> str:
    lang = cfg.get("display", {}).get("language", "de")
    t = STRINGS.get(lang, STRINGS["en"])
    task_eid = cfg.get("ai", {}).get("task_entity", "")
    today_str = today.isoformat()

    if not force_new and QUOTE_CACHE_PATH.exists():
        try:
            cached = json.loads(QUOTE_CACHE_PATH.read_text(encoding="utf-8"))
            if cached.get("date") == today_str and cached.get("quote"):
                return str(cached["quote"])
        except Exception:
            pass

    _, iso_week, _ = today.isocalendar()
    hols = holidays_for_year(today.year, lang)
    hol_hint = f" ({hols[today]})" if today in hols else ""
    date_lbl = f"{t['wd_full'][today.weekday()]}, {today.day}. {t['months'][today.month]}{hol_hint}, {t['kw']} {iso_week}"

    quote = ""
    if task_eid:
        if lang == "de":
            prompt = (
                "Schreibe einen einzigen sehr kurzen, trockenen, leicht sarkastischen Tagesspruch auf Deutsch "
                f"per Du (niemals Sie! Max. 2-3 sehr kurze Sätze, max. 115 Zeichen) passend zu: {date_lbl}. "
                'Beispiel: "Silvester ist vorbei. Deine Vorsätze auch. Willkommen in der Realität." '
                "Nur der Spruch selbst, ohne Anführungszeichen und ohne Emojis."
            )
        else:
            prompt = (
                "Write a single very short, dry, mildly sarcastic quote of the day in English "
                f"(max 2-3 short sentences, max 115 chars) fitting: {date_lbl}. "
                'Example: "New Year is over. So are your resolutions. Welcome back to reality." '
                "Output ONLY the quote itself, no quotes, no emojis."
            )
        try:
            res = ha_request(env["HA_URL"], env["HA_TOKEN"], "/api/services/ai_task/generate_data?return_response=true", {
                "entity_id": task_eid, "task_name": "tolino_daily_quote", "instructions": prompt,
            })
            quote = str(res.get("service_response", {}).get("data", "")).strip('"„“\' \n')
        except Exception:
            quote = ""

    if not quote:
        quote = f"KW {iso_week}. Wieder eine Woche, die sich nicht von selbst erledigt." if lang == "de" else f"Week {iso_week}. Another week that won't survive itself."

    QUOTE_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    QUOTE_CACHE_PATH.write_text(json.dumps({"date": today_str, "kw": iso_week, "quote": quote}, ensure_ascii=False, indent=2), encoding="utf-8")
    return quote


def render_calendar_image(today: date, quote: str, waste_by_date: dict[date, list[str]], cfg: dict[str, Any]) -> Image.Image:
    dcfg = cfg.get("display", {})
    width, height = int(dcfg.get("width", 758)), int(dcfg.get("height", 936))
    lang = dcfg.get("language", "de")
    t = STRINGS.get(lang, STRINGS["en"])
    has_waste_cfg = bool(cfg.get("calendar", {}).get("waste_sensors"))

    img = Image.new("L", (width, height), 255)
    draw = ImageDraw.Draw(img)

    _, iso_week, _ = today.isocalendar()
    end_day = today + timedelta(days=6)
    hols = holidays_for_year(today.year, lang)
    if end_day.year != today.year:
        hols.update(holidays_for_year(end_day.year, lang))

    f_kw_big = ImageFont.truetype(font_path(cfg, "Bold"), 88)
    f_month = ImageFont.truetype(font_path(cfg, "Bold"), 34)
    f_range = ImageFont.truetype(font_path(cfg, "Medium"), 24)
    f_waste_hdr = ImageFont.truetype(font_path(cfg, "SemiBold"), 20)
    f_meta = ImageFont.truetype(font_path(cfg, "Regular"), 20)
    f_sec = ImageFont.truetype(font_path(cfg, "Bold"), 18)
    f_wd = ImageFont.truetype(font_path(cfg, "Bold"), 25)
    f_day_num = ImageFont.truetype(font_path(cfg, "Bold"), 28)
    f_day_full = ImageFont.truetype(font_path(cfg, "Regular"), 23)
    f_day_badge = ImageFont.truetype(font_path(cfg, "Bold"), 17)
    f_kw_tag = ImageFont.truetype(font_path(cfg, "Bold"), 16)
    f_qmark = ImageFont.truetype(font_path(cfg, "Bold"), 74)
    f_quote = ImageFont.truetype(font_path(cfg, "SemiBold"), 36)
    f_quote_sm = ImageFont.truetype(font_path(cfg, "SemiBold"), 31)
    f_qmeta = ImageFont.truetype(font_path(cfg, "Regular"), 18)

    pad = 30
    kw_text = f"{t['kw']} {iso_week:02d}"
    draw.text((pad, 14), kw_text, font=f_kw_big, fill=0)
    info_x = pad + draw.textlength(kw_text, font=f_kw_big) + 30

    month_lbl = f"{t['months'][today.month]} {today.year}" if today.month == end_day.month else f"{t['months'][today.month]} / {t['months'][end_day.month]}"
    draw.text((info_x, 20), month_lbl, font=f_month, fill=0)
    draw.text((info_x, 64), t["preview"].format(s=f"{today.day:02d}.{today.month:02d}.", e=f"{end_day.day:02d}.{end_day.month:02d}."), font=f_range, fill=55)

    if has_waste_cfg:
        upcoming_dates = sorted(d for d in waste_by_date.keys() if d >= today)
        if upcoming_dates:
            nd = upcoming_dates[0]
            n_items = " & ".join(waste_by_date[nd])
            when = (
                t["today"] if nd == today else
                t["tomorrow"] if nd == today + timedelta(days=1) else
                f"{t['wd_short'][nd.weekday()]} {nd.day:02d}.{nd.month:02d}."
            )
            draw.text((info_x, 99), t["waste_hdr"].format(when=when, items=n_items), font=f_waste_hdr, fill=0)
        else:
            draw.text((info_x, 99), t["waste_none"], font=f_meta, fill=85)
    else:
        doy = today.timetuple().tm_yday
        diy = 366 if date(today.year, 12, 31).timetuple().tm_yday == 366 else 365
        draw.text((info_x, 100), t["day_of"].format(d=doy, t=diy, l=diy - doy), font=f_meta, fill=85)

    draw.line((pad, 142, width - pad, 142), fill=180, width=2)
    draw.text((pad, 154), t["next_7d"] if has_waste_cfg else t["next_7d_no_waste"], font=f_sec, fill=70)

    for i in range(7):
        d = today + timedelta(days=i)
        wd_idx = d.weekday()
        y1 = 184 + i * 60
        y2 = y1 + 52
        is_today, is_we = (i == 0), (wd_idx >= 5)
        hol_name = hols.get(d, "")
        waste_list = waste_by_date.get(d, [])

        if is_today:
            draw.rounded_rectangle((pad, y1, width - pad, y2), radius=10, fill=0, outline=0, width=2)
            fg_m, fg_s = 255, 230
        elif is_we:
            draw.rounded_rectangle((pad, y1, width - pad, y2), radius=10, fill=236, outline=150, width=1)
            fg_m, fg_s = 0, 55
        else:
            draw.rounded_rectangle((pad, y1, width - pad, y2), radius=10, fill=252, outline=190, width=1)
            fg_m, fg_s = 0, 70

        draw.text((pad + 16, y1 + 10), t["wd_short"][wd_idx], font=f_wd, fill=fg_m)
        draw.text((pad + 80, y1 + 8), f"{d.day:02d}.{d.month:02d}.", font=f_day_num, fill=fg_m)
        name_x = pad + 188
        draw.text((name_x, y1 + 12), t["wd_full"][wd_idx], font=f_day_full, fill=fg_s)

        if not is_today and wd_idx == 0:
            _, next_kw, _ = d.isocalendar()
            kw_pill = f"{t['kw']} {next_kw:02d}"
            kx = name_x + draw.textlength(t["wd_full"][wd_idx], font=f_day_full) + 12
            kw_pw = draw.textlength(kw_pill, font=f_kw_tag)
            draw.rounded_rectangle((kx, y1 + 13, kx + kw_pw + 14, y2 - 13), radius=5, fill=225, outline=90, width=1)
            draw.text((kx + 7, y1 + 15), kw_pill, font=f_kw_tag, fill=0)

        rc = width - pad - 14
        if is_today:
            bw = draw.textlength(t["today"], font=f_day_badge)
            bx1 = rc - bw - 16
            draw.rounded_rectangle((bx1, y1 + 9, rc, y2 - 9), radius=6, fill=255)
            draw.text((bx1 + 8, y1 + 14), t["today"], font=f_day_badge, fill=0)
            rc = bx1 - 10
        if waste_list:
            w_txt = " & ".join(waste_list)
            ww = draw.textlength(w_txt, font=f_day_badge)
            wx1 = rc - ww - 20
            if is_today:
                draw.rounded_rectangle((wx1, y1 + 9, rc, y2 - 9), radius=6, fill=230, outline=255, width=2)
                draw.text((wx1 + 10, y1 + 14), w_txt, font=f_day_badge, fill=0)
            else:
                draw.rounded_rectangle((wx1, y1 + 9, rc, y2 - 9), radius=6, fill=0, outline=0, width=2)
                draw.text((wx1 + 10, y1 + 14), w_txt, font=f_day_badge, fill=255)
            rc = wx1 - 12
        if hol_name:
            draw.text((rc - draw.textlength(hol_name, font=f_day_full), y1 + 12), hol_name, font=f_day_full, fill=fg_m)

    q_y1, q_y2 = 618, 916
    draw.rounded_rectangle((pad, q_y1, width - pad, q_y2), radius=14, fill=244, outline=0, width=2)
    draw.text((pad + 22, q_y1 + 14), t["quote_title"], font=f_sec, fill=75)
    draw.text((pad + 22, q_y1 + 18), "„", font=f_qmark, fill=200)

    max_w = (width - 2 * pad) - 88
    fq = f_quote
    lines = wrap_text(draw, quote, fq, max_w)
    if len(lines) > 4:
        fq = f_quote_sm
        lines = wrap_text(draw, quote, fq, max_w)
    lh = 50 if fq == f_quote else 43
    sy = q_y1 + 52 + max(0, (q_y2 - 42 - (q_y1 + 52) - len(lines) * lh) / 2)
    for idx, line in enumerate(lines):
        draw.text(((width - draw.textlength(line, font=fq)) / 2, sy + idx * lh), line, font=fq, fill=0)

    cap = f"{t['kw']} {iso_week:02d}  ·  {today.strftime('%d.%m.%Y')}"
    draw.text((width - pad - 22 - draw.textlength(cap, font=f_qmeta), q_y2 - 30), cap, font=f_qmeta, fill=95)

    return img.point(lambda p: (p // 17) * 17)


def main() -> None:
    parser = argparse.ArgumentParser(description="Render E-Ink rolling 7-day calendar + waste + daily AI quote PNG")
    parser.add_argument("-o", "--output", default="output/tolino_calendar.png")
    parser.add_argument("--config", default=None)
    parser.add_argument("--env", default=None)
    parser.add_argument("--new-quote", action="store_true")
    args = parser.parse_args()

    cfg = load_config(args.config)
    env = load_env(args.env)
    tz = ZoneInfo(cfg.get("display", {}).get("timezone", "Europe/Berlin"))
    today = datetime.now(tz).date()
    quote = fetch_daily_quote(today, cfg, env, force_new=args.new_quote)
    waste_by_date = fetch_waste_schedule(today, cfg, env)
    img = render_calendar_image(today, quote, waste_by_date, cfg)
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, format="PNG", optimize=True)
    print(f"Rendered {out}")


if __name__ == "__main__":
    main()
