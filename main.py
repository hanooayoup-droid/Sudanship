import asyncio
import datetime
import io
import math
import os
import random
from collections import defaultdict, deque
from typing import Deque, Dict, List, Optional, Tuple

import discord
from discord.ext import commands, tasks
from dotenv import load_dotenv
from PIL import Image, ImageDraw, ImageFont

load_dotenv()

# Token is provided at runtime via Railway environment variable: TOKEN
TOKEN_ENV_VAR = "TOKEN"
ALLOWED_ROLE_NAME = "high staff"
JAIL_CHANNEL_NAME = "jail-chat"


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


async def generate_sudanship_rank_card(
    member: discord.Member,
    chat_level: int,
    chat_xp: int,
    chat_next_xp: int,
    chat_pct: int,
    voice_level: int,
    voice_xp: int,
    voice_next_xp: int,
    voice_pct: int,
    voice_hours_label: str,
) -> discord.File:
    width, height = 1080, 500
    img = Image.new("RGB", (width, height), (10, 12, 16))
    draw = ImageDraw.Draw(img)

    # Sudan-themed green & red waves over black background
    for band in range(20):
        base_y = 25 + band * 24
        green_pts = []
        red_pts = []
        for x in range(0, width + 25, 25):
            yg = base_y + int(15 * math.sin((x + band * 32) * 0.013))
            yr = base_y + 9 + int(13 * math.cos((x + band * 24) * 0.016))
            green_pts.append((x, yg))
            red_pts.append((x, yr))
        draw.line(green_pts, fill=(22, 155, 70), width=2)
        draw.line(red_pts, fill=(185, 28, 28), width=2)

    # Angled modern card container
    outer_poly = [(55, 42), (1035, 28), (1015, 462), (35, 476)]
    inner_poly = [(70, 56), (1018, 43), (1000, 447), (52, 460)]
    draw.polygon(outer_poly, fill=(24, 28, 36), outline=(34, 197, 94))
    draw.polygon(inner_poly, fill=(14, 17, 23), outline=(239, 68, 68))

    # Right side vertical stat badges inspired by modern profile cards
    badges = [
        ("LEVEL", f"{max(chat_level, voice_level)}"),
        ("VOICE", voice_hours_label),
        ("CHAT XP", f"{chat_xp}"),
        ("VOICE XP", f"{voice_xp}"),
    ]
    bx0, by0 = 765, 82
    for idx, (b_label, b_val) in enumerate(badges):
        y_top = by0 + idx * 88
        draw.rounded_rectangle([bx0, y_top, bx0 + 205, y_top + 72], radius=10, fill=(22, 26, 34), outline=(34, 197, 94) if idx % 2 == 0 else (239, 68, 68), width=2)
        draw.text((bx0 + 14, y_top + 8), b_label, fill=(180, 190, 205), font=load_font(15, bold=True))
        draw.text((bx0 + 14, y_top + 32), b_val[:16], fill=(255, 255, 255), font=load_font(22, bold=True))

    # Circular avatar
    av_size = 154
    av_x, av_y = 95, 88
    draw.ellipse([av_x - 6, av_y - 6, av_x + av_size + 6, av_y + av_size + 6], outline=(34, 197, 94), width=4)
    draw.ellipse([av_x - 11, av_y - 11, av_x + av_size + 11, av_y + av_size + 11], outline=(239, 68, 68), width=2)

    avatar_img: Optional[Image.Image] = None
    try:
        avatar_bytes = await member.display_avatar.replace(size=256, format="png").read()
        avatar_img = Image.open(io.BytesIO(avatar_bytes)).convert("RGB").resize((av_size, av_size))
    except Exception:
        avatar_img = None

    if avatar_img is not None:
        mask = Image.new("L", (av_size, av_size), 0)
        ImageDraw.Draw(mask).ellipse([0, 0, av_size, av_size], fill=255)
        img.paste(avatar_img, (av_x, av_y), mask)
    else:
        draw.ellipse([av_x, av_y, av_x + av_size, av_y + av_size], fill=(32, 38, 48))

    # Member name pill
    name_text = member.display_name[:22]
    draw.rounded_rectangle([85, 260, 345, 304], radius=12, fill=(24, 28, 36), outline=(255, 255, 255), width=2)
    draw.text((100, 268), name_text, fill=(255, 255, 255), font=load_font(21, bold=True))

    # Voice level bar (red/green theme)
    vx0, vy0, vx1, vy1 = 385, 118, 725, 152
    draw.text((385, 82), f"VOICE LVL {voice_level}", fill=(255, 255, 255), font=load_font(26, bold=True))
    draw.text((625, 90), f"xp: {voice_xp}/{voice_next_xp}", fill=(239, 68, 68), font=load_font(18, bold=True))
    draw.rounded_rectangle([vx0, vy0, vx1, vy1], radius=16, fill=(26, 30, 38), outline=(255, 255, 255), width=2)
    v_fill = max(14, int(((vx1 - vx0 - 6) * max(0, min(100, voice_pct))) / 100))
    draw.rounded_rectangle([vx0 + 3, vy0 + 3, vx0 + 3 + v_fill, vy1 - 3], radius=13, fill=(239, 68, 68))

    # Chat level bar
    cx0, cy0, cx1, cy1 = 385, 245, 725, 279
    draw.text((385, 209), f"CHAT LVL {chat_level}", fill=(255, 255, 255), font=load_font(26, bold=True))
    draw.text((625, 217), f"xp: {chat_xp}/{chat_next_xp}", fill=(34, 197, 94), font=load_font(18, bold=True))
    draw.rounded_rectangle([cx0, cy0, cx1, cy1], radius=16, fill=(26, 30, 38), outline=(255, 255, 255), width=2)
    c_fill = max(14, int(((cx1 - cx0 - 6) * max(0, min(100, chat_pct))) / 100))
    draw.rounded_rectangle([cx0 + 3, cy0 + 3, cx0 + 3 + c_fill, cy1 - 3], radius=13, fill=(34, 197, 94))

    # Footer smart server status line
    draw.text((95, 365), "SUDANSHIP SMART RANK & SERVER RADAR", fill=(34, 197, 94), font=load_font(20, bold=True))
    draw.text((95, 398), f"@{member.name[:24]}  |  ID: {member.id}", fill=(175, 185, 200), font=load_font(17, bold=False))

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return discord.File(buf, filename=f"rank_{member.id}.png")


async def build_banner_file_if_present(guild: discord.Guild) -> Optional[discord.File]:
    if guild.banner is None:
        return None
    try:
        banner_bytes = await guild.banner.replace(size=1024, format="png").read()
        return discord.File(io.BytesIO(banner_bytes), filename="server_banner.png")
    except Exception:
        return None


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
        self.votes: Dict[int, str] = {}
        self.finished = False
        self.message: Optional[discord.Message] = None

    def _allowed_voters(self) -> set[int]:
        return {self.judge.id, self.lawyer.id, self.admin_id}

    async def _finalize_verdict(self, interaction: discord.Interaction) -> None:
        if self.finished:
            return
        self.finished = True

        for item in self.children:
            if isinstance(item, discord.ui.Button):
                item.disabled = True

        guilty_votes = sum(1 for v in self.votes.values() if v == "guilty")
        innocent_votes = sum(1 for v in self.votes.values() if v == "innocent")

        if guilty_votes > innocent_votes:
            verdict_label = "مذنب"
            verdict_color = discord.Color.red()
        elif innocent_votes > guilty_votes:
            verdict_label = "برئ"
            verdict_color = discord.Color.green()
        else:
            verdict_label = "برئ (تعادل الأصوات - الشك يفسر لصالح المتهم)"
            verdict_color = discord.Color.gold()

        summary_embed = discord.Embed(
            title=f"ملخص وحكم جلسة المحكمة رقم #{self.case_id:04d}",
            description=f"تم إصدار الحكم النهائي في القضية المرفوعة ضد {self.defendant.mention}.",
            color=verdict_color,
            timestamp=discord.utils.utcnow(),
        )
        summary_embed.add_field(name="المتهم", value=self.defendant.mention, inline=True)
        summary_embed.add_field(name="المدعي", value=self.accuser.mention, inline=True)
        summary_embed.add_field(name="القاضي / الحاكم", value=self.judge.mention, inline=True)
        summary_embed.add_field(name="المحامي المدافع", value=self.lawyer.mention, inline=True)
        summary_embed.add_field(name="سبب المحاكمة", value=self.charge_reason, inline=False)
        summary_embed.add_field(
            name="نتيجة التصويت",
            value=f"مذنب: {guilty_votes} | برئ: {innocent_votes}",
            inline=True,
        )
        summary_embed.add_field(name="الحكم الصادر", value=verdict_label, inline=True)

        self.case_archive[self.case_id] = {
            "case_id": self.case_id,
            "guild_id": self.guild_id,
            "channel_id": self.channel_id,
            "defendant": str(self.defendant),
            "accuser": str(self.accuser),
            "judge": str(self.judge),
            "lawyer": str(self.lawyer),
            "reason": self.charge_reason,
            "guilty_votes": guilty_votes,
            "innocent_votes": innocent_votes,
            "verdict": verdict_label,
            "timestamp": discord.utils.utcnow().isoformat(),
        }

        try:
            await interaction.response.edit_message(
                content=f"تم إغلاق الجلسة رقم #{self.case_id:04d} وإصدار الحكم وتسجيل الملخص.",
                embed=summary_embed,
                attachments=[],
                view=self,
            )
        except discord.HTTPException:
            if self.message is not None:
                await self.message.edit(
                    content=f"تم إغلاق الجلسة رقم #{self.case_id:04d} وإصدار الحكم وتسجيل الملخص.",
                    embed=summary_embed,
                    view=self,
                )
        self.stop()

    @discord.ui.button(label="مذنب", style=discord.ButtonStyle.danger)
    async def guilty_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if self.finished:
            await interaction.response.send_message("انتهت هذه الجلسة وتم إصدار الحكم.", ephemeral=True)
            return
        if interaction.user.id not in self._allowed_voters():
            await interaction.response.send_message(
                "التصويت متاح للقاضي والمحامي أو الإدارة المسؤولة عن الجلسة فقط.",
                ephemeral=True,
            )
            return

        self.votes[interaction.user.id] = "guilty"
        await interaction.response.send_message("تم تسجيل صوتك: مذنب.", ephemeral=True)

        if len(self.votes) >= 2:
            await self._finalize_verdict(interaction)

    @discord.ui.button(label="برئ", style=discord.ButtonStyle.success)
    async def innocent_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if self.finished:
            await interaction.response.send_message("انتهت هذه الجلسة وتم إصدار الحكم.", ephemeral=True)
            return
        if interaction.user.id not in self._allowed_voters():
            await interaction.response.send_message(
                "التصويت متاح للقاضي والمحامي أو الإدارة المسؤولة عن الجلسة فقط.",
                ephemeral=True,
            )
            return

        self.votes[interaction.user.id] = "innocent"
        await interaction.response.send_message("تم تسجيل صوتك: برئ.", ephemeral=True)

        if len(self.votes) >= 2:
            await self._finalize_verdict(interaction)

    async def on_timeout(self) -> None:
        if self.finished:
            return
        self.finished = True
        for item in self.children:
            if isinstance(item, discord.ui.Button):
                item.disabled = True
        if self.message is not None:
            try:
                await self.message.edit(
                    content="انتهى وقت التصويت على الجلسة دون اكتمال الأصوات.",
                    view=self,
                )
            except discord.HTTPException:
                pass


class BroadcastConfirmationView(discord.ui.View):
    """واجهة أزرار التأكيد والإلغاء لمدة 120 ثانية لصاحب الأمر فقط."""

    def __init__(self, author_id: int, announcement_text: str, timeout: float = 120.0):
        super().__init__(timeout=timeout)
        self.author_id = author_id
        self.announcement_text = announcement_text
        self.message: Optional[discord.Message] = None
        self.resolved = False

    def build_plain_dm_text(self) -> str:
        return self.announcement_text

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if not has_high_staff_role(interaction.user):
            await interaction.response.send_message(
                "هذا الأمر مخصص لرول high staff فقط.",
                ephemeral=True,
            )
            return False
        if interaction.user.id != self.author_id:
            await interaction.response.send_message(
                "هذه الأزرار مخصصة لصاحب الأمر فقط.",
                ephemeral=True,
            )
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
    async def confirm_button(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        if self.resolved:
            await interaction.response.send_message("تم التعامل مع هذا الطلب مسبقاً.", ephemeral=True)
            return

        self.resolved = True
        await self._disable_all_items()

        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message(
                "يجب استخدام هذا الأمر داخل سيرفر.",
                ephemeral=True,
            )
            self.stop()
            return

        await interaction.response.edit_message(
            content="جاري إرسال النسخة الخاصة لك والبدء بإرسال الإعلان للأعضاء...",
            view=self,
        )

        plain_dm_message = self.build_plain_dm_text()

        author_dm_status = "تم الإرسال بنجاح"
        try:
            author_banner = await build_banner_file_if_present(guild)
            if author_banner is not None:
                await interaction.user.send(content=plain_dm_message, file=author_banner)
            else:
                await interaction.user.send(content=plain_dm_message)
        except discord.Forbidden:
            author_dm_status = "تعذر الإرسال (الرسائل الخاصة مغلقة)"
        except discord.HTTPException as exc:
            author_dm_status = f"تعذر الإرسال ({exc})"

        if not guild.chunked:
            try:
                await guild.chunk(cache=True)
            except discord.HTTPException:
                pass

        targets = [
            member
            for member in guild.members
            if not member.bot and member.id != self.author_id
        ]

        success_count = 0
        failed_count = 0

        for index, member in enumerate(targets):
            try:
                member_banner = await build_banner_file_if_present(guild)
                if member_banner is not None:
                    await member.send(content=plain_dm_message, file=member_banner)
                else:
                    await member.send(content=plain_dm_message)
                success_count += 1
            except (discord.Forbidden, discord.HTTPException):
                failed_count += 1

            if index < len(targets) - 1:
                await asyncio.sleep(1.2)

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
                await self.message.edit(
                    content="اكتملت عملية الإرسال.",
                    embed=report_embed,
                    view=self,
                )
            except discord.HTTPException:
                pass
        else:
            await interaction.followup.send(embed=report_embed)

        self.stop()

    @discord.ui.button(label="إلغاء", style=discord.ButtonStyle.danger)
    async def cancel_button(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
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

        await interaction.response.edit_message(
            content=None,
            embed=cancel_embed,
            view=self,
        )
        self.stop()

    async def on_timeout(self) -> None:
        if self.resolved:
            return

        self.resolved = True
        for item in self.children:
            if isinstance(item, discord.ui.Button):
                item.disabled = True

        if self.message is not None:
            timeout_embed = discord.Embed(
                title="انتهت مهلة التأكيد",
                description="انتهت مدة 120 ثانية دون تأكيد، وتم إلغاء الإعلان تلقائياً.",
                color=discord.Color.light_grey(),
                timestamp=discord.utils.utcnow(),
            )
            try:
                await self.message.edit(
                    content=None,
                    embed=timeout_embed,
                    view=self,
                )
            except discord.HTTPException:
                pass


intents = discord.Intents.default()
intents.members = True
intents.message_content = True
intents.voice_states = True

bot = commands.Bot(
    command_prefix="-",
    intents=intents,
    help_command=None,
)

recent_channel_activity: Dict[int, Deque[Tuple[int, str, datetime.datetime, str]]] = defaultdict(
    lambda: deque(maxlen=50)
)

chat_msg_counts: Dict[Tuple[int, int], int] = defaultdict(int)
voice_seconds_total: Dict[Tuple[int, int], int] = defaultdict(int)
voice_join_times: Dict[Tuple[int, int], datetime.datetime] = {}
last_seen_times: Dict[Tuple[int, int], datetime.datetime] = {}
last_message_records: Dict[Tuple[int, int], Tuple[str, datetime.datetime, int]] = {}
radar_alerted_members: set[Tuple[int, int]] = set()

court_case_counter = 0
court_records: Dict[int, dict] = {}


def is_high_staff_check():
    async def predicate(ctx: commands.Context) -> bool:
        if not has_high_staff_role(ctx.author):
            await ctx.send("هذا الأمر مخصص لرول high staff فقط.")
            return False
        return True

    return commands.check(predicate)


def get_active_chat_candidates(
    channel: discord.TextChannel,
    exclude_ids: set[int],
    needed: int = 3,
) -> List[discord.Member]:
    now = discord.utils.utcnow()
    seen_ids: List[int] = []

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
        pool = [
            m
            for m in channel.guild.members
            if not m.bot and m.id not in exclude_ids and m.id not in seen_ids
        ]
        random.shuffle(pool)
        for m in pool:
            seen_ids.append(m.id)
            if len(seen_ids) >= needed:
                break

    result: List[discord.Member] = []
    for uid in seen_ids[:needed]:
        m = channel.guild.get_member(uid)
        if m is not None:
            result.append(m)
    return result


def compute_level_and_xp(guild_id: int, member_id: int) -> Tuple[int, int, int, int, int, int, int, int, str]:
    msgs = chat_msg_counts.get((guild_id, member_id), 0)
    v_secs = voice_seconds_total.get((guild_id, member_id), 0)

    active_key = (guild_id, member_id)
    if active_key in voice_join_times:
        v_secs += max(0, int((discord.utils.utcnow() - voice_join_times[active_key]).total_seconds()))

    chat_xp_total = msgs * 25
    chat_level = max(1, (chat_xp_total // 250) + 1)
    chat_xp_in_lvl = chat_xp_total % 250
    chat_next_xp = 250
    chat_pct = max(4, min(100, int((chat_xp_in_lvl / chat_next_xp) * 100)))

    # 1 hour of voice = 60 XP; level up every 300 XP (5 hours per level)
    voice_xp_total = (v_secs // 60)
    voice_level = max(1, (voice_xp_total // 300) + 1)
    voice_xp_in_lvl = voice_xp_total % 300
    voice_next_xp = 300
    voice_pct = max(4, min(100, int((voice_xp_in_lvl / voice_next_xp) * 100)))

    hours_float = v_secs / 3600.0
    if hours_float >= 1.0:
        voice_hours_label = f"{int(hours_float)}h"
    else:
        voice_hours_label = f"{v_secs // 60}m"

    return (
        chat_level,
        chat_xp_in_lvl,
        chat_next_xp,
        chat_pct,
        voice_level,
        voice_xp_in_lvl,
        voice_next_xp,
        voice_pct,
        voice_hours_label,
    )


def get_current_thursday_info() -> Tuple[bool, str]:
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    try:
        from zoneinfo import ZoneInfo

        now_local = now_utc.astimezone(ZoneInfo("Africa/Khartoum"))
    except Exception:
        now_local = now_utc + datetime.timedelta(hours=2)

    is_thursday = now_local.weekday() == 3
    date_key = now_local.strftime("%Y-%m-%d")
    return is_thursday, date_key


@tasks.loop(minutes=30)
async def disappearance_radar_task() -> None:
    is_thursday, date_key = get_current_thursday_info()
    if not is_thursday:
        return

    now = discord.utils.utcnow()
    for guild in bot.guilds:
        target_channel: Optional[discord.TextChannel] = guild.system_channel
        if target_channel is None:
            for ch in guild.text_channels:
                if ch.permissions_for(guild.me).send_messages:
                    target_channel = ch
                    break
        if target_channel is None:
            continue

        candidates: List[Tuple[int, discord.Member, str]] = []
        for (gid, uid), msg_count in chat_msg_counts.items():
            if gid != guild.id or msg_count < 4:
                continue
            alert_key = (gid, uid)
            if alert_key in radar_alerted_members:
                continue
            last_seen = last_seen_times.get((gid, uid))
            last_msg_info = last_message_records.get((gid, uid))
            if last_seen is None or last_msg_info is None:
                continue
            absent_hours = (now - last_seen).total_seconds() / 3600.0
            if absent_hours >= 24.0:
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

        sudanese_message = (
            f"رادار الخميس شغال يا {missing_member.mention}\n"
            f'اخر رسالة كتبتها في الشات كانت: "{snippet}"\n'
            f"وينك اختفيت يا زول؟ الشات مشتاق لتفاعلك وحضورك ({date_key})."
        )
        try:
            await target_channel.send(sudanese_message)
        except discord.HTTPException:
            pass


@disappearance_radar_task.before_loop
async def before_radar_task() -> None:
    await bot.wait_until_ready()


@bot.event
async def on_ready() -> None:
    print(f"Logged in as {bot.user} (ID: {bot.user.id})")
    print(f"Connected to {len(bot.guilds)} guild(s).")
    if not disappearance_radar_task.is_running():
        disappearance_radar_task.start()


@bot.event
async def on_message(message: discord.Message) -> None:
    if message.author.bot:
        return

    if message.guild is not None:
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


@bot.event
async def on_voice_state_update(
    member: discord.Member,
    before: discord.VoiceState,
    after: discord.VoiceState,
) -> None:
    if member.bot:
        return

    gid = member.guild.id
    uid = member.id
    key = (gid, uid)
    now = discord.utils.utcnow()

    if before.channel is None and after.channel is not None:
        voice_join_times[key] = now
        last_seen_times[key] = now
        radar_alerted_members.discard(key)
    elif before.channel is not None and after.channel is None:
        joined_at = voice_join_times.pop(key, None)
        if joined_at is not None:
            elapsed = max(0, int((now - joined_at).total_seconds()))
            voice_seconds_total[key] += elapsed
        last_seen_times[key] = now
    elif before.channel is not None and after.channel is not None:
        joined_at = voice_join_times.get(key)
        if joined_at is not None:
            elapsed = max(0, int((now - joined_at).total_seconds()))
            voice_seconds_total[key] += elapsed
            voice_join_times[key] = now
        last_seen_times[key] = now


@bot.event
async def on_command_error(ctx: commands.Context, error: commands.CommandError) -> None:
    if isinstance(error, commands.CheckFailure):
        return
    elif isinstance(error, commands.MissingPermissions):
        await ctx.send("هذا الأمر متاح لرول high staff فقط.")
    elif isinstance(error, commands.NoPrivateMessage):
        await ctx.send("لا يمكن استخدام هذا الأمر في الرسائل الخاصة.")
    elif isinstance(error, commands.MissingRequiredArgument):
        await ctx.send("يرجى إدخال الوسائط المطلوبة للأمر بشكل صحيح.")
    elif isinstance(error, commands.BadArgument):
        await ctx.send("تأكد من كتابة المنشن أو الرقم بشكل صحيح.")
    elif isinstance(error, commands.CommandNotFound):
        return
    elif isinstance(error, commands.MemberNotFound):
        await ctx.send("لم يتم العثور على العضو الممنشن. تأكد من منشن عضو صحيح داخل السيرفر.")
    else:
        original = getattr(error, "original", error)
        print(f"Unhandled command error in '{ctx.command}': {original}")
        await ctx.send(f"حدث خطأ أثناء تنفيذ الأمر: {type(original).__name__}: {original}")


@bot.command(name="فحص")
@commands.guild_only()
@is_high_staff_check()
async def check_command(ctx: commands.Context) -> None:
    """فحص حالة البوت وتأخر الاستجابة ومعلومات السيرفر."""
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
        embed.add_field(
            name="البشر / البوتات",
            value=f"{human_count} بشر | {bot_count} بوت",
            inline=True,
        )

    await ctx.send(embed=embed)


@bot.command(name="اعلان")
@commands.guild_only()
@is_high_staff_check()
async def announce_command(ctx: commands.Context, *, message: str) -> None:
    """معاينة إعلان نصي عادي مع أزرار تأكيد وإلغاء لمدة 120 ثانية."""
    cleaned_message = message.strip()
    if not cleaned_message:
        await ctx.send("نص الإعلان فارغ. يرجى كتابة نص صحيح بعد الأمر -اعلان.")
        return

    view = BroadcastConfirmationView(
        author_id=ctx.author.id,
        announcement_text=cleaned_message,
        timeout=120.0,
    )
    preview_text = view.build_plain_dm_text()

    view.message = await ctx.send(
        content=(
            f"معاينة الإعلان بواسطة {ctx.author.mention} (لديك 120 ثانية للتأكيد أو الإلغاء):\n\n"
            f"{preview_text}"
        ),
        view=view,
    )


@bot.command(name="محكمة")
@commands.guild_only()
@is_high_staff_check()
async def court_command(
    ctx: commands.Context,
    defendant: Optional[discord.Member] = None,
    accuser: Optional[discord.Member] = None,
    *,
    reason: str = "مخالفة آداب الحديث في الشات",
) -> None:
    """فتح جلسة محاكمة لرول high staff فقط واختيار 3 أعضاء متفاعلين من الشات للأدوار."""
    if not isinstance(ctx.channel, discord.TextChannel):
        await ctx.send("يجب فتح جلسة المحكمة داخل قناة نصية في السيرفر.")
        return

    if defendant is None or defendant.bot:
        await ctx.send("يرجى تحديد المتهم بمنشن صحيح، مثال: -محكمة @العضو @المدعي كلام غير لائق")
        return

    actual_accuser = accuser if (accuser is not None and not accuser.bot) else ctx.author

    excluded_ids = {defendant.id, actual_accuser.id, bot.user.id if bot.user else 0}
    panel = get_active_chat_candidates(ctx.channel, exclude_ids=excluded_ids, needed=3)

    if len(panel) < 3:
        await ctx.send("لا يوجد عدد كافٍ من الأعضاء المتفاعلين في الشات لاختيار 3 أعضاء للأدوار.")
        return

    global court_case_counter
    court_case_counter += 1
    case_id = court_case_counter

    judge_member = panel[0]
    second_judge_member = panel[1]
    lawyer_member = panel[2]

    court_embed = discord.Embed(
        title=f"جلسة محكمة وعدالة — قضية رقم #{case_id:04d}",
        description="تم فتح جلسة المحاكمة رسمياً وتعيين الأدوار من متفاعلي الشات.",
        color=discord.Color.dark_red(),
        timestamp=discord.utils.utcnow(),
    )
    court_embed.add_field(name="المتهم", value=defendant.mention, inline=True)
    court_embed.add_field(name="المدعي", value=actual_accuser.mention, inline=True)
    court_embed.add_field(name="الحاكم", value=judge_member.mention, inline=True)
    court_embed.add_field(name="القاضي", value=second_judge_member.mention, inline=True)
    court_embed.add_field(name="المحامي المدافع عن المتهم", value=lawyer_member.mention, inline=True)
    court_embed.add_field(name="سبب الجلسة", value=reason.strip() or "مخالفة في الشات", inline=False)

    view = TrialVoteView(
        case_id=case_id,
        guild_id=ctx.guild.id,
        channel_id=ctx.channel.id,
        admin_id=ctx.author.id,
        defendant=defendant,
        accuser=actual_accuser,
        judge=judge_member,
        lawyer=lawyer_member,
        charge_reason=reason.strip() or "مخالفة في الشات",
        case_archive=court_records,
    )

    mention_line = (
        f"الحاكم: {judge_member.mention} | القاضي: {second_judge_member.mention} | "
        f"المحامي: {lawyer_member.mention} | المتهم: {defendant.mention}"
    )

    view.message = await ctx.send(
        content=mention_line,
        embed=court_embed,
        view=view,
    )


@bot.command(name="info")
@commands.guild_only()
@is_high_staff_check()
async def member_info_command(ctx: commands.Context, member: Optional[discord.Member] = None) -> None:
    """عرض بطاقة المستوى والنشاط للعضو مرتبطة باللفل ونشاط الشات والفويس."""
    target = member if isinstance(member, discord.Member) else ctx.author
    if not isinstance(target, discord.Member):
        await ctx.send("يرجى منشن عضو صحيح، مثال: -info @العضو")
        return

    (
        chat_level,
        chat_xp,
        chat_next_xp,
        chat_pct,
        voice_level,
        voice_xp,
        voice_next_xp,
        voice_pct,
        voice_hours_label,
    ) = compute_level_and_xp(ctx.guild.id, target.id)

    card_file = await generate_sudanship_rank_card(
        member=target,
        chat_level=chat_level,
        chat_xp=chat_xp,
        chat_next_xp=chat_next_xp,
        chat_pct=chat_pct,
        voice_level=voice_level,
        voice_xp=voice_xp,
        voice_next_xp=voice_next_xp,
        voice_pct=voice_pct,
        voice_hours_label=voice_hours_label,
    )

    await ctx.send(
        content=f"{target.mention}",
        file=card_file,
    )


@bot.command(name="مسح")
@commands.guild_only()
@is_high_staff_check()
async def clear_command(ctx: commands.Context, amount: int) -> None:
    """حذف عدد محدد من الرسائل وتنظيف القناة."""
    if not isinstance(ctx.channel, discord.TextChannel):
        await ctx.send("هذا الأمر يعمل في القنوات النصية فقط.")
        return

    if amount < 1 or amount > 100:
        await ctx.send("حدد عدداً صحيحاً من 1 إلى 100، مثال: -مسح 15")
        return

    try:
        await ctx.message.delete()
    except discord.HTTPException:
        pass

    deleted = await ctx.channel.purge(limit=amount)
    notice = await ctx.send(f"تم حذف {len(deleted)} رسالة وتنظيف الشات.")
    await asyncio.sleep(4)
    try:
        await notice.delete()
    except discord.HTTPException:
        pass


@bot.command(name="سجن")
@commands.guild_only()
@is_high_staff_check()
async def jail_command(ctx: commands.Context, member: discord.Member, *, reason: str = "مخالفة قوانين السيرفر") -> None:
    """نقل العضو إلى قناة jail-chat."""
    jail_channel = discord.utils.get(ctx.guild.text_channels, name=JAIL_CHANNEL_NAME)
    if jail_channel is None:
        await ctx.send(f"لم يتم العثور على قناة باسم {JAIL_CHANNEL_NAME} في السيرفر.")
        return

    try:
        await jail_channel.send(
            content=f"{member.mention} تم نقلك إلى {jail_channel.mention} بواسطة {ctx.author.mention}.\nالسبب: {reason}"
        )
        await ctx.send(f"تم نقل {member.mention} إلى {jail_channel.mention}.")
    except discord.Forbidden:
        await ctx.send("ليس لدى البوت صلاحية إرسال رسائل في قناة jail-chat.")


@bot.command(name="ميوت")
@commands.guild_only()
@is_high_staff_check()
async def voice_mute_command(ctx: commands.Context, member: discord.Member, *, reason: str = "كتم صوتي إداري") -> None:
    """كتم العضو صوتياً في الفويس."""
    if member.voice is None or member.voice.channel is None:
        await ctx.send(f"{member.mention} غير متصل بقناة صوتية حالياً.")
        return

    try:
        await member.edit(mute=True, reason=reason)
        await ctx.send(f"تم عمل ميوت صوتي لـ {member.mention} في الفويس. السبب: {reason}")
    except discord.Forbidden:
        await ctx.send("ليس لدى البوت صلاحية Mute Members لكتم العضو في الفويس.")


def main() -> None:
    raw_token = os.getenv(TOKEN_ENV_VAR)
    token = raw_token.strip().strip('"').strip("'") if raw_token else ""
    if not token:
        raise RuntimeError(
            "Railway environment variable 'TOKEN' is missing or empty. Set TOKEN in Railway Variables."
        )
    bot.run(token)


if __name__ == "__main__":
    main()
