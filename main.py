import asyncio
import logging
import os
from pathlib import Path

import discord
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(level=logging.INFO)

intents = discord.Intents.default()
intents.members = True
intents.presences = True
intents.message_content = True


class SudanshipBot(commands.Bot):
    def __init__(self) -> None:
        super().__init__(
            command_prefix=commands.when_mentioned_or("-"),
            intents=intents,
            help_command=None,
        )

    async def setup_hook(self) -> None:
        cogs_dir = Path(__file__).parent / "cogs"
        cogs_dir.mkdir(exist_ok=True)

        for file in sorted(cogs_dir.glob("*.py")):
            if file.name.startswith("_"):
                continue
            ext_name = f"cogs.{file.stem}"
            try:
                await self.load_extension(ext_name)
                logging.info("Loaded cog: %s", ext_name)
            except Exception as exc:
                logging.error("Failed to load cog %s: %s", ext_name, exc)

    async def on_ready(self) -> None:
        assert self.user is not None
        logging.info("Logged in as %s (ID: %s)", self.user, self.user.id)


bot = SudanshipBot()


async def main() -> None:
    token = os.getenv("DISCORD_TOKEN")
    if not token:
        raise RuntimeError("DISCORD_TOKEN environment variable is missing.")
    async with bot:
        await bot.start(token)


if __name__ == "__main__":
    asyncio.run(main())
