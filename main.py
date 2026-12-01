import asyncio
import os
from typing import Optional

import discord
from discord.ext import commands

# Token is provided at runtime via Railway environment variable: TOKEN
TOKEN_ENV_VAR = "TOKEN"


class BroadcastConfirmationView(discord.ui.View):
    """واجهة أزرار التأكيد والإلغاء لمدة 120 ثانية لصاحب الأمر فقط."""

    def __init__(self, author_id: int, announcement_text: str, timeout: float = 120.0):
        super().__init__(timeout=timeout)
        self.author_id = author_id
        self.announcement_text = announcement_text
        self.message: Optional[discord.Message] = None
        self.resolved = False

    def build_announcement_embed(self, guild: discord.Guild, author: discord.abc.User) -> discord.Embed:
        embed = discord.Embed(
            title="📢 إعلان من إدارة السيرفر",
            description=self.announcement_text,
            color=discord.Color.blurple(),
            timestamp=discord.utils.utcnow(),
        )
        embed.set_author(
            name=str(author),
            icon_url=author.display_avatar.url if author.display_avatar else None,
        )
        if guild.icon:
            embed.set_thumbnail(url=guild.icon.url)
        embed.set_footer(text=f"السيرفر: {guild.name}")
        return embed

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.author_id:
            await interaction.response.send_message(
                "❌ هذه الأزرار مخصصة لصاحب الأمر فقط.",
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

    @discord.ui.button(label="تأكيد الإرسال", style=discord.ButtonStyle.success, emoji="✅")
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
                "❌ يجب استخدام هذا الأمر داخل سيرفر.",
                ephemeral=True,
            )
            self.stop()
            return

        await interaction.response.edit_message(
            content="⏳ جاري إرسال النسخة الخاصة لك والبدء بإرسال الإعلان للأعضاء...",
            view=self,
        )

        announcement_embed = self.build_announcement_embed(guild, interaction.user)

        author_dm_status = "تم الإرسال بنجاح"
        try:
            await interaction.user.send(
                content="📩 نسخة من الإعلان الذي بدأت بإرساله:",
                embed=announcement_embed,
            )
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
                await member.send(embed=announcement_embed)
                success_count += 1
            except (discord.Forbidden, discord.HTTPException):
                failed_count += 1

            if index < len(targets) - 1:
                await asyncio.sleep(1.2)

        report_embed = discord.Embed(
            title="📊 تقرير إرسال الإعلان",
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
                    content="✅ اكتملت عملية الإرسال.",
                    embed=report_embed,
                    view=self,
                )
            except discord.HTTPException:
                pass
        else:
            await interaction.followup.send(embed=report_embed)

        self.stop()

    @discord.ui.button(label="إلغاء", style=discord.ButtonStyle.danger, emoji="✖️")
    async def cancel_button(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        if self.resolved:
            await interaction.response.send_message("تم التعامل مع هذا الطلب مسبقاً.", ephemeral=True)
            return

        self.resolved = True
        await self._disable_all_items()

        cancel_embed = discord.Embed(
            title="🚫 تم إلغاء الإعلان",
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
                title="⌛ انتهت مهلة التأكيد",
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

bot = commands.Bot(
    command_prefix="-",
    intents=intents,
    help_command=None,
)


@bot.event
async def on_ready() -> None:
    print(f"Logged in as {bot.user} (ID: {bot.user.id})")
    print(f"Connected to {len(bot.guilds)} guild(s).")


@bot.event
async def on_command_error(ctx: commands.Context, error: commands.CommandError) -> None:
    if isinstance(error, commands.MissingPermissions):
        await ctx.send("❌ هذا الأمر متاح للأدمن فقط (`Administrator`).")
    elif isinstance(error, commands.NoPrivateMessage):
        await ctx.send("❌ لا يمكن استخدام هذا الأمر في الرسائل الخاصة.")
    elif isinstance(error, commands.MissingRequiredArgument):
        await ctx.send("⚠️ يرجى كتابة نص الإعلان بعد الأمر، مثال: `-اعلان أهلاً بالجميع في السيرفر`")
    elif isinstance(error, commands.CommandNotFound):
        return
    else:
        print(f"Unhandled command error in '{ctx.command}': {error}")
        await ctx.send("⚠️ حدث خطأ أثناء تنفيذ الأمر.")


@bot.command(name="فحص")
@commands.guild_only()
async def check_command(ctx: commands.Context) -> None:
    """فحص حالة البوت وتأخر الاستجابة ومعلومات السيرفر."""
    guild = ctx.guild
    latency_ms = round(bot.latency * 1000)

    total_members = guild.member_count or len(guild.members)
    human_count = sum(1 for m in guild.members if not m.bot) if guild.members else None
    bot_count = sum(1 for m in guild.members if m.bot) if guild.members else None

    embed = discord.Embed(
        title="🩺 فحص حالة البوت والسيرفر",
        color=discord.Color.green(),
        timestamp=discord.utils.utcnow(),
    )
    embed.add_field(name="حالة البوت", value="متصل ويعمل ✅", inline=True)
    embed.add_field(name="سرعة الاستجابة (Ping)", value=f"{latency_ms} ms", inline=True)
    embed.add_field(name="البادئة", value="` - `", inline=True)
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
@commands.has_permissions(administrator=True)
async def announce_command(ctx: commands.Context, *, message: str) -> None:
    """معاينة إعلان بصيغة Embed مع أزرار تأكيد وإلغاء لمدة 120 ثانية."""
    cleaned_message = message.strip()
    if not cleaned_message:
        await ctx.send("⚠️ نص الإعلان فارغ. يرجى كتابة نص صحيح بعد الأمر `-اعلان`.")
        return

    view = BroadcastConfirmationView(
        author_id=ctx.author.id,
        announcement_text=cleaned_message,
        timeout=120.0,
    )
    preview_embed = view.build_announcement_embed(ctx.guild, ctx.author)
    preview_embed.title = f"🔍 معاينة الإعلان — {preview_embed.title}"
    preview_embed.add_field(
        name="ملاحظة",
        value="لديك **120 ثانية** للضغط على **تأكيد الإرسال** أو **إلغاء**.",
        inline=False,
    )

    view.message = await ctx.send(
        content=f"معاينة الإعلان بواسطة {ctx.author.mention}:",
        embed=preview_embed,
        view=view,
    )


def main() -> None:
    # Configured in Railway -> Variables -> TOKEN
    raw_token = os.getenv(TOKEN_ENV_VAR)
    token = raw_token.strip().strip('"').strip("'") if raw_token else ""
    if not token:
        raise RuntimeError(
            "Railway environment variable 'TOKEN' is missing or empty. Set TOKEN in Railway Variables."
        )
    bot.run(token)


if __name__ == "__main__":
    main()
