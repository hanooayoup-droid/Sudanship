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

    # Dynamic green & red glowing ribbons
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

    # Metallic silver/white swirl highlight across the center
    swirl_pts = []
    for x in range(80, width - 80, 16):
        ys = height // 2 + int(85 * math.sin(x * 0.011))
        swirl_pts.append((x, ys))
    draw.line(swirl_pts, fill=(235, 240, 248), width=10)

    # Shiny title: SUDANSHIP Server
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

        targets = [
            member
            for member in guild.members
            if not member.bot and member.id != self.author_id
        ]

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

jailed_saved_roles: Dict[Tuple[int, int], List[int]] = {}
jail_prepared_guilds: Set[int] = set()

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
        for uid, _, _, _ in reversed(recent_channel_activity[channel.id
