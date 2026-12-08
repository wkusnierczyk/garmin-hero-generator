"""The test card a layout's preview is filled with: a grid, a ring, an arrow to 12, the number."""

from __future__ import annotations

from PIL import Image, ImageDraw, ImageFont

from .devices import Device


def test_card(device: Device, number: int) -> Image.Image:
    w, h = device.display_size
    image = Image.new("RGB", (w, h), "black")
    draw = ImageDraw.Draw(image)
    for x in range(0, w, 32):
        draw.line([(x, 0), (x, h - 1)], fill=(60, 60, 60))
    for y in range(0, h, 32):
        draw.line([(0, y), (w - 1, y)], fill=(60, 60, 60))
    cx, cy, r = w / 2, h / 2, device.display_radius
    ring = r - 3 + 1.5  # a 3 px ring centred on radius r - 3
    draw.ellipse([cx - ring, cy - ring, cx + ring, cy + ring], outline=(0, 255, 0), width=3)
    tip = cy - 0.87 * r
    draw.line([(cx, cy), (cx, tip + 20)], fill="white", width=4)
    draw.polygon([(cx, tip), (cx - 12, tip + 24), (cx + 12, tip + 24)], fill="white")
    font = ImageFont.load_default(size=int(0.5 * r))
    draw.text((cx, cy + 0.45 * r), str(number), fill=(255, 0, 255), font=font, anchor="mm")
    return image


test_card.__test__ = False  # not a pytest test, whatever its name
