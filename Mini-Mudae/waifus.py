import random
import sqlite3
import time

import aiohttp
import discord
from discord.ext import commands

import banco

ANILIST_URL = "https://graphql.anilist.co"
POR_PAGINA = 50
PAGINAS = 40  # sorteia entre as ~2000 personagens mais favoritadas
TOTAL_RANK = PAGINAS * POR_PAGINA

QUERY = """
query ($page: Int, $porPagina: Int) {
  Page(page: $page, perPage: $porPagina) {
    characters(sort: FAVOURITES_DESC) {
      id
      gender
      favourites
      name { full }
      image { large }
      media(perPage: 1) { nodes { title { romaji } } }
    }
  }
}
"""


def calcular_nota_valor(rank: int):
    """Quanto mais popular no AniList (rank menor), maior a nota e o valor.
    Nota vai de 1.0 a 10.0 e o valor de 10 a 1000 esmeraldas."""
    posicao = (rank - 1) / (TOTAL_RANK - 1)  # 0 = mais popular, 1 = menos popular
    nota = round(10 - 9 * posicao ** 0.75, 1)
    valor = round(nota ** 2) * 10
    return nota, valor


def cortar(texto: str, limite: int) -> str:
    return texto if len(texto) <= limite else texto[: limite - 1] + "…"


# ---------- API do AniList ----------
async def buscar_waifu():
    """Sorteia uma personagem feminina do AniList. Retorna um dict ou None."""
    async with aiohttp.ClientSession() as sessao:
        for _ in range(5):  # tenta algumas vezes caso a página venha sem resultado
            pagina = random.randint(1, PAGINAS)
            try:
                async with sessao.post(
                    ANILIST_URL,
                    json={"query": QUERY, "variables": {"page": pagina, "porPagina": POR_PAGINA}},
                    timeout=aiohttp.ClientTimeout(total=10),
                ) as resp:
                    if resp.status != 200:
                        continue
                    dados = await resp.json()
            except aiohttp.ClientError:
                continue

            candidatas = []
            for i, c in enumerate(dados["data"]["Page"]["characters"]):
                imagem = c["image"]["large"]
                if c["gender"] == "Female" and imagem and "default.jpg" not in imagem:
                    rank = (pagina - 1) * POR_PAGINA + i + 1
                    candidatas.append((rank, c))
            if not candidatas:
                continue

            rank, c = random.choice(candidatas)
            midias = c["media"]["nodes"]
            nota, valor = calcular_nota_valor(rank)
            return {
                "id": c["id"],
                "name": c["name"]["full"],
                "series": midias[0]["title"]["romaji"] if midias else "Desconhecida",
                "image": c["image"]["large"],
                "favoritos": c["favourites"],
                "nota": nota,
                "valor": valor,
            }
    return None


def montar_embed(w: dict) -> discord.Embed:
    embed = discord.Embed(title=w["name"], description=w["series"], color=discord.Color.pink())
    embed.add_field(name="Nota", value=f"⭐ {w['nota']}/10", inline=True)
    embed.add_field(name="Valor", value=f"{banco.EMOJI_ESMERALDA} {w['valor']} esmeraldas", inline=True)
    embed.add_field(name="Favoritos", value=f"❤️ {w['favoritos']}", inline=True)
    embed.set_image(url=w["image"])
    return embed


# ---------- Botão de claim ----------
class ClaimView(discord.ui.View):
    def __init__(self, waifu: dict):
        super().__init__(timeout=60)
        self.waifu = waifu
        self.message = None

    @discord.ui.button(label="Claim", emoji="💖", style=discord.ButtonStyle.primary)
    async def claim(self, interaction: discord.Interaction, button: discord.ui.Button):
        # Limite de 1 waifu por hora
        liberado_em = banco.proximo_claim(interaction.guild_id, interaction.user.id)
        if liberado_em > int(time.time()):
            await interaction.response.send_message(
                f"⏳ Você já pegou uma waifu há pouco! Poderá pegar outra <t:{liberado_em}:R>.",
                ephemeral=True,
            )
            return

        try:
            banco.registrar_claim(interaction.guild_id, interaction.user.id, self.waifu)
        except sqlite3.IntegrityError:
            await interaction.response.send_message("Essa waifu já tem dono 😢", ephemeral=True)
            return

        embed = interaction.message.embeds[0]
        embed.color = discord.Color.gold()
        embed.set_footer(text=f"💖 Reivindicada por {interaction.user.display_name}")
        button.disabled = True
        await interaction.response.edit_message(embed=embed, view=self)
        self.stop()

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True
        if self.message:
            try:
                await self.message.edit(view=self)
            except discord.HTTPException:
                pass


# ---------- Cog ----------
class Waifus(commands.Cog):
    """Sistema de waifus: sortear, reivindicar e ver coleção."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="w", aliases=["waifu", "roll"])
    @commands.guild_only()
    async def rolar(self, ctx: commands.Context):
        """Sorteia uma waifu."""
        async with ctx.typing():
            waifu = await buscar_waifu()

        if waifu is None:
            await ctx.send("Não consegui buscar uma waifu agora, tenta de novo 😅")
            return

        embed = montar_embed(waifu)

        dono_id = banco.dono_da_waifu(ctx.guild.id, waifu["id"])
        if dono_id:
            membro = ctx.guild.get_member(dono_id)
            nome = membro.display_name if membro else "alguém"
            embed.color = discord.Color.gold()
            embed.set_footer(text=f"💖 Já pertence a {nome}")
            await ctx.send(embed=embed)
            return

        embed.set_footer(text="Você pode pegar 1 waifu por hora.")
        view = ClaimView(waifu)
        view.message = await ctx.send(embed=embed, view=view)

    @commands.command(name="colecao", aliases=["harem", "mm"])
    @commands.guild_only()
    async def colecao(self, ctx: commands.Context, membro: discord.Member = None):
        """Mostra a coleção de waifus. Uso: colecao [@membro]"""
        membro = membro or ctx.author
        linhas = banco.lista_colecao(ctx.guild.id, membro.id)

        if not linhas:
            await ctx.send(f"{membro.display_name} ainda não tem nenhuma waifu.")
            return

        total = sum(l[3] for l in linhas)
        texto = f"{banco.EMOJI_ESMERALDA} Valor total: **{total}** esmeraldas\n\n"
        mostradas = 0
        for nome, serie, nota, valor in linhas:
            linha = (
                f"**{cortar(nome, 40)}** — {cortar(serie, 40)} "
                f"• ⭐ {nota} • {banco.EMOJI_ESMERALDA} {valor}\n"
            )
            if len(texto) + len(linha) > 3900:
                break
            texto += linha
            mostradas += 1
        if mostradas < len(linhas):
            texto += f"... e mais {len(linhas) - mostradas}"

        embed = discord.Embed(
            title=f"Coleção de {membro.display_name} ({len(linhas)})",
            description=texto,
            color=discord.Color.pink(),
        )
        await ctx.send(embed=embed)


async def setup(bot: commands.Bot):
    await bot.add_cog(Waifus(bot))
