import asyncio
import logging
import os
from pathlib import Path
import discord
from discord.ext import commands

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("sudanship_bot")


class ConfirmBroadcastView(discord.ui.View):
    def __init__(self, author: discord.Member, message_text: str, targets: list[discord.Member]):
        super().__init__(timeout=120)
        self.author = author
        self.message_text = message_text
        self.targets = targets
        self.confirmed = False

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.author.id:
            await interaction.response.send_message(
                "الأزرار دي خاصة بالشخص اللي شغل الأمر بس.",
                ephemeral=True,
            )
            return False
        return True

    @discord.ui.button(label="تأكيد الإرسال", style=discord.ButtonStyle.success)
    async def confirm_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.confirmed = True
        for item in self.children:
            item.disabled = True
        await interaction.response.edit_message(
            content="تم التأكيد ✅ جاري إرسال نسخة تجريبية ليك أولاً ثم البدء بالإرسال التدريجي...",
            view=self,
        )
        self.stop()

    @discord.ui.button(label="إلغاء", style=discord.ButtonStyle.danger)
    async def cancel_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.confirmed = False
        for item in self.children:
            item.disabled = True
        await interaction.response.edit_message(
            content="تم إلغاء الإعلان ❌.",
            view=self,
        )
        self.stop()


def _get_target_members(guild: discord.Guild) -> list[discord.Member]:
    return [member for member in guild.members if not member.bot]


def _build_broadcast_embed(guild: discord.Guild, author: discord.Member, message_text: str) -> discord.Embed:
    embed = discord.Embed(
        title=f"📢 إعلان من {guild.name}",
        description=message_text,
        color=discord.Color.from_rgb(200, 205, 215),
    )
    if guild.icon:
        embed.set_thumbnail(url=guild.icon.url)
    embed.set_footer(text=f"بواسطة {author.display_name} • سيرفر Sudanship")
    return embed


class SudanshipBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        intents.members = True
        intents.presences = True

        super().__init__(
            command_prefix="-",
            intents=intents,
            help_command=None,
        )

    async def setup_hook(self):
        cogs_dir = Path(__file__).parent / "cogs"
        if cogs_dir.exists():
            for file in sorted(cogs_dir.glob("*.py")):
                if file.name.startswith("_") or file.stem == "broadcast":
                    continue
                ext_name = f"cogs.{file.stem}"
                try:
                    await self.load_extension(ext_name)
                    logger.info(f"Loaded cog: {ext_name}")
                except Exception as e:
                    logger.error(f"Failed loading {ext_name}: {e}")

    async def on_ready(self):
        logger.info(f"Logged in as {self.user} (ID: {self.user.id})")


bot = SudanshipBot()


@bot.command(name="فحص")
async def ping_cmd(ctx: commands.Context):
    await ctx.reply(f"شغال تمام يا بطل ✅ | البنق: `{round(bot.latency * 1000)}ms`", mention_author=False)


@bot.command(name="اعلان")
@commands.has_permissions(administrator=True)
async def broadcast_cmd(ctx: commands.Context, *, message_text: str = None):
    if not message_text or not message_text.strip():
        await ctx.reply(
            "اكتب نص الإعلان بعد الأمر، مثال:\n`-اعلان أهلاً بكم في سهرة الليلة داخل السيرفر`",
            mention_author=False,
        )
        return

    targets = _get_target_members(ctx.guild)
    preview_embed = _build_broadcast_embed(ctx.guild, ctx.author, message_text.strip())
    view = ConfirmBroadcastView(
        author=ctx.author,
        message_text=message_text.strip(),
        targets=targets,
    )

    await ctx.reply(
        content=(
            f"**معاينة الإعلان** (الأعضاء المستهدفون في الخاص: `{len(targets)}`):\n"
            "اضغط **تأكيد الإرسال** للبدء أو **إلغاء** للتراجع."
        ),
        embed=preview_embed,
        view=view,
        mention_author=False,
    )

    await view.wait()
    if not view.confirmed:
        return

    embed = _build_broadcast_embed(ctx.guild, ctx.author, message_text.strip())
    sent_count = 0
    failed_count = 0

    try:
        await ctx.author.send(content="🔹 **نسخة المعاينة الخاصة بيك قبل إرسالها للبقية:**", embed=embed)
    except discord.Forbidden:
        await ctx.send("⚠️ ما قدرت أرسل ليك نسخة في الخاص، لكن بكمل إرسال للبقية.")

    for member in targets:
        if member.id == ctx.author.id:
            continue
        try:
            await member.send(embed=embed)
