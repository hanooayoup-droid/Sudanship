
import os
import asyncio
import discord

from discord.ext import commands
from discord.ui import View


# =====================================
# CONFIGURATION
# =====================================

TOKEN = (
    os.getenv("BOT_TOKEN")
    or os.getenv("DISCORD_TOKEN")
)

PREFIX = "-"

intents = discord.Intents.default()
intents.message_content = True
intents.members = True
intents.presences = True


# =====================================
# BOT
# =====================================

class Sudanship(commands.Bot):

    def __init__(self):
        super().__init__(
            command_prefix=PREFIX,
            intents=intents,
            help_command=None
        )

    async def setup_hook(self):

        if os.path.isdir("cogs"):

            for filename in os.listdir("cogs"):

                if not filename.endswith(".py"):
                    continue

                if filename.startswith("_"):
                    continue

                if filename == "broadcast.py":
                    continue

                extension = f"cogs.{filename[:-3]}"

                try:
                    await self.load_extension(extension)
                    print(f"Loaded: {extension}")

                except Exception as error:
                    print(f"Failed: {extension}: {error}")


bot = Sudanship()


# =====================================
# READY EVENT
# =====================================

@bot.event
async def on_ready():

    print("=" * 40)
    print("Sudanship is online!")
    print(f"Bot: {bot.user}")
    print(f"ID: {bot.user.id}")
    print("=" * 40)


# =====================================
# CHECK COMMAND
# =====================================

@bot.command(name="فحص")
async def check(ctx):

    latency = round(bot.latency * 1000)

    embed = discord.Embed(
        title="Sudanship Status",
        description="البوت يعمل بنجاح!",
        color=discord.Color.green()
    )

    embed.add_field(
        name="Status",
        value="Online",
        inline=True
    )

    embed.add_field(
        name="Ping",
        value=f"{latency} ms",
        inline=True
    )

    await ctx.send(embed=embed)


# =====================================
# ANNOUNCEMENT VIEW
# =====================================

class AnnouncementView(View):

    def __init__(self, author_id, embed):
        super().__init__(timeout=120)

        self.author_id = author_id
        self.embed = embed
        self.finished = False

    async def interaction_check(self, interaction):

        if interaction.user.id != self.author_id:

            await interaction.response.send_message(
                "هذه الأزرار خاصة بصاحب الأمر.",
                ephemeral=True
            )

            return False

        return True

    @discord.ui.button(
        label="تأكيد الإرسال",
        style=discord.ButtonStyle.success,
        emoji="📢"
    )
    async def confirm(self, interaction, button):

        if self.finished:
            await interaction.response.send_message(
                "تم استخدام هذه الواجهة مسبقاً.",
                ephemeral=True
            )
            return

        self.finished = True

        for item in self.children:
            item.disabled = True

        await interaction.response.edit_message(
            content="تم تأكيد الإعلان. جاري المعالجة...",
            view=self
        )

        # إرسال نسخة خاصة لصاحب الأمر
        try:
            await interaction.user.send(
                content="نسخة من إعلانك:",
                embed=self.embed
            )
        except discord.Forbidden:
            pass

        # إرسال الإعلان للأعضاء المشتركين فقط
        guild = interaction.guild

        if guild is None:
            return

        sent = 0
        failed = 0
        total = 0

        # قائمة الاشتراك مثال توضيحي.
        # أضف آلية تسجيل موافقة الأعضاء قبل الإرسال.
        subscribed_members = set()

        members = [
            member
            for member in guild.members
            if not member.bot
            and member.id != self.author_id
            and member.id in subscribed_members
        ]

        total = len(members)

        for member in members:

            try:
                await member.send(embed=self.embed)
                sent += 1

            except (
                discord.Forbidden,
                discord.HTTPException
            ):
                failed += 1

            await asyncio.sleep(1.2)

        # التقرير النهائي
        report = discord.Embed(
            title="تقرير الإعلان",
            color=discord.Color.blue()
        )

        report.add_field(
            name="تم الإرسال بنجاح",
            value=str(sent),
            inline=True
        )

        report.add_field(
            name="تعذر الإرسال",
            value=str(failed),
            inline=True
        )

        report.add_field(
            name="الإجمالي",
            value=str(total),
            inline=True
        )

        await interaction.followup.send(
            embed=report,
            ephemeral=True
        )

    @discord.ui.button(
        label="إلغاء",
        style=discord.ButtonStyle.danger,
        emoji="❌"
    )
    async def cancel(self, interaction, button):

        if self.finished:
            await interaction.response.send_message(
                "تم استخدام الواجهة مسبقاً.",
                ephemeral=True
            )
            return

        self.finished = True

        for item in self.children:
            item.disabled = True

        await interaction.response.edit_message(
            content="تم إلغاء الإعلان.",
            embed=None,
            view=self
        )

    async def on_timeout(self):

        self.finished = True

        for item in self.children:
            item.disabled = True


# =====================================
# ANNOUNCEMENT COMMAND
# =====================================

@bot.command(name="اعلان")
@commands.has_permissions(administrator=True)
async def announcement(ctx, *, message: str):

    if not message.strip():

        await ctx.send("اكتب نص الإعلان أولاً.")
        return

    embed = discord.Embed(
        title="📢 إعلان جديد",
        description=message,
        color=discord.Color.gold()
    )

    embed.set_footer(
        text=f"Sudanship | {ctx.author}"
    )

    view = AnnouncementView(
        author_id=ctx.author.id,
        embed=embed
    )

    await ctx.send(
        content="معاينة الإعلان:",
        embed=embed,
        view=view
    )


# =====================================
# ERROR HANDLER
# =====================================

@announcement.error
async def announcement_error(ctx, error):

    if isinstance(error, commands.MissingPermissions):

        await ctx.send(
            "ليس لديك صلاحية استخدام هذا الأمر."
        )

    elif isinstance(error, commands.MissingRequiredArgument):

        await ctx.send(
            "طريقة الاستخدام:\n"
            "`-اعلان نص الإعلان`"
        )

    else:

        print(f"Announcement error: {error}")

        await ctx.send(
            "حدث خطأ أثناء تنفيذ الإعلان."
        )


# =====================================
# START BOT
# =====================================

if __name__ == "__main__":

    if not TOKEN:
        raise RuntimeError(
            "BOT_TOKEN or DISCORD_TOKEN is missing!"
        )

    bot.run(TOKEN)
