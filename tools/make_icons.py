"""由 tools/icon_source.webp 產生網站與 App 圖示。
- 以四角做 flood fill 去除黑色背景（不會誤刪圖內深藍色）
- 裁到圓角方塊邊界，讓圖示滿版
- 透明圓角版：favicon.ico、favicon-32.png、icon.png（網頁標題用）
- 滿版不透明版（四角補上鄰近底色）：apple-touch-icon.png、icon-192/512.png（maskable，系統自己套遮罩）
python tools/make_icons.py"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "tools" / "icon_source.webp"
OUT = ROOT / "site"
KEY = (255, 0, 255)


def remove_black_bg(im: Image.Image) -> Image.Image:
    rgb = im.convert("RGB")
    w, h = rgb.size
    for corner in [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)]:
        ImageDraw.floodfill(rgb, corner, KEY, thresh=60)
    alpha = Image.eval(rgb.convert("RGB").point(lambda v: v).split()[1], lambda v: 0)  # 先全 0
    px, ap = rgb.load(), alpha.load()
    for y in range(h):
        for x in range(w):
            ap[x, y] = 0 if px[x, y] == KEY else 255
    alpha = alpha.filter(ImageFilter.GaussianBlur(1.2))  # 邊緣柔化
    out = im.convert("RGBA")
    out.putalpha(alpha)
    return out


def main():
    src = Image.open(SRC)
    rgba = remove_black_bg(src)
    box = rgba.getchannel("A").point(lambda v: 255 if v > 128 else 0).getbbox()
    art = rgba.crop(box)
    side = max(art.size)
    sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    sq.paste(art, ((side - art.width) // 2, (side - art.height) // 2), art)
    sq = sq.resize((1024, 1024), Image.LANCZOS)

    # 滿版：四角用深藍單色墊底（手機系統套圓角遮罩時四角本來就會被切掉）
    bg = Image.new("RGBA", sq.size, (10, 28, 130, 255))
    full = bg.copy()
    full.alpha_composite(sq)
    full = full.convert("RGB")

    for size, name in [(180, "apple-touch-icon.png"), (192, "icon-192.png"), (512, "icon-512.png")]:
        full.resize((size, size), Image.LANCZOS).save(OUT / name, optimize=True)
    sq.resize((256, 256), Image.LANCZOS).save(OUT / "icon.png", optimize=True)
    sq.resize((32, 32), Image.LANCZOS).save(OUT / "favicon-32.png")
    sq.save(OUT / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64)])
    print("完成：", box, "→ 1024 方形")


if __name__ == "__main__":
    main()
