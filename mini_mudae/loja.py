"""$loja e $comprar: waifus livres à venda por ouro.

A vitrine é do servidor (todo mundo vê a mesma), troca a cada DURACAO_VITRINE e fica
salva no banco, então reiniciar o bot não sorteia de novo. Quem comprar primeiro leva.
"""
import io
import time
import traceback

import discord
from discord.ext import commands

from . import banco, conquistas
from .fotos import baixar_fotos
from .trocas import Confirmacao
from .waifus import RARIDADES, calcular_nota_valor, cortar, montar_embed, raridade_por_rank

# ---------- Balanceamento (mexa aqui) ----------
ITENS_VITRINE = 4               # quantas waifus aparecem por vez
DURACAO_VITRINE = 6 * 60 * 60   # a vitrine troca a cada 6 h
LIMITE_COMPRAS = 1              # compras por jogador em cada vitrine (0 = sem limite)
PRECO_MINIMO = 50               # nenhuma waifu sai por menos que isso

# Chance (em %) de cada ESPAÇO da vitrine vir com a raridade
CHANCES = {"Lendária": 2, "Épica": 7, "Rara": 18, "Incomum": 28, "Comum": 45}

# Preço = valor da waifu x multiplicador. Todos precisam ser maiores que 1:
# como o $vender paga o valor cheio, comprar e revender sempre dá prejuízo.
MULTIPLICADORES = {"Lendária": 3.0, "Épica": 2.5, "Rara": 2.0, "Incomum": 2.0, "Comum": 1.5}

FAIXAS = [(r["nome"], *r["ranks"], CHANCES[r["nome"]]) for r in RARIDADES]
DESTAQUES = ("Lendária", "Épica")  # raridades anunciadas no topo da vitrine


def calcular_preco(rank: int, character_id: int) -> int:
    """Preço na loja: sempre acima do valor normal da waifu."""
    _, valor = calcular_nota_valor(rank, character_id)
    multiplicador = MULTIPLICADORES[raridade_por_rank(rank)["nome"]]
    return max(PRECO_MINIMO, round(valor * multiplicador))


def janela_atual(agora: float | None = None) -> int:
    """Timestamp em que começou a vitrine atual."""
    agora = int(time.time() if agora is None else agora)
    return agora - agora % DURACAO_VITRINE


def detalhes(item: dict) -> dict:
    """Junta à linha do banco a raridade, a nota e o valor."""
    nota, valor = calcular_nota_valor(item["rank"], item["id"])
    return {**item, "nota": nota, "valor": valor, "raridade": raridade_por_rank(item["rank"])}


async def vitrine_atual(guild_id: int):
    """(janela, itens) da vitrine em vigor; sorteia uma nova se a anterior venceu."""
    janela = janela_atual()
    itens = await banco.vitrine(guild_id, janela)
    if not itens:
        await banco.gerar_vitrine(guild_id, janela, FAIXAS, ITENS_VITRINE, calcular_preco)
        itens = await banco.vitrine(guild_id, janela)
    return janela, [detalhes(i) for i in itens]


def _nome_de(guild: discord.Guild, user_id: int) -> str:
    membro = guild.get_member(user_id)
    return discord.utils.escape_markdown(membro.display_name) if membro else "alguém"


def embed_item(guild: discord.Guild, item: dict, emoji: str) -> discord.Embed:
    r = item["raridade"]
    if item["comprador"]:
        situacao = f"❌ Vendida para {_nome_de(guild, item['comprador'])}"
    elif item["owner_id"]:
        situacao = f"❌ Já tem dono ({_nome_de(guild, item['owner_id'])})"
    else:
        situacao = f"🛒 **Preço: {emoji} {item['preco']}**"
    embed = discord.Embed(
        title=f"{item['posicao']}. {cortar(item['name'], 200)}",
        description=(
            f"{cortar(item['series'], 200)}\n"
            f"{r['emoji']} {r['nome']} • ⭐ {item['nota']}/10 • valor {item['valor']}\n"
            f"{situacao}"
        ),
        color=discord.Color(r["cor"]),
    )
    embed.set_thumbnail(url=item["image"])
    return embed


class Loja(commands.Cog):
    """Loja de waifus livres."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="loja", aliases=["shop", "lojinha"])
    @commands.guild_only()
    async def loja(self, ctx: commands.Context):
        """Mostra as waifus à venda na vitrine atual."""
        janela, itens = await vitrine_atual(ctx.guild.id)
        if not itens:
            await ctx.send("A loja está vazia: não há waifus livres no catálogo agora 😢")
            return
        emoji = banco.emoji_moeda(ctx.guild.id)
        ouro = await banco.saldo(ctx.guild.id, ctx.author.id)

        linhas = [
            f"{i['raridade']['emoji']} **Uma waifu {i['raridade']['nome']} está na loja: "
            f"{discord.utils.escape_markdown(i['name'])}!**"
            for i in itens
            if i["raridade"]["nome"] in DESTAQUES and not (i["comprador"] or i["owner_id"])
        ]
        linhas.append(f"🛒 **Loja de waifus** • vitrine nova <t:{janela + DURACAO_VITRINE}:R>")
        limite = f" • limite de {LIMITE_COMPRAS} compra(s) por vitrine" if LIMITE_COMPRAS else ""
        linhas.append(
            f"Seu ouro: {emoji} **{ouro}** • compre com `{ctx.clean_prefix}comprar <número>`{limite}"
        )
        await self._enviar_vitrine(ctx, "\n".join(linhas), itens, emoji)

    async def _enviar_vitrine(self, ctx: commands.Context, texto: str, itens: list, emoji: str):
        """Manda a vitrine com as fotos anexadas. Sem a permissão de anexar, usa os links."""
        async with ctx.typing():
            fotos = await baixar_fotos(itens)

        embeds = [embed_item(ctx.guild, i, emoji) for i in itens]  # já com os links atualizados
        anexos = []
        for item, embed, foto in zip(itens, embeds, fotos):
            if foto:
                dados, extensao = foto
                nome = f"loja{item['posicao']}.{extensao}"
                anexos.append(discord.File(io.BytesIO(dados), filename=nome))
                embed.set_thumbnail(url=f"attachment://{nome}")

        sem_mencao = discord.AllowedMentions.none()
        try:
            await ctx.send(texto, embeds=embeds, files=anexos, allowed_mentions=sem_mencao)
        except discord.Forbidden:
            await ctx.send(
                texto, embeds=[embed_item(ctx.guild, i, emoji) for i in itens], allowed_mentions=sem_mencao
            )

    @commands.command(name="comprar", aliases=["buy"])
    @commands.guild_only()
    async def comprar(self, ctx: commands.Context, numero: int):
        """Compra uma waifu da loja. Uso: comprar <número>"""
        janela, itens = await vitrine_atual(ctx.guild.id)
        item = next((i for i in itens if i["posicao"] == numero), None)
        if item is None:
            await ctx.send(f"Não tem esse número na vitrine. Veja com `{ctx.clean_prefix}loja`.")
            return
        if item["comprador"] or item["owner_id"]:
            await ctx.send("Essa waifu já foi levada 😢")
            return

        emoji = banco.emoji_moeda(ctx.guild.id)
        ouro = await banco.saldo(ctx.guild.id, ctx.author.id)
        if ouro < item["preco"]:
            await ctx.send(
                f"Ouro insuficiente: custa {emoji} **{item['preco']}** e você tem **{ouro}**."
            )
            return

        async def executar() -> str:
            if janela_atual() != janela:
                return "⌛ A vitrine trocou antes da confirmação. Nada foi cobrado."
            situacao, saldo = await banco.comprar_da_loja(
                ctx.guild.id, ctx.author.id, janela, numero, item["nota"], item["valor"], LIMITE_COMPRAS
            )
            erros = {
                "mudou": "⌛ A vitrine mudou. Nada foi cobrado.",
                "vendida": "Alguém comprou antes de você 😢 Nada foi cobrado.",
                "tem_dono": "Essa waifu já ganhou um dono 😢 Nada foi cobrado.",
                "limite": "Você já atingiu o limite de compras desta vitrine. Espere a próxima!",
                "sem_ouro": "Você não tem mais ouro suficiente. Nada foi cobrado.",
            }
            if situacao != "ok":
                return erros[situacao]
            await self._anunciar(ctx, item, emoji)
            return f"✅ Compra concluída! Seu saldo agora é {emoji} **{saldo}**."

        view = Confirmacao(ctx.author.id, executar, rotulo_ok="Comprar")
        view.message = await ctx.send(
            f"Comprar **{discord.utils.escape_markdown(item['name'])}** "
            f"({item['raridade']['emoji']} {item['raridade']['nome']}) por "
            f"{emoji} **{item['preco']}** de ouro?",
            view=view,
            allowed_mentions=discord.AllowedMentions.none(),
        )

    async def _anunciar(self, ctx: commands.Context, item: dict, emoji: str):
        """Aviso público da compra. A compra já foi salva, então erro aqui só vai pro log."""
        try:
            embed = montar_embed(item, emoji)
            embed.set_footer(text=f"🛒 Comprada por {ctx.author.display_name} por {item['preco']} de ouro")
            await ctx.send(
                f"🎉 <@{ctx.author.id}> comprou uma waifu **{item['raridade']['nome']}** na loja!",
                embed=embed,
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except discord.HTTPException:
            traceback.print_exc()
        await conquistas.verificar(ctx.channel, ctx.guild.id, ctx.author.id)


async def setup(bot: commands.Bot):
    await bot.add_cog(Loja(bot))
