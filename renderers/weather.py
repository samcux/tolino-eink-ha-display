#!/usr/bin/env python3
"""E-Ink weather renderer (758x936, 16-level grayscale) driven by config.yaml."""

from __future__ import annotations

import argparse
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageFont

from common import (
    bool_state,
    float_state,
    fmt_num,
    font_path,
    ha_request,
    load_config,
    load_env,
    parse_iso,
)

STRINGS = {
    "de": {
        "conditions": {
            "clear-night": "Klare Nacht", "cloudy": "Bewölkt", "exceptional": "Unwetter",
            "fog": "Nebel", "hail": "Hagel", "lightning": "Gewitter",
            "lightning-rainy": "Gewitter & Regen", "partlycloudy": "Teilw. bewölkt",
            "pouring": "Starkregen", "rainy": "Regen", "snowy": "Schnee",
            "snowy-rainy": "Schneeregen", "sunny": "Sonnig", "windy": "Windig",
            "windy-variant": "Windig & wolkig",
        },
        "weekdays_short": ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"],
        "wind_dirs": ["N", "NO", "O", "SO", "S", "SW", "W", "NW"],
        "cardinals": ["N", "O", "S", "W"],
        "clouds": "Bewölkung", "outdoor_prefix": "AUSSENTEMPERATUR", "falling": "fallend",
        "humidity": "Feuchte", "dew_point": "Taupunkt", "wind": "WIND", "from": "aus",
        "pressure": "LUFTDRUCK", "rising": "steigend", "steady": "stabil",
        "sun": "SONNE", "rise": "Auf", "set": "Ab", "today": "HEUTE", "rain": "Regen",
        "chart_title": "VERLAUF · -24h VERGANGENHEIT  |  +24h VORHERSAGE",
        "now_upper": "JETZT", "now_label": "Jetzt",
        "forecast_3d": "3-TAGE-VORHERSAGE", "dry": "trocken", "indoor": "RAUMKLIMA",
    },
    "en": {
        "conditions": {
            "clear-night": "Clear Night", "cloudy": "Cloudy", "exceptional": "Severe",
            "fog": "Fog", "hail": "Hail", "lightning": "Thunderstorm",
            "lightning-rainy": "Storm & Rain", "partlycloudy": "Partly Cloudy",
            "pouring": "Heavy Rain", "rainy": "Rain", "snowy": "Snow",
            "snowy-rainy": "Sleet", "sunny": "Sunny", "windy": "Windy",
            "windy-variant": "Windy & Cloudy",
        },
        "weekdays_short": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
        "wind_dirs": ["N", "NE", "E", "SE", "S", "SW", "W", "NW"],
        "cardinals": ["N", "E", "S", "W"],
        "clouds": "Clouds", "outdoor_prefix": "OUTDOOR TEMPERATURE", "falling": "falling",
        "humidity": "Humidity", "dew_point": "Dew Point", "wind": "WIND", "from": "from",
        "pressure": "PRESSURE", "rising": "rising", "steady": "steady",
        "sun": "SUN", "rise": "Rise", "set": "Set", "today": "TODAY", "rain": "Rain",
        "chart_title": "TREND · -24h HISTORY  |  +24h FORECAST",
        "now_upper": "NOW", "now_label": "Now",
        "forecast_3d": "3-DAY FORECAST", "dry": "dry", "indoor": "INDOOR CLIMATE",
    },
}


def draw_sun(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, stroke: int = 4) -> None:
    for i in range(8):
        ang = math.radians(i * 45)
        draw.line(
            (cx + math.cos(ang) * r * 1.28, cy + math.sin(ang) * r * 1.28,
             cx + math.cos(ang) * r * 1.65, cy + math.sin(ang) * r * 1.65),
            fill=0, width=stroke,
        )
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=255, outline=0, width=stroke)


def draw_moon(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, stroke: int = 4) -> None:
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=35, outline=0, width=stroke)
    draw.ellipse((cx - r + r * 0.48, cy - r - r * 0.22, cx + r + r * 0.48, cy + r - r * 0.22), fill=255, outline=255)


def draw_cloud(draw: ImageDraw.ImageDraw, cx: float, cy: float, scale: float, fill: int = 235, stroke: int = 4) -> None:
    w, h = 96 * scale, 46 * scale
    base_y = cy + h * 0.35
    circles = [
        (cx - w * 0.26, base_y - 16 * scale, 18 * scale),
        (cx - w * 0.04, base_y - 26 * scale, 24 * scale),
        (cx + w * 0.22, base_y - 18 * scale, 19 * scale),
    ]
    for x, y, r in circles:
        draw.ellipse((x - r - stroke, y - r - stroke, x + r + stroke, y + r + stroke), fill=0)
    draw.rounded_rectangle(
        (cx - w * 0.44 - stroke, base_y - 18 * scale, cx + w * 0.41 + stroke, base_y + stroke),
        radius=12 * scale, fill=0,
    )
    for x, y, r in circles:
        draw.ellipse((x - r, y - r, x + r, y + r), fill=fill)
    draw.rounded_rectangle(
        (cx - w * 0.44, base_y - 18 * scale + stroke * 0.4, cx + w * 0.41, base_y),
        radius=10 * scale, fill=fill,
    )


def draw_weather_icon(draw: ImageDraw.ImageDraw, condition: str, cx: float, cy: float, size: float) -> None:
    s = size / 100.0
    stroke = max(2, int(round(3.8 * s)))
    if condition == "sunny":
        draw_sun(draw, cx, cy, 24 * s, stroke=stroke)
    elif condition == "clear-night":
        draw_moon(draw, cx, cy, 26 * s, stroke=stroke)
    elif condition == "partlycloudy":
        draw_sun(draw, cx + 16 * s, cy - 16 * s, 16 * s, stroke=max(2, int(round(3.0 * s))))
        draw_cloud(draw, cx - 4 * s, cy + 8 * s, s * 0.92, fill=240, stroke=stroke)
    elif condition in ("cloudy", "windy-variant"):
        draw_cloud(draw, cx + 10 * s, cy - 12 * s, s * 0.68, fill=200, stroke=max(2, stroke - 1))
        draw_cloud(draw, cx - 4 * s, cy + 8 * s, s * 0.96, fill=242, stroke=stroke)
    elif condition in ("rainy", "pouring"):
        draw_cloud(draw, cx, cy - 10 * s, s * 0.92, fill=225, stroke=stroke)
        drops = 4 if condition == "pouring" else 3
        spacing = 18 * s
        start_x = cx - spacing * (drops - 1) / 2
        for i in range(drops):
            dx = start_x + i * spacing
            dy = cy + 20 * s + (i % 2) * 5 * s
            draw.line((dx, dy, dx - 6 * s, dy + 16 * s), fill=0, width=stroke)
    elif condition in ("snowy", "snowy-rainy", "hail"):
        draw_cloud(draw, cx, cy - 10 * s, s * 0.92, fill=235, stroke=stroke)
        for i in range(3):
            dx = cx + (i - 1) * 22 * s
            dy = cy + 26 * s + (i % 2) * 6 * s
            r = 4.5 * s
            draw.ellipse((dx - r, dy - r, dx + r, dy + r), fill=0)
    elif condition in ("lightning", "lightning-rainy"):
        draw_cloud(draw, cx, cy - 12 * s, s * 0.92, fill=205, stroke=stroke)
        draw.polygon([
            (cx + 2 * s, cy + 12 * s), (cx - 10 * s, cy + 28 * s),
            (cx + 1 * s, cy + 28 * s), (cx - 6 * s, cy + 44 * s),
            (cx + 12 * s, cy + 23 * s), (cx + 1 * s, cy + 23 * s),
        ], fill=0)
    elif condition == "fog":
        draw_cloud(draw, cx, cy - 14 * s, s * 0.82, fill=235, stroke=stroke)
        for i, y_off in enumerate((16, 26, 36)):
            inset = 6 * s if i == 1 else 0
            draw.line((cx - 34 * s + inset, cy + y_off * s, cx + 34 * s - inset, cy + y_off * s), fill=50, width=stroke)
    else:
        draw_cloud(draw, cx, cy, s * 0.92, fill=235, stroke=stroke)


def draw_trend_arrow(draw: ImageDraw.ImageDraw, x: float, y: float, direction: str, size: float = 18, fill: int = 0, width: int = 3) -> None:
    half = size / 2
    if direction == "up":
        draw.line((x - half, y + half, x + half, y - half), fill=fill, width=width)
        draw.line((x + half, y - half, x + half - size * 0.45, y - half), fill=fill, width=width)
        draw.line((x + half, y - half, x + half, y - half + size * 0.45), fill=fill, width=width)
    elif direction == "down":
        draw.line((x - half, y - half, x + half, y + half), fill=fill, width=width)
        draw.line((x + half, y + half, x + half - size * 0.45, y + half), fill=fill, width=width)
        draw.line((x + half, y + half, x + half, y + half - size * 0.45), fill=fill, width=width)
    else:
        draw.line((x - half, y, x + half, y), fill=fill, width=width)
        draw.line((x + half, y, x + half - size * 0.35, y - size * 0.3), fill=fill, width=width)
        draw.line((x + half, y, x + half - size * 0.35, y + size * 0.3), fill=fill, width=width)


def draw_wind_compass(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, bearing_deg: float | None, f_cardinal: ImageFont.FreeTypeFont, cardinals: list[str]) -> None:
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=246, outline=0, width=2)
    for deg in range(0, 360, 45):
        ang = math.radians(deg - 90)
        tlen = 6 if deg % 90 == 0 else 4
        draw.line(
            (cx + math.cos(ang) * (r - tlen), cy + math.sin(ang) * (r - tlen),
             cx + math.cos(ang) * r, cy + math.sin(ang) * r),
            fill=80, width=2 if deg % 90 == 0 else 1,
        )
    offsets = [(cardinals[0], 0, -r - 17), (cardinals[1], r + 12, -8), (cardinals[2], 0, r + 3), (cardinals[3], -r - 14, -8)]
    for idx, (lbl, ox, oy) in enumerate(offsets):
        lw = draw.textlength(lbl, font=f_cardinal)
        draw.text((cx + ox - lw / 2, cy + oy), lbl, font=f_cardinal, fill=0 if idx == 0 else 70)

    if bearing_deg is not None:
        to_ang = math.radians((bearing_deg + 180.0) - 90.0)
        from_ang = math.radians(bearing_deg - 90.0)
        tx, ty = cx + math.cos(to_ang) * r * 0.72, cy + math.sin(to_ang) * r * 0.72
        bx, by = cx + math.cos(from_ang) * r * 0.62, cy + math.sin(from_ang) * r * 0.62
        draw.line((bx, by, tx, ty), fill=0, width=4)
        hl, ha = 14.0, math.radians(28)
        draw.polygon([
            (tx, ty),
            (tx - math.cos(to_ang - ha) * hl, ty - math.sin(to_ang - ha) * hl),
            (tx - math.cos(to_ang + ha) * hl, ty - math.sin(to_ang + ha) * hl),
        ], fill=0)
        draw.ellipse((bx - 3, by - 3, bx + 3, by + 3), fill=0)
    else:
        draw.ellipse((cx - 4, cy - 4, cx + 4, cy + 4), fill=0)


def fetch_weather_data(cfg: dict[str, Any], env: dict[str, str]) -> dict[str, Any]:
    ha_url, token = env["HA_URL"], env["HA_TOKEN"]
    wcfg = cfg.get("weather", {})
    tz = ZoneInfo(cfg.get("display", {}).get("timezone", "Europe/Berlin"))

    all_states = {s["entity_id"]: s for s in ha_request(ha_url, token, "/api/states")}

    def get_st(eid: str | None) -> dict[str, Any] | None:
        return all_states.get(eid) if eid else None

    w_eid = wcfg.get("entity", "weather.forecast_home")
    daily_resp = ha_request(ha_url, token, "/api/services/weather/get_forecasts?return_response=true", {"entity_id": w_eid, "type": "daily"})
    hourly_resp = ha_request(ha_url, token, "/api/services/weather/get_forecasts?return_response=true", {"entity_id": w_eid, "type": "hourly"})

    daily = daily_resp.get("service_response", {}).get(w_eid, {}).get("forecast", [])
    hourly = hourly_resp.get("service_response", {}).get(w_eid, {}).get("forecast", [])

    indoor = []
    for room in wcfg.get("indoor_rooms", [])[:6]:
        indoor.append({
            "label": room["label"],
            "temp": float_state(get_st(room.get("temp"))),
            "hum": float_state(get_st(room.get("humidity"))),
        })

    out_eid = wcfg.get("outdoor_temp")
    history_pts: list[tuple[datetime, float]] = []
    if out_eid:
        start_utc = (datetime.now(timezone.utc) - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
        try:
            hist_resp = ha_request(ha_url, token, f"/api/history/period/{start_utc}?filter_entity_id={out_eid}&minimal_response=1&no_attributes=1")
            for item in (hist_resp[0] if isinstance(hist_resp, list) and hist_resp else []):
                dt = parse_iso(item.get("last_changed") or item.get("last_updated"), tz)
                try:
                    val = float(item.get("state"))
                except (TypeError, ValueError):
                    continue
                if dt is not None:
                    history_pts.append((dt, val))
        except Exception:
            pass

    return {
        "weather": get_st(w_eid) or {},
        "sun": get_st(wcfg.get("sun_entity", "sun.sun")) or {},
        "outdoor_temp": float_state(get_st(wcfg.get("outdoor_temp"))),
        "outdoor_hum": float_state(get_st(wcfg.get("outdoor_humidity"))),
        "outdoor_temp_falling": bool_state(get_st(wcfg.get("outdoor_temp_falling"))),
        "outdoor_hum_rising": bool_state(get_st(wcfg.get("outdoor_humidity_rising"))),
        "pressure": float_state(get_st(wcfg.get("pressure"))),
        "pressure_rising": bool_state(get_st(wcfg.get("pressure_rising"))),
        "pressure_falling": bool_state(get_st(wcfg.get("pressure_falling"))),
        "indoor": indoor,
        "daily": daily,
        "hourly": hourly,
        "history": history_pts,
        "fetched_at": datetime.now(tz),
    }


def render_weather_image(data: dict[str, Any], cfg: dict[str, Any]) -> Image.Image:
    dcfg = cfg.get("display", {})
    wcfg = cfg.get("weather", {})
    width = int(dcfg.get("width", 758))
    height = int(dcfg.get("height", 936))
    lang = dcfg.get("language", "de")
    t = STRINGS.get(lang, STRINGS["en"])
    tz = ZoneInfo(dcfg.get("timezone", "Europe/Berlin"))

    img = Image.new("L", (width, height), 255)
    draw = ImageDraw.Draw(img)

    now: datetime = data["fetched_at"]
    w_attr = data["weather"].get("attributes", {})
    condition = data["weather"].get("state", "cloudy")

    outdoor_temp = data["outdoor_temp"] if data["outdoor_temp"] is not None else w_attr.get("temperature")
    outdoor_hum = data["outdoor_hum"] if data["outdoor_hum"] is not None else w_attr.get("humidity")
    pressure = data["pressure"] if data["pressure"] is not None else w_attr.get("pressure")

    sun_attr = data["sun"].get("attributes", {})
    sunrise = parse_iso(sun_attr.get("next_rising"), tz)
    sunset = parse_iso(sun_attr.get("next_setting"), tz)

    f_hero_temp = ImageFont.truetype(font_path(cfg, "Bold"), 108)
    f_hero_cond = ImageFont.truetype(font_path(cfg, "SemiBold"), 23)
    f_hero_meta = ImageFont.truetype(font_path(cfg, "Medium"), 20)
    f_hero_sub = ImageFont.truetype(font_path(cfg, "Regular"), 18)
    f_wind_val = ImageFont.truetype(font_path(cfg, "Bold"), 25)
    f_compass = ImageFont.truetype(font_path(cfg, "Bold"), 14)
    f_card_title = ImageFont.truetype(font_path(cfg, "Bold"), 15)
    f_card_val = ImageFont.truetype(font_path(cfg, "Bold"), 28)
    f_card_sub = ImageFont.truetype(font_path(cfg, "Regular"), 17)
    f_sec_title = ImageFont.truetype(font_path(cfg, "Bold"), 16)
    f_chart_val = ImageFont.truetype(font_path(cfg, "SemiBold"), 17)
    f_chart_axis = ImageFont.truetype(font_path(cfg, "Regular"), 16)
    f_day_name = ImageFont.truetype(font_path(cfg, "Bold"), 22)
    f_day_hi = ImageFont.truetype(font_path(cfg, "Bold"), 24)
    f_day_lo = ImageFont.truetype(font_path(cfg, "Regular"), 20)
    f_day_rain = ImageFont.truetype(font_path(cfg, "Regular"), 16)
    f_room_name = ImageFont.truetype(font_path(cfg, "Regular"), 17)
    f_room_temp = ImageFont.truetype(font_path(cfg, "Bold"), 18)
    f_room_hum = ImageFont.truetype(font_path(cfg, "Regular"), 17)

    pad = 30

    # 1. HERO: ICON+CLOUDS (LEFT) | TEMP+TREND (CENTER) | WIND COMPASS (RIGHT)
    icon_cx = pad + 82
    draw_weather_icon(draw, condition, icon_cx, 88, size=124)
    cond_lbl = t["conditions"].get(condition, condition.capitalize())
    draw.text((icon_cx - draw.textlength(cond_lbl, font=f_hero_cond) / 2, 166), cond_lbl, font=f_hero_cond, fill=0)

    clouds = w_attr.get("cloud_coverage")
    if clouds is not None:
        cl_lbl = f"{t['clouds']} {int(round(clouds))} %"
        draw.text((icon_cx - draw.textlength(cl_lbl, font=f_hero_sub) / 2, 200), cl_lbl, font=f_hero_sub, fill=70)

    rx = 212
    src_lbl = wcfg.get("source_label", "")
    top_lbl = f"{t['outdoor_prefix']} · {src_lbl}" if src_lbl else t["outdoor_prefix"]
    draw.text((rx, 16), top_lbl, font=f_card_title, fill=75)

    temp_str = fmt_num(outdoor_temp, 1, "°", lang)
    draw.text((rx - 4, 28), temp_str, font=f_hero_temp, fill=0)
    arrow_x = min(504, rx + draw.textlength(temp_str, font=f_hero_temp) + 26)
    if data["outdoor_temp_falling"] is True:
        draw_trend_arrow(draw, arrow_x, 90, "down", size=38, fill=0, width=6)
        draw.text((arrow_x - draw.textlength(t["falling"], font=f_card_sub) / 2, 118), t["falling"], font=f_card_sub, fill=55)
    elif data["outdoor_temp_falling"] is False:
        draw_trend_arrow(draw, arrow_x, 90, "flat", size=34, fill=60, width=5)

    hum_str = f"{t['humidity']} {fmt_num(outdoor_hum, 0, ' %', lang)}"
    draw.text((rx, 174), hum_str, font=f_hero_meta, fill=0)
    if data["outdoor_hum_rising"] is True:
        draw_trend_arrow(draw, rx + draw.textlength(hum_str, font=f_hero_meta) + 15, 187, "up", size=15, fill=0, width=3)

    dew = w_attr.get("dew_point")
    if dew is not None:
        draw.text((rx, 206), f"{t['dew_point']} {fmt_num(dew, 1, '°C', lang)}", font=f_hero_sub, fill=70)

    div_x = 540
    draw.line((div_x, 20, div_x, 232), fill=195, width=2)
    wind_cx = (div_x + (width - pad)) / 2
    draw.text((wind_cx - draw.textlength(t["wind"], font=f_card_title) / 2, 16), t["wind"], font=f_card_title, fill=75)

    wind_bearing = w_attr.get("wind_bearing")
    wind_spd = w_attr.get("wind_speed")
    wind_dir = t["wind_dirs"][int((wind_bearing + 22.5) // 45) % 8] if wind_bearing is not None else ""
    draw_wind_compass(draw, wind_cx, 102, 38, wind_bearing, f_compass, t["cardinals"])

    spd_lbl = fmt_num(wind_spd, 0, " km/h", lang)
    draw.text((wind_cx - draw.textlength(spd_lbl, font=f_wind_val) / 2, 168), spd_lbl, font=f_wind_val, fill=0)
    dir_lbl = f"{t['from']} {wind_dir}" if wind_dir else "–"
    draw.text((wind_cx - draw.textlength(dir_lbl, font=f_hero_sub) / 2, 202), dir_lbl, font=f_hero_sub, fill=65)

    # 2. THREE INFO CARDS
    card_y1, card_y2, gap = 256, 372, 16
    card_w = (width - 2 * pad - 2 * gap) // 3

    c1x = pad
    draw.rounded_rectangle((c1x, card_y1, c1x + card_w, card_y2), radius=12, fill=244, outline=0, width=2)
    draw.text((c1x + 16, card_y1 + 12), t["pressure"], font=f_card_title, fill=70)
    draw.text((c1x + 16, card_y1 + 38), fmt_num(pressure, 1, " hPa", lang), font=f_card_val, fill=0)
    p_dir, p_txt = ("up", t["rising"]) if data["pressure_rising"] else (("down", t["falling"]) if data["pressure_falling"] else ("flat", t["steady"]))
    draw_trend_arrow(draw, c1x + 25, card_y1 + 92, p_dir, size=14, fill=0, width=3)
    draw.text((c1x + 42, card_y1 + 81), p_txt, font=f_card_sub, fill=55)

    c2x = c1x + card_w + gap
    draw.rounded_rectangle((c2x, card_y1, c2x + card_w, card_y2), radius=12, fill=244, outline=0, width=2)
    draw.text((c2x + 16, card_y1 + 12), t["sun"], font=f_card_title, fill=70)
    draw.text((c2x + 16, card_y1 + 40), t["rise"], font=f_hero_meta, fill=70)
    draw.text((c2x + 76, card_y1 + 40), sunrise.strftime("%H:%M") if sunrise else "–", font=f_hero_meta, fill=0)
    draw.text((c2x + 16, card_y1 + 76), t["set"], font=f_hero_meta, fill=70)
    draw.text((c2x + 76, card_y1 + 76), sunset.strftime("%H:%M") if sunset else "–", font=f_hero_meta, fill=0)

    c3x = c2x + card_w + gap
    draw.rounded_rectangle((c3x, card_y1, c3x + card_w, card_y2), radius=12, fill=244, outline=0, width=2)
    draw.text((c3x + 16, card_y1 + 12), t["today"], font=f_card_title, fill=70)
    today_fc = data["daily"][0] if data["daily"] else {}
    draw.text((c3x + 16, card_y1 + 38), f"{fmt_num(today_fc.get('temperature'), 0, '°', lang)} / {fmt_num(today_fc.get('templow'), 0, '°', lang)}", font=f_card_val, fill=0)
    draw.text((c3x + 16, card_y1 + 81), f"{t['rain']}: {fmt_num(today_fc.get('precipitation', 0.0), 1, ' mm', lang)}", font=f_card_sub, fill=55)

    # 3. 48H CHART (-24h HISTORY | NOW | +24h FORECAST)
    draw.text((pad, 392), t["chart_title"], font=f_sec_title, fill=70)
    chart_x1, chart_x2, chart_y1, chart_y2 = pad + 44, width - pad - 12, 438, 602
    chart_w, chart_h = chart_x2 - chart_x1, chart_y2 - chart_y1

    t_now_snapped = now.replace(minute=(now.minute // 15) * 15, second=0, microsecond=0)
    t_start, t_end = t_now_snapped - timedelta(hours=24), t_now_snapped + timedelta(hours=24)

    def time_to_x(dt: datetime) -> float:
        return chart_x1 + max(0.0, min(1.0, (dt - t_start).total_seconds() / (48.0 * 3600.0))) * chart_w

    hist_pts = list(data.get("history") or [])
    if outdoor_temp is not None:
        if not hist_pts:
            hist_pts = [(t_start, outdoor_temp), (now, outdoor_temp)]
        else:
            if hist_pts[0][0] < t_start:
                hist_pts[0] = (t_start, hist_pts[0][1])
            hist_pts.append((now, outdoor_temp))

    fut_pts = [(now, outdoor_temp, 0.0)] if outdoor_temp is not None else []
    for p in data["hourly"][:25]:
        dt = parse_iso(p.get("datetime"), tz)
        if dt is None or dt < now or dt > t_end:
            continue
        fut_pts.append((dt, float(p.get("temperature", 0.0)), float(p.get("precipitation", 0.0) or 0.0)))

    all_temps = [v for _, v in hist_pts] + [v for _, v, _ in fut_pts]
    if all_temps:
        span = max(10.0, (max(all_temps) - min(all_temps)) + 5.0)
        mid_t = (min(all_temps) + max(all_temps)) / 2.0
        y_min, y_max = math.floor(mid_t - span / 2.0), math.ceil(mid_t + span / 2.0)
        if y_max - y_min < 10:
            y_max = y_min + 10

        def temp_to_y(val: float) -> float:
            return chart_y2 - ((val - y_min) / (y_max - y_min)) * chart_h

        mid_x = time_to_x(now)
        past_coords = [(time_to_x(dt), temp_to_y(v)) for dt, v in hist_pts]
        fut_coords = [(time_to_x(dt), temp_to_y(v)) for dt, v, _ in fut_pts]
        if len(past_coords) >= 2:
            draw.polygon([(past_coords[0][0], chart_y2)] + past_coords + [(past_coords[-1][0], chart_y2)], fill=216)
        if len(fut_coords) >= 2:
            draw.polygon([(fut_coords[0][0], chart_y2)] + fut_coords + [(fut_coords[-1][0], chart_y2)], fill=238)

        for frac in (0.0, 0.5, 1.0):
            gy = chart_y1 + frac * chart_h
            draw.line((chart_x1, gy, chart_x2, gy), fill=185, width=1)
            lbl = f"{int(round(y_max - frac * (y_max - y_min)))}°"
            draw.text((chart_x1 - draw.textlength(lbl, font=f_chart_axis) - 10, gy - 10), lbl, font=f_chart_axis, fill=75)

        rains = [r for _, _, r in fut_pts]
        max_rain = max(rains) if rains else 0.0
        if max_rain > 0.0:
            scale = max(max_rain, 3.0)
            for dt, _, r_mm in fut_pts:
                if r_mm > 0:
                    px = time_to_x(dt)
                    bh = min(chart_h * 0.40, (r_mm / scale) * (chart_h * 0.40))
                    draw.rectangle((px - 4, chart_y2 - bh, px + 4, chart_y2), fill=135)

        if len(past_coords) >= 2:
            draw.line(past_coords, fill=0, width=4, joint="curve")
        if len(fut_coords) >= 2:
            draw.line(fut_coords, fill=0, width=3, joint="curve")

        dy = chart_y1 - 4
        while dy < chart_y2:
            draw.line((mid_x, dy, mid_x, min(chart_y2, dy + 7)), fill=0, width=2)
            dy += 12

        nw = draw.textlength(t["now_upper"], font=f_card_title)
        draw.rounded_rectangle((mid_x - nw / 2 - 8, chart_y1 - 24, mid_x + nw / 2 + 8, chart_y1 - 3), radius=5, fill=0)
        draw.text((mid_x - nw / 2, chart_y1 - 22), t["now_upper"], font=f_card_title, fill=255)
        if outdoor_temp is not None:
            ny = temp_to_y(outdoor_temp)
            draw.ellipse((mid_x - 5, ny - 5, mid_x + 5, ny + 5), fill=255, outline=0, width=3)

        def sample_temp(pts: list[tuple[datetime, float]], target: datetime) -> float | None:
            if not pts:
                return None
            best = min(pts, key=lambda item: abs((item[0] - target).total_seconds()))
            return best[1] if abs((best[0] - target).total_seconds()) <= 4 * 3600 else None

        fut_simple = [(dt, v) for dt, v, _ in fut_pts]
        for h_off in (-18, -12, -6, 6, 12, 18):
            tdt = now + timedelta(hours=h_off)
            val = sample_temp(hist_pts, tdt) if h_off < 0 else sample_temp(fut_simple, tdt)
            if val is None:
                continue
            px, py = time_to_x(tdt), temp_to_y(val)
            draw.ellipse((px - 4, py - 4, px + 4, py + 4), fill=255, outline=0, width=2)
            tlbl = f"{int(round(val))}°"
            tw = draw.textlength(tlbl, font=f_chart_val)
            tx, ty = max(chart_x1, min(chart_x2 - tw, px - tw / 2)), max(chart_y1 + 2, py - 27)
            draw.rounded_rectangle((tx - 2, ty - 1, tx + tw + 2, ty + 19), radius=4, fill=255)
            draw.text((tx, ty), tlbl, font=f_chart_val, fill=0)

        draw.line((chart_x1, chart_y2, chart_x2, chart_y2), fill=0, width=2)
        for h_off in (-24, -16, -8, 0, 8, 16, 24):
            tdt = t_now_snapped + timedelta(hours=h_off)
            px = time_to_x(tdt)
            draw.line((px, chart_y2, px, chart_y2 + 6), fill=0, width=2)
            hlbl = t["now_label"] if h_off == 0 else tdt.strftime("%H:%M")
            fax = f_chart_val if h_off == 0 else f_chart_axis
            hw = draw.textlength(hlbl, font=fax)
            draw.text((max(chart_x1 - 12, min(chart_x2 - hw + 8, px - hw / 2)), chart_y2 + 8), hlbl, font=fax, fill=0 if h_off == 0 else 65)

    # 4. BOTTOM SPLIT: 3-DAY FORECAST (LEFT) + INDOOR CLIMATE (RIGHT)
    draw.line((pad, 650, width - pad, 650), fill=180, width=2)
    draw.text((pad, 664), t["forecast_3d"], font=f_sec_title, fill=70)

    fc_days = data["daily"][1:4] if len(data["daily"]) >= 4 else data["daily"][:3]
    dy1, dy2, d_gap, d_w = 696, 896, 12, 120
    for i, day in enumerate(fc_days):
        dx = pad + i * (d_w + d_gap)
        draw.rounded_rectangle((dx, dy1, dx + d_w, dy2), radius=10, fill=250, outline=120, width=2)
        dt = parse_iso(day.get("datetime"), tz)
        dlbl = f"{t['weekdays_short'][dt.weekday()]} {dt.day}." if dt else f"+{i + 1}d"
        draw.text((dx + (d_w - draw.textlength(dlbl, font=f_day_name)) / 2, dy1 + 10), dlbl, font=f_day_name, fill=0)
        draw_weather_icon(draw, day.get("condition", "cloudy"), dx + d_w / 2, dy1 + 78, size=54)
        hi, lo = fmt_num(day.get("temperature"), 0, "°", lang), fmt_num(day.get("templow"), 0, "°", lang)
        draw.text((dx + (d_w - draw.textlength(hi, font=f_day_hi)) / 2, dy1 + 114), hi, font=f_day_hi, fill=0)
        draw.text((dx + (d_w - draw.textlength(lo, font=f_day_lo)) / 2, dy1 + 144), lo, font=f_day_lo, fill=85)
        pr = float(day.get("precipitation", 0.0) or 0.0)
        rlbl = fmt_num(pr, 1, " mm", lang) if pr >= 0.1 else t["dry"]
        draw.text((dx + (d_w - draw.textlength(rlbl, font=f_day_rain)) / 2, dy1 + 172), rlbl, font=f_day_rain, fill=65)

    rc_x1, rc_x2 = pad + 3 * d_w + 2 * d_gap + 16, width - pad
    draw.text((rc_x1, 664), t["indoor"], font=f_sec_title, fill=70)
    draw.rounded_rectangle((rc_x1, dy1, rc_x2, dy2), radius=10, fill=250, outline=120, width=2)

    for idx, room in enumerate((data.get("indoor") or [])[:6]):
        ry = dy1 + 7 + idx * 31
        if idx > 0:
            draw.line((rc_x1 + 12, ry - 2, rc_x2 - 12, ry - 2), fill=225, width=1)
        draw.text((rc_x1 + 14, ry + 3), room["label"], font=f_room_name, fill=30)
        tt = fmt_num(room["temp"], 1, "°", lang)
        ht = fmt_num(room["hum"], 0, "%", lang)
        draw.text((rc_x2 - 74 - draw.textlength(tt, font=f_room_temp), ry + 2), tt, font=f_room_temp, fill=0)
        draw.text((rc_x2 - 14 - draw.textlength(ht, font=f_room_hum), ry + 3), ht, font=f_room_hum, fill=75)

    return img.point(lambda p: (p // 17) * 17)


def main() -> None:
    parser = argparse.ArgumentParser(description="Render E-Ink weather PNG from Home Assistant")
    parser.add_argument("-o", "--output", default="output/tolino_weather.png")
    parser.add_argument("--config", default=None)
    parser.add_argument("--env", default=None)
    args = parser.parse_args()

    cfg = load_config(args.config)
    env = load_env(args.env)
    data = fetch_weather_data(cfg, env)
    img = render_weather_image(data, cfg)
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, format="PNG", optimize=True)
    print(f"Rendered {out}")


if __name__ == "__main__":
    main()
