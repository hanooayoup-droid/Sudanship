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


def generate_judge_gavel_image(
    case_id: int,
    defendant_name: str,
    verdict_text: Optional[str] = None,
) -> discord.File:
    width, height = 960, 520
    img = Image.new("RGB", (width, height), (12, 14, 18))
    draw = ImageDraw.Draw(img)

    for i in range(18):
        y_offset = 65 + i * 22
        pts_green = []
        pts_red = []
        for x in range(0, width + 20, 20):
            yg = y_offset + int(14 * math.sin((x + i * 35) * 0.015))
            yr = y_offset + 10 + int(12 * math.cos((x + i * 25) * 0.018))
            pts_green.append((x, yg))
            pts_red.append((x, yr))
        draw.line(pts_green, fill=(22, 140, 72), width=2)
        draw.line(pts_red, fill=(175, 38, 46), width=2)

    draw.rounded_rectangle([36, 36, width - 36, height - 36], radius=24, outline=(220, 224, 232), width=3)
    draw.rounded_rectangle([54, 54, width - 54, height - 54], radius=18, fill=(15, 17, 22))

    gavel_cx, gavel_cy = 210, 250
    draw.ellipse([gavel_cx - 115, gavel_cy - 115, gavel_cx + 115, gavel_cy + 115], outline=(34, 197, 94), width=4)
    draw.ellipse([gavel_cx - 103, gavel_cy - 103, gavel_cx + 103, gavel_cy + 103], outline=(239, 68, 68), width=2)

    draw.line([gavel_cx - 55, gavel_cy + 58, gavel_cx + 58, gavel_cy - 55], fill=(212, 175, 55), width=18)
    draw.rounded_rectangle(
        [gavel_cx - 75, gavel_cy - 52, gavel_cx + 12, gavel_cy + 12],
        radius=8,
        fill=(239, 68, 68),
        outline=(250, 250, 250),
        width=2,
    )
    draw.rounded_rectangle(
        [gavel_cx - 15, gavel_cy + 55, gavel_cx + 85, gavel_cy + 82],
        radius=6,
        fill=(34, 197, 94),
        outline=(250, 250, 250),
        width=2,
    )

    title_font = load_font(38, bold=True)
    sub_font = load_font(24, bold=True)
    small_font = load_font(20, bold=False)

    draw.text((365, 105), "SUDANSHIP COURT & JUSTICE", fill=(255, 255, 255), font=title_font)
    draw.text((365, 165), f"CASE FILE #{case_id:04d}", fill=(34, 197, 94), font=sub_font)
    draw.text((365, 220), f"DEFENDANT: {defendant_name[:28]}", fill=(240, 240, 245), font=sub_font)

    status_label = f"VERDICT: {verdict_text}" if verdict_text else "STATUS: SESSION IN PROGRESS"
    status_color = (
        (34, 197, 94)
        if verdict_text == "BRIE / INNOCENT"
        else ((239, 68, 68) if verdict_text else (245, 158, 11))
    )
    draw.rounded_rectangle([365, 285, width - 85, 345], radius=10, fill=(24, 28, 36), outline=status_color, width=2)
    draw.text((385, 302), status_label, fill=status_color, font=sub_font)

    draw.text((365, 385), "OFFICIAL JUDICIAL SEAL - SUDANSHIP", fill=(165, 172, 185), font=small_font)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return discord.File(buf, filename=f"court_case_{case_id}.png")


async def generate_member_info_card(
    member: discord.Member,
    chat_score: int,
    voice_score: int,
) -> discord.File:
    width, height = 1040, 540
    img = Image.new("RGB", (width, height), (10, 12, 16))
    draw = ImageDraw.Draw(img)

    for band in range(22):
        base_y = 35 + band * 22
        green_points = []
        red_points = []
        for x in range(0, width + 25, 25):
            yg = base_y + int(16 * math.sin((x + band * 30) * 0.014))
            yr = base_y + 9 + int(14 * math.cos((x + band * 22) * 0.017))
            green_points.append((x, yg))
            red_points.append((x, yr))
        draw.line(green_points, fill=(24, 163, 74), width=2)
        draw.line(red_points, fill=(185, 28, 28), width=2)

    draw.rounded_rectangle([28, 28, width - 28, height - 28], radius=26, outline=(34, 197, 94), width=3)
    draw.rounded_rectangle([42, 42, width - 42, height - 42], radius=20, fill=(14, 16, 21), outline=(239, 68, 68), width=2)

    header_font = load_font(34, bold=True)
    name_font = load_font(30, bold=True)
    label_font = load_font(22, bold=True)
    meta_font = load_font(19, bold=False)

    draw.text((75, 68), "info member sudanship", fill=(255, 255, 255), font=header_font)
    draw.line([75, 118, width - 75, 118], fill=(34, 197, 94), width=2)

    avatar_size = 170
    ax, ay = 75, 155
    draw.rounded_rectangle([ax - 6, ay - 6, ax + avatar_size + 6, ay + avatar_size + 6], radius=22, outline=(34, 197, 94), width=3)

    avatar_img: Optional[Image.Image] = None
    try:
        avatar_bytes = await member.display_avatar.replace(size=256, format="png").read()
        avatar_img = Image.open(io.BytesIO(avatar_bytes)).convert("RGB").resize((avatar_size, avatar_size))
    except Exception:
        avatar_img = None

    if avatar_img is not None:
        mask = Image.new("L", (avatar_size, avatar_size), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, avatar_size, avatar_size], radius=18, fill=255)
        img.paste(avatar_img, (ax, ay), mask)
    else:
        draw.rounded_rectangle([ax, ay, ax + avatar_size, ay + avatar_size], radius=18, fill=(30, 35, 45))

    info_x = 285
    display_name = member.display_name[:30]
    username_str = f"@{member.name}"[:30]

    draw.text((info_x, 155), f"MEMBER: {display_name}", fill=(255, 255, 255), font=name_font)
    draw.text((info_x, 198), f"USER: {username_str}  |  ID: {member.id}", fill=(180, 190, 205), font=meta_font)

    clamped_chat = max(0, min(100, chat_score))
    bar_x0, bar_y0, bar_x1, bar_y1 = info_x, 265, width - 85, 305
    draw.text((info_x, 232), f"CHAT ACTIVITY BAR: {clamped_chat}%", fill=(34, 197, 94), font=label_font)
    draw.rounded_rectangle([bar_x0, bar_y0, bar_x1, bar_y1], radius=10, fill=(28, 32, 40), outline=(255, 255, 255), width=2)
    fill_w_chat = int(((bar_x1 - bar_x0 - 6) * clamped_chat) / 100)
    if fill_w_chat > 0:
        draw.rounded_rectangle(
            [bar_x0 + 3, bar_y0 + 3, bar_x0 + 3 + fill_w_chat, bar_y1 - 3],
            radius=8,
            fill=(34, 197, 94),
        )

    clamped_voice = max(0, min(100, voice_score))
    vbar_y0, vbar_y1 = 365, 405
    draw.text((info_x, 332), f"VOICE ACTIVITY BAR: {clamped_voice}%", fill=(239, 68, 68), font=label_font)
    draw.rounded_rectangle([bar_x0, vbar_y0, bar_x1, vbar_y1], radius=10, fill=(28, 32, 40), outline=(255, 255, 255), width=2)
    fill_w_voice = int(((bar_x1 - bar_x0 - 6) * clamped_voice) / 100)
    if fill_w_voice > 0:
        draw.rounded_rectangle(
            [bar_x0 + 3, vbar_y0 + 3, bar_x0 + 3 + fill_w_voice, vbar_y1 - 3],
            radius=8,
            fill=(239, 68, 68),
        )

    tier_label = (
        "HIGHLY ACTIVE MEMBER"
        if max(clamped_chat, clamped_voice) >= 70
        else ("REGULAR MEMBER" if max(clamped_chat, clamped_voice) >= 35 else "NEW / LOW ACTIVITY MEMBER")
    )
    draw.text((75, 445), f"STATUS: {tier_label}", fill=(245, 245, 245), font=label_font)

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
    """أزرار تصويت بدون إيموجيات (مذنب / برئ) وإصدار الحكم مع تسجيل ملخص الجلسة."""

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
            image_verdict = "MUDHNIB / GUILTY"
            verdict_color = discord.Color.red()
        elif innocent_votes > guilty_votes:
            verdict_label = "برئ"
            image_verdict = "BRIE / INNOCENT"
            verdict_color = discord.Color.green()
        else:
            verdict_label = "برئ (تعادل الأصوات - الشك يفسر لصالح المتهم)"
            image_verdict = "BRIE / INNOCENT"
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

        gavel_file = generate_judge_gavel_image(
            case_id=self.case_id,
            defendant_name=self.defendant.display_name,
            verdict_text=image_verdict,
        )
        summary_embed.set_image(url=f"attachment://{gavel_file.filename}")

        try:
            await interaction.response.edit_message(
                content=f"تم إغلاق الجلسة رقم #{self.case_id:04d} وإصدار الحكم وتسجيل الملخص.",
                embed=summary_embed,
                attachments=[gavel_file],
                view=self,
            )
        except discord.Forbidden:
            summary_embed.set_image(url=None)
            if self.message is not None:
                await self.message.edit(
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
    lambda: deque(maxlen=40)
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


def compute_activity_bars(guild_id: int, member_id: int) -> Tuple[int, int]:
    msgs = chat_msg_counts.get((guild_id, member_id), 0)
    v_secs = voice_seconds_total.get((guild_id, member_id), 0)

    max_msgs = max([10, *(v for (gid, _), v in chat_msg_counts.items() if gid == guild_id)])
    max_voice = max([300, *(v for (gid, _), v in voice_seconds_total.items() if gid == guild_id)])

    chat_pct = min(100, int((msgs / max_msgs) * 100)) if msgs > 0 else 5
    voice_pct = min(100, int((v_secs / max_voice) * 100)) if v_secs > 0 else 5
    return chat_pct, voice_pct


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
        await ctx.send("يرجى كتابة نص الإعلان بعد الأمر، مثال: -اعلان أهلاً بالجميع في السيرفر")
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

    try:
        gavel_file = generate_judge_gavel_image(
            case_id=case_id,
            defendant_name=defendant.display_name,
            verdict_text=None,
        )
        court_embed.set_image(url=f"attachment://{gavel_file.filename}")
        view.message = await ctx.send(
            content=mention_line,
            embed=court_embed,
            file=gavel_file,
            view=view,
        )
    except discord.Forbidden:
        court_embed.set_image(url=None)
        view.message = await ctx.send(
            content=f"{mention_line}\nملاحظة: فعّل صلاحية Attach Files للبوت في القناة لإظهار صورة علامة القاضي.",
            embed=court_embed,
            view=view,
        )


@bot.command(name="info")
@commands.guild_only()
@is_high_staff_check()
async def member_info_command(ctx: commands.Context, member: Optional[discord.Member] = None) -> None:
    """عرض معلومات العضو مع صورة info member sudanship وشريط تفاعل الشات والفويس."""
    target = member if isinstance(member, discord.Member) else ctx.author
    if not isinstance(target, discord.Member):
        await ctx.send("يرجى منشن عضو صحيح، مثال: -info @العضو")
        return

    chat_pct, voice_pct = compute_activity_bars(ctx.guild.id, target.id)

    embed = discord.Embed(
        title="info member sudanship",
        description=f"العضو: {target.mention}",
        color=discord.Color.green(),
        timestamp=discord.utils.utcnow(),
    )
    embed.add_field(name="اسم المستخدم", value=str(target), inline=True)
    embed.add_field(name="تفاعل الشات", value=f"{chat_pct}%", inline=True)
    embed.add_field(name="تفاعل الفويس", value=f"{voice_pct}%", inline=True)

    try:
        card_file = await generate_member_info_card(
            member=target,
            chat_score=chat_pct,
            voice_score=voice_pct,
        )
        embed.set_image(url=f"attachment://{card_file.filename}")
        await ctx.send(
            content=f"{target.mention}",
            embed=embed,
            file=card_file,
        )
    except discord.Forbidden:
        embed.set_image(url=None)
        await ctx.send(
            content=f"{target.mention}\nملاحظة: فعّل صلاحية Attach Files للبوت في القناة لإظهار بطاقة الصورة.",
            embed=embed,
        )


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
