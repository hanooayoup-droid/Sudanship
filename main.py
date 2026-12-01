discord.HTTPException):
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

