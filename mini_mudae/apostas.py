"""Apostas com o ouro do jogo: corrida de cavalos (só admin abre) e roleta (qualquer um abre)."""
import asyncio
import itertools
import random
import traceback
import uuid

import discord
from discord.ext import commands

from . import banco, conquistas

TEMPO_CORRIDA = 60   # segundos pra apostar na corrida
TEMPO_ROLETA = 30    # segundos pra apostar na roleta
PISTA = 12           # comprimento da pista, em caracteres (curta pra não quebrar no celular)
QUADROS = 8          # quantas vezes a corrida atualiza na tela
PAUSA_QUADRO = 1.3   # segundos entre os quadros (menos que isso o Discord começa a segurar as edições)

CAVALOS = {"1": "Pé de Pano", "2": "Relâmpago", "3": "Tartaruga", "4": "Alazão", "5": "Pangaré"}
PAGA_CAVALO = len(CAVALOS)  # 5 cavalos com a mesma chance, paga 5x

# Roleta europeia: 37 casas (18 vermelhas, 18 pretas, 1 verde)
CORES = {
    "vermelho": {"emoji": "🔴", "casas": 18, "paga": 2, "estilo": discord.ButtonStyle.danger},
    "preto": {"emoji": "⚫", "casas": 18, "paga": 2, "estilo": discord.ButtonStyle.secondary},
    "verde": {"emoji": "🟢", "casas": 1, "paga": 36, "estilo": discord.ButtonStyle.success},
}


def quadros_da_corrida(vencedor: str) -> list[dict]:
    """Posições de cada cavalo em cada quadro. Todo cavalo anda 1 ou 2 casas por quadro
    (ninguém fica parado) e só o vencedor cruza a chegada, no último."""
    caminhos = {}
    for c in CAVALOS:
        fim = PISTA if c == vencedor else random.randint(QUADROS, PISTA - 1)
        passos = [2] * (fim - QUADROS) + [1] * (2 * QUADROS - fim)
        random.shuffle(passos)  # quando cada um dá o arranque varia, então a liderança muda
        caminhos[c] = list(itertools.accumulate(passos))
    return [{c: caminho[i] for c, caminho in caminhos.items()} for i in range(QUADROS)]


def desenhar_pista(posicoes: dict) -> str:
    """Pista num bloco de código (letras de mesma largura). A chegada fica à esquerda."""
    linhas = [
        f"{c} 🏁|{' ' * (PISTA - posicoes[c])}🏇{'·' * posicoes[c]}| {nome}"
        for c, nome in CAVALOS.items()
    ]
    return "```\n" + "\n".join(linhas) + "\n```"


def resumo_apostas(resultado: list, emoji: str) -> str:
    if not resultado:
        return "Ninguém apostou."
    linhas = [
        f"🎉 <@{u}> ganhou {emoji} **{ganho}**" if ganho else f"💸 <@{u}> perdeu {emoji} {valor}"
        for u, _, valor, ganho in sorted(resultado, key=lambda r: -r[3])
    ]
    texto = "\n".join(linhas[:30])
    return texto + (f"\n... e mais {len(linhas) - 30}" if len(linhas) > 30 else "")


async def registrar_conquistas(ctx, resultado: list, vitoria: str | None):
    """Conta vitórias e derrotas da rodada. `vitoria` é o contador que o acerto soma."""
    for user_id, _, _, ganho in resultado:
        if not ganho:
            await banco.somar_stat(ctx.guild.id, user_id, "derrotas_aposta")
        elif vitoria:
            await banco.somar_stat(ctx.guild.id, user_id, vitoria)
        await conquistas.verificar(ctx, ctx.guild.id, user_id)


class ValorModal(discord.ui.Modal):
    valor = discord.ui.TextInput(label="Quanto de ouro?", placeholder=f"ex.: 20 (máx. {banco.LIMITE_APOSTAS} por hora)", max_length=7)

    def __init__(self, mesa: "Mesa", opcao: str, nome: str):
        super().__init__(title=f"Apostar em {nome}"[:45], timeout=mesa.duracao)
        self.mesa = mesa
        self.opcao = opcao
        self.nome = nome

    async def on_submit(self, interaction: discord.Interaction):
        texto = self.valor.value.strip()
        if not (texto.isascii() and texto.isdigit()) or int(texto) <= 0:
            await interaction.response.send_message("Digite um número inteiro maior que zero.", ephemeral=True)
            return
        if not self.mesa.aberta:
            await interaction.response.send_message("⌛ As apostas já fecharam.", ephemeral=True)
            return

        quantia = int(texto)
        async with self.mesa.trava:  # o fechamento espera quem está apostando agora
            if not self.mesa.aberta:
                await interaction.response.send_message("⌛ As apostas já fecharam.", ephemeral=True)
                return
            resultado = await banco.apostar(
                self.mesa.rodada, interaction.guild_id, interaction.user.id, self.opcao, quantia
            )

        emoji = banco.emoji_moeda(interaction.guild_id)
        if resultado == "sem_ouro":
            saldo = await banco.saldo(interaction.guild_id, interaction.user.id)
            await interaction.response.send_message(f"Você só tem {emoji} **{saldo}**.", ephemeral=True)
        elif resultado == "limite":
            resta, volta_em = await banco.limite_apostas(interaction.guild_id, interaction.user.id)
            quando = f" O limite volta <t:{volta_em}:R>." if volta_em else ""
            await interaction.response.send_message(
                f"🚦 O limite é {emoji} **{banco.LIMITE_APOSTAS}** por hora e você ainda pode apostar "
                f"**{resta}**.{quando}",
                ephemeral=True,
            )
        elif resultado == "ja_apostou":
            await interaction.response.send_message("Você já apostou nesta rodada.", ephemeral=True)
        else:
            await interaction.response.send_message(
                f"🎟️ {interaction.user.mention} apostou {emoji} **{quantia}** em **{self.nome}**!",
                allowed_mentions=discord.AllowedMentions.none(),
            )


class BotaoAposta(discord.ui.Button):
    def __init__(self, opcao: str, nome: str, **kwargs):
        super().__init__(**kwargs)
        self.opcao = opcao
        self.nome = nome

    async def callback(self, interaction: discord.Interaction):
        if not self.view.aberta:
            await interaction.response.send_message("⌛ As apostas já fecharam.", ephemeral=True)
            return
        await interaction.response.send_modal(ValorModal(self.view, self.opcao, self.nome))


class Mesa(discord.ui.View):
    """Uma rodada de apostas com um botão por opção."""

    def __init__(self, duracao: int):
        super().__init__(timeout=None)  # quem fecha é o próprio comando
        self.duracao = duracao
        self.rodada = uuid.uuid4().hex
        self.aberta = True
        self.trava = asyncio.Lock()

    async def fechar_apostas(self):
        async with self.trava:
            self.aberta = False
        for item in self.children:
            item.disabled = True
        self.stop()


class Apostas(commands.Cog):
    """Corrida de cavalos e roleta."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.canais_ocupados: set[int] = set()

    async def cog_load(self):
        devolvidas = await banco.devolver_apostas()  # rodadas que um reinício interrompeu
        if devolvidas:
            print(f"Apostas devolvidas: {devolvidas}")

    async def _rodada(self, ctx: commands.Context, mesa: Mesa, jogar):
        """Uma rodada por canal. Se algo der errado, devolve o ouro."""
        if ctx.channel.id in self.canais_ocupados:
            await ctx.send("Já tem um jogo de apostas rolando neste canal 🎲")
            return
        self.canais_ocupados.add(ctx.channel.id)
        try:
            await jogar()
        except Exception:
            traceback.print_exc()
            await mesa.fechar_apostas()
            if await banco.devolver_apostas(mesa.rodada):
                await ctx.send("⚠️ Deu erro na rodada. Devolvi o ouro de todo mundo.")
        finally:
            self.canais_ocupados.discard(ctx.channel.id)

    @commands.command(name="corrida", aliases=["cavalos"])
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def corrida(self, ctx: commands.Context):
        """(Admin) Abre uma corrida de cavalos. Cada um aposta no cavalo que quiser."""
        mesa = Mesa(TEMPO_CORRIDA)
        for c, nome in CAVALOS.items():
            mesa.add_item(BotaoAposta(c, nome, label=f"{c}. {nome}", emoji="🐎", style=discord.ButtonStyle.primary))

        async def jogar():
            largada = {c: 0 for c in CAVALOS}
            embed = discord.Embed(
                title="🏇 Corrida de cavalos",
                description=f"{desenhar_pista(largada)}\n\nClique num cavalo e diga quanto apostar. "
                            f"Quem acertar recebe **{PAGA_CAVALO}x**.",
                color=discord.Color.dark_green(),
            )
            embed.add_field(name="Largada", value=f"<t:{int(discord.utils.utcnow().timestamp()) + TEMPO_CORRIDA}:R>")
            msg = await ctx.send(embed=embed, view=mesa)
            await asyncio.sleep(TEMPO_CORRIDA)
            await mesa.fechar_apostas()

            vencedor = random.choice(list(CAVALOS))
            embed.clear_fields()
            embed.description = "Apostas encerradas! A corrida está rolando logo abaixo 👇"
            await msg.edit(embed=embed, view=mesa)

            # mensagem nova: a corrida aparece no fim do chat, depois dos avisos de aposta
            pista = discord.Embed(
                title="🏇 E foi dada a largada!",
                description=desenhar_pista(largada),
                color=discord.Color.dark_green(),
            )
            corrida = await ctx.send(embed=pista)
            for quadro in quadros_da_corrida(vencedor):
                await asyncio.sleep(PAUSA_QUADRO)
                pista.description = desenhar_pista(quadro)
                await corrida.edit(embed=pista)

            resultado = await banco.pagar_rodada(mesa.rodada, vencedor, PAGA_CAVALO)
            await ctx.send(
                f"🏆 **{CAVALOS[vencedor]}** venceu!\n{resumo_apostas(resultado, banco.emoji_moeda(ctx.guild.id))}"
            )
            await registrar_conquistas(ctx, resultado, "corridas")

        await self._rodada(ctx, mesa, jogar)

    @commands.command(name="roleta")
    @commands.guild_only()
    async def roleta(self, ctx: commands.Context):
        """Abre uma roleta. Abrir é de graça; só paga quem apostar."""
        mesa = Mesa(TEMPO_ROLETA)
        for cor, dados in CORES.items():
            mesa.add_item(BotaoAposta(
                cor, cor.capitalize(), label=f"{cor.capitalize()} ({dados['paga']}x)",
                emoji=dados["emoji"], style=dados["estilo"],
            ))

        async def jogar():
            embed = discord.Embed(
                title="🎡 Roleta",
                description="Escolha uma cor e diga quanto apostar.\n"
                            f"Gira <t:{int(discord.utils.utcnow().timestamp()) + TEMPO_ROLETA}:R>.",
                color=discord.Color.dark_red(),
            )
            msg = await ctx.send(embed=embed, view=mesa)
            await asyncio.sleep(TEMPO_ROLETA)
            await mesa.fechar_apostas()

            cor = random.choices(list(CORES), weights=[d["casas"] for d in CORES.values()])[0]
            resultado = await banco.pagar_rodada(mesa.rodada, cor, CORES[cor]["paga"])
            embed.description = f"A bola caiu no {CORES[cor]['emoji']} **{cor}**!"
            await msg.edit(embed=embed, view=mesa)
            await ctx.send(
                f"{CORES[cor]['emoji']} Deu **{cor}**!\n{resumo_apostas(resultado, banco.emoji_moeda(ctx.guild.id))}"
            )
            await registrar_conquistas(ctx, resultado, "verdes" if cor == "verde" else None)

        await self._rodada(ctx, mesa, jogar)


async def setup(bot: commands.Bot):
    await bot.add_cog(Apostas(bot))
