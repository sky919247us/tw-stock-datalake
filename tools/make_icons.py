"""由與 site/icon.svg 相同的幾何產生 PNG 圖示（Pillow，4 倍超取樣）。
python tools/make_icons.py"""
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

OUT = Path(__file__).resolve().parents[1] / "site"
S = 4 * 512  # 超取樣畫布
k = S / 512


def hexrgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def diag_gradient(size, c1, c2):
    a, b = hexrgb(c1), hexrgb(c2)
    v = Image.linear_gradient("L").resize((size, size))          # 上→下
    h = v.transpose(Image.Transpose.ROTATE_90)                    # 左→右
    g = ImageChops.add(v, h, scale=2.0)                           # (x+y)/2：左上→右下
    return Image.composite(Image.new("RGB", (size, size), b), Image.new("RGB", (size, size), a), g)


def render(rounded: bool) -> Image.Image:
    img = diag_gradient(S, "#1E3A8A", "#4C1D95").convert("RGBA")
    d = ImageDraw.Draw(img)
    pts = [(118, 350), (204, 268), (274, 312), (380, 184)]
    pts = [(x * k, y * k) for x, y in pts]
    w = int(40 * k)
    gold = hexrgb("#F5C542")
    d.line(pts, fill=gold, width=w, joint="curve")
    r = w / 2
    for x, y in (pts[0], pts[-1]):
        d.ellipse([x - r, y - r, x + r, y + r], fill=gold)
    cx, cy = pts[-1]
    R, ring = 34 * k, 10 * k
    d.ellipse([cx - R - ring / 2, cy - R - ring / 2, cx + R + ring / 2, cy + R + ring / 2], fill=(255, 255, 255))
    d.ellipse([cx - R + ring / 2, cy - R + ring / 2, cx + R - ring / 2, cy + R - ring / 2], fill=hexrgb("#22D3EE"))
    if rounded:
        mask = Image.new("L", (S, S), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, S - 1, S - 1], radius=int(112 * k), fill=255)
        img.putalpha(mask)
    return img


def main():
    full = render(rounded=False)   # 滿版：給 iOS / Android maskable（系統自己套圓角）
    round_ = render(rounded=True)  # 圓角：給瀏覽器分頁
    for size, im, name in [(180, full, "apple-touch-icon.png"), (192, full, "icon-192.png"),
                           (512, full, "icon-512.png"), (32, round_, "favicon-32.png")]:
        im.resize((size, size), Image.LANCZOS).save(OUT / name)
        print("寫入", name)


if __name__ == "__main__":
    main()
