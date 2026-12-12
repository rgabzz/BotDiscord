"""Conquistas do mini-mudae. Ficam só no bot: não criam cargos nem mexem em nada no Discord."""
import traceback

import discord
from discord.ext import commands

from . import banco

# (id, emoji, nome, descrição, contador, meta)
CONQUISTAS = [
    ("primeira", "🌱", "Primeiro amor", "Ter sua primeira waifu", "waifus", 1),
    ("colecionador", "📚", "Colecionador", "Ter 10 waifus", "waifus", 10),
    ("lotado", "🏰", "Harem lotado", "Ter 50 waifus", "waifus", 50),
    ("lendaria", "🌟", "Tirou a sorte grande", "Ter uma waifu Lendária", "lendarias", 1),
    ("comuns", "🥔", "Gosto peculiar", "Ter 5 waifus abaixo do top 1000", "comuns", 5),
    ("rico", "💰", "Pote de ouro", "Juntar 1000 de ouro", "ouro", 1000),
    ("falido", "🕳️", "Falido", "Zerar o ouro depois de perder uma aposta", "falido", 1),
    ("verde", "🟢", "Deu verde!", "Acertar o verde na roleta", "verdes", 1),
    ("jockey", "🏇", "Jóquei", "Acertar 5 corridas", "corridas", 5),
    ("olho", "🦅", "Olho de águia", "Vencer 5 desafios da waifu borrada", "desafios", 5),
    ("duelista", "⚔️", "Duelista", "Vencer um duelo", "duelos", 1),
    ("campeao", "🏆", "Campeão da arena", "Vencer 10 duelos", "duelos", 10),
    ("zebra", "🦓", "Zebra", "Vencer um duelo com a waifu bem mais fraca", "zebras", 1),
    ("cacador", "🐉", "Caçador de boss", "Ajudar a derrubar um boss", "bosses", 1),
]


async def verificar(destino, guild_id: int, user_id: int):
    """Libera as conquistas que o jogador acabou de alcançar e avisa em `destino`.
    Nunca levanta erro: conquista não pode quebrar o jogo."""
    try:
        dados = await banco.dados_conquistas(guild_id, user_id)
        alcancadas = [c[0] for c in CONQUISTAS if dados.get(c[4], 0) >= c[5]]
        novas = await banco.liberar_conquistas(guild_id, user_id, alcancadas)
        if not novas:
            return
        texto = "\n".join(f"{e} **{n}**: {d}" for i, e, n, d, _, _ in CONQUISTAS if i in novas)
        await destino.send(
            f"🏅 <@{user_id}> desbloqueou:\n{texto}", allowed_mentions=discord.AllowedMentions.none()
        )
    except Exception:
        traceback.print_exc()


class Conquistas(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="conquistas", aliases=["achievements"])
    @commands.guild_only()
    async def conquistas(self, ctx: commands.Context, membro: discord.Member = None):
        """Mostra as conquistas. Uso: conquistas [@membro]"""
        membro = membro or ctx.author
        await verificar(ctx, ctx.guild.id, membro.id)  # quem já jogava ganha o que já tem direito
        tem = await banco.conquistas_de(ctx.guild.id, membro.id)
        dados = await banco.dados_conquistas(ctx.guild.id, membro.id)

        linhas = []
        for i, emoji, nome, descricao, contador, meta in CONQUISTAS:
            if i in tem:
                linhas.append(f"{emoji} **{nome}**: {descricao}")
            else:
                progresso = f" ({min(dados.get(contador, 0), meta)}/{meta})" if meta > 1 else ""
                linhas.append(f"🔒 {nome}: {descricao}{progresso}")

        embed = discord.Embed(
            title=f"🏅 Conquistas de {membro.display_name} ({len(tem)}/{len(CONQUISTAS)})",
            description="\n".join(linhas),
            color=discord.Color.gold(),
        )
        await ctx.send(embed=embed)


async def setup(bot: commands.Bot):
    await bot.add_cog(Conquistas(bot))
