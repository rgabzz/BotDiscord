import asyncio
import random

from discord.ext import commands


class Basico(commands.Cog):
    """Comandos básicos: ping, dado e lembrete."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="ping")
    async def ping(self, ctx: commands.Context):
        await ctx.send(f"Pong! 🏓 {round(self.bot.latency * 1000)}ms")

    @commands.command(name="dado")
    async def dado(self, ctx: commands.Context, lados: int = 6):
        if not 2 <= lados <= 1000:
            await ctx.send("Use um número de lados entre 2 e 1000.")
            return

        await ctx.send(f"🎲 Deu **{random.randint(1, lados)}** (d{lados})")

    @commands.command(name="lembrete")
    async def lembrete(self, ctx: commands.Context, minutos: int, *, mensagem: str):
        if not 1 <= minutos <= 1440:
            await ctx.send("Use entre 1 e 1440 minutos.")
            return

        await ctx.send(f"⏰ Fechou! Te lembro em {minutos} min.")
        await asyncio.sleep(minutos * 60)
        await ctx.send(f"{ctx.author.mention} ⏰ Lembrete: {mensagem}")


async def setup(bot: commands.Bot):
    await bot.add_cog(Basico(bot))
