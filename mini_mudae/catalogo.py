import discord
from discord.ext import commands

from . import banco
from .paginas import enviar_paginado, montar_paginas
from .util import separar_nome_serie
from .waifus import calcular_nota_valor, cortar, raridade_por_rank

POR_PAGINA = 10
TOP_CARAS = 100


def nome_do_dono(guild: discord.Guild, owner_id) -> str:
    """'livre' se ninguém pegou; senão o nome de quem pegou (ou a menção, se não estiver em cache)."""
    if owner_id is None:
        return "livre"
    membro = guild.get_member(owner_id)
    return membro.display_name if membro else f"<@{owner_id}>"


def dados_do_catalogo(p: dict):
    """(nota, valor, raridade) de uma personagem do catálogo. Sem ranking ainda: (None, None, None)."""
    if not p["rank"]:
        return None, None, None
    nota, valor = calcular_nota_valor(p["rank"], p["id"])
    return nota, valor, raridade_por_rank(p["rank"])


def linha_resumo(p: dict, guild: discord.Guild, emoji: str, mostrar_serie: bool = True) -> str:
    """Uma linha com nome, rank, nota, valor e dono (ou 'livre')."""
    nota, valor, _ = dados_do_catalogo(p)
    partes = [f"**{cortar(p['name'], 40)}**"]
    if mostrar_serie:
        partes[0] += f" — {cortar(p['series'], 40)}"
    partes.append(f"#{p['rank']}" if p["rank"] else "sem rank")
    if nota is not None:
        partes.append(f"⭐ {nota}")
        partes.append(f"{emoji} {valor}")
    dono = nome_do_dono(guild, p["owner_id"])
    partes.append("✅ livre" if p["owner_id"] is None else f"💖 {dono}")
    return " • ".join(partes)


class Catalogo(commands.Cog):
    """Consulta o catálogo de personagens: por nome ($buscar) e por obra ($serie)."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="buscar", aliases=["im", "busca", "procurar"])
    @commands.guild_only()
    async def buscar(self, ctx: commands.Context, *, texto: str):
        """Procura uma personagem no catálogo e mostra rank, nota, valor e dono.
        Uso: buscar <nome>  ou  buscar <nome> | <obra>"""
        nome, serie = separar_nome_serie(texto)
        if not nome:
            await ctx.send(f"Escreva o nome da personagem. Ex.: `{ctx.clean_prefix}buscar Rem`")
            return

        achadas, mais = await banco.buscar_catalogo(ctx.guild.id, nome, serie)

        if not achadas:
            await ctx.send(f"Não achei nenhuma personagem parecida com **{discord.utils.escape_markdown(nome)}** 🔍")
            return

        emoji = banco.emoji_moeda(ctx.guild.id)

        # Uma só (ou uma com o nome exato): mostra a ficha completa
        exatas = [a for a in achadas if a["name"].casefold() == nome.casefold()]
        unica = achadas[0] if len(achadas) == 1 else (exatas[0] if len(exatas) == 1 else None)
        if unica:
            nota, valor, raridade = dados_do_catalogo(unica)
            embed = discord.Embed(
                title=unica["name"],
                description=unica["series"],
                color=discord.Color(raridade["cor"]) if raridade else discord.Color.light_grey(),
            )
            embed.add_field(
                name="Ranking",
                value=f"#{unica['rank']}" if unica["rank"] else "—",
                inline=True,
            )
            if raridade:
                embed.add_field(name="Raridade", value=f"{raridade['emoji']} {raridade['nome']}", inline=True)
            embed.add_field(name="Nota", value=f"⭐ {nota}/10" if nota is not None else "—", inline=True)
            embed.add_field(name="Valor", value=f"{emoji} {valor} ouro" if valor is not None else "—", inline=True)
            embed.add_field(name="Favoritos", value=f"❤️ {unica['favoritos']}", inline=True)
            if unica["owner_id"] is None:
                embed.add_field(name="Dono", value="✅ Livre", inline=True)
            else:
                embed.add_field(name="Dono", value=f"💖 {nome_do_dono(ctx.guild, unica['owner_id'])}", inline=True)
            embed.set_image(url=unica["image"])
            if len(achadas) > 1 or mais:
                embed.set_footer(
                    text=f"Existem outras parecidas. Use `{ctx.clean_prefix}buscar nome | obra` pra filtrar."
                )
            await ctx.send(embed=embed)
            return

        # Várias: lista resumida
        linhas = [linha_resumo(p, ctx.guild, emoji) for p in achadas]
        embed = discord.Embed(
            title=f"🔍 Resultados para “{cortar(nome, 60)}”",
            description="\n".join(linhas),
            color=discord.Color.blurple(),
        )
        if mais:
            embed.set_footer(
                text=f"Mostrando as {len(achadas)} primeiras. Refine com `{ctx.clean_prefix}buscar nome | obra`."
            )
        await ctx.send(embed=embed)

    @commands.command(name="serie", aliases=["ima", "obra"])
    @commands.guild_only()
    async def serie(self, ctx: commands.Context, *, obra: str):
        """Lista as personagens de uma obra, com rank, nota, valor e dono. Uso: serie <obra>"""
        obra = obra.strip()
        obras, mais = await banco.buscar_series(obra)

        if not obras:
            await ctx.send(f"Não achei nenhuma obra parecida com **{discord.utils.escape_markdown(obra)}** 🔍")
            return

        # Decide qual obra é: nome exato, ou a única encontrada
        exatas = [o for o in obras if o[0].casefold() == obra.casefold()]
        if len(exatas) == 1:
            escolhida = exatas[0][0]
        elif len(obras) == 1:
            escolhida = obras[0][0]
        else:
            opcoes = "\n".join(f"• **{cortar(nome, 60)}** ({qtd} personagens)" for nome, qtd in obras)
            extra = "\n... e mais obras parecidas" if mais else ""
            await ctx.send(
                f"Achei mais de uma obra:\n{opcoes}{extra}\n"
                f"Escreva o nome completo, ex.: `{ctx.clean_prefix}serie {cortar(obras[0][0], 100)}`"
            )
            return

        personagens = await banco.personagens_da_serie(ctx.guild.id, escolhida)
        emoji = banco.emoji_moeda(ctx.guild.id)
        com_dono = sum(1 for p in personagens if p["owner_id"] is not None)
        resumo = f"{len(personagens)} personagens • 💖 {com_dono} com dono • ✅ {len(personagens) - com_dono} livres\n\n"

        itens = [linha_resumo(p, ctx.guild, emoji, mostrar_serie=False) for p in personagens]

        def criar_embed(texto: str, pagina: int, total_paginas: int) -> discord.Embed:
            embed = discord.Embed(title=cortar(escolhida, 250), description=resumo + texto, color=discord.Color.blurple())
            if personagens and personagens[0]["image"]:
                embed.set_thumbnail(url=personagens[0]["image"])
            embed.set_footer(text=f"Página {pagina}/{total_paginas}")
            return embed

        await enviar_paginado(ctx, montar_paginas(itens, POR_PAGINA, criar_embed))


    @commands.command(name="caras", aliases=["top100", "maiscaras"])
    @commands.guild_only()
    async def caras(self, ctx: commands.Context):
        """Mostra as 100 personagens mais valiosas do banco e quem é dono de cada uma."""
        personagens = await banco.mais_caras(ctx.guild.id, TOP_CARAS)
        if not personagens:
            await ctx.send("O catálogo ainda não tem ranking 🛠️")
            return

        emoji = banco.emoji_moeda(ctx.guild.id)
        itens = [linha_resumo(p, ctx.guild, emoji) for p in personagens]

        def criar_embed(texto: str, pagina: int, total_paginas: int) -> discord.Embed:
            embed = discord.Embed(
                title=f"💎 Top {len(personagens)} waifus mais caras",
                description=texto,
                color=discord.Color.gold(),
            )
            embed.set_footer(text=f"Página {pagina}/{total_paginas}")
            return embed

        await enviar_paginado(ctx, montar_paginas(itens, POR_PAGINA, criar_embed))


async def setup(bot: commands.Bot):
    await bot.add_cog(Catalogo(bot))
