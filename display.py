#!/usr/bin/env python3

import os
import time
import math
import threading
import subprocess
import requests
from datetime import datetime
from functools import lru_cache
from PIL import Image, ImageDraw, ImageFont


def atomic_save(img, filename):
    """Write to a temp file then rename, so readers never see a partial PNG."""
    tmp = filename + ".tmp"
    img.save(tmp, format="PNG")
    os.replace(tmp, filename)

DISPLAY_DIR = os.path.expanduser("~/SafeLinkDisplay/Images")
SLIDES_DIR = "/tmp/safelink_slides"

# Fixed logos for the top and bottom-left panels (no longer a rotating slideshow)
TOP_LOGO_PATH = os.path.join(DISPLAY_DIR, "safe-link-logo-final.png")
BL_LOGO_PATH = os.path.join(DISPLAY_DIR, "safelink_innovations_logo.jpg")

# So this works when launched over plain SSH (no manual `export DISPLAY=:0`
# needed each session). Only takes effect if these aren't already set.
os.environ.setdefault("DISPLAY", ":0")
os.environ.setdefault("XAUTHORITY", os.path.expanduser("~/.Xauthority"))

WIDTH = 1920
HEIGHT = 1080

TOP_H = HEIGHT // 2
BOTTOM_H = HEIGHT - TOP_H
COL_W = WIDTH // 3

# How often the composite frame is rebuilt on disk (controls clock smoothness)
COMPOSE_SECONDS = 1

LAT = 47.6062
LON = -122.3321

if os.name == "nt":
    FONT_DIR = r"C:\Windows\Fonts"
else:
    FONT_DIR = "/usr/share/fonts/truetype/dejavu"


@lru_cache(maxsize=None)
def font(size, bold=False):
    name = "arialbd.ttf" if bold else "arial.ttf"
    if os.name != "nt":
        name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    return ImageFont.truetype(os.path.join(FONT_DIR, name), size)


def center_text(draw, text, y, f, fill="white", canvas_width=WIDTH):
    box = draw.textbbox((0, 0), text, font=f)
    x = (canvas_width - (box[2] - box[0])) // 2
    draw.text((x, y), text, font=f, fill=fill)


# ---------------------------------------------------------
# CLOCK  (rendered directly at its final tile size -- COL_W x BOTTOM_H --
# instead of a full 1920x1080 canvas, since that's ~6x more pixels/memory
# than the tile it ends up composited into)
# ---------------------------------------------------------

def create_clock():
    filename = os.path.join(SLIDES_DIR, "clock.png")

    img = Image.new("RGB", (COL_W, BOTTOM_H), (0, 0, 0))
    draw = ImageDraw.Draw(img)

    now = datetime.now()

    cx = COL_W // 2
    cy = 190
    radius = 140

    # Analog face occupies the top portion; the digital text block below
    # starts well clear of the circle so the two never overlap.
    draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), outline="white", width=5)

    for hour in range(12):
        angle = math.radians(hour * 30 - 90)
        x1 = cx + int(math.cos(angle) * (radius - 16))
        y1 = cy + int(math.sin(angle) * (radius - 16))
        x2 = cx + int(math.cos(angle) * (radius - 4))
        y2 = cy + int(math.sin(angle) * (radius - 4))
        draw.line((x1, y1, x2, y2), fill="white", width=4)

    hour = now.hour % 12
    minute = now.minute
    second = now.second

    hour_angle = math.radians((hour + minute / 60) * 30 - 90)
    minute_angle = math.radians((minute + second / 60) * 6 - 90)
    second_angle = math.radians(second * 6 - 90)

    x = cx + int(math.cos(hour_angle) * 75)
    y = cy + int(math.sin(hour_angle) * 75)
    draw.line((cx, cy, x, y), fill="white", width=8)

    x = cx + int(math.cos(minute_angle) * 105)
    y = cy + int(math.sin(minute_angle) * 105)
    draw.line((cx, cy, x, y), fill="white", width=5)
    """
    x = cx + int(math.cos(second_angle) * 118)
    y = cy + int(math.sin(second_angle) * 118)
    draw.line((cx, cy, x, y), fill="white", width=2)
    """
    draw.ellipse((cx - 7, cy - 7, cx + 7, cy + 7), fill="white")

    center_text(draw, "TODAY", 8, font(22, True), canvas_width=COL_W)

    # time_text = now.strftime("%I:%M:%S %p").lstrip("0")
    time_text = now.strftime("%I:%M %p").lstrip("0")
    center_text(draw, time_text, 345, font(46, True), canvas_width=COL_W)
    center_text(draw, now.strftime("%A"), 400, font(26, True), canvas_width=COL_W)
    center_text(draw, now.strftime("%B %d, %Y"), 435, font(20), canvas_width=COL_W)

    atomic_save(img, filename)


# ---------------------------------------------------------
# WEATHER (rendered directly at its final tile size -- COL_W x BOTTOM_H)
# ---------------------------------------------------------

weather_data = {"temperature": "--", "unit": "F", "condition": "Loading weather..."}


def get_weather():
    global weather_data
    headers = {"User-Agent": "SafeLink-Innovations-Display/1.0"}
    try:
        url = f"https://api.weather.gov/points/{LAT},{LON}"
        r = requests.get(url, headers=headers, timeout=10)
        r.raise_for_status()
        point = r.json()
        forecast_url = point["properties"]["forecast"]
        r = requests.get(forecast_url, headers=headers, timeout=10)
        r.raise_for_status()
        periods = r.json()["properties"]["periods"]
        current = periods[0]
        weather_data = {
            "temperature": current["temperature"],
            "unit": current["temperatureUnit"],
            "condition": current["shortForecast"],
        }
        print("Weather updated:", weather_data)
    except Exception as e:
        print("Weather error:", e)


def create_weather():
    filename = os.path.join(SLIDES_DIR, "weather.png")

    img = Image.new("RGB", (COL_W, BOTTOM_H), (0, 0, 0))
    draw = ImageDraw.Draw(img)

    center_text(draw, "SEATTLE", 40, font(34, True), canvas_width=COL_W)
    temp = f"{weather_data['temperature']}\u00b0{weather_data['unit']}"
    center_text(draw, temp, 110, font(100, True), canvas_width=COL_W)
    center_text(draw, weather_data["condition"], 250, font(28), canvas_width=COL_W)
    center_text(draw, datetime.now().strftime("Updated %I:%M %p").lstrip("0"), 310, font(18), canvas_width=COL_W)

    atomic_save(img, filename)


# ---------------------------------------------------------
# IMAGE HELPERS
# ---------------------------------------------------------

def fit_contain(img, target_w, target_h):
    """Resize img to fit entirely within (target_w, target_h), preserving aspect ratio (no cropping)."""
    src_w, src_h = img.size
    scale = min(target_w / src_w, target_h / src_h)
    new_w = max(1, int(src_w * scale))
    new_h = max(1, int(src_h * scale))
    return img.resize((new_w, new_h), Image.LANCZOS)


def placeholder(text, w, h):
    img = Image.new("RGB", (w, h), (20, 20, 20))
    draw = ImageDraw.Draw(img)
    center_text(draw, text, h // 2 - 20, font(min(40, h // 6)), canvas_width=w)
    return img


# ---------------------------------------------------------
# COMPOSITE FRAME
# ---------------------------------------------------------

# Cache decoded/resized logo tiles per slot so they're only ever decoded once
# (the logos are fixed, not a rotating slideshow) instead of every time
# compose_frame runs every COMPOSE_SECONDS.
_photo_tile_cache = {}


def load_photo_tile(slot_name, path, slot_w, slot_h, scale):
    cached = _photo_tile_cache.get(slot_name)
    if cached is not None and cached[0] == path:
        return cached[1]

    target_w = int(slot_w * scale)
    target_h = int(slot_h * scale)

    src = Image.open(path)
    # Ask libjpeg to decode at a reduced scale directly (no-op for non-JPEG
    # formats). A full-res photo can be tens of MB once decoded to raw
    # pixels; draft mode avoids ever materializing that on a low-RAM Pi.
    src.draft("RGB", (target_w, target_h))

    if src.mode in ("RGBA", "LA", "P"):
        src = src.convert("RGBA")
        # Composite onto black ourselves -- a plain .convert("RGB") would
        # just discard the alpha channel and expose whatever raw color sits
        # under the "transparent" pixels (often white), not black.
        opaque = Image.new("RGBA", src.size, (0, 0, 0, 255))
        opaque.alpha_composite(src)
        src = opaque.convert("RGB")
    else:
        src = src.convert("RGB")

    tile = Image.new("RGB", (slot_w, slot_h), (0, 0, 0))
    fitted = fit_contain(src, target_w, target_h)
    fx = (slot_w - fitted.width) // 2
    fy = (slot_h - fitted.height) // 2
    tile.paste(fitted, (fx, fy))

    _photo_tile_cache[slot_name] = (path, tile)
    return tile


def compose_frame():
    canvas = Image.new("RGB", (WIDTH, HEIGHT), (0, 0, 0))

    # --- Top half: SafeLink logo (on black, scaled to 80%) ---
    try:
        top_img = load_photo_tile("top", TOP_LOGO_PATH, WIDTH, TOP_H, 0.8)
    except Exception:
        top_img = placeholder("Logo not found", WIDTH, TOP_H)

    # --- Bottom-left third: SafeLink Innovations logo (on black, scaled to 50%) ---
    try:
        bl_img = load_photo_tile("bl", BL_LOGO_PATH, COL_W, BOTTOM_H, 0.5)
    except Exception:
        bl_img = placeholder("Logo not found", COL_W, BOTTOM_H)

    canvas.paste(top_img, (0, 0))
    canvas.paste(bl_img, (0, TOP_H))

    # --- Bottom-middle third: Clock (already rendered at COL_W x BOTTOM_H) ---
    clock_img = Image.open(os.path.join(SLIDES_DIR, "clock.png")).convert("RGB")
    canvas.paste(clock_img, (COL_W, TOP_H))

    # --- Bottom-right third: Weather (already rendered at COL_W x BOTTOM_H) ---
    weather_img = Image.open(os.path.join(SLIDES_DIR, "weather.png")).convert("RGB")
    canvas.paste(weather_img, (COL_W * 2, TOP_H))

    canvas = canvas.transpose(Image.ROTATE_180)

    atomic_save(canvas, os.path.join(SLIDES_DIR, "composite.png"))


# ---------------------------------------------------------
# BACKGROUND UPDATERS
# ---------------------------------------------------------

def clock_updater():
    while True:
        try:
            create_clock()
        except Exception as e:
            print("Clock update error:", e)
        time.sleep(1)


def weather_updater():
    while True:
        try:
            get_weather()
            create_weather()
        except Exception as e:
            print("Weather update error:", e)
        time.sleep(600)


def compose_updater():
    while True:
        try:
            compose_frame()
        except Exception as e:
            print("Compose error:", e)
        time.sleep(COMPOSE_SECONDS)


# ---------------------------------------------------------
# MAIN
# ---------------------------------------------------------

def main():
    os.makedirs(SLIDES_DIR, exist_ok=True)

    # Create initial frames before feh launches
    create_clock()
    get_weather()
    create_weather()
    compose_frame()

    threading.Thread(target=clock_updater, daemon=True).start()
    threading.Thread(target=weather_updater, daemon=True).start()
    threading.Thread(target=compose_updater, daemon=True).start()

    composite_path = os.path.join(SLIDES_DIR, "composite.png")

    print()
    print("SafeLink split-screen display starting...")
    print("Composite frame:", composite_path)
    print("Press Ctrl+C to exit.")
    print()

    while True:
        # Single, continuously-overwritten file -> --reload is the right tool
        # here (unlike the old multi-file slideshow list, there's no duplicate
        # filename to confuse feh's internal state).
        subprocess.run([
            "feh",
            "--fullscreen",
            "--hide-pointer",
            "--reload", "1",
            composite_path
        ])


if __name__ == "__main__":
    main()