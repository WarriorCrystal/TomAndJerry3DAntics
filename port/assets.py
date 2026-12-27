"""Makes the 3DS icon, banner picture and banner sound from screenshots and audio of your ROM."""
import os, struct, sys, wave
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'pylibs'))
from PIL import Image

shot, raw, out, title_dump, card_dump = sys.argv[1:6]
title = Image.open(shot).convert('RGB')
w, h = title.size

# Icon and banner: the game's own artwork, lifted from its video memory with transparency.
# Logo: the title screen's plane B. Tom and Jerry: plane A of the first level's intro card.
from PIL import ImageChops, ImageDraw, ImageFilter, ImageStat

def plane(dump, reg_no, shift, mask):
    b = open(dump, 'rb').read()
    reg, vram, cram = b[:32], struct.unpack('<32768H', b[32:65568]), struct.unpack('<64H', b[65568:65696])
    pw, ph = (32, 64, 64, 128)[reg[16] & 3], (32, 64, 64, 128)[reg[16] >> 4 & 3]
    nt = (reg[reg_no] & mask) << shift
    img = Image.new('RGBA', (pw * 8, ph * 8))
    px = img.load()
    for row in range(32):
        for col in range(32):
            e = vram[(nt + row * pw + col) & 0x7fff]
            for y in range(8):
                i = (e & 0x7ff) * 16 + (7 - y if e & 0x1000 else y) * 2
                bits = vram[i] << 16 | vram[i + 1]
                for x in range(8):
                    p = bits >> (28 - 4 * (7 - x if e & 0x800 else x)) & 15
                    if p:
                        c = cram[(e >> 13 & 3) * 16 + p]
                        px[col * 8 + x, row * 8 + y] = ((c >> 1 & 7) * 36, (c >> 5 & 7) * 36, (c >> 9 & 7) * 36, 255)
    return img

# The logo; a character's head covers a corner of the subtitle, patched from the same letters
# further along.
logo = plane(title_dump, 4, 12, 7).crop((0, 0, 256, 72))
def match(x0, x1):
    ref = logo.crop((x0, 55, x1, 63)).convert('RGB')
    return min(range(140, 210), key=lambda x: sum(ImageStat.Stat(ImageChops.difference(
        ref, logo.crop((x, 55, x + x1 - x0, 63)).convert('RGB'))).sum))
for x0, x1 in ((108, 117), (117, 133)):
    x = match(x0, x1)
    logo.paste(logo.crop((x, 62, x + x1 - x0, 72)), (x0, 62))
logo.paste(logo.crop((134, 62, 135, 71)).resize((4, 9), Image.NEAREST), (130, 62))     # a leftover speck
logo = logo.crop((0, 0, 256, 71))
logo = logo.crop(logo.getbbox())

card = plane(card_dump, 2, 9, 0x38)
blue = card.getpixel((250, 4))
for y in range(card.height):
    for x in range(card.width):
        if card.getpixel((x, y)) == blue:
            card.putpixel((x, y), (0, 0, 0, 0))
card.paste((0, 0, 0, 0), (124, 0, 256, 62))     # the level name sign
tom = card.crop((0, 0, 172, 98))        # Tom, with the ledge lean on it (ledge at y 80-87)
jerry = card.crop((184, 138, 256, 224))  # Jerry, the same ledge behind at y 40-47
ledge = card.crop((176, 80, 240, 88))    # a stretch of bare ledge

def scaled(img, k):
    big = img.resize((img.width * 4, img.height * 4), Image.NEAREST)
    return big.resize((round(img.width * k), round(img.height * k)), Image.LANCZOS)

def backdrop(w, h, radius):
    """A blue spotlight in a gold frame."""
    S = 4
    bg = Image.new('RGBA', (w, h))
    px = bg.load()
    for y in range(h):
        for x in range(w):
            d = min(1.0, (((x - w * 0.5) / (w * 0.62)) ** 2 + ((y - h * 0.4) / (h * 0.75)) ** 2) ** 0.5)
            px[x, y] = tuple(round(a + (b - a) * d) for a, b in zip((52, 128, 226), (6, 16, 66))) + (255,)
    def round_mask(inset):
        m = Image.new('L', (w * S, h * S))
        ImageDraw.Draw(m).rounded_rectangle([inset * S, inset * S, (w - inset) * S - 1, (h - inset) * S - 1],
                                            max(radius - inset, 1) * S, fill=255)
        return m.resize((w, h), Image.LANCZOS)
    return bg, round_mask

def frame(content, round_mask, width):
    w, h = content.size
    out = Image.new('RGBA', (w, h))
    for inset, colour in ((0, (90, 46, 8)), (1, (255, 206, 84)), (width, (150, 84, 20))):
        out.paste(Image.new('RGBA', (w, h), colour + (255,)), (0, 0), round_mask(inset))
    out.paste(content, (0, 0), round_mask(width + 1))
    return out

def drop(img, onto, pos, blur=2, offset=2):
    shadow = Image.new('RGBA', onto.size)
    a = img.getchannel('A').point(lambda v: v * 3 // 5)
    shadow.paste(Image.new('RGBA', img.size, (0, 0, 20, 255)), (pos[0] + offset, pos[1] + offset), a)
    onto.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(blur)))
    layer = Image.new('RGBA', onto.size)
    layer.paste(img, pos)
    onto.alpha_composite(layer)

# The two characters without the ledge they lean on in the card.
wood = {card.getpixel((x, y)) for x in range(192, 256) for y in range(80, 88)} - {(0, 0, 0, 0)}

def unledge(img, ox, oy, rows):
    """Drop the wooden ledge behind a character, by its colours, outside the character's body."""
    img = img.copy()
    y0, y1 = rows
    body = [x for x in range(img.width) for y in list(range(y0 - oy - 5, y0 - oy)) + list(range(y1 - oy, y1 - oy + 5))
            if img.getpixel((x, y))[3]]
    for y in range(y0 - oy, y1 - oy):
        near = [x for x in range(img.width) if any(img.getpixel((x, v))[3] for v in (y0 - oy - 2, y1 - oy + 1))]
        for x in range(img.width):
            if img.getpixel((x, y)) in wood and not any(abs(x - n) <= 2 for n in near):
                img.putpixel((x, y), (0, 0, 0, 0))
    return img

ct = unledge(tom, 0, 0, (80, 89)); ct_box = ct.getbbox(); ct = ct.crop(ct_box)
cj = unledge(jerry, 184, 138, (176, 184)); cj = cj.crop(cj.getbbox())
lg = logo.crop(logo.getbbox())

# Banner, laid out like the intro card but with nothing where its blue was: Tom hanging over the
# top ledge, the logo centred in the dark panel, Jerry sitting at the lower ledge on the right.
upper, lower = 45, 101
banner = Image.new('RGBA', (256, 128))
ImageDraw.Draw(banner).rectangle([0, upper, 255, lower], fill=(8, 4, 4, 255))
strip = scaled(ledge, 0.57)
for y in (upper, lower):
    for x in range(0, 256, strip.width - 1):
        layer = Image.new('RGBA', banner.size)
        layer.paste(strip, (x, y))
        banner.alpha_composite(layer)
drop(scaled(tom, 0.57), banner, (34, upper - round(80 * 0.57)), 1, 2)
plate = lg.crop((0, lg.height - 6, lg.width, lg.height - 2)).getbbox()
middle = (plate[0] + plate[2]) / 2      # the subtitle plate's centre, not counting the TM
drop(scaled(lg, 0.83), banner, (round(128 - middle * 0.83), upper + 4), 1, 2)
drop(scaled(jerry, 0.56), banner, (209, lower - round(40 * 0.56)), 1, 2)
banner.save(os.path.join(out, 'banner.png'))

# Icon: Jerry. The ledge runs behind him on card lines 176-183; keep only his own span of each.
bare = card.crop((184, 138, 256, 224))
spans = ((199, 241), (200, 241), (201, 240), (201, 240), (201, 239), (203, 237), (203, 236), (203, 233))
for row, (left, right) in enumerate(spans):
    for x in range(184, 256):
        if not left <= x <= right:
            bare.putpixel((x - 184, 176 - 138 + row), (0, 0, 0, 0))
cj = bare.crop(bare.getbbox())
bg, mask = backdrop(192, 192, 24)
face = scaled(cj, min(166 / cj.width, 166 / cj.height))
drop(face, bg, ((192 - face.width) // 2, (192 - face.height) // 2), 4, 5)
frame(bg, mask, 10).resize((48, 48), Image.LANCZOS).save(os.path.join(out, 'icon.png'))

# Bottom screen: the title art at its own size.
BAR, W, H = 0, 320, 240
art = title.crop((0, (h - (H - BAR)) // 2, w, (h - (H - BAR)) // 2 + H - BAR))
# Swap the flat black around the characters for a warm spotlight, keeping their outlines.
keyed = art.copy()
key = (255, 0, 255)
for x in range(0, keyed.width, 4):
    for y in (0, keyed.height - 1):
        if keyed.getpixel((x, y)) == (0, 0, 0):
            ImageDraw.floodfill(keyed, (x, y), key)
for y in range(0, keyed.height, 4):
    for x in (0, keyed.width - 1):
        if keyed.getpixel((x, y)) == (0, 0, 0):
            ImageDraw.floodfill(keyed, (x, y), key)
diff = ImageChops.difference(keyed, Image.new('RGB', keyed.size, key)).convert('L')
behind = diff.point(lambda v: 255 if v == 0 else 0).filter(ImageFilter.MinFilter(3))
screen = Image.new('RGB', (W, H))
px = screen.load()
for y in range(BAR, H):
    for x in range(W):
        d = min(1.0, (((x - W / 2) / 200) ** 2 + ((y - BAR - art.height * 0.55) / 150) ** 2) ** 0.5)
        px[x, y] = tuple(round(a + (b - a) * d) for a, b in zip((34, 72, 160), (4, 8, 40)))
screen.paste(art, ((W - art.width) // 2, BAR), ImageChops.invert(behind))
screen.save(os.path.join(out, 'bottom.png'))
open(os.path.join(out, 'romfs', 'bottom.rgb'), 'wb').write(screen.tobytes())

# The banner sound may be at most three seconds: the start of the title music, faded out.
data = open(raw, 'rb').read()
samples = memoryview(bytearray(data)).cast('h')
start = next((i for i, v in enumerate(samples) if abs(v) > 500), 0) & ~1
length = min(44100 * 29 // 10 * 2, len(samples) - start)
clip = bytearray(samples[start:start + length].tobytes())
c = memoryview(clip).cast('h')
fade = 44100 // 2 * 2
for i in range(fade):
    k = len(c) - fade + i
    c[k] = c[k] * (fade - i) // fade
with wave.open(os.path.join(out, 'banner.wav'), 'wb') as f:
    f.setnchannels(2); f.setsampwidth(2); f.setframerate(44100); f.writeframes(bytes(clip))
