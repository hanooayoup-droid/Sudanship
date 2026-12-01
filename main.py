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
                "Buttons are only for the command author.",
                ephemeral=True,
            )
            return False
        return True

    @discord.ui.button(label="Confirm", style=discord.ButtonStyle.success)
    async def confirm_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.confirmed = True
        for item in self.children:
            item.disabled = True
        await interaction.response.edit_message(
            content="Confirmed. Sending preview to you first...",
            view=self,
        )
        self.stop()

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.danger)
    async def cancel_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.confirmed = False
        for item in self.children:
            item.disabled = True
        await interaction.response.edit_message(
            content="Broadcast cancelled.",
            view=self,
        )
        self.stop()


def _get_target_members(guild: discord.Guild) -> list[discord.Member]:
    return [member for member in guild.members if not member.bot]


def _build_broadcast_embed(guild: discord.Guild, author: discord.Member, message_text: str) -> discord.Embed:
    embed = discord.Embed(
        title=f"Announcement - {guild.name}",
        description=message_text,
        color=discord.Color.from_rgb(200, 205, 215),
    )
    if guild.icon:
        embed.set_thumbnail(url=guild.icon.url)
    embed.set_footer(text=f"By {author.display_name} | Sudanship")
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
    await ctx.reply(f"Bot is online | Ping: `{round(bot.latency * 1000)}ms`", mention_author=False)


@bot.command(name="اعلان")
@commands.has_permissions(administrator=True)
async def broadcast_cmd(ctx: commands.Context, *, message_text: str = None):
    if not message_text or not message_text.strip():
        await ctx.reply(
            "Usage: `-اعلان <message>`",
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
        content=f"Preview (Targets: `{len(targets)}`):",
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
        await ctx.author.send(content="Preview copy before sending:", embed=embed)
    except discord.Forbidden:
        await ctx.send("Could not DM you, continuing with members.")
        for member in targets:
        if member.id == ctx.author.id:
            continue
        try:
            await member.send(embed=embed)
            sent_count += 1
        except (discord.Forbidden, discord.HTTPException):
            failed_count += 1
        await asyncio.sleep(1.2)

    report_embed = discord.Embed(
        title="Broadcast Report",
        color=discord.Color.green(),
    )
    report_embed.add_field(name="Sent", value=str(sent_count), inline=True)
    report_embed.add_field(name="Failed", value=str(failed_count), inline=True)
    report_embed.add_field(name="Total", value=str(len(targets)), inline=True)

    await ctx.send(content=f"{ctx.author.mention} Broadcast finished:", embed=report_embed)


@broadcast_cmd.error
async def broadcast_err(ctx: commands.Context, error):
    if isinstance(error, commands.MissingPermissions):
        await ctx.reply("Admin permission required.", mention_author=False)


async def main():
    token = os.getenv("BOT_TOKEN") or os.getenv("DISCORD_TOKEN")
    if not token:
        logger.error("BOT_TOKEN or DISCORD_TOKEN not found in environment variables.")
        return

    async with bot:
        await bot.start(token)


if __name__ == "__main__":
    asyncio.run(main())
