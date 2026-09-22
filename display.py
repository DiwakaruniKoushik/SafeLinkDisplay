#!/usr/bin/env python3

import os
import time
import math
import threading
import subprocess
import requests
from datetime import datetime
from PIL import Image, ImageDraw, ImageFont


def atomic_save(img, filename):
    """Write to a temp file then rename, so readers never see a partial PNG."""
    tmp = filename + ".tmp"
    img.save(tmp, format="PNG")
    os.replace(tmp, filename)

DISPLAY_DIR = os.path.expanduser("~/SafeLinkDisplay/Images")
SLIDES_DIR = "/tmp/safelink_slides"

# So this works when launched over plain SSH (no manual `export DISPLAY=:0`
# needed each session). Only takes effect if these aren't already set.
os.environ.setdefault("DISPLAY", ":0")
os.environ.setdefault("XAUTHORITY", os.path.expanduser("~/.Xauthority"))

WIDTH = 1920
HEIGHT = 1080

# How long each top / bottom-left photo stays up before advancing
IMAGE_SECONDS = 5

# How often the composite frame is rebuilt on disk (controls clock smoothness)
COMPOSE_SECONDS = 1

LAT = 47.6062
LON = -122.3321

if os.name == "nt":
    FONT_DIR = r"C:\Windows\Fonts"
else:
    FONT_DIR = "/usr/share/fonts/truetype/dejavu"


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
# CLOCK  (still rendered full-size, then scaled down when composited)
# ---------------------------------------------------------

def create_clock():
    filename = os.path.join(SLIDES_DIR, "clock.png")

    img = Image.new("RGB", (WIDTH, HEIGHT), (5, 15, 25))
    draw = ImageDraw.Draw(img)

    now = datetime.now()

    cx = WIDTH // 2
    cy = 380
    radius = 260

    # Analog face occupies the top portion (y ~120-640); the digital text
    # block below starts at y=700, so the two never overlap.
    draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), outline="white", width=8)

    for hour in range(12):
        angle = math.radians(hour * 30 - 90)
        x1 = cx + int(math.cos(angle) * (radius - 30))
        y1 = cy + int(math.sin(angle) * (radius - 30))
        x2 = cx + int(math.cos(angle) * (radius - 5))
        y2 = cy + int(math.sin(angle) * (radius - 5))
        draw.line((x1, y1, x2, y2), fill="white", width=8)

    hour = now.hour % 12
    minute = now.minute
    second = now.second

    hour_angle = math.radians((hour + minute / 60) * 30 - 90)
    minute_angle = math.radians((minute + second / 60) * 6 - 90)
    second_angle = math.radians(second * 6 - 90)

    x = cx + int(math.cos(hour_angle) * 145)
    y = cy + int(math.sin(hour_angle) * 145)
    draw.line((cx, cy, x, y), fill="white", width=18)

    x = cx + int(math.cos(minute_angle) * 200)
    y = cy + int(math.sin(minute_angle) * 200)
    draw.line((cx, cy, x, y), fill="white", width=12)

    x = cx + int(math.cos(second_angle) * 215)
    y = cy + int(math.sin(second_angle) * 215)
    draw.line((cx, cy, x, y), fill="white", width=5)

    draw.ellipse((cx - 15, cy - 15, cx + 15, cy + 15), fill="white")

    center_text(draw, "TODAY", 30, font(40, True))

    time_text = now.strftime("%I:%M:%S %p").lstrip("0")
    center_text(draw, time_text, 700, font(110, True))
    center_text(draw, now.strftime("%A"), 860, font(60, True))
    center_text(draw, now.strftime("%B %d, %Y"), 950, font(45))

    atomic_save(img, filename)


# ---------------------------------------------------------
# WEATHER (still rendered full-size, then scaled down when composited)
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

    img = Image.new("RGB", (WIDTH, HEIGHT), (5, 15, 25))
    draw = ImageDraw.Draw(img)

    center_text(draw, "SEATTLE", 150, font(70, True))
    temp = f"{weather_data['temperature']}\u00b0{weather_data['unit']}"
    center_text(draw, temp, 300, font(180, True))
    center_text(draw, weather_data["condition"], 550, font(65))
    center_text(draw, datetime.now().strftime("Updated %I:%M %p").lstrip("0"), 700, font(35))

    atomic_save(img, filename)


# ---------------------------------------------------------
# IMAGE HELPERS
# ---------------------------------------------------------

def load_display_images():
    images = []
    if os.path.isdir(DISPLAY_DIR):
        for file in sorted(os.listdir(DISPLAY_DIR)):
            if file.lower().endswith((".jpg", ".jpeg", ".png")):
                images.append(os.path.join(DISPLAY_DIR, file))
    return images


def fit_cover(img, target_w, target_h):
    """Resize+crop img to exactly fill (target_w, target_h) without distorting it."""
    src_w, src_h = img.size
    src_ratio = src_w / src_h
    target_ratio = target_w / target_h

    if src_ratio > target_ratio:
        new_h = target_h
        new_w = int(new_h * src_ratio)
    else:
        new_w = target_w
        new_h = int(new_w / src_ratio)

    resized = img.resize((new_w, new_h), Image.LANCZOS)

    left = (new_w - target_w) // 2
    top = (new_h - target_h) // 2
    return resized.crop((left, top, left + target_w, top + target_h))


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

TOP_H = HEIGHT // 2
BOTTOM_H = HEIGHT - TOP_H
COL_W = WIDTH // 3

# Cache decoded/resized photo tiles per slot so we only re-decode from disk
# when the selected photo actually changes for that slot (photos rotate every
# IMAGE_SECONDS, but compose_frame runs every COMPOSE_SECONDS) -- avoids
# re-decoding large source photos every second, which was heavy enough to
# OOM on the Pi.
_photo_tile_cache = {}


def load_photo_tile(slot_name, path, slot_w, slot_h, scale):
    cached = _photo_tile_cache.get(slot_name)
    if cached is not None and cached[0] == path:
        return cached[1]

    tile = Image.new("RGB", (slot_w, slot_h), (0, 0, 0))
    fitted = fit_contain(
        Image.open(path).convert("RGB"),
        int(slot_w * scale), int(slot_h * scale),
    )
    fx = (slot_w - fitted.width) // 2
    fy = (slot_h - fitted.height) // 2
    tile.paste(fitted, (fx, fy))

    _photo_tile_cache[slot_name] = (path, tile)
    return tile


def compose_frame():
    images = load_display_images()
    canvas = Image.new("RGB", (WIDTH, HEIGHT), (0, 0, 0))

    # --- Top half: Image 1 (on black, scaled to 80%)  /  Bottom-left third: Image 2 ---
    if images:
        n = len(images)
        idx1 = int(time.time() // IMAGE_SECONDS) % n
        idx2 = (idx1 + 1) % n

        top_img = load_photo_tile("top", images[idx1], WIDTH, TOP_H, 0.8)
        bl_img = load_photo_tile("bl", images[idx2], COL_W, BOTTOM_H, 0.5)
    else:
        top_img = placeholder("No images found", WIDTH, TOP_H)
        bl_img = placeholder("No images found", COL_W, BOTTOM_H)

    canvas.paste(top_img, (0, 0))
    canvas.paste(bl_img, (0, TOP_H))

    # --- Bottom-middle third: Clock ---
    clock_img = Image.open(os.path.join(SLIDES_DIR, "clock.png")).convert("RGB")
    clock_img = clock_img.resize((COL_W, BOTTOM_H), Image.LANCZOS)
    canvas.paste(clock_img, (COL_W, TOP_H))

    # --- Bottom-right third: Weather ---
    weather_img = Image.open(os.path.join(SLIDES_DIR, "weather.png")).convert("RGB")
    weather_img = weather_img.resize((COL_W, BOTTOM_H), Image.LANCZOS)
    canvas.paste(weather_img, (COL_W * 2, TOP_H))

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