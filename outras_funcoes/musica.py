"""Toca o áudio de vídeos do YouTube em um canal de voz (discord.py 2.x)."""
import asyncio
import logging
import shutil
from collections import deque

import deno
import discord
import imageio_ffmpeg
import yt_dlp
from discord.ext import commands

log = logging.getLogger(__name__)

# Usa o FFmpeg do sistema; se não houver, o que vem pelo pip
FFMPEG = shutil.which("ffmpeg") or imageio_ffmpeg.get_ffmpeg_exe()

YTDL_OPTS = {
    "js_runtimes": {"deno": {"path": deno.find_deno_bin()}},
    "format": "bestaudio/best",
    "noplaylist": True,
    "quiet": True,
    "default_search": "ytsearch",
    "allowed_extractors": ["youtube.*"],  # só aceita YouTube
}

FFMPEG_OPTS = {
    "before_options": "-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5",
    "options": "-vn",  # descarta o vídeo, fica só o áudio
}


def extrair(busca: str) -> dict:
    with yt_dlp.YoutubeDL(YTDL_OPTS) as ydl:
        info = ydl.extract_info(busca, download=False)
    if "entries" in info:  # resultado de pesquisa
        if not info["entries"]:
            raise ValueError("Nenhum resultado encontrado.")
        info = info["entries"][0]
    return info


class Musica(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.filas: dict[int, deque] = {}
        self.travas: dict[int, asyncio.Lock] = {}

    async def cog_check(self, ctx):
        if ctx.guild is None:
            raise commands.NoPrivateMessage()
        return True

    def fila_de(self, guild_id: int) -> deque:
        return self.filas.setdefault(guild_id, deque())

    async def mesmo_canal(self, ctx) -> bool:
        voz = ctx.voice_client
        if voz and ctx.author.voice and ctx.author.voice.channel == voz.channel:
            return True
        await ctx.send("Você precisa estar no mesmo canal de voz que eu.")
        return False

    async def tocar_proxima(self, ctx):
        trava = self.travas.setdefault(ctx.guild.id, asyncio.Lock())
        async with trava:
            fila = self.fila_de(ctx.guild.id)
            while fila:
                voz = ctx.voice_client
                if not voz or not voz.is_connected() or voz.is_playing() or voz.is_paused():
                    return

                busca = fila.popleft()
                try:
                    # O link do áudio expira, então é obtido só na hora de tocar
                    info = await asyncio.to_thread(extrair, busca)
                    if not voz.is_connected():
                        return
                    fonte = discord.FFmpegOpusAudio(info["url"], executable=FFMPEG, **FFMPEG_OPTS)
                    voz.play(fonte, after=lambda erro: self.ao_terminar(ctx, erro))
                except Exception:
                    log.exception("Erro ao tocar %s", busca)
                    await ctx.send(f"Não consegui tocar: `{busca[:100]}`")
                    continue

                await ctx.send(f"🎵 Tocando agora: **{info['title']}**")
                return

    def ao_terminar(self, ctx, erro):
        # Chamado em outra thread pelo discord.py
        if erro:
            log.error("Erro no player: %s", erro)
        asyncio.run_coroutine_threadsafe(self.tocar_proxima(ctx), self.bot.loop)

    @commands.command(aliases=["play"])
    async def tocar(self, ctx, *, busca: str):
        """Toca um link ou pesquisa no YouTube."""
        if not ctx.author.voice:
            return await ctx.send("Entre em um canal de voz primeiro.")

        if not ctx.voice_client:
            await ctx.author.voice.channel.connect(self_deaf=True)
        elif not await self.mesmo_canal(ctx):
            return

        self.fila_de(ctx.guild.id).append(busca)
        voz = ctx.voice_client
        if voz.is_playing() or voz.is_paused():
            await ctx.send("Adicionado à fila.")
        else:
            async with ctx.typing():
                await self.tocar_proxima(ctx)

    @commands.command()
    async def pular(self, ctx):
        if await self.mesmo_canal(ctx):
            ctx.voice_client.stop()  # o "after" puxa a próxima
            await ctx.send("⏭️ Pulando.")

    @commands.command()
    async def pausar(self, ctx):
        if await self.mesmo_canal(ctx):
            ctx.voice_client.pause()
            await ctx.send("⏸️ Pausado.")

    @commands.command()
    async def continuar(self, ctx):
        if await self.mesmo_canal(ctx):
            ctx.voice_client.resume()
            await ctx.send("▶️ Continuando.")

    @commands.command()
    async def fila(self, ctx):
        itens = list(self.fila_de(ctx.guild.id))
        if not itens:
            return await ctx.send("A fila está vazia.")
        texto = "\n".join(f"{i}. {b[:100]}" for i, b in enumerate(itens[:10], 1))
        await ctx.send(texto, allowed_mentions=discord.AllowedMentions.none())

    @commands.command()
    async def parar(self, ctx):
        if await self.mesmo_canal(ctx):
            self.fila_de(ctx.guild.id).clear()
            await ctx.voice_client.disconnect()
            await ctx.send("⏹️ Até mais!")


async def setup(bot: commands.Bot):
    await bot.add_cog(Musica(bot))
