"""Medalhas: bônus permanentes e ACUMULATIVOS comprados com ouro.

- São 6 medalhas, cada uma com 5 níveis. O nível 1 é a compra; os níveis 2 a 5 são upgrades.
- Só dá pra começar a próxima medalha quando a anterior estiver no nível 5.
- Os bônus de todas as medalhas valem ao mesmo tempo (somam).
- As imagens ficam em assets/medalhas/ e já vêm configuradas: nada pra ajustar no servidor.

Pra balancear, mexa só na lista MEDALHAS abaixo (custos e valores de cada nível).
Os valores são listas com 5 posições: nível 1, 2, 3, 4 e 5.
"""
import asyncio
import os
import random
import unicodedata
from dataclasses import dataclass, field

import discord
from discord.ext import commands

from . import banco

NIVEL_MAX = 5
PASTA_IMAGENS = os.path.join(os.path.dirname(__file__), "..", "assets", "medalhas")

# ---------- Daily ----------
DAILY_BASE = 100   # o que vem quando nenhuma faixa abaixo é sorteada
# (ouro, chance em %, grupo). O grupo diz qual medalha aumenta a chance:
#   "medio" = Trevo de Prata (prêmios pequenos), "raro" = Tesouro Esmeralda (prêmios grandes).
# A chance de cada faixa é independente do 100: o que sobrar até 100% vira o daily normal.
FAIXAS_DAILY = [
    (125, 12.0, "medio"),
    (150, 9.0, "medio"),
    (175, 6.0, "medio"),
    (200, 5.0, "medio"),
    (250, 3.5, "medio"),
    (300, 2.5, "medio"),
    (400, 1.8, "medio"),
    (500, 1.2, "raro"),
    (600, 0.8, "raro"),
    (750, 0.6, "raro"),
    (1000, 0.3, "raro"),
    (1500, 0.15, "raro"),
    (2000, 0.05, "raro"),
]
DAILY_RARO_MIN = 500       # a partir daqui a mensagem do daily vira "JACKPOT"
CHANCE_DAILY_MAX = 95.0    # nunca passa disso (sempre sobra chance do daily normal)


# ---------- Medalhas ----------
# efeitos: chave -> lista com o valor do nível 1..5 (o valor do nível já é o TOTAL, não soma com o anterior)
MEDALHAS = [
    {
        "id": "bronze", "nome": "Trevo de Bronze", "emoji": "🥉", "cor": 0xCD7F32,
        "imagem": "trevo_de_bronze.png",
        "frase": "A sorte começa aqui: raridades um pouco melhores e, depois, mais rolls.",
        "custos": [1000, 1100, 1200, 1300, 1400],
        "efeitos": {
            "raridade_pct": [3, 6, 9, 12, 15],      # + % de chance das raridades Rara, Épica e Lendária
            "rolls_extra": [0, 0, 1, 1, 2],         # + rolls por hora
        },
    },
    {
        "id": "prata", "nome": "Trevo de Prata", "emoji": "🥈", "cor": 0xC0C0C0,
        "imagem": "trevo_de_prata.png",
        "frase": "Menos espera pra pegar waifus e um daily mais generoso.",
        "custos": [1500, 1600, 1700, 1800, 1900],
        "efeitos": {
            "claim_min": [10, 20, 30, 40, 50],      # minutos a menos no cooldown do claim (base: 2 h)
            "daily_medio": [3, 6, 9, 12, 15],       # + pontos de % somados ao grupo de prêmios pequenos do daily (125 a 400)
        },
    },
    {
        "id": "ouro", "nome": "Ouro do Leprechaun", "emoji": "🥇", "cor": 0xFFD700,
        "imagem": "ouro_do_leprechaun.png",
        "frase": "A sorte segue a sua wishlist: ela cresce e aparece mais nos rolls.",
        "custos": [2000, 2150, 2300, 2450, 2600],
        "efeitos": {
            "wish_chance": [2, 4, 6, 8, 10],        # % de chance de o roll vir da sua wishlist
            "wish_vagas": [2, 4, 6, 8, 10],         # + vagas na wishlist
        },
    },
    {
        "id": "esmeralda", "nome": "Tesouro Esmeralda", "emoji": "💚", "cor": 0x2ECC71,
        "imagem": "tesouro_esmeralda.png",
        "frase": "Claims extras que ignoram o cooldown e chance de jackpot no daily.",
        "custos": [2700, 2850, 3000, 3150, 3300],
        "efeitos": {
            "claims_extra": [1, 1, 2, 2, 3],            # claims extras a cada 24 h
            "daily_maximo": [0.5, 1.0, 1.5, 2.0, 3.0],  # + pontos de % somados ao grupo de prêmios grandes do daily (500 a 2000)
        },
    },
    {
        "id": "celestial", "nome": "Fortuna Celestial", "emoji": "🔮", "cor": 0x8E44FF,
        "imagem": "fortuna_celestial.png",
        "frase": "Reinicia rolls e claim na hora e favorece as Lendárias.",
        "custos": [3400, 3600, 3800, 4000, 4200],
        "efeitos": {
            "reset_horas": [24, 20, 16, 12, 8],         # espera entre usos do $renovar
            "lendaria_pct": [4, 8, 12, 16, 20],         # + % de chance extra só da Lendária
        },
    },
    {
        "id": "divina", "nome": "Bênção Divina", "emoji": "😇", "cor": 0xFFE9A8,
        "imagem": "bencao_divina.png",
        "frase": "A mais forte: garante o próximo roll e engrossa o daily.",
        "custos": [4400, 4550, 4700, 4850, 5000],
        "efeitos": {
            "busca_usos": [1, 1, 2, 2, 3],              # rolls garantidos ($garantir) a cada 24 h
            "daily_pct": [10, 20, 30, 40, 50],          # + % em todo ouro do daily
        },
    },
]
POR_ID = {m["id"]: m for m in MEDALHAS}


# ---------- Bônus ----------
@dataclass
class Bonus:
    rolls_extra: int = 0
    claim_reducao: int = 0            # segundos
    claims_extra: int = 0
    daily_medio: float = 0.0          # pontos de %
    daily_maximo: float = 0.0
    daily_pct: float = 0.0
    wish_chance: float = 0.0
    wish_vagas: int = 0
    busca_usos: int = 0
    reset_cooldown: int | None = None  # segundos; None = não tem a medalha
    mult_raridade: dict = field(default_factory=dict)  # nome da raridade -> multiplicador do peso


def _valor(medalha: dict, chave: str, nivel: int):
    return medalha["efeitos"][chave][nivel - 1]


def calcular_bonus(niveis: dict) -> Bonus:
    """niveis = {id da medalha: nível}. Soma o efeito atual de todas as medalhas."""
    b = Bonus()
    mult = {"Rara": 1.0, "Épica": 1.0, "Lendária": 1.0}
    for m in MEDALHAS:
        n = niveis.get(m["id"], 0)
        if n <= 0:
            continue
        n = min(n, NIVEL_MAX)
        e = m["efeitos"]
        if "raridade_pct" in e:
            for nome in ("Rara", "Épica", "Lendária"):
                mult[nome] += _valor(m, "raridade_pct", n) / 100
        if "rolls_extra" in e:
            b.rolls_extra += _valor(m, "rolls_extra", n)
        if "claim_min" in e:
            b.claim_reducao += _valor(m, "claim_min", n) * 60
        if "daily_medio" in e:
            b.daily_medio += _valor(m, "daily_medio", n)
        if "wish_chance" in e:
            b.wish_chance += _valor(m, "wish_chance", n)
        if "wish_vagas" in e:
            b.wish_vagas += _valor(m, "wish_vagas", n)
        if "claims_extra" in e:
            b.claims_extra += _valor(m, "claims_extra", n)
        if "daily_maximo" in e:
            b.daily_maximo += _valor(m, "daily_maximo", n)
        if "reset_horas" in e:
            b.reset_cooldown = _valor(m, "reset_horas", n) * 3600
        if "lendaria_pct" in e:
            mult["Lendária"] += _valor(m, "lendaria_pct", n) / 100
        if "busca_usos" in e:
            b.busca_usos += _valor(m, "busca_usos", n)
        if "daily_pct" in e:
            b.daily_pct += _valor(m, "daily_pct", n)
    b.mult_raridade = mult
    return b


async def bonus_de(guild_id: int, user_id: int) -> Bonus:
    return calcular_bonus(await banco.medalhas_do_jogador(guild_id, user_id))


def chances_daily(b: Bonus) -> list[tuple[int, float]]:
    """[(ouro, chance %)] já com as medalhas. A Prata multiplica o grupo 'medio' e a
    Esmeralda o grupo 'raro' (o bônus em pontos de % é somado ao total do grupo)."""
    total = {g: sum(c for _, c, gg in FAIXAS_DAILY if gg == g) for g in ("medio", "raro")}
    extra = {"medio": b.daily_medio, "raro": b.daily_maximo}
    fator = {g: (total[g] + extra[g]) / total[g] for g in total}
    chances = [(v, c * fator[g]) for v, c, g in FAIXAS_DAILY]
    soma = sum(c for _, c in chances)
    if soma > CHANCE_DAILY_MAX:
        chances = [(v, c * CHANCE_DAILY_MAX / soma) for v, c in chances]
    return chances


def sortear_daily(b: Bonus) -> tuple[int, int]:
    """Sorteia o daily. Retorna (ouro recebido, valor base sorteado). O ouro recebido
    já inclui o bônus de % da Bênção Divina; o valor base é o da faixa (100, 125, 150...)."""
    r = random.random() * 100
    base = DAILY_BASE
    acumulado = 0.0
    for valor, chance in sorted(chances_daily(b), key=lambda x: x[1]):  # raras primeiro
        acumulado += chance
        if r < acumulado:
            base = valor
            break
    return round(base * (1 + b.daily_pct / 100)), base


# ---------- Textos ----------
def _fmt(v) -> str:
    return f"{v:g}"


def descrever_efeitos(m: dict, nivel: int) -> list[str]:
    """Linhas com o efeito da medalha NESTE nível (nível 0 mostra o do nível 1)."""
    n = max(1, nivel)
    e = m["efeitos"]
    linhas = []
    if "raridade_pct" in e:
        linhas.append(f"🎲 +**{_fmt(_valor(m, 'raridade_pct', n))}%** de chance de Rara, Épica e Lendária")
    if "rolls_extra" in e and _valor(m, "rolls_extra", n):
        linhas.append(f"➕ +**{_valor(m, 'rolls_extra', n)}** roll(s) por hora")
    if "claim_min" in e:
        linhas.append(f"⏱️ Claim **{_valor(m, 'claim_min', n)} min** mais rápido")
    if "daily_medio" in e:
        linhas.append(f"🪙 +**{_fmt(_valor(m, 'daily_medio', n))}** pontos de % na chance dos prêmios de 125 a 400 no daily")
    if "wish_chance" in e:
        linhas.append(f"💫 **{_fmt(_valor(m, 'wish_chance', n))}%** de chance do roll vir da wishlist")
    if "wish_vagas" in e:
        linhas.append(f"📋 +**{_valor(m, 'wish_vagas', n)}** vagas na wishlist")
    if "claims_extra" in e:
        linhas.append(f"💖 **{_valor(m, 'claims_extra', n)}** claim(s) extra(s) a cada 24 h")
    if "daily_maximo" in e:
        linhas.append(f"🎰 +**{_fmt(_valor(m, 'daily_maximo', n))}** pontos de % na chance dos prêmios de 500 a 2000 no daily")
    if "reset_horas" in e:
        linhas.append(f"🔄 `$renovar` reinicia rolls e claim (a cada **{_valor(m, 'reset_horas', n)} h**)")
    if "lendaria_pct" in e:
        linhas.append(f"🌟 +**{_valor(m, 'lendaria_pct', n)}%** de chance de Lendária")
    if "busca_usos" in e:
        linhas.append(f"🔮 **{_valor(m, 'busca_usos', n)}** roll(s) garantido(s) a cada 24 h (`$garantir`)")
    if "daily_pct" in e:
        linhas.append(f"✨ +**{_valor(m, 'daily_pct', n)}%** de ouro em todo daily")
    return linhas


def barra(nivel: int) -> str:
    return "🟩" * nivel + "⬛" * (NIVEL_MAX - nivel)


def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return sem_acento.casefold().strip()


def achar_medalha(texto: str) -> dict | None:
    """Aceita o número (1 a 6) ou parte do nome ('bronze', 'leprechaun', 'divina'...)."""
    t = _normalizar(texto)
    if t.isdigit():
        i = int(t) - 1
        return MEDALHAS[i] if 0 <= i < len(MEDALHAS) else None
    achadas = [m for m in MEDALHAS if t and t in _normalizar(m["nome"] + " " + m["id"])]
    return achadas[0] if len(achadas) == 1 else None


def estado(niveis: dict, indice: int) -> str:
    """'comprada', 'proxima' ou 'bloqueada' (a medalha anterior precisa estar no nível 5)."""
    m = MEDALHAS[indice]
    if niveis.get(m["id"], 0) > 0:
        return "comprada"
    if indice == 0 or niveis.get(MEDALHAS[indice - 1]["id"], 0) >= NIVEL_MAX:
        return "proxima"
    return "bloqueada"


def arquivo_imagem(nome: str) -> discord.File | None:
    caminho = os.path.join(PASTA_IMAGENS, nome)
    if not os.path.isfile(caminho):
        return None
    return discord.File(caminho, filename=nome)


# ---------- Cog ----------
class Medalhas(commands.Cog):
    """Medalhas de sorte: compradas e melhoradas com ouro."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="medalhas", aliases=["medalha", "trevos", "medals"])
    @commands.guild_only()
    async def medalhas(self, ctx: commands.Context, *, nome: str = None):
        """Mostra suas medalhas, ou os detalhes de uma. Uso: medalhas [número | nome]"""
        niveis = await banco.medalhas_do_jogador(ctx.guild.id, ctx.author.id)
        emoji = banco.emoji_moeda(ctx.guild.id)
        if nome:
            m = achar_medalha(nome)
            if m is None:
                await ctx.send(f"Não achei essa medalha. Veja a lista com `{ctx.clean_prefix}medalhas`.")
                return
            await self._detalhe(ctx, m, niveis, emoji)
            return

        p = ctx.clean_prefix
        embed = discord.Embed(
            title=f"🍀 Medalhas de {ctx.author.display_name}",
            description=(
                f"Compre e melhore com `{p}upar <número>`. Os bônus **somam**. "
                f"Só dá pra começar uma medalha quando a anterior estiver no **nível {NIVEL_MAX}**."
            ),
            color=discord.Color.green(),
        )
        for i, m in enumerate(MEDALHAS):
            n = niveis.get(m["id"], 0)
            st = estado(niveis, i)
            if st == "bloqueada":
                valor = f"🔒 Termine **{MEDALHAS[i - 1]['nome']}** (nível {NIVEL_MAX}) pra liberar."
            elif n >= NIVEL_MAX:
                valor = f"{barra(n)} **MAX**"
            else:
                valor = f"{barra(n)} nível **{n}/{NIVEL_MAX}** • próximo: {emoji} **{m['custos'][n]}**"
            embed.add_field(name=f"{i + 1}. {m['emoji']} {m['nome']}", value=valor, inline=False)

        arq = arquivo_imagem("todas.png")
        if arq:
            embed.set_image(url="attachment://todas.png")
        await ctx.send(embed=embed, file=arq) if arq else await ctx.send(embed=embed)

    async def _detalhe(self, ctx: commands.Context, m: dict, niveis: dict, emoji: str):
        n = niveis.get(m["id"], 0)
        indice = MEDALHAS.index(m)
        st = estado(niveis, indice)
        embed = discord.Embed(title=f"{m['emoji']} {m['nome']}", description=m["frase"], color=m["cor"])
        embed.add_field(name="Nível", value=f"{barra(n)} **{n}/{NIVEL_MAX}**", inline=False)
        embed.add_field(
            name="Efeito atual" if n else "Efeito (nível 1)",
            value="\n".join(descrever_efeitos(m, n)), inline=False,
        )
        if 0 < n < NIVEL_MAX:
            embed.add_field(
                name=f"No nível {n + 1}", value="\n".join(descrever_efeitos(m, n + 1)), inline=False
            )
        if st == "bloqueada":
            rodape = f"🔒 Termine {MEDALHAS[indice - 1]['nome']} (nível {NIVEL_MAX}) pra liberar"
        elif n >= NIVEL_MAX:
            rodape = "Nível máximo!"
        else:
            rodape = f"{'Comprar' if n == 0 else 'Melhorar'}: {m['custos'][n]} de ouro • {ctx.clean_prefix}upar {indice + 1}"
        embed.set_footer(text=rodape)
        arq = arquivo_imagem(m["imagem"])
        if arq:
            embed.set_thumbnail(url=f"attachment://{m['imagem']}")
            await ctx.send(embed=embed, file=arq)
        else:
            await ctx.send(embed=embed)

    @commands.command(name="upar", aliases=["comprarmedalha", "melhorar"])
    @commands.guild_only()
    async def upar(self, ctx: commands.Context, *, nome: str):
        """Compra uma medalha ou sobe o nível dela com ouro. Uso: upar <número | nome>"""
        m = achar_medalha(nome)
        if m is None:
            await ctx.send(f"Não achei essa medalha. Veja a lista com `{ctx.clean_prefix}medalhas`.")
            return

        niveis = await banco.medalhas_do_jogador(ctx.guild.id, ctx.author.id)
        indice = MEDALHAS.index(m)
        atual = niveis.get(m["id"], 0)
        if atual >= NIVEL_MAX:
            await ctx.send(f"{m['emoji']} **{m['nome']}** já está no nível máximo!")
            return
        if estado(niveis, indice) == "bloqueada":
            await ctx.send(
                f"🔒 Primeiro leve **{MEDALHAS[indice - 1]['nome']}** ao nível {NIVEL_MAX} pra liberar essa."
            )
            return

        from .trocas import Confirmacao  # import aqui: trocas importa waifus, que importa este módulo

        novo = atual + 1
        custo = m["custos"][atual]
        requisito = MEDALHAS[indice - 1]["id"] if indice else None
        emoji = banco.emoji_moeda(ctx.guild.id)
        ouro = await banco.saldo(ctx.guild.id, ctx.author.id)
        if ouro < custo:
            await ctx.send(f"Ouro insuficiente: custa {emoji} **{custo}** e você tem **{ouro}**.")
            return

        async def executar() -> str:
            situacao, saldo = await banco.evoluir_medalha(
                ctx.guild.id, ctx.author.id, m["id"], novo, custo, requisito, NIVEL_MAX
            )
            erros = {
                "sem_ouro": "Você não tem mais ouro suficiente. Nada foi cobrado.",
                "bloqueada": "A medalha anterior ainda não está completa. Nada foi cobrado.",
                "mudou": "Seu nível mudou antes da confirmação. Nada foi cobrado.",
                "maximo": "Essa medalha já está no nível máximo. Nada foi cobrado.",
            }
            if situacao != "ok":
                return erros[situacao]
            efeito = "\n".join(descrever_efeitos(m, novo))
            acao = "comprada" if novo == 1 else f"melhorada para o nível {novo}"
            return (
                f"{m['emoji']} **{m['nome']}** {acao}! {barra(novo)}\n{efeito}\n"
                f"Saldo: {emoji} **{saldo}**."
            )

        view = Confirmacao(ctx.author.id, executar, rotulo_ok="Confirmar")
        verbo = "Comprar" if atual == 0 else f"Melhorar para o nível {novo}"
        view.message = await ctx.send(
            f"{verbo} {m['emoji']} **{m['nome']}** por {emoji} **{custo}** de ouro?",
            view=view,
        )

    @commands.command(name="garantir", aliases=["guarantee"])
    @commands.guild_only()
    async def garantir(self, ctx: commands.Context, *, alvo: str):
        """Garante o seu próximo roll (Bênção Divina). Uso: garantir wishlist | garantir <obra>"""
        b = await bonus_de(ctx.guild.id, ctx.author.id)
        p = ctx.clean_prefix
        if b.busca_usos <= 0:
            await ctx.send(
                f"🔮 Você precisa da medalha **{POR_ID['divina']['nome']}** pra garantir um roll. "
                f"Veja com `{p}medalhas`."
            )
            return

        atual, restantes, reseta_em = await banco.busca_info(ctx.guild.id, ctx.author.id, b.busca_usos)
        if atual:
            await ctx.send(f"🔮 Você já tem um roll garantido armado. Dê um `{p}w` pra usá-lo!")
            return
        if restantes <= 0:
            await ctx.send(f"🔮 Seus roll(s) garantido(s) acabaram. Voltam <t:{reseta_em}:R>.")
            return

        if _normalizar(alvo) in ("wishlist", "wish", "desejos", "wl"):
            if not await banco.lista_wish(ctx.guild.id, ctx.author.id):
                await ctx.send(f"Sua wishlist está vazia. Adicione alguém com `{p}wish <nome>`.")
                return
            valor, descricao = "wishlist", "alguém da sua **wishlist**"
        else:
            obras, _ = await banco.buscar_series(alvo)
            if not obras:
                await ctx.send("Não achei nenhuma obra com esse nome 🔍")
                return
            exatas = [o for o in obras if o[0].casefold() == alvo.casefold()]
            if len(exatas) == 1:
                obras = exatas
            if len(obras) > 1:
                nomes = "\n".join(f"• **{o[0]}**" for o in obras[:5])
                await ctx.send(
                    f"Achei mais de uma obra:\n{nomes}\nEscreva o nome mais completo.",
                    allowed_mentions=discord.AllowedMentions.none(),
                )
                return
            valor, descricao = f"serie:{obras[0][0]}", f"alguém de **{obras[0][0]}**"

        ok, restou, reseta_em = await banco.armar_busca(ctx.guild.id, ctx.author.id, valor, b.busca_usos)
        if not ok:
            await ctx.send(f"🔮 Seus roll(s) garantido(s) acabaram. Voltam <t:{reseta_em}:R>.")
            return
        await ctx.send(
            f"🔮 **Bênção ativada!** Seu próximo `{p}w` vai ser {descricao}. "
            f"Garantidos restantes: **{restou}**.",
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @commands.command(name="renovar", aliases=["rt", "resetarolls"])
    @commands.guild_only()
    async def renovar(self, ctx: commands.Context):
        """Reinicia seus rolls e o cooldown do claim (Fortuna Celestial)."""
        b = await bonus_de(ctx.guild.id, ctx.author.id)
        if b.reset_cooldown is None:
            await ctx.send(
                f"🔄 Você precisa da medalha **{POR_ID['celestial']['nome']}** pra renovar rolls e claim. "
                f"Veja com `{ctx.clean_prefix}medalhas`."
            )
            return
        ok, proximo = await banco.usar_renovar(ctx.guild.id, ctx.author.id, b.reset_cooldown)
        if not ok:
            await ctx.send(f"⏳ Você já renovou há pouco. Pode renovar de novo <t:{proximo}:R>.")
            return
        await ctx.send(
            f"🔮 **Fortuna Celestial!** Seus rolls voltaram a **{banco.MAX_ROLLS + b.rolls_extra}** "
            f"e seu claim está liberado. Próxima renovação <t:{proximo}:R>."
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(Medalhas(bot))
