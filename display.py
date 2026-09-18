#!/usr/bin/env python3

import os
import time
import math
import threading
import subprocess
import requests
from datetime import datetime
from PIL import Image, ImageDraw, ImageFont

DISPLAY_DIR = os.path.expanduser("~/SafeLinkDisplay/Images")
SLIDES_DIR = "/tmp/safelink_slides"

WIDTH = 1920
HEIGHT = 1080

IMAGE_SECONDS = 5
CLOCK_SECONDS = 15
WEATHER_SECONDS = 15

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


def center_text(draw, text, y, f, fill="white"):
    box = draw.textbbox((0, 0), text, font=f)
    x = (WIDTH - (box[2] - box[0])) // 2
    draw.text((x, y), text, font=f, fill=fill)


# ---------------------------------------------------------
# CLOCK
# ---------------------------------------------------------

def create_clock():
    filename = os.path.join(SLIDES_DIR, "clock.png")

    img = Image.new("RGB", (WIDTH, HEIGHT), (5, 15, 25))
    draw = ImageDraw.Draw(img)

    now = datetime.now()

    # Analog clock
    cx = 600
    cy = 500
    radius = 300

    # Clock face
    draw.ellipse(
        (cx-radius, cy-radius, cx+radius, cy+radius),
        outline="white",
        width=8
    )

    # Hour marks
    for hour in range(12):
        angle = math.radians(hour * 30 - 90)

        x1 = cx + int(math.cos(angle) * (radius - 30))
        y1 = cy + int(math.sin(angle) * (radius - 30))

        x2 = cx + int(math.cos(angle) * (radius - 5))
        y2 = cy + int(math.sin(angle) * (radius - 5))

        draw.line((x1, y1, x2, y2), fill="white", width=8)

    # Hands
    hour = now.hour % 12
    minute = now.minute
    second = now.second

    hour_angle = math.radians((hour + minute / 60) * 30 - 90)
    minute_angle = math.radians((minute + second / 60) * 6 - 90)
    second_angle = math.radians(second * 6 - 90)

    # Hour hand
    x = cx + int(math.cos(hour_angle) * 170)
    y = cy + int(math.sin(hour_angle) * 170)
    draw.line((cx, cy, x, y), fill="white", width=18)

    # Minute hand
    x = cx + int(math.cos(minute_angle) * 230)
    y = cy + int(math.sin(minute_angle) * 230)
    draw.line((cx, cy, x, y), fill="white", width=12)

    # Second hand
    x = cx + int(math.cos(second_angle) * 250)
    y = cy + int(math.sin(second_angle) * 250)
    draw.line((cx, cy, x, y), fill="white", width=5)

    # Center
    draw.ellipse(
        (cx-15, cy-15, cx+15, cy+15),
        fill="white"
    )

    # Digital time
    time_text = now.strftime("%I:%M:%S %p").lstrip("0")

    center_text(
        draw,
        time_text,
        270,
        font(110, True)
    )

    # Day
    center_text(
        draw,
        now.strftime("%A"),
        650,
        font(65, True)
    )

    # Date
    center_text(
        draw,
        now.strftime("%B %d, %Y"),
        740,
        font(50)
    )

    # "Today"
    center_text(
        draw,
        "TODAY",
        120,
        font(40, True)
    )

    img.save(filename)


# ---------------------------------------------------------
# WEATHER
# ---------------------------------------------------------

weather_data = {
    "temperature": "--",
    "unit": "F",
    "condition": "Loading weather..."
}


def get_weather():

    global weather_data

    headers = {
        "User-Agent": "SafeLink-Innovations-Display/1.0"
    }

    try:

        url = f"https://api.weather.gov/points/{LAT},{LON}"

        r = requests.get(
            url,
            headers=headers,
            timeout=10
        )

        r.raise_for_status()

        point = r.json()

        forecast_url = point["properties"]["forecast"]

        r = requests.get(
            forecast_url,
            headers=headers,
            timeout=10
        )

        r.raise_for_status()

        periods = r.json()["properties"]["periods"]

        current = periods[0]

        weather_data = {
            "temperature": current["temperature"],
            "unit": current["temperatureUnit"],
            "condition": current["shortForecast"]
        }

        print("Weather updated:", weather_data)

    except Exception as e:

        print("Weather error:", e)


def create_weather():

    filename = os.path.join(SLIDES_DIR, "weather.png")

    img = Image.new(
        "RGB",
        (WIDTH, HEIGHT),
        (5, 15, 25)
    )

    draw = ImageDraw.Draw(img)

    center_text(
        draw,
        "SEATTLE",
        150,
        font(70, True)
    )

    temp = f"{weather_data['temperature']}°{weather_data['unit']}"

    center_text(
        draw,
        temp,
        300,
        font(180, True)
    )

    center_text(
        draw,
        weather_data["condition"],
        550,
        font(65)
    )

    center_text(
        draw,
        datetime.now().strftime(
            "Updated %I:%M %p"
        ).lstrip("0"),
        700,
        font(35)
    )

    img.save(filename)


# ---------------------------------------------------------
# BACKGROUND CLOCK UPDATER
# ---------------------------------------------------------

def clock_updater():

    while True:

        create_clock()

        # Update every second
        time.sleep(1)


# ---------------------------------------------------------
# WEATHER UPDATER
# ---------------------------------------------------------

def weather_updater():

    while True:

        get_weather()
        create_weather()

        # Refresh weather every 10 minutes
        time.sleep(600)


# ---------------------------------------------------------
# MAIN
# ---------------------------------------------------------

def main():

    os.makedirs(SLIDES_DIR, exist_ok=True)

    # Create initial screens
    create_clock()
    get_weather()
    create_weather()

    # Start background clock
    threading.Thread(
        target=clock_updater,
        daemon=True
    ).start()

    # Start weather updater
    threading.Thread(
        target=weather_updater,
        daemon=True
    ).start()

    # Build slideshow list
    images = []

    # Your images
    for file in sorted(os.listdir(DISPLAY_DIR)):

        path = os.path.join(DISPLAY_DIR, file)

        if file.lower().endswith(
            (".jpg", ".jpeg", ".png")
        ):

            images.append(path)

    # Clock appears 3 times = 15 seconds
    images += [
        os.path.join(SLIDES_DIR, "clock.png"),
        os.path.join(SLIDES_DIR, "clock.png"),
        os.path.join(SLIDES_DIR, "clock.png")
    ]

    # Weather appears 3 times = 15 seconds
    images += [
        os.path.join(SLIDES_DIR, "weather.png"),
        os.path.join(SLIDES_DIR, "weather.png"),
        os.path.join(SLIDES_DIR, "weather.png")
    ]

    print()
    print("SafeLink display starting...")
    print()
    print("Images:")

    for image in images:
        print(" ", image)

    print()
    print("Press Ctrl+C to exit.")

    while True:
        # ONE feh process
        subprocess.run([
            "feh",
            "--fullscreen",
            "--hide-pointer",
            "--hide-menubar",
            "--slideshow-delay", str(IMAGE_SECONDS),
            *images
        ]) 


if __name__ == "__main__":
    main()