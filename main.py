import asyncio
import datetime
import io
import json
import math
import os
import random
import urllib.request
from collections import defaultdict, deque

import discord
from discord.ext import commands, tasks
from dotenv import load_dotenv
from PIL import Image, ImageDraw, ImageFont

load_dotenv()

TOKEN_ENV_VAR = "TOKEN"
ALLOWED_ROLE_NAME = "high staff"
MANAGEMENT_ROLE_NAME = "management"
JAIL_CHANNEL_NAME = "jail-chat"
JAIL_ROLE_NAME = "jail"
JAILED_ROLES_FILE = "jailed_roles.json"
WARNINGS_CHANNEL_NAME = "تحذيرات"
WARNINGS_DATA_FILE = "warnings_data.json"
WELCOME_CONFIG_FILE = "welcome_config.json"
EXTRA_POINTS_FILE = "extra_points.json"
ADMIN_DUTY_LOG_CHANNEL_NAME = "لوق-الادارة"
ADMIN_REQUESTS_CHANNEL_NAME = "طلبات-الادارة"


def load_json_dict(path: str, default: dict) -> dict:
    if not os.path.exists(path):
        return dict(default)
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return data
    except Exception as exc:
        print(f"Failed to load {path}: {exc}")
    return dict(default)


def save_json_dict(path: str, data: dict) -> None:
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as exc:
        print(f"Failed to save {path}: {exc}")


def load_jailed_roles() -> dict:
    raw = load_json_dict(JAILED_ROLES_FILE, {})
    return {str(k): [int(r) for r in v] for k, v in raw.items() if isinstance(v, list)}


def save_jailed_roles(data: dict) -> None:
    save_json_dict(JAILED_ROLES_FILE, data)


def load_warnings_data() -> dict:
    raw = load_json_dict(WARNINGS_DATA_FILE, {})
    cleaned = {}
    for k, v in raw.items():
        if isinstance(v, dict):
            cleaned[str(k)] = {
                "count": max(0, int(v.get("count", 0))),
                "reasons": [str(r) for r in v.get("reasons", []) if isinstance(r, str)],
            }
        elif isinstance(v, int):
            cleaned[str(k)] = {"count": max(0, v), "reasons": []}
    return cleaned


def save_warnings_data(data: dict) -> None:
    save_json_dict(WARNINGS_DATA_FILE, data)


def load_welcome_config() -> dict:
    default_cfg = {
        "enabled": True,
        "channel_id": None,
        "image_url": "",
        "message": "أهلاً بك {user} في {server}! رقمك: {count}",
    }
    data = load_json_dict(WELCOME_CONFIG_FILE, default_cfg)
    merged = dict(default_cfg)
    merged.update(data)
    return merged


def save_welcome_config(cfg: dict) -> None:
    save_json_dict(WELCOME_CONFIG_FILE, cfg)


def load_extra_points() -> dict:
    raw = load_json_dict(EXTRA_POINTS_FILE, {})
    return {str(k): int(v) for k, v in raw.items()}


def save_extra_points(data: dict) -> None:
    save_json_dict(EXTRA_POINTS_FILE, data)


def has_high_staff_role(member: discord.abc.User) -> bool:
    if not isinstance(member, discord.Member):
        return False
    return any(role.name.strip().lower() == ALLOWED_ROLE_NAME for role in member.roles)


def has_management_or_high_staff_role(member: discord.abc.User) -> bool:
    if not isinstance(member, discord.Member):
        return False
    allowed_names = {ALLOWED_ROLE_NAME, MANAGEMENT_ROLE_NAME}
    return any(role.name.strip().lower() in allowed_names for role in member.roles)


def resolve_target_member(ctx: commands.Context, arg_member=None) -> discord.Member:
    if ctx.message and ctx.message.mentions:
        for m in ctx.message.mentions:
            if isinstance(m, discord.Member):
                return m
    if isinstance(arg_member, discord.Member):
        return arg_member
    if isinstance(ctx.author, discord.Member):
        return ctx.author
    raise commands.MemberNotFound(str(arg_member or ""))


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


def draw_centered_text(draw: ImageDraw.ImageDraw, cx: int, cy: int, text: str, font: ImageFont.ImageFont, fill) -> None:
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    draw.text((cx - tw // 2, cy - th // 2 - bbox[1]), text, fill=fill, font=font)


def build_fresh_member_card_base(width: int = 1160, height: int = 470) -> Image.Image:
    img = Image.new("RGB", (width, height), (14, 15, 18))
    draw = ImageDraw.Draw(img)

    for layer in range(10):
        y_base = 48 + layer * 42
        pts = []
        for x in range(0, width + 32, 32):
            wave = (
                int(24 * math.sin((x + layer * 70) * 0.008))
                + int(12 * math.cos((x - layer * 35) * 0.016))
            )
            pts.append((x, y_base + wave))
        shade = 22 + (layer % 4) * 5
        draw.line(pts, fill=(shade, shade + 1, shade + 3), width=3)

    draw.ellipse([190, 22, 265, 97], fill=(30, 32, 37))
    draw.polygon([(945, 72), (1022, 72), (983, 142)], fill=(45, 48, 54))
    draw.polygon([(0, 395), (260, 250), (540, 365), (840, 230), (1160, 340), (1160, 470), (0, 470)], fill=(20, 22, 26))

    frame_poly = [
        (12, 12),
        (988, 12),
        (1022, 54),
        (1092, 54),
        (1148, 110),
        (1148, 458),
        (12, 458),
    ]
    draw.polygon(frame_poly, fill=(26, 28, 33), outline=(228, 232, 240))
    draw.line([(12, 12), (988, 12), (1022, 54), (1092, 54), (1148, 110)], fill=(245, 247, 252), width=3)

    labels = ["invites", "inpublic", "deafen", "undeafen"]
    lbl_font = load_font(20, bold=False)
    for idx, lbl in enumerate(labels):
        y_lbl = 22 + idx * 106
        bbox = draw.textbbox((0, 0), lbl, font=lbl_font)
        lw = bbox[2] - bbox[0]
        draw.text((154 - lw // 2, y_lbl), lbl, fill=(242, 245, 250), font=lbl_font)

        y_box = y_lbl + 28
        draw.rectangle([52, y_box, 256, y_box + 54], fill=(10, 11, 14), outline=(58, 62, 70), width=2)

    draw.ellipse([323, 84, 547, 308], fill=(18, 20, 24), outline=(235, 238, 245), width=3)

    mic_x, mic_y = 636, 134
    draw.rounded_rectangle([mic_x, mic_y, mic_x + 28, mic_y + 44], radius=14, fill=(42, 45, 52), outline=(215, 220, 230), width=2)
    draw.arc([mic_x - 8, mic_y + 10, mic_x + 36, mic_y + 54], start=0, end=180, fill=(215, 220, 230), width=2)
    draw.line([(mic_x + 14, mic_y + 54), (mic_x + 14, mic_y + 66)], fill=(215, 220, 230), width=2)
    draw.line([(mic_x + 3, mic_y + 66), (mic_x + 25, mic_y + 66)], fill=(215, 220, 230), width=2)
    draw.rounded_rectangle([702, 150, 1086, 206], radius=28, fill=(14, 15, 19), outline=(72, 76, 86), width=2)

    ch_x, ch_y = 634, 282
    draw.rounded_rectangle([ch_x, ch_y, ch_x + 52, ch_y + 42], radius=10, fill=(65, 69, 78), outline=(145, 150, 162), width=2)
    draw.line([(ch_x + 11, ch_y + 15), (ch_x + 41, ch_y + 15)], fill=(235, 238, 245), width=2)
    draw.line([(ch_x + 11, ch_y + 26), (ch_x + 31, ch_y + 26)], fill=(235, 238, 245), width=2)
    draw.rounded_rectangle([702, 296, 1086, 352], radius=28, fill=(14, 15, 19), outline=(72, 76, 86), width=2)

