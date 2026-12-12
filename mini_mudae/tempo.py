import asyncio
import time

import discord
from discord.ext import commands

from . import banco


def formatar_duracao(segundos: int) -> str:
    segundos = max(0, int(segundos))
    horas, resto = divmod(segundos, 3600)
    minutos, segs = divmod(resto, 60)
    if horas:
        return f"{horas} h {minutos} min"
    if minutos:
        return f"{minutos} min {segs} s"
    return f"{segs} s"


class Tempo(commands.Cog):
    """Mostra os tempos de espera do jogo."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="tu", aliases=["ru", "mu", "tempo"])
    @commands.guild_only()
    async def tu(self, ctx: commands.Context, membro: discord.Member = None):
        """Mostra quando você pode dar claim de novo e quantos rolls ainda tem. Uso: tu [@membro]"""
        membro = membro or ctx.author
        agora = int(time.time())

        liberado_em, (restantes, reseta_em), recargas = await asyncio.gather(
            banco.proximo_claim(ctx.guild.id, membro.id),
            banco.rolls_info(ctx.guild.id, membro.id),
            banco.recargas(ctx.guild.id, membro.id),
        )
        if liberado_em <= agora:
            claim = "✅ **Disponível agora!**"
        else:
            claim = f"⏳ Daqui a **{formatar_duracao(liberado_em - agora)}** (às <t:{liberado_em}:t>)"

        if reseta_em > agora:
            rolls = (
                f"🎲 **{restantes}/{banco.MAX_ROLLS}** restantes — "
                f"resetam em **{formatar_duracao(reseta_em - agora)}**"
            )
        else:
            rolls = f"🎲 **{banco.MAX_ROLLS}/{banco.MAX_ROLLS}** disponíveis"

        embed = discord.Embed(title=f"⏱️ {membro.display_name}", color=discord.Color.green())
        embed.add_field(name="💖 Claim", value=claim, inline=False)
        embed.add_field(name="Rolls", value=rolls, inline=False)
        embed.add_field(name="🔄 Recargas de rolls", value=f"**{recargas}** (use `{ctx.clean_prefix}rolls`)", inline=False)
        await ctx.send(embed=embed)

    @commands.command(name="rolls", aliases=["recarregar", "recarga"])
    @commands.guild_only()
    async def rolls(self, ctx: commands.Context):
        """Gasta 1 recarga pra voltar aos 10 rolls (só quando os rolls acabaram)."""
        p = ctx.clean_prefix
        situacao, n = await banco.usar_recarga(ctx.guild.id, ctx.author.id)

        if situacao == "ok":
            await ctx.send(
                f"🔄 **Rolls recarregados!** Você tem **{banco.MAX_ROLLS}/{banco.MAX_ROLLS}** de novo. "
                f"Recargas que sobraram: **{n}**."
            )
        elif situacao == "ainda_tem":
            recargas = await banco.recargas(ctx.guild.id, ctx.author.id)
            await ctx.send(
                f"🎲 Você ainda tem **{n}** rolls. A recarga só pode ser usada quando eles acabarem "
                f"(você tem **{recargas}** recarga(s) guardada(s))."
            )
        else:  # sem_recarga
            _, reseta_em = await banco.rolls_info(ctx.guild.id, ctx.author.id)
            await ctx.send(
                f"😕 Você está sem rolls e sem recargas. Seus rolls voltam sozinhos <t:{reseta_em}:R>.\n"
                f"Ganhe recargas vencendo um **{p}desafio** ou ficando entre os que mais causaram dano "
                f"num **{p}boss** derrotado."
            )


async def setup(bot: commands.Bot):
    await bot.add_cog(Tempo(bot))
