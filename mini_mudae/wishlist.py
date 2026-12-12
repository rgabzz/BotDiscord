"""Wishlist: o jogador marca personagens e o bot avisa quando alguém dá roll nelas."""
import discord
from discord.ext import commands

from . import banco, medalhas
from .catalogo import linha_resumo
from .paginas import enviar_paginado, montar_paginas
from .util import separar_nome_serie
from .waifus import cortar

MAX_WISHLIST = 5  # vagas da wishlist sem medalha (o Ouro do Leprechaun aumenta; veja medalhas.py)
POR_PAGINA = 10


async def escolher(ctx: commands.Context, achadas: list[dict], nome: str) -> dict | None:
    """Decide qual personagem o jogador quis dizer. Se não der, explica e devolve None."""
    exatas = [a for a in achadas if a["name"].casefold() == nome.casefold()]
    if len(exatas) == 1:
        return exatas[0]
    if len(achadas) == 1:
        return achadas[0]

    candidatas = exatas or achadas
    nomes = "\n".join(f"• **{cortar(a['name'], 40)}** — {cortar(a['series'], 50)}" for a in candidatas[:5])
    exemplo = f"{ctx.clean_prefix}{ctx.invoked_with} {candidatas[0]['name']} | {candidatas[0]['series']}"
    await ctx.send(
        f"Achei mais de uma:\n{nomes}\nSeja mais específico, ex.: `{cortar(exemplo, 150)}`",
        allowed_mentions=discord.AllowedMentions.none(),
    )
    return None


async def limite_wishlist(guild_id: int, user_id: int) -> int:
    """Vagas da wishlist do jogador: o básico mais as das medalhas."""
    b = await medalhas.bonus_de(guild_id, user_id)
    return MAX_WISHLIST + b.wish_vagas


class Wishlist(commands.Cog):
    """Lista de desejos de cada jogador."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="wish", aliases=["desejar"])
    @commands.guild_only()
    async def wish(self, ctx: commands.Context, *, texto: str):
        """Põe uma personagem na sua wishlist. Uso: wish <nome> [| obra]"""
        nome, serie = separar_nome_serie(texto)
        if not nome:
            await ctx.send(f"Uso: `{ctx.clean_prefix}wish <nome> [| obra]`")
            return

        achadas, _ = await banco.buscar_catalogo(ctx.guild.id, nome, serie)
        if not achadas:
            await ctx.send("Não achei nenhuma personagem com esse nome 🔍")
            return
        p = await escolher(ctx, achadas, nome)
        if p is None:
            return

        limite = await limite_wishlist(ctx.guild.id, ctx.author.id)
        resultado = await banco.adicionar_wish(ctx.guild.id, ctx.author.id, p["id"], limite)
        if resultado == "ja_tem":
            await ctx.send(f"**{p['name']}** já está na sua wishlist.")
        elif resultado == "cheia":
            await ctx.send(
                f"Sua wishlist está cheia ({limite}). Tire alguém com `{ctx.clean_prefix}unwish <nome>` "
                f"ou ganhe mais vagas com a medalha **{medalhas.POR_ID['ouro']['nome']}** (`{ctx.clean_prefix}medalhas`)."
            )
        else:
            await ctx.send(
                f"💫 **{p['name']}** ({cortar(p['series'], 50)}) entrou na sua wishlist! "
                "Vou te marcar quando alguém der roll nela."
            )

    @commands.command(name="unwish", aliases=["wr", "wishremove"])
    @commands.guild_only()
    async def unwish(self, ctx: commands.Context, *, texto: str):
        """Tira uma personagem da sua wishlist. Uso: unwish <nome> [| obra]"""
        nome, serie = separar_nome_serie(texto)
        achadas = [
            p for p in await banco.lista_wish(ctx.guild.id, ctx.author.id)
            if nome and nome.casefold() in p["name"].casefold()
            and (not serie or serie.casefold() in p["series"].casefold())
        ]
        if not achadas:
            await ctx.send("Não achei ninguém com esse nome na sua wishlist.")
            return
        p = await escolher(ctx, achadas, nome)
        if p is None:
            return

        await banco.remover_wish(ctx.guild.id, ctx.author.id, p["id"])
        await ctx.send(f"Tirei **{p['name']}** da sua wishlist.")

    @commands.command(name="wishlist", aliases=["wl", "desejos"])
    @commands.guild_only()
    async def wishlist(self, ctx: commands.Context, membro: discord.Member = None):
        """Mostra a wishlist (sua ou de outro membro). Uso: wishlist [@membro]"""
        membro = membro or ctx.author
        personagens = await banco.lista_wish(ctx.guild.id, membro.id)
        if not personagens:
            await ctx.send(
                f"{membro.display_name} ainda não tem ninguém na wishlist.",
                allowed_mentions=discord.AllowedMentions.none(),
            )
            return

        emoji = banco.emoji_moeda(ctx.guild.id)
        limite = await limite_wishlist(ctx.guild.id, membro.id)
        itens = [linha_resumo(p, ctx.guild, emoji) for p in personagens]

        def criar_embed(texto: str, pagina: int, total_paginas: int) -> discord.Embed:
            embed = discord.Embed(
                title=f"💫 Wishlist de {membro.display_name} ({len(personagens)}/{limite})",
                description=texto,
                color=discord.Color.purple(),
            )
            embed.set_footer(text=f"Página {pagina}/{total_paginas}")
            return embed

        await enviar_paginado(ctx, montar_paginas(itens, POR_PAGINA, criar_embed))


async def setup(bot: commands.Bot):
    await bot.add_cog(Wishlist(bot))
