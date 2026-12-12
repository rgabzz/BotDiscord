import asyncio
import time

import discord
from discord.ext import commands

from . import banco, medalhas
from .waifus import MIN_COOLDOWN_CLAIM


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

        b = await medalhas.bonus_de(ctx.guild.id, membro.id)
        maximo = banco.MAX_ROLLS + b.rolls_extra
        cooldown = max(MIN_COOLDOWN_CLAIM, banco.COOLDOWN_CLAIM - b.claim_reducao)
        liberado_em, (restantes, reseta_em), recargas = await asyncio.gather(
            banco.proximo_claim(ctx.guild.id, membro.id, cooldown),
            banco.rolls_info(ctx.guild.id, membro.id, maximo),
            banco.recargas(ctx.guild.id, membro.id),
        )
        if liberado_em <= agora:
            claim = "✅ **Disponível agora!**"
        else:
            claim = f"⏳ Daqui a **{formatar_duracao(liberado_em - agora)}** (às <t:{liberado_em}:t>)"

        if reseta_em > agora:
            rolls = (
                f"🎲 **{restantes}/{maximo}** restantes — "
                f"resetam em **{formatar_duracao(reseta_em - agora)}**"
            )
        else:
            rolls = f"🎲 **{maximo}/{maximo}** disponíveis"

        embed = discord.Embed(title=f"⏱️ {membro.display_name}", color=discord.Color.green())
        embed.add_field(name="💖 Claim", value=claim, inline=False)
        embed.add_field(name="Rolls", value=rolls, inline=False)
        embed.add_field(name="🔄 Recargas de rolls", value=f"**{recargas}** (use `{ctx.clean_prefix}rolls`)", inline=False)
        if b.claims_extra:
            extras = await banco.claims_extra_restantes(ctx.guild.id, membro.id, b.claims_extra)
            embed.add_field(name="💚 Claims extras", value=f"**{extras}/{b.claims_extra}** (a cada 24 h)", inline=True)
        if b.busca_usos:
            alvo, usos, _ = await banco.busca_info(ctx.guild.id, membro.id, b.busca_usos)
            armado = " • 🔮 **armado!**" if alvo else ""
            embed.add_field(name="🔮 Rolls garantidos", value=f"**{usos}/{b.busca_usos}**{armado}", inline=True)
        if b.reset_cooldown is not None:
            embed.add_field(name="🔄 Renovar", value=f"`{ctx.clean_prefix}renovar` a cada {b.reset_cooldown // 3600} h", inline=True)
        await ctx.send(embed=embed)

    @commands.command(name="rolls", aliases=["recarregar", "recarga"])
    @commands.guild_only()
    async def rolls(self, ctx: commands.Context):
        """Gasta 1 recarga pra voltar ao máximo de rolls (só quando os rolls acabaram)."""
        p = ctx.clean_prefix
        b = await medalhas.bonus_de(ctx.guild.id, ctx.author.id)
        maximo = banco.MAX_ROLLS + b.rolls_extra
        situacao, n = await banco.usar_recarga(ctx.guild.id, ctx.author.id, maximo)

        if situacao == "ok":
            await ctx.send(
                f"🔄 **Rolls recarregados!** Você tem **{maximo}/{maximo}** de novo. "
                f"Recargas que sobraram: **{n}**."
            )
        elif situacao == "ainda_tem":
            recargas = await banco.recargas(ctx.guild.id, ctx.author.id)
            await ctx.send(
                f"🎲 Você ainda tem **{n}** rolls. A recarga só pode ser usada quando eles acabarem "
                f"(você tem **{recargas}** recarga(s) guardada(s))."
            )
        else:  # sem_recarga
            _, reseta_em = await banco.rolls_info(ctx.guild.id, ctx.author.id, maximo)
            await ctx.send(
                f"😕 Você está sem rolls e sem recargas. Seus rolls voltam sozinhos <t:{reseta_em}:R>.\n"
                f"Ganhe recargas vencendo um **{p}desafio** ou ficando entre os que mais causaram dano "
                f"num **{p}boss** derrotado."
            )


async def setup(bot: commands.Bot):
    await bot.add_cog(Tempo(bot))
