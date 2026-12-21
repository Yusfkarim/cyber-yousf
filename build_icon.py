# PERMANENT ICON - owner-chosen 2026-12-16 (Anonymous mask, green circuits).
# Source of truth: app/icon-source.png (512x512). This script ONLY resizes it
# into the Android mipmap densities. NEVER draw/generate a different icon and
# NEVER remove this icon in any version - explicit owner instruction:
# "make this its icon in every version, do not remove it".
import os
from PIL import Image

SRC = "app/icon-source.png"
DENSITIES = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}
img = Image.open(SRC).convert("RGB")
for name, size in DENSITIES.items():
    d = f"app/res/mipmap-{name}"
    os.makedirs(d, exist_ok=True)
    img.resize((size, size), Image.LANCZOS).save(f"{d}/ic_launcher.png")
print("permanent owner icon installed at all densities from", SRC)
