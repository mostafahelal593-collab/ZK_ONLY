"""يولّد tarabut.ico (16/32/48/256) من شعار TARABUT TECH: رمز الـ T فقط ليظل واضحاً في المقاسات الصغيرة."""
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "frontend" / "public" / "logo.png"
OUT = ROOT / "tarabut.ico"

img = Image.open(SRC).convert("RGBA")
w, h = img.size
symbol = img.crop((0, 0, int(w * 0.505), h))          # رمز الـ T (يسار الشعار)
# إزالة بداية كلمة TARABUT/TECH التي تقع أسفل يمين الرمز
symbol.paste((0, 0, 0, 0), (int(w * 0.318), int(h * 0.50), symbol.width, symbol.height))
symbol = symbol.crop(symbol.getbbox())                 # إزالة الهوامش الشفافة
side = max(symbol.size)
square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
square.paste(symbol, ((side - symbol.width) // 2, (side - symbol.height) // 2), symbol)
square.save(OUT, format="ICO", sizes=[(16, 16), (32, 32), (48, 48), (256, 256)])
print(f"{OUT} {OUT.stat().st_size} bytes")
