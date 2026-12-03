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
    lbl_font = load_font(20, bold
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


async def get_or_create_warnings_channel(guild: discord.Guild):
    channel = discord.utils.get(guild.text_channels, name=WARNINGS_CHANNEL_NAME)
    if channel is not None:
        return channel
    try:
        return await guild.create_text_channel(
            name=WARNINGS_CHANNEL_NAME,
            reason="إنشاء قناة تحذيرات لتسجيل وإشعار التحذيرات",
        )
    except discord.Forbidden:
        return None


async def get_or_create_named_text_channel(guild: discord.Guild, channel_name: str, private_for_staff: bool = True):
    ch = discord.utils.get(guild.text_channels, name=channel_name)
    if ch is not None:
        return ch
    try:
        overwrites = None
        if private_for_staff:
            overwrites = {
                guild.default_role: discord.PermissionOverwrite(view_channel=False),
                guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
            }
            for r in guild.roles:
                if r.name.strip().lower() in {ALLOWED_ROLE_NAME, MANAGEMENT_ROLE_NAME}:
                    overwrites[r] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)
        return await guild.create_text_channel(name=channel_name, overwrites=overwrites, reason=f"إنشاء قناة {channel_name}")
    except discord.Forbidden:
        return None


def get_member_warning_entry(guild_id: int, member_id: int) -> dict:
    key = f"{guild_id}:{member_id}"
    entry = warnings_records.get(key)
    if not isinstance(entry, dict):
        entry = {"count": 0, "reasons": []}
        warnings_records[key] = entry
    entry.setdefault("count", 0)
    entry.setdefault("reasons", [])
    return entry


def get_active_chat_candidates(channel: discord.TextChannel, exclude_ids: set, needed: int = 3) -> list:
    now = discord.utils.utcnow()
    seen_ids = []

    for uid, _, ts, _ in reversed(recent_channel_activity[channel.id]):
        if uid in exclude_ids or uid in seen_ids:
            continue
        if (now - ts).total_seconds() <= 14400:
            member = channel.guild.get_member(uid)
            if member is not None and not member.bot:
                seen_ids.append(uid)
                if len(seen_ids) >= needed:
                    break

    if len(seen_ids) < needed:
        for uid, _, _, _ in reversed(recent_channel_activity[channel.id]):
            if uid in exclude_ids or uid in seen_ids:
                continue
            member = channel.guild.get_member(uid)
            if member is not None and not member.bot:
                seen_ids.append(uid)
                if len(seen_ids) >= needed:
                    break

    if len(seen_ids) < needed:
        pool = [m for m in channel.guild.members if not m.bot and m.id not in exclude_ids and m.id not in seen_ids]
        random.shuffle(pool)
        for m in pool:
            seen_ids.append(m.id)
            if len(seen_ids) >= needed:
                break

    result = []
    for uid in seen_ids[:needed]:
        m = channel.guild.get_member(uid)
        if m is not None:
            result.append(m)
    return result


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


def _resolve_member_by_query(guild: discord.Guild, query: str):
    q = (query or "").strip()
    if not q:
        return None
    cleaned = q.strip("<@!>").strip()
    if cleaned.isdigit():
        m = guild.get_member(int(cleaned))
        if m is not None:
            return m
    lower_q = q.lower()
    for m in guild.members:
        if m.name.lower() == lower_q or m.display_name.lower() == lower_q:
            return m
    for m in guild.members:
        if lower_q in m.name.lower() or lower_q in m.display_name.lower():
            return m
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
        from zoneinfo import ZoneInfo
        local_dt = dt.astimezone(ZoneInfo("Africa/Khartoum"))
    except Exception:
        local_dt = dt + datetime.timedelta(hours=2)
    return local_dt.strftime("%I:%M %p")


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
    has_streak = chat_msgs_gained >= 3 and voice_gained >= 60

    voice_done = voice_gained >= 3600
    chat_done = chat_msgs_gained >= 5 and chat_span_secs >= 600
    streak_done = has_streak

    if not (voice_done and chat_done and streak_done):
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

    log_ch = await get_or_create_named_text_channel(guild, ADMIN_DUTY_LOG_CHANNEL_NAME, private_for_staff=True)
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
        log_embed.add_field(name="الحالة", value="مكتمل (فويس ساعة + شات 10 دقائق + ستريك)", inline=False)
        try:
            await log_ch.send(embed=log_embed)
        except discord.Forbidden:
            pass


def get_current_thursday_info() -> tuple:
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    try:
        from zoneinfo import ZoneInfo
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
    for (guild_id, member_id), duty in list(active_admin_duties.items()):
        if duty.get("completed"):
            continue
        guild = bot.get_guild(guild_id)
        if guild is not None:
            await _check_and_complete_admin_duty(guild, member_id)


@admin_duty_monitor_task.before_loop
async def before_admin_duty_monitor() -> None:
    await bot.wait_until_ready()


@bot.event
async def on_ready() -> None:
    global jailed_saved_roles, warnings_records, welcome_settings, extra_points_store
    jailed_saved_roles = load_jailed_roles()
    warnings_records = load_warnings_data()
    welcome_settings = load_welcome_config()
    extra_points_store = load_extra_points()

    bot.add_view(ZajelPanelView())
    bot.add_view(AdminControlPanelView())

    for g in bot.guilds:
        await _cache_guild_invites(g)

    print(f"Logged in as {bot.user} (ID: {bot.user.id})")
    if not disappearance_radar_task.is_running():
        disappearance_radar_task.start()
    if not admin_duty_monitor_task.is_running():
        admin_duty_monitor_task.start()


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
        INVITE_CACHE[guild.id] = {inv.code: inv.uses for inv in new_invites}
    except Exception:
        pass

    try:
        await _send_welcome_for_member(guild, member)
    except Exception as exc:
        print(f"Welcome send error: {exc}")


@bot.event
async def on_message(message: discord.Message) -> None:
    if message.author.bot:
        return

    if message.guild is not None:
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
        last_seen_times[(gid, uid)] = now
        radar_alerted_members.discard((gid, uid))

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

    if after.channel is not None:
        voice_join_times[key] = (now, is_now_deaf)
        last_seen_times[key] = now
        radar_alerted_members.discard(key)
    else:
        voice_join_times.pop(key, None)
        last_seen_times[key] = now
