import asyncio
import datetime
import io
import json
import math
import os
import random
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


def load_jailed_roles() -> dict:
    if not os.path.exists(JAILED_ROLES_FILE):
        return {}
    try:
        with open(JAILED_ROLES_FILE, "r", encoding="utf-8") as f:
            raw = json.load(f)
        if isinstance(raw, dict):
            return {str(k): [int(r) for r in v] for k, v in raw.items() if isinstance(v, list)}
    except Exception as exc:
        print(f"Failed to load jailed roles: {exc}")
    return {}


def save_jailed_roles(data: dict) -> None:
    try:
        with open(JAILED_ROLES_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as exc:
        print(f"Failed to save jailed roles: {exc}")


def load_warnings_data() -> dict:
    if not os.path.exists(WARNINGS_DATA_FILE):
        return {}
    try:
        with open(WARNINGS_DATA_FILE, "r", encoding="utf-8") as f:
            raw = json.load(f)
        if isinstance(raw, dict):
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
    except Exception as exc:
        print(f"Failed to load warnings data: {exc}")
    return {}


def save_warnings_data(data: dict) -> None:
    try:
        with open(WARNINGS_DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as exc:
        print(f"Failed to save warnings data: {exc}")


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


class TrialVoteView(discord.ui.View):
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
        case_archive: dict,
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
        self.votes: dict = {}
        self.finished = False
        self.message = None

    def _allowed_voters(self) -> set:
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
            verdict_label = "برئ (تعادل الأصوات)"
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
            await interaction.response.send_message("انتهت هذه الجلسة.", ephemeral=True)
            return
        if interaction.user.id not in self._allowed_voters():
            await interaction.response.send_message("التصويت متاح للأطراف المعنية فقط.", ephemeral=True)
            return
        self.votes[interaction.user.id] = "guilty"
        await interaction.response.send_message("تم تسجيل صوتك: مذنب.", ephemeral=True)
        if len(self.votes) >= 2:
            await self._finalize_verdict(interaction)

    @discord.ui.button(label="برئ", style=discord.ButtonStyle.success)
    async def innocent_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if self.finished:
            await interaction.response.send_message("انتهت هذه الجلسة.", ephemeral=True)
            return
        if interaction.user.id not in self._allowed_voters():
            await interaction.response.send_message("التصويت متاح للأطراف المعنية فقط.", ephemeral=True)
            return
        self.votes[interaction.user.id] = "innocent"
        await interaction.response.send_message("تم تسجيل صوتك: برئ.", ephemeral=True)
        if len(self.votes) >= 2:
            await self._finalize_verdict(interaction)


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


intents = discord.Intents.default()
intents.members = True
intents.message_content = True
intents.voice_states = True
intents.invites = True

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
court_case_counter = 0
court_records = {}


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


@bot.event
async def on_ready() -> None:
    global jailed_saved_roles, warnings_records
    jailed_saved_roles = load_jailed_roles()
    warnings_records = load_warnings_data()
    print(f"Logged in as {bot.user} (ID: {bot.user.id})")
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


@bot.command(name="محكمة")
@commands.guild_only()
@is_high_staff_check()
async def court_command(
    ctx: commands.Context,
    defendant=None,
    accuser=None,
    *,
    reason: str = "مخالفة آداب الحديث في الشات",
) -> None:
    if not isinstance(ctx.channel, discord.TextChannel):
        await ctx.send("يجب فتح جلسة المحكمة داخل قناة نصية.")
        return
    actual_defendant = resolve_target_member(ctx, defendant) if defendant is not None else None
    if actual_defendant is None or actual_defendant.bot:
        await ctx.send("يرجى تحديد المتهم بمنشن صحيح.")
        return

    actual_accuser = accuser if (isinstance(accuser, discord.Member) and not accuser.bot) else ctx.author
    excluded_ids = {actual_defendant.id, actual_accuser.id, bot.user.id if bot.user else 0}
    panel = get_active_chat_candidates(ctx.channel, exclude_ids=excluded_ids, needed=3)
    if len(panel) < 3:
        await ctx.send("لا يوجد عدد كافٍ من الأعضاء المتفاعلين في الشات.")
        return

    global court_case_counter
    court_case_counter += 1
    case_id = court_case_counter

    judge_member, second_judge_member, lawyer_member = panel[0], panel[1], panel[2]
    court_embed = discord.Embed(
        title=f"جلسة محكمة وعدالة — قضية رقم #{case_id:04d}",
        description="تم فتح جلسة المحاكمة رسمياً وتعيين الأدوار من متفاعلي الشات.",
        color=discord.Color.dark_red(),
        timestamp=discord.utils.utcnow(),
    )
    court_embed.add_field(name="المتهم", value=actual_defendant.mention, inline=True)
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
        defendant=actual_defendant,
        accuser=actual_accuser,
        judge=judge_member,
        lawyer=lawyer_member,
        charge_reason=reason.strip() or "مخالفة في الشات",
        case_archive=court_records,
    )
    view.message = await ctx.send(
        content=f"الحاكم: {judge_member.mention} | القاضي: {second_judge_member.mention} | المحامي: {lawyer_member.mention} | المتهم: {actual_defendant.mention}",
        embed=court_embed,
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
async def clear_command(ctx: commands.Context, amount: int) -> None:
    if not isinstance(ctx.channel, discord.TextChannel):
        await ctx.send("هذا الأمر يعمل في القنوات النصية فقط.")
        return
    if amount < 1 or amount > 100:
        await ctx.send("حدد عدداً صحيحاً من 1 إلى 100.")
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


async def get_jail_role_fast(guild: discord.Guild, jail_channel: discord.TextChannel):
    jail_role = discord.utils.get(guild.roles, name=JAIL_ROLE_NAME)
    if jail_role is None:
        try:
            jail_role = await guild.create_role(name=JAIL_ROLE_NAME, reason="رول السجن لظهور قناة jail-chat فقط")
        except discord.Forbidden:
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
        await ctx.send("ليس لدى البوت صلاحية Manage Roles لإنشاء أو إدارة رول السجن.")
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
    jail_role = discord.utils.get(guild.roles, name=JAIL_ROLE_NAME)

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

    warnings_channel = await get_or_create_warnings_channel(ctx.guild)
    if warnings_channel is None:
        await ctx.send(f"تعذر الوصول أو إنشاء قناة {WARNINGS_CHANNEL_NAME}.")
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

    if current_count == 0:
        await ctx.send(f"{target.mention} 0 تحذير")
    else:
        await ctx.send(f"{target.mention} {current_count} تحذير")


@bot.command(name="الغاء التحذير", aliases=["الغاء_التحذير", "الغاءتحذير", "إلغاء التحذير", "إلغاء_التحذير", "إلغاءتحذير"])
@commands.guild_only()
@is_management_or_high_staff_check()
async def remove_one_warning_command(ctx: commands.Context, member=None) -> None:
    target = resolve_target_member(ctx, member) if member is not None or (ctx.message and ctx.message.mentions) else None
    if target is None:
        await ctx.send("يرجى تحديد العضو بمنشن صحيح.")
        return

    warnings_channel = await get_or_create_warnings_channel(ctx.guild)
    if warnings_channel is None:
        await ctx.send(f"تعذر الوصول أو إنشاء قناة {WARNINGS_CHANNEL_NAME}.")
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

    warnings_channel = await get_or_create_warnings_channel(ctx.guild)
    if warnings_channel is None:
        await ctx.send(f"تعذر الوصول أو إنشاء قناة {WARNINGS_CHANNEL_NAME}.")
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


def main() -> None:
    raw_token = os.getenv(TOKEN_ENV_VAR)
    token = raw_token.strip().strip('"').strip("'") if raw_token else ""
    if not token:
        raise RuntimeError("Railway environment variable 'TOKEN' is missing or empty.")
    bot.run(token)


if __name__ == "__main__":
    main()
