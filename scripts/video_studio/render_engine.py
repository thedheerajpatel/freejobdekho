import json
import math
import subprocess
import textwrap
from pathlib import Path
from typing import Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ASSETS_DIR = Path(__file__).resolve().parent / "assets"
FONT_BOLD = str(ASSETS_DIR / "fonts/Montserrat-Bold.ttf")
FONT_SEMI = str(ASSETS_DIR / "fonts/Manrope-Bold.ttf")
FONT_MONO = str(ASSETS_DIR / "fonts/SpaceMono-Bold.ttf")
SFX_DIR = ASSETS_DIR / "audio/sfx"

MUSIC_MAP = {
    "tech": str(ASSETS_DIR / "audio/music/tech_modern.mp3"),
    "viral": str(ASSETS_DIR / "audio/music/viral_million.mp3"),
    "corporate": str(ASSETS_DIR / "audio/music/corporate_revolution.mp3"),
    "epic": str(ASSETS_DIR / "audio/music/epic_drum.mp3"),
    "bounce": str(ASSETS_DIR / "audio/music/epic_drum.mp3"),
}

W, H = 1080, 1920
FPS = 30

DARK_BG = (9, 13, 24)
DARK_CARD = (19, 27, 46)
LIGHT_BG = (245, 248, 255)
WHITE = (255, 255, 255)
INK_DARK = (15, 23, 42)
INK_MUTED = (100, 116, 139)
BLUE = (59, 130, 246)
EMERALD = (16, 185, 129)
EMERALD_DARK = (5, 150, 105)
CORAL = (244, 63, 94)
AMBER = (245, 158, 11)
CYAN = (34, 211, 238)
GOLD = (250, 204, 21)
PURPLE = (139, 92, 246)
PINK = (236, 72, 153)
RED = (239, 68, 68)


class Fonts:
    def __init__(self):
        self.cache = {}

    def get(self, path: str, size: int) -> ImageFont.FreeTypeFont:
        size = max(12, int(size))
        k = (path, size)
        if k not in self.cache:
            self.cache[k] = ImageFont.truetype(path, size)
        return self.cache[k]


F = Fonts()


def sanitize_ascii(s: str) -> str:
    return (
        str(s)
        .replace("₹", "Rs.")
        .replace("—", "-")
        .replace("–", "-")
        .replace("’", "'")
        .replace("“", '"')
        .replace("”", '"')
        .encode("ascii", "ignore")
        .decode("ascii")
        .strip()
    )


def fit_font(draw: ImageDraw.ImageDraw, txt: str, path: str, max_size: int, max_w: int) -> ImageFont.FreeTypeFont:
    sz = max_size
    while sz > 16:
        f = F.get(path, sz)
        b = draw.textbbox((0, 0), txt, font=f)
        if (b[2] - b[0]) <= max_w:
            return f
        sz -= 2
    return F.get(path, 16)


def clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if x < lo else (hi if x > hi else x)


def ease_out_expo(t: float) -> float:
    t = clamp(t)
    return 1.0 if t >= 1.0 else 1.0 - math.pow(2.0, -10.0 * t)


def ease_in_out(t: float) -> float:
    t = clamp(t)
    return 3 * t * t - 2 * t * t * t


def spring_pop(t: float) -> float:
    t = clamp(t)
    if t == 0 or t == 1:
        return t
    return 1.0 - math.exp(-7.5 * t) * math.cos(11.0 * t) * 0.30


def prog(lt: float, start: float, dur: float) -> float:
    return clamp((lt - start) / max(dur, 1e-4))


def draw_centered(draw: ImageDraw.ImageDraw, cx: int, y: int, txt: str, font, fill) -> int:
    b = draw.textbbox((0, 0), txt, font=font)
    draw.text((cx - (b[2] - b[0]) // 2, y - b[1]), txt, font=font, fill=fill)
    return y + (b[3] - b[1])


def draw_pill(draw: ImageDraw.ImageDraw, cx: int, cy: int, txt: str, font, bg, fg, outline=None, px=26, py=12):
    b = draw.textbbox((0, 0), txt, font=font)
    tw, th = b[2] - b[0], b[3] - b[1]
    pw, ph = tw + px * 2, th + py * 2 + 4
    x0, y0 = cx - pw // 2, cy - ph // 2
    draw.rounded_rectangle((x0, y0, x0 + pw, y0 + ph), radius=ph // 2, fill=bg, outline=outline, width=2 if outline else 0)
    draw.text((x0 + px, cy - th // 2 - b[1]), txt, font=font, fill=fg)


def find_coeffs(pa, pb):
    matrix = []
    for p1, p2 in zip(pa, pb):
        matrix.append([p1[0], p1[1], 1, 0, 0, 0, -p2[0] * p1[0], -p2[0] * p1[1]])
        matrix.append([0, 0, 0, p1[0], p1[1], 1, -p2[1] * p1[0], -p2[1] * p1[1]])
    A = np.matrix(matrix, dtype=float)
    B = np.array(pb).reshape(8)
    res = np.dot(np.linalg.inv(A.T * A) * A.T, B)
    return np.array(res).reshape(8)


def warp_card_3d(base: Image.Image, card: Image.Image, center_xy: Tuple[int, int], tilt_x=0.0, tilt_y=0.0, scale=1.0):
    cw, ch = card.size
    sw, sh = int(cw * scale), int(ch * scale)
    if sw < 20 or sh < 20:
        return
    src = [(0, 0), (cw, 0), (cw, ch), (0, ch)]
    dx_top = int(sw * tilt_y * 0.14)
    dy_side = int(sh * tilt_x * 0.14)
    dst = [
        (max(0, dx_top), max(0, dy_side)),
        (sw - max(0, -dx_top), max(0, -dy_side)),
        (sw - max(0, dx_top), sh - max(0, -dy_side)),
        (max(0, -dx_top), sh - max(0, dy_side)),
    ]
    coeffs = find_coeffs(dst, src)
    warped = card.transform((sw, sh), Image.Transform.PERSPECTIVE, coeffs, Image.Resampling.BILINEAR)
    base.paste(warped, (int(center_xy[0] - sw // 2), int(center_xy[1] - sh // 2)), warped)


def make_bg(dark: bool = True) -> Image.Image:
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    arr = np.zeros((H, W, 3), dtype=np.float32)
    if dark:
        arr[:, :] = DARK_BG
        g1 = np.exp(-(((xx - 850) ** 2 + (yy - 320) ** 2) / (2 * 450 ** 2)))
        g2 = np.exp(-(((xx - 200) ** 2 + (yy - 1400) ** 2) / (2 * 520 ** 2)))
        arr[:, :, 0] += g1 * 38 + g2 * 10
        arr[:, :, 1] += g1 * 14 + g2 * 35
        arr[:, :, 2] += g1 * 55 + g2 * 65
    else:
        arr[:, :] = LIGHT_BG
        g1 = np.exp(-(((xx - 900) ** 2 + (yy - 280) ** 2) / (2 * 460 ** 2)))
        g2 = np.exp(-(((xx - 180) ** 2 + (yy - 1460) ** 2) / (2 * 480 ** 2)))
        arr[:, :, 0] -= g1 * 18 + g2 * 22
        arr[:, :, 1] -= g1 * 4 - g2 * 12
        arr[:, :, 2] += g1 * 14 - g2 * 4
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(img)
    gcol = (20, 28, 48) if dark else (228, 236, 248)
    for x in range(0, W, 60):
        d.line([(x, 0), (x, H)], fill=gcol, width=1)
    for y in range(0, H, 60):
        d.line([(0, y), (W, y)], fill=gcol, width=1)
    return img


BG_DARK = make_bg(True)
BG_LIGHT = make_bg(False)


def build_mockup_card(w: int, h: int, title: str, cards: list, accents: list, dark: bool = True) -> Image.Image:
    card = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(card)
    bg = (22, 31, 52, 245) if dark else (255, 255, 255, 248)
    bd = (60, 78, 118, 255) if dark else (203, 213, 225, 255)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=34, fill=bg, outline=bd, width=3)
    d.rounded_rectangle((0, 0, w - 1, 76), radius=34, fill=(30, 41, 68, 255) if dark else (241, 245, 249, 255))
    d.rectangle((0, 46, w - 1, 76), fill=(30, 41, 68, 255) if dark else (241, 245, 249, 255))
    for i, c in enumerate([CORAL, AMBER, EMERALD]):
        d.ellipse((30 + i * 26, 30, 46 + i * 26, 46), fill=c)
    d.text((125, 24), sanitize_ascii(title)[:34], font=F.get(FONT_MONO, 24), fill=WHITE if dark else INK_DARK)
    y = 115
    for idx, item in enumerate(cards[:3]):
        acc = accents[idx % len(accents)]
        badge = sanitize_ascii(item["badge"])[:14]
        head = sanitize_ascii(item["head"])
        sub = sanitize_ascii(item["sub"])
        d.rounded_rectangle(
            (36, y, w - 36, y + 132),
            radius=22,
            fill=(30, 41, 59, 220) if dark else (248, 250, 252, 255),
            outline=acc,
            width=2,
        )
        if badge:
            bf = F.get(FONT_BOLD, 19)
            bw = max(130, d.textbbox((0, 0), badge, font=bf)[2] + 32)
            d.rounded_rectangle((56, y + 20, 56 + bw, y + 54), radius=12, fill=acc)
            d.text((72, y + 26), badge, font=bf, fill=WHITE)
        hf = fit_font(d, head, FONT_BOLD, 29, w - 120)
        sf = fit_font(d, sub, FONT_SEMI, 22, w - 120)
        d.text((56, y + 66), head, font=hf, fill=WHITE if dark else INK_DARK)
        d.text((56, y + 102), sub, font=sf, fill=(160, 175, 200) if dark else INK_MUTED)
        y += 155
    return card


def render_beat_1(frame: Image.Image, lt: float, dur: float, data: dict):
    d = ImageDraw.Draw(frame)
    p0 = spring_pop(prog(lt, 0.0, 0.45))
    draw_pill(d, W // 2, 165, sanitize_ascii(data["badge"]), F.get(FONT_BOLD, 24), (55, 20, 35), CORAL, outline=CORAL)

    sc = 1.32 - 0.32 * p0
    hero = sanitize_ascii(data["hero_stat"])
    hf = fit_font(d, hero, FONT_BOLD, int(112 * sc), W - 120)
    draw_centered(d, W // 2, 240, hero, hf, CORAL)

    if lt > 0.30:
        p1 = ease_out_expo(prog(lt, 0.30, 0.4))
        dy = int((1 - p1) * 35)
        hl = sanitize_ascii(data["headline"])
        hlf = fit_font(d, hl, FONT_BOLD, 46, W - 120)
        draw_centered(d, W // 2, 385 + dy, hl, hlf, WHITE)

    card = Image.new("RGBA", (820, 620), (0, 0, 0, 0))
    cd = ImageDraw.Draw(card)
    cd.rounded_rectangle((0, 0, 819, 619), radius=36, fill=(19, 27, 46, 240), outline=(71, 85, 105, 255), width=3)
    pct_target = max(10, min(98, int(data.get("ring_pct", 70))))
    rp = ease_out_expo(prog(lt, 0.4, 1.5))
    cx, cy, r = 410, 260, 165
    cd.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(40, 52, 80, 255), width=32)
    cd.arc((cx - r, cy - r, cx + r, cy + r), start=-90, end=int(-90 + 3.6 * pct_target * rp), fill=CORAL, width=32)
    draw_centered(cd, cx, cy - 55, f"{int(pct_target*rp)}%", F.get(FONT_BOLD, 88), WHITE)
    draw_centered(cd, cx, cy + 45, sanitize_ascii(data["ring_label"]), F.get(FONT_BOLD, 24), CORAL)
    rsub = sanitize_ascii(data["ring_sub"])
    draw_centered(cd, cx, 495, rsub, fit_font(cd, rsub, FONT_SEMI, 28, 740), (190, 205, 230))

    tilt = math.sin(lt * 1.4) * 0.6
    enter = ease_out_expo(prog(lt, 0.25, 0.6))
    warp_card_3d(frame, card, (W // 2, int(920 + (1 - enter) * 160)), tilt_x=0.3, tilt_y=tilt, scale=0.88 + 0.12 * enter)

    if lt > 1.7:
        fp = ease_out_expo(prog(lt, 1.7, 0.5))
        dx = int((1 - fp) * 400)
        t1 = sanitize_ascii(data["tag_1"])
        draw_pill(d, W // 2 - dx, 1340, t1, fit_font(d, t1, FONT_BOLD, 25, 860), CORAL, WHITE)
    if lt > 2.5:
        fp2 = ease_out_expo(prog(lt, 2.5, 0.5))
        dx2 = int((1 - fp2) * 400)
        t2 = sanitize_ascii(data["tag_2"])
        draw_pill(d, W // 2 + dx2, 1425, t2, fit_font(d, t2, FONT_BOLD, 25, 860), (30, 41, 59), AMBER, outline=AMBER)


def render_beat_2(frame: Image.Image, lt: float, dur: float, data: dict):
    d = ImageDraw.Draw(frame)
    draw_pill(d, W // 2, 165, sanitize_ascii(data["badge"]), F.get(FONT_BOLD, 24), (55, 20, 35), CORAL, outline=CORAL)
    t = sanitize_ascii(data["title"])
    draw_centered(d, W // 2, 230, t, fit_font(d, t, FONT_BOLD, 66, W - 120), WHITE)
    s = sanitize_ascii(data["sub"])
    draw_centered(d, W // 2, 320, s, fit_font(d, s, FONT_SEMI, 31, W - 120), (160, 175, 200))

    card = build_mockup_card(820, 740, data["url"], data["cards"], [CORAL, AMBER, CORAL], dark=True)
    drift = math.sin(lt * 1.2) * 20
    tilt_y = -0.8 + 0.35 * math.sin(lt * 1.5)
    warp_card_3d(frame, card, (W // 2 + int(drift), 900), tilt_x=0.35, tilt_y=tilt_y, scale=0.96 + 0.04 * (lt / max(dur, 0.1)))

    if lt > 0.8 and spring_pop(prog(lt, 0.8, 0.4)) > 0.1:
        draw_pill(d, 270, 530, sanitize_ascii(data["float_top"]), F.get(FONT_BOLD, 23), CORAL, WHITE)
    if lt > 1.6 and spring_pop(prog(lt, 1.6, 0.4)) > 0.1:
        draw_pill(d, W - 260, 1280, sanitize_ascii(data["float_bottom"]), F.get(FONT_BOLD, 23), AMBER, INK_DARK)


def render_beat_3(frame: Image.Image, lt: float, dur: float, data: dict):
    d = ImageDraw.Draw(frame)
    draw_pill(d, W // 2, 165, sanitize_ascii(data["badge"]), F.get(FONT_BOLD, 24), (209, 250, 229), EMERALD_DARK, outline=EMERALD)
    t = sanitize_ascii(data["title"])
    draw_centered(d, W // 2, 225, t, fit_font(d, t, FONT_BOLD, 70, W - 120), BLUE)
    cnt = int(max(1, int(data.get("counter_target", 100))) * ease_out_expo(prog(lt, 0.2, 1.3)))
    suf = sanitize_ascii(data["counter_suffix"])
    if suf and not suf.startswith(("+", " ", "%")):
        suf = " " + suf
    elif suf.startswith("+") and len(suf) > 1 and suf[1] != " ":
        suf = "+ " + suf[1:]
    sub_line = f"{cnt:,}{suf}"
    draw_centered(d, W // 2, 325, sub_line, fit_font(d, sub_line, FONT_BOLD, 31, W - 120), INK_DARK)

    card = build_mockup_card(850, 780, data["url"], data["cards"], [EMERALD_DARK, BLUE, EMERALD_DARK], dark=False)
    enter = ease_out_expo(prog(lt, 0.15, 0.6))
    zoom = 0.88 + 0.14 * ease_in_out(lt / max(dur, 0.1))
    tilt = 0.7 * (1.0 - ease_out_expo(prog(lt, 0.15, 1.2))) - 0.25 * math.sin(lt * 1.1)
    warp_card_3d(frame, card, (W // 2, int(920 + (1 - enter) * 180)), tilt_x=0.25, tilt_y=tilt, scale=zoom)


def render_beat_4(frame: Image.Image, lt: float, dur: float, data: dict):
    d = ImageDraw.Draw(frame)
    draw_pill(d, W // 2, 165, sanitize_ascii(data["badge"]), F.get(FONT_BOLD, 24), (30, 58, 138), CYAN, outline=CYAN)
    t = sanitize_ascii(data["title"])
    draw_centered(d, W // 2, 230, t, fit_font(d, t, FONT_BOLD, 66, W - 120), WHITE)

    cols = [BLUE, AMBER, EMERALD]
    active_idx = 0 if lt < dur * 0.36 else (1 if lt < dur * 0.70 else 2)

    for i, st in enumerate(data["steps"][:3]):
        col = cols[i % 3]
        is_act = i == active_idx
        sc = 1.05 if is_act else 0.90
        cw, ch = int(860 * sc), int(250 * sc)
        cx, cy = W // 2, 560 + i * 320
        x0, y0 = cx - cw // 2, cy - ch // 2
        fill = (24, 36, 62) if is_act else (15, 22, 38)
        bd = col if is_act else (45, 58, 88)
        d.rounded_rectangle((x0, y0, x0 + cw, y0 + ch), radius=28, fill=fill, outline=bd, width=4 if is_act else 2)
        d.rounded_rectangle((x0 + 30, y0 + 50, x0 + 135, y0 + 155), radius=22, fill=col)
        draw_centered(d, x0 + 82, y0 + 78, f"0{i+1}", F.get(FONT_BOLD, 44), WHITE)
        st_t = sanitize_ascii(st["title"])
        st_s = sanitize_ascii(st["sub"])
        d.text((x0 + 165, y0 + 55), st_t, font=fit_font(d, st_t, FONT_BOLD, 34 if is_act else 30, cw - 200), fill=WHITE if is_act else (148, 163, 184))
        d.text((x0 + 165, y0 + 115), st_s, font=fit_font(d, st_s, FONT_SEMI, 25, cw - 200), fill=CYAN if is_act else (100, 116, 139))


def render_beat_5(frame: Image.Image, lt: float, dur: float, data: dict):
    d = ImageDraw.Draw(frame)
    draw_pill(d, W // 2, 165, sanitize_ascii(data["badge"]), F.get(FONT_BOLD, 24), (209, 250, 229), EMERALD_DARK, outline=EMERALD)
    t = sanitize_ascii(data["title"])
    draw_centered(d, W // 2, 230, t, fit_font(d, t, FONT_BOLD, 74, W - 120), INK_DARK)
    s = sanitize_ascii(data["sub"])
    draw_centered(d, W // 2, 330, s, fit_font(d, s, FONT_SEMI, 30, W - 120), INK_MUTED)

    click_t = min(2.85, dur * 0.52)
    pressed = click_t <= lt <= click_t + 0.22
    sc = 0.93 if pressed else (1.0 + 0.04 * ease_out_expo(prog(lt, 0.0, 2.5)))
    bw, bh = int(760 * sc), int(140 * sc)
    bx0, by0 = W // 2 - bw // 2, 820 - bh // 2
    bx1, by1 = bx0 + bw, by0 + bh

    if lt >= click_t:
        rp = clamp((lt - click_t) / 0.8)
        pad = int(140 * rp)
        d.rounded_rectangle((bx0 - pad, by0 - pad // 2, bx1 + pad, by1 + pad // 2), radius=48, outline=EMERALD, width=max(1, int(8 * (1 - rp))))
        for k in range(20):
            ang = 2 * math.pi * k / 20.0
            dist = 60 + 280 * ease_out_expo(rp)
            px = int(W // 2 + math.cos(ang) * dist)
            py = int(820 + math.sin(ang) * dist * 0.65)
            pr = max(2, int(10 * (1 - rp)))
            d.ellipse((px - pr, py - pr, px + pr, py + pr), fill=AMBER if k % 2 == 0 else EMERALD)

    d.rounded_rectangle((bx0 + 8, by0 + 18, bx1 + 8, by1 + 18), radius=34, fill=(180, 220, 205))
    d.rounded_rectangle((bx0, by0, bx1, by1), radius=34, fill=EMERALD_DARK)
    btn_txt = sanitize_ascii(data["button_text"])
    draw_centered(d, W // 2, by0 + (bh - 40) // 2, btn_txt, fit_font(d, btn_txt, FONT_BOLD, 40, bw - 80), WHITE)

    if lt > click_t + 0.15:
        cp = spring_pop(prog(lt, click_t + 0.15, 0.45))
        cdy = int((1 - cp) * 50)
        d.rounded_rectangle((130, 1020 + cdy, W - 130, 1210 + cdy), radius=28, fill=WHITE, outline=EMERALD_DARK, width=4)
        ct = sanitize_ascii(data["confirm_title"])
        cs = sanitize_ascii(data["confirm_sub"])
        draw_centered(d, W // 2, 1065 + cdy, ct, fit_font(d, ct, FONT_BOLD, 34, W - 300), EMERALD_DARK)
        draw_centered(d, W // 2, 1125 + cdy, cs, fit_font(d, cs, FONT_SEMI, 26, W - 300), INK_DARK)

    cp = ease_out_expo(prog(lt, max(0.5, click_t - 1.25), 1.15))
    cx = int(860 + (620 - 860) * cp)
    cy = int(1240 + (820 - 1240) * cp)
    pts = [(cx, cy), (cx, cy + 52), (cx + 15, cy + 38), (cx + 28, cy + 60), (cx + 37, cy + 55), (cx + 24, cy + 33), (cx + 41, cy + 32)]
    d.polygon(pts, fill=INK_DARK, outline=WHITE, width=3)


def render_beat_6(frame: Image.Image, lt: float, dur: float, data: dict):
    d = ImageDraw.Draw(frame)
    draw_pill(d, W // 2, 175, sanitize_ascii(data["badge"]), F.get(FONT_BOLD, 24), (16, 65, 50), EMERALD, outline=EMERALD)
    l1 = sanitize_ascii(data["line1"])
    l2 = sanitize_ascii(data["line2"])
    draw_centered(d, W // 2, 250, l1, fit_font(d, l1, FONT_BOLD, 80, W - 120), WHITE)
    draw_centered(d, W // 2, 355, l2, fit_font(d, l2, FONT_BOLD, 80, W - 120), EMERALD)

    cols = [CYAN, EMERALD, AMBER]
    for i, st in enumerate(data["stats"][:3]):
        sp = spring_pop(prog(lt, 0.2 + i * 0.2, 0.5))
        sdy = int((1 - sp) * 40)
        x0 = 90 + i * 310
        c = cols[i]
        v = sanitize_ascii(st["val"])
        l = sanitize_ascii(st["lbl"])
        d.rounded_rectangle((x0, 540 + sdy, x0 + 280, 720 + sdy), radius=26, fill=DARK_CARD, outline=c, width=3)
        draw_centered(d, x0 + 140, 580 + sdy, v, fit_font(d, v, FONT_BOLD, 44, 240), c)
        draw_centered(d, x0 + 140, 648 + sdy, l, fit_font(d, l, FONT_BOLD, 23, 240), WHITE)

    pulse = 1.0 + 0.03 * math.sin(lt * 5.0)
    bw, bh = int(760 * pulse), int(128 * pulse)
    bx0, by0 = W // 2 - bw // 2, 910 - bh // 2
    d.rounded_rectangle((bx0 - 10, by0 - 10, bx0 + bw + 10, by0 + bh + 10), radius=34, fill=(16, 70, 55))
    d.rounded_rectangle((bx0, by0, bx0 + bw, by0 + bh), radius=28, fill=EMERALD)
    cta = sanitize_ascii(data["cta_button"])
    draw_centered(d, W // 2, by0 + (bh - 40) // 2, cta, fit_font(d, cta, FONT_BOLD, 40, bw - 80), DARK_BG)

    h = sanitize_ascii(data["handle"])
    draw_centered(d, W // 2, 1065, h, fit_font(d, h, FONT_BOLD, 33, W - 120), CYAN)
    fp = sanitize_ascii(data["footer_pill"])
    draw_pill(d, W // 2, 1175, fp, fit_font(d, fp, FONT_BOLD, 24, W - 180), DARK_CARD, WHITE, outline=BLUE)


BEATS_META = [
    ("beat_01", True, render_beat_1),
    ("beat_02", True, render_beat_2),
    ("beat_03", False, render_beat_3),
    ("beat_04", True, render_beat_4),
    ("beat_05", False, render_beat_5),
    ("beat_06", True, render_beat_6),
]


def draw_caption(draw: ImageDraw.ImageDraw, cap: dict | None, t: float, dark_mode: bool):
    if not cap:
        return
    txt = sanitize_ascii(cap["text"])
    if not txt:
        return
    font = F.get(FONT_SEMI, 32)
    lines = textwrap.wrap(txt, width=36)
    lh = 44
    px, py = 40, 22
    bw = max(draw.textbbox((0, 0), ln, font=font)[2] for ln in lines) + px * 2
    bh = len(lines) * lh + py * 2 - 8
    cy = 1665
    x0, y0 = W // 2 - bw // 2, cy - bh // 2
    bg = (255, 255, 255) if dark_mode else (15, 23, 42)
    draw.rounded_rectangle((x0, y0, x0 + bw, y0 + bh), radius=24, fill=bg)
    words = txt.split()
    frac = clamp((t - cap["start"]) / max(cap["end"] - cap["start"], 0.1))
    act = min(len(words) - 1, int(frac * len(words)))
    wc = 0
    for i, ln in enumerate(lines):
        lw = draw.textbbox((0, 0), ln, font=font)[2]
        wx = W // 2 - lw // 2
        wy = y0 + py + i * lh
        sw = draw.textbbox((0, 0), " ", font=font)[2]
        for w in ln.split():
            if dark_mode:
                col = EMERALD_DARK if wc == act else (INK_DARK if wc < act else INK_MUTED)
            else:
                col = EMERALD if wc == act else (WHITE if wc < act else (148, 163, 184))
            wb = draw.textbbox((0, 0), w, font=font)
            draw.text((wx, wy - wb[1]), w, font=font, fill=col)
            wx += (wb[2] - wb[0]) + sw
            wc += 1


def _mux_audio_and_sfx(
    video_raw: Path,
    out_mp4: Path,
    beats: list,
    sfx_events: list,
    music_key: str,
    total_dur: float,
):
    bgm_path = MUSIC_MAP.get(music_key, music_key)
    inputs = ["-i", str(video_raw), "-stream_loop", "-1", "-i", bgm_path]
    for b in beats:
        inputs.extend(["-i", b["wav"]])
    for _, spath, _ in sfx_events:
        inputs.extend(["-i", spath])

    fc = []
    vo_labels = []
    for i, b in enumerate(beats):
        ms = int(round(b["voice_start"] * 1000))
        fc.append(f"[{2+i}:a]adelay={ms}|{ms},aresample=48000[vo{i}]")
        vo_labels.append(f"[vo{i}]")
    fc.append(f"{''.join(vo_labels)}amix=inputs={len(beats)}:duration=longest:normalize=0,volume=1.18[vo_bus]")
    sx_labels = []
    for j, (t_s, _, db) in enumerate(sfx_events):
        ms = max(0, int(round(t_s * 1000)))
        fc.append(f"[{2+len(beats)+j}:a]volume={db}dB,adelay={ms}|{ms},aresample=48000[sx{j}]")
        sx_labels.append(f"[sx{j}]")
    fc.append(f"{''.join(sx_labels)}amix=inputs={len(sfx_events)}:duration=longest:normalize=0[sfx_bus]")
    fc.append(f"[1:a]atrim=0:{total_dur:.3f},aresample=48000,lowpass=f=4500,volume=0.14,afade=t=in:st=0:d=0.6,afade=t=out:st={max(0.2, total_dur-1.0):.3f}:d=1.0[bgm_clean]")
    fc.append("[vo_bus]asplit=2[vo_sc][vo_mix]")
    fc.append("[bgm_clean][vo_sc]sidechaincompress=threshold=0.025:ratio=5:attack=20:release=320[bgm_ducked]")
    fc.append("[vo_mix][bgm_ducked][sfx_bus]amix=inputs=3:duration=first:normalize=0,loudnorm=I=-14:TP=-1.0:LRA=11[aout]")

    subprocess.run(
        [
            "ffmpeg", "-y", *inputs, "-filter_complex", ";".join(fc),
            "-map", "0:v", "-map", "[aout]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
            "-movflags", "+faststart", "-t", f"{total_dur:.3f}", str(out_mp4),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE
    )
    if video_raw.exists():
        video_raw.unlink()


def render_video_from_plan(plan: dict, manifest: dict, out_mp4: Path, music_key: str = "tech"):
    out_dir = out_mp4.parent
    video_raw = out_dir / "video_silent.mp4"
    total_dur = manifest["total_dur"]
    beats = manifest["beats"]
    total_frames = int(math.ceil(total_dur * FPS))

    captions = []
    for b in beats:
        captions.extend(b["captions"])

    ff_cmd = [
        "ffmpeg", "-y", "-f", "rawvideo", "-vcodec", "rawvideo", "-s", f"{W}x{H}",
        "-pix_fmt", "rgb24", "-r", str(FPS), "-i", "-",
        "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
        "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", str(video_raw),
    ]
    proc = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

    for fi in range(total_frames):
        t = fi / FPS
        idx = len(beats) - 1
        for bi, b in enumerate(beats):
            if b["scene_start"] <= t < b["scene_end"]:
                idx = bi
                break
        cur_b = beats[idx]
        lt = t - cur_b["scene_start"]
        key, is_dark, fn = BEATS_META[idx]
        frame = (BG_DARK if is_dark else BG_LIGHT).copy()
        fn(frame, lt, cur_b["scene_dur"], plan[key])

        if idx > 0 and lt < 0.24:
            prev_b = beats[idx - 1]
            pkey, prev_dark, prev_fn = BEATS_META[idx - 1]
            pframe = (BG_DARK if prev_dark else BG_LIGHT).copy()
            prev_fn(pframe, t - prev_b["scene_start"], prev_b["scene_dur"], plan[pkey])
            alpha = ease_in_out(lt / 0.24)
            arr = (np.asarray(pframe, dtype=np.float32) * (1 - alpha) + np.asarray(frame, dtype=np.float32) * alpha).astype(np.uint8)
            frame = Image.fromarray(arr)

        draw = ImageDraw.Draw(frame)
        active_cap = next((c for c in captions if c["start"] <= t <= c["end"] + 0.15), None)
        draw_caption(draw, active_cap, t, is_dark)
        draw.rectangle((0, H - 18, int(W * clamp(t / total_dur)), H - 6), fill=EMERALD)
        proc.stdin.write(frame.tobytes())

    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError(proc.stderr.read().decode(errors="ignore"))

    b5_click = min(2.85, beats[4]["scene_dur"] * 0.52)
    sfx_events = [
        (beats[0]["scene_start"] + 0.05, str(SFX_DIR / "icon_pop_up_ui_sfx_05.mp3"), -13),
        (beats[1]["scene_start"] + 0.00, str(SFX_DIR / "short_whoosh_1.mp3"), -15),
        (beats[2]["scene_start"] + 0.00, str(SFX_DIR / "short_whoosh_2.mp3"), -14),
        (beats[3]["scene_start"] + 0.00, str(SFX_DIR / "short_whoosh_1.mp3"), -15),
        (beats[3]["scene_start"] + beats[3]["scene_dur"] * 0.36, str(SFX_DIR / "pop_up.mp3"), -14),
        (beats[3]["scene_start"] + beats[3]["scene_dur"] * 0.70, str(SFX_DIR / "pop_up.mp3"), -14),
        (beats[4]["scene_start"] + 0.00, str(SFX_DIR / "short_whoosh_2.mp3"), -15),
        (beats[4]["scene_start"] + b5_click, str(SFX_DIR / "es_apple_mouse_click_1_sfxprod.mp3"), -9),
        (beats[4]["scene_start"] + b5_click + 0.20, str(SFX_DIR / "quick_win.mp3"), -12),
        (beats[5]["scene_start"] + 0.00, str(SFX_DIR / "short_whoosh_1.mp3"), -15),
    ]
    _mux_audio_and_sfx(video_raw, out_mp4, beats, sfx_events, music_key, total_dur)


def _draw_countdown_bar_at(d: ImageDraw.ImageDraw, active_idx: int, y0: int = 112):
    x_start = 75
    box_w, gap_w, box_h = 84, 10, 56
    f_num = F.get(FONT_BOLD, 25)
    for k in range(10):
        rank_num = 10 - k
        x0 = x_start + k * (box_w + gap_w)
        if active_idx == k:
            bg = GOLD if rank_num == 1 else EMERALD
            fg = DARK_BG
            bd = WHITE
            bw = 3
        elif active_idx > k:
            bg = (22, 48, 42)
            fg = (110, 231, 183)
            bd = (16, 185, 129)
            bw = 1
        else:
            bg = (25, 34, 54)
            fg = GOLD if rank_num == 1 else (148, 163, 184)
            bd = GOLD if rank_num == 1 else (51, 65, 85)
            bw = 2 if rank_num == 1 else 1
        d.rounded_rectangle((x0, y0, x0 + box_w, y0 + box_h), radius=14, fill=bg, outline=bd, width=bw)
        lbl = f"#{rank_num}"
        tb = d.textbbox((0, 0), lbl, font=f_num)
        d.text((x0 + (box_w - (tb[2] - tb[0])) // 2, y0 + (box_h - (tb[3] - tb[1])) // 2 - tb[1]), lbl, font=f_num, fill=fg)


def render_top10_hook(frame: Image.Image, lt: float, dur: float, data: dict):
    d = ImageDraw.Draw(frame)
    draw_pill(d, W // 2, 165, sanitize_ascii(data["badge"]), F.get(FONT_BOLD, 25), (60, 20, 32), CORAL, outline=CORAL)

    p0 = spring_pop(prog(lt, 0.0, 0.45))
    sc = 1.25 - 0.25 * p0
    draw_centered(d, W // 2, 235, "TOP 10", F.get(FONT_BOLD, int(146 * sc)), GOLD)
    ttl = sanitize_ascii(data["title"])
    draw_centered(d, W // 2, 415, ttl, fit_font(d, ttl, FONT_BOLD, 62, W - 120), WHITE)

    lit = min(9, int((lt / max(dur, 0.1)) * 10))
    _draw_countdown_bar_at(d, lit, y0=540)

    card = Image.new("RGBA", (880, 540), (0, 0, 0, 0))
    cd = ImageDraw.Draw(card)
    cd.rounded_rectangle((0, 0, 879, 539), radius=36, fill=(18, 28, 49, 246), outline=EMERALD, width=3)
    sub = sanitize_ascii(data["sub"])
    draw_centered(cd, 440, 65, sub, fit_font(cd, sub, FONT_BOLD, 38, 800), WHITE)
    cd.rounded_rectangle((65, 160, 815, 360), radius=26, fill=(38, 30, 12, 255), outline=GOLD, width=3)
    draw_centered(cd, 440, 188, "NO. 1 MEGA RECRUITMENT", F.get(FONT_BOLD, 24), AMBER)
    tnum = sanitize_ascii(data["teaser_num"])
    draw_centered(cd, 440, 240, tnum, fit_font(cd, tnum, FONT_BOLD, 66, 700), GOLD)
    draw_centered(cd, 440, 430, "Full Details + Last Dates (#10 -> #1)", F.get(FONT_SEMI, 29), CYAN)

    enter = ease_out_expo(prog(lt, 0.18, 0.55))
    tilt = math.sin(lt * 1.6) * 0.45
    warp_card_3d(frame, card, (W // 2, int(970 + (1 - enter) * 140)), tilt_x=0.25, tilt_y=tilt, scale=0.90 + 0.10 * enter)

    if lt > 1.2:
        draw_pill(d, W // 2, 1365, "Watch till #1 for Biggest Bharti!", F.get(FONT_BOLD, 28), (16, 65, 50), EMERALD, outline=EMERALD)


def render_top10_job(frame: Image.Image, lt: float, dur: float, job: dict, idx: int, dark: bool):
    d = ImageDraw.Draw(frame)
    rank = int(job.get("rank", 10 - idx))
    is_num1 = rank == 1

    _draw_countdown_bar_at(d, idx, y0=112)

    p_rank = spring_pop(prog(lt, 0.0, 0.35))
    r_sc = 1.18 - 0.18 * p_rank
    rank_bg = GOLD if is_num1 else (BLUE if not dark else EMERALD)
    rank_fg = DARK_BG if (is_num1 or dark) else WHITE
    rbox_w, rbox_h = int(240 * r_sc), int(104 * r_sc)
    rx0 = 78
    ry0 = 228 + (104 - rbox_h) // 2
    d.rounded_rectangle((rx0, ry0, rx0 + rbox_w, ry0 + rbox_h), radius=26, fill=rank_bg)
    rlbl = f"NO. {rank}"
    rf = fit_font(d, rlbl, FONT_BOLD, int(52 * r_sc), rbox_w - 30)
    rb = d.textbbox((0, 0), rlbl, font=rf)
    d.text((rx0 + (rbox_w - (rb[2] - rb[0])) // 2, ry0 + (rbox_h - (rb[3] - rb[1])) // 2 - rb[1]), rlbl, font=rf, fill=rank_fg)

    bucket = sanitize_ascii(job.get("bucket", "LATEST JOB")).upper()
    if "CLOSING" in bucket or "LAST" in bucket:
        b_bg, b_fg, b_out = ((65, 20, 32), CORAL, CORAL) if dark else ((254, 226, 226), CORAL, CORAL)
    elif "FRESH" in bucket:
        b_bg, b_fg, b_out = ((15, 58, 46), EMERALD, EMERALD) if dark else ((209, 250, 229), EMERALD_DARK, EMERALD)
    else:
        b_bg, b_fg, b_out = ((58, 42, 12), GOLD, GOLD) if dark else ((254, 243, 199), (180, 83, 9), AMBER)
    draw_pill(d, 690, 280, bucket, F.get(FONT_BOLD, 28), b_bg, b_fg, outline=b_out, px=32, py=14)

    # Main Job Detail Card
    card_x0, card_y0, card_x1, card_y1 = 70, 385, W - 70, 1430
    cw = card_x1 - card_x0
    slide_y = int((1.0 - ease_out_expo(prog(lt, 0.0, 0.32))) * 70)
    cy0, cy1 = card_y0 + slide_y, card_y1 + slide_y
    card_fill = (18, 26, 46) if dark else WHITE
    card_bd = GOLD if is_num1 else ((59, 130, 246) if dark else (203, 213, 225))
    d.rounded_rectangle((card_x0, cy0, card_x1, cy1), radius=36, fill=card_fill, outline=card_bd, width=4 if is_num1 else 3)

    org_txt = sanitize_ascii(job.get("org", "Govt Recruitment"))[:32]
    org_bg = (30, 48, 86) if dark else (239, 246, 255)
    org_fg = GOLD if is_num1 else (CYAN if dark else BLUE)
    ob = d.textbbox((0, 0), org_txt, font=F.get(FONT_BOLD, 26))
    opw = min(cw - 80, (ob[2] - ob[0]) + 48)
    d.rounded_rectangle((card_x0 + 44, cy0 + 36, card_x0 + 44 + opw, cy0 + 92), radius=16, fill=org_bg)
    d.text((card_x0 + 68, cy0 + 48), org_txt, font=fit_font(d, org_txt, FONT_BOLD, 26, opw - 40), fill=org_fg)

    post_txt = sanitize_ascii(job.get("post", "Govt Vacancy 2026"))
    post_lines = textwrap.wrap(post_txt, width=34)[:2]
    for li, ln in enumerate(post_lines):
        lf = fit_font(d, ln, FONT_BOLD, 41, cw - 90)
        d.text((card_x0 + 46, cy0 + 124 + li * 54), ln, font=lf, fill=WHITE if dark else INK_DARK)

    d.line([(card_x0 + 44, cy0 + 265), (card_x1 - 44, cy0 + 265)], fill=(45, 58, 88) if dark else (226, 232, 240), width=2)

    # 2x2 Big Info Tiles
    tiles = [
        ("VACANCIES", sanitize_ascii(job.get("vacancies", "Check Notice")), GOLD if is_num1 else EMERALD, (16, 48, 40) if dark else (236, 253, 245)),
        ("ELIGIBILITY", sanitize_ascii(job.get("qualification", "Check Notice")), CYAN if dark else BLUE, (22, 40, 72) if dark else (239, 246, 255)),
        ("LAST DATE", sanitize_ascii(job.get("last_date", "Check Site")), CORAL, (56, 24, 38) if dark else (255, 241, 242)),
        ("STATE / AGE", sanitize_ascii(job.get("state", "All India")), AMBER if dark else PURPLE, (38, 34, 64) if dark else (245, 243, 255)),
    ]
    tw = (cw - 88 - 28) // 2
    th = 245
    age_sub = sanitize_ascii(job.get("age_limit", ""))
    for ti, (lbl, val, acc, tbg) in enumerate(tiles):
        col_i = ti % 2
        row_i = ti // 2
        tx0 = card_x0 + 44 + col_i * (tw + 28)
        ty0 = cy0 + 295 + row_i * (th + 24)
        tp = ease_out_expo(prog(lt, 0.06 * ti, 0.35))
        tdy = int((1 - tp) * 28)
        d.rounded_rectangle((tx0, ty0 + tdy, tx0 + tw, ty0 + th + tdy), radius=24, fill=tbg, outline=acc, width=2)
        d.text((tx0 + 28, ty0 + 26 + tdy), lbl, font=F.get(FONT_BOLD, 21), fill=(180, 195, 215) if dark else INK_MUTED)
        v_lines = textwrap.wrap(val or "Check Notice", width=15)[:2]
        base_sz = 42 if len(v_lines) == 1 else 34
        for vl_i, vln in enumerate(v_lines):
            vf = fit_font(d, vln, FONT_BOLD, base_sz, tw - 54)
            d.text((tx0 + 28, ty0 + 82 + vl_i * 48 + tdy), vln, font=vf, fill=acc if ti in (0, 2) else (WHITE if dark else INK_DARK))
        if ti == 3 and age_sub:
            af = fit_font(d, f"Age: {age_sub}", FONT_SEMI, 23, tw - 54)
            d.text((tx0 + 28, ty0 + 186 + tdy), f"Age: {age_sub}", font=af, fill=(180, 195, 215) if dark else INK_MUTED)

    d.rounded_rectangle((card_x0 + 44, cy1 - 110, card_x1 - 44, cy1 - 32), radius=20, fill=(24, 38, 66) if dark else (241, 245, 249))
    draw_centered(d, W // 2, cy1 - 86, "Apply Official Link -> FreeJobDekho.in", F.get(FONT_BOLD, 27), EMERALD if dark else EMERALD_DARK)


def render_top10_cta(frame: Image.Image, lt: float, dur: float, data: dict):
    d = ImageDraw.Draw(frame)
    draw_pill(d, W // 2, 165, sanitize_ascii(data["badge"]), F.get(FONT_BOLD, 25), (16, 65, 50), EMERALD, outline=EMERALD)
    hl = sanitize_ascii(data["headline"])
    draw_centered(d, W // 2, 235, hl, fit_font(d, hl, FONT_BOLD, 70, W - 110), WHITE)
    sub = sanitize_ascii(data["sub"])
    draw_centered(d, W // 2, 335, sub, fit_font(d, sub, FONT_SEMI, 31, W - 110), CYAN)

    socials = [
        ("YOUTUBE", "@freejobdekhoin", "Subscribe + Bell Icon ON", RED),
        ("FACEBOOK", "Freejobdekho.in", "Follow Page for Daily Reels", BLUE),
        ("INSTAGRAM", "@freejobdekho.in", "Follow + Save Every Update", PINK),
    ]
    for si, (plat, handle, tag, col) in enumerate(socials):
        sp = spring_pop(prog(lt, 0.10 + si * 0.15, 0.40))
        dx = int((1 - sp) * 140)
        y0 = 445 + si * 188
        d.rounded_rectangle((90 + dx, y0, W - 90 + dx, y0 + 158), radius=28, fill=DARK_CARD, outline=col, width=3)
        d.rounded_rectangle((118 + dx, y0 + 28, 345 + dx, y0 + 82), radius=14, fill=col)
        draw_centered(d, 231 + dx, y0 + 40, plat, F.get(FONT_BOLD, 24), WHITE)
        d.text((370 + dx, y0 + 34), handle, font=F.get(FONT_BOLD, 34), fill=WHITE)
        d.text((120 + dx, y0 + 100), tag, font=F.get(FONT_SEMI, 26), fill=(190, 205, 230))

    pulse = 1.0 + 0.03 * math.sin(lt * 5.5)
    bw, bh = int(840 * pulse), int(124 * pulse)
    bx0, by0 = W // 2 - bw // 2, 1125 - bh // 2
    d.rounded_rectangle((bx0 - 8, by0 - 8, bx0 + bw + 8, by0 + bh + 8), radius=34, fill=(16, 70, 55))
    d.rounded_rectangle((bx0, by0, bx0 + bw, by0 + bh), radius=28, fill=EMERALD)
    btxt = sanitize_ascii(data["button_text"])
    draw_centered(d, W // 2, by0 + (bh - 38) // 2, btxt, fit_font(d, btxt, FONT_BOLD, 37, bw - 60), DARK_BG)

    draw_pill(d, W // 2, 1285, "Comment apna Exam ya Rank (1-10)!", F.get(FONT_BOLD, 27), DARK_CARD, GOLD, outline=GOLD)


def render_top10_from_plan(plan: dict, manifest: dict, out_mp4: Path, music_key: str = "viral"):
    out_dir = out_mp4.parent
    video_raw = out_dir / "video_silent.mp4"
    total_dur = manifest["total_dur"]
    beats = manifest["beats"]
    jobs_list = plan.get("jobs", [])
    if len(beats) != 12 or len(jobs_list) != 10:
        raise RuntimeError(f"Expected 12 beats and 10 jobs, got beats={len(beats)}, jobs={len(jobs_list)}")

    total_frames = int(math.ceil(total_dur * FPS))
    captions = []
    for b in beats:
        captions.extend(b["captions"])

    def scene_for_idx(i: int):
        if i == 0:
            return True, lambda fr, lt, dur: render_top10_hook(fr, lt, dur, plan["hook"])
        if i == 11:
            return True, lambda fr, lt, dur: render_top10_cta(fr, lt, dur, plan["cta"])
        j_idx = i - 1
        job = jobs_list[j_idx]
        rank = int(job.get("rank", 10 - j_idx))
        is_dark = (rank == 1) or (j_idx % 2 == 0)
        return is_dark, (lambda jj, ji, dk: lambda fr, lt, dur: render_top10_job(fr, lt, dur, jj, ji, dk))(job, j_idx, is_dark)

    ff_cmd = [
        "ffmpeg", "-y", "-f", "rawvideo", "-vcodec", "rawvideo", "-s", f"{W}x{H}",
        "-pix_fmt", "rgb24", "-r", str(FPS), "-i", "-",
        "-c:v", "libx264", "-profile:v", "high", "-level", "4.1",
        "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", str(video_raw),
    ]
    proc = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

    for fi in range(total_frames):
        t = fi / FPS
        idx = len(beats) - 1
        for bi, b in enumerate(beats):
            if b["scene_start"] <= t < b["scene_end"]:
                idx = bi
                break
        cur_b = beats[idx]
        lt = t - cur_b["scene_start"]
        is_dark, fn = scene_for_idx(idx)
        frame = (BG_DARK if is_dark else BG_LIGHT).copy()
        fn(frame, lt, cur_b["scene_dur"])

        if idx > 0 and lt < 0.18:
            prev_b = beats[idx - 1]
            prev_dark, prev_fn = scene_for_idx(idx - 1)
            pframe = (BG_DARK if prev_dark else BG_LIGHT).copy()
            prev_fn(pframe, t - prev_b["scene_start"], prev_b["scene_dur"])
            alpha = ease_in_out(lt / 0.18)
            arr = (np.asarray(pframe, dtype=np.float32) * (1 - alpha) + np.asarray(frame, dtype=np.float32) * alpha).astype(np.uint8)
            frame = Image.fromarray(arr)

        draw = ImageDraw.Draw(frame)
        active_cap = next((c for c in captions if c["start"] <= t <= c["end"] + 0.12), None)
        draw_caption(draw, active_cap, t, is_dark)
        draw.rectangle((0, H - 18, int(W * clamp(t / total_dur)), H - 6), fill=GOLD if idx == 10 else EMERALD)
        proc.stdin.write(frame.tobytes())

    proc.stdin.close()
    if proc.wait() != 0:
        raise RuntimeError(proc.stderr.read().decode(errors="ignore"))

    sfx_events = [(beats[0]["scene_start"] + 0.04, str(SFX_DIR / "icon_pop_up_ui_sfx_05.mp3"), -12)]
    for ji in range(1, 11):
        sfx_name = "short_whoosh_1.mp3" if ji % 2 == 1 else "short_whoosh_2.mp3"
        sfx_events.append((beats[ji]["scene_start"], str(SFX_DIR / sfx_name), -16))
    sfx_events.append((beats[10]["scene_start"] + 0.12, str(SFX_DIR / "quick_win.mp3"), -11))
    sfx_events.append((beats[11]["scene_start"], str(SFX_DIR / "pop_up.mp3"), -13))

    _mux_audio_and_sfx(video_raw, out_mp4, beats, sfx_events, music_key, total_dur)
