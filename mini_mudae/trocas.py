import re
import traceback

import discord
from discord.ext import commands

from . import banco
from .waifus import cortar

TEMPO_CONFIRMACAO = 60  # segundos pra confirmar/aceitar

_OURO = re.compile(r"^(?:ouro|esmeraldas?)\s+(\d+)$", re.IGNORECASE)


class Confirmacao(discord.ui.View):
    """Botões de confirmar/cancelar. Só `decisor_id` pode confirmar; ele e os ids em
    `outros_cancelam` podem cancelar. `executar()` roda UMA vez e devolve o texto final."""

    def __init__(self, decisor_id: int, executar, *, outros_cancelam=(),
                 rotulo_ok="Confirmar", rotulo_nao="Cancelar"):
        super().__init__(timeout=TEMPO_CONFIRMACAO)
        self.decisor_id = decisor_id
        self.outros = set(outros_cancelam)
        self.executar = executar
        self.message = None
        self._resolvido = False
        self.ok.label = rotulo_ok
        self.nao.label = rotulo_nao

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.decisor_id or interaction.user.id in self.outros:
            return True
        await interaction.response.send_message("Esse pedido não é pra você 😉", ephemeral=True)
        return False

    async def _encerrar(self, interaction: discord.Interaction, texto: str):
        self._resolvido = True
        self.stop()
        await interaction.response.edit_message(content=texto, embed=None, view=None)

    @discord.ui.button(style=discord.ButtonStyle.success)
    async def ok(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.decisor_id:
            await interaction.response.send_message("Só quem recebeu o pedido pode aceitar.", ephemeral=True)
            return
        if self._resolvido:  # clique duplo
            await interaction.response.send_message("Esse pedido já foi resolvido.", ephemeral=True)
            return
        self._resolvido = True
        try:
            texto = await self.executar()
        except Exception:
            traceback.print_exc()
            texto = "⚠️ Deu erro na hora de concluir. Nada foi alterado, tenta de novo."
        await self._encerrar(interaction, texto)

    @discord.ui.button(style=discord.ButtonStyle.danger)
    async def nao(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self._resolvido:
            await interaction.response.send_message("Esse pedido já foi resolvido.", ephemeral=True)
            return
        await self._encerrar(interaction, f"❌ Cancelado por {interaction.user.display_name}.")

    async def on_timeout(self):
        if self._resolvido or not self.message:
            return
        try:
            await self.message.edit(content="⌛ Tempo esgotado, nada foi alterado.", embed=None, view=None)
        except discord.HTTPException:
            pass


async def escolher_waifu_de(ctx: commands.Context, dono: discord.Member, nome: str):
    """Acha uma waifu de `dono` pelo nome. Devolve (character_id, nome, valor) ou None
    (e já avisa quando não achou ou quando o nome serve pra mais de uma)."""
    quem = "Você" if dono.id == ctx.author.id else discord.utils.escape_markdown(dono.display_name)
    achadas = await banco.buscar_waifus(ctx.guild.id, dono.id, nome)
    if not achadas:
        await ctx.send(f"{quem} não tem nenhuma waifu com o nome **{discord.utils.escape_markdown(nome)}**.")
        return None

    exatas = [a for a in achadas if a[1].casefold() == nome.casefold()]
    if len(exatas) == 1:
        return exatas[0]
    if len(achadas) > 1:
        nomes = ", ".join(f"**{n}**" for _, n, _ in achadas[:5])
        de_quem = "sua" if dono.id == ctx.author.id else f"de {quem}"
        await ctx.send(f"Achei mais de uma waifu {de_quem}: {nomes}. Escreva o nome com mais detalhes.")
        return None
    return achadas[0]


def _valida_alvo(ctx: commands.Context, membro: discord.Member):
    """Mensagem de erro se não puder mexer com esse membro, senão None."""
    if membro.id == ctx.author.id:
        return "Você não pode fazer isso com você mesmo 😅"
    if membro.bot:
        return "Bots não têm harem 🤖"
    return None


class Trocas(commands.Cog):
    """Presentes e trocas entre jogadores, sempre com confirmação."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    # ---------- $dar ----------
    @commands.command(name="dar", aliases=["give", "presentear", "gift"])
    @commands.guild_only()
    async def dar(self, ctx: commands.Context, membro: discord.Member, *, o_que: str):
        """Dá uma waifu ou ouro de presente. Uso: dar @membro <waifu>  ou  dar @membro ouro <quantia>"""
        erro = _valida_alvo(ctx, membro)
        if erro:
            await ctx.send(erro)
            return
        emoji = banco.emoji_moeda(ctx.guild.id)
        o_que = o_que.strip()

        # --- presente em ouro ---
        m = _OURO.match(o_que)
        if m:
            quantia = int(m.group(1))
            if quantia <= 0:
                await ctx.send("A quantia precisa ser maior que zero.")
                return
            saldo = await banco.saldo(ctx.guild.id, ctx.author.id)
            if saldo < quantia:
                await ctx.send(f"Você só tem {emoji} **{saldo}** de ouro.")
                return

            async def executar_ouro():
                restante = await banco.transferir_ouro(ctx.guild.id, ctx.author.id, membro.id, quantia)
                if restante is None:
                    return "❌ Você não tem mais ouro suficiente. Nada foi enviado."
                return (f"🎁 {ctx.author.mention} deu {emoji} **{quantia}** de ouro para {membro.mention}! "
                        f"Saldo de {ctx.author.display_name}: **{restante}**.")

            view = Confirmacao(ctx.author.id, executar_ouro)
            view.message = await ctx.send(
                f"🎁 Dar {emoji} **{quantia}** de ouro para {membro.mention}? Você ficará com **{saldo - quantia}**.",
                view=view,
            )
            return

        # --- presente em waifu ---
        escolhida = await escolher_waifu_de(ctx, ctx.author, o_que)
        if not escolhida:
            return
        character_id, nome_waifu, _ = escolhida
        ficha = await banco.ficha_waifu(ctx.guild.id, ctx.author.id, character_id)
        if not ficha:
            await ctx.send("Essa waifu não é mais sua.")
            return

        embed = discord.Embed(
            title=f"🎁 Dar {ficha['name']}?",
            description=f"{cortar(ficha['series'], 80)}\n{emoji} Valor: **{ficha['valor']}** ouro",
            color=discord.Color.pink(),
        )
        embed.set_thumbnail(url=ficha["image"])
        embed.set_footer(text=f"Para {membro.display_name}. Você deixa de ter essa waifu.")

        async def executar_waifu():
            if not await banco.transferir_waifu(ctx.guild.id, ctx.author.id, membro.id, character_id):
                return "❌ Essa waifu não é mais sua. Nada foi enviado."
            return f"🎁 {ctx.author.mention} deu **{nome_waifu}** de presente para {membro.mention}! 💖"

        view = Confirmacao(ctx.author.id, executar_waifu)
        view.message = await ctx.send(
            f"{ctx.author.mention}, confirma o presente para {membro.mention}?", embed=embed, view=view
        )

    # ---------- $trocar ----------
    @commands.command(name="trocar", aliases=["troca", "trade"])
    @commands.guild_only()
    async def trocar(self, ctx: commands.Context, membro: discord.Member, *, texto: str):
        """Propõe uma troca de waifus. Uso: trocar @membro <sua waifu> | <waifu dele(a)>"""
        erro = _valida_alvo(ctx, membro)
        if erro:
            await ctx.send(erro)
            return
        if "|" not in texto:
            await ctx.send(
                f"Separe as duas waifus com `|`. Ex.: `{ctx.clean_prefix}trocar @{membro.display_name} "
                f"<sua waifu> | <waifu dele(a)>`"
            )
            return
        minha_txt, dela_txt = (t.strip() for t in texto.split("|", 1))
        if not minha_txt or not dela_txt:
            await ctx.send("Faltou o nome de uma das waifus (use `sua waifu | waifu dele(a)`).")
            return

        minha = await escolher_waifu_de(ctx, ctx.author, minha_txt)
        if not minha:
            return
        dela = await escolher_waifu_de(ctx, membro, dela_txt)
        if not dela:
            return

        ficha_minha = await banco.ficha_waifu(ctx.guild.id, ctx.author.id, minha[0])
        ficha_dela = await banco.ficha_waifu(ctx.guild.id, membro.id, dela[0])
        if not ficha_minha or not ficha_dela:
            await ctx.send("Alguma das waifus mudou de dono, tenta de novo.")
            return

        emoji = banco.emoji_moeda(ctx.guild.id)

        def descricao(f):
            return f"**{f['name']}**\n{cortar(f['series'], 60)}\n{emoji} {f['valor']} • ⭐ {f['nota']}"

        embed = discord.Embed(title="🔄 Proposta de troca", color=discord.Color.gold())
        embed.add_field(name=f"{ctx.author.display_name} dá", value=descricao(ficha_minha), inline=True)
        embed.add_field(name=f"{membro.display_name} dá", value=descricao(ficha_dela), inline=True)
        embed.set_thumbnail(url=ficha_minha["image"])
        embed.set_image(url=ficha_dela["image"])
        embed.set_footer(text=f"{membro.display_name} tem {TEMPO_CONFIRMACAO}s pra aceitar ou recusar.")

        async def executar_troca():
            if not await banco.trocar_waifus(ctx.guild.id, ctx.author.id, minha[0], membro.id, dela[0]):
                return "❌ A troca não foi feita: alguma das waifus mudou de dono."
            return (f"🤝 Troca feita! {ctx.author.mention} ficou com **{dela[1]}** e "
                    f"{membro.mention} ficou com **{minha[1]}**.")

        view = Confirmacao(
            membro.id, executar_troca, outros_cancelam={ctx.author.id},
            rotulo_ok="Aceitar", rotulo_nao="Recusar",
        )
        view.message = await ctx.send(
            f"{membro.mention}, {ctx.author.mention} quer trocar waifus com você!", embed=embed, view=view
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(Trocas(bot))
