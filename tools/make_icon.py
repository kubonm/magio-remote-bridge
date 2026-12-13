"""Generate the app icon (magenta tile, white T with two dots) as .ico + .png."""
import os, sys
from PIL import Image, ImageDraw

MAGENTA = (226, 0, 116, 255)
WHITE = (255, 255, 255, 255)


def draw(size, active=True):
    s = size * 4                                   # supersample for smooth edges
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    bg = MAGENTA if active else (128, 128, 128, 255)
    d.rounded_rectangle((0, 0, s - 1, s - 1), radius=int(s * 0.22), fill=bg)
    u = s / 16.0
    # T: top bar + stem
    d.rectangle((3.2 * u, 3.4 * u, 12.8 * u, 5.4 * u), fill=WHITE)
    d.rectangle((7.0 * u, 3.4 * u, 9.0 * u, 13.0 * u), fill=WHITE)
    # two dots left and right below the bar
    for cx in (3.9 * u, 12.1 * u):
        d.rectangle((cx - 0.9 * u, 7.0 * u, cx + 0.9 * u, 8.8 * u), fill=WHITE)
    return img.resize((size, size), Image.LANCZOS)


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "."
    os.makedirs(out, exist_ok=True)
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    big = draw(256)
    big.save(os.path.join(out, "app.ico"), sizes=[(x, x) for x in sizes])
    big.save(os.path.join(out, "app.png"))
    draw(64, active=False).save(os.path.join(out, "app_inactive.png"))
    print("icons written to", out)
