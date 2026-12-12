"""$desafio: uma waifu borrada aparece e quem acertar o nome primeiro leva o ouro."""
import asyncio
import io
import random
import re
import unicodedata

import aiohttp
import discord
from discord.ext import commands
from PIL import Image, ImageFilter

from . import banco, conquistas

TOP_PADRAO = 200      # sorteia entre as 200 mais famosas (senão fica impossível adivinhar)
PREMIO_MAX = 1_000_000
TEMPO_DICA = 45       # segundos até a imagem ficar mais nítida
TEMPO_FINAL = 45      # segundos depois da dica até encerrar
RECARGAS_DESAFIO = 1  # recargas de rolls ($rolls) que o vencedor ganha além do ouro (0 desliga)


def normalizar(texto: str) -> str:
    """Minúsculas, sem acento e sem pontuação."""
    t = unicodedata.normalize("NFKD", texto.casefold())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^\w\s]", " ", t).split())


def acertou(palpite: str, nome: str) -> bool:
    """Vale o nome completo (em qualquer ordem) ou um dos nomes com 3+ letras."""
    p, n = normalizar(palpite), normalizar(nome)
    if not p:
        return False
    partes = n.split()
    return sorted(p.split()) == sorted(partes) or (len(p) >= 3 and p in partes)


def borrar(dados: bytes, forca: int) -> bytes:
    """Devolve a imagem borrada em JPEG. `forca` é o raio do desfoque numa imagem de 300 px."""
    with Image.open(io.BytesIO(dados)) as original:
        img = original.convert("RGB")
    img.thumbnail((300, 450))
    saida = io.BytesIO()
    img.filter(ImageFilter.GaussianBlur(forca)).save(saida, "JPEG", quality=85)
    return saida.getvalue()


async def baixar(url: str) -> bytes:
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as sessao:
        async with sessao.get(url) as resp:
            resp.raise_for_status()
            return await resp.read()


class Desafio(commands.Cog):
    """Adivinhe a waifu borrada."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.canais_ocupados: set[int] = set()

    async def _enviar(self, ctx, imagem: bytes, forca: int, texto: str):
        dados = await asyncio.to_thread(borrar, imagem, forca)  # fora do loop, pra não travar o bot
        embed = discord.Embed(title="❓ Quem é essa waifu?", description=texto, color=discord.Color.blurple())
        embed.set_image(url="attachment://quem.jpg")
        await ctx.send(embed=embed, file=discord.File(io.BytesIO(dados), "quem.jpg"))

    async def _esperar_acerto(self, ctx, nome: str, segundos: int):
        def confere(m: discord.Message):
            return (m.channel.id == ctx.channel.id and not m.author.bot
                    and not m.content.startswith(ctx.clean_prefix) and acertou(m.content, nome))

        try:
            return await self.bot.wait_for("message", check=confere, timeout=segundos)
        except asyncio.TimeoutError:
            return None

    @commands.command(name="desafio", aliases=["quemeh"])
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def desafio(self, ctx: commands.Context, premio: int, top: int = TOP_PADRAO):
        """(Admin) Waifu borrada: quem acertar ganha o prêmio. Uso: desafio <prêmio> [top]"""
        if not 0 < premio <= PREMIO_MAX or top < 1:
            await ctx.send(f"Uso: `{ctx.clean_prefix}desafio <prêmio> [top]`, com números maiores que zero.")
            return
        if ctx.channel.id in self.canais_ocupados:
            await ctx.send("Já tem um desafio rolando neste canal 👀")
            return

        self.canais_ocupados.add(ctx.channel.id)
        try:
            total = await banco.total_ranqueado()
            p = await banco.personagem_por_rank(random.randint(1, min(top, total))) if total else None
            if p is None:
                await ctx.send("O catálogo ainda não tem ranking 🛠️")
                return
            try:
                imagem = await baixar(p["image"])
                emoji = banco.emoji_moeda(ctx.guild.id)
                # começa a escutar junto com o envio, pra não perder um palpite muito rápido
                espera = asyncio.create_task(self._esperar_acerto(ctx, p["name"], TEMPO_DICA))
                await self._enviar(ctx, imagem, 14, f"Escreva o nome no chat! Vale {emoji} **{premio}**.")
                vencedora = await espera
                if vencedora is None:
                    espera = asyncio.create_task(self._esperar_acerto(ctx, p["name"], TEMPO_FINAL))
                    await self._enviar(ctx, imagem, 7, f"💡 Dica: ela é de **{p['series']}**.")
                    vencedora = await espera
            except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
                await ctx.send("Não consegui carregar a imagem, tenta de novo 😅")
                return

            embed = discord.Embed(title=p["name"], description=p["series"], color=discord.Color.gold())
            embed.set_image(url=p["image"])
            if vencedora is None:
                await ctx.send("⌛ Ninguém acertou! Era ela:", embed=embed)
                return
            await banco.somar_ouro(ctx.guild.id, vencedora.author.id, premio)
            bonus = ""
            if RECARGAS_DESAFIO:
                await banco.somar_recargas(ctx.guild.id, vencedora.author.id, RECARGAS_DESAFIO)
                bonus = f" + 🔄 **{RECARGAS_DESAFIO}** recarga de rolls (`{ctx.clean_prefix}rolls`)"
            await ctx.send(f"🎉 {vencedora.author.mention} acertou e ganhou {emoji} **{premio}**{bonus}!", embed=embed)
            await banco.somar_stat(ctx.guild.id, vencedora.author.id, "desafios")
            await conquistas.verificar(ctx, ctx.guild.id, vencedora.author.id)
        finally:
            self.canais_ocupados.discard(ctx.channel.id)


async def setup(bot: commands.Bot):
    await bot.add_cog(Desafio(bot))
