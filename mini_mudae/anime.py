"""$anime (admin): aparece uma cena de um anime e quem acertar o nome primeiro leva o ouro.

As cenas são as miniaturas de episódios que o AniList lista (streamingEpisodes).
"""
import asyncio
import io
import random
import re
import traceback

import aiohttp
import discord
from discord.ext import commands

from . import banco, conquistas
from .desafio import PREMIO_MAX, baixar, normalizar

ANILIST_URL = "https://graphql.anilist.co"
POR_PAGINA = 25
PAGINAS = 8          # sorteia entre os 200 animes mais populares (25 x 8)
TEMPO_FASE = 40      # segundos em cada fase: cena, 2ª cena, primeira letra
RECARGAS = 1         # recargas de rolls que o vencedor ganha além do ouro (0 desliga)

QUERY = """
query ($pagina: Int, $porPagina: Int) {
  Page(page: $pagina, perPage: $porPagina) {
    media(type: ANIME, sort: POPULARITY_DESC, isAdult: false) {
      title { romaji english }
      synonyms
      seasonYear
      genres
      streamingEpisodes { thumbnail }
    }
  }
}
"""

_TEMPORADA = re.compile(
    r"\s+(?:(?:the\s+)?final season|season\s+\d+|\d+(?:st|nd|rd|th)\s+season|part\s+\d+|[ivx]{2,})\b.*$", re.I
)


def respostas_aceitas(anime: dict) -> set[str]:
    """Todos os jeitos de escrever o nome que valem, sem espaços e sem pontuação."""
    titulos = [anime["title"].get("romaji"), anime["title"].get("english"), *(anime.get("synonyms") or [])]
    aceitas = set()
    for titulo in filter(None, titulos):
        sem_temporada = _TEMPORADA.sub("", titulo)
        sem_subtitulo = re.split(r":\s|\s[-–]", sem_temporada)[0]
        for variante, minimo in ((titulo, 2), (sem_temporada, 3), (sem_subtitulo, 4)):
            chave = normalizar(variante).replace(" ", "")
            if len(chave) >= minimo:
                aceitas.add(chave)
    return aceitas


def acertou(palpite: str, aceitas: set[str]) -> bool:
    return normalizar(palpite).replace(" ", "") in aceitas


async def buscar_animes() -> list[dict]:
    """Uma página aleatória de animes populares, só os que têm pelo menos 2 cenas."""
    corpo = {"query": QUERY, "variables": {"pagina": random.randint(1, PAGINAS), "porPagina": POR_PAGINA}}
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as sessao:
        async with sessao.post(ANILIST_URL, json=corpo) as resp:
            resp.raise_for_status()
            dados = await resp.json(content_type=None)
    animes = []
    for a in dados["data"]["Page"]["media"]:
        cenas = [e["thumbnail"] for e in a.get("streamingEpisodes") or [] if e.get("thumbnail")]
        if len(cenas) >= 2:
            animes.append({**a, "cenas": cenas})
    return animes


async def sortear_anime():
    """(anime, [2 imagens]) ou None. Pula os animes com link de cena quebrado."""
    animes = await buscar_animes()
    random.shuffle(animes)
    for anime in animes[:5]:
        imagens = []
        for url in random.sample(anime["cenas"], min(4, len(anime["cenas"]))):
            try:
                imagens.append(await baixar(url))
            except (aiohttp.ClientError, asyncio.TimeoutError):
                continue
            if len(imagens) == 2:
                return anime, imagens
    return None


class Anime(commands.Cog):
    """Adivinhe o anime pela cena."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.canais_ocupados: set[int] = set()

    async def _fase(self, ctx, aceitas: set, texto: str, imagem: bytes | None = None):
        """Mostra uma pista e espera alguém acertar. Retorna a mensagem certa ou None."""
        def confere(m: discord.Message):
            return (m.channel.id == ctx.channel.id and not m.author.bot
                    and not m.content.startswith(ctx.clean_prefix) and acertou(m.content, aceitas))

        # começa a escutar junto com o envio, pra não perder um palpite muito rápido
        espera = asyncio.create_task(self.bot.wait_for("message", check=confere, timeout=TEMPO_FASE))
        embed = discord.Embed(title="🎬 Que anime é esse?", description=texto, color=discord.Color.blurple())
        if imagem:
            embed.set_image(url="attachment://cena.jpg")  # anexo, pra o link não entregar a resposta
            await ctx.send(embed=embed, file=discord.File(io.BytesIO(imagem), "cena.jpg"))
        else:
            await ctx.send(embed=embed)
        try:
            return await espera
        except asyncio.TimeoutError:
            return None

    @commands.command(name="anime", aliases=["adivinheanime", "cena"])
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def anime(self, ctx: commands.Context, premio: int):
        """(Admin) Adivinhe o anime pela cena. Uso: anime <prêmio>"""
        if not 0 < premio <= PREMIO_MAX:
            await ctx.send(f"Uso: `{ctx.clean_prefix}anime <prêmio>`, com um número maior que zero.")
            return
        if ctx.channel.id in self.canais_ocupados:
            await ctx.send("Já tem um desafio de anime rolando neste canal 👀")
            return

        self.canais_ocupados.add(ctx.channel.id)
        try:
            try:
                sorteado = await sortear_anime()
            except (aiohttp.ClientError, asyncio.TimeoutError, KeyError, TypeError, ValueError):
                traceback.print_exc()
                sorteado = None
            if sorteado is None:
                await ctx.send("Não consegui pegar uma cena no AniList agora, tenta daqui a um minuto 😅")
                return

            anime, imagens = sorteado
            nome = anime["title"].get("english") or anime["title"]["romaji"]
            aceitas = respostas_aceitas(anime)
            emoji = banco.emoji_moeda(ctx.guild.id)

            vencedora = await self._fase(
                ctx, aceitas, f"Escreva o nome no chat! Vale {emoji} **{premio}**.", imagens[0]
            )
            if vencedora is None:
                generos = ", ".join((anime.get("genres") or [])[:3]) or "?"
                vencedora = await self._fase(
                    ctx, aceitas, f"💡 Outra cena! Ano: **{anime.get('seasonYear') or '?'}** • {generos}",
                    imagens[1],
                )
            if vencedora is None:
                mascara = " ".join(p[0] + "▫️" * (len(p) - 1) for p in nome.split())
                vencedora = await self._fase(ctx, aceitas, f"💡 Última dica: {mascara}")

            if vencedora is None:
                await ctx.send(f"⌛ Ninguém acertou! Era **{nome}**.")
                return
            vencedor = vencedora.author
            await banco.somar_ouro(ctx.guild.id, vencedor.id, premio)
            bonus = ""
            if RECARGAS:
                await banco.somar_recargas(ctx.guild.id, vencedor.id, RECARGAS)
                bonus = f" + 🔄 **{RECARGAS}** recarga de rolls"
            await ctx.send(f"🎉 {vencedor.mention} acertou: **{nome}**! Ganhou {emoji} **{premio}**{bonus}.")
            await conquistas.verificar(ctx, ctx.guild.id, vencedor.id)
        finally:
            self.canais_ocupados.discard(ctx.channel.id)


async def setup(bot: commands.Bot):
    await bot.add_cog(Anime(bot))
