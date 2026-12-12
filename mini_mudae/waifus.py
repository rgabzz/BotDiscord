import time

import discord
from discord.ext import commands

from . import banco, conquistas

# O catálogo (todas as personagens femininas do AniList) é importado pro banco
# uma vez com `python importar_anilist.py`. Aqui o bot só sorteia do banco.
# O "rank" é a posição por favoritos no AniList (1 = a mais favoritada).
NOTA_RANK_MAX = 2000  # a partir dessa posição a nota fica no mínimo (1.0)
PROTECAO_CLAIM = 10   # segundos em que só quem deu o roll pode pegar (0 desliga)
MAX_AVISOS = 50       # máximo de pessoas marcadas pela wishlist num roll (limite de texto do Discord)

# Estilo Mudae: o sorteio é UNIFORME. Toda personagem do catálogo tem a mesma chance
# de sair, não importa o ranking. A raridade abaixo é só visual (cor e emoji do
# cartão, e o valor/nota seguem o ranking): "ranks" é a faixa de posições
# (None = até o fim do catálogo).
RARIDADES = [
    {"nome": "Lendária", "emoji": "🌟", "cor": 0xFFD700, "ranks": (1, 50)},
    {"nome": "Épica",    "emoji": "🟣", "cor": 0x9B59B6, "ranks": (51, 200)},
    {"nome": "Rara",     "emoji": "🔵", "cor": 0x3498DB, "ranks": (201, 500)},
    {"nome": "Incomum",  "emoji": "🟢", "cor": 0x2ECC71, "ranks": (501, 1000)},
    {"nome": "Comum",    "emoji": "⚪", "cor": 0x95A5A6, "ranks": (1001, None)},
]


def calcular_nota_valor(rank: int):
    """Quanto mais popular no AniList (rank menor), maior a nota e o valor.
    Nota vai de 1.0 a 10.0 e o valor de 10 a 1000 de ouro."""
    posicao = min(max(rank - 1, 0) / (NOTA_RANK_MAX - 1), 1)  # 0 = mais popular, 1 = menos popular
    nota = round(10 - 9 * posicao ** 0.75, 1)
    valor = round(nota ** 2) * 10
    return nota, valor


def raridade_por_rank(rank: int) -> dict:
    """Raridade (da lista RARIDADES) correspondente à posição no ranking."""
    for r in RARIDADES:
        ini, fim = r["ranks"]
        if rank >= ini and (fim is None or rank <= fim):
            return r
    return RARIDADES[-1]


def cortar(texto: str, limite: int) -> str:
    return texto if len(texto) <= limite else texto[: limite - 1] + "…"


# ---------- Sorteio (a partir do banco) ----------
async def buscar_waifu(guild_id: int):
    """Sorteia uma personagem qualquer do catálogo, todas com a mesma chance. Retorna um dict ou None."""
    p = await banco.sortear_personagem(guild_id)
    if p is None:
        return None
    raridade = raridade_por_rank(p["rank"])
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
        "owner_id": p["owner_id"],
        "desejada_por": p["desejada_por"],
    }


def montar_embed(w: dict, emoji: str) -> discord.Embed:
    r = w["raridade"]
    embed = discord.Embed(
        title=w["name"],
        description=f"{w['series']}\n❤️ {w['favoritos']} favoritos",
        color=discord.Color(r["cor"]),
    )
    embed.add_field(name="Raridade", value=f"{r['emoji']} {r['nome']}", inline=True)
    embed.add_field(name="Nota", value=f"⭐ {w['nota']}/10", inline=True)
    embed.add_field(name="Valor", value=f"{emoji} {w['valor']} ouro", inline=True)
    embed.set_image(url=w["image"])
    return embed


def aviso_wishlist(w: dict) -> str | None:
    """Texto que marca quem tem a personagem na wishlist (menos quem já é dono dela)."""
    ids = [u for u in w["desejada_por"] if u != w["owner_id"]]
    if not ids:
        return None
    mencoes = " ".join(f"<@{u}>" for u in ids[:MAX_AVISOS])
    situacao = " (já tem dono)" if w["owner_id"] else ""
    nome = discord.utils.escape_mentions(discord.utils.escape_markdown(w["name"]))
    return f"💫 {mencoes}: **{nome}**, da sua wishlist, apareceu{situacao}!"


# Só marca usuários: nunca @everyone nem cargos
SO_USUARIOS = discord.AllowedMentions(everyone=False, roles=False, users=True)


# ---------- Botão de claim ----------
class ClaimView(discord.ui.View):
    def __init__(self, waifu: dict, autor_id: int):
        super().__init__(timeout=60)
        self.waifu = waifu
        self.autor_id = autor_id
        self.message = None
        self.iniciar_protecao()

    def iniciar_protecao(self):
        self.liberado_para_todos = time.monotonic() + PROTECAO_CLAIM

    @discord.ui.button(label="Claim", emoji="💖", style=discord.ButtonStyle.primary)
    async def claim(self, interaction: discord.Interaction, button: discord.ui.Button):
        # Nos primeiros segundos, só quem deu o roll
        falta = self.liberado_para_todos - time.monotonic()
        if falta > 0 and interaction.user.id != self.autor_id:
            await interaction.response.send_message(
                f"🛡️ Só quem deu o roll pode pegar agora. Liberada pra todos em {int(falta) + 1} s.",
                ephemeral=True,
            )
            return

        # Limite de 1 waifu por hora (conferido junto com a gravação)
        resultado = await banco.registrar_claim(interaction.guild_id, interaction.user.id, self.waifu)
        if resultado == "espera":
            liberado_em = await banco.proximo_claim(interaction.guild_id, interaction.user.id)
            await interaction.response.send_message(
                f"⏳ Você já pegou uma waifu há pouco! Poderá pegar outra <t:{liberado_em}:R>.",
                ephemeral=True,
            )
            return
        if resultado == "tem_dono":
            await interaction.response.send_message("Essa waifu já tem dono 😢", ephemeral=True)
            return

        embed = interaction.message.embeds[0]
        embed.color = discord.Color.gold()
        embed.set_footer(text=f"💖 Reivindicada por {interaction.user.display_name}")
        button.disabled = True
        await interaction.response.edit_message(embed=embed, view=self)
        self.stop()
        await conquistas.verificar(interaction.channel, interaction.guild_id, interaction.user.id)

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
    """Sistema de waifus: sortear e reivindicar (a coleção está em harem.py)."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="w", aliases=["wa", "waifu", "roll"])
    @commands.guild_only()
    async def rolar(self, ctx: commands.Context):
        """Sorteia uma waifu (limite de 10 rolls por hora)."""
        waifu = await buscar_waifu(ctx.guild.id)

        if waifu is None:
            if await banco.total_ranqueado() == 0:
                # Tem personagens importadas, mas o ranking só é calculado no fim da importação
                await ctx.send(
                    "O catálogo ainda não tem ranking, então não dá pra sortear 🛠️ "
                    "Quem cuida do bot precisa rodar `python importar_anilist.py --so-rank`."
                )
            else:
                await ctx.send("Não consegui buscar uma waifu agora, tenta de novo 😅")
            return

        # Só gasta o roll depois que a busca deu certo
        ok, restantes, reseta_em = await banco.usar_roll(ctx.guild.id, ctx.author.id)
        if not ok:
            await ctx.send(
                f"🎲 Você já usou seus {banco.MAX_ROLLS} rolls! Novos rolls <t:{reseta_em}:R>."
            )
            return

        embed = montar_embed(waifu, banco.emoji_moeda(ctx.guild.id))
        info_rolls = f"Rolls restantes: {restantes}/{banco.MAX_ROLLS}"
        aviso = aviso_wishlist(waifu)

        dono_id = waifu["owner_id"]
        if dono_id:
            membro = ctx.guild.get_member(dono_id)
            nome = membro.display_name if membro else "alguém"
            embed.color = discord.Color.gold()
            embed.set_footer(text=f"💖 Já pertence a {nome} • {info_rolls}")
            await ctx.send(content=aviso, embed=embed, allowed_mentions=SO_USUARIOS)
            return

        rodape = f"{info_rolls} • 1 claim por hora"
        if PROTECAO_CLAIM:
            rodape += f"\n🛡️ Só {ctx.author.display_name} pode pegar nos primeiros {PROTECAO_CLAIM} s"
        embed.set_footer(text=rodape)
        view = ClaimView(waifu, ctx.author.id)
        view.message = await ctx.send(content=aviso, embed=embed, view=view, allowed_mentions=SO_USUARIOS)
        view.iniciar_protecao()  # conta a partir do momento em que a mensagem apareceu


async def setup(bot: commands.Bot):
    await bot.add_cog(Waifus(bot))
