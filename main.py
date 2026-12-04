import asyncio
import datetime
import io
import json
import math
import os
import random
import re
import urllib.request
from collections import defaultdict, deque
from zoneinfo import ZoneInfo

import discord
from discord.ext import commands, tasks
from dotenv import load_dotenv
from PIL import Image, ImageDraw, ImageFont, ImageSequence

load_dotenv()

TOKEN_ENV_VAR = "TOKEN"
ALLOWED_ROLE_NAME = "high staff"
MANAGEMENT_ROLE_NAME = "management"
JAIL_CHANNEL_NAME = "jail-chat"
JAIL_ROLE_NAME = "jail"
JAILED_ROLES_FILE = "jailed_roles.json"
WARNINGS_DATA_FILE = "warnings_data.json"
WELCOME_CONFIG_FILE = "welcome_config.json"
EXTRA_POINTS_FILE = "extra_points.json"
ACTIVITY_HISTORY_FILE = "server_activity_history.json"
REMINDERS_FILE = "reminders_data.json"
STAFF_MONITORING_FILE = "staff_monitoring_weekly.json"
DEFAULT_TIMEZONE = "Africa/Khartoum"

LOG_ROLE_LABELS = {
    1: "لوق 1 (التحذيرات)",
    2: "لوق 2 (طلبات الإدارة)",
    3: "لوق 3 (رقابة الإدارة)",
    4: "لوق 4 (الإدارة والدوام)",
    5: "لوق 5 (التقرير)",
    6: "لوق 6 (الزاجل والاعترافات)",
}

PALETTE_COLORS = [
    ("أحمر", 0xE74C3C),
    ("أزرق", 0x3498DB),
    ("أخضر", 0x2ECC71),
    ("أصفر", 0xF1C40F),
    ("بنفسجي", 0x9B59B6),
    ("برتقالي", 0xE67E22),
    ("وردي", 0xFF69B4),
    ("سماوي", 0x1ABC9C),
    ("أبيض", 0xECF0F1),
    ("رمادي", 0x95A5A6),
]

WEEK_DAYS_AR = [
    ("sat", "السبت"),
    ("sun", "الأحد"),
    ("mon", "الإثنين"),
    ("tue", "الثلاثاء"),
    ("wed", "الأربعاء"),
    ("thu", "الخميس"),
    ("fri", "الجمعة"),
]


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


def load_activity_history() -> dict:
    raw = load_json_dict(ACTIVITY_HISTORY_FILE, {})
    raw.setdefault("weeks", {})
    raw.setdefault("guild_timezones", {})
    raw.setdefault("auto_report_guilds", [])
    raw.setdefault("log_channels", {})
    raw.setdefault("announced_log_channels", [])
    return raw


def save_activity_history(data: dict) -> None:
    save_json_dict(ACTIVITY_HISTORY_FILE, data)


def load_reminders_data() -> dict:
    raw = load_json_dict(REMINDERS_FILE, {})
    raw.setdefault("items", [])
    return raw


def save_reminders_data(data: dict) -> None:
    save_json_dict(REMINDERS_FILE, data)


def load_staff_monitoring_data() -> dict:
    raw = load_json_dict(STAFF_MONITORING_FILE, {})
    raw.setdefault("guilds", {})
    return raw


def save_staff_monitoring_data(data: dict) -> None:
    save_json_dict(STAFF_MONITORING_FILE, data)


def has_high_staff_role(member: discord.abc.User) -> bool:
    if not isinstance(member, discord.Member):
        return False
    return any(role.name.strip().lower() == ALLOWED_ROLE_NAME for role in member.roles)


def has_management_role(member: discord.abc.User) -> bool:
    if not isinstance(member, discord.Member):
        return False
    return any(role.name.strip().lower() == MANAGEMENT_ROLE_NAME for role in member.roles)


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

    return img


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
    img = build_fresh_member_card_base(1160, 470)
    draw = ImageDraw.Draw(img)

    val_font = load_font(25, bold=True)
    name_font = load_font(23, bold=True)
    lvl_font = load_font(28, bold=True)
    ex_font = load_font(22, bold=False)

    left_vals = [
        str(invites_count),
        str(inpublic_mins),
        str(deafen_mins),
        str(undeafen_mins),
    ]
    for idx, val_str in enumerate(left_vals):
        y_box = 50 + idx * 106
        draw_centered_text(draw, 154, y_box + 27, val_str, val_font, (255, 255, 255))

    av_size = 214
    av_cx, av_cy = 435, 196
    av_x0, av_y0 = av_cx - av_size // 2, av_cy - av_size // 2

    avatar_img = None
    try:
        avatar_bytes = await member.display_avatar.replace(size=256, format="png").read()
        avatar_img = Image.open(io.BytesIO(avatar_bytes)).convert("RGB").resize((av_size, av_size))
    except Exception:
        avatar_img = None

    if avatar_img is not None:
        mask = Image.new("L", (av_size, av_size), 0)
        ImageDraw.Draw(mask).ellipse([0, 0, av_size, av_size], fill=255)
        img.paste(avatar_img, (av_x0, av_y0), mask)

    display_name = member.display_name[:22]
    nbbox = draw.textbbox((0, 0), display_name, font=name_font)
    nw = nbbox[2] - nbbox[0]
    nh = nbbox[3] - nbbox[1]
    pill_w = max(176, nw + 44)
    pill_h = max(42, nh + 18)
    pill_x0 = av_cx - pill_w // 2
    pill_y0 = av_y0 + av_size + 14
    draw.rounded_rectangle(
        [pill_x0, pill_y0, pill_x0 + pill_w, pill_y0 + pill_h],
        radius=pill_h // 2,
        fill=(10, 11, 14),
        outline=(235, 238, 245),
        width=2,
    )
    draw_centered_text(draw, pill_x0 + pill_w // 2, pill_y0 + pill_h // 2, display_name, name_font, (255, 255, 255))

    v_x0, v_y0, v_x1, v_y1 = 704, 152, 1084, 204
    v_lvl_txt = f"{voice_lvl} lvl"
    v_ex_txt = f"ex: {voice_ex}"
    draw.text((v_x0, v_y0 - 42), v_lvl_txt, fill=(255, 255, 255), font=lvl_font)
    vex_bbox = draw.textbbox((0, 0), v_ex_txt, font=ex_font)
    draw.text((v_x1 - (vex_bbox[2] - vex_bbox[0]), v_y0 - 36), v_ex_txt, fill=(240, 242, 248), font=ex_font)
    v_fill_w = max(52, int(((v_x1 - v_x0 - 8) * max(5, min(100, voice_pct))) / 100))
    draw.rounded_rectangle(
        [v_x0 + 4, v_y0 + 4, v_x0 + 4 + v_fill_w, v_y1 - 4],
        radius=max(10, (v_y1 - v_y0 - 8) // 2),
        fill=(118, 124, 136),
    )

    c_x0, c_y0, c_x1, c_y1 = 704, 298, 1084, 350
    c_lvl_txt = f"{chat_lvl} lvl"
    c_ex_txt = f"ex: {chat_ex}"
    draw.text((c_x0, c_y0 - 42), c_lvl_txt, fill=(255, 255, 255), font=lvl_font)
    cex_bbox = draw.textbbox((0, 0), c_ex_txt, font=ex_font)
    draw.text((c_x1 - (cex_bbox[2] - cex_bbox[0]), c_y0 - 36), c_ex_txt, fill=(240, 242, 248), font=ex_font)
    c_fill_w = max(52, int(((c_x1 - c_x0 - 8) * max(5, min(100, chat_pct))) / 100))
    draw.rounded_rectangle(
        [c_x0 + 4, c_y0 + 4, c_x0 + 4 + c_fill_w, c_y1 - 4],
        radius=max(10, (c_y1 - c_y0 - 8) // 2),
        fill=(118, 124, 136),
    )

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return discord.File(buf, filename=f"info_{member.id}.png")


def generate_sudanship_shiny_banner() -> discord.File:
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

    draw.text((152, 178), "SUDANSHIP", fill=(10, 12, 16), font=title_font)
    draw.text((146, 172), "SUDANSHIP", fill=(255, 255, 255), font=title_font)
    draw.text((594, 266), "Server", fill=(10, 12, 16), font=sub_font)
    draw.text((590, 262), "Server", fill=(245, 248, 252), font=sub_font)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return discord.File(buf, filename="sudanship_banner.png")


async def build_banner_attachment(guild: discord.Guild) -> discord.File:
    if guild.banner is not None:
        try:
            ext = "gif" if guild.banner.is_animated() else "png"
            banner_bytes = await guild.banner.with_format(ext).with_size(1024).read()
            return discord.File(io.BytesIO(banner_bytes), filename=f"sudanship_banner.{ext}")
        except Exception:
            pass
    return generate_sudanship_shiny_banner()


async def send_leaderboard_embed_with_banner(
    ctx: commands.Context,
    title: str,
    subtitle: str,
    entries: list,
    color: discord.Color = discord.Color.gold(),
) -> None:
    medals = {1: "🥇", 2: "🥈", 3: "🥉"}
    lines = []
    for idx, (user_id, metric_text) in enumerate(entries[:10], start=1):
        badge = medals.get(idx, f"**#{idx}**")
        lines.append(f"{badge} <@{user_id}> — **{metric_text}**")

    body = "\n\n".join(lines) if lines else "لا يوجد متصدرون مسجلون حالياً."
    banner_file = await build_banner_attachment(ctx.guild)
    embed = discord.Embed(
        title=f"## {title}",
        description=f"**{subtitle}**\n\n{body}",
        color=color,
        timestamp=discord.utils.utcnow(),
    )
    embed.set_image(url=f"attachment://{banner_file.filename}")
    await ctx.send(embed=embed, file=banner_file)


def _format_clean_body(raw_msg: str) -> str:
    formatted_lines = [line.strip() for line in raw_msg.splitlines() if line.strip()]
    return "\n\n".join(formatted_lines) if formatted_lines else raw_msg.strip()


async def _find_member_smart(guild: discord.Guild, query: str):
    q = (query or "").strip()
    if not q:
        return None

    if not guild.chunked:
        try:
            await guild.chunk(cache=True)
        except Exception:
            pass

    cleaned = q.strip("<@!>").strip()
    if cleaned.isdigit():
        m = guild.get_member(int(cleaned))
        if m is not None:
            return m
        try:
            m = await guild.fetch_member(int(cleaned))
            if m is not None:
                return m
        except Exception:
            pass

    lower_q = q.lower().lstrip("@")
    for m in guild.members:
        if (
            m.name.lower() == lower_q
            or m.display_name.lower() == lower_q
            or (getattr(m, "global_name", None) and m.global_name.lower() == lower_q)
        ):
            return m

    for m in guild.members:
        if (
            lower_q in m.name.lower()
            or lower_q in m.display_name.lower()
            or (getattr(m, "global_name", None) and lower_q in m.global_name.lower())
        ):
            return m

    try:
        found = await guild.query_members(query=lower_q, limit=5)
        if found:
            return found[0]
    except Exception:
        pass

    return None


def detect_log_slot_from_channel_name(channel_name: str):
    name = (channel_name or "").strip().lower()
    m = re.fullmatch(r"log[\s_-]*([1-6])", name)
    if m:
        return int(m.group(1))
    m2 = re.search(r"\blog[\s_-]*([1-6])\b", name)
    if m2:
        return int(m2.group(1))
    return None


def register_log_channel(guild: discord.Guild, channel: discord.TextChannel, slot: int) -> None:
    g_logs = activity_history.setdefault("log_channels", {}).setdefault(str(guild.id), {})
    g_logs[str(slot)] = channel.id
    save_activity_history(activity_history)


def get_manual_log_channel(guild: discord.Guild, slot: int):
    g_logs = activity_history.get("log_channels", {}).get(str(guild.id), {})
    ch_id = g_logs.get(str(slot))
    if ch_id:
        ch = guild.get_channel(int(ch_id))
        if isinstance(ch, discord.TextChannel):
            return ch
    for ch in guild.text_channels:
        if detect_log_slot_from_channel_name(ch.name) == slot:
            register_log_channel(guild, ch, slot)
            return ch
    return None


async def announce_log_slot_if_needed(guild: discord.Guild, channel: discord.TextChannel, slot: int) -> None:
    register_log_channel(guild, channel, slot)
    announced = activity_history.setdefault("announced_log_channels", [])
    marker = f"{guild.id}:{channel.id}:{slot}"
    if marker in announced:
        return
    announced.append(marker)
    save_activity_history(activity_history)
    label = LOG_ROLE_LABELS.get(slot, f"لوق {slot}")
    try:
        await channel.send(f"تم استشعار **{label}** في {channel.mention} وبدأ الشغل.")
    except discord.Forbidden:
        pass


async def _log_zajel_or_confession(
    guild: discord.Guild,
    kind_label: str,
    sender: discord.Member,
    recipient: discord.Member,
    body_text: str,
) -> None:
    log_ch = get_manual_log_channel(guild, 6)
    if log_ch is None:
        return
    clean_body = _format_clean_body(body_text)
    embed = discord.Embed(
        title=f"لوق {kind_label} جديد",
        description=f"## {clean_body}",
        color=discord.Color.blurple() if kind_label == "زاجل" else discord.Color.purple(),
        timestamp=discord.utils.utcnow(),
    )
    embed.add_field(name="المرسل", value=f"{sender.mention} (`{sender.id}`)", inline=True)
    embed.add_field(name="المستلم", value=f"{recipient.mention} (`{recipient.id}`)", inline=True)
    try:
        await log_ch.send(embed=embed)
    except discord.Forbidden:
        pass


async def _log_zajel_reply(
    guild: discord.Guild,
    kind_label: str,
    replier: discord.Member,
    original_sender: discord.Member,
    reply_text: str,
) -> None:
    log_ch = get_manual_log_channel(guild, 6)
    if log_ch is None:
        return
    clean_reply = _format_clean_body(reply_text)
    embed = discord.Embed(
        title=f"لوق رد على {kind_label}",
        description=f"{replier.mention} رد على {original_sender.mention} في {kind_label}\n\n## {clean_reply}",
        color=discord.Color.green(),
        timestamp=discord.utils.utcnow(),
    )
    embed.add_field(name="العضو الذي رد", value=f"{replier.mention} (`{replier.id}`)", inline=True)
    embed.add_field(name="العضو المرسل الأصلي", value=f"{original_sender.mention} (`{original_sender.id}`)", inline=True)
    try:
        await log_ch.send(embed=embed)
    except discord.Forbidden:
        pass


class ZajelReplyModal(discord.ui.Modal, title="الرد عبر زاجل"):
    reply_input = discord.ui.TextInput(
        label="اكتب ردك",
        style=discord.TextStyle.paragraph,
        placeholder="اكتب ردك هنا...",
        required=True,
        max_length=1500,
    )

    def __init__(self, guild_id: int, original_sender_id: int, kind_label: str):
        super().__init__()
        self.guild_id = guild_id
        self.original_sender_id = original_sender_id
        self.kind_label = kind_label

    async def on_submit(self, interaction: discord.Interaction) -> None:
        reply_text = self.reply_input.value.strip()
        if not reply_text:
            await interaction.response.send_message("نص الرد فارغ.", ephemeral=True)
            return

        guild = bot.get_guild(self.guild_id)
        if guild is None:
            for g in bot.guilds:
                if g.get_member(self.original_sender_id) or g.get_member(interaction.user.id):
                    guild = g
                    break

        if guild is None:
            await interaction.response.send_message("تعذر العثور على السيرفر لإرسال الرد.", ephemeral=True)
            return

        original_sender = guild.get_member(self.original_sender_id)
        if original_sender is None:
            try:
                original_sender = await guild.fetch_member(self.original_sender_id)
            except Exception:
                original_sender = None

        if original_sender is None:
            await interaction.response.send_message("لم يعد العضو المرسل موجوداً في السيرفر.", ephemeral=True)
            return

        replier_member = guild.get_member(interaction.user.id)
        if replier_member is None and isinstance(interaction.user, discord.Member):
            replier_member = interaction.user

        clean_reply = _format_clean_body(reply_text)

        if replier_member is not None:
            await _log_zajel_reply(
                guild=guild,
                kind_label=self.kind_label,
                replier=replier_member,
                original_sender=original_sender,
                reply_text=clean_reply,
            )

        direct_reply_embed = discord.Embed(
            description=f"## {clean_reply}",
            color=discord.Color.dark_theme(),
            timestamp=discord.utils.utcnow(),
        )

        sent_directly = False
        try:
            await original_sender.send(
                content=f"وصلك رد على {self.kind_label} 🤍",
                embed=direct_reply_embed,
                view=ZajelIncomingMessageView(
                    guild_id=guild.id,
                    original_sender_id=interaction.user.id,
                    kind_label=self.kind_label,
                ),
            )
            sent_directly = True
        except (discord.Forbidden, discord.HTTPException):
            sent_directly = False

        if sent_directly:
            await interaction.response.send_message(
                "تم إرسال ردك بنجاح.",
                ephemeral=True,
            )
        else:
            await interaction.response.send_message(
                "تعذر إرسال الرد لأن خاص العضو مغلق حالياً.",
                ephemeral=True,
            )


class ZajelIncomingMessageView(discord.ui.View):
    def __init__(self, guild_id: int, original_sender_id: int, kind_label: str):
        super().__init__(timeout=None)
        self.guild_id = guild_id
        self.original_sender_id = original_sender_id
        self.kind_label = kind_label

    @discord.ui.button(label="رد", style=discord.ButtonStyle.secondary, custom_id="sudanship_zajel_reply_btn")
    async def reply_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.send_modal(
            ZajelReplyModal(
                guild_id=self.guild_id,
                original_sender_id=self.original_sender_id,
                kind_label=self.kind_label,
            )
        )


class ZajelSendModal(discord.ui.Modal):
    recipient_input = discord.ui.TextInput(
        label="المستلم (منشن أو ID أو اسم أو يوزر)",
        placeholder="مثال: @username أو 123456789012345678 أو الاسم",
        required=True,
        max_length=100,
    )
    message_input = discord.ui.TextInput(
        label="رسالتك",
        style=discord.TextStyle.paragraph,
        placeholder="اكتب رسالتك هنا...",
        required=True,
        max_length=1500,
    )

    def __init__(self, kind_label: str = "زاجل", prompt_prefix: str = "وصلك زاجل من عضو 🤍"):
        super().__init__(title=f"ارسال {kind_label}")
        self.kind_label = kind_label
        self.prompt_prefix = prompt_prefix

    async def on_submit(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message("يجب استخدام هذه اللوحة داخل السيرفر.", ephemeral=True)
            return

        if interaction.channel is not None:
            zajel_panel_channels[(guild.id, interaction.user.id)] = interaction.channel.id

        target = await _find_member_smart(guild, self.recipient_input.value)
        if target is None or target.bot:
            await interaction.response.send_message("لم يتم العثور على العضو المحدد في السيرفر.", ephemeral=True)
            return

        user_msg = self.message_input.value.strip()
        if not user_msg:
            await interaction.response.send_message("نص الرسالة فارغ.", ephemeral=True)
            return

        clean_body = _format_clean_body(user_msg)
        dm_embed = discord.Embed(
            description=f"## {clean_body}",
            color=discord.Color.dark_theme(),
            timestamp=discord.utils.utcnow(),
        )
        try:
            await target.send(
                content=self.prompt_prefix,
                embed=dm_embed,
                view=ZajelIncomingMessageView(
                    guild_id=guild.id,
                    original_sender_id=interaction.user.id,
                    kind_label=self.kind_label,
                ),
            )
            if isinstance(interaction.user, discord.Member):
                await _log_zajel_or_confession(
                    guild=guild,
                    kind_label=self.kind_label,
                    sender=interaction.user,
                    recipient=target,
                    body_text=user_msg,
                )
            await interaction.response.send_message(
                f"تم ارسال {self.kind_label} بنجاح.",
                ephemeral=True,
            )
        except (discord.Forbidden, discord.HTTPException):
            await interaction.response.send_message("حسابه مغلق خاص ولا يمكن إرسال الرسالة له.", ephemeral=True)


class ZajelPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="ارسال زاجل", style=discord.ButtonStyle.secondary, custom_id="sudanship_zajel_send_btn")
    async def open_zajel_modal(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if interaction.guild is not None and interaction.channel is not None:
            zajel_panel_channels[(interaction.guild.id, interaction.user.id)] = interaction.channel.id
        await interaction.response.send_modal(ZajelSendModal(kind_label="زاجل", prompt_prefix="وصلك زاجل من عضو 🤍"))

    @discord.ui.button(label="ارسال اعتراف", style=discord.ButtonStyle.secondary, custom_id="sudanship_confession_send_btn")
    async def open_confession_modal(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if interaction.guild is not None and interaction.channel is not None:
            zajel_panel_channels[(interaction.guild.id, interaction.user.id)] = interaction.channel.id
        await interaction.response.send_modal(ZajelSendModal(kind_label="اعتراف", prompt_prefix="وصلك اعتراف من عضو 🤍"))


class BroadcastConfirmationView(discord.ui.View):
    def __init__(self, author_id: int, announcement_text: str, timeout: float = 120.0):
        super().__init__(timeout=timeout)
        self.author_id = author_id
        self.announcement_text = announcement_text
        self.message = None
        self.resolved = False

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if not has_high_staff_role(interaction.user):
            await interaction.response.send_message("هذا الأمر مخصص لرول high staff فقط.", ephemeral=True)
            return False
        if interaction.user.id != self.author_id:
            await interaction.response.send_message("هذه الأزرار مخصصة لصاحب الأمر فقط.", ephemeral=True)
            return False
        return True

    async def _disable_all_items(self) -> None:
        for item in self.children:
            if isinstance(item, discord.ui.Button):
                item.disabled = True
        if self.message is not None:
            try:
                await self.message.edit(view=self)
            except discord.HTTPException:
                pass

    @discord.ui.button(label="تأكيد الإرسال", style=discord.ButtonStyle.success)
    async def confirm_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if self.resolved:
            await interaction.response.send_message("تم التعامل مع هذا الطلب مسبقاً.", ephemeral=True)
            return
        self.resolved = True
        await self._disable_all_items()

        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message("يجب استخدام هذا الأمر داخل سيرفر.", ephemeral=True)
            self.stop()
            return

        await interaction.response.edit_message(
            content="جاري إرسال النسخة الخاصة لك والبدء بإرسال الإعلان للأعضاء...",
            view=self,
        )

        author_dm_status = "تم الإرسال بنجاح"
        try:
            author_banner = await build_banner_attachment(guild)
            await interaction.user.send(content=self.announcement_text, file=author_banner)
        except discord.Forbidden:
            author_dm_status = "تعذر الإرسال (الرسائل الخاصة مغلقة)"
        except discord.HTTPException as exc:
            author_dm_status = f"تعذر الإرسال ({exc})"

        if not guild.chunked:
            try:
                await guild.chunk(cache=True)
            except discord.HTTPException:
                pass

        targets = [m for m in guild.members if not m.bot and m.id != self.author_id]
        success_count = 0
        failed_count = 0

        for index, member in enumerate(targets):
            try:
                member_banner = await build_banner_attachment(guild)
                await member.send(content=self.announcement_text, file=member_banner)
                success_count += 1
            except (discord.Forbidden, discord.HTTPException):
                failed_count += 1
            if index < len(targets) - 1:
                await asyncio.sleep(0.8)

        report_embed = discord.Embed(
            title="تقرير إرسال الإعلان",
            color=discord.Color.green() if failed_count == 0 else discord.Color.orange(),
            timestamp=discord.utils.utcnow(),
        )
        report_embed.add_field(name="نسخة صاحب الأمر", value=author_dm_status, inline=False)
        report_embed.add_field(name="إجمالي الأعضاء المستهدفين", value=str(len(targets)), inline=True)
        report_embed.add_field(name="الناجح", value=str(success_count), inline=True)
        report_embed.add_field(name="المتعذر", value=str(failed_count), inline=True)

        if self.message is not None:
            try:
                await self.message.edit(content="اكتملت عملية الإرسال.", embed=report_embed, view=self)
            except discord.HTTPException:
                pass
        self.stop()

    @discord.ui.button(label="إلغاء", style=discord.ButtonStyle.danger)
    async def cancel_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if self.resolved:
            await interaction.response.send_message("تم التعامل مع هذا الطلب مسبقاً.", ephemeral=True)
            return
        self.resolved = True
        await self._disable_all_items()
        cancel_embed = discord.Embed(
            title="تم إلغاء الإعلان",
            description="تم إلغاء عملية إرسال الإعلان بواسطة صاحب الأمر.",
            color=discord.Color.red(),
            timestamp=discord.utils.utcnow(),
        )
        await interaction.response.edit_message(content=None, embed=cancel_embed, view=self)
        self.stop()


class AdminLeaveModal(discord.ui.Modal, title="طلب اجازة"):
    duration_input = discord.ui.TextInput(label="مدة الاجازة", placeholder="مثال: 3 ايام", required=True, max_length=80)
    reason_input = discord.ui.TextInput(label="سبب الاجازة", style=discord.TextStyle.paragraph, placeholder="اكتب سبب طلب الاجازة...", required=True, max_length=1000)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        if guild is None:
            return
        req_ch = get_manual_log_channel(guild, 2)
        if req_ch is not None:
            emb = discord.Embed(title="طلب اجازة اداري", color=discord.Color.gold(), timestamp=discord.utils.utcnow())
            emb.add_field(name="الاداري", value=f"{interaction.user.mention} ({interaction.user.display_name})", inline=False)
            emb.add_field(name="المدة", value=self.duration_input.value.strip(), inline=True)
            emb.add_field(name="السبب", value=self.reason_input.value.strip(), inline=False)
            await req_ch.send(embed=emb)
        await interaction.response.send_message("تم ارسال طلب الاجازة للادارة العليا بنجاح.", ephemeral=True)


class AdminComplaintModal(discord.ui.Modal, title="تقديم شكوي"):
    subject_input = discord.ui.TextInput(label="موضوع الشكوى", placeholder="اكتب عنوان او طرف الشكوى", required=True, max_length=120)
    details_input = discord.ui.TextInput(label="تفاصيل الشكوى", style=discord.TextStyle.paragraph, placeholder="اكتب التفاصيل كاملة...", required=True, max_length=1200)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        if guild is None:
            return
        req_ch = get_manual_log_channel(guild, 2)
        if req_ch is not None:
            emb = discord.Embed(title="شكوى ادارية جديدة", color=discord.Color.red(), timestamp=discord.utils.utcnow())
            emb.add_field(name="مقدم الشكوى", value=f"{interaction.user.mention} ({interaction.user.display_name})", inline=False)
            emb.add_field(name="الموضوع", value=self.subject_input.value.strip(), inline=False)
            emb.add_field(name="التفاصيل", value=self.details_input.value.strip(), inline=False)
            await req_ch.send(embed=emb)
        await interaction.response.send_message("تم رفع شكواك للادارة العليا بسرية تامة.", ephemeral=True)


class AdminControlPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="تسجيل حضور", style=discord.ButtonStyle.secondary, custom_id="sudanship_admin_checkin_btn", row=0)
    async def check_in_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        guild = interaction.guild
        if guild is None or not has_management_or_high_staff_role(interaction.user):
            await interaction.response.send_message("هذه اللوحة مخصصة للاداريين فقط.", ephemeral=True)
            return

        key = (guild.id, interaction.user.id)
        now = discord.utils.utcnow()
        active_admin_duties[key] = {
            "start_time": now,
            "start_voice_secs": _get_live_voice_seconds(guild.id, interaction.user.id),
            "start_chat_msgs": chat_msg_counts.get(key, 0),
            "panel_channel_id": interaction.channel.id if interaction.channel else None,
            "completed": False,
            "overdue_reported": False,
        }
        no_checkin_reported.discard(key)

        if isinstance(interaction.user, discord.Member) and has_management_role(interaction.user):
            day_key = get_local_day_key(guild.id, now)
            rec = get_weekly_mgmt_record(guild.id, interaction.user.id, now)
            rec["attendance_checked_in"] = True
            rec["checkin_count"] = int(rec.get("checkin_count", 0)) + 1
            days_att = rec.setdefault("days_attendance", {})
            days_att[day_key] = True
            save_staff_monitoring_data(staff_monitoring_store)
            await _send_management_movement_log(
                guild,
                interaction.user,
                f"سجل {interaction.user.mention} حضوره من لوحة الإدارة",
            )

        tasks_embed = discord.Embed(
            title="تم تسجيل حضورك — المهام اليومية",
            description=(
                "مهامك اليومية المطلوبة:\n"
                "1. التواجد voice ساعة\n"
                "2. تحريك chat 10 دقايق\n\n"
                "البوت يراقب تقدمك تلقائياً، وعند اكتمال المهام سيتم اشعارك وتسجيلها في اللوق."
            ),
            color=discord.Color.blue(),
            timestamp=now,
        )
        await interaction.response.send_message(embed=tasks_embed, ephemeral=True)

    @discord.ui.button(label="طلب اجازة", style=discord.ButtonStyle.secondary, custom_id="sudanship_admin_leave_btn", row=0)
    async def leave_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not has_management_or_high_staff_role(interaction.user):
            await interaction.response.send_message("هذه اللوحة مخصصة للاداريين فقط.", ephemeral=True)
            return
        await interaction.response.send_modal(AdminLeaveModal())

    @discord.ui.button(label="شكوي", style=discord.ButtonStyle.secondary, custom_id="sudanship_admin_complaint_btn", row=0)
    async def complaint_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not has_management_or_high_staff_role(interaction.user):
            await interaction.response.send_message("هذه اللوحة مخصصة للاداريين فقط.", ephemeral=True)
            return
        await interaction.response.send_modal(AdminComplaintModal())

    @discord.ui.button(label="شرح الإدارة", style=discord.ButtonStyle.secondary, custom_id="sudanship_admin_guide_btn", row=1)
    async def guide_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not has_management_or_high_staff_role(interaction.user):
            await interaction.response.send_message("هذه اللوحة مخصصة للاداريين فقط.", ephemeral=True)
            return
        guide_embed = discord.Embed(
            description=(
                "## دليل وشرح مهام الادارة في sudanship\n\n"
                "1.تسجيل الحضور:اظغط تسجيل حضور قبل بدء شفتك لحسب البوت مهامك\n"
                "2.المهام اليومية:\n"
                ".*التواجد في الفويس لمدة ساعة\n"
                ".*تحريك الشات لمدة 10 دقائق\n"
                "3.تسجيل النقاط على point\n"
                "4.يمنع الاساءة للاعضاء او مضايقتهم\n"
                "5.يمنع استخدام timeout او ban الا للضرورة\n"
                "6.يمنع دخول limit room ممتلئ\n\n"
                "اذا لديك عذر انك لن تتواجد اظغط على طلب اجازة واشرح السبب\n"
                "اذا لديك شكوي اظغط شكوي وسوف تراجعه الادارة العليا\n\n"
                "نتمني لكم التوفيق جميعا\n\n"
                "# Sudanship"
            ),
            color=discord.Color.dark_theme(),
        )
        await interaction.response.send_message(embed=guide_embed, ephemeral=True)


class ColorSelectView(discord.ui.View):
    def __init__(self, author_id: int):
        super().__init__(timeout=90.0)
        self.author_id = author_id

    @discord.ui.select(
        placeholder="اختر لونك من القائمة...",
        options=[
            discord.SelectOption(label=f"{i+1}. {name}", value=str(i + 1))
            for i, (name, _) in enumerate(PALETTE_COLORS)
        ],
    )
    async def select_color(self, interaction: discord.Interaction, select: discord.ui.Select) -> None:
        if interaction.user.id != self.author_id:
            await interaction.response.send_message("هذه القائمة مخصصة لصاحب الأمر فقط.", ephemeral=True)
            return
        idx = int(select.values[0]) - 1
        name, val = PALETTE_COLORS[idx]
        role_title = f"Color-{name}"
        role = discord.utils.find(lambda r: r.name.lower() == role_title.lower(), interaction.guild.roles)
        if role is None:
            role = await interaction.guild.create_role(name=role_title, color=discord.Color(val), reason="رتبة لون تفاعلية")
        await interaction.user.add_roles(role)
        await interaction.response.send_message(f"تم تطبيق اللون **{name}**.", ephemeral=True)


intents = discord.Intents.default()
intents.members = True
intents.message_content = True
intents.voice_states = True
intents.invites = True
intents.reactions = True

bot = commands.Bot(command_prefix="-", intents=intents, help_command=None)

recent_channel_activity = defaultdict(lambda: deque(maxlen=50))
chat_msg_counts = defaultdict(int)
voice_seconds_total = defaultdict(int)
voice_deafen_seconds = defaultdict(int)
voice_undeafen_seconds = defaultdict(int)
voice_join_times = {}
invite_use_counts = defaultdict(int)
last_seen_times = {}
last_message_records = {}
radar_alerted_members = set()
jailed_saved_roles = load_jailed_roles()
jail_prepared_guilds = set()
warnings_records = load_warnings_data()
welcome_settings = load_welcome_config()
extra_points_store = load_extra_points()
activity_history = load_activity_history()
reminders_store = load_reminders_data()
staff_monitoring_store = load_staff_monitoring_data()
RESTRICTED_CHAT_GUILDS = set()
INVITE_CACHE = {}
active_admin_duties = {}
no_checkin_reported = set()
member_promotion_tracker = {}
zajel_panel_channels = {}
mgmt_voice_session_starts = {}
mgmt_active_minute_tracker = {}

channel_message_counts = defaultdict(int)
guild_total_messages = defaultdict(int)
guild_total_reactions = defaultdict(int)
guild_total_voice_joins = defaultdict(int)


def is_high_staff_check():
    async def predicate(ctx: commands.Context) -> bool:
        if not has_high_staff_role(ctx.author):
            await ctx.send("هذا الأمر مخصص لرول high staff فقط.")
            return False
        return True
    return commands.check(predicate)


def is_management_or_high_staff_check():
    async def predicate(ctx: commands.Context) -> bool:
        if not has_management_or_high_staff_role(ctx.author):
            await ctx.send("هذا الأمر مخصص لرول management أو high staff فقط.")
            return False
        return True
    return commands.check(predicate)


async def get_warnings_channel(guild: discord.Guild):
    return get_manual_log_channel(guild, 1)


def get_guild_timezone(guild_id: int) -> ZoneInfo:
    tz_map = activity_history.setdefault("guild_timezones", {})
    tz_name = str(tz_map.get(str(guild_id), DEFAULT_TIMEZONE))
    try:
        return ZoneInfo(tz_name)
    except Exception:
        return ZoneInfo(DEFAULT_TIMEZONE)


def get_local_day_key(guild_id: int, now_utc: datetime.datetime = None) -> str:
    now = now_utc or discord.utils.utcnow()
    tz = get_guild_timezone(guild_id)
    return now.astimezone(tz).date().isoformat()


def get_saturday_week_key(guild_id: int, now_utc: datetime.datetime = None) -> str:
    now = now_utc or discord.utils.utcnow()
    tz = get_guild_timezone(guild_id)
    local_dt = now.astimezone(tz)
    # Saturday is weekday() == 5
    days_since_saturday = (local_dt.weekday() - 5) % 7
    saturday_date = (local_dt - datetime.timedelta(days=days_since_saturday)).date()
    return saturday_date.isoformat()


def get_week_day_dates(guild_id: int, week_key_str: str) -> list:
    start_date = datetime.date.fromisoformat(week_key_str)
    result = []
    for idx, (_, ar_name) in enumerate(WEEK_DAYS_AR):
        d = start_date + datetime.timedelta(days=idx)
        result.append((d.isoformat(), ar_name))
    return result


def get_weekly_mgmt_record(guild_id: int, member_id: int, now_utc: datetime.datetime = None) -> dict:
    now = now_utc or discord.utils.utcnow()
    week_key = get_saturday_week_key(guild_id, now)
    day_key = get_local_day_key(guild_id, now)

    guilds_map = staff_monitoring_store.setdefault("guilds", {})
    g_entry = guilds_map.setdefault(str(guild_id), {"week_key": week_key, "day_key": day_key, "members": {}})
    if g_entry.get("week_key") != week_key:
        g_entry["week_key"] = week_key
        g_entry["day_key"] = day_key
        g_entry["members"] = {}
        save_staff_monitoring_data(staff_monitoring_store)

    members_map = g_entry.setdefault("members", {})
    m_rec = members_map.setdefault(
        str(member_id),
        {
            "current_day": day_key,
            "daily_joins": 0,
            "daily_voice_minutes": 0,
            "daily_tickets": 0,
            "daily_reactions": 0,
            "daily_messages": 0,
            "voice_joins": 0,
            "voice_minutes": 0,
            "ticket_claims": 0,
            "reactions": 0,
            "messages": 0,
            "server_minutes": 0,
            "checkin_count": 0,
            "days_attendance": {},
        },
    )

    if m_rec.get("current_day") != day_key:
        m_rec["current_day"] = day_key
        m_rec["daily_joins"] = 0
        m_rec["daily_voice_minutes"] = 0
        m_rec["daily_tickets"] = 0
        m_rec["daily_reactions"] = 0
        m_rec["daily_messages"] = 0
        save_staff_monitoring_data(staff_monitoring_store)

    return m_rec


def get_high_staff_silent_mentions(guild: discord.Guild) -> str:
    mentions = [m.mention for m in guild.members if not m.bot and has_high_staff_role(m)]
    return " ".join(mentions)


async def _send_management_movement_log(guild: discord.Guild, member: discord.Member, movement_text: str) -> None:
    if not has_management_role(member):
        return
    log_ch = get_manual_log_channel(guild, 3)
    if log_ch is None:
        return
    mentions_str = get_high_staff_silent_mentions(guild)
    content = f"{mentions_str}\n{movement_text}".strip() if mentions_str else movement_text
    try:
        await log_ch.send(content=content, silent=True)
    except discord.Forbidden:
        pass


def get_member_warning_entry(guild_id: int, member_id: int) -> dict:
    key = f"{guild_id}:{member_id}"
    entry = warnings_records.get(key)
    if not isinstance(entry, dict):
        entry = {"count": 0, "reasons": []}
        warnings_records[key] = entry
    entry.setdefault("count", 0)
    entry.setdefault("reasons", [])
    return entry


def compute_smart_member_stats(guild_id: int, member_id: int) -> tuple:
    msgs = chat_msg_counts.get((guild_id, member_id), 0)
    v_secs = voice_seconds_total.get((guild_id, member_id), 0)
    d_secs = voice_deafen_seconds.get((guild_id, member_id), 0)
    ud_secs = voice_undeafen_seconds.get((guild_id, member_id), 0)

    active_key = (guild_id, member_id)
    if active_key in voice_join_times:
        joined_at, was_deaf = voice_join_times[active_key]
        elapsed = max(0, int((discord.utils.utcnow() - joined_at).total_seconds()))
        v_secs += elapsed
        if was_deaf:
            d_secs += elapsed
        else:
            ud_secs += elapsed

    invites_cnt = invite_use_counts.get((guild_id, member_id), 0)
    inpublic_mins = v_secs // 60
    deafen_mins = d_secs // 60
    undeafen_mins = ud_secs // 60

    voice_ex = max(0, v_secs // 60)
    voice_lvl = max(1, (voice_ex // 300) + 1)
    voice_pct = max(8, min(100, int(((voice_ex % 300) / 300) * 100)))

    chat_ex = msgs * 25
    chat_lvl = max(1, (chat_ex // 250) + 1)
    chat_pct = max(8, min(100, int(((chat_ex % 250) / 250) * 100)))

    return (
        invites_cnt,
        inpublic_mins,
        deafen_mins,
        undeafen_mins,
        voice_lvl,
        voice_ex,
        voice_pct,
        chat_lvl,
        chat_ex,
        chat_pct,
        msgs,
    )


def get_total_user_points(guild_id: int, user_id: int) -> int:
    stats = compute_smart_member_stats(guild_id, user_id)
    base_pts = stats[10] * 10 + stats[5] * 2
    bonus_pts = int(extra_points_store.get(f"{guild_id}:{user_id}", 0))
    return max(0, base_pts + bonus_pts)


def compute_promotion_progress(guild_id: int, user_id: int) -> dict:
    pts = get_total_user_points(guild_id, user_id)
    tier_step = 500
    promo_rank = (pts // tier_step) + 1
    next_target = promo_rank * tier_step
    remaining = max(0, next_target - pts)
    progress_pct = min(100, int(((pts % tier_step) / tier_step) * 100))
    return {
        "points": pts,
        "promo_rank": promo_rank,
        "next_target": next_target,
        "remaining": remaining,
        "progress_pct": progress_pct,
    }


def track_member_activity_smartly(guild: discord.Guild, member_id: int) -> None:
    key = (guild.id, member_id)
    promo = compute_promotion_progress(guild.id, member_id)
    prev = member_promotion_tracker.get(key)
    now = discord.utils.utcnow()
    member_promotion_tracker[key] = {
        "promo_rank": promo["promo_rank"],
        "points": promo["points"],
        "last_update": now,
    }
    if prev and promo["promo_rank"] > prev.get("promo_rank", 1):
        print(f"Promotion milestone reached in guild {guild.id} for user {member_id}: rank {promo['promo_rank']}")


def parse_duration_seconds(raw: str):
    if not raw:
        return None
    token = raw.strip().lower()
    units = {"s": 1, "ث": 1, "m": 60, "د": 60, "h": 3600, "س": 3600, "d": 86400, "ي": 86400}
    if token.isdigit():
        return int(token) * 60
    if len(token) >= 2 and token[-1] in units and token[:-1].isdigit():
        return int(token[:-1]) * units[token[-1]]
    return None


def parse_reminder_target_time(time_expr: str, tz: ZoneInfo) -> datetime.datetime:
    expr = (time_expr or "").strip().lower()
    now_utc = discord.utils.utcnow()
    now_local = now_utc.astimezone(tz)

    rel_match = re.fullmatch(r"(?:بعد\s*)?(\d+)\s*(ث|ثانية|ثواني|د|دقيقة|دقائق|س|ساعة|ساعات|ي|يوم|أيام|ايام)", expr)
    if rel_match:
        val = int(rel_match.group(1))
        unit = rel_match.group(2)
        if unit.startswith("ث"):
            delta = datetime.timedelta(seconds=val)
        elif unit.startswith("د"):
            delta = datetime.timedelta(minutes=val)
        elif unit.startswith("س"):
            delta = datetime.timedelta(hours=val)
        else:
            delta = datetime.timedelta(days=val)
        return (now_utc + delta).astimezone(datetime.timezone.utc)

    is_pm = any(w in expr for w in ["مساء", "مساءً", "م", "pm"])
    is_am = any(w in expr for w in ["صباح", "صباحاً", "ص", "am"])
    hm_match = re.search(r"(\d{1,2})(?::(\d{2}))?", expr)
    if hm_match:
        hour = int(hm_match.group(1))
        minute = int(hm_match.group(2) or "0")
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            if is_pm and hour < 12:
                hour += 12
            elif is_am and hour == 12:
                hour = 0
            elif not is_pm and not is_am and 1 <= hour <= 11:
                candidate_am = now_local.replace(hour=hour, minute=minute, second=0, microsecond=0)
                if candidate_am > now_local:
                    return candidate_am.astimezone(datetime.timezone.utc)
                candidate_pm = now_local.replace(hour=hour + 12, minute=minute, second=0, microsecond=0)
                if candidate_pm > now_local:
                    return candidate_pm.astimezone(datetime.timezone.utc)
                return (candidate_am + datetime.timedelta(days=1)).astimezone(datetime.timezone.utc)

            target_local = now_local.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if target_local <= now_local:
                target_local += datetime.timedelta(days=1)
            return target_local.astimezone(datetime.timezone.utc)

    raise ValueError("صيغة الوقت غير واضحة. مثال: `8` أو `9 مساءً` أو `20:30` أو `15د` أو `2س`.")


def parse_hex_color(raw: str):
    if not raw:
        return discord.Color.blurple()
    cleaned = raw.strip().lstrip("#")
    if len(cleaned) == 6:
        try:
            return discord.Color(int(cleaned, 16))
        except ValueError:
            return None
    return None


def _extract_role_from_args(ctx: commands.Context, raw_text: str):
    if ctx.message and ctx.message.role_mentions:
        return ctx.message.role_mentions[0]
    cleaned = (raw_text or "").strip().strip("<@&>").strip()
    if cleaned.isdigit():
        return ctx.guild.get_role(int(cleaned))
    if cleaned:
        return discord.utils.find(lambda r: r.name.lower() == cleaned.lower(), ctx.guild.roles)
    return None


def _find_role_in_guild_flexible(guild: discord.Guild, role_query: str):
    q = (role_query or "").strip()
    if not q:
        return None
    m = re.fullmatch(r"<@&(\d+)>", q)
    if m:
        return guild.get_role(int(m.group(1)))
    if q.isdigit():
        return guild.get_role(int(q))
    for r in guild.roles:
        if r.name == q:
            return r
    for r in guild.roles:
        if r.name.strip().lower() == q.lower():
            return r
    return None


def _extract_text_channel_from_text(ctx: commands.Context, raw_text: str):
    if ctx.message and ctx.message.channel_mentions:
        return ctx.message.channel_mentions[0]
    cleaned = (raw_text or "").strip().strip("<#>").strip()
    if cleaned.isdigit():
        ch = ctx.guild.get_channel(int(cleaned))
        if isinstance(ch, discord.TextChannel):
            return ch
    if cleaned:
        return discord.utils.find(lambda c: c.name.lower() == cleaned.lower(), ctx.guild.text_channels)
    return None


def _extract_voice_channel_from_text(ctx: commands.Context, raw_text: str):
    cleaned = (raw_text or "").strip().strip("<#>").strip()
    if cleaned.isdigit():
        ch = ctx.guild.get_channel(int(cleaned))
        if isinstance(ch, discord.VoiceChannel):
            return ch
    if cleaned:
        return discord.utils.find(lambda c: c.name.lower() == cleaned.lower(), ctx.guild.voice_channels)
    return None


def _format_welcome_text(template: str, member: discord.Member, guild: discord.Guild) -> str:
    return (
        template.replace("{user}", member.mention)
        .replace("{username}", member.name)
        .replace("{display_name}", member.display_name)
        .replace("{server}", guild.name)
        .replace("{count}", str(guild.member_count or len(guild.members)))
        .replace("{id}", str(member.id))
    )


async def _send_welcome_for_member(guild: discord.Guild, member: discord.Member, test_channel=None) -> str:
    if not welcome_settings.get("enabled", True) and test_channel is None:
        return "disabled"
    channel = test_channel
    if channel is None:
        ch_id = welcome_settings.get("channel_id")
        if ch_id:
            ch = guild.get_channel(int(ch_id))
            if isinstance(ch, discord.TextChannel):
                channel = ch
        if channel is None:
            channel = guild.system_channel
    if channel is None:
        return "no_channel"

    text = _format_welcome_text(
        str(welcome_settings.get("message") or "أهلاً بك {user} في {server}!"),
        member,
        guild,
    )
    img_url = str(welcome_settings.get("image_url") or "").strip()
    embed = discord.Embed(description=text, color=discord.Color.teal(), timestamp=discord.utils.utcnow())
    embed.set_author(name=member.display_name, icon_url=member.display_avatar.url)
    if img_url.startswith(("http://", "https://")):
        embed.set_image(url=img_url)
    await channel.send(content=member.mention, embed=embed)
    return "sent"


async def _cache_guild_invites(guild: discord.Guild) -> None:
    try:
        invites = await guild.invites()
        INVITE_CACHE[guild.id] = {inv.code: inv.uses for inv in invites}
    except Exception:
        pass


def _get_live_voice_seconds(guild_id: int, member_id: int) -> int:
    total = voice_seconds_total.get((guild_id, member_id), 0)
    active_key = (guild_id, member_id)
    if active_key in voice_join_times:
        joined_at, _ = voice_join_times[active_key]
        total += max(0, int((discord.utils.utcnow() - joined_at).total_seconds()))
    return total


def _format_khartoum_time(dt: datetime.datetime) -> str:
    try:
        local_dt = dt.astimezone(ZoneInfo("Africa/Khartoum"))
    except Exception:
        local_dt = dt + datetime.timedelta(hours=2)
    return local_dt.strftime("%I:%M %p")


def _build_guild_activity_snapshot(guild: discord.Guild) -> dict:
    msgs = guild_total_messages.get(guild.id, 0)
    reactions = guild_total_reactions.get(guild.id, 0)
    v_joins = guild_total_voice_joins.get(guild.id, 0)
    v_mins = sum(_get_live_voice_seconds(guild.id, m.id) for m in guild.members if not m.bot) // 60
    active_ch_list = []
    for ch in guild.text_channels:
        c_msgs = channel_message_counts.get((guild.id, ch.id), 0)
        if c_msgs > 0:
            active_ch_list.append((ch.mention, c_msgs))
    active_ch_list.sort(key=lambda x: x[1], reverse=True)
    score = msgs + reactions * 2 + v_mins * 3 + v_joins * 5
    return {
        "messages": msgs,
        "reactions": reactions,
        "voice_joins": v_joins,
        "voice_minutes": v_mins,
        "score": score,
        "top_channels": active_ch_list[:5],
    }


def _build_weekly_report_embed(guild: discord.Guild, now: datetime.datetime, record_snapshot: bool = True) -> discord.Embed:
    snap = _build_guild_activity_snapshot(guild)
    weeks_map = activity_history.setdefault("weeks", {}).setdefault(str(guild.id), [])
    prev_week = weeks_map[-1] if weeks_map else None

    if prev_week:
        prev_msgs = int(prev_week.get("messages", 0))
        prev_score = int(prev_week.get("score", 0))
        msg_diff = snap["messages"] - prev_msgs
        msg_pct = round((msg_diff / prev_msgs) * 100, 1) if prev_msgs > 0 else (100.0 if snap["messages"] > 0 else 0.0)
        score_pct = round(((snap["score"] - prev_score) / prev_score) * 100, 1) if prev_score > 0 else (100.0 if snap["score"] > 0 else 0.0)
        sign_msg = "+" if msg_pct >= 0 else ""
        sign_score = "+" if score_pct >= 0 else ""
        comparison_txt = (
            f"مقارنة بالأسبوع السابق:\n"
            f"• المحادثات: **{sign_msg}{msg_pct}%** (السابق: `{prev_msgs}` | الحالي: `{snap['messages']}`)\n"
            f"• مؤشر التفاعل العام: **{sign_score}{score_pct}%** (السابق: `{prev_score}` | الحالي: `{snap['score']}`)"
        )
    else:
        comparison_txt = "لا يوجد أسبوع سابق مسجل بعد؛ تم حفظ لقطة الأسبوع الحالي كمرجع للمقارنة القادمة."

    if record_snapshot:
        weeks_map.append({
            "recorded_at": now.isoformat(),
            "messages": snap["messages"],
            "reactions": snap["reactions"],
            "voice_minutes": snap["voice_minutes"],
            "score": snap["score"],
        })
        if len(weeks_map) > 12:
            del weeks_map[:-12]
        save_activity_history(activity_history)

    top_ch_txt = "\n".join(f"• {ch_m}: **{cnt}** رسالة" for ch_m, cnt in snap["top_channels"]) or "• لا يوجد نشاط رسائل مسجل بعد"
    online_humans = sum(1 for m in guild.members if not m.bot and m.status != discord.Status.offline)
    active_vc_users = sum(1 for vc in guild.voice_channels for m in vc.members if not m.bot)

    embed = discord.Embed(
        title=f"تقرير نشاط السيرفر — {guild.name}",
        description=comparison_txt,
        color=discord.Color.teal(),
        timestamp=now,
    )
    embed.add_field(name="إجمالي الرسائل والمحادثات", value=f"**{snap['messages']}** رسالة", inline=True)
    embed.add_field(name="التفاعلات (Reactions)", value=f"**{snap['reactions']}** تفاعل", inline=True)
    embed.add_field(name="دخول الغرف الصوتية", value=f"**{snap['voice_joins']}** مرة (`{snap['voice_minutes']}` د)", inline=True)
    embed.add_field(name="المتصلون / الفويس الآن", value=f"**{online_humans}** متصل | **{active_vc_users}** في الفويس", inline=True)
    embed.add_field(name="القنوات الأكثر نشاطاً", value=top_ch_txt, inline=False)
    return embed


async def _check_and_complete_admin_duty(guild: discord.Guild, member_id: int) -> None:
    key = (guild.id, member_id)
    duty = active_admin_duties.get(key)
    if not duty or duty.get("completed"):
        return

    now = discord.utils.utcnow()
    cur_voice_secs = _get_live_voice_seconds(guild.id, member_id)
    voice_gained = cur_voice_secs - duty["start_voice_secs"]
    chat_msgs_gained = chat_msg_counts.get(key, 0) - duty["start_chat_msgs"]
    chat_span_secs = (now - duty["start_time"]).total_seconds() if chat_msgs_gained >= 2 else 0

    voice_done = voice_gained >= 3600
    chat_done = chat_msgs_gained >= 5 and chat_span_secs >= 600

    if not (voice_done and chat_done):
        return

    duty["completed"] = True
    duty["end_time"] = now
    elapsed_mins = max(1, int((now - duty["start_time"]).total_seconds() // 60))
    member = guild.get_member(member_id)

    try:
        panel_ch = guild.get_channel(duty["panel_channel_id"])
        if isinstance(panel_ch, discord.TextChannel) and member is not None:
            notice = await panel_ch.send(f"{member.mention} المهام اكتملت بنجاح.")
            await asyncio.sleep(8)
            try:
                await notice.delete()
            except discord.HTTPException:
                pass
    except Exception:
        pass

    log_ch = get_manual_log_channel(guild, 4)
    if log_ch is not None:
        start_str = _format_khartoum_time(duty["start_time"])
        end_str = _format_khartoum_time(now)
        log_embed = discord.Embed(
            title="سجل إتمام مهام الإدارة اليومية",
            description=f"أتم الإداري {member.mention if member else f'<@{member_id}>'} جميع مهامه اليومية.",
            color=discord.Color.green(),
            timestamp=now,
        )
        log_embed.add_field(name="الاسم", value=member.display_name if member else str(member_id), inline=True)
        log_embed.add_field(name="المنشن", value=member.mention if member else f"<@{member_id}>", inline=True)
        log_embed.add_field(name="المدة المستغرقة", value=f"{elapsed_mins} دقيقة", inline=True)
        log_embed.add_field(name="وقت البداية", value=start_str, inline=True)
        log_embed.add_field(name="وقت الانتهاء", value=end_str, inline=True)
        log_embed.add_field(name="الحالة", value="مكتمل (فويس ساعة + شات 10 دقائق)", inline=False)
        try:
            await log_ch.send(embed=log_embed)
        except discord.Forbidden:
            pass


async def _process_overdue_admin_reports(guild: discord.Guild, now: datetime.datetime) -> None:
    overdue_incomplete_mentions = []
    no_checkin_mentions = []

    for (gid, uid), duty in list(active_admin_duties.items()):
        if gid != guild.id or duty.get("completed") or duty.get("overdue_reported"):
            continue
        elapsed_hours = (now - duty["start_time"]).total_seconds() / 3600.0
        if elapsed_hours >= 24.0:
            duty["overdue_reported"] = True
            member = guild.get_member(uid)
            overdue_incomplete_mentions.append(member.mention if member else f"<@{uid}>")

    for m in guild.members:
        if m.bot or not has_management_or_high_staff_role(m):
            continue
        key = (guild.id, m.id)
        if key in active_admin_duties or key in no_checkin_reported:
            continue
        last_seen = last_seen_times.get(key)
        if last_seen is None or (now - last_seen).total_seconds() / 3600.0 >= 24.0:
            no_checkin_reported.add(key)
            no_checkin_mentions.append(m.mention)

    if not overdue_incomplete_mentions and not no_checkin_mentions:
        return

    log_ch = get_manual_log_channel(guild, 4)
    if log_ch is None:
        return

    sections = []
    if no_checkin_mentions:
        sections.append(
            "**إداريون لم يسجلوا حضور لمدة 24 ساعة:**\n"
            + " ".join(no_checkin_mentions)
            + "\nالعضو ما سجل حضور."
        )
    if overdue_incomplete_mentions:
        sections.append(
            "**إداريون لم يكملوا المهام خلال 24 ساعة من تسجيل الحضور:**\n"
            + " ".join(overdue_incomplete_mentions)
            + "\nلم يتم إتمام المهام اليومية (فويس ساعة + شات 10 دقائق)."
        )

    report_embed = discord.Embed(
        title="تقرير متابعة الإدارة (24 ساعة)",
        description="\n\n".join(sections),
        color=discord.Color.red(),
        timestamp=now,
    )
    try:
        await log_ch.send(embed=report_embed)
    except discord.Forbidden:
        pass


def get_current_thursday_info() -> tuple:
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    try:
        now_local = now_utc.astimezone(ZoneInfo("Africa/Khartoum"))
    except Exception:
        now_local = now_utc + datetime.timedelta(hours=2)
    return now_local.weekday() == 3, now_local.strftime("%Y-%m-%d")


def _process_media_for_discord_asset(raw_bytes: bytes, is_sticker: bool = False) -> tuple:
    max_bytes = 512 * 1024 if is_sticker else 256 * 1024
    target_size = (320, 320) if is_sticker else (128, 128)

    try:
        im = Image.open(io.BytesIO(raw_bytes))
    except Exception as exc:
        raise ValueError(f"الملف ليس صورة أو ستيكراً صالحاً: {exc}")

    is_animated = bool(getattr(im, "is_animated", False) and getattr(im, "n_frames", 1) > 1)

    if is_animated:
        frames = []
        durations = []
        for frame in ImageSequence.Iterator(im):
            rgba_frame = frame.convert("RGBA").resize(target_size, Image.Resampling.LANCZOS)
            frames.append(rgba_frame)
            durations.append(int(frame.info.get("duration", 80)))

        if not frames:
            frames = [im.convert("RGBA").resize(target_size, Image.Resampling.LANCZOS)]
            durations = [100]

        step = 1
        while True:
            sampled_frames = frames[::step] if step > 1 else frames
            sampled_durations = durations[::step] if step > 1 else durations
            if len(sampled_frames) > 24:
                ratio = max(1, math.ceil(len(sampled_frames) / 24))
                sampled_frames = sampled_frames[::ratio]
                sampled_durations = sampled_durations[::ratio]

            buf = io.BytesIO()
            sampled_frames[0].save(
                buf,
                format="GIF",
                save_all=True,
                append_images=sampled_frames[1:],
                duration=sampled_durations,
                loop=0,
                disposal=2,
            )
            data = buf.getvalue()
            if len(data) <= max_bytes or step >= 4:
                return data, True
            step += 1

    static_rgba = im.convert("RGBA").resize(target_size, Image.Resampling.LANCZOS)
    for quality in (92, 82, 70, 55, 40):
        buf = io.BytesIO()
        static_rgba.save(buf, format="PNG", optimize=True, compress_level=9 if quality <= 55 else 6)
        data = buf.getvalue()
        if len(data) <= max_bytes:
            return data, False

    buf = io.BytesIO()
    static_rgba.resize((96, 96), Image.Resampling.LANCZOS).save(buf, format="PNG", optimize=True)
    return buf.getvalue(), False


async def _extract_asset_source_bytes(ctx: commands.Context, query_str: str = ""):
    if ctx.message and ctx.message.stickers:
        stk = ctx.message.stickers[0]
        try:
            raw = await stk.read()
            return raw, stk.name
        except Exception:
            if getattr(stk, "url", None):
                raw = await asyncio.to_thread(lambda: urllib.request.urlopen(stk.url, timeout=12).read())
                return raw, stk.name

    if ctx.message and ctx.message.reference and ctx.message.reference.resolved:
        ref_msg = ctx.message.reference.resolved
        if isinstance(ref_msg, discord.Message):
            if ref_msg.stickers:
                stk = ref_msg.stickers[0]
                try:
                    raw = await stk.read()
                    return raw, stk.name
                except Exception:
                    if getattr(stk, "url", None):
                        raw = await asyncio.to_thread(lambda: urllib.request.urlopen(stk.url, timeout=12).read())
                        return raw, stk.name
            if ref_msg.attachments:
                att = ref_msg.attachments[0]
                raw = await att.read()
                return raw, os.path.splitext(att.filename)[0]

    if ctx.message and ctx.message.attachments:
        att = ctx.message.attachments[0]
        raw = await att.read()
        return raw, os.path.splitext(att.filename)[0]

    q = (query_str or "").strip()
    custom_em = re.search(r"<(a?):([A-Za-z0-9_]+):(\d+)>", q)
    if custom_em:
        anim_flag, em_name, em_id = custom_em.groups()
        ext = "gif" if anim_flag == "a" else "png"
        url = f"https://cdn.discordapp.com/emojis/{em_id}.{ext}?size=256"
        raw = await asyncio.to_thread(lambda: urllib.request.urlopen(url, timeout=12).read())
        return raw, em_name

    url_match = re.search(r"(https?://\S+)", q)
    if url_match:
        url = url_match.group(1).strip("<>")
        raw = await asyncio.to_thread(lambda: urllib.request.urlopen(url, timeout=12).read())
        return raw, "custom_asset"

    return None, None


@tasks.loop(minutes=30)
async def disappearance_radar_task() -> None:
    is_thursday, date_key = get_current_thursday_info()
    if not is_thursday:
        return

    now = discord.utils.utcnow()
    for guild in bot.guilds:
        target_channel = guild.system_channel
        if target_channel is None:
            for ch in guild.text_channels:
                if ch.permissions_for(guild.me).send_messages:
                    target_channel = ch
                    break
        if target_channel is None:
            continue

        candidates = []
        for (gid, uid), msg_count in chat_msg_counts.items():
            if gid != guild.id or msg_count < 4:
                continue
            if (gid, uid) in radar_alerted_members:
                continue
            last_seen = last_seen_times.get((gid, uid))
            last_msg_info = last_message_records.get((gid, uid))
            if last_seen is None or last_msg_info is None:
                continue
            if (now - last_seen).total_seconds() / 3600.0 >= 24.0:
                member = guild.get_member(uid)
                if member is not None and not member.bot:
                    candidates.append((msg_count, member, last_msg_info[0]))

        if not candidates:
            continue

        candidates.sort(key=lambda item: item[0], reverse=True)
        _, missing_member, last_text = candidates[0]
        radar_alerted_members.add((guild.id, missing_member.id))

        snippet = last_text.strip().replace("\n", " ")
        if len(snippet) > 140:
            snippet = snippet[:137] + "..."

        await target_channel.send(
            f"رادار الخميس شغال يا {missing_member.mention}\n"
            f'اخر رسالة كتبتها في الشات كانت: "{snippet}"\n'
            f"وينك اختفيت يا زول؟ الشات مشتاق لتفاعلك وحضورك ({date_key})."
        )


@disappearance_radar_task.before_loop
async def before_radar_task() -> None:
    await bot.wait_until_ready()


@tasks.loop(minutes=1)
async def admin_duty_monitor_task() -> None:
    now = discord.utils.utcnow()
    for (guild_id, member_id), duty in list(active_admin_duties.items()):
        if duty.get("completed"):
            continue
        guild = bot.get_guild(guild_id)
        if guild is not None:
            await _check_and_complete_admin_duty(guild, member_id)

    for guild in bot.guilds:
        await _process_overdue_admin_reports(guild, now)
        for m in guild.members:
            if not m.bot:
                track_member_activity_smartly(guild, m.id)


@admin_duty_monitor_task.before_loop
async def before_admin_duty_monitor() -> None:
    await bot.wait_until_ready()


@tasks.loop(minutes=10)
async def periodic_server_report_task() -> None:
    enabled_guilds = set(activity_history.get("auto_report_guilds", []))
    if not enabled_guilds:
        return

    now = discord.utils.utcnow()
    for guild in bot.guilds:
        if guild.id not in enabled_guilds:
