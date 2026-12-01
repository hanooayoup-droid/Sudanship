import asyncio
import datetime
import io
import math
import os
import random
from collections import defaultdict, deque
from typing import Deque, Dict, List, Optional, Set, Tuple

import discord
from discord.ext import commands, tasks
from dotenv import load_dotenv
from PIL import Image, ImageDraw, ImageFont

load_dotenv()

# Token is provided at runtime via Railway environment variable: TOKEN
TOKEN_ENV_VAR = "TOKEN"
ALLOWED_ROLE_NAME = "high staff"
JAIL_CHANNEL_NAME = "jail-chat"
JAIL_ROLE_NAME = "jail"


def has_high_staff_role(member: discord.abc.User) -> bool:
    if not isinstance(member, discord.Member):
        return False
    return any(role.name.strip().lower() == ALLOWED_ROLE_NAME for role in member.roles)


def load_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf" if bold else "/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf",
        "arial.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


async def generate_reference_style_card(
    member: discord.Member,
    invites_count: int,
    inpublic_mins: int,
    deafen_mins: int,
    undeafen_mins: int,
    voice_lvl: int,
    voice_ex: int,
    voice_pct: int,
    chat_lvl: int,
    chat_ex: int,
    chat_pct: int,
) -> discord.File:
    width, height = 1160, 470
    img = Image.new("RGB", (width, height), (12, 13, 16))
    draw = ImageDraw.Draw(img)

    for i in range(14):
        y_base = 35 + i * 32
        wave_pts = []
        for x in range(0, width + 25, 25):
            y_val = y_base + int(12 * math.sin((x + i * 40) * 0.011))
            wave_pts.append((x, y_val))
        draw.line(wave_pts, fill=(24, 26, 32), width=2)

    notch_poly = [
        (16, 14),
        (985, 14),
        (1018, 52),
        (1092, 52),
        (1144, 104),
        (1144, 456),
        (16, 456),
    ]
    draw.polygon(notch_poly, fill=(18, 20, 25), outline=(235, 238, 245))
    draw.line([(16, 14), (985, 14), (1018, 52), (1092, 52), (1144, 104)], fill=(255, 255, 255), width=3)

    left_stats = [
        ("invites", str(invites_count)),
        ("inpublic", str(inpublic_mins)),
        ("deafen", str(deafen_mins)),
        ("undeafen", str(undeafen_mins)),
    ]
    box_x0, box_x1 = 56, 252
    start_y = 26
    box_h = 74
    gap_y = 32

    label_font = load_font(20, bold=False)
    val_font = load_font(26, bold=True)

    for idx, (st_label, st_val) in enumerate(left_stats):
        y_top = start_y + idx * (box_h + gap_y)
        draw.text(((box_x0 + box_x1) // 2 - 36, y_top), st_label, fill=(255, 255, 255), font=label_font)
        rect_top = y_top + 26
        draw.rectangle([box_x0, rect_top, box_x1, rect_top + 48], fill=(24, 27, 34), outline=(215, 220, 230), width=2)
        text_w = len(st_val) * 14
        draw.text(((box_x0 + box_x1) // 2 - text_w // 2, rect_top + 10), st_val, fill=(255, 255, 255), font=val_font)

    av_size = 220
    av_cx, av_cy = 435, 198
    av_x0, av_y0 = av_cx - av_size // 2, av_cy - av_size // 2

    draw.ellipse([av_x0 - 5, av_y0 - 5, av_x0 + av_size + 5, av_y0 + av_size + 5], outline=(255, 255, 255), width=3)

    avatar_img: Optional[Image.Image] = None
    try:
        avatar_bytes = await member.display_avatar.replace(size=256, format="png").read()
        avatar_img = Image.open(io.BytesIO(avatar_bytes)).convert("RGB").resize((av_size, av_size))
    except Exception:
        avatar_img = None

    if avatar_img is not None:
        mask = Image.new("L", (av_size, av_size), 0)
        ImageDraw.Draw(mask).ellipse([0, 0, av_size, av_size], fill=255)
        img.paste(avatar_img, (av_x0, av_y0), mask)
    else:
        draw.ellipse([av_x0, av_y0, av_x0 + av_size, av_y0 + av_size], fill=(32, 36, 44))

    display_name = member.display_name[:20]
    pill_w = max(180, len(display_name) * 16 + 44)
    pill_x0 = av_cx - pill_w // 2
    pill_y0 = av_y0 + av_size + 18
    draw.rounded_rectangle([pill_x0, pill_y0, pill_x0 + pill_w, pill_y0 + 48], radius=24, fill=(8, 9, 12), outline=(220, 225, 235), width=2)
    draw.text((pill_x0 + 22, pill_y0 + 10), display_name, fill=(255, 255, 255), font=load_font(24, bold=True))

    lvl_font = load_font(30, bold=False)
    ex_font = load_font(24, bold=False)

    mic_x, mic_y = 635, 138
    draw.rounded_rectangle([mic_x, mic_y, mic_x + 26, mic_y + 42], radius=13, fill=(8, 9, 12), outline=(255, 255, 255), width=2)
    draw.arc([mic_x - 8, mic_y + 10, mic_x + 34, mic_y + 52], start=0, end=180, fill=(255, 255, 255), width=2)
    draw.line([(mic_x + 13, mic_y + 52), (mic_x + 13, mic_y + 64)], fill=(255, 255, 255), width=2)
    draw.line([(mic_x + 2, mic_y + 64), (mic_x + 24, mic_y + 64)], fill=(255, 255, 255), width=2)

    v_bar_x0, v_bar_y0, v_bar_x1, v_bar_y1 = 705, 152, 1085, 206
    draw.text((v_bar_x0, v_bar_y0 - 44), f"{voice_lvl} lvl", fill=(255, 255, 255), font=lvl_font)
    draw.text((v_bar_x1 - 115, v_bar_y0 - 38), f"ex: {voice_ex}", fill=(235, 238, 245), font=ex_font)
    draw.rounded_rectangle([v_bar_x0, v_bar_y0, v_bar_x1, v_bar_y1], radius=27, fill=(26, 29, 36), outline=(140, 146, 158), width=2)
    v_fill_w = max(54, int(((v_bar_x1 - v_bar_x0 - 8) * max(5, min(100, voice_pct))) / 100))
    draw.rounded_rectangle([v_bar_x0 + 4, v_bar_y0 + 4, v_bar_x0 + 4 + v_fill_w, v_bar_y1 - 4], radius=23, fill=(105, 111, 124))

    ch_x, ch_y = 635, 282
    draw.rounded_rectangle([ch_x, ch_y, ch_x + 52, ch_y + 42], radius=10, fill=(8, 9, 12), outline=(255, 255, 255), width=2)
    draw.line([(ch_x + 11, ch_y + 15), (ch_x + 41, ch_y + 15)], fill=(255, 255, 255), width=2)
    draw.line([(ch_x + 11, ch_y + 26), (ch_x + 31, ch_y + 26)], fill=(255, 255, 255), width=2)

    c_bar_x0, c_bar_y0, c_bar_x1, c_bar_y1 = 705, 296, 1085, 350
    draw.text((c_bar_x0, c_bar_y0 - 44), f"{chat_lvl} lvl", fill=(255, 255, 255), font=lvl_font)
    draw.text((c_bar_x1 - 105, c_bar_y0 - 38), f"ex: {chat_ex}", fill=(235, 238, 245), font=ex_font)
    draw.rounded_rectangle([c_bar_x0, c_bar_y0, c_bar_x1, c_bar_y1], radius=27, fill=(26, 29, 36), outline=(140, 146, 158), width=2)
    c_fill_w = max(54, int(((c_bar_x1 - c_bar_x0 - 8) * max(5, min(100, chat_pct))) / 100))
    draw.rounded_rectangle([c_bar_x0 + 4, c_bar_y0 + 4, c_bar_x0 + 4 + c_fill_w, c_bar_y1 - 4], radius=23, fill=(105, 111, 124))

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return discord.File(buf, filename=f"info_{member.id}.png")


def generate_sudanship_shiny_banner() -> discord.File:
    """توليد بنر SUDANSHIP Server اللامع باللونين الأخضر والأحمر."""
    width, height = 1024, 520
    img = Image.new("RGB", (width, height), (10, 12, 16))
    draw = ImageDraw.Draw(img)

    for idx in range(28):
        shift = idx * 18
        g_pts = []
        r_pts = []
        for x in range(0, width + 24, 24):
            yg = 40 + idx * 16 + int(42 * math.sin((x + shift) * 0.012))
            yr = 55 + idx * 16 + int(38 * math.cos((x - shift) * 0.013))
            g_pts.append((x, yg))
            r_pts.append((x, yr))
        draw.line(g_pts, fill=(22, 163, 74), width=3)
        draw.line(r_pts, fill=(220, 38, 38), width=3)

    swirl_pts = []
    for x in range(80, width - 80, 16):
        ys = height // 2 + int(85 * math.sin(x * 0.011))
        swirl_pts.append((x, ys))
    draw.line(swirl_pts, fill=(235, 240, 248), width=10)

    title_font = load_font(86, bold=True)
    sub_font = load_font(44, bold=True)

    title_text = "SUDANSHIP"
    draw.text((152, 178), title_text, fill=(10, 12, 16), font=title_font)
    draw.text((146, 172), title_text, fill=(255, 255, 255), font=title_font)

    sub_text = "Server"
    draw.text((594, 266), sub_text, fill=(10, 12, 16), font=sub_font)
    draw.text((590, 262), sub_text, fill=(245, 248, 252), font=sub_font)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return discord.File(buf, filename="sudanship_banner.png")


async def build_banner_attachment(guild: discord.Guild) -> discord.File:
    """إرجاع بنر السيرفر الفعلي إن وُجد، وإلا بنر SUDANSHIP Server اللامع كملف دون إظهار رابط نصي."""
    if guild.banner is not None:
        try:
            ext = "gif" if guild.banner.is_animated() else "png"
            banner_bytes = await guild.banner.with_format(ext).with_size(1024).read()
            return discord.File(io.BytesIO(banner_bytes), filename=f"sudanship_banner.{ext}")
        except Exception:
            pass
    return generate_sudanship_shiny_banner()


class TrialVoteView(discord.ui.View):
    """أزرار تصويت بدون إيموجيات (مذنب / برئ) وإصدار الحكم مع تسجيل ملخص الجلسة بدون صور."""

    def __init__(
        self,
        case_id: int,
        guild_id: int,
        channel_id: int,
        admin_id: int,
        defendant: discord.Member,
        accuser: discord.Member,
        judge: discord.Member,
        lawyer: discord.Member,
        charge_reason: str,
        case_archive: Dict[int, dict],
        timeout: float = 180.0,
    ):
        super().__init__(timeout=timeout)
        self.case_id = case_id
        self.guild_id = guild_id
        self.channel_id = channel_id
        self.admin_id = admin_id
        self.defendant = defendant
        self.accuser = accuser
        self.judge = judge
        self.lawyer = lawyer
        self.charge_reason = charge_reason
        self.case_archive = case_archive
        self.votes:
