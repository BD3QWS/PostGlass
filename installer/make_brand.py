"""Build the PostGlass icon and MUI bitmap resources with Pillow."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).with_name("assets")
ROOT.mkdir(exist_ok=True)


def mark(size):
    image = Image.new("RGBA", (512, 512))
    d = ImageDraw.Draw(image)
    d.rounded_rectangle((18, 18, 494, 494), 112, fill="#103b39", outline="#659f91", width=5)
    d.rounded_rectangle((35, 35, 477, 475), 94, outline="#25645d", width=4)
    d.rounded_rectangle((98, 162, 416, 362), 28, fill="#eaf8ee")
    d.line((103, 183, 253, 278, 408, 184), fill="#24675c", width=13, joint="curve")
    d.line((109, 344, 190, 270), fill="#91b5a8", width=9)
    d.line((404, 344, 322, 270), fill="#91b5a8", width=9)
    d.ellipse((324, 104, 437, 217), fill="#103b39")
    d.ellipse((340, 120, 421, 201), outline="#ffdd9e", width=9)
    d.line((360, 161, 376, 176, 402, 143), fill="#ffdd9e", width=8, joint="curve")
    return image.resize((size, size), Image.Resampling.LANCZOS)


def gradient(width, height, upper, lower):
    image = Image.new("RGB", (width, height))
    d = ImageDraw.Draw(image)
    for y in range(height):
        color = tuple(round(a + (b - a) * y / max(1, height - 1)) for a, b in zip(upper, lower))
        d.line((0, y, width, y), fill=color)
    return image


mark(256).save(ROOT / "postglass.ico", sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)], bitmap_format="bmp")
uninstall = Image.new("RGBA", (256, 256))
u = ImageDraw.Draw(uninstall)
u.rounded_rectangle((10, 10, 246, 246), 54, fill="#41444b", outline="#9e9998", width=5)
u.rounded_rectangle((76, 98, 180, 198), 14, fill="#f6eceb")
u.rounded_rectangle((66, 76, 190, 94), 8, fill="#f6eceb")
u.rounded_rectangle((107, 58, 149, 76), 8, fill="#f6eceb")
for x in (108, 146):
    u.line((x, 120, x, 174), fill="#b62d43", width=8)
uninstall.save(ROOT / "uninstall.ico", sizes=[(n,n) for n in (16,24,32,48,64,128)], bitmap_format="bmp")
side = gradient(164, 314, (14, 45, 43), (21, 96, 84))
d = ImageDraw.Draw(side)
for i in range(7):
    d.arc((-100 + i*5, 182 + i*8, 190 + i*5, 422 + i*8), 205, 328, fill="#367c71")
tile = mark(92)
side.paste(tile, (36, 60), tile)
d.text((82, 178), "PostGlass", anchor="mt", fill="#e8faf1", font=ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 20))
side.save(ROOT / "wizard.bmp")

header = gradient(150, 57, (231, 244, 236), (192, 221, 210))
d = ImageDraw.Draw(header)
for i in range(4):
    d.arc((-50, 9 + i*10, 135, 125 + i*10), 176, 295, fill="#8ab9ac")
tile = mark(48)
header.paste(tile, (94, 4), tile)
header.save(ROOT / "header.bmp")
