import asyncio
import time

import discord
from discord.ext import commands

from . import banco, medalhas
from .util import emoji_valido, id_emoji_custom
from .waifus import MIN_COOLDOWN_CLAIM


class Economia(commands.Cog):
    """Ouro: saldo, daily, venda de waifus e emoji da moeda."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="saldo", aliases=["k", "kakera", "ouro", "esmeraldas", "perfil"])
    @commands.guild_only()
    async def saldo(self, ctx: commands.Context):
        """Mostra seu ouro, sua coleção e quando pode pegar outra waifu."""
        b = await medalhas.bonus_de(ctx.guild.id, ctx.author.id)
        cooldown = max(MIN_COOLDOWN_CLAIM, banco.COOLDOWN_CLAIM - b.claim_reducao)
        ouro, (qtd, total), liberado_em, niveis = await asyncio.gather(
            banco.saldo(ctx.guild.id, ctx.author.id),
            banco.resumo(ctx.guild.id, ctx.author.id),
            banco.proximo_claim(ctx.guild.id, ctx.author.id, cooldown),
            banco.medalhas_do_jogador(ctx.guild.id, ctx.author.id),
        )
        emoji = banco.emoji_moeda(ctx.guild.id)

        if liberado_em <= int(time.time()):
            status = "✅ Disponível agora"
        else:
            status = f"⏳ <t:{liberado_em}:R>"

        embed = discord.Embed(title=f"Perfil de {ctx.author.display_name}", color=discord.Color.green())
        embed.add_field(name="Ouro", value=f"{emoji} {ouro}", inline=True)
        embed.add_field(name="Waifus", value=f"{qtd} (valor total: {total})", inline=True)
        embed.add_field(name="Próximo claim", value=status, inline=False)
        if niveis:
            linha = " ".join(f"{m['emoji']}{niveis[m['id']]}" for m in medalhas.MEDALHAS if m["id"] in niveis)
            embed.add_field(name="🍀 Medalhas", value=linha, inline=False)
        await ctx.send(embed=embed)

    @commands.command(name="vender", aliases=["divorce", "sell"])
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
        emoji = banco.emoji_moeda(ctx.guild.id)
        await ctx.send(
            f"💰 Você vendeu **{nome_waifu}** por {emoji} **{valor}** de ouro. "
            f"Saldo: **{novo_saldo}**."
        )

    @commands.command(name="daily", aliases=["dk", "diario"])
    @commands.guild_only()
    async def daily(self, ctx: commands.Context):
        """Pega o seu ouro diário (1 vez a cada 24 horas). Normalmente 100, mas pode vir de 125 até 2000."""
        b = await medalhas.bonus_de(ctx.guild.id, ctx.author.id)
        quantia, base = medalhas.sortear_daily(b)
        ok, novo_saldo, proximo = await banco.resgatar_daily(ctx.guild.id, ctx.author.id, quantia)
        if not ok:
            await ctx.send(f"⏳ Você já pegou seu ouro diário. Volte <t:{proximo}:R>.")
            return
        emoji = banco.emoji_moeda(ctx.guild.id)
        if base >= medalhas.DAILY_RARO_MIN:
            sorte = "🎰 **JACKPOT!** "
        elif base > medalhas.DAILY_BASE:
            sorte = "🍀 **Sorte grande!** "
        else:
            sorte = ""
        await ctx.send(
            f"{sorte}{emoji} Você recebeu **{quantia}** de ouro! "
            f"Saldo: **{novo_saldo}**. Próximo daily <t:{proximo}:R>."
        )

    @commands.command(name="emoji", aliases=["emojiouro"])
    @commands.guild_only()
    async def emoji(self, ctx: commands.Context, valor: str = None):
        """Mostra ou troca o emoji do ouro neste servidor. Uso: emoji [<emoji> | padrao]"""
        atual = banco.emoji_moeda(ctx.guild.id)
        if valor is None:
            await ctx.send(
                f"O emoji do ouro aqui é {atual}\n"
                f"Quem tem *Gerenciar Servidor* pode trocar com `{ctx.clean_prefix}emoji <emoji>` "
                f"ou voltar ao padrão com `{ctx.clean_prefix}emoji padrao`."
            )
            return

        if not ctx.author.guild_permissions.manage_guild:
            await ctx.send("Só quem tem a permissão *Gerenciar Servidor* pode trocar o emoji do ouro.")
            return

        if valor.casefold() in ("padrao", "padrão", "reset"):
            await banco.definir_emoji(ctx.guild.id, None)
            await ctx.send(f"✅ Emoji do ouro voltou ao padrão: {banco.emoji_moeda(ctx.guild.id)}")
            return

        if not emoji_valido(valor):
            await ctx.send(
                "Não entendi esse emoji 🤔 Mande um emoji (ex.: 🪙) ou um emoji personalizado "
                "do servidor (ex.: `<:ouro:123456789012345678>`)."
            )
            return

        # Emoji personalizado só aparece se o bot o enxergar (ele precisa estar num servidor com o emoji)
        id_custom = id_emoji_custom(valor)
        if id_custom is not None and self.bot.get_emoji(id_custom) is None:
            await ctx.send(
                "Eu não consigo usar esse emoji: ele precisa estar em um servidor onde eu também estou."
            )
            return

        await banco.definir_emoji(ctx.guild.id, valor.strip())
        await ctx.send(f"✅ Emoji do ouro atualizado: {valor.strip()}")


async def setup(bot: commands.Bot):
    await bot.add_cog(Economia(bot))
