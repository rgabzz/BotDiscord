"""$boss (admin): todo mundo ataca junto; se o boss cair, o prêmio é dividido pelo dano."""
import asyncio
import random
import time

import discord
from discord.ext import commands

from . import banco, conquistas

VIDA_PADRAO = 2000
VIDA_MAX = 1_000_000
PREMIO_MAX = 1_000_000
DURACAO = 90          # segundos
RECARGA = 5           # segundos entre os ataques de cada jogador
TOP_BOSS = 100        # o boss é uma das 100 mais famosas
RECARGAS_TOP = 3      # os N que mais causaram dano ganham recargas de rolls ($rolls) (0 desliga)
RECARGAS_POR_JOGADOR = 1


def dividir_premio(premio: int, danos: dict) -> dict:
    """Divide o prêmio conforme o dano de cada um. A sobra vai pra quem bateu mais."""
    total = sum(danos.values())
    partes = {u: premio * d // total for u, d in danos.items()}
    partes[max(danos, key=danos.get)] += premio - sum(partes.values())
    return partes


class Batalha(discord.ui.View):
    def __init__(self, boss: dict, vida: int, premio: int, emoji: str):
        super().__init__(timeout=None)  # quem encerra é o comando
        self.boss = boss
        self.vida_total = self.vida = vida
        self.premio = premio
        self.emoji = emoji
        self.danos: dict[int, int] = {}
        self.ultimo: dict[int, float] = {}
        self.poder: dict[int, int] = {}
        self.fim = asyncio.Event()
        self.acaba_em = int(time.time()) + DURACAO

    def embed(self) -> discord.Embed:
        cheios = -(-20 * self.vida // self.vida_total)  # arredonda pra cima
        barra = "🟥" * (cheios // 2) + "⬛" * (10 - cheios // 2)
        embed = discord.Embed(
            title=f"🐉 BOSS: {self.boss['name']}",
            description=f"{self.boss['series']}\n\n{barra}\n❤️ **{self.vida}/{self.vida_total}**\n\n"
                        f"Prêmio: {self.emoji} **{self.premio}** • foge <t:{self.acaba_em}:R>\n"
                        f"Quanto mais forte o seu harem, mais dano. Ataque a cada {RECARGA} s!",
            color=discord.Color.dark_red(),
        )
        embed.set_image(url=self.boss["image"])
        return embed

    @discord.ui.button(label="Atacar", emoji="⚔️", style=discord.ButtonStyle.danger)
    async def atacar(self, interaction: discord.Interaction, button: discord.ui.Button):
        u = interaction.user.id
        agora = time.monotonic()
        falta = self.ultimo.get(u, -RECARGA) + RECARGA - agora
        if falta > 0:
            await interaction.response.send_message(f"⏳ Espere {int(falta) + 1} s.", ephemeral=True)
            return
        self.ultimo[u] = agora

        if u not in self.poder:
            self.poder[u] = await banco.poder_harem(interaction.guild_id, u)
        if self.fim.is_set():
            await interaction.response.send_message("A luta já acabou!", ephemeral=True)
            return

        dano = min(random.randint(20, 40) + self.poder[u], self.vida)
        self.vida -= dano
        self.danos[u] = self.danos.get(u, 0) + dano
        if self.vida <= 0:
            self.fim.set()
            button.disabled = True
        await interaction.response.edit_message(embed=self.embed(), view=self)


class Boss(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.canais_ocupados: set[int] = set()

    @commands.command(name="boss")
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def boss(self, ctx: commands.Context, premio: int, vida: int = VIDA_PADRAO):
        """(Admin) Chama um boss. Uso: boss <prêmio> [vida]"""
        if not 0 < premio <= PREMIO_MAX or not 0 < vida <= VIDA_MAX:
            await ctx.send(f"Uso: `{ctx.clean_prefix}boss <prêmio> [vida]`, com números maiores que zero.")
            return
        if ctx.channel.id in self.canais_ocupados:
            await ctx.send("Já tem um boss neste canal 🐉")
            return

        self.canais_ocupados.add(ctx.channel.id)
        try:
            total = await banco.total_ranqueado()
            p = await banco.personagem_por_rank(random.randint(1, min(TOP_BOSS, total))) if total else None
            if p is None:
                await ctx.send("O catálogo ainda não tem ranking 🛠️")
                return

            luta = Batalha(p, vida, premio, banco.emoji_moeda(ctx.guild.id))
            msg = await ctx.send(embed=luta.embed(), view=luta)
            try:
                await asyncio.wait_for(luta.fim.wait(), DURACAO)
            except asyncio.TimeoutError:
                pass
            luta.fim.set()
            luta.stop()
            luta.atacar.disabled = True
            try:
                await msg.edit(embed=luta.embed(), view=luta)
            except discord.HTTPException:
                pass

            if luta.vida > 0:
                await ctx.send(f"💨 **{p['name']}** fugiu com {luta.vida} de vida. Ninguém ganhou nada!")
                return

            partes = dividir_premio(premio, luta.danos)
            ordem = sorted(luta.danos, key=luta.danos.get, reverse=True)
            recargas = {u: RECARGAS_POR_JOGADOR for u in ordem[:RECARGAS_TOP]} if RECARGAS_POR_JOGADOR else {}
            await banco.premiar_boss(ctx.guild.id, partes, recargas)
            linhas = [
                f"<@{u}>: {luta.danos[u]} de dano → {luta.emoji} **{partes[u]}**"
                + (f" + 🔄 {recargas[u]}" if u in recargas else "")
                for u in ordem
            ]
            extra = (f"\n🔄 = recarga de rolls (`{ctx.clean_prefix}rolls`) pros {RECARGAS_TOP} que mais bateram."
                     if recargas else "")
            await ctx.send(f"🎉 **{p['name']}** foi derrotada!\n" + "\n".join(linhas[:30]) + extra)
            for u in partes:
                await conquistas.verificar(ctx, ctx.guild.id, u)
        finally:
            self.canais_ocupados.discard(ctx.channel.id)


async def setup(bot: commands.Bot):
    await bot.add_cog(Boss(bot))
