"""Draws the PWA icons (deterministic, no network): a white heart on the brand green.

Run: python3 scripts/make-icons.py   (writes public/icons/*.png; commit the result)
"""
from PIL import Image, ImageDraw

GREEN, WHITE = (31, 111, 74, 255), (255, 255, 255, 255)


def heart(d: ImageDraw.ImageDraw, size: int, scale: float) -> None:
    c, r = size / 2, size * scale
    d.ellipse([c - r, c - r * 0.9, c, c + r * 0.1], fill=WHITE)
    d.ellipse([c, c - r * 0.9, c + r, c + r * 0.1], fill=WHITE)
    d.polygon([(c - r * 0.97, c - r * 0.25), (c + r * 0.97, c - r * 0.25), (c, c + r * 1.05)], fill=WHITE)


for name, size, maskable in (("icon-192", 192, False), ("icon-512", 512, False), ("icon-maskable-512", 512, True)):
    img = Image.new("RGBA", (size, size), GREEN if maskable else (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if not maskable:
        d.rounded_rectangle([0, 0, size - 1, size - 1], radius=size * 0.22, fill=GREEN)
    heart(d, size, 0.22 if maskable else 0.28)  # maskable keeps the mark inside the 80% safe zone
    img.save(f"public/icons/{name}.png", optimize=True)
print("icons written")
