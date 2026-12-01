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

    # Subtle dark atmospheric waves & geometric accents in black/charcoal/white
    for i in range(14):
        y_base = 35 + i * 32
        wave_pts = []
        for x in range(0, width + 25, 25):
            y_val = y_base + int(12 * math.sin((x + i * 40) * 0.011))
            wave_pts.append((x, y_val))
        draw.line(wave_pts, fill=(24, 26, 32), width=2)

    # Outer notched card frame matching the reference layout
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

    # Left column: 4 stacked stat boxes (invites, inpublic, deafen, undeafen)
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

    # Center column: Circular avatar + pill username below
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

    # Right column: Voice bar & Chat bar with icons, lvl, ex, and progress fill
    lvl_font = load_font(30, bold=False)
    ex_font = load_font(24, bold=False)

    # Voice section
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

    # Chat section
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
intents.invites = True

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
voice_deafen_seconds: Dict[Tuple[int, int], int] = defaultdict(int)
voice_undeafen_seconds: Dict[Tuple[int, int], int] = defaultdict(int)
voice_join_times: Dict[Tuple[int, int], Tuple[datetime.datetime, bool]] = {}
invite_use_counts: Dict[Tuple[int, int], int] = defaultdict(int)

last_seen_times: Dict[Tuple[int, int], datetime.datetime] = {}
last_message_records: Dict[Tuple[int, int], Tuple[str, datetime.datetime, int]] = {}
radar_alerted_members: set[Tuple[int, int]] = set()

# Saved roles before jailing: (guild_id, user_id) -> list of role_ids
jailed_saved_roles: Dict[Tuple[int, int], List[int]] = {}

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


def compute_smart_member_stats(
    guild_id: int,
    member_id: int,
) -> Tuple[int, int, int, int, int, int, int, int, int, int, int]:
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
    """عرض بطاقة تفاعل العضو والليفل ونشاط الشات والفويس بالتصميم المطلوب."""
    target = member if isinstance(member, discord.Member) else ctx.author
    if not isinstance(target, discord.Member):
        await ctx.send("يرجى منشن عضو صحيح، مثال: -info @العضو")
        return

    (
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
        _,
    ) = compute_smart_member_stats(ctx.guild.id, target.id)

    card_file = await generate_reference_style_card(
        member=target,
        invites_count=invites_cnt,
        inpublic_mins=inpublic_mins,
        deafen_mins=deafen_mins,
        undeafen_mins=undeafen_mins,
        voice_lvl=voice_lvl,
        voice_ex=voice_ex,
        voice_pct=voice_pct,
        chat_lvl=chat_lvl,
        chat_ex=chat_ex,
        chat_pct=chat_pct,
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


async def get_or_prepare_jail_role(guild: discord.Guild, jail_channel: discord.TextChannel) -> Optional[discord.Role]:
    jail_role = discord.utils.get(guild.roles, name=JAIL_ROLE_NAME)
    if jail_role is None:
        try:
            jail_role = await guild.create_role(
                name=JAIL_ROLE_NAME,
                reason="رول السجن لظهور قناة jail-chat فقط",
            )
        except discord.Forbidden:
            return None

    # Allow jail_role to view and send in jail_channel, deny view in all other channels
    for ch in guild.channels:
        try:
            if ch.id == jail_channel.id:
                await ch.set_permissions(
                    jail_role,
                    view_channel=True,
                    send_messages=True,
                    read_message_history=True,
                    connect=False,
                )
            else:
                await ch.set_permissions(
                    jail_role,
                    view_channel=False,
                    connect=False,
                )
        except discord.Forbidden:
            continue

    return jail_role


@bot.command(name="سجن")
@commands.guild_only()
@is_high_staff_check()
async def jail_command(ctx: commands.Context, member: discord.Member, *, reason: str = "مخالفة قوانين السيرفر") -> None:
    """سحب رولات العضو وحفظها وإعطاؤه رول السجن ليظهر له شات jail-chat فقط."""
    guild = ctx.guild
    jail_channel = discord.utils.get(guild.text_channels, name=JAIL_CHANNEL_NAME)
    if jail_channel is None:
        await ctx.send(f"لم يتم العثور على قناة باسم {JAIL_CHANNEL_NAME} في السيرفر.")
        return

    jail_role = await get_or_prepare_jail_role(guild, jail_channel)
    if jail_role is None:
        await ctx.send("ليس لدى البوت صلاحية Manage Roles لإنشاء أو إدارة رول السجن.")
        return

    removable_roles = [
        r for r in member.roles
        if not r.is_default() and r.id != jail_role.id and r < guild.me.top_role
    ]

    key = (guild.id, member.id)
    jailed_saved_roles[key] = [r.id for r in removable_roles]

    try:
        if removable_roles:
            await member.remove_roles(*removable_roles, reason=f"سجن بواسطة {ctx.author}: {reason}")
        await member.add_roles(jail_role, reason=f"سجن بواسطة {ctx.author}: {reason}")
    except discord.Forbidden:
        await ctx.send("تعذر سحب أو إضافة الرولات. تأكد أن رول البوت أعلى من رولات العضو ولديه Manage Roles.")
        return

    try:
        await jail_channel.send(
            content=f"{member.mention} تم سجنك بواسطة {ctx.author.mention}.\nالسبب: {reason}"
        )
    except discord.Forbidden:
        pass

    await ctx.send(
        f"تم سجن {member.mention}، وسحب رولاته وحفظها ({len(removable_roles)} رول)، ليظهر له شات {jail_channel.mention} فقط."
    )


@bot.command(name="فك السجن")
@commands.guild_only()
@is_high_staff_check()
async def unjail_command(ctx: commands.Context, member: discord.Member) -> None:
    """إزالة رول السجن وإرجاع رولات العضو المحفوظة ليظهر له الشات والفويسات وكل السيرفر."""
    guild = ctx.guild
    key = (guild.id, member.id)
    jail_role = discord.utils.get(guild.roles, name=JAIL_ROLE_NAME)

    saved_ids = jailed_saved_roles.pop(key, [])
    restored_roles = [
        guild.get_role(rid) for rid in saved_ids
        if guild.get_role(rid) is not None and guild.get_role(rid) < guild.me.top_role
    ]
    valid_restored_roles = [r for r in restored_roles if isinstance(r, discord.Role)]

    try:
        if jail_role is not None and jail_role in member.roles:
            await member.remove_roles(jail_role, reason=f"فك السجن بواسطة {ctx.author}")
        if valid_restored_roles:
            await member.add_roles(*valid_restored_roles, reason=f"إرجاع الرولات بعد فك السجن بواسطة {ctx.author}")
    except discord.Forbidden:
        await ctx.send("تعذر إرجاع الرولات. تأكد من صلاحية Manage Roles وترتيب رول البوت.")
        return

    await ctx.send(
        f"تم فك السجن عن {member.mention} وإرجاع رولاته ({len(valid_restored_roles)} رول) لظهور الشات والفويسات وكل السيرفر."
    )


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
