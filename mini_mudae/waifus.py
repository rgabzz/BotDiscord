import random
import time

import discord
from discord.ext import commands

from . import banco

# O catálogo (todas as personagens femininas do AniList) é importado pro banco
# uma vez com `python importar_anilist.py`. Aqui o bot só sorteia do banco.
# O "rank" é a posição por favoritos no AniList (1 = a mais favoritada).
NOTA_RANK_MAX = 2000  # a partir dessa posição a nota fica no mínimo (1.0)

# Raridades: quanto mais valiosa a personagem, menor a chance de sair.
# "ranks" é a faixa de posições no ranking (None = até o fim do catálogo).
# "chance" é a % de sair essa raridade em cada roll (a soma deve dar 100).
RARIDADES = [
    {"nome": "Lendária", "emoji": "🌟", "cor": 0xFFD700, "chance": 2,  "ranks": (1, 50)},
    {"nome": "Épica",    "emoji": "🟣", "cor": 0x9B59B6, "chance": 6,  "ranks": (51, 200)},
    {"nome": "Rara",     "emoji": "🔵", "cor": 0x3498DB, "chance": 15, "ranks": (201, 500)},
    {"nome": "Incomum",  "emoji": "🟢", "cor": 0x2ECC71, "chance": 27, "ranks": (501, 1000)},
    {"nome": "Comum",    "emoji": "⚪", "cor": 0x95A5A6, "chance": 50, "ranks": (1001, None)},
]


def calcular_nota_valor(rank: int):
    """Quanto mais popular no AniList (rank menor), maior a nota e o valor.
    Nota vai de 1.0 a 10.0 e o valor de 10 a 1000 esmeraldas."""
    posicao = min(max(rank - 1, 0) / (NOTA_RANK_MAX - 1), 1)  # 0 = mais popular, 1 = menos popular
    nota = round(10 - 9 * posicao ** 0.75, 1)
    valor = round(nota ** 2) * 10
    return nota, valor


def cortar(texto: str, limite: int) -> str:
    return texto if len(texto) <= limite else texto[: limite - 1] + "…"


def sortear_raridade() -> dict:
    return random.choices(RARIDADES, weights=[r["chance"] for r in RARIDADES])[0]


# ---------- Sorteio (a partir do banco) ----------
async def buscar_waifu():
    """Sorteia a raridade e depois uma personagem dela. Retorna um dict ou None."""
    raridade = sortear_raridade()
    rank_ini, rank_fim = raridade["ranks"]
    p = await banco.sortear_personagem(rank_ini, rank_fim or 10**9)
    if p is None:
        return None
    nota, valor = calcular_nota_valor(p["rank"])
    return {
        "id": p["id"],
        "name": p["name"],
        "series": p["series"],
        "image": p["image"],
        "favoritos": p["favoritos"],
        "nota": nota,
        "valor": valor,
        "raridade": raridade,
    }


def montar_embed(w: dict) -> discord.Embed:
    r = w["raridade"]
    embed = discord.Embed(
        title=w["name"],
        description=f"{w['series']}\n❤️ {w['favoritos']} favoritos",
        color=discord.Color(r["cor"]),
    )
    embed.add_field(name="Raridade", value=f"{r['emoji']} {r['nome']}", inline=True)
    embed.add_field(name="Nota", value=f"⭐ {w['nota']}/10", inline=True)
    embed.add_field(name="Valor", value=f"{banco.EMOJI_ESMERALDA} {w['valor']} esmeraldas", inline=True)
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
        liberado_em = await banco.proximo_claim(interaction.guild_id, interaction.user.id)
        if liberado_em > int(time.time()):
            await interaction.response.send_message(
                f"⏳ Você já pegou uma waifu há pouco! Poderá pegar outra <t:{liberado_em}:R>.",
                ephemeral=True,
            )
            return

        if not await banco.registrar_claim(interaction.guild_id, interaction.user.id, self.waifu):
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
        """Sorteia uma waifu (limite de 10 rolls por hora)."""
        # Confere o limite antes de buscar na API
        restantes, reseta_em = await banco.rolls_info(ctx.guild.id, ctx.author.id)
        if restantes <= 0:
            await ctx.send(
                f"🎲 Você já usou seus {banco.MAX_ROLLS} rolls! Novos rolls <t:{reseta_em}:R>."
            )
            return

        async with ctx.typing():
            waifu = await buscar_waifu()

        if waifu is None:
            await ctx.send(
                "Não consegui buscar uma waifu agora, tenta de novo 😅 "
                "(se isso se repetir, o catálogo pode não ter sido importado ainda)"
            )
            return

        # Só gasta o roll depois que a busca deu certo
        ok, restantes, reseta_em = await banco.usar_roll(ctx.guild.id, ctx.author.id)
        if not ok:
            await ctx.send(
                f"🎲 Você já usou seus {banco.MAX_ROLLS} rolls! Novos rolls <t:{reseta_em}:R>."
            )
            return

        embed = montar_embed(waifu)
        info_rolls = f"Rolls restantes: {restantes}/{banco.MAX_ROLLS}"

        dono_id = await banco.dono_da_waifu(ctx.guild.id, waifu["id"])
        if dono_id:
            membro = ctx.guild.get_member(dono_id)
            nome = membro.display_name if membro else "alguém"
            embed.color = discord.Color.gold()
            embed.set_footer(text=f"💖 Já pertence a {nome} • {info_rolls}")
            await ctx.send(embed=embed)
            return

        embed.set_footer(text=f"{info_rolls} • 1 claim por hora")
        view = ClaimView(waifu)
        view.message = await ctx.send(embed=embed, view=view)

    @commands.command(name="colecao", aliases=["harem", "mm"])
    @commands.guild_only()
    async def colecao(self, ctx: commands.Context, membro: discord.Member = None):
        """Mostra a coleção de waifus. Uso: colecao [@membro]"""
        membro = membro or ctx.author
        linhas = await banco.lista_colecao(ctx.guild.id, membro.id)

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
