"""Shared helpers for Tolino E-Ink Home Assistant renderers."""

from __future__ import annotations

import json
import os
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import yaml
from PIL import ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parent.parent


def load_env(env_path: str | Path | None = None) -> dict[str, str]:
    path = Path(env_path) if env_path else (REPO_ROOT / ".env")
    env: dict[str, str] = {}
    if path.exists():
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    for key in ("HA_URL", "HA_TOKEN", "HA_ADMIN_TOKEN"):
        if key in os.environ:
            env[key] = os.environ[key]
    if "HA_TOKEN" not in env and "HA_ADMIN_TOKEN" in env:
        env["HA_TOKEN"] = env["HA_ADMIN_TOKEN"]
    return env


def load_config(config_path: str | Path | None = None) -> dict[str, Any]:
    path = Path(config_path) if config_path else (REPO_ROOT / "config.yaml")
    if not path.exists():
        path = REPO_ROOT / "config.example.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def ha_request(ha_url: str, token: str, path: str, payload: dict[str, Any] | None = None, timeout: int = 25) -> Any:
    url = f"{ha_url.rstrip('/')}{path}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        method="POST" if payload is not None else "GET",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def font_path(cfg: dict[str, Any], weight: str) -> str:
    font_dir = Path(cfg.get("display", {}).get("font_dir", "/usr/share/fonts/truetype/noto"))
    return str(font_dir / f"NotoSans-{weight}.ttf")


def float_state(state_obj: dict[str, Any] | None) -> float | None:
    if not state_obj:
        return None
    try:
        return float(state_obj["state"])
    except (ValueError, TypeError, KeyError):
        return None


def bool_state(state_obj: dict[str, Any] | None) -> bool | None:
    if not state_obj:
        return None
    val = str(state_obj.get("state", "")).lower()
    if val == "on":
        return True
    if val == "off":
        return False
    return None


def parse_iso(ts: str | None, tz: ZoneInfo) -> datetime | None:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(tz)
    except ValueError:
        return None


def fmt_num(val: float | None, decimals: int = 1, suffix: str = "", lang: str = "de", signed: bool = False) -> str:
    if val is None:
        return "–"
    prefix = "+" if (signed and val > 0) else ""
    out = f"{prefix}{val:.{decimals}f}"
    if lang == "de":
        out = out.replace(".", ",")
    return out + suffix


def wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_width: float) -> list[str]:
    words = text.split()
    lines: list[str] = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip()
        if draw.textlength(cand, font=font) <= max_width or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines
