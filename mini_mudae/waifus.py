import random
import time

import discord
from discord.ext import commands

from . import banco, conquistas, medalhas

# O catálogo (todas as personagens femininas do AniList) é importado pro banco
# uma vez com `python importar_anilist.py`. Aqui o bot só sorteia do banco.
# O "rank" é a posição por favoritos no AniList (1 = a mais favoritada).
NOTA_RANK_MAX = 2000  # a partir dessa posição a nota fica no mínimo (1.0)
PROTECAO_CLAIM = 10   # segundos em que só quem deu o roll pode pegar (0 desliga)
MIN_COOLDOWN_CLAIM = 30 * 60  # nem com todas as medalhas o cooldown do claim fica abaixo disso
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


FORMULA_VALOR = "2"   # mude este número se alterar a conta do valor: o bot recalcula as waifus já pegas


def ruido_personagem(character_id: int) -> float:
    """Número entre 0 e 1 que depende SÓ do id da personagem (sempre o mesmo pra ela, em qualquer
    máquina e a cada reinício). É o que deixa os valores "quebrados" sem sortear nada de novo."""
    x = (character_id * 0x9E3779B97F4A7C15) & 0xFFFFFFFFFFFFFFFF
    x ^= x >> 31
    x = (x * 0xBF58476D1CE4E5B9) & 0xFFFFFFFFFFFFFFFF
    x ^= x >> 29
    return (x % 1_000_000) / 1_000_000


def calcular_nota_valor(rank: int, character_id: int | None = None):
    """Quanto mais popular no AniList (rank menor), maior a nota e o valor.
    A nota vai de 1.0 a 10.0. O valor vai de 10 a 1000 de ouro e NÃO é arredondado de 10 em 10:
    cada personagem ganha uma pequena variação fixa (a mesma sempre), então duas personagens
    da mesma faixa valem coisas como 11, 13, 15 ou 218 em vez de todas 10 ou 220.
    Sem `character_id` devolve o valor "redondo" da faixa."""
    posicao = min(max(rank - 1, 0) / (NOTA_RANK_MAX - 1), 1)  # 0 = mais popular, 1 = menos popular
    nota_exata = 10 - 9 * posicao ** 0.75
    nota = round(nota_exata, 1)
    base = nota_exata ** 2 * 10  # contínuo, de 10 a 1000
    if character_id is None:
        return nota, max(10, round(base))
    u = ruido_personagem(character_id)
    valor = round(base * (0.94 + 0.06 * u) + 5 * u)  # até -6% no valor e +0 a 5 de ouro
    return nota, min(1000, max(10, valor))


def raridade_por_rank(rank: int) -> dict:
    """Raridade (da lista RARIDADES) correspondente à posição no ranking."""
    for r in RARIDADES:
        ini, fim = r["ranks"]
        if rank >= ini and (fim is None or rank <= fim):
            return r
    return RARIDADES[-1]


def _texto_duracao(segundos: int) -> str:
    """7200 -> '2 h', 4200 -> '1 h 10 min', 1800 -> '30 min'."""
    h, resto = divmod(int(segundos), 3600)
    m = resto // 60
    if h and m:
        return f"{h} h {m} min"
    return f"{h} h" if h else f"{m} min"


def cortar(texto: str, limite: int) -> str:
    return texto if len(texto) <= limite else texto[: limite - 1] + "…"


# ---------- Sorteio (a partir do banco) ----------
_total_cache = [0, 0.0]  # [tamanho do catálogo ranqueado, quando foi lido]


async def _total_catalogo() -> int:
    """Tamanho do catálogo ranqueado (guardado por 10 min pra não consultar a cada roll)."""
    agora = time.monotonic()
    if not _total_cache[0] or agora - _total_cache[1] > 600:
        _total_cache[0] = await banco.total_ranqueado()
        _total_cache[1] = agora
    return _total_cache[0]


async def _sortear_faixa(guild_id: int, mult: dict) -> dict | None:
    """Sorteio uniforme do catálogo. Com medalhas de raridade, escolhe primeiro a faixa
    (peso = quantidade de personagens x multiplicador) e depois uma personagem dentro dela.
    Sem bônus, isso dá exatamente o mesmo resultado do sorteio uniforme."""
    if all(abs(v - 1.0) < 1e-9 for v in mult.values()):
        return await banco.sortear_personagem(guild_id)
    total = await _total_catalogo()
    if not total:
        return await banco.sortear_personagem(guild_id)
    faixas = []
    for r in RARIDADES:
        ini, fim = r["ranks"]
        fim = min(fim or total, total)
        if ini > fim:
            continue
        faixas.append((ini, fim, (fim - ini + 1) * mult.get(r["nome"], 1.0)))
    ini, fim, _ = random.choices(faixas, weights=[f[2] for f in faixas], k=1)[0]
    return await banco.sortear_personagem(guild_id, ini, fim)


async def buscar_waifu(guild_id: int, user_id: int | None = None, bonus: "medalhas.Bonus | None" = None):
    """Sorteia uma personagem. Retorna um dict ou None.

    Sem medalhas, todas têm a mesma chance. Com elas, nesta ordem:
      1. roll garantido armado ($garantir, Bênção Divina): wishlist ou obra escolhida;
      2. chance de vir da wishlist (Ouro do Leprechaun);
      3. sorteio com as raridades melhoradas (Bronze e Fortuna Celestial).
    O dict traz "origem": "busca", "wishlist" ou None."""
    p = None
    origem = None
    if user_id is not None and bonus is not None:
        alvo = await banco.busca_alvo_armado(guild_id, user_id) if bonus.busca_usos else None
        if alvo == "wishlist":
            p = await banco.sortear_da_wishlist(guild_id, user_id)
        elif alvo and alvo.startswith("serie:"):
            p = await banco.sortear_da_serie(guild_id, alvo[len("serie:"):])
        if p is not None:
            origem = "busca"
        elif bonus.wish_chance and random.random() * 100 < bonus.wish_chance:
            p = await banco.sortear_da_wishlist(guild_id, user_id)
            if p is not None:
                origem = "wishlist"
    if p is None:
        p = await _sortear_faixa(guild_id, bonus.mult_raridade if bonus else {})
    if p is None:
        return None
    raridade = raridade_por_rank(p["rank"])
    nota, valor = calcular_nota_valor(p["rank"], p["id"])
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
        "origem": origem,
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

        # Cooldown do claim (2 h, menos a medalha de prata) conferido junto com a gravação.
        # Se estiver em espera e tiver claim extra (Tesouro Esmeralda), gasta um.
        b = await medalhas.bonus_de(interaction.guild_id, interaction.user.id)
        cooldown = max(MIN_COOLDOWN_CLAIM, banco.COOLDOWN_CLAIM - b.claim_reducao)
        resultado = await banco.registrar_claim(
            interaction.guild_id, interaction.user.id, self.waifu, cooldown, b.claims_extra
        )
        if resultado == "espera":
            liberado_em = await banco.proximo_claim(interaction.guild_id, interaction.user.id, cooldown)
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
        extra = " (claim extra 💚)" if resultado == "ok_extra" else ""
        embed.set_footer(text=f"💖 Reivindicada por {interaction.user.display_name}{extra}")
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
        bonus = await medalhas.bonus_de(ctx.guild.id, ctx.author.id)
        maximo = banco.MAX_ROLLS + bonus.rolls_extra
        waifu = await buscar_waifu(ctx.guild.id, ctx.author.id, bonus)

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
        ok, restantes, reseta_em = await banco.usar_roll(ctx.guild.id, ctx.author.id, maximo)
        if not ok:
            texto = f"🎲 Você já usou seus {maximo} rolls! Novos rolls <t:{reseta_em}:R>."
            recargas = await banco.recargas(ctx.guild.id, ctx.author.id)
            if recargas:
                texto += (f"\n🔄 Ou use `{ctx.clean_prefix}rolls` pra voltar aos {maximo} agora "
                          f"(você tem **{recargas}** recarga(s)).")
            await ctx.send(texto)
            return

        if waifu["origem"] == "busca":
            await banco.limpar_busca(ctx.guild.id, ctx.author.id)  # o roll garantido foi usado
        embed = montar_embed(waifu, banco.emoji_moeda(ctx.guild.id))
        info_rolls = f"Rolls restantes: {restantes}/{maximo}"
        if waifu["origem"] == "busca":
            info_rolls += " • 🔮 Roll garantido"
        elif waifu["origem"] == "wishlist":
            info_rolls += " • 💫 Sorte da wishlist"
        aviso = aviso_wishlist(waifu)

        dono_id = waifu["owner_id"]
        if dono_id:
            membro = ctx.guild.get_member(dono_id)
            nome = membro.display_name if membro else "alguém"
            embed.color = discord.Color.gold()
            embed.set_footer(text=f"💖 Já pertence a {nome} • {info_rolls}")
            await ctx.send(content=aviso, embed=embed, allowed_mentions=SO_USUARIOS)
            return

        cooldown = max(MIN_COOLDOWN_CLAIM, banco.COOLDOWN_CLAIM - bonus.claim_reducao)
        rodape = f"{info_rolls} • 1 claim a cada {_texto_duracao(cooldown)}"
        if PROTECAO_CLAIM:
            rodape += f"\n🛡️ Só {ctx.author.display_name} pode pegar nos primeiros {PROTECAO_CLAIM} s"
        embed.set_footer(text=rodape)
        view = ClaimView(waifu, ctx.author.id)
        view.message = await ctx.send(content=aviso, embed=embed, view=view, allowed_mentions=SO_USUARIOS)
        view.iniciar_protecao()  # conta a partir do momento em que a mensagem apareceu


async def setup(bot: commands.Bot):
    await bot.add_cog(Waifus(bot))
