import asyncio

import discord
from discord.ext import commands

from . import banco
from .paginas import enviar_paginado, montar_paginas
from .util import parse_cor
from .waifus import cortar, raridade_por_rank

POR_PAGINA = 10
MAX_NOME = 50
MAX_DESCRICAO = 300


async def escolher_waifu(ctx: commands.Context, nome: str):
    """Acha uma waifu do jogador pelo nome. Devolve (character_id, nome, valor) ou None
    (e já avisa o jogador quando não achou ou quando o nome serve pra mais de uma)."""
    achadas = await banco.buscar_waifus(ctx.guild.id, ctx.author.id, nome)

    if not achadas:
        await ctx.send("Você não tem nenhuma waifu com esse nome.")
        return None

    # Se o nome bater exatamente com uma delas, usa essa
    exatas = [a for a in achadas if a[1].casefold() == nome.casefold()]
    if len(exatas) == 1:
        return exatas[0]

    if len(achadas) > 1:
        nomes = ", ".join(f"**{n}**" for _, n, _ in achadas[:5])
        await ctx.send(f"Achei mais de uma: {nomes}. Escreva o nome com mais detalhes.")
        return None
    return achadas[0]


def paginas_da_colecao(membro: discord.Member, linhas: list, perfil: dict, emoji: str) -> list[discord.Embed]:
    """Monta as páginas da coleção já com o perfil (nome, descrição, cor e foto) do harem."""
    total = sum(l[3] for l in linhas)
    cor = discord.Color(perfil["cor"]) if perfil["cor"] is not None else discord.Color.pink()
    titulo = perfil["nome"] or f"Coleção de {membro.display_name}"

    cabecalho = ""
    if perfil["descricao"]:
        cabecalho += f"{perfil['descricao']}\n\n"
    cabecalho += f"{emoji} Valor total: **{total}** ouro\n\n"

    itens = [
        f"**{cortar(nome, 40)}** — {cortar(serie, 40)} • ⭐ {nota} • {emoji} {valor}"
        for nome, serie, nota, valor in linhas
    ]

    def criar_embed(texto: str, pagina: int, total_paginas: int) -> discord.Embed:
        embed = discord.Embed(title=titulo, description=cabecalho + texto, color=cor)
        if perfil["nome"]:
            embed.set_author(name=membro.display_name, icon_url=membro.display_avatar.url)
        if perfil["fav_imagem"]:
            embed.set_thumbnail(url=perfil["fav_imagem"])
        embed.set_footer(text=f"Página {pagina}/{total_paginas} • {len(linhas)} waifu" + ("" if len(linhas) == 1 else "s"))
        return embed

    return montar_paginas(itens, POR_PAGINA, criar_embed)


class Harem(commands.Cog):
    """Coleção de waifus, perfil do harem e ficha de cada waifu."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    # ---------- Coleção ----------
    @commands.group(name="harem", aliases=["colecao", "mm"], invoke_without_command=True)
    @commands.guild_only()
    async def harem(self, ctx: commands.Context, membro: discord.Member = None):
        """Mostra o harem (coleção). Uso: harem [@membro]
        Personalize o seu com: harem nome | cor | descricao | foto | limpar"""
        membro = membro or ctx.author
        linhas, perfil = await asyncio.gather(
            banco.lista_colecao(ctx.guild.id, membro.id),
            banco.perfil_harem(ctx.guild.id, membro.id),
        )

        if not linhas:
            await ctx.send(f"{membro.display_name} ainda não tem nenhuma waifu.")
            return

        emoji = banco.emoji_moeda(ctx.guild.id)
        await enviar_paginado(ctx, paginas_da_colecao(membro, linhas, perfil, emoji))

    # ---------- Perfil do harem ----------
    @harem.command(name="nome")
    @commands.guild_only()
    async def harem_nome(self, ctx: commands.Context, *, texto: str):
        """Muda o nome do seu harem. Uso: harem nome <texto>"""
        texto = texto.strip()
        if len(texto) > MAX_NOME:
            await ctx.send(f"O nome pode ter no máximo {MAX_NOME} caracteres (o seu tem {len(texto)}).")
            return
        await banco.definir_perfil(ctx.guild.id, ctx.author.id, "harem_nome", texto)
        await ctx.send(f"✅ Seu harem agora se chama **{discord.utils.escape_markdown(texto)}**.")

    @harem.command(name="cor")
    @commands.guild_only()
    async def harem_cor(self, ctx: commands.Context, cor: str):
        """Muda a cor do embed do seu harem. Uso: harem cor <#hex>  (ex.: harem cor #ff66aa)"""
        valor = parse_cor(cor)
        if valor is None:
            await ctx.send("Não entendi essa cor 🎨 Use o formato hex, por exemplo `#ff66aa`.")
            return
        await banco.definir_perfil(ctx.guild.id, ctx.author.id, "harem_cor", valor)
        embed = discord.Embed(
            description=f"🎨 Cor do seu harem atualizada para `#{valor:06x}`.",
            color=discord.Color(valor),
        )
        await ctx.send(embed=embed)

    @harem.command(name="descricao", aliases=["desc", "bio"])
    @commands.guild_only()
    async def harem_descricao(self, ctx: commands.Context, *, texto: str):
        """Muda a descrição do seu harem. Uso: harem descricao <texto>"""
        texto = texto.strip()
        if len(texto) > MAX_DESCRICAO:
            await ctx.send(
                f"A descrição pode ter no máximo {MAX_DESCRICAO} caracteres (a sua tem {len(texto)})."
            )
            return
        await banco.definir_perfil(ctx.guild.id, ctx.author.id, "harem_descricao", texto)
        await ctx.send("✅ Descrição do seu harem atualizada.")

    @harem.command(name="foto", aliases=["favorita", "thumb"])
    @commands.guild_only()
    async def harem_foto(self, ctx: commands.Context, *, nome: str):
        """Escolhe uma waifu sua como foto do perfil do harem. Uso: harem foto <nome da waifu>"""
        escolhida = await escolher_waifu(ctx, nome)
        if not escolhida:
            return
        character_id, nome_waifu, _ = escolhida
        await banco.definir_perfil(ctx.guild.id, ctx.author.id, "harem_favorita", character_id)

        ficha = await banco.ficha_waifu(ctx.guild.id, ctx.author.id, character_id)
        embed = discord.Embed(
            description=f"💖 **{nome_waifu}** agora é a foto do seu harem.",
            color=discord.Color.pink(),
        )
        if ficha:
            embed.set_thumbnail(url=ficha["image"])
        await ctx.send(embed=embed)

    @harem.command(name="limpar", aliases=["reset"])
    @commands.guild_only()
    async def harem_limpar(self, ctx: commands.Context):
        """Apaga o nome, a descrição, a cor e a foto do seu harem."""
        await banco.limpar_perfil(ctx.guild.id, ctx.author.id)
        await ctx.send("🧹 Perfil do seu harem voltou ao padrão.")

    # ---------- Ficha de uma waifu ----------
    @commands.command(name="ver", aliases=["ficha"])
    @commands.guild_only()
    async def ver(self, ctx: commands.Context, *, nome: str):
        """Mostra a ficha de uma waifu sua, com imagem grande. Uso: ver <nome>"""
        escolhida = await escolher_waifu(ctx, nome)
        if not escolhida:
            return

        ficha = await banco.ficha_waifu(ctx.guild.id, ctx.author.id, escolhida[0])
        if not ficha:  # vendida no meio do caminho
            await ctx.send("Essa waifu não é mais sua.")
            return

        emoji = banco.emoji_moeda(ctx.guild.id)
        raridade = raridade_por_rank(ficha["rank"]) if ficha["rank"] else None
        cor = discord.Color(raridade["cor"]) if raridade else discord.Color.pink()

        embed = discord.Embed(title=ficha["name"], description=ficha["series"], color=cor)
        if raridade:
            embed.add_field(name="Raridade", value=f"{raridade['emoji']} {raridade['nome']}", inline=True)
        embed.add_field(name="Nota", value=f"⭐ {ficha['nota']}/10", inline=True)
        embed.add_field(name="Valor", value=f"{emoji} {ficha['valor']} ouro", inline=True)
        if ficha["rank"]:
            embed.add_field(name="Ranking", value=f"#{ficha['rank']}", inline=True)
        if ficha["favoritos"] is not None:
            embed.add_field(name="Favoritos", value=f"❤️ {ficha['favoritos']}", inline=True)
        embed.set_image(url=ficha["image"])
        embed.set_footer(text=f"💖 Do harem de {ctx.author.display_name}")
        await ctx.send(embed=embed)


async def setup(bot: commands.Bot):
    await bot.add_cog(Harem(bot))
