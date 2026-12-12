"""$duelo: duas waifus brigam. A mais forte tem vantagem, mas a zebra pode ganhar."""
import asyncio
import random

import discord
from discord.ext import commands

from . import banco, conquistas
from .trocas import Confirmacao, _valida_alvo, escolher_waifu_de

VIDA = 100
BONUS_BASE = 5  # quanto maior, menos a nota pesa no resultado
GOLPES = [
    "deu uma voadora em", "jogou uma cadeira em", "usou o poder da amizade contra",
    "deu um tapa de anime em", "atacou com um pão francês", "lançou um olhar mortal para",
    "chamou o protagonista pra bater em", "deu uma frigideirada em",
]


def forca(nota: float) -> float:
    return BONUS_BASE + nota


def lutar(a: dict, b: dict):
    """Simula a briga. Devolve (vencedora 0 ou 1, lista de linhas da narração)."""
    lutadoras = (a, b)
    chance_a = forca(a["nota"]) / (forca(a["nota"]) + forca(b["nota"]))
    vencedora = 0 if random.random() < chance_a else 1

    # o resultado é sorteado antes; repete a briga até a narração terminar com ele
    while True:
        vida = [VIDA, VIDA]
        linhas = []
        atacante = random.randint(0, 1)
        while min(vida) > 0:
            alvo = 1 - atacante
            dano = random.randint(18, 40)
            vida[alvo] = max(vida[alvo] - dano, 0)
            golpe = random.choice(GOLPES)
            linhas.append(
                f"**{lutadoras[atacante]['name']}** {golpe} **{lutadoras[alvo]['name']}** "
                f"(-{dano} • ❤️ {vida[alvo]})"
            )
            atacante = alvo
        if vida[vencedora] > 0:
            return vencedora, linhas[-10:]


class Duelo(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._tarefas = set()

    @commands.command(name="duelo", aliases=["duel", "x1"])
    @commands.guild_only()
    async def duelo(self, ctx: commands.Context, membro: discord.Member, *, texto: str):
        """Desafia alguém. Uso: duelo @membro <sua waifu> | <waifu dele(a)>"""
        erro = _valida_alvo(ctx, membro)
        if erro:
            await ctx.send(erro)
            return
        if "|" not in texto:
            await ctx.send(f"Uso: `{ctx.clean_prefix}duelo @membro <sua waifu> | <waifu dele(a)>`")
            return
        minha_txt, dela_txt = (t.strip() for t in texto.split("|", 1))
        if not minha_txt or not dela_txt:
            await ctx.send("Faltou o nome de uma das waifus.")
            return

        minha = await escolher_waifu_de(ctx, ctx.author, minha_txt)
        if not minha:
            return
        dela = await escolher_waifu_de(ctx, membro, dela_txt)
        if not dela:
            return

        donos = (ctx.author, membro)

        async def executar():
            fichas = await asyncio.gather(
                banco.ficha_waifu(ctx.guild.id, ctx.author.id, minha[0]),
                banco.ficha_waifu(ctx.guild.id, membro.id, dela[0]),
            )
            if not all(fichas):
                return "❌ Alguma das waifus mudou de dono. Duelo cancelado."
            v, linhas = lutar(*fichas)
            ganhador, waifu = donos[v], fichas[v]

            embed = discord.Embed(
                title=f"⚔️ {fichas[0]['name']} vs {fichas[1]['name']}",
                description="\n".join(linhas)
                            + f"\n\n🏆 **{waifu['name']}** venceu! Vitória de {ganhador.mention}.",
                color=discord.Color.red(),
            )
            embed.set_image(url=waifu["image"])
            await ctx.send(embed=embed)

            await banco.somar_stat(ctx.guild.id, ganhador.id, "duelos")
            if fichas[1 - v]["nota"] - waifu["nota"] >= 2:
                await banco.somar_stat(ctx.guild.id, ganhador.id, "zebras")
            # em segundo plano, pra responder o clique a tempo
            tarefa = asyncio.create_task(conquistas.verificar(ctx, ctx.guild.id, ganhador.id))
            self._tarefas.add(tarefa)
            tarefa.add_done_callback(self._tarefas.discard)
            return f"⚔️ {membro.mention} aceitou o duelo!"

        view = Confirmacao(
            membro.id, executar, outros_cancelam={ctx.author.id},
            rotulo_ok="Lutar!", rotulo_nao="Correr",
        )
        view.message = await ctx.send(
            f"⚔️ {membro.mention}, {ctx.author.mention} quer botar **{minha[1]}** pra brigar "
            f"com a sua **{dela[1]}**. Aceita?",
            view=view,
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(Duelo(bot))
