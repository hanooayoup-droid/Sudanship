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
ACTIVITY_HISTORY_FILE = "server_activity_history.json"
REMINDERS_FILE = "reminders_data.json"
STAFF_MONITORING_FILE = "staff_monitoring_weekly.json"
STAFF_SYSTEM_FILE = "staff_leaderboard_system.json"
ADMIN_DUTY_LOG_CHANNEL_NAME = "لوق-الادارة"
ADMIN_REQUESTS_CHANNEL_NAME = "طلبات-الادارة"
ZAJEL_CONFESSION_LOG_CHANNEL_NAME = "لوق-زاجل-اعتراف"
SERVER_REPORT_LOG_CHANNEL_NAME = "لوق-التقرير"
STAFF_MONITORING_CHANNEL_NAME = "رقابة-الإدارة"
DEFAULT_TIMEZONE = "Africa/Khartoum"

STAFF_RANK_TIERS = [
    ("t.", 30),
    ("c.", 50),
    ("h.", 70),
    ("A.", 100),
    ("E.", 150),
    ("S.", 200),
]

IMAGE_URL_PATTERN = re.compile(r"(https?://\S+\.(?:png|jpe?g|webp|gif)(?:\?\S*)?)", re.IGNORECASE)

LOG_SLOT_DEFINITIONS = {
    1: ("تحذيرات", WARNINGS_CHANNEL_NAME),
    2: ("طلبات-الادارة", ADMIN_REQUESTS_CHANNEL_NAME),
    3: ("رقابة-الإدارة", STAFF_MONITORING_CHANNEL_NAME),
    4: ("الاداره", ADMIN_DUTY_LOG_CHANNEL_NAME),
    5: ("التقرير", SERVER_REPORT_LOG_CHANNEL_NAME),
    6: ("زاجل", ZAJEL_CONFESSION_LOG_CHANNEL_NAME),
}

WEEKDAYS_SAT_TO_FRI = [
    ("السبت", 5),
    ("الأحد", 6),
    ("الاثنين", 0),
    ("الثلاثاء", 1),
    ("الأربعاء", 2),
    ("الخميس", 3),
    ("الجمعة", 4),
]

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
    raw.setdefault("manual_logs", {})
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


def load_staff_system_data() -> dict:
    raw = load_json_dict(STAFF_SYSTEM_FILE, {})
    raw.setdefault("guilds", {})
    return raw


def save_staff_system_data(data: dict) -> None:
    save_json_dict(STAFF_SYSTEM_FILE, data)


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


def get_guild_timezone(guild_id: int) -> ZoneInfo:
    tz_map = activity_history.setdefault("guild_timezones", {})
    tz_name = str(tz_map.get(str(guild_id), DEFAULT_TIMEZONE))
    try:
        return ZoneInfo(tz_name)
    except Exception:
        return ZoneInfo(DEFAULT_TIMEZONE)


def get_manual_log_channel(guild: discord.Guild, slot_num: int):
    manual_map = activity_history.setdefault("manual_logs", {}).setdefault(str(guild.id), {})
    ch_id = manual_map.get(str(slot_num))
    if ch_id:
        ch = guild.get_channel(int(ch_id))
        if isinstance(ch, discord.TextChannel):
            return ch
    _, default_name = LOG_SLOT_DEFINITIONS[slot_num]
    return discord.utils.get(guild.text_channels, name=default_name)


def set_manual_log_channel(guild_id: int, slot_num: int, channel_id: int) -> None:
    manual_map = activity_history.setdefault("manual_logs", {}).setdefault(str(guild_id), {})
    manual_map[str(slot_num)] = int(channel_id)
    save_activity_history(activity_history)


def get_saturday_week_key(guild_id: int, now_utc: datetime.datetime = None) -> str:
    now = now_utc or discord.utils.utcnow()
    tz = get_guild_timezone(guild_id)
    local_dt = now.astimezone(tz)
    days_since_saturday = (local_dt.weekday() - 5) % 7
    saturday_date = (local_dt - datetime.timedelta(days=days_since_saturday)).date()
    return saturday_date.isoformat()


def _empty_day_record() -> dict:
    return {
        "tasks_completed": False,
        "voice_joins": 0,
        "voice_minutes": 0,
        "reactions": 0,
        "messages": 0,
        "server_minutes": 0,
        "ticket_claims": 0,
    }


def _normalize_role_key(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9\u0600-\u06FF]+", "", (name or "").strip().lower())
    return cleaned


def _find_existing_role_smart(guild: discord.Guild, query_name: str):
    if not query_name:
        return None
    raw = query_name.strip()
    if raw.startswith("<@&") and raw.endswith(">"):
        rid = raw[3:-1].strip()
        if rid.isdigit():
            r = guild.get_role(int(rid))
            if r:
                return r
    if raw.isdigit():
        r = guild.get_role(int(raw))
        if r:
            return r

    for r in guild.roles:
        if r.name.strip().lower() == raw.lower():
            return r

    q_norm = _normalize_role_key(raw)
    if not q_norm:
        return None

    alias_map = {
        "member": ["member", "membar", "members", "مמבר", "ممبر", "عضو"],
        "membar": ["membar", "member", "members", "مמבר", "ممبر"],
        "sticker": ["sticker", "stickers", "ستيكر", "ملصق"],
        "pic": ["pic", "pics", "picture", "photo", "صور", "صورة"],
        "soundboard": ["soundboard", "soundbord", "sound", "sb", "ساوندبورد", "صوتيات"],
        "soundbord": ["soundbord", "soundboard", "sound", "sb", "ساوندبورد"],
    }

    candidates = alias_map.get(q_norm, [q_norm])
    for r in guild.roles:
        r_norm = _normalize_role_key(r.name)
        if r_norm in candidates:
            return r

    for r in guild.roles:
        r_norm = _normalize_role_key(r.name)
        if any(c in r_norm or r_norm in c for c in candidates if len(c) >= 2):
            return r

    return None


def _get_staff_guild_state(guild_id: int) -> dict:
    guilds_map = staff_system_store.setdefault("guilds", {})
    st = guilds_map.get(str(guild_id))
    if not isinstance(st, dict):
        st = {
            "current_week": 5,
            "week_start_epoch": 5,
            "last_sunday_reset_key": "",
            "board_channel_id": None,
            "board_message_id": None,
            "point_channel_id": None,
            "weekly_reset_channel_id": None,
            "leave_decision_channel_id": None,
            "points": {},
            "weeks_archive": {},
        }
        guilds_map[str(guild_id)] = st
    st.setdefault("current_week", 5)
    st.setdefault("week_start_epoch", 5)
    st.setdefault("last_sunday_reset_key", "")
    st.setdefault("board_channel_id", None)
    st.setdefault("board_message_id", None)
    st.setdefault("point_channel_id", None)
    st.setdefault("weekly_reset_channel_id", None)
    st.setdefault("leave_decision_channel_id", None)
    st.setdefault("points", {})
    st.setdefault("weeks_archive", {})
    return st


def _add_staff_leaderboard_points(guild: discord.Guild, member_id: int, delta_pts: int) -> int:
    st = _get_staff_guild_state(guild.id)
    cur = int(st["points"].get(str(member_id), 0))
    new_val = cur + int(delta_pts)
    st["points"][str(member_id)] = new_val
    save_staff_system_data(staff_system_store)
    return new_val


def _set_staff_leaderboard_points(guild: discord.Guild, member_id: int, exact_pts: int) -> int:
    st = _get_staff_guild_state(guild.id)
    val = int(exact_pts)
    st["points"][str(member_id)] = val
    save_staff_system_data(staff_system_store)
    return val


def _get_staff_leaderboard_points(guild_id: int, member_id: int) -> int:
    st = _get_staff_guild_state(guild_id)
    return int(st["points"].get(str(member_id), 0))


def _find_staff_rank_role(guild: discord.Guild, rank_label: str):
    target_clean = rank_label.strip().rstrip(".").lower()
    for r in guild.roles:
        r_clean = r.name.strip().rstrip(".").lower()
        if r_clean == target_clean:
            return r
    return None


def _get_member_staff_rank_index(member: discord.Member):
    for idx, (label, _) in enumerate(STAFF_RANK_TIERS):
        role = _find_staff_rank_role(member.guild, label)
        if role is not None and role in member.roles:
            return idx
    return None


async def _promote_eligible_staff_members(guild: discord.Guild) -> list:
    st = _get_staff_guild_state(guild.id)
    cur_week = int(st.get("current_week", 5))
    start_week = int(st.get("week_start_epoch", 5))
    if (cur_week - start_week) < 3:
        return []

    promoted_summary = []
    for m in guild.members:
        if m.bot or not has_management_role(m):
            continue
        pts = _get_staff_leaderboard_points(guild.id, m.id)
        target_idx = None
        for idx, (_, req_pts) in enumerate(STAFF_RANK_TIERS):
            if pts >= req_pts:
                target_idx = idx
        if target_idx is None:
            continue

        cur_idx = _get_member_staff_rank_index(m)
        if cur_idx is not None and target_idx <= cur_idx:
            continue

        new_label, _ = STAFF_RANK_TIERS[target_idx]
        new_role = _find_staff_rank_role(guild, new_label)
        if new_role is None:
            continue

        if new_role >= guild.me.top_role:
            continue

        try:
            old_rank_roles = []
            for lbl, _ in STAFF_RANK_TIERS:
                rr = _find_staff_rank_role(guild, lbl)
                if rr is not None and rr != new_role and rr in m.roles and rr < guild.me.top_role:
                    old_rank_roles.append(rr)
            if old_rank_roles:
                await m.remove_roles(*old_rank_roles, reason="ترقية إدارية تلقائية كل 3 أسابيع")
            if new_role not in m.roles:
                await m.add_roles(new_role, reason="ترقية إدارية تلقائية كل 3 أسابيع")
            promoted_summary.append(f"{m.mention} → {new_role.mention}")
        except discord.Forbidden:
            continue

    return promoted_summary


def _build_live_staff_panel_embed(guild: discord.Guild) -> discord.Embed:
    st = _get_staff_guild_state(guild.id)
    week_num = int(st.get("current_week", 5))
    mgmt_members = [m for m in guild.members if not m.bot and has_management_role(m)]
    mgmt_members.sort(key=lambda m: _get_staff_leaderboard_points(guild.id, m.id), reverse=True)

    lines = []
    for idx, m in enumerate(mgmt_members, start=1):
        pts = _get_staff_leaderboard_points(guild.id, m.id)
        lines.append(f"{idx}. {m.mention} - {pts}")

    desc_body = "\n".join(lines) if lines else "لا يوجد أعضاء برول management حالياً."
    legend_line = "td1 rpd2 inv2 ev10 ad3 cd4 ed3 rct1 - صوت ساعة=2"
    return discord.Embed(
        title=f"🏆 LIVE STAFF PANEL - الأسبوع {week_num}",
        description=f"{desc_body}\n\n{legend_line}",
        color=discord.Color.dark_theme(),
    )


async def refresh_live_staff_panel(guild: discord.Guild) -> None:
    st = _get_staff_guild_state(guild.id)
    ch_id = st.get("board_channel_id")
    msg_id = st.get("board_message_id")
    if not ch_id:
        return
    ch = guild.get_channel(int(ch_id))
    if not isinstance(ch, discord.TextChannel):
        return

    embed = _build_live_staff_panel_embed(guild)
    if msg_id:
        try:
            msg = await ch.fetch_message(int(msg_id))
            await msg.edit(embed=embed)
            return
        except Exception:
            pass

    try:
        sent = await ch.send(embed=embed)
        st["board_message_id"] = sent.id
        save_staff_system_data(staff_system_store)
    except discord.Forbidden:
        pass


def _build_week_snapshot_rows(guild: discord.Guild, week_num: int) -> list:
    st = _get_staff_guild_state(guild.id)
    archive = st.get("weeks_archive", {}).get(str(week_num))
    if isinstance(archive, list) and archive:
        return archive

    mgmt_members = [m for m in guild.members if not m.bot and has_management_role(m)]
    mgmt_members.sort(key=lambda m: _get_staff_leaderboard_points(guild.id, m.id), reverse=True)
    rows = []
    for m in mgmt_members:
        pts = _get_staff_leaderboard_points(guild.id, m.id)
        rank_idx = _get_member_staff_rank_index(m)
        if rank_idx is None:
            rank_idx = 0
        _, req_pts = STAFF_RANK_TIERS[min(rank_idx, len(STAFF_RANK_TIERS) - 1)]
        passed = pts >= req_pts
        rows.append({
            "user_id": m.id,
            "points": pts,
            "passed": passed,
        })
    return rows


def _format_week_report_embeds(guild: discord.Guild, week_num: int, mention_all_mgmt: bool = False) -> tuple:
    rows = _build_week_snapshot_rows(guild, week_num)
    mgmt_members = [m for m in guild.members if not m.bot and has_management_role(m)]
    mentions_header = " ".join(m.mention for m in mgmt_members) if mention_all_mgmt and mgmt_members else ""

    if not rows:
        emb = discord.Embed(
            title=f"قائمة ترقيات الإدارة - الأسبوع {week_num}",
            description="لا توجد بيانات مسجلة لهذا الأسبوع.",
            color=discord.Color.dark_theme(),
        )
        return mentions_header, [emb]

    lines = []
    for idx, r in enumerate(rows, start=1):
        uid = int(r.get("user_id", 0))
        pts = int(r.get("points", 0))
        mark_emoji = "✅" if r.get("passed") else "❌"
        lines.append(f"{idx}. <@{uid}> - {pts} {mark_emoji}")

    chunks = []
    cur = []
    cur_len = 0
    for ln in lines:
        add_l = len(ln) + (1 if cur else 0)
        if cur_len + add_l > 3800:
            chunks.append("\n".join(cur))
            cur = [ln]
            cur_len = len(ln)
        else:
            cur.append(ln)
            cur_len += add_l
    if cur:
        chunks.append("\n".join(cur))

    embeds = []
    for i, c_txt in enumerate(chunks, start=1):
        t_str = (
            f"قائمة ترقيات الإدارة - الأسبوع {week_num}"
            if len(chunks) == 1
            else f"قائمة ترقيات الإدارة - الأسبوع {week_num} ({i}/{len(chunks)})"
        )
        embeds.append(
            discord.Embed(
                title=t_str,
                description=c_txt,
                color=discord.Color.dark_theme(),
            )
        )
    return mentions_header, embeds


async def perform_weekly_sunday_reset(guild: discord.Guild, force: bool = False) -> bool:
    tz = get_guild_timezone(guild.id)
    now_local = discord.utils.utcnow().astimezone(tz)
    sunday_key = now_local.date().isoformat()
    st = _get_staff_guild_state(guild.id)

    if not force:
        if now_local.weekday() != 6:
            return False
        if st.get("last_sunday_reset_key") == sunday_key:
            return False

    cur_week = int(st.get("current_week", 5))
    snapshot_rows = _build_week_snapshot_rows(guild, cur_week)
    st.setdefault("weeks_archive", {})[str(cur_week)] = snapshot_rows

    target_ch = None
    if st.get("weekly_reset_channel_id"):
        ch_obj = guild.get_channel(int(st["weekly_reset_channel_id"]))
        if isinstance(ch_obj, discord.TextChannel):
            target_ch = ch_obj
    if target_ch is None:
        target_ch = get_manual_log_channel(guild, 3) or get_manual_log_channel(guild, 4)

    content_txt, report_embeds = _format_week_report_embeds(guild, cur_week, mention_all_mgmt=True)
    if target_ch is not None:
        try:
            for idx_e, emb in enumerate(report_embeds):
                if idx_e == 0 and content_txt:
                    await target_ch.send(
                        content=f"**نقاط الأسبوع {cur_week}**\n{content_txt}",
                        embed=emb,
                        allowed_mentions=discord.AllowedMentions(users=True),
                    )
                else:
                    await target_ch.send(embed=emb)
        except discord.Forbidden:
            pass

    st["points"] = {}
    st["current_week"] = cur_week + 1
    st["last_sunday_reset_key"] = sunday_key
    save_staff_system_data(staff_system_store)

    promoted = await _promote_eligible_staff_members(guild)
    if promoted and target_ch is not None:
        try:
            await target_ch.send(
                embed=discord.Embed(
                    title="ترقيات الإدارة التلقائية (كل 3 أسابيع)",
                    description="\n".join(promoted),
                    color=discord.Color.green(),
                )
            )
        except discord.Forbidden:
            pass

    await refresh_live_staff_panel(guild)
    return True


def parse_staff_point_tokens(content: str) -> tuple:
    text = (content or "").strip().lower()
    if not text:
        return None, False

    raw_tokens = [tok for tok in re.split(r"[\s,،/]+", text) if tok]
    if not raw_tokens:
        return None, False

    valid_codes = {"td", "rpd", "inv", "ev", "ad", "cd", "ed", "rct"}
    total_pts = 0
    matched_any = False

    for tok in raw_tokens:
        m = re.fullmatch(r"([a-z]+)\s*(\d+)", tok)
        if not m:
            if tok in valid_codes:
                return 0, False
            m_prefix = re.match(r"^([a-z]+)(.*)$", tok)
            if m_prefix and m_prefix.group(1) in valid_codes:
                return 0, False
            continue

        code, num_str = m.group(1), m.group(2)
        if code not in valid_codes:
            continue

        matched_any = True
        count = int(num_str)
        if count <= 0:
            return 0, False

        if code == "td":
            total_pts += count * 1
        elif code == "rpd":
            total_pts += count * 2
        elif code == "inv":
            total_pts += count * 2
        elif code == "ev":
            total_pts += count * 10
        elif code == "ad":
            total_pts += count * 3
        elif code == "cd":
            total_pts += count * 4
        elif code == "ed":
            total_pts += count * 3
        elif code == "rct":
            total_pts += count * 1

    if not matched_any:
        return None, False
    return total_pts, True


def get_weekly_mgmt_record(guild_id: int, member_id: int) -> dict:
    now_utc = discord.utils.utcnow()
    tz = get_guild_timezone(guild_id)
    local_dt = now_utc.astimezone(tz)
    today_key = local_dt.date().isoformat()
    week_key = get_saturday_week_key(guild_id, now_utc)

    guilds_map = staff_monitoring_store.setdefault("guilds", {})
    g_entry = guilds_map.setdefault(
        str(guild_id),
        {"week_key": week_key, "day_key": today_key, "members": {}},
    )

    if g_entry.get("week_key") != week_key:
        g_entry["week_key"] = week_key
        g_entry["day_key"] = today_key
        g_entry["members"] = {}
        save_staff_monitoring_data(staff_monitoring_store)
    elif g_entry.get("day_key") != today_key:
        g_entry["day_key"] = today_key
        for _, m_data in g_entry.get("members", {}).items():
            if isinstance(m_data, dict):
                m_data["today"] = _empty_day_record()
        save_staff_monitoring_data(staff_monitoring_store)

    members_map = g_entry.setdefault("members", {})
    m_rec = members_map.get(str(member_id))
    if not isinstance(m_rec, dict):
        m_rec = {
            "voice_joins": 0,
            "voice_minutes": 0,
            "ticket_claims": 0,
            "reactions": 0,
            "messages": 0,
            "server_minutes": 0,
            "days": {},
            "today": _empty_day_record(),
        }
        members_map[str(member_id)] = m_rec

    m_rec.setdefault("voice_joins", 0)
    m_rec.setdefault("voice_minutes", 0)
    m_rec.setdefault("ticket_claims", 0)
    m_rec.setdefault("reactions", 0)
    m_rec.setdefault("messages", 0)
    m_rec.setdefault("server_minutes", 0)
    m_rec.setdefault("days", {})
    m_rec.setdefault("today", _empty_day_record())
    return m_rec


def _mark_mgmt_activity_in_record(guild_id: int, member_id: int, field: str, amount: int = 1) -> dict:
    rec = get_weekly_mgmt_record(guild_id, member_id)
    now_local = discord.utils.utcnow().astimezone(get_guild_timezone(guild_id))
    today_key = now_local.date().isoformat()

    rec[field] = int(rec.get(field, 0)) + amount

    today_rec = rec.setdefault("today", _empty_day_record())
    today_rec[field] = int(today_rec.get(field, 0)) + amount

    day_entry = rec.setdefault("days", {}).setdefault(today_key, _empty_day_record())
    day_entry[field] = int(day_entry.get(field, 0)) + amount

    save_staff_monitoring_data(staff_monitoring_store)
    return rec


def _mark_mgmt_tasks_completed(guild_id: int, member_id: int) -> None:
    rec = get_weekly_mgmt_record(guild_id, member_id)
    now_local = discord.utils.utcnow().astimezone(get_guild_timezone(guild_id))
    today_key = now_local.date().isoformat()

    today_rec = rec.setdefault("today", _empty_day_record())
    today_rec["tasks_completed"] = True

    day_entry = rec.setdefault("days", {}).setdefault(today_key, _empty_day_record())
    day_entry["tasks_completed"] = True

    save_staff_monitoring_data(staff_monitoring_store)


def _is_mgmt_present_today(guild: discord.Guild, member_id: int) -> bool:
    rec = get_weekly_mgmt_record(guild.id, member_id)
    today_rec = rec.get("today", _empty_day_record())
    if bool(today_rec.get("tasks_completed")):
        return True
    duty = active_admin_duties.get((guild.id, member_id))
    if duty and bool(duty.get("completed")):
        return True
    return False


def _sync_management_roster_and_records(guild: discord.Guild) -> list:
    get_weekly_mgmt_record(guild.id, 0)
    current_mgmt = [m for m in guild.members if not m.bot and has_management_role(m)]
    current_ids = {str(m.id) for m in current_mgmt}

    week_key = get_saturday_week_key(guild.id)
    tz = get_guild_timezone(guild.id)
    today_key = discord.utils.utcnow().astimezone(tz).date().isoformat()
    g_entry = staff_monitoring_store.setdefault("guilds", {}).setdefault(
        str(guild.id),
        {"week_key": week_key, "day_key": today_key, "members": {}},
    )
    members_map = g_entry.setdefault("members", {})
    stale_keys = [uid_str for uid_str in list(members_map.keys()) if uid_str != "0" and uid_str not in current_ids]
    if stale_keys:
        for k in stale_keys:
            members_map.pop(k, None)
        save_staff_monitoring_data(staff_monitoring_store)

    for m in current_mgmt:
        get_weekly_mgmt_record(guild.id, m.id)

    return current_mgmt


async def _send_management_movement_log(
    guild: discord.Guild,
    member: discord.Member,
    movement_text: str,
    color: discord.Color = discord.Color.blurple(),
) -> None:
    if not has_management_role(member):
        return
    log_ch = get_manual_log_channel(guild, 3)
    if log_ch is None:
        return
    embed = discord.Embed(
        description=movement_text,
        color=color,
        timestamp=discord.utils.utcnow(),
    )
    embed.set_author(name=member.display_name, icon_url=member.display_avatar.url)
    try:
        await log_ch.send(embed=embed)
    except discord.Forbidden:
        pass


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


def _extract_image_from_message(msg: discord.Message):
    for att in msg.attachments:
        if (att.content_type and att.content_type.startswith("image/")) or att.filename.lower().endswith(
            (".png", ".jpg", ".jpeg", ".webp", ".gif")
        ):
            return att, None
    if msg.content:
        match = IMAGE_URL_PATTERN.search(msg.content)
        if match:
            return None, match.group(1).strip("<>")
    return None, None


async def _wait_for_photo_message(
    interaction: discord.Interaction,
    timeout: float = 90.0,
):
    if interaction.channel is None or not isinstance(interaction.channel, discord.abc.Messageable):
        return None, None

    def _check(m: discord.Message) -> bool:
        if m.author.id != interaction.user.id or m.channel.id != interaction.channel.id:
            return False
        att, url = _extract_image_from_message(m)
        return att is not None or url is not None

    try:
        msg = await bot.wait_for("message", check=_check, timeout=timeout)
    except asyncio.TimeoutError:
        return None, None

    att, img_url = _extract_image_from_message(msg)
    discord_file = None
    resolved_url = img_url

    if att is not None:
        try:
            raw_bytes = await att.read()
            safe_name = att.filename or "photo.png"
            discord_file = discord.File(io.BytesIO(raw_bytes), filename=safe_name)
            resolved_url = f"attachment://{safe_name}"
        except Exception:
            discord_file = None

    try:
        await msg.delete()
    except discord.HTTPException:
        pass

    return discord_file, resolved_url


async def _log_zajel_or_confession(
    guild: discord.Guild,
    kind_label: str,
    sender: discord.Member,
    recipient: discord.Member,
    body_text: str = "",
    image_url: str = None,
    discord_file: discord.File = None,
) -> None:
    log_ch = get_manual_log_channel(guild, 6)
    if log_ch is None:
        return
    clean_body = _format_clean_body(body_text) if body_text and body_text.strip() else "صورة مرسلة"
    embed = discord.Embed(
        title=f"لوق {kind_label} جديد",
        description=f"## {clean_body}",
        color=(
            discord.Color.blurple()
            if kind_label == "زاجل"
            else (discord.Color.teal() if kind_label == "صورة زاجل" else discord.Color.purple())
        ),
        timestamp=discord.utils.utcnow(),
    )
    embed.add_field(name="المرسل", value=f"{sender.mention} (`{sender.id}`)", inline=True)
    embed.add_field(name="المستلم", value=f"{recipient.mention} (`{recipient.id}`)", inline=True)
    if image_url:
        embed.set_image(url=image_url)
    try:
        if discord_file is not None:
            raw_bytes = discord_file.fp.getvalue()
            discord_file.fp.seek(0)
            log_file = discord.File(io.BytesIO(raw_bytes), filename=discord_file.filename)
            await log_ch.send(embed=embed, file=log_file)
        else:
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


class ZajelPhotoRecipientModal(discord.ui.Modal, title="إرسال صورة عبر زاجل"):
    recipient_input = discord.ui.TextInput(
        label="المستلم (منشن أو ID أو اسم أو يوزر)",
        placeholder="مثال: @username أو 123456789012345678 أو الاسم",
        required=True,
        max_length=100,
    )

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

        await interaction.response.send_message(
            "أرسل صورتك هنا في القناة خلال 90 ثانية لإرسالها (وسيتم حذفها من الشات فوراً بعد الإرسال).",
            ephemeral=True,
        )

        discord_file, image_url = await _wait_for_photo_message(interaction, timeout=90.0)
        if discord_file is None and not image_url:
            await interaction.followup.send("انتهى الوقت ولم يتم استلام صورة.", ephemeral=True)
            return

        dm_embed = discord.Embed(
            color=discord.Color.dark_theme(),
            timestamp=discord.utils.utcnow(),
        )
        if image_url:
            dm_embed.set_image(url=image_url)

        try:
            if discord_file is not None:
                discord_file.fp.seek(0)
                await target.send(
                    embed=dm_embed,
                    file=discord_file,
                    view=ZajelIncomingMessageView(
                        guild_id=guild.id,
                        original_sender_id=interaction.user.id,
                        kind_label="صورة زاجل",
                    ),
                )
            else:
                await target.send(
                    embed=dm_embed,
                    view=ZajelIncomingMessageView(
                        guild_id=guild.id,
                        original_sender_id=interaction.user.id,
                        kind_label="صورة زاجل",
                    ),
                )

            if isinstance(interaction.user, discord.Member):
                await _log_zajel_or_confession(
                    guild=guild,
                    kind_label="صورة زاجل",
                    sender=interaction.user,
                    recipient=target,
                    body_text="صورة مرسلة",
                    image_url=image_url,
                    discord_file=discord_file,
                )

            await interaction.followup.send("تم إرسال الصورة بنجاح.", ephemeral=True)
        except (discord.Forbidden, discord.HTTPException):
            await interaction.followup.send("الخاص مغلق ولا يمكن إرسال الصورة.", ephemeral=True)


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

    @discord.ui.button(label="ارسال صورة", style=discord.ButtonStyle.secondary, custom_id="sudanship_zajel_photo_btn")
    async def open_photo_modal(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if interaction.guild is not None and interaction.channel is not None:
            zajel_panel_channels[(interaction.guild.id, interaction.user.id)] = interaction.channel.id
        await interaction.response.send_modal(ZajelPhotoRecipientModal())

    @discord.ui.button(label="ارسال اعتراف", style=discord.ButtonStyle.secondary, custom_id="sudanship_confession_send_btn")
    async def open_confession_modal(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if interaction.guild is not None and interaction.channel is not None:
            zajel_panel_channels[(interaction.guild.id, interaction.user.id)] = interaction.channel.id
        await interaction.response.send_modal(ZajelSendModal(kind_label="اعتراف", prompt_prefix="وصلك اعتراف من عضو 🤍"))


class FireStaffMemberView(discord.ui.View):
    def __init__(self, target_user_id: int):
        super().__init__(timeout=None)
        self.target_user_id = target_user_id

    @discord.ui.button(label="فصل", style=discord.ButtonStyle.danger, custom_id="sudanship_fire_low_rank_btn")
    async def fire_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not has_high_staff_role(interaction.user):
            await interaction.response.send_message("هذا الزر مخصص لرول high staff فقط.", ephemeral=True)
            return
        guild = interaction.guild
        if guild is None:
            return
        member = guild.get_member(self.target_user_id)
        if member is None:
            try:
                member = await guild.fetch_member(self.target_user_id)
            except Exception:
                member = None
        if member is None:
            await interaction.response.send_message("العضو غير موجود في السيرفر.", ephemeral=True)
            return

        await _execute_fire_staff_member(guild, member, interaction.user)
        for item in self.children:
            if isinstance(item, discord.ui.Button):
                item.disabled = True
        try:
            await interaction.response.edit_message(view=self)
        except discord.HTTPException:
            pass
        if interaction.channel is not None:
            try:
                await interaction.channel.send("تم الفصل")
            except discord.Forbidden:
                pass


class LeaveRequestDecisionView(discord.ui.View):
    def __init__(self, requester_id: int, duration_text: str, reason_text: str):
        super().__init__(timeout=None)
        self.requester_id = requester_id
        self.duration_text = duration_text
        self.reason_text = reason_text

    async def _handle_decision(self, interaction: discord.Interaction, approved: bool) -> None:
        if not has_high_staff_role(interaction.user):
            await interaction.response.send_message("هذا القرار مخصص لرول high staff فقط.", ephemeral=True)
            return

        guild = interaction.guild
        if guild is None:
            return

        requester = guild.get_member(self.requester_id)
        if requester is None:
            try:
                requester = await guild.fetch_member(self.requester_id)
            except Exception:
                requester = None

        if approved:
            dm_msg = "تم مراجعة طلبك والموافقة على الاجازة"
            side_msg = f"{requester.mention if requester else f'<@{self.requester_id}>'} تم مراجعة طلبك والموافقة على الاجازة"
            status_label = "تمت الموافقة"
            emb_color = discord.Color.green()
        else:
            dm_msg = "تم مراجعة طلبك ولم يوافقو علي الاجازة"
            side_msg = f"{requester.mention if requester else f'<@{self.requester_id}>'} تم مراجعة طلبك ولم يوافقو علي الاجازة"
            status_label = "تم الإلغاء / الرفض"
            emb_color = discord.Color.red()

        if requester is not None:
            try:
                await requester.send(dm_msg)
            except (discord.Forbidden, discord.HTTPException):
                pass

        st = _get_staff_guild_state(guild.id)
        side_ch_id = st.get("leave_decision_channel_id")
        if side_ch_id:
            side_ch = guild.get_channel(int(side_ch_id))
            if isinstance(side_ch, discord.TextChannel):
                try:
                    await side_ch.send(
                        content=side_msg,
                        allowed_mentions=discord.AllowedMentions(users=True),
                    )
                except discord.Forbidden:
                    pass

        for item in self.children:
            if isinstance(item, discord.ui.Button):
                item.disabled = True

        updated_emb = interaction.message.embeds[0] if interaction.message and interaction.message.embeds else None
        if updated_emb is not None:
            updated_emb.color = emb_color
            updated_emb.add_field(name="حالة القرار", value=f"{status_label} بواسطة {interaction.user.mention}", inline=False)

        await interaction.response.edit_message(embed=updated_emb, view=self)

    @discord.ui.button(label="تاكيد", style=discord.ButtonStyle.success, custom_id="sudanship_leave_confirm_btn")
    async def confirm_leave(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await self._handle_decision(interaction, approved=True)

    @discord.ui.button(label="الغاء", style=discord.ButtonStyle.danger, custom_id="sudanship_leave_cancel_btn")
    async def cancel_leave(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await self._handle_decision(interaction, approved=False)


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
        dur_val = self.duration_input.value.strip()
        rsn_val = self.reason_input.value.strip()
        req_ch = get_manual_log_channel(guild, 2)
        if req_ch is not None:
            emb = discord.Embed(title="طلب اجازة اداري", color=discord.Color.gold(), timestamp=discord.utils.utcnow())
            emb.add_field(name="الاداري", value=f"{interaction.user.mention} ({interaction.user.display_name})", inline=False)
            emb.add_field(name="المدة", value=dur_val, inline=True)
            emb.add_field(name="السبب", value=rsn_val, inline=False)
            await req_ch.send(
                embed=emb,
                view=LeaveRequestDecisionView(
                    requester_id=interaction.user.id,
                    duration_text=dur_val,
                    reason_text=rsn_val,
                ),
            )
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


def _get_accumulated_duty_voice_seconds(guild_id: int, member_id: int) -> int:
    key = (guild_id, member_id)
    duty = active_admin_duties.get(key)
    if not duty:
        return 0
    saved_secs = int(duty.get("accumulated_voice_secs", 0))
    live_session_secs = 0
    if key in voice_join_times:
        joined_at, _ = voice_join_times[key]
        live_session_secs = max(0, int((discord.utils.utcnow() - joined_at).total_seconds()))
    return saved_secs + live_session_secs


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
        existing = active_admin_duties.get(key)
        carried_secs = int(existing.get("accumulated_voice_secs", 0)) if existing else 0
        was_completed = bool(existing.get("completed")) if existing else False

        active_admin_duties[key] = {
            "start_time": now,
            "accumulated_voice_secs": carried_secs,
            "checkin_point_awarded": True,
            "panel_channel_id": interaction.channel.id if interaction.channel else None,
            "completed": was_completed,
            "overdue_reported": False,
        }
        no_checkin_reported.discard(key)
        _add_staff_leaderboard_points(guild, interaction.user.id, 1)

        remaining_mins = max(0, (3600 - carried_secs + 59) // 60)
        tasks_embed = discord.Embed(
            title="تم تسجيل بدء الشفت — المهمة اليومية",
            description=(
                "لن يُحتسب لك حضور (.ح) إلا بعد إتمام المهمة المطلوبة:\n"
                "• التواجد في voice لمدة ساعة (يتم تخزين دقائق تواجدك تلقائياً عند الخروج واستكمالها لاحقاً)\n\n"
                f"المتبقي لك حالياً: **{remaining_mins}** دقيقة.\n"
                "إذا لم تكتمل المهمة يُسجل لك غياب (.غ)."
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
                "2.المهمة اليومية:\n"
                ".*التواجد في الفويس لمدة ساعة (يُخزن وقتك تلقائياً عند الخروج)\n"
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
staff_system_store = load_staff_system_data()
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
        return _find_existing_role_smart(ctx.guild, cleaned)
    return None


def _find_role_smart(guild: discord.Guild, token: str):
    return _find_existing_role_smart(guild, token)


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

    total_duty_voice_secs = _get_accumulated_duty_voice_seconds(guild.id, member_id)
    if total_duty_voice_secs < 3600:
        return

    now = discord.utils.utcnow()
    duty["completed"] = True
    duty["accumulated_voice_secs"] = total_duty_voice_secs
    duty["end_time"] = now
    elapsed_mins = max(1, total_duty_voice_secs // 60)
    member = guild.get_member(member_id)

    if member is not None and has_management_role(member):
        _mark_mgmt_tasks_completed(guild.id, member_id)

    try:
        panel_ch = guild.get_channel(duty["panel_channel_id"])
        if isinstance(panel_ch, discord.TextChannel) and member is not None:
            notice = await panel_ch.send(f"{member.mention} المهمة اكتملت بنجاح وتم تسجيل حضورك (.ح).")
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
            title="سجل إتمام مهام الإدارة اليومية (.ح)",
            description=f"أتم الإداري {member.mention if member else f'<@{member_id}>'} مهمة التواجد في الفويس لمدة ساعة.",
            color=discord.Color.green(),
            timestamp=now,
        )
        log_embed.add_field(name="الاسم", value=member.display_name if member else str(member_id), inline=True)
        log_embed.add_field(name="المنشن", value=member.mention if member else f"<@{member_id}>", inline=True)
        log_embed.add_field(name="المدة الفويس المجمعة", value=f"{elapsed_mins} دقيقة", inline=True)
        log_embed.add_field(name="وقت البداية", value=start_str, inline=True)
        log_embed.add_field(name="وقت الانتهاء", value=end_str, inline=True)
        log_embed.add_field(name="الحالة", value=".ح (تواجد ساعة في الفويس)", inline=False)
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
            "**إداريون مسجل عليهم غياب (.غ) لعدم تسجيل الحضور لمدة 24 ساعة:**\n"
            + " ".join(no_checkin_mentions)
        )
    if overdue_incomplete_mentions:
        sections.append(
            "**إداريون مسجل عليهم غياب (.غ) لعدم إتمام مهمة الفويس (ساعة):**\n"
            + " ".join(overdue_incomplete_mentions)
        )

    report_embed = discord.Embed(
        title="تقرير متابعة الإدارة (.غ / .ح — 24 ساعة)",
        description="\n\n".join(sections),
        color=discord.Color.red(),
        timestamp=now,
    )
    try:
        await log_ch.send(embed=report_embed)
    except discord.Forbidden:
        pass


async def _execute_fire_staff_member(guild: discord.Guild, target: discord.Member, actor: discord.abc.User) -> None:
    member_role = _find_existing_role_smart(guild, "member")
    removable = [r for r in target.roles if not r.is_default() and r < guild.me.top_role]
    try:
        if removable:
            await target.remove_roles(*removable, reason=f"فصل من الإدارة بواسطة {actor}")
        if member_role is not None and member_role < guild.me.top_role and member_role not in target.roles:
            await target.add_roles(member_role, reason=f"منح رول member بعد الفصل بواسطة {actor}")
    except discord.Forbidden:
        pass

    try:
        await target.send("تم فصلك من ادارة sudanship شكرا لك ونتمني لك التوفيق")
    except (discord.Forbidden, discord.HTTPException):
        pass


def get_current_thursday_info() -> tuple:
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    try:
        now_local = now_utc.astimezone(ZoneInfo("Africa/Khartoum"))
    except Exception:
        now_local = now_utc + datetime.timedelta(hours=2)
    return now_local.weekday() == 3, now_local.strftime("%Y-%m-%d")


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
        await perform_weekly_sunday_reset(guild, force=False)
        for m in guild.members:
            if not m.bot:
                track_member_activity_smartly(guild, m.id)


@admin_duty_monitor_task.before_loop
async def before_admin_duty_monitor() -> None:
    await bot.wait_until_ready()


@tasks.loop(minutes=10)
async def roster_and_report_refresh_task() -> None:
    enabled_guilds = set(activity_history.get("auto_report_guilds", []))
    now = discord.utils.utcnow()

    for guild in bot.guilds:
        _sync_management_roster_and_records(guild)
        if guild.id in enabled_guilds:
            report_log_ch = get_manual_log_channel(guild, 5)
            if report_log_ch is not None:
                embed = _build_weekly_report_embed(guild, now, record_snapshot=False)
                embed.set_footer(text="تحديث تلقائي كل 10 دقائق")
                try:
                    await report_log_ch.send(embed=embed)
                except discord.Forbidden:
                    pass


@roster_and_report_refresh_task.before_loop
async def before_roster_and_report_refresh() -> None:
    await bot.wait_until_ready()


@tasks.loop(seconds=20)
async def reminders_monitor_task() -> None:
    items = reminders_store.get("items", [])
    if not items:
        return

    now_ts = discord.utils.utcnow().timestamp()
    remaining = []
    changed = False

    for rem in items:
        due_ts = float(rem.get("due_ts", 0))
        if now_ts < due_ts:
            remaining.append(rem)
            continue

        changed = True
        guild = bot.get_guild(int(rem.get("guild_id", 0)))
        channel = guild.get_channel(int(rem.get("channel_id", 0))) if guild else None
        author_id = int(rem.get("author_id", 0))
        topic = str(rem.get("topic", "موعدك")).strip()
        mention_all = bool(rem.get("mention_all", False))

        mention_str = "@everyone" if mention_all else f"<@{author_id}>"
        allowed = discord.AllowedMentions(everyone=mention_all, users=not mention_all)

        if isinstance(channel, discord.TextChannel):
            try:
                await channel.send(
                    content=f"{mention_str} — تذكير: **{topic}**",
                    allowed_mentions=allowed,
                )
            except discord.Forbidden:
                pass
        elif guild is not None:
            member = guild.get_member(author_id)
            if member is not None:
                try:
                    await member.send(f"تذكير: **{topic}**")
                except discord.Forbidden:
                    pass

    if changed:
        reminders_store["items"] = remaining
        save_reminders_data(reminders_store)


@reminders_monitor_task.before_loop
async def before_reminders_monitor() -> None:
    await bot.wait_until_ready()


@bot.event
async def on_ready() -> None:
    global jailed_saved_roles, warnings_records, welcome_settings, extra_points_store, activity_history, reminders_store, staff_monitoring_store, staff_system_store
    jailed_saved_roles = load_jailed_roles()
    warnings_records = load_warnings_data()
    welcome_settings = load_welcome_config()
    extra_points_store = load_extra_points()
    activity_history = load_activity_history()
    reminders_store = load_reminders_data()
    staff_monitoring_store = load_staff_monitoring_data()
    staff_system_store = load_staff_system_data()

    bot.add_view(ZajelPanelView())
    bot.add_view(AdminControlPanelView())

    now = discord.utils.utcnow()
    for g in bot.guilds:
        _get_staff_guild_state(g.id)
        await _cache_guild_invites(g)
        _sync_management_roster_and_records(g)
        for m in g.members:
            if not m.bot:
                track_member_activity_smartly(g, m.id)
                if has_management_or_high_staff_role(m):
                    last_seen_times.setdefault((g.id, m.id), now)

    print(f"Logged in as {bot.user} (ID: {bot.user.id})")
    if not disappearance_radar_task.is_running():
        disappearance_radar_task.start()
    if not admin_duty_monitor_task.is_running():
        admin_duty_monitor_task.start()
    if not roster_and_report_refresh_task.is_running():
        roster_and_report_refresh_task.start()
    if not reminders_monitor_task.is_running():
        reminders_monitor_task.start()


@bot.event
async def on_member_join(member: discord.Member) -> None:
    if member.bot:
        return
    guild = member.guild
    old_uses = INVITE_CACHE.get(guild.id, {})
    try:
        new_invites = await guild.invites()
        for inv in new_invites:
            prev_u = old_uses.get(inv.code, inv.uses)
            if inv.uses > prev_u and inv.inviter is not None:
                invite_use_counts[(guild.id, inv.inviter.id)] += inv.uses - prev_u
                track_member_activity_smartly(guild, inv.inviter.id)
        INVITE_CACHE[guild.id] = {inv.code: inv.uses for inv in new_invites}
    except Exception:
        pass

    try:
        await _send_welcome_for_member(guild, member)
    except Exception as exc:
        print(f"Welcome send error: {exc}")


@bot.event
async def on_reaction_add(reaction: discord.Reaction, user: discord.abc.User) -> None:
    if user.bot:
        return
    msg = reaction.message
    if msg.guild is None:
        return
    gid = msg.guild.id
    uid = user.id
    guild_total_reactions[gid] += 1
    last_seen_times[(gid, uid)] = discord.utils.utcnow()

    if isinstance(user, discord.Member) and has_management_role(user):
        _mark_mgmt_activity_in_record(gid, uid, "reactions", amount=1)
        ch_mention = msg.channel.mention if isinstance(msg.channel, discord.TextChannel) else "قناة نصية"
        await _send_management_movement_log(
            msg.guild,
            user,
            f"عمل {user.mention} رياكت ({reaction.emoji}) في {ch_mention}",
            color=discord.Color.blurple(),
        )


@bot.event
async def on_message(message: discord.Message) -> None:
    if message.author.bot:
        return

    if message.guild is not None:
        raw_strip = message.content.strip()

        staff_cmd_match = re.fullmatch(r"staff\s*1", raw_strip, flags=re.IGNORECASE)
        if staff_cmd_match and isinstance(message.author, discord.Member) and has_high_staff_role(message.author):
            if isinstance(message.channel, discord.TextChannel):
                st = _get_staff_guild_state(message.guild.id)
                st["board_channel_id"] = message.channel.id
                st["board_message_id"] = None
                save_staff_system_data(staff_system_store)
                await refresh_live_staff_panel(message.guild)
            return

        log_match = re.fullmatch(r"log\s*([1-6])", raw_strip, flags=re.IGNORECASE)
        if log_match and isinstance(message.author, discord.Member) and has_high_staff_role(message.author):
            slot_num = int(log_match.group(1))
            slot_label, _ = LOG_SLOT_DEFINITIONS[slot_num]
            if isinstance(message.channel, discord.TextChannel):
                set_manual_log_channel(message.guild.id, slot_num, message.channel.id)
                await message.channel.send(f"تم استشعار {message.channel.mention} — دا حق **{slot_label}** (`log {slot_num}`) وبدأ الشغل.")
            else:
                await message.channel.send(f"تم استشعار الأمر — دا حق **{slot_label}** (`log {slot_num}`).")
            return

        if message.guild.id in RESTRICTED_CHAT_GUILDS and not has_high_staff_role(message.author):
            has_blocked_mention = bool(
                message.mentions
                or message.role_mentions
                or "@everyone" in message.content
                or "@here" in message.content
            )
            has_blocked_media = bool(
                message.attachments
                or "http://" in message.content
                or "https://" in message.content
            )
            if has_blocked_mention or has_blocked_media:
                try:
                    await message.delete()
                except discord.HTTPException:
                    pass
                return

        gid = message.guild.id
        uid = message.author.id
        now = discord.utils.utcnow()

        chat_msg_counts[(gid, uid)] += 1
        guild_total_messages[gid] += 1

        if guild_total_messages[gid] % 20 == 0 and isinstance(message.author, discord.Member) and has_management_role(message.author):
            _add_staff_leaderboard_points(message.guild, uid, 1)
            await refresh_live_staff_panel(message.guild)

        if isinstance(message.channel, discord.TextChannel):
            channel_message_counts[(gid, message.channel.id)] += 1
            st = _get_staff_guild_state(gid)
            configured_point_ch = st.get("point_channel_id")
            ch_name_clean = message.channel.name.strip().lower().replace(" ", "")
            is_staff_point_channel = (
                (configured_point_ch is not None and int(configured_point_ch) == message.channel.id)
                or ("staff•point" in ch_name_clean)
                or ("staff·point" in ch_name_clean)
                or (ch_name_clean == "staffpoint")
            )

            if is_staff_point_channel and isinstance(message.author, discord.Member) and has_management_role(message.author):
                pts_earned, is_valid_token = parse_staff_point_tokens(raw_strip)
                if pts_earned is not None:
                    if not is_valid_token:
                        try:
                            await message.add_reaction("❌")
                        except discord.HTTPException:
                            pass
                        return
                    if not _is_mgmt_present_today(message.guild, uid):
                        await message.channel.send(f"{message.author.mention} لم تسجل حضورك في #staff • management")
                        return
                    _add_staff_leaderboard_points(message.guild, uid, pts_earned)
                    try:
                        await message.add_reaction("✅")
                    except discord.HTTPException:
                        pass
                    await refresh_live_staff_panel(message.guild)

            ch_name_lower = message.channel.name.lower()
            is_ticket_context = (
                "ticket" in ch_name_lower
                or "تكت" in ch_name_lower
                or "تذكرة" in ch_name_lower
                or bool(re.search(r"\b(claim|claimed)\b", message.content.lower()))
                or "استلام" in message.content
                or "تم الاستلام" in message.content
            )
            if isinstance(message.author, discord.Member) and has_management_role(message.author):
                _mark_mgmt_activity_in_record(gid, uid, "messages", amount=1)

                cur_min = int(now.timestamp() // 60)
                last_min = mgmt_active_minute_tracker.get((gid, uid))
                if last_min != cur_min:
                    mgmt_active_minute_tracker[(gid, uid)] = cur_min
                    _mark_mgmt_activity_in_record(gid, uid, "server_minutes", amount=1)

                if is_ticket_context:
                    _mark_mgmt_activity_in_record(gid, uid, "ticket_claims", amount=1)
                    await _send_management_movement_log(
                        message.guild,
                        message.author,
                        f"استلم {message.author.mention} تكت في {message.channel.mention}",
                        color=discord.Color.gold(),
                    )

        last_seen_times[(gid, uid)] = now
        no_checkin_reported.discard((gid, uid))
        radar_alerted_members.discard((gid, uid))
        track_member_activity_smartly(message.guild, uid)

        if message.content.strip():
            last_message_records[(gid, uid)] = (message.content.strip(), now, message.channel.id)
            if isinstance(message.channel, discord.TextChannel):
                recent_channel_activity[message.channel.id].append(
                    (uid, message.content.strip(), now, message.jump_url)
                )

    await bot.process_commands(message)

    if message.guild is not None and (message.guild.id, message.author.id) in active_admin_duties:
        await _check_and_complete_admin_duty(message.guild, message.author.id)


@bot.event
async def on_voice_state_update(member: discord.Member, before: discord.VoiceState, after: discord.VoiceState) -> None:
    if member.bot:
        return

    key = (member.guild.id, member.id)
    now = discord.utils.utcnow()
    is_now_deaf = bool(after.self_deaf or after.deaf)

    if key in voice_join_times:
        joined_at, was_deaf = voice_join_times[key]
        elapsed = max(0, int((now - joined_at).total_seconds()))
        voice_seconds_total[key] += elapsed
        if was_deaf:
            voice_deafen_seconds[key] += elapsed
        else:
            voice_undeafen_seconds[key] += elapsed

        if key in active_admin_duties and not active_admin_duties[key].get("completed"):
            active_admin_duties[key]["accumulated_voice_secs"] = int(active_admin_duties[key].get("accumulated_voice_secs", 0)) + elapsed

    if has_management_role(member):
        if before.channel is not None and before.channel != after.channel and key in mgmt_voice_session_starts:
            sess_start = mgmt_voice_session_starts.pop(key)
            mins_spent = max(1, int((now - sess_start).total_seconds() // 60))
            _mark_mgmt_activity_in_record(member.guild.id, member.id, "voice_minutes", amount=mins_spent)
            _mark_mgmt_activity_in_record(member.guild.id, member.id, "server_minutes", amount=mins_spent)
            await _send_management_movement_log(
                member.guild,
                member,
                f"خرج {member.mention} من voice ({before.channel.mention}) بعد تواجد {mins_spent} دقيقة",
                color=discord.Color.orange(),
            )

        if after.channel is not None and before.channel != after.channel:
            mgmt_voice_session_starts[key] = now
            _mark_mgmt_activity_in_record(member.guild.id, member.id, "voice_joins", amount=1)
            await _send_management_movement_log(
                member.guild,
                member,
                f"انضم {member.mention} الي voice ({after.channel.mention})",
                color=discord.Color.green(),
            )

    if after.channel is not None:
        voice_join_times[key] = (now, is_now_deaf)
        last_seen_times[key] = now
        no_checkin_reported.discard(key)
        radar_alerted_members.discard(key)
        if before.channel != after.channel:
            guild_total_voice_joins[member.guild.id] += 1
    else:
        voice_join_times.pop(key, None)
        last_seen_times[key] = now

    track_member_activity_smartly(member.guild, member.id)
    if key in active_admin_duties:
        await _check_and_complete_admin_duty(member.guild, member.id)


@bot.command(name="point")
@commands.guild_only()
@is_high_staff_check()
async def set_point_channel_command(ctx: commands.Context, channel_arg: str = None) -> None:
    ch = _extract_text_channel_from_text(ctx, channel_arg or "") or (ctx.channel if isinstance(ctx.channel, discord.TextChannel) else None)
    if ch is None:
        await ctx.send("حدد قناة نصية صالحة مثل: `-point`")
        return
    st = _get_staff_guild_state(ctx.guild.id)
    st["point_channel_id"] = ch.id
    save_staff_system_data(staff_system_store)
    await ctx.send(f"تم تحديد {ch.mention} لتسجيل النقاط بالرموز (`Td 1`، `Td 100`، وغيرها).")


@bot.command(name="نقاط", aliases=["points_set"])
@commands.guild_only()
@is_high_staff_check()
async def set_member_unlimited_points_command(ctx: commands.Context, member: discord.Member = None, points_value: int = None) -> None:
    target = resolve_target_member(ctx, member) if member or (ctx.message and ctx.message.mentions) else None
    if target is None or points_value is None:
        await ctx.send("الاستخدام: `-نقاط @عضو 100`")
        return

    st = _get_staff_guild_state(ctx.guild.id)
    if st.get("board_channel_id") is None and isinstance(ctx.channel, discord.TextChannel):
        st["board_channel_id"] = ctx.channel.id

    _set_staff_leaderboard_points(ctx.guild, target.id, int(points_value))
    await refresh_live_staff_panel(ctx.guild)
    await ctx.send(f"تم تسجيل **{int(points_value)}** نقطة لـ {target.mention}.")


@bot.command(name="اسبوع", aliases=["أسبوع", "week_channel"])
@commands.guild_only()
@is_high_staff_check()
async def set_weekly_reset_channel_command(ctx: commands.Context, channel_arg: str = None) -> None:
    ch = _extract_text_channel_from_text(ctx, channel_arg or "") or (ctx.channel if isinstance(ctx.channel, discord.TextChannel) else None)
    if ch is None:
        await ctx.send("حدد قناة نصية صالحة مثل: `-اسبوع #القناة`")
        return
    st = _get_staff_guild_state(ctx.guild.id)
    st["weekly_reset_channel_id"] = ch.id
    save_staff_system_data(staff_system_store)
    await ctx.send(f"تم تحديد قناة التصفير الأسبوعي كل يوم أحد: {ch.mention} (الأسبوع الحالي: **{st['current_week']}**).")


@bot.command(name="كشف_اسبوع", aliases=["كشف_أسبوع", "كشف_الاسبوع"])
@commands.guild_only()
@is_high_staff_check()
async def inspect_week_leaderboard_command(ctx: commands.Context, week_number: int = None) -> None:
    st = _get_staff_guild_state(ctx.guild.id)
    target_week = int(week_number) if week_number is not None else int(st.get("current_week", 5))
    mentions_txt, embeds = _format_week_report_embeds(ctx.guild, target_week, mention_all_mgmt=True)
    for idx_e, emb in enumerate(embeds):
        if idx_e == 0 and mentions_txt:
            await ctx.send(content=mentions_txt, embed=emb, allowed_mentions=discord.AllowedMentions(users=True))
        else:
            await ctx.send(embed=emb)


@bot.command(name="هنا", aliases=["قرار_هنا", "leave_here"])
@commands.guild_only()
@is_high_staff_check()
async def set_leave_decision_here_command(ctx: commands.Context) -> None:
    if not isinstance(ctx.channel, discord.TextChannel):
        await ctx.send("هذا الأمر يعمل داخل القنوات النصية فقط.")
        return
    st = _get_staff_guild_state(ctx.guild.id)
    st["leave_decision_channel_id"] = ctx.channel.id
    save_staff_system_data(staff_system_store)
    await ctx.send(f"تم تعيين {ctx.channel.mention} لإرسال قرارات التأكيد والإلغاء مع المنشن.")


@bot.command(name="انزال", aliases=["إنزال", "demote"])
@commands.guild_only()
@is_high_staff_check()
async def demote_staff_rank_command(ctx: commands.Context, *, raw_args: str = None) -> None:
    if not raw_args or not raw_args.strip():
        await ctx.send("الاستخدام: `-انزال @عضو _ @رتبة`")
        return

    target = None
    if ctx.message and ctx.message.mentions:
        target = ctx.message.mentions[0]
    if target is None:
        first_tok = raw_args.strip().split()[0]
        target = await _find_member_smart(ctx.guild, first_tok)
    if target is None or not isinstance(target, discord.Member):
        await ctx.send("لم يتم العثور على العضو المحدد.")
        return

    cur_idx = _get_member_staff_rank_index(target)
    if cur_idx == 0:
        low_emb = discord.Embed(
            description="هذا الاداري يحمل اقل رول",
            color=discord.Color.red(),
        )
        await ctx.send(embed=low_emb, view=FireStaffMemberView(target.id))
        return

    text_no_user = re.sub(r"<@!?\d+>", " ", raw_args)
    parts = re.split(r"\s*_\s*", text_no_user.strip(), maxsplit=1)

    from_role = None
    to_role = None

    if ctx.message and ctx.message.role_mentions:
        r_mentions = ctx.message.role_mentions
        if len(r_mentions) >= 2:
            from_role, to_role = r_mentions[0], r_mentions[1]
        elif len(r_mentions) == 1:
            to_role = r_mentions[0]

    if len(parts) == 2:
        if from_role is None:
            for tok in reversed(parts[0].strip().split()):
                r = _find_existing_role_smart(ctx.guild, tok)
                if r is not None:
                    from_role = r
                    break
        if to_role is None:
            for tok in parts[1].strip().split():
                r = _find_existing_role_smart(ctx.guild, tok)
                if r is not None:
                    to_role = r
                    break

    if to_role is None:
        if cur_idx is not None and cur_idx > 0:
            prev_label, _ = STAFF_RANK_TIERS[cur_idx - 1]
            to_role = _find_existing_role_smart(ctx.guild, prev_label)

    if to_role is None:
        await ctx.send("لم يتم العثور على الرتبة المطلوبة في السيرفر.")
        return

    if to_role >= ctx.guild.me.top_role:
        await ctx.send(f"ترتيب رول {to_role.mention} أعلى أو مساوٍ لرول البوت.")
        return

    try:
        if from_role is not None and from_role in target.roles and from_role < ctx.guild.me.top_role:
            await target.remove_roles(from_role, reason=f"إنزال رتبة بواسطة {ctx.author}")
        if to_role not in target.roles:
            await target.add_roles(to_role, reason=f"إنزال رتبة بواسطة {ctx.author}")
        await ctx.send(f"تم إنزال رتبة {target.mention} إلى {to_role.mention}.")
    except discord.Forbidden:
        await ctx.send("ليس لدى البوت صلاحية كافية لتعديل رتب هذا العضو.")


@bot.command(name="فصل", aliases=["fire"])
@commands.guild_only()
@is_high_staff_check()
async def fire_staff_command(ctx: commands.Context, member: discord.Member = None) -> None:
    target = resolve_target_member(ctx, member) if member or (ctx.message and ctx.message.mentions) else None
    if target is None:
        await ctx.send("الاستخدام: `-فصل @عضو`")
        return
    await _execute_fire_staff_member(ctx.guild, target, ctx.author)
    await ctx.send("تم الفصل")


def _sanitize_asset_name(raw_name: str, default_prefix: str = "asset") -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]", "_", (raw_name or "").strip())
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")
    if len(cleaned) < 2:
        cleaned = f"{default_prefix}_{random.randint(100, 999)}"
    return cleaned[:32]


def _prepare_emoji_bytes(raw_bytes: bytes, prefer_animated: bool = True) -> tuple:
    im = Image.open(io.BytesIO(raw_bytes))
    is_anim = bool(getattr(im, "is_animated", False) and getattr(im, "n_frames", 1) > 1)

    if is_anim and prefer_animated:
        frames = []
        durations = []
        max_frames = min(im.n_frames, 45)
        for frame_idx in range(max_frames):
            im.seek(frame_idx)
            frame_rgba = im.convert("RGBA").resize((128, 128), Image.Resampling.LANCZOS)
            frames.append(frame_rgba)
            durations.append(int(im.info.get("duration", 60)))

        out = io.BytesIO()
        frames[0].save(
            out,
            format="GIF",
            save_all=True,
            append_images=frames[1:],
            loop=0,
            duration=durations,
            disposal=2,
        )
        data = out.getvalue()
        if len(data) <= 256 * 1024:
            return data, True

    im.seek(0)
    static_rgba = im.convert("RGBA").resize((128, 128), Image.Resampling.LANCZOS)
    out_png = io.BytesIO()
    static_rgba.save(out_png, format="PNG", optimize=True)
    return out_png.getvalue(), False


def _prepare_sticker_file(raw_bytes: bytes, filename_base: str) -> tuple:
    im = Image.open(io.BytesIO(raw_bytes))
    is_anim = bool(getattr(im, "is_animated", False) and getattr(im, "n_frames", 1) > 1)

    if is_anim:
        frames = []
        durations = []
        max_frames = min(im.n_frames, 50)
        for frame_idx in range(max_frames):
            im.seek(frame_idx)
            frame_rgba = im.convert("RGBA").resize((320, 320), Image.Resampling.LANCZOS)
            frames.append(frame_rgba)
            durations.append(int(im.info.get("duration", 60)))

        out_gif = io.BytesIO()
        frames[0].save(
            out_gif,
            format="GIF",
            save_all=True,
            append_images=frames[1:],
            loop=0,
            duration=durations,
            disposal=2,
        )
        data = out_gif.getvalue()
        if len(data) <= 512 * 1024:
            return discord.File(io.BytesIO(data), filename=f"{filename_base}.gif"), True

    im.seek(0)
    static_rgba = im.convert("RGBA").resize((320, 320), Image.Resampling.LANCZOS)
    out_png = io.BytesIO()
    static_rgba.save(out_png, format="PNG", optimize=True)
    return discord.File(io.BytesIO(out_png.getvalue()), filename=f"{filename_base}.png"), False


async def _extract_media_from_context(ctx: commands.Context, raw_arg: str):
    raw_bytes = None
    suggested_name = None

    if ctx.message and ctx.message.attachments:
        att = ctx.message.attachments[0]
        raw_bytes = await att.read()
        suggested_name = os.path.splitext(att.filename or "asset")[0]

    if raw_bytes is None and ctx.message and ctx.message.stickers:
        stk = ctx.message.stickers[0]
        suggested_name = stk.name
        if getattr(stk, "url", None):
            try:
                raw_bytes = await asyncio.to_thread(lambda: urllib.request.urlopen(stk.url, timeout=12).read())
            except Exception:
                raw_bytes = None

    if raw_bytes is None and raw_arg:
        custom_em_match = re.search(r"<a?:([A-Za-z0-9_]+):(\d+)>", raw_arg)
        if custom_em_match:
            em_name, em_id = custom_em_match.group(1), custom_em_match.group(2)
            suggested_name = em_name
            ext = "gif" if raw_arg.startswith("<a:") else "png"
            em_url = f"https://cdn.discordapp.com/emojis/{em_id}.{ext}?size=128&quality=lossless"
            raw_bytes = await asyncio.to_thread(lambda: urllib.request.urlopen(em_url, timeout=12).read())
        else:
            url_match = re.search(r"(https?://\S+)", raw_arg)
            if url_match:
                u = url_match.group(1).strip("<>")
                raw_bytes = await asyncio.to_thread(lambda: urllib.request.urlopen(u, timeout=12).read())
                path_part = u.split("?")[0].rstrip("/").split("/")[-1]
                suggested_name = os.path.splitext(path_part)[0] or "asset"

    if raw_bytes is None and ctx.message and ctx.message.reference and ctx.message.reference.resolved:
        ref_msg = ctx.message.reference.resolved
        if isinstance(ref_msg, discord.Message):
            if ref_msg.attachments:
                raw_bytes = await ref_msg.attachments[0].read()
                suggested_name = os.path.splitext(ref_msg.attachments[0].filename or "asset")[0]
            elif ref_msg.stickers:
                stk = ref_msg.stickers[0]
                suggested_name = stk.name
                if getattr(stk, "url", None):
                    raw_bytes = await asyncio.to_thread(lambda: urllib.request.urlopen(stk.url, timeout=12).read())
            elif ref_msg.content:
                m_em = re.search(r"<a?:([A-Za-z0-9_]+):(\d+)>", ref_msg.content)
                if m_em:
                    suggested_name = m_em.group(1)
                    ext = "gif" if f"<a:{m_em.group(1)}:{m_em.group(2)}>" in ref_msg.content else "png"
                    em_url = f"https://cdn.discordapp.com/emojis/{m_em.group(2)}.{ext}?size=128&quality=lossless"
                    raw_bytes = await asyncio.to_thread(lambda: urllib.request.urlopen(em_url, timeout=12).read())

    return raw_bytes, suggested_name


@bot.command(name="addmj", aliases=["addemoji", "إضافة_إيموجي"])
@commands.guild_only()
@is_high_staff_check()
async def add_custom_emoji_command(ctx: commands.Context, *, args: str = None) -> None:
    raw_arg = (args or "").strip()
    raw_bytes, suggested_name = await _extract_media_from_context(ctx, raw_arg)

    if raw_bytes is None:
        await ctx.send("أرسل صورة أو صورة متحركة أو إيموجي أو رابط مع الأمر `-addmj [الاسم]` (أو رد على رسالة فيها صورة/إيموجي).")
        return

    name_candidate = raw_arg
    if name_candidate:
        name_candidate = re.sub(r"https?://\S+", "", name_candidate)
        name_candidate = re.sub(r"<a?:[A-Za-z0-9_]+:\d+>", "", name_candidate).strip()

    final_name = _sanitize_asset_name(name_candidate or suggested_name or "sudanship_em", "emoji")

    try:
        img_bytes, _ = _prepare_emoji_bytes(raw_bytes, prefer_animated=True)
        try:
            created = await ctx.guild.create_custom_emoji(
                name=final_name,
                image=img_bytes,
                reason=f"إضافة إيموجي بواسطة {ctx.author}",
            )
        except discord.HTTPException:
            static_bytes, _ = _prepare_emoji_bytes(raw_bytes, prefer_animated=False)
            created = await ctx.guild.create_custom_emoji(
                name=final_name,
                image=static_bytes,
                reason=f"إضافة إيموجي بواسطة {ctx.author}",
            )
        await ctx.send(f"تم رفع الإيموجي {created} (`{created.name}`) في السيرفر بنجاح.")
    except discord.Forbidden:
        await ctx.send("ليس لدى البوت صلاحية Manage Emojis and Stickers.")
    except Exception as exc:
        await ctx.send(f"تعذر تجهيز أو رفع الإيموجي: {exc}")


@bot.command(name="addst", aliases=["addsticker", "إضافة_ستيكر"])
@commands.guild_only()
@is_high_staff_check()
async def add_custom_sticker_command(ctx: commands.Context, *, args: str = None) -> None:
    raw_arg = (args or "").strip()
    raw_bytes, suggested_name = await _extract_media_from_context(ctx, raw_arg)

    if raw_bytes is None:
        await ctx.send("أرسل صورة أو صورة متحركة أو ستيكر أو رابط مع الأمر `-addst [الاسم]` (أو رد على رسالة فيها صورة/ستيكر).")
        return

    name_candidate = raw_arg
    if name_candidate:
        name_candidate = re.sub(r"https?://\S+", "", name_candidate)
        name_candidate = re.sub(r"<a?:[A-Za-z0-9_]+:\d+>", "", name_candidate).strip()

    sticker_name = (name_candidate or suggested_name or "sudanship_sticker").strip()[:30]
    if len(sticker_name) < 2:
        sticker_name = f"sticker_{random.randint(100, 999)}"
    safe_base = _sanitize_asset_name(sticker_name, "sticker")

    try:
        sticker_file, _ = _prepare_sticker_file(raw_bytes, safe_base)
        created = await ctx.guild.create_sticker(
            name=sticker_name,
            description=f"ستيكر {sticker_name}",
            emoji="⭐",
            file=sticker_file,
            reason=f"إضافة ستيكر بواسطة {ctx.author}",
        )
        await ctx.send(f"تم إضافة الستيكر **`{created.name}`** إلى السيرفر بنجاح.")
    except discord.Forbidden:
        await ctx.send("ليس لدى البوت صلاحية Manage Emojis and Stickers.")
    except Exception as exc:
        await ctx.send(f"تعذر تجهيز أو رفع الستيكر: {exc}")


@bot.command(name="نقل", aliases=["transfer", "move_role"])
@commands.guild_only()
@is_high_staff_check()
async def transfer_members_roles_command(ctx: commands.Context, *, raw_args: str = None) -> None:
    if not raw_args or not raw_args.strip():
        await ctx.send("الاستخدام: `-نقل @عضو @t _ @s`")
        return

    guild = ctx.guild
    targets = []
    seen_ids = set()

    if ctx.message and ctx.message.mentions:
        for m in ctx.message.mentions:
            if isinstance(m, discord.Member) and m.id not in seen_ids:
                seen_ids.add(m.id)
                targets.append(m)

    text_without_mentions = re.sub(r"<@!?\d+>", " ", raw_args)
    parts = re.split(r"\s*_\s*|\s+(?:إلى|الى|لي|لـ|->|=>|to)\s+", text_without_mentions.strip(), maxsplit=1)

    from_role = None
    to_role = None

    if ctx.message and ctx.message.role_mentions:
        r_mentions = ctx.message.role_mentions
        if len(r_mentions) >= 2:
            from_role, to_role = r_mentions[0], r_mentions[1]
        elif len(r_mentions) == 1:
            to_role = r_mentions[0]

    if len(parts) == 2:
        if from_role is None:
            for tok in reversed(parts[0].strip().split()):
                r = _find_existing_role_smart(guild, tok)
                if r is not None:
                    from_role = r
                    break
        if to_role is None:
            for tok in parts[1].strip().split():
                r = _find_existing_role_smart(guild, tok)
                if r is not None:
                    to_role = r
                    break
    else:
        found_roles = []
        for tok in raw_args.split():
            r = _find_existing_role_smart(guild, tok)
            if r is not None and r not in found_roles:
                found_roles.append(r)
        if len(found_roles) >= 2:
            from_role, to_role = found_roles[0], found_roles[1]
        elif len(found_roles) == 1:
            to_role = found_roles[0]

    if not targets:
        await ctx.send("لم أجد أي عضو محدد للنقل، استخدم: `-نقل @عضو @t _ @s`")
        return

    if to_role is None:
        await ctx.send("لم يتم العثور على الرول الجديد، استخدم: `-نقل @عضو @t _ @s`")
        return

    if to_role >= guild.me.top_role:
        await ctx.send(f"رول {to_role.mention} أعلى أو مساوٍ لأعلى رول يملكه البوت.")
        return

    moved_ok = []
    moved_fail = []

    for member in targets:
        try:
            if from_role is not None and from_role in member.roles and from_role < guild.me.top_role:
                await member.remove_roles(from_role, reason=f"نقل رول بواسطة {ctx.author}")
            if to_role not in member.roles:
                await member.add_roles(to_role, reason=f"نقل رول بواسطة {ctx.author}")
            moved_ok.append(member.mention)
            await asyncio.sleep(0.25)
        except discord.Forbidden:
            moved_fail.append(member.mention)

    summary_lines = []
    if moved_ok:
        from_txt = from_role.mention if from_role else "الرول السابق"
        summary_lines.append(f"تم نقل ({len(moved_ok)}) عضو من {from_txt} إلى {to_role.mention}:\n" + " ".join(moved_ok))
    if moved_fail:
        summary_lines.append(f"تعذر نقل ({len(moved_fail)}) عضو بسبب الصلاحيات:\n" + " ".join(moved_fail))

    await ctx.send("\n\n".join(summary_lines) or "لم يتم إجراء أي نقل.")


@bot.command(name="رقابة_ادارية", aliases=["رقابة", "نشاط_اداري", "مراقبة_الادارة"])
@commands.guild_only()
@is_high_staff_check()
async def staff_monitoring_command(ctx: commands.Context, member: discord.Member = None) -> None:
    guild = ctx.guild
    current_mgmt = _sync_management_roster_and_records(guild)
    week_key = get_saturday_week_key(guild.id)

    if member is not None:
        if not has_management_role(member):
            await ctx.send(f"العضو {member.mention} لا يملك رول `{MANAGEMENT_ROLE_NAME}` حالياً.")
            return

        target_member = member
        rec = get_weekly_mgmt_record(guild.id, target_member.id)
        live_extra_mins = 0
        if (guild.id, target_member.id) in mgmt_voice_session_starts:
            live_extra_mins = int((discord.utils.utcnow() - mgmt_voice_session_starts[(guild.id, target_member.id)]).total_seconds() // 60)

        today_rec = rec.get("today", _empty_day_record())
        days_map = rec.get("days", {})

        week_v_mins = int(rec.get("voice_minutes", 0)) + live_extra_mins
        week_v_joins = int(rec.get("voice_joins", 0))
        week_reacts = int(rec.get("reactions", 0))
        week_msgs = int(rec.get("messages", 0))
        week_tickets = int(rec.get("ticket_claims", 0))
        week_srv_mins = int(rec.get("server_minutes", 0)) + live_extra_mins

        today_v_mins = int(today_rec.get("voice_minutes", 0)) + live_extra_mins
        today_v_joins = int(today_rec.get("voice_joins", 0))
        today_reacts = int(today_rec.get("reactions", 0))
        today_msgs = int(today_rec.get("messages", 0))
        today_tickets = int(today_rec.get("ticket_claims", 0))
        today_srv_mins = int(today_rec.get("server_minutes", 0)) + live_extra_mins

        tz = get_guild_timezone(guild.id)
        sat_dt = datetime.date.fromisoformat(week_key)
        sat_local = datetime.datetime(sat_dt.year, sat_dt.month, sat_dt.day, tzinfo=tz)

        day_lines = []
        for label_ar, py_wd in WEEKDAYS_SAT_TO_FRI:
            offset = (py_wd - 5) % 7
            d_str = (sat_local + datetime.timedelta(days=offset)).date().isoformat()
            d_info = days_map.get(d_str, {})
            present_day = bool(d_info.get("tasks_completed"))
            mark = ".ح" if present_day else ".غ"
            day_lines.append(f"**{label_ar}:** `{mark}`")

        attendance_done = _is_mgmt_present_today(guild, target_member.id)
        attendance_status = "`.ح` (مكتمل المهام)" if attendance_done else "`.غ` (لم يتم إتمام المهام)"
        pts = _get_staff_leaderboard_points(guild.id, target_member.id)

        embed = discord.Embed(
            title=f"رقابة الإداري — {target_member.display_name}",
            description=(
                f"**العضو:** {target_member.mention}\n"
                f"**الحالة اليوم:** {attendance_status}\n"
                f"**النقاط:** `{pts}` نقطة\n\n"
                f"**سجل الأسبوع (من السبت {week_key}):**\n"
                + " • ".join(day_lines)
            ),
            color=discord.Color.blurple(),
            timestamp=discord.utils.utcnow(),
        )
        embed.set_thumbnail(url=target_member.display_avatar.url)
        embed.add_field(
            name="إحصائيات اليوم",
            value=(
                f"• دخول الفويس: `{today_v_joins}` مرة (`{today_v_mins}` د)\n"
                f"• الرياكتات: `{today_reacts}` | التكتات: `{today_tickets}`\n"
                f"• الرسائل: `{today_msgs}` | تواجد: `{today_srv_mins}` د"
            ),
            inline=True,
        )
        embed.add_field(
            name="إحصائيات الأسبوع",
            value=(
                f"• دخول الفويس: `{week_v_joins}` مرة (`{week_v_mins}` د)\n"
                f"• الرياكتات: `{week_reacts}` | التكتات: `{week_tickets}`\n"
                f"• الرسائل: `{week_msgs}` | تواجد: `{week_srv_mins}` د"
            ),
            inline=True,
        )
        embed.set_footer(text="يتم التحديث كل 10 دقائق والتصفير الأسبوعي يوم السبت")
        await ctx.send(embed=embed)
        return

    if not current_mgmt:
        await ctx.send(f"لا يوجد أعضاء برول `{MANAGEMENT_ROLE_NAME}` حالياً.")
        return

    blocks = []
    for m in current_mgmt:
        rec = get_weekly_mgmt_record(guild.id, m.id)
        today_rec = rec.get("today", _empty_day_record())
        att_mark = "`.ح`" if _is_mgmt_present_today(guild, m.id) else "`.غ`"
        pts = _get_staff_leaderboard_points(guild.id, m.id)
        blocks.append(
            f"**{m.mention}** | الحالة اليوم: {att_mark} | النقاط: `{pts}`\n"
            f"• اليوم: فويس `{today_rec.get('voice_joins', 0)}` دخول (`{today_rec.get('voice_minutes', 0)}` د) • رياكت `{today_rec.get('reactions', 0)}` • تكت `{today_rec.get('ticket_claims', 0)}` • رسائل `{today_rec.get('messages', 0)}`\n"
            f"• الأسبوع: فويس `{rec.get('voice_joins', 0)}` دخول (`{rec.get('voice_minutes', 0)}` د) • رياكت `{rec.get('reactions', 0)}` • تكت `{rec.get('ticket_claims', 0)}` • رسائل `{rec.get('messages', 0)}`"
        )

    chunks = []
    cur_chunk = []
    cur_len = 0
    for blk in blocks:
        sep_len = 27 if cur_chunk else 0
        if cur_len + len(blk) + sep_len > 3600:
            chunks.append("\n\n━━━━━━━━━━━━━━━\n\n".join(cur_chunk))
            cur_chunk = [blk]
            cur_len = len(blk)
        else:
            cur_chunk.append(blk)
            cur_len += len(blk) + sep_len
    if cur_chunk:
        chunks.append("\n\n━━━━━━━━━━━━━━━\n\n".join(cur_chunk))

    for part_idx, chunk_txt in enumerate(chunks, start=1):
        title_txt = (
            f"تقرير رقابة الإدارة الأسبوعي — العدد ({len(current_mgmt)}) — أسبوع السبت {week_key}"
            if len(chunks) == 1
            else f"تقرير رقابة الإدارة الأسبوعي ({part_idx}/{len(chunks)}) — العدد ({len(current_mgmt)})"
        )
        embed = discord.Embed(
            title=title_txt,
            description=chunk_txt,
            color=discord.Color.blurple(),
            timestamp=discord.utils.utcnow(),
        )
        embed.set_footer(text="يتصفر كل يوم سبت ويُحدث كل 10 دقائق")
        await ctx.send(embed=embed)


@bot.command(name="لسته", aliases=["قائمة_الادارة", "staff_list"])
@commands.guild_only()
@is_high_staff_check()
async def management_roster_list_command(ctx: commands.Context) -> None:
    guild = ctx.guild
    week_key = get_saturday_week_key(guild.id)
    mgmt_members = _sync_management_roster_and_records(guild)

    if not mgmt_members:
        await ctx.send(f"لا يوجد أعضاء يملكون رول `{MANAGEMENT_ROLE_NAME}` حالياً.")
        return

    sections = []
    for idx, m in enumerate(mgmt_members, start=1):
        rec = get_weekly_mgmt_record(guild.id, m.id)
        today_rec = rec.get("today", _empty_day_record())
        att_mark = "`.ح`" if _is_mgmt_present_today(guild, m.id) else "`.غ`"
        pts = _get_staff_leaderboard_points(guild.id, m.id)
        sections.append(
            f"**{idx}. {m.mention}** (`{m.display_name}`)\n"
            f"• الحالة اليوم: {att_mark} | النقاط: **`{pts}`**\n"
            f"• دخول الفويس: اليوم `{today_rec.get('voice_joins', 0)}` (`{today_rec.get('voice_minutes', 0)}` د) | الأسبوع `{rec.get('voice_joins', 0)}` (`{rec.get('voice_minutes', 0)}` د)\n"
            f"• الرياكتات: اليوم `{today_rec.get('reactions', 0)}` | الأسبوع `{rec.get('reactions', 0)}` • التكتات: الأسبوع `{rec.get('ticket_claims', 0)}`"
        )

    chunks = []
    cur_chunk = []
    cur_len = 0
    for sec in sections:
        sep_len = 32 if cur_chunk else 0
        if cur_len + len(sec) + sep_len > 3600:
            chunks.append("\n\n━━━━━━━━━━━━━━━━━━━━\n\n".join(cur_chunk))
            cur_chunk = [sec]
            cur_len = len(sec)
        else:
            cur_chunk.append(sec)
            cur_len += len(sec) + sep_len
    if cur_chunk:
        chunks.append("\n\n━━━━━━━━━━━━━━━━━━━━\n\n".join(cur_chunk))

    for part_idx, chunk_txt in enumerate(chunks, start=1):
        title_txt = (
            f"لستة أعضاء الإدارة ({MANAGEMENT_ROLE_NAME}) — العدد ({len(mgmt_members)}) — السبت {week_key}"
            if len(chunks) == 1
            else f"لستة أعضاء الإدارة ({part_idx}/{len(chunks)}) — العدد ({len(mgmt_members)})"
        )
        embed = discord.Embed(
            title=title_txt,
            description=chunk_txt,
            color=discord.Color.gold(),
            timestamp=discord.utils.utcnow(),
        )
        embed.set_footer(text="تحديث تلقائي كل 10 دقائق والتصفير الأسبوعي يوم السبت")
        await ctx.send(embed=embed)


@bot.command(name="فحص")
@commands.guild_only()
@is_high_staff_check()
async def check_command(ctx: commands.Context) -> None:
    guild = ctx.guild
    latency_ms = round(bot.latency * 1000)
    total_members = guild.member_count or len(guild.members)
    human_count = sum(1 for m in guild.members if not m.bot) if guild.members else None
    bot_count = sum(1 for m in guild.members if m.bot) if guild.members else None

    embed = discord.Embed(
        title="فحص حالة البوت والسيرفر",
        color=discord.Color.green(),
        timestamp=discord.utils.utcnow(),
    )
    embed.add_field(name="حالة البوت", value="متصل ويعمل", inline=True)
    embed.add_field(name="سرعة الاستجابة (Ping)", value=f"{latency_ms} ms", inline=True)
    embed.add_field(name="البادئة", value="-", inline=True)
    embed.add_field(name="اسم السيرفر", value=guild.name, inline=True)
    embed.add_field(name="إجمالي الأعضاء", value=str(total_members), inline=True)
    if human_count is not None and bot_count is not None:
        embed.add_field(name="البشر / البوتات", value=f"{human_count} بشر | {bot_count} بوت", inline=True)
    await ctx.send(embed=embed)


@bot.command(name="تقرير")
@commands.guild_only()
@is_high_staff_check()
async def server_report_command(ctx: commands.Context) -> None:
    guild = ctx.guild
    now = discord.utils.utcnow()
    embed = _build_weekly_report_embed(guild, now, record_snapshot=True)

    auto_list = activity_history.setdefault("auto_report_guilds", [])
    if guild.id not in auto_list:
        auto_list.append(guild.id)
        save_activity_history(activity_history)

    await ctx.send(embed=embed)

    report_log_ch = get_manual_log_channel(guild, 5)
    if report_log_ch is not None:
        try:
            await report_log_ch.send(
                content="تم تفعيل التحديث التلقائي للتقرير في هذه القناة كل 10 دقائق.",
                embed=embed,
            )
        except discord.Forbidden:
            pass


@bot.command(name="ايقاف_التقرير", aliases=["إيقاف_التقرير", "stop_report"])
@commands.guild_only()
@is_high_staff_check()
async def stop_periodic_report_command(ctx: commands.Context) -> None:
    auto_list = activity_history.setdefault("auto_report_guilds", [])
    if ctx.guild.id in auto_list:
        auto_list.remove(ctx.guild.id)
        save_activity_history(activity_history)
        await ctx.send("تم إيقاف التحديث التلقائي للتقرير كل 10 دقائق.")
    else:
        await ctx.send("التحديث التلقائي للتقرير متوقف بالفعل.")


@bot.command(name="لوق_رقابة", aliases=["لوق_الرقابة", "انشاء_رقابة"])
@commands.guild_only()
@is_high_staff_check()
async def setup_staff_monitoring_channel_command(ctx: commands.Context) -> None:
    ch = get_manual_log_channel(ctx.guild, 3)
    if ch is None:
        await ctx.send("استخدم أولاً `log 3` في قناة رقابة الإدارة لتعيينها يدوياً.")
        return
    week_key = get_saturday_week_key(ctx.guild.id)
    await ctx.send(
        f"قناة رقابة الإدارة المعتمدة هي {ch.mention} لمراقبة تحركات أعضاء رول `{MANAGEMENT_ROLE_NAME}`.\n"
        f"يبدأ الأسبوع الحالي من السبت `{week_key}` ويتصفر تلقائياً مع بداية كل سبت."
    )


@bot.command(name="ذكرني", aliases=["تذكير", "remind"])
@commands.guild_only()
async def reminder_command(ctx: commands.Context, *, raw_args: str = None) -> None:
    if not raw_args or not raw_args.strip():
        await ctx.send("الاستخدام: `-ذكرني <الوقت> <الموضوع>` مثل: `-ذكرني 8 فعالية` أو `-ذكرني 9 مساءً قراية`")
        return

    tz = get_guild_timezone(ctx.guild.id)
    cleaned = raw_args.strip()
    due_utc = None
    topic = ""

    rel_prefix = re.match(r"^((?:بعد\s*)?\d+\s*(?:ث|ثانية|ثواني|د|دقيقة|دقائق|س|ساعة|ساعات|ي|يوم|أيام|ايام))\s*(.*)$", cleaned, flags=re.IGNORECASE)
    if rel_prefix:
        try:
            due_utc = parse_reminder_target_time(rel_prefix.group(1), tz)
            topic = rel_prefix.group(2).strip() or "موعدك"
        except ValueError:
            due_utc = None

    if due_utc is None:
        clock_prefix = re.match(r"^(\d{1,2}(?::\d{2})?\s*(?:صباحاً|صباح|مساءً|مساء|ص|م|am|pm)?)\s*(.*)$", cleaned, flags=re.IGNORECASE)
        if clock_prefix:
            try:
                due_utc = parse_reminder_target_time(clock_prefix.group(1), tz)
                topic = clock_prefix.group(2).strip() or "موعدك"
            except ValueError:
                due_utc = None

    if due_utc is None:
        tokens = cleaned.split()
        for i in range(1, min(4, len(tokens) + 1)):
            candidate_time = " ".join(tokens[:i])
            try:
                due_utc = parse_reminder_target_time(candidate_time, tz)
                topic = " ".join(tokens[i:]).strip() or "موعدك"
                break
            except ValueError:
                continue

    if due_utc is None:
        await ctx.send("لم أتمكن من فهم الوقت. مثال: `-ذكرني 8 فعالية` أو `-ذكرني 9 مساءً قراية` أو `-ذكرني 15د مراجعة`")
        return

    lower_topic = topic.lower()
    mention_all = ("everyone" in lower_topic) or ("@everyone" in lower_topic) or ("الجميع" in topic)
    clean_topic = re.sub(r"@?everyone|الجميع", "", topic, flags=re.IGNORECASE).strip() or "موعدك"

    reminders_store.setdefault("items", []).append({
        "guild_id": ctx.guild.id,
        "channel_id": ctx.channel.id,
        "author_id": ctx.author.id,
        "topic": clean_topic,
        "due_ts": due_utc.timestamp(),
        "mention_all": mention_all,
    })
    save_reminders_data(reminders_store)

    local_dt = due_utc.astimezone(tz)
    scope_txt = "@everyone" if mention_all else ctx.author.mention
    await ctx.send(
        f"تم ضبط التذكير لـ {scope_txt} عن **{clean_topic}** في الساعة **{local_dt.strftime('%I:%M %p')}** (`{tz.key}`)."
    )


@bot.command(name="منطقة_زمنية", aliases=["timezone"])
@commands.guild_only()
@is_high_staff_check()
async def set_timezone_command(ctx: commands.Context, tz_name: str = None) -> None:
    if not tz_name:
        cur = get_guild_timezone(ctx.guild.id).key
        await ctx.send(f"المنطقة الزمنية الحالية: `{cur}`. مثال للتغيير: `-منطقة_زمنية Africa/Cairo` أو `UTC` أو `Asia/Riyadh`")
        return
    try:
        ZoneInfo(tz_name.strip())
    except Exception:
        await ctx.send("اسم المنطقة الزمنية غير صحيح. مثال: `Africa/Khartoum` أو `Africa/Cairo` أو `UTC`.")
        return
    activity_history.setdefault("guild_timezones", {})[str(ctx.guild.id)] = tz_name.strip()
    save_activity_history(activity_history)
    await ctx.send(f"تم تحديث المنطقة الزمنية للسيرفر إلى `{tz_name.strip()}`.")


@bot.command(name="اعلان")
@commands.guild_only()
@is_high_staff_check()
async def announce_command(ctx: commands.Context, *, message: str) -> None:
    cleaned_message = message.strip()
    if not cleaned_message:
        await ctx.send("نص الإعلان فارغ.")
        return

    view = BroadcastConfirmationView(author_id=ctx.author.id, announcement_text=cleaned_message, timeout=120.0)
    preview_banner = await build_banner_attachment(ctx.guild)
    view.message = await ctx.send(
        content=f"معاينة الإعلان بواسطة {ctx.author.mention} (لديك 120 ثانية للتأكيد أو الإلغاء):\n\n{cleaned_message}",
        file=preview_banner,
        view=view,
    )


@bot.command(name="info")
@commands.guild_only()
@is_high_staff_check()
async def member_info_command(ctx: commands.Context, member=None) -> None:
    target = resolve_target_member(ctx, member)
    stats = compute_smart_member_stats(ctx.guild.id, target.id)
    card_file = await generate_reference_style_card(
        member=target,
        invites_count=stats[0],
        inpublic_mins=stats[1],
        deafen_mins=stats[2],
        undeafen_mins=stats[3],
        voice_lvl=stats[4],
        voice_ex=stats[5],
        voice_pct=stats[6],
        chat_lvl=stats[7],
        chat_ex=stats[8],
        chat_pct=stats[9],
    )
    await ctx.send(content=f"{target.mention}", file=card_file)


@bot.command(name="مسح")
@commands.guild_only()
@is_high_staff_check()
async def clear_command(ctx: commands.Context, amount_arg: str = "100", channel_arg: str = None) -> None:
    target_channel = _extract_text_channel_from_text(ctx, channel_arg or "") or _extract_voice_channel_from_text(ctx, channel_arg or "") or ctx.channel
    if target_channel is None:
        await ctx.send("تعذر تحديد القناة المستهدفة.")
        return

    raw_amt = (amount_arg or "100").strip().lower()
    if raw_amt in {"all", "الكل", "لا_محدود", "unlimited"}:
        limit_val = None
    elif raw_amt.isdigit():
        limit_val = max(1, int(raw_amt))
    else:
        await ctx.send("الاستخدام: `-مسح 1000` أو `-مسح all`")
        return

    try:
        await ctx.message.delete()
    except discord.HTTPException:
        pass

    deleted_count = 0
    try:
        if hasattr(target_channel, "purge"):
            purged = await target_channel.purge(limit=limit_val, bulk=True)
            deleted_count = len(purged)
        else:
            async for m in target_channel.history(limit=limit_val):
                try:
                    await m.delete()
                    deleted_count += 1
                    await asyncio.sleep(0.15)
                except discord.HTTPException:
                    pass
    except discord.Forbidden:
        await ctx.send(f"ليس لدى البوت صلاحية حذف الرسائل في {target_channel.mention}.")
        return

    notice = await ctx.send(f"تم حذف {deleted_count} رسالة في {target_channel.mention}.")
    await asyncio.sleep(4)
    try:
        await notice.delete()
    except discord.HTTPException:
        pass


async def get_jail_role_fast(guild: discord.Guild, jail_channel: discord.TextChannel):
    jail_role = _find_existing_role_smart(guild, JAIL_ROLE_NAME)
    if jail_role is None:
        return None

    if guild.id not in jail_prepared_guilds:
        jail_prepared_guilds.add(guild.id)

        async def _apply_overwrites(ch) -> None:
            try:
                if ch.id == jail_channel.id:
                    await ch.set_permissions(jail_role, view_channel=True, send_messages=True, read_message_history=True, connect=False)
                else:
                    await ch.set_permissions(jail_role, view_channel=False, connect=False)
            except discord.Forbidden:
                pass

        await asyncio.gather(*(_apply_overwrites(ch) for ch in guild.channels))

    return jail_role


@bot.command(name="سجن")
@commands.guild_only()
@is_management_or_high_staff_check()
async def jail_command(ctx: commands.Context, member=None, *, reason: str = "مخالفة قوانين السيرفر") -> None:
    target = resolve_target_member(ctx, member)
    guild = ctx.guild
    jail_channel = discord.utils.get(guild.text_channels, name=JAIL_CHANNEL_NAME)
    if jail_channel is None:
        await ctx.send(f"لم يتم العثور على قناة باسم {JAIL_CHANNEL_NAME} في السيرفر.")
        return

    jail_role = await get_jail_role_fast(guild, jail_channel)
    if jail_role is None:
        await ctx.send(f"لم يتم العثور على رول `{JAIL_ROLE_NAME}` في السيرفر.")
        return

    removable_roles = [
        r for r in target.roles
        if not r.is_default() and r.id != jail_role.id and r < guild.me.top_role
    ]
    key = f"{guild.id}:{target.id}"
    if removable_roles:
        jailed_saved_roles[key] = [r.id for r in removable_roles]
        save_jailed_roles(jailed_saved_roles)

    try:
        if removable_roles:
            await target.remove_roles(*removable_roles, reason=f"سجن بواسطة {ctx.author}: {reason}")
        if jail_role not in target.roles:
            await target.add_roles(jail_role, reason=f"سجن بواسطة {ctx.author}: {reason}")
    except discord.Forbidden:
        await ctx.send("تعذر سحب أو إضافة الرولات. تأكد أن رول البوت أعلى من رولات العضو ولديه Manage Roles.")
        return

    await ctx.send(f"تم سجن {target.mention} وسحب رولاته ({len(removable_roles)} رول) ليظهر له شات {jail_channel.mention} فقط.")
    try:
        await jail_channel.send(content=f"{target.mention} تم سجنك بواسطة {ctx.author.mention}.\nالسبب: {reason}")
    except discord.Forbidden:
        pass


@bot.command(name="فك السجن", aliases=["فك_السجن", "فكسجن"])
@commands.guild_only()
@is_management_or_high_staff_check()
async def unjail_command(ctx: commands.Context, member=None) -> None:
    target = resolve_target_member(ctx, member)
    guild = ctx.guild
    key = f"{guild.id}:{target.id}"
    jail_role = _find_existing_role_smart(guild, JAIL_ROLE_NAME)

    saved_ids = jailed_saved_roles.get(key, [])
    restored_count = 0
    skipped_higher_roles = 0
    failed_roles = 0

    try:
        if jail_role is not None and jail_role in target.roles:
            await target.remove_roles(jail_role, reason=f"فك السجن بواسطة {ctx.author}")

        for rid in saved_ids:
            role = guild.get_role(rid)
            if role is None or role.id == (jail_role.id if jail_role else -1):
                continue
            if role >= guild.me.top_role:
                skipped_higher_roles += 1
                continue
            if role not in target.roles:
                try:
                    await target.add_roles(role, reason=f"إرجاع الرولات بعد فك السجن بواسطة {ctx.author}")
                    restored_count += 1
                except discord.Forbidden:
                    failed_roles += 1

        if key in jailed_saved_roles:
            jailed_saved_roles.pop(key, None)
            save_jailed_roles(jailed_saved_roles)
    except discord.Forbidden:
        await ctx.send("تعذر إزالة رول السجن. تأكد من صلاحية Manage Roles وترتيب رول البوت.")
        return

    msg = f"تم فك السجن عن {target.mention} وإزالة رول السجن وإرجاع رولاته ({restored_count} رول)."
    if not saved_ids:
        msg += " (ملاحظة: لم تكن هناك رولات محفوظة لهذا العضو مسبقاً)."
    if skipped_higher_roles > 0:
        msg += f" (تنبيه: تعذر إرجاع {skipped_higher_roles} رول لأن ترتيبها أعلى من رول البوت)."
    if failed_roles > 0:
        msg += f" (تنبيه: فشل إرجاع {failed_roles} رول بسبب الصلاحيات)."
    await ctx.send(msg)


@bot.command(name="ميوت")
@commands.guild_only()
@is_high_staff_check()
async def voice_mute_command(ctx: commands.Context, member=None, *, reason: str = "كتم صوتي إداري") -> None:
    target = resolve_target_member(ctx, member)
    if target.voice is None or target.voice.channel is None:
        await ctx.send(f"{target.mention} غير متصل بقناة صوتية حالياً.")
        return
    try:
        await target.edit(mute=True, reason=reason)
        await ctx.send(f"تم عمل ميوت صوتي لـ {target.mention} في الفويس. السبب: {reason}")
    except discord.Forbidden:
        await ctx.send("ليس لدى البوت صلاحية Mute Members لكتم العضو في الفويس.")


@bot.command(name="تحذير", aliases=["warn"])
@commands.guild_only()
@is_management_or_high_staff_check()
async def warn_member_command(ctx: commands.Context, member=None, *, reason: str = "مخالفة قوانين السيرفر") -> None:
    target = resolve_target_member(ctx, member) if member is not None or (ctx.message and ctx.message.mentions) else None
    if target is None:
        await ctx.send("يرجى تحديد العضو بمنشن صحيح.")
        return

    warnings_channel = get_manual_log_channel(ctx.guild, 1)
    if warnings_channel is None:
        await ctx.send("عين قناة التحذيرات أولاً بكتابة `log 1` في القناة المطلوبة.")
        return

    entry = get_member_warning_entry(ctx.guild.id, target.id)
    entry["count"] = int(entry.get("count", 0)) + 1
    cleaned_reason = reason.strip() or "مخالفة قوانين السيرفر"
    entry["reasons"].append(cleaned_reason)
    save_warnings_data(warnings_records)

    current_count = entry["count"]
    log_embed = discord.Embed(
        title="سجل تحذير عضو",
        description=f"تم تسجيل تحذير جديد للعضو {target.mention}.",
        color=discord.Color.orange() if current_count < 3 else discord.Color.red(),
        timestamp=discord.utils.utcnow(),
    )
    log_embed.add_field(name="العضو", value=target.mention, inline=True)
    log_embed.add_field(name="الإداري", value=ctx.author.mention, inline=True)
    log_embed.add_field(name="إجمالي التحذيرات", value=f"{current_count} تحذير", inline=True)
    log_embed.add_field(name="السبب", value=cleaned_reason, inline=False)

    try:
        await warnings_channel.send(embed=log_embed)
        if current_count >= 3:
            await warnings_channel.send(
                content=f"@everyone {target.mention} دا اخد ({current_count}) تحذيرات",
                allowed_mentions=discord.AllowedMentions(everyone=True, users=True),
            )
    except discord.Forbidden:
        await ctx.send(f"ليس لدى البوت صلاحية إرسال الرسائل في قناة {warnings_channel.mention}.")
        return

    await ctx.send("تم تسجيل تحذير")


@bot.command(name="حذر", aliases=["تحذيرات", "warnings"])
@commands.guild_only()
@is_management_or_high_staff_check()
async def check_member_warnings_command(ctx: commands.Context, member=None) -> None:
    target = resolve_target_member(ctx, member) if member is not None or (ctx.message and ctx.message.mentions) else None
    if target is None:
        await ctx.send("يرجى تحديد العضو بمنشن صحيح.")
        return

    entry = get_member_warning_entry(ctx.guild.id, target.id)
    current_count = int(entry.get("count", 0))
    await ctx.send(f"{target.mention} {current_count} تحذير")


@bot.command(name="الغاء التحذير", aliases=["الغاء_التحذير", "الغاءتحذير", "إلغاء التحذير", "إلغاء_التحذير", "إلغاءتحذير"])
@commands.guild_only()
@is_management_or_high_staff_check()
async def remove_one_warning_command(ctx: commands.Context, member=None) -> None:
    target = resolve_target_member(ctx, member) if member is not None or (ctx.message and ctx.message.mentions) else None
    if target is None:
        await ctx.send("يرجى تحديد العضو بمنشن صحيح.")
        return

    warnings_channel = get_manual_log_channel(ctx.guild, 1)
    if warnings_channel is None:
        await ctx.send("عين قناة التحذيرات أولاً بكتابة `log 1` في القناة المطلوبة.")
        return

    entry = get_member_warning_entry(ctx.guild.id, target.id)
    current_count = int(entry.get("count", 0))
    if current_count > 0:
        entry["count"] = current_count - 1
        if entry["reasons"]:
            entry["reasons"].pop()
    else:
        entry["count"] = 0
        entry["reasons"] = []
    save_warnings_data(warnings_records)

    new_count = entry["count"]
    log_embed = discord.Embed(
        title="تحديث سجل التحذيرات",
        description=f"{new_count} تحذير {target.mention}",
        color=discord.Color.green() if new_count == 0 else discord.Color.blue(),
        timestamp=discord.utils.utcnow(),
    )
    log_embed.add_field(name="العضو", value=target.mention, inline=True)
    log_embed.add_field(name="بواسطة", value=ctx.author.mention, inline=True)
    log_embed.add_field(name="التحذيرات المتبقية", value=f"{new_count} تحذير", inline=True)

    try:
        await warnings_channel.send(embed=log_embed)
    except discord.Forbidden:
        await ctx.send(f"ليس لدى البوت صلاحية إرسال الرسائل في قناة {warnings_channel.mention}.")
        return

    await ctx.send(f"تم تحديث تحذيرات {target.mention} في {warnings_channel.mention} لتصبح ({new_count}).")


@bot.command(name="الغاء التحذيرات", aliases=["الغاء_التحذيرات", "الغاءتحذيرات", "إلغاء التحذيرات", "إلغاء_التحذيرات", "إلغاءتحذيرات"])
@commands.guild_only()
@is_management_or_high_staff_check()
async def clear_all_warnings_command(ctx: commands.Context, member=None) -> None:
    target = resolve_target_member(ctx, member) if member is not None or (ctx.message and ctx.message.mentions) else None
    if target is None:
        await ctx.send("يرجى تحديد العضو بمنشن صحيح.")
        return

    warnings_channel = get_manual_log_channel(ctx.guild, 1)
    if warnings_channel is None:
        await ctx.send("عين قناة التحذيرات أولاً بكتابة `log 1` في القناة المطلوبة.")
        return

    entry = get_member_warning_entry(ctx.guild.id, target.id)
    previous_count = int(entry.get("count", 0))
    entry["count"] = 0
    entry["reasons"] = []
    save_warnings_data(warnings_records)

    log_embed = discord.Embed(
        title="تصفير سجل التحذيرات",
        description=f"0 تحذير {target.mention}",
        color=discord.Color.green(),
        timestamp=discord.utils.utcnow(),
    )
    log_embed.add_field(name="العضو", value=target.mention, inline=True)
    log_embed.add_field(name="بواسطة", value=ctx.author.mention, inline=True)
    log_embed.add_field(name="التحذيرات السابقة", value=f"{previous_count} تحذير", inline=True)

    try:
        await warnings_channel.send(embed=log_embed)
    except discord.Forbidden:
        await ctx.send(f"ليس لدى البوت صلاحية إرسال الرسائل في قناة {warnings_channel.mention}.")
        return

    await ctx.send(f"تم تصفير جميع تحذيرات {target.mention} في {warnings_channel.mention} (0 تحذير).")


@bot.command(name="لوحة_زاجل", aliases=["زاجل", "zajel"])
@commands.guild_only()
@is_high_staff_check()
async def setup_zajel_panel_command(ctx: commands.Context) -> None:
    if isinstance(ctx.channel, discord.TextChannel):
        zajel_panel_channels[(ctx.guild.id, ctx.author.id)] = ctx.channel.id
    banner_file = await build_banner_attachment(ctx.guild)
    embed = discord.Embed(
        description="مرحبا بك يا عضو sudanship انا زاجل اكتب رسالتك لشخص وسوف تصله في الخاص :",
        color=discord.Color.dark_theme(),
    )
    embed.set_image(url=f"attachment://{banner_file.filename}")
    await ctx.send(embed=embed, file=banner_file, view=ZajelPanelView())


@bot.command(name="لوحة_الادارة", aliases=["لوحة_الإدارة", "ادارة", "إدارة"])
@commands.guild_only()
@is_high_staff_check()
async def setup_admin_panel_command(ctx: commands.Context) -> None:
    banner_file = await build_banner_attachment(ctx.guild)
    embed = discord.Embed(
        description="## مرحبا بك يا اداري sudanship",
        color=discord.Color.dark_theme(),
    )
    embed.set_image(url=f"attachment://{banner_file.filename}")
    await ctx.send(embed=embed, file=banner_file, view=AdminControlPanelView())


@bot.command(name="نشر", aliases=["publish", "post"])
@commands.guild_only()
@is_high_staff_check()
async def publish_to_channel_command(ctx: commands.Context, channel_arg: str = None, *, text: str = "") -> None:
    target_channel = _extract_text_channel_from_text(ctx, channel_arg or "")
    if target_channel is None:
        await ctx.send("يرجى تحديد القناة مثل: `-نشر #news النص` أو `-نشر #events النص`")
        return

    cleaned_text = (text or "").strip()
    files_to_send = []
    if ctx.message and ctx.message.attachments:
        for att in ctx.message.attachments:
            try:
                files_to_send.append(await att.to_file())
            except Exception:
                pass

    if not cleaned_text and not files_to_send:
        await ctx.send("اكتب الرسالة التي تريد نشرها أو أرفق صورة.")
        return

    try:
        await target_channel.send(content=cleaned_text or None, files=files_to_send)
        await ctx.send(f"تم النشر في {target_channel.mention} بنجاح.")
    except discord.Forbidden:
        await ctx.send(f"ليس لدى البوت صلاحية الإرسال في {target_channel.mention}.")


@bot.command(name="اوامر", aliases=["أوامر", "commands"])
@commands.guild_only()
async def public_commands_list(ctx: commands.Context) -> None:
    await commands_part_one(ctx)
    await commands_part_two(ctx)


@bot.command(name="اوامر1", aliases=["أوامر1", "commands1"])
@commands.guild_only()
async def commands_part_one(ctx: commands.Context) -> None:
    part_one = (
        "**الجزء الأول — الأوامر العامة:**\n"
        "• `-اوامر` / `-اوامر1` / `-اوامر2` — عرض قوائم الأوامر\n"
        "• `-ping` — فحص سرعة استجابة البوت\n"
        "• `-avatar` — عرض صورة بروفايل عضو\n"
        "• `-banner` — عرض البنر الشخصي لعضو\n"
        "• `-savatar` — صورة بروفايل بإطار مربع مستدير\n"
        "• `-server` — عرض معلومات السيرفر\n"
        "• `-semoji` — إرسال رابط إيموجي مخصص من السيرفر\n"
        "• `-circle` — تحويل صورة أو أفاتار لشكل دائري\n"
        "• `-change` — تحويل صورة أو أفاتار لرمادي\n"
        "• `-roll` — رمي نرد عشوائي\n"
        "• `-myinv` — عرض عدد دعواتك\n"
        "• `-top-invites` — أعلى 10 متصدرين في الدعوات\n"
        "• `-level` — عرض لفل الشات والفويس والترقيات\n"
        "• `-toplevel` / `-topchat` / `-topvoice` — متصدرين اللفلات والشات والفويس\n"
        "• `-نقاطي` / `-توب` — نقاطك ومتصدري التفاعل\n"
        "• `-ذكرني` / `-تذكير` — ضبط تذكير لموعد في القناة\n\n"
        "**أوامر الإدارة:**\n"
        "• `-تحذير` — تسجيل تحذير لعضو في قناة تحذيرات\n"
        "• `-حذر` — عرض عدد تحذيرات عضو\n"
        "• `-الغاء التحذير` — خصم تحذير واحد من عضو\n"
        "• `-الغاء التحذيرات` — تصفير جميع تحذيرات عضو\n"
        "• `-سجن` — سحب رولات العضو وإعطاؤه رول jail\n"
        "• `-فك السجن` — إزالة رول jail وإرجاع رولات العضو"
    )
    await ctx.send(part_one)


@bot.command(name="اوامر2", aliases=["أوامر2", "commands2"])
@commands.guild_only()
async def commands_part_two(ctx: commands.Context) -> None:
    part_two_a = (
        "**الجزء الثاني — الإدارة العليا (اللوحات، التقارير، الرولات):**\n"
        "• `staff 1` — تحديد قناة اللوحة الحية للترتيب\n"
        "• `-point` — تحديد قناة تسجيل النقاط بالرموز\n"
        "• `-نقاط @عضو 100` — تسجيل نقاط غير محدودة لعضو\n"
        "• `-اسبوع` / `-كشف_اسبوع 5` — تعيين قناة التصفير يوم الأحد وكشف أسبوع محدد\n"
        "• `-هنا` — تعيين قناة إرسال قرارات الإجازة مع المنشن\n"
        "• `-انزال @عضو _ @رتبة` / `-فصل @عضو` — إنزال رتبة إداري أو فصله ومنحه member\n"
        "• `log 1` إلى `log 6` — تعيين قنوات اللوق يدوياً\n"
        "• `-addmj` — رفع صورة أو صورة متحركة كإيموجي للسيرفر\n"
        "• `-addst` — رفع صورة أو صورة متحركة أو ستيكر كستيكر للسيرفر\n"
        "• `-نقل @عضو @t _ @s` — نقل عضو بين الرولات\n"
        "• `-لوحة_زاجل` — إنشاء لوحة زاجل واعتراف وإرسال صورة\n"
        "• `-لوحة_الادارة` — إنشاء لوحة تحكم الإدارة والدوام\n"
        "• `-نشر` — نشر رسالة أو صورة في قناة مثل news أو events\n"
        "• `-تقرير` — عرض تقرير السيرفر وتحديثه كل 10 دقائق\n"
        "• `-ايقاف_التقرير` — إيقاف التحديث التلقائي للتقرير\n"
        "• `-لوق_رقابة` — عرض قناة رقابة الإدارة الأسبوعية\n"
        "• `-رقابة` — عرض رقابة الإداري وأيام الأسبوع (.ح / .غ)\n"
        "• `-لسته` — عرض قائمة أعضاء management المحدثة كل 10 دقائق\n"
        "• `-منطقة_زمنية` — عرض أو تغيير المنطقة الزمنية للسيرفر\n"
        "• `-اعلان` — معاينة وبث إعلان خاص للأعضاء مع البنر\n"
        "• `-فحص` — فحص حالة البوت وسرعة الاستجابة والأعضاء\n"
        "• `-info` — توليد بطاقة إحصائيات العضو\n"
        "• `-msg` — إرسال رسالة خاصة لعضو عبر البوت\n"
        "• `-id` — عرض معرف ID لعضو\n"
        "• `-user` — عرض معلومات حساب العضو ورولاته\n"
        "• `-مسح` — حذف رسائل غير محدود في القنوات النصية والصوتية\n"
        "• `-role` / `-roleremove` — إعطاء أو سحب رول من عضو\n"
        "• `-addrole` / `-srole` — إنشاء رول جديد أو سريع\n"
        "• `-roleall` / `-check` — إعطاء رول للجميع أو عرض أعضائه\n"
        "• `-here` / `-pic` / `-live` — إعطاء رولات موجودة في السيرفر\n"
        "• `-nick` — تغيير أو إزالة الاسم المستعار لعضو\n"
        "• `-colors` / `-color` / `-mcolors` / `-ctcolors` — إدارة الألوان\n"
        "• `-rolebc` — بث رسالة خاصة لأعضاء رول محدد"
    )
    part_two_b = (
        "**الإدارة العليا (العقوبات، الفويس، القنوات، الترحيب):**\n"
        "• `-mute` / `-unmute` / `-timeout` — إسكات كتابي أو فكه\n"
        "• `-vmute` / `-vunmute` / `-ميوت` — كتم أو فك كتم صوتي\n"
        "• `-remove-warn` — حذف تحذير محدد برقمه\n"
        "• `-lock` / `-unlock` / `-hide` / `-show` / `-slowmode` — التحكم بالقناة\n"
        "• `-disapplay` / `-applay` — تعطيل أو تفعيل المنشن والصور والروابط\n"
        "• `-say` / `-line` — إرسال رسالة أو خط فاصل وحذف الأمر\n"
        "• `-come` — إرسال مناداة لعضو\n"
        "• `-move` / `-moveme` / `-voiceroom` — نقل وعرض غرف الفويس\n"
        "• `-unban` / `-unban-all` / `-allbans` — إدارة المحظورين\n"
        "• `-unprison` — أمر بديل لفك السجن\n"
        "• `-toggle-wlc` / `-channel-wlc` / `-img-wlc` / `-message-wlc` — إعداد الترحيب\n"
        "• `-settings-wlc` / `-wlc-info` / `-t` / `-restart-wec` — فحص وتجربة الترحيب"
    )
    await ctx.send(part_two_a)
    await ctx.send(part_two_b)


@bot.command(name="help")
@commands.guild_only()
@is_high_staff_check()
async def extra_help_command(ctx: commands.Context) -> None:
    await public_commands_list(ctx)


@bot.command(name="ping")
@commands.guild_only()
async def extra_ping_command(ctx: commands.Context) -> None:
    await ctx.send(f"سرعة الاستجابة: {round(bot.latency * 1000)} ms")


@bot.command(name="id")
@commands.guild_only()
@is_high_staff_check()
async def extra_id_command(ctx: commands.Context, member=None) -> None:
    target = resolve_target_member(ctx, member) if member is not None or (ctx.message and ctx.message.mentions) else ctx.author
    await ctx.send(f"معرف {target.mention} (Discord ID): `{target.id}`")


@bot.command(name="user")
@commands.guild_only()
@is_high_staff_check()
async def extra_user_command(ctx: commands.Context, member=None) -> None:
    target = resolve_target_member(ctx, member)
    roles_txt = ", ".join(r.mention for r in target.roles if not r.is_default()) or "لا يوجد"
    embed = discord.Embed(title=f"معلومات العضو: {target.display_name}", color=target.color if target.color.value else discord.Color.blurple())
    embed.set_thumbnail(url=target.display_avatar.url)
    embed.add_field(name="الاسم", value=str(target), inline=True)
    embed.add_field(name="ID", value=str(target.id), inline=True)
    embed.add_field(name="انضم للسيرفر", value=target.joined_at.strftime("%Y-%m-%d") if target.joined_at else "غير معروف", inline=True)
    embed.add_field(name="إنشاء الحساب", value=target.created_at.strftime("%Y-%m-%d"), inline=True)
    embed.add_field(name="الرولات", value=roles_txt[:1000], inline=False)
    await ctx.send(embed=embed)


@bot.command(name="avatar")
@commands.guild_only()
async def extra_avatar_command(ctx: commands.Context, member=None) -> None:
    target = resolve_target_member(ctx, member)
    embed = discord.Embed(title=f"أفاتار {target.display_name}", color=discord.Color.blurple())
    embed.set_image(url=target.display_avatar.url)
    await ctx.send(embed=embed)


@bot.command(name="banner")
@commands.guild_only()
async def extra_banner_command(ctx: commands.Context, member=None) -> None:
    target = resolve_target_member(ctx, member)
    fetched = await bot.fetch_user(target.id)
    if fetched.banner is None:
        await ctx.send(f"العضو {target.mention} لا يملك بنراً شخصياً.")
        return
    embed = discord.Embed(title=f"بنر {target.display_name}", color=discord.Color.blurple())
    embed.set_image(url=fetched.banner.url)
    await ctx.send(embed=embed)


@bot.command(name="savatar")
@commands.guild_only()
async def extra_savatar_command(ctx: commands.Context, member=None) -> None:
    target = resolve_target_member(ctx, member)
    size = 256
    try:
        raw_bytes = await target.display_avatar.replace(size=size, format="png").read()
        av = Image.open(io.BytesIO(raw_bytes)).convert("RGBA").resize((size, size))
    except Exception:
        av = Image.new("RGBA", (size, size), (40, 44, 52, 255))
    canvas = Image.new("RGBA", (size + 40, size + 40), (16, 18, 22, 255))
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle([12, 12, size + 28, size + 28], radius=36, outline=(235, 240, 248, 255), width=4)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, size, size], radius=28, fill=255)
    canvas.paste(av, (20, 20), mask)
    buf = io.BytesIO()
    canvas.save(buf, format="PNG")
    buf.seek(0)
    await ctx.send(file=discord.File(buf, filename=f"savatar_{target.id}.png"))


@bot.command(name="server")
@commands.guild_only()
async def extra_server_command(ctx: commands.Context) -> None:
    g = ctx.guild
    embed = discord.Embed(title=f"معلومات السيرفر: {g.name}", color=discord.Color.green())
    if g.icon:
        embed.set_thumbnail(url=g.icon.url)
    embed.add_field(name="Server ID", value=str(g.id), inline=True)
    embed.add_field(name="الأونر", value=g.owner.mention if g.owner else "غير معروف", inline=True)
    embed.add_field(name="الأعضاء", value=str(g.member_count or len(g.members)), inline=True)
    embed.add_field(name="الرولات", value=str(len(g.roles)), inline=True)
    embed.add_field(name="القنوات", value=str(len(g.channels)), inline=True)
    await ctx.send(embed=embed)


@bot.command(name="semoji")
@commands.guild_only()
async def extra_semoji_command(ctx: commands.Context, emoji_query: str) -> None:
    q = emoji_query.strip()
    emoji_obj = None
    if q.isdigit():
        emoji_obj = discord.utils.get(ctx.guild.emojis, id=int(q))
    else:
        for em in ctx.guild.emojis:
            if em.name.lower() == q.lower() or str(em) == q or str(em.id) in q:
                emoji_obj = em
                break
    if emoji_obj is None:
        await ctx.send("لم يتم العثور على الإيموجي المخصص في السيرفر.")
        return
    await ctx.send(emoji_obj.url)


async def _fetch_image_for_filter(ctx: commands.Context, arg: str = None):
    if ctx.message and ctx.message.attachments:
        att = ctx.message.attachments[0]
        if att.content_type and "image" in att.content_type:
            return await att.read()
    if arg:
        cleaned = arg.strip().strip("<@!>").strip()
        if cleaned.isdigit():
            m = ctx.guild.get_member(int(cleaned))
            if m:
                return await m.display_avatar.replace(size=256, format="png").read()
        if cleaned.startswith(("http://", "https://")):
            return await asyncio.to_thread(lambda: urllib.request.urlopen(cleaned, timeout=10).read())
    target = resolve_target_member(ctx, None)
    return await target.display_avatar.replace(size=256, format="png").read()


@bot.command(name="circle")
@commands.guild_only()
async def extra_circle_command(ctx: commands.Context, target_or_url: str = None) -> None:
    try:
        raw = await _fetch_image_for_filter(ctx, target_or_url)
        im = Image.open(io.BytesIO(raw)).convert("RGBA").resize((256, 256))
        out = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
        mask = Image.new("L", (256, 256), 0)
        ImageDraw.Draw(mask).ellipse([0, 0, 256, 256], fill=255)
        out.paste(im, (0, 0), mask)
        buf = io.BytesIO()
        out.save(buf, format="PNG")
        buf.seek(0)
        await ctx.send(file=discord.File(buf, filename="circle.png"))
    except Exception as exc:
        await ctx.send(f"تعذر تحويل الصورة: {exc}")


@bot.command(name="change")
@commands.guild_only()
async def extra_change_command(ctx: commands.Context, target_or_url: str = None) -> None:
    try:
        raw = await _fetch_image_for_filter(ctx, target_or_url)
        gray = Image.open(io.BytesIO(raw)).convert("L").convert("RGBA")
        buf = io.BytesIO()
        gray.save(buf, format="PNG")
        buf.seek(0)
        await ctx.send(file=discord.File(buf, filename="grayscale.png"))
    except Exception as exc:
        await ctx.send(f"تعذر تحويل الصورة للرمادي: {exc}")


@bot.command(name="roll")
@commands.guild_only()
async def extra_roll_command(ctx: commands.Context, sides: int = 6) -> None:
    max_val = max(2, min(1000, int(sides)))
    await ctx.send(f"نتيجة رمي النرد (1-{max_val}): **{random.randint(1, max_val)}**")


@bot.command(name="myinv")
@commands.guild_only()
async def extra_myinv_command(ctx: commands.Context) -> None:
    stats = compute_smart_member_stats(ctx.guild.id, ctx.author.id)
    await ctx.send(f"عدد دعواتك الحالية: **{stats[0]}**")


@bot.command(name="top-invites")
@commands.guild_only()
async def extra_top_invites_command(ctx: commands.Context) -> None:
    totals = defaultdict(int)
    for (gid, uid), cnt in invite_use_counts.items():
        if gid == ctx.guild.id:
            totals[uid] += cnt
    try:
        for inv in await ctx.guild.invites():
            if inv.inviter and inv.uses:
                totals[inv.inviter.id] = max(totals[inv.inviter.id], inv.uses)
    except Exception:
        pass
    ranked = sorted(totals.items(), key=lambda x: x[1], reverse=True)[:10]
    entries = [(uid, f"{cnt} دعوة") for uid, cnt in ranked if cnt > 0]
    await send_leaderboard_embed_with_banner(
        ctx=ctx,
        title="متصدرين الدعوات",
        subtitle=f"سيرفر {ctx.guild.name}",
        entries=entries,
        color=discord.Color.gold(),
    )


@bot.command(name="msg")
@commands.guild_only()
@is_high_staff_check()
async def extra_msg_command(ctx: commands.Context, member: discord.Member = None, *, text: str = None) -> None:
    if member is None or not text or not text.strip():
        await ctx.send("الاستخدام الصحيح: `-msg @عضو النص`")
        return
    try:
        await member.send(text.strip())
        await ctx.send(f"تم إرسال الرسالة الخاصة إلى {member.mention}.")
    except discord.Forbidden:
        await ctx.send(f"تعذر إرسال رسالة خاصة إلى {member.mention} (الخاص مغلق).")


@bot.command(name="level")
@commands.guild_only()
async def extra_level_command(ctx: commands.Context, member=None) -> None:
    target = resolve_target_member(ctx, member)
    track_member_activity_smartly(ctx.guild, target.id)
    stats = compute_smart_member_stats(ctx.guild.id, target.id)
    promo = compute_promotion_progress(ctx.guild.id, target.id)

    embed = discord.Embed(
        title=f"مستوى وترقيات {target.display_name}",
        description=f"العضو: {target.mention}",
        color=discord.Color.blurple(),
        timestamp=discord.utils.utcnow(),
    )
    embed.set_thumbnail(url=target.display_avatar.url)
    embed.add_field(name="لفل الشات", value=f"**Lv.{stats[7]}** ({stats[10]} رسالة | {stats[8]} XP)", inline=True)
    embed.add_field(name="لفل الفويس", value=f"**Lv.{stats[4]}** ({stats[1]} دقيقة | {stats[5]} XP)", inline=True)
    embed.add_field(name="الدعوات", value=f"**{stats[0]}** دعوة", inline=True)
    embed.add_field(name="نقاط الترقية", value=f"**{promo['points']}** نقطة (رتبة الترقية **#{promo['promo_rank']}**)", inline=True)
    embed.add_field(
        name="تقدم الترقية القادمة",
        value=f"**{promo['progress_pct']}%** — متبقي **{promo['remaining']}** نقطة للوصول إلى **{promo['next_target']}**",
        inline=False,
    )
    await ctx.send(embed=embed)


@bot.command(name="toplevel", aliases=["topchat", "topvoice"])
@commands.guild_only()
async def extra_toplevel_command(ctx: commands.Context, period: str = "weekly") -> None:
    invoked = (ctx.invoked_with or "toplevel").lower()
    mode = period.strip().lower() if period else "weekly"
    if mode not in {"daily", "weekly"}:
        mode = "weekly"

    scores = []
    for m in ctx.guild.members:
        if not m.bot:
            track_member_activity_smartly(ctx.guild, m.id)
            st = compute_smart_member_stats(ctx.guild.id, m.id)
            if invoked == "topchat":
                metric = st[8]
                label = f"لفل الشات: {st[7]} | {st[10]} رسالة ({metric} XP)"
            elif invoked == "topvoice":
                metric = st[5]
                label = f"لفل الفويس: {st[4]} | {st[1]} دقيقة ({metric} XP)"
            else:
                metric = st[8] + st[5] * 5
                label = f"شات Lv.{st[7]} ({st[10]} رسالة) • فويس Lv.{st[4]} ({st[1]} د) — {metric} XP"
            if metric > 0:
                scores.append((m.id, label, metric))

    scores.sort(key=lambda x: x[2], reverse=True)
    entries = [(uid, label) for uid, label, _ in scores[:10]]

    if invoked == "topchat":
        board_title = "متصدرين الشات (أعلى 10)"
    elif invoked == "topvoice":
        board_title = "متصدرين الفويس (أعلى 10)"
    else:
        board_title = f"متصدرين اللفلات — أعلى 10 ({mode.upper()})"

    await send_leaderboard_embed_with_banner(
        ctx=ctx,
        title=board_title,
        subtitle=f"سيرفر {ctx.guild.name}",
        entries=entries,
        color=discord.Color.blurple(),
    )


@bot.command(name="role")
@commands.guild_only()
@is_high_staff_check()
async def extra_role_command(ctx: commands.Context, member: discord.Member = None, *, role_arg: str = None) -> None:
    target = resolve_target_member(ctx, member) if member else None
    role = _extract_role_from_args(ctx, role_arg or "")
    if target is None or role is None:
        await ctx.send("الاستخدام الصحيح: `-role @عضو @رول`")
        return
    if role in target.roles:
        await ctx.send(f"العضو {target.mention} يمتلك رول {role.mention} مسبقاً.")
        return
    try:
        await target.add_roles(role, reason=f"إعطاء رول بواسطة {ctx.author}")
        await ctx.send(f"تم إعطاء رول {role.mention} إلى {target.mention}.")
    except discord.Forbidden:
        await ctx.send("ليس لدى البوت صلاحية أو ترتيب كافٍ لإعطاء هذا الرول.")


@bot.command(name="roleremove")
@commands.guild_only()
@is_high_staff_check()
async def extra_roleremove_command(ctx: commands.Context, member: discord.Member = None, *, role_arg: str = None) -> None:
    target = resolve_target_member(ctx, member) if member else None
    role = _extract_role_from_args(ctx, role_arg or "")
    if target is None or role is None:
        await ctx.send("الاستخدام الصحيح: `-roleremove @عضو @رول`")
        return
    if role not in target.roles:
        await ctx.send(f"العضو {target.mention} لا يمتلك رول {role.mention}.")
        return
    try:
        await target.remove_roles(role, reason=f"سحب رول بواسطة {ctx.author}")
        await ctx.send(f"تم سحب رول {role.mention} من {target.mention}.")
    except discord.Forbidden:
        await ctx.send("ليس لدى البوت صلاحية أو ترتيب كافٍ لسحب هذا الرول.")


@bot.command(name="addrole")
@commands.guild_only()
@is_high_staff_check()
async def extra_addrole_command(ctx: commands.Context, *, args: str = None) -> None:
    if not args or not args.strip():
        await ctx.send("الاستخدام الصحيح: `-addrole اسم_الرول`")
        return
    parts = args.strip().split()
    parsed_color = discord.Color.default()
    if len(parts) >= 2 and parts[0].startswith("#") and len(parts[0]) == 7:
        c = parse_hex_color(parts[0])
        if c is not None:
            parsed_color = c
            role_name = " ".join(parts[1:])
        else:
            role_name = args.strip()
    elif len(parts) >= 2 and parts[-1].startswith("#") and len(parts[-1]) == 7:
        c = parse_hex_color(parts[-1])
        if c is not None:
            parsed_color = c
            role_name = " ".join(parts[:-1])
        else:
            role_name = args.strip()
    else:
        role_name = args.strip()

    existing = _find_existing_role_smart(ctx.guild, role_name)
    if existing is not None:
        await ctx.send(f"الرول موجود مسبقاً في السيرفر: {existing.mention}")
        return

    try:
        created = await ctx.guild.create_role(name=role_name, color=parsed_color, reason=f"إنشاء رول بواسطة {ctx.author}")
        await ctx.send(f"تم إنشاء الرول {created.mention} بنجاح.")
    except discord.Forbidden:
        await ctx.send("ليس لدى البوت صلاحية Manage Roles.")


@bot.command(name="srole")
@commands.guild_only()
@is_high_staff_check()
async def extra_srole_command(ctx: commands.Context, *, role_name: str = None) -> None:
    if not role_name or not role_name.strip():
        await ctx.send("الاستخدام الصحيح: `-srole اسم_الرول`")
        return
    existing = _find_existing_role_smart(ctx.guild, role_name.strip())
    if existing is not None:
        await ctx.send(f"الرول موجود مسبقاً في السيرفر: {existing.mention}")
        return
    try:
        created = await ctx.guild.create_role(name=role_name.strip(), reason=f"إنشاء سريع بواسطة {ctx.author}")
        await ctx.send(f"تم إنشاء الرول السريع {created.mention}.")
    except discord.Forbidden:
        await ctx.send("ليس لدى البوت صلاحية Manage Roles.")


@bot.command(name="roleall")
@commands.guild_only()
@is_high_staff_check()
async def extra_roleall_command(ctx: commands.Context, *, role_arg: str = None) -> None:
    role = _extract_role_from_args(ctx, role_arg or "")
    if role is None:
        await ctx.send("الاستخدام الصحيح: `-roleall @رول`")
        return
    if role >= ctx.guild.me.top_role:
        await ctx.send("ترتيب الرول أعلى أو مساوٍ لرول البوت.")
        return
    status_msg = await ctx.send(f"جاري إعطاء رول {role.mention} للأعضاء...")
    added = 0
    for m in ctx.guild.members:
        if not m.bot and role not in m.roles:
            try:
                await m.add_roles(role, reason=f"roleall بواسطة {ctx.author}")
                added += 1
                await asyncio.sleep(0.4)
            except discord.Forbidden:
                pass
    await status_msg.edit(content=f"تم إعطاء رول {role.mention} لـ **{added}** عضو.")


@bot.command(name="check")
@commands.guild_only()
@is_high_staff_check()
async def extra_role_check_command(ctx: commands.Context, *, role_arg: str = None) -> None:
    role = _extract_role_from_args(ctx, role_arg or "")
    if role is None:
        await ctx.send("الاستخدام الصحيح: `-check @رول`")
        return
    members_with_role = [m.mention for m in role.members]
    preview = ", ".join(members_with_role[:25]) or "لا يوجد أعضاء"
    embed = discord.Embed(title=f"أعضاء رول {role.name} ({len(members_with_role)})", description=preview, color=role.color if role.color.value else discord.Color.blurple())
    await ctx.send(embed=embed)


async def _assign_existing_role_only(ctx: commands.Context, member: discord.Member, role_query: str) -> None:
    role = _find_existing_role_smart(ctx.guild, role_query)
    if role is None:
        await ctx.send(f"لم يتم العثور على رول مطابق لـ `{role_query}` في السيرفر.")
        return
    if role >= ctx.guild.me.top_role:
        await ctx.send(f"ترتيب رول {role.mention} أعلى أو مساوٍ لرول البوت.")
        return
    try:
        await member.add_roles(role, reason=f"إعطاء رول {role.name} بواسطة {ctx.author}")
        await ctx.send(f"تم إعطاء رول {role.mention} إلى {member.mention}.")
    except discord.Forbidden:
        await ctx.send("ليس لدى البوت صلاحية أو ترتيب كافٍ لإعطاء الرول.")


@bot.command(name="here")
@commands.guild_only()
@is_high_staff_check()
async def extra_here_role_command(ctx: commands.Context, member: discord.Member = None) -> None:
    target = resolve_target_member(ctx, member)
    await _assign_existing_role_only(ctx, target, "Here")


@bot.command(name="pic")
@commands.guild_only()
@is_high_staff_check()
async def extra_pic_role_command(ctx: commands.Context, member: discord.Member = None) -> None:
    target = resolve_target_member(ctx, member)
    await _assign_existing_role_only(ctx, target, "pic")


@bot.command(name="live")
@commands.guild_only()
@is_high_staff_check()
async def extra_live_role_command(ctx: commands.Context, member: discord.Member = None) -> None:
    target = resolve_target_member(ctx, member)
    await _assign_existing_role_only(ctx, target, "live")


@bot.command(name="sticker")
@commands.guild_only()
@is_high_staff_check()
async def extra_sticker_role_command(ctx: commands.Context, member: discord.Member = None) -> None:
    target = resolve_target_member(ctx, member)
    await _assign_existing_role_only(ctx, target, "sticker")


@bot.command(name="soundbord", aliases=["soundboard"])
@commands.guild_only()
@is_high_staff_check()
async def extra_soundboard_role_command(ctx: commands.Context, member: discord.Member = None) -> None:
    target = resolve_target_member(ctx, member)
    await _assign_existing_role_only(ctx, target, "soundbord")


@bot.command(name="nick")
@commands.guild_only()
@is_high_staff_check()
async def extra_nick_command(ctx: commands.Context, member: discord.Member = None, *, new_nick: str = None) -> None:
    target = resolve_target_member(ctx, member)
    try:
        await target.edit(nick=new_nick.strip() if new_nick else None, reason=f"تغيير اسم بواسطة {ctx.author}")
        await ctx.send(f"تم تحديث اسم {target.mention}.")
    except discord.Forbidden:
        await ctx.send("ليس لدى البوت صلاحية Manage Nicknames أو ترتيب كافٍ.")


@bot.command(name="colors")
@commands.guild_only()
@is_high_staff_check()
async def extra_colors_command(ctx: commands.Context) -> None:
    lines = [f"`{idx+1}` — **{name}** (`#{val:06X}`)" for idx, (name, val) in enumerate(PALETTE_COLORS)]
    await ctx.send(embed=discord.Embed(title="علبة ألوان السيرفر", description="\n".join(lines), color=discord.Color.random()))


@bot.command(name="color")
@commands.guild_only()
@is_high_staff_check()
async def extra_color_command(ctx: commands.Context, index: int = None) -> None:
    if index is None or index < 1 or index > len(PALETTE_COLORS):
        await ctx.send(f"اختر رقماً من 1 إلى {len(PALETTE_COLORS)} باستخدام `-color <رقم>`.")
        return
    name, val = PALETTE_COLORS[index - 1]
    role_title = f"Color-{name}"
    role = _find_existing_role_smart(ctx.guild, role_title)
    if role is None:
        try:
            role = await ctx.guild.create_role(name=role_title, color=discord.Color(val), reason="رتبة لون")
        except discord.Forbidden:
            await ctx.send("ليس لدى البوت صلاحية إنشاء رول اللون.")
            return
    for cname, _ in PALETTE_COLORS:
        old_r = _find_existing_role_smart(ctx.guild, f"Color-{cname}")
        if old_r and old_r in ctx.author.roles:
            try:
                await ctx.author.remove_roles(old_r)
            except discord.Forbidden:
                pass
    try:
        await ctx.author.add_roles(role)
        await ctx.send(f"تم إعطاؤك لون **{name}** ({role.mention}).")
    except discord.Forbidden:
        await ctx.send("تعذر إضافة رول اللون.")


@bot.command(name="mcolors")
@commands.guild_only()
@is_high_staff_check()
async def extra_mcolors_command(ctx: commands.Context) -> None:
    await ctx.send("اختر لونك من القائمة التفاعلية:", view=ColorSelectView(ctx.author.id))


@bot.command(name="ctcolors")
@commands.guild_only()
@is_high_staff_check()
async def extra_ctcolors_command(ctx: commands.Context) -> None:
    created = 0
    for name, val in PALETTE_COLORS:
        r_name = f"Color-{name}"
        if _find_existing_role_smart(ctx.guild, r_name) is None:
            try:
                await ctx.guild.create_role(name=r_name, color=discord.Color(val), reason="إنشاء رتب الألوان تلقائياً")
                created += 1
                await asyncio.sleep(0.3)
            except discord.Forbidden:
                break
    await ctx.send(f"تم إنشاء **{created}** رتبة لون جديدة.")


@bot.command(name="rolebc")
@commands.guild_only()
@is_high_staff_check()
async def extra_rolebc_command(ctx: commands.Context, role_id_or_mention: str = None, *, broadcast_msg: str = None) -> None:
    role = _extract_role_from_args(ctx, role_id_or_mention or "")
    if role is None or not broadcast_msg or not broadcast_msg.strip():
        await ctx.send("الاستخدام الصحيح: `-rolebc <Role_ID/@role> <الرسالة>`")
        return
    sent_ok = 0
    sent_fail = 0
    for m in role.members:
        if not m.bot:
            try:
                await m.send(broadcast_msg.strip())
                sent_ok += 1
                await asyncio.sleep(0.5)
            except discord.Forbidden:
                sent_fail += 1
    await ctx.send(f"اكتمل البث لرول {role.mention}: نجح **{sent_ok}** | تعذر **{sent_fail}**.")


@bot.command(name="toggle-wlc")
@commands.guild_only()
@is_high_staff_check()
async def extra_toggle_wlc_command(ctx: commands.Context, state: str = None) -> None:
    s = (state or "").strip().lower()
    if s in {"on", "تشغيل", "enable", "true"}:
        welcome_settings["enabled"] = True
    elif s in {"off", "ايقاف", "إيقاف", "disable", "false"}:
        welcome_settings["enabled"] = False
    else:
        welcome_settings["enabled"] = not bool(welcome_settings.get("enabled", True))
    save_welcome_config(welcome_settings)
    await ctx.send(f"حالة نظام الترحيب الآن: **{'مفعل' if welcome_settings['enabled'] else 'متوقف'}**")


@bot.command(name="channel-wlc")
@commands.guild_only()
@is_high_staff_check()
async def extra_channel_wlc_command(ctx: commands.Context, channel_arg: str = None) -> None:
    ch = _extract_text_channel_from_text(ctx, channel_arg or "") or (ctx.channel if isinstance(ctx.channel, discord.TextChannel) else None)
    if ch is None:
        await ctx.send("حدد قناة نصية صالحة.")
        return
    welcome_settings["channel_id"] = ch.id
    save_welcome_config(welcome_settings)
    await ctx.send(f"تم تحديد قناة الترحيب: {ch.mention}")


@bot.command(name="img-wlc")
@commands.guild_only()
@is_high_staff_check()
async def extra_img_wlc_command(ctx: commands.Context, url: str = None) -> None:
    if not url or not url.strip().startswith(("http://", "https://")):
        await ctx.send("يرجى إرسال رابط صورة صحيح يبدأ بـ http أو https.")
        return
    welcome_settings["image_url"] = url.strip()
    save_welcome_config(welcome_settings)
    await ctx.send("تم تحديث صورة خلفية الترحيب.")


@bot.command(name="message-wlc")
@commands.guild_only()
@is_high_staff_check()
async def extra_message_wlc_command(ctx: commands.Context, *, welcome_text: str = None) -> None:
    if not welcome_text or not welcome_text.strip():
        await ctx.send("اكتب نص رسالة الترحيب بعد الأمر.")
        return
    welcome_settings["message"] = welcome_text.strip()
    save_welcome_config(welcome_settings)
    await ctx.send("تم تحديث نص رسالة الترحيب.")


@bot.command(name="settings-wlc")
@commands.guild_only()
@is_high_staff_check()
async def extra_settings_wlc_command(ctx: commands.Context) -> None:
    ch_id = welcome_settings.get("channel_id")
    ch_txt = f"<#{ch_id}>" if ch_id else "افتراضي"
    embed = discord.Embed(title="إعدادات الترحيب الحالية", color=discord.Color.teal())
    embed.add_field(name="الحالة", value="مفعل" if welcome_settings.get("enabled", True) else "متوقف", inline=True)
    embed.add_field(name="القناة", value=ch_txt, inline=True)
    embed.add_field(name="الصورة", value=welcome_settings.get("image_url") or "بدون صورة", inline=False)
    embed.add_field(name="الرسالة", value=str(welcome_settings.get("message") or ""), inline=False)
    await ctx.send(embed=embed)


@bot.command(name="wlc-info")
@commands.guild_only()
@is_high_staff_check()
async def extra_wlc_info_command(ctx: commands.Context) -> None:
    embed = discord.Embed(title="دليل المتغيرات المتاحة للترحيب", color=discord.Color.teal())
    embed.add_field(name="المتغيرات", value="`{user}` منشن العضو\n`{username}` اسم الحساب\n`{display_name}` الاسم الظاهر\n`{server}` اسم السيرفر\n`{count}` عدد الأعضاء\n`{id}` معرف العضو", inline=False)
    await ctx.send(embed=embed)


@bot.command(name="t")
@commands.guild_only()
@is_high_staff_check()
async def extra_test_wlc_command(ctx: commands.Context, member: discord.Member = None) -> None:
    target = resolve_target_member(ctx, member)
    res = await _send_welcome_for_member(ctx.guild, target, test_channel=ctx.channel)
    if res == "sent":
        await ctx.send("تم إرسال تجربة الترحيب.", delete_after=4)


@bot.command(name="restart-wec")
@commands.guild_only()
@is_high_staff_check()
async def extra_restart_wec_command(ctx: commands.Context) -> None:
    welcome_settings.clear()
    welcome_settings.update(load_welcome_config())
    welcome_settings["enabled"] = True
    welcome_settings["channel_id"] = None
    welcome_settings["image_url"] = ""
    welcome_settings["message"] = "أهلاً بك {user} في {server}! رقمك: {count}"
    save_welcome_config(welcome_settings)
    await ctx.send("تمت إعادة ضبط إعدادات الترحيب للوضع الافتراضي.")


@bot.command(name="نقاطي")
@commands.guild_only()
async def extra_my_points_command(ctx: commands.Context) -> None:
    track_member_activity_smartly(ctx.guild, ctx.author.id)
    promo = compute_promotion_progress(ctx.guild.id, ctx.author.id)
    await ctx.send(
        f"نقاطك الحالية يا {ctx.author.mention}: **{promo['points']}** نقطة "
        f"(رتبة الترقية **#{promo['promo_rank']}** — متبقي **{promo['remaining']}** نقطة للترقية القادمة)"
    )


@bot.command(name="توب")
@commands.guild_only()
async def extra_top_points_command(ctx: commands.Context) -> None:
    rows = []
    for m in ctx.guild.members:
        if not m.bot:
            track_member_activity_smartly(ctx.guild, m.id)
            promo = compute_promotion_progress(ctx.guild.id, m.id)
            if promo["points"] > 0:
                rows.append((m.id, f"{promo['points']} نقطة • رتبة ترقية #{promo['promo_rank']}", promo["points"]))
    rows.sort(key=lambda x: x[2], reverse=True)
    entries = [(uid, pts_str) for uid, pts_str, _ in rows[:10]]
    await send_leaderboard_embed_with_banner(
        ctx=ctx,
        title="متصدرين التفاعل والنقاط (أعلى 10)",
        subtitle=f"سيرفر {ctx.guild.name}",
        entries=entries,
        color=discord.Color.green(),
    )


@bot.command(name="come")
@commands.guild_only()
@is_high_staff_check()
async def extra_come_command(ctx: commands.Context, member: discord.Member = None) -> None:
    target = resolve_target_member(ctx, member) if member else None
    if target is None:
        await ctx.send("الاستخدام الصحيح: `-come @عضو`")
        return
    vc_name = ctx.author.voice.channel.mention if (ctx.author.voice and ctx.author.voice.channel) else ctx.channel.mention
    try:
        await target.send(f"تمت مناداتك إلى {vc_name} في سيرفر **{ctx.guild.name}** بواسطة {ctx.author}.")
        await ctx.send(f"تم إرسال مناداة إلى {target.mention}.")
    except discord.Forbidden:
        await ctx.send(f"{target.mention} تعذر إرسال خاص له، تمت مناداته هنا.")


@bot.command(name="mute")
@commands.guild_only()
@is_high_staff_check()
async def extra_text_mute_command(ctx: commands.Context, member: discord.Member = None, duration: str = "10m", *, reason: str = "إسكات كتابي") -> None:
    target = resolve_target_member(ctx, member) if member else None
    if target is None:
        await ctx.send("الاستخدام الصحيح: `-mute @عضو [مدة] [سبب]`")
        return
    secs = parse_duration_seconds(duration) or 600
    until = discord.utils.utcnow() + datetime.timedelta(seconds=min(secs, 2419200))
    try:
        await target.timeout(until, reason=f"{reason} (بواسطة {ctx.author})")
        await ctx.send(f"تم إسكات {target.mention} كتابياً لمدة `{duration}`.")
    except discord.Forbidden:
        await ctx.send("ليس لدى البوت صلاحية Moderate Members أو ترتيب كافٍ.")


@bot.command(name="unmute")
@commands.guild_only()
@is_high_staff_check()
async def extra_text_unmute_command(ctx: commands.Context, member: discord.Member = None) -> None:
    target = resolve_target_member(ctx, member) if member else None
    if target is None:
        await ctx.send("الاستخدام الصحيح: `-unmute @عضو`")
        return
    try:
        await target.timeout(None, reason=f"فك إسكات بواسطة {ctx.author}")
        await ctx.send(f"تم فك الإسكات الكتابي عن {target.mention}.")
    except discord.Forbidden:
        await ctx.send("ليس لدى البوت صلاحية لفك الإسكات.")


@bot.command(name="vmute")
@commands.guild_only()
@is_high_staff_check()
async def extra_vmute_command(ctx: commands.Context, member: discord.Member = None, *, reason: str = "إسكات صوتي") -> None:
    target = resolve_target_member(ctx, member) if member else None
    if target is None or target.voice is None or target.voice.channel is None:
        await ctx.send("العضو غير متصل بقناة صوتية.")
        return
    try:
        await target.edit(mute=True, reason=reason)
        await ctx.send(f"تم إسكات {target.mention} صوتياً.")
    except discord.Forbidden:
        await ctx.send("ليس لدى البوت صلاحية Mute Members.")


@bot.command(name="vunmute")
@commands.guild_only()
@is_high_staff_check()
async def extra_vunmute_command(ctx: commands.Context, member: discord.Member = None) -> None:
    target = resolve_target_member(ctx, member) if member else None
    if target is None or target.voice is None or target.voice.channel is None:
        await ctx.send("العضو غير متصل بقناة صوتية.")
        return
    try:
        await target.edit(mute=False, reason=f"فك إسكات صوتي بواسطة {ctx.author}")
        await ctx.send(f"تم فك الإسكات الصوتي عن {target.mention}.")
    except discord.Forbidden:
        await ctx.send("ليس لدى البوت صلاحية Mute Members.")


@bot.command(name="timeout")
@commands.guild_only()
@is_high_staff_check()
async def extra_timeout_command(ctx: commands.Context, member: discord.Member = None, duration: str = "10m", *, reason: str = "تايم أوت") -> None:
    await extra_text_mute_command(ctx, member=member, duration=duration, reason=reason)


@bot.command(name="remove-warn")
@commands.guild_only()
@is_high_staff_check()
async def extra_remove_warn_indexed_command(ctx: commands.Context, member: discord.Member = None, warn_index: int = None) -> None:
    target = resolve_target_member(ctx, member) if member else None
    if target is None or warn_index is None or warn_index < 1:
        await ctx.send("الاستخدام الصحيح: `-remove-warn @عضو <رقم التحذير>`")
        return
    entry = get_member_warning_entry(ctx.guild.id, target.id)
    reasons = list(entry.get("reasons", []))
    if warn_index > len(reasons):
        await ctx.send(f"رقم التحذير غير موجود. التحذيرات المسجلة حالياً: {len(reasons)}.")
        return
    removed_reason = reasons.pop(warn_index - 1)
    entry["reasons"] = reasons
    entry["count"] = max(0, int(entry.get("count", 0)) - 1)
    save_warnings_data(warnings_records)
    await ctx.send(f"تم حذف التحذير رقم `{warn_index}` ({removed_reason}) من {target.mention}. المتبقي: **{entry['count']}**.")


@bot.command(name="lock")
@commands.guild_only()
@is_high_staff_check()
async def extra_lock_command(ctx: commands.Context) -> None:
    if not isinstance(ctx.channel, discord.TextChannel):
        return
    try:
        await ctx.channel.set_permissions(ctx.guild.default_role, send_messages=False, reason=f"قفل القناة بواسطة {ctx.author}")
        await ctx.send("تم قفل القناة الحالية.")
    except discord.Forbidden:
        await ctx.send("ليس لدى البوت صلاحية Manage Channels.")


@bot.command(name="unlock")
@commands.guild_only()
@is_high_staff_check()
async def extra_unlock_command(ctx: commands.Context) -> None:
    if not isinstance(ctx.channel, discord.TextChannel):
        return
    try:
        await ctx.channel.set_permissions(ctx.guild.default_role, send_messages=None, reason=f"فتح القناة بواسطة {ctx.author}")
        await ctx.send("تم فتح القناة الحالية.")
    except discord.Forbidden:
        await ctx.send("ليس لدى البوت صلاحية Manage Channels.")


@bot.command(name="hide")
@commands.guild_only()
@is_high_staff_check()
async def extra_hide_command(ctx: commands.Context) -> None:
    if not isinstance(ctx.channel, discord.TextChannel):
        return
    try:
        await ctx.channel.set_permissions(ctx.guild.default_role, view_channel=False, reason=f"إخفاء القناة بواسطة {ctx.author}")
        await ctx.send("تم إخفاء القناة الحالية.")
    except discord.Forbidden:
        await ctx.send("ليس لدى البوت صلاحية Manage Channels.")


@bot.command(name="show")
@commands.guild_only()
@is_high_staff_check()
async def extra_show_command(ctx: commands.Context) -> None:
    if not isinstance(ctx.channel, discord.TextChannel):
        return
    try:
        await ctx.channel.set_permissions(ctx.guild.default_role, view_channel=None, reason=f"إظهار القناة بواسطة {ctx.author}")
        await ctx.send("تم إظهار القناة الحالية.")
    except discord.Forbidden:
        await ctx.send("ليس لدى البوت صلاحية Manage Channels.")


@bot.command(name="slowmode")
@commands.guild_only()
@is_high_staff_check()
async def extra_slowmode_command(ctx: commands.Context, seconds: int = 0) -> None:
    if not isinstance(ctx.channel, discord.TextChannel):
        return
    delay = max(0, min(21600, int(seconds)))
    try:
        await ctx.channel.edit(slowmode_delay=delay, reason=f"تعديل slowmode بواسطة {ctx.author}")
        await ctx.send(f"تم ضبط وضع الإبطاء على **{delay}** ثانية.")
    except discord.Forbidden:
        await ctx.send("ليس لدى البوت صلاحية Manage Channels.")


@bot.command(name="disapplay")
@commands.guild_only()
@is_high_staff_check()
async def extra_disapplay_command(ctx: commands.Context) -> None:
    RESTRICTED_CHAT_GUILDS.add(ctx.guild.id)
    await ctx.send("تم تعطيل المنشن والصور والروابط للأعضاء العاديين في الشات.")


@bot.command(name="applay")
@commands.guild_only()
@is_high_staff_check()
async def extra_applay_command(ctx: commands.Context) -> None:
    RESTRICTED_CHAT_GUILDS.discard(ctx.guild.id)
    await ctx.send("تم تفعيل المنشن والصور والروابط للأعضاء العاديين في الشات.")


@bot.command(name="say")
@commands.guild_only()
@is_high_staff_check()
async def extra_say_command(ctx: commands.Context, *, text: str = None) -> None:
    if not text or not text.strip():
        return
    try:
        await ctx.message.delete()
    except discord.HTTPException:
        pass
    await ctx.send(text.strip())


@bot.command(name="line")
@commands.guild_only()
@is_high_staff_check()
async def extra_line_command(ctx: commands.Context) -> None:
    try:
        await ctx.message.delete()
    except discord.HTTPException:
        pass
    await ctx.send("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")


@bot.command(name="move")
@commands.guild_only()
@is_high_staff_check()
async def extra_move_command(ctx: commands.Context, member: discord.Member = None, channel_arg: str = None) -> None:
    target = resolve_target_member(ctx, member) if member else None
    vc = _extract_voice_channel_from_text(ctx, channel_arg or "") or (ctx.author.voice.channel if ctx.author.voice else None)
    if target is None or not isinstance(vc, discord.VoiceChannel):
        await ctx.send("الاستخدام الصحيح: `-move @عضو <قناة صوتية>`")
        return
    try:
        await target.move_to(vc, reason=f"نقل بواسطة {ctx.author}")
        await ctx.send(f"تم نقل {target.mention} إلى {vc.mention}.")
    except discord.Forbidden:
        await ctx.send("ليس لدى البوت صلاحية Move Members.")


@bot.command(name="moveme")
@commands.guild_only()
@is_high_staff_check()
async def extra_moveme_command(ctx: commands.Context, member: discord.Member = None) -> None:
    target = resolve_target_member(ctx, member) if member else None
    if target is None or target.voice is None or target.voice.channel is None:
        await ctx.send("العضو غير متصل بقناة صوتية.")
        return
    try:
        await ctx.author.move_to(target.voice.channel, reason=f"moveme بواسطة {ctx.author}")
        await ctx.send(f"تم نقلك إلى قناة {target.voice.channel.mention}.")
    except discord.Forbidden:
        await ctx.send("ليس لدى البوت صلاحية Move Members.")


@bot.command(name="voiceroom")
@commands.guild_only()
@is_high_staff_check()
async def extra_voiceroom_command(ctx: commands.Context) -> None:
    lines = []
    for vc in ctx.guild.voice_channels:
        names = ", ".join(m.display_name for m in vc.members if not m.bot) or "فارغة"
        lines.append(f"**{vc.name}** ({len(vc.members)}): {names}")
    await ctx.send(embed=discord.Embed(title="حالة الغرف الصوتية", description="\n".join(lines) or "لا توجد غرف صوتية", color=discord.Color.teal()))


@bot.command(name="unban")
@commands.guild_only()
@is_high_staff_check()
async def extra_unban_command(ctx: commands.Context, user_id_or_name: str = None) -> None:
    if not user_id_or_name:
        await ctx.send("الاستخدام الصحيح: `-unban <User_ID>`")
        return
    cleaned = user_id_or_name.strip().strip("<@!>").strip()
    try:
        bans = [entry async for entry in ctx.guild.bans()]
        for entry in bans:
            if str(entry.user.id) == cleaned or entry.user.name.lower() == cleaned.lower():
                await ctx.guild.unban(entry.user, reason=f"فك حظر بواسطة {ctx.author}")
                await ctx.send(f"تم فك الحظر عن **{entry.user}** (`{entry.user.id}`).")
                return
        await ctx.send("لم يتم العثور على هذا المستخدم في قائمة المحظورين.")
    except discord.Forbidden:
        await ctx.send("ليس لدى البوت صلاحية Ban Members.")


@bot.command(name="unban-all")
@commands.guild_only()
@is_high_staff_check()
async def extra_unban_all_command(ctx: commands.Context) -> None:
    try:
        bans = [entry async for entry in ctx.guild.bans()]
        unbanned = 0
        for entry in bans:
            await ctx.guild.unban(entry.user, reason=f"unban-all بواسطة {ctx.author}")
            unbanned += 1
            await asyncio.sleep(0.5)
        await ctx.send(f"تم فك الحظر عن **{unbanned}** مستخدم.")
    except discord.Forbidden:
        await ctx.send("ليس لدى البوت صلاحية Ban Members.")


@bot.command(name="allbans")
@commands.guild_only()
@is_high_staff_check()
async def extra_allbans_command(ctx: commands.Context) -> None:
    try:
        bans = [entry async for entry in ctx.guild.bans()]
        if not bans:
            await ctx.send("لا توجد حسابات محظورة حالياً.")
            return
        lines = [f"`{idx+1}` — {b.user} (`{b.user.id}`)" for idx, b in enumerate(bans[:25])]
        await ctx.send(embed=discord.Embed(title=f"قائمة المحظورين ({len(bans)})", description="\n".join(lines), color=discord.Color.red()))
    except discord.Forbidden:
        await ctx.send("ليس لدى البوت صلاحية Ban Members.")


@bot.command(name="unprison")
@commands.guild_only()
@is_management_or_high_staff_check()
async def extra_unprison_command(ctx: commands.Context, member=None) -> None:
    await unjail_command(ctx, member=member)


@bot.event
async def on_command_error(ctx: commands.Context, error: commands.CommandError) -> None:
    if isinstance(error, commands.CheckFailure):
        return
    if isinstance(error, commands.MemberNotFound):
        await ctx.send("لم يتم العثور على العضو المحدد. يرجى منشن العضو بشكل صحيح.")
        return
    if isinstance(error, commands.BadArgument):
        await ctx.send("أحد المدخلات غير صحيح. يرجى مراجعة صيغة الأمر.")
        return
    if isinstance(error, commands.CommandNotFound):
        return
    print(f"Command error in {ctx.command}: {error}")


token = os.getenv(TOKEN_ENV_VAR)
if not token:
    raise RuntimeError(f"Missing {TOKEN_ENV_VAR} in environment variables.")
bot.run(token)
