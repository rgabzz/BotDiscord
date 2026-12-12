import time

import discord
from discord.ext import commands

from . import banco


class Economia(commands.Cog):
    """Esmeraldas: saldo e venda de waifus."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="saldo", aliases=["esmeraldas", "perfil"])
    @commands.guild_only()
    async def saldo(self, ctx: commands.Context):
        """Mostra suas esmeraldas, sua coleção e quando pode pegar outra waifu."""
        esmeraldas = await banco.saldo(ctx.guild.id, ctx.author.id)
        qtd, total = await banco.resumo(ctx.guild.id, ctx.author.id)
        liberado_em = await banco.proximo_claim(ctx.guild.id, ctx.author.id)

        if liberado_em <= int(time.time()):
            status = "✅ Disponível agora"
        else:
            status = f"⏳ <t:{liberado_em}:R>"

        embed = discord.Embed(title=f"Perfil de {ctx.author.display_name}", color=discord.Color.green())
        embed.add_field(name="Esmeraldas", value=f"{banco.EMOJI_ESMERALDA} {esmeraldas}", inline=True)
        embed.add_field(name="Waifus", value=f"{qtd} (valor total: {total})", inline=True)
        embed.add_field(name="Próximo claim", value=status, inline=False)
        await ctx.send(embed=embed)

    @commands.command(name="vender", aliases=["sell"])
    @commands.guild_only()
    async def vender(self, ctx: commands.Context, *, nome: str):
        """Vende uma waifu sua pelo valor dela. Uso: vender <nome>"""
        achadas = await banco.buscar_waifus(ctx.guild.id, ctx.author.id, nome)

        if not achadas:
            await ctx.send("Você não tem nenhuma waifu com esse nome.")
            return

        # Se o nome bater exatamente com uma delas, usa essa
        exatas = [a for a in achadas if a[1].casefold() == nome.casefold()]
        if len(exatas) == 1:
            achadas = exatas

        if len(achadas) > 1:
            nomes = ", ".join(f"**{n}**" for _, n, _ in achadas[:5])
            await ctx.send(f"Achei mais de uma: {nomes}. Escreva o nome com mais detalhes.")
            return

        character_id, nome_waifu, _ = achadas[0]
        valor = await banco.vender_waifu(ctx.guild.id, ctx.author.id, character_id)
        novo_saldo = await banco.saldo(ctx.guild.id, ctx.author.id)
        await ctx.send(
            f"💰 Você vendeu **{nome_waifu}** por {banco.EMOJI_ESMERALDA} **{valor}** esmeraldas. "
            f"Saldo: **{novo_saldo}**."
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(Economia(bot))
