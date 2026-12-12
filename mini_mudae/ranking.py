import discord
from discord.ext import commands

from . import banco
from .paginas import enviar_paginado, montar_paginas

POR_PAGINA = 10
MAX_NO_RANKING = 100  # quantos jogadores aparecem (a sua posição sempre aparece no rodapé)

MODOS = {
    "valor": "valor", "ouro": "valor", "total": "valor",
    "quantidade": "quantidade", "qtd": "quantidade", "waifus": "quantidade", "q": "quantidade",
}
MEDALHAS = {1: "🥇", 2: "🥈", 3: "🥉"}


class Ranking(commands.Cog):
    """Ranking dos maiores harens do servidor."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="top", aliases=["ranking"])
    @commands.guild_only()
    async def top(self, ctx: commands.Context, modo: str = "valor"):
        """Ranking do servidor. Uso: top [valor | quantidade]"""
        criterio = MODOS.get(modo.casefold())
        if criterio is None:
            await ctx.send(f"Use `{ctx.clean_prefix}top valor` ou `{ctx.clean_prefix}top quantidade`.")
            return

        linhas = await banco.ranking_servidor(ctx.guild.id, criterio)
        if not linhas:
            await ctx.send("Ninguém tem waifus neste servidor ainda. Use `$w` pra começar! 🎲")
            return

        emoji = banco.emoji_moeda(ctx.guild.id)
        minha_pos = next((i for i, (uid, _, _) in enumerate(linhas, 1) if uid == ctx.author.id), None)

        itens = []
        for pos, (user_id, qtd, total) in enumerate(linhas[:MAX_NO_RANKING], 1):
            membro = ctx.guild.get_member(user_id)
            nome = discord.utils.escape_markdown(membro.display_name) if membro else f"<@{user_id}>"
            marca = MEDALHAS.get(pos, f"`{pos:>2}.`")
            waifus = f"{qtd} waifu" + ("" if qtd == 1 else "s")
            if criterio == "valor":
                detalhe = f"{emoji} **{total}** • {waifus}"
            else:
                detalhe = f"**{waifus}** • {emoji} {total}"
            itens.append(f"{marca} **{nome}** — {detalhe}")

        titulo_criterio = "valor total" if criterio == "valor" else "quantidade de waifus"
        rodape_pos = f"Sua posição: #{minha_pos}" if minha_pos else "Você ainda não está no ranking"

        def criar_embed(texto: str, pagina: int, total_paginas: int) -> discord.Embed:
            embed = discord.Embed(
                title="🏆 Ranking do servidor",
                description=f"Ordenado por **{titulo_criterio}**\n\n{texto}",
                color=discord.Color.gold(),
            )
            embed.set_footer(text=f"Página {pagina}/{total_paginas} • {rodape_pos}")
            return embed

        await enviar_paginado(ctx, montar_paginas(itens, POR_PAGINA, criar_embed))


async def setup(bot: commands.Bot):
    await bot.add_cog(Ranking(bot))
