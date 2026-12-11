import shlex

import discord
from discord.ext import commands


class BotaoEnquete(discord.ui.Button):
    def __init__(self, indice, opcao):
        super().__init__(
            label=opcao,
            style=discord.ButtonStyle.primary,
            custom_id=f"enquete_opcao_{indice}",
        )
        self.indice = indice

    async def callback(self, interaction: discord.Interaction):
        view = self.view

        if view.encerrada:
            await interaction.response.send_message(
                "Essa enquete já foi encerrada!",
                ephemeral=True,
            )
            return

        # Registra ou altera o voto
        voto_anterior = view.votos.get(interaction.user.id)
        view.votos[interaction.user.id] = self.indice

        if voto_anterior is None:
            mensagem = "Seu voto foi registrado! ✅"
        elif voto_anterior == self.indice:
            mensagem = "Você já votou nessa opção!"
        else:
            mensagem = "Seu voto foi alterado! 🔄"

        await interaction.response.send_message(mensagem, ephemeral=True)

        # Atualiza a contagem na enquete
        await interaction.message.edit(embed=view.criar_embed())


class EnqueteView(discord.ui.View):
    def __init__(self, autor, pergunta, opcoes, tempo, ativas, canal_id):
        super().__init__(timeout=tempo * 60)

        self.autor_id = autor.id
        self.pergunta = pergunta
        self.opcoes = opcoes
        self.votos = {}
        self.encerrada = False
        self.mensagem = None

        # Referência à lista de enquetes ativas (guardada no cog)
        self.ativas = ativas
        self.canal_id = canal_id

        for i, opcao in enumerate(opcoes):
            self.add_item(BotaoEnquete(i, opcao))

    def criar_embed(self):
        total = len(self.votos)

        descricao = ""

        for i, opcao in enumerate(self.opcoes):
            quantidade = sum(1 for voto in self.votos.values() if voto == i)
            porcentagem = (quantidade / total) * 100 if total > 0 else 0

            descricao += (
                f"**{i + 1}. {opcao}**\n"
                f"Votos: `{quantidade}` ({porcentagem:.1f}%)\n\n"
            )

        embed = discord.Embed(
            title=f"📊 {self.pergunta}",
            description=descricao,
            color=discord.Color.blurple(),
        )

        embed.add_field(name="Total de votos", value=f"🗳️ {total}", inline=True)

        embed.add_field(
            name="Status",
            value="🔴 Encerrada" if self.encerrada else "🟢 Aberta",
            inline=True,
        )

        embed.set_footer(
            text="Clique em uma opção para votar."
            if not self.encerrada
            else "Esta enquete foi encerrada."
        )

        return embed

    async def encerrar(self):
        if self.encerrada:
            return

        self.encerrada = True

        # Desativa todos os botões
        for item in self.children:
            item.disabled = True

        # Atualiza a mensagem original
        if self.mensagem:
            try:
                await self.mensagem.edit(embed=self.criar_embed(), view=self)
            except discord.NotFound:
                pass

        # Remove da lista de enquetes ativas
        if self.ativas.get(self.canal_id) is self:
            self.ativas.pop(self.canal_id, None)

        self.stop()

    async def on_timeout(self):
        await self.encerrar()


class Enquetes(commands.Cog):
    """Sistema de enquetes com botões."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        # Enquetes ativas, organizadas por canal
        self.ativas = {}

    @commands.command(name="enquete")
    @commands.guild_only()
    async def enquete(self, ctx: commands.Context, *, argumentos: str):
        try:
            partes = shlex.split(argumentos)
        except ValueError:
            await ctx.send("Erro na formatação. Verifique as aspas.")
            return

        tempo = 60

        # Identifica o parâmetro --tempo
        if "--tempo" in partes:
            indice = partes.index("--tempo")

            if indice + 1 >= len(partes):
                await ctx.send("Informe o tempo em minutos.")
                return

            try:
                tempo = int(partes[indice + 1])
            except ValueError:
                await ctx.send("O tempo precisa ser um número inteiro.")
                return

            del partes[indice:indice + 2]

        if not 1 <= tempo <= 10080:
            await ctx.send("O tempo deve ser entre 1 e 10080 minutos.")
            return

        if len(partes) < 3:
            await ctx.send(
                f'Uso: `{ctx.clean_prefix}enquete "Pergunta" "Opção 1" "Opção 2"`'
            )
            return

        pergunta = partes[0]
        opcoes = partes[1:]

        if len(opcoes) > 10:
            await ctx.send("Uma enquete pode ter no máximo 10 opções.")
            return

        if len(pergunta) > 200:
            await ctx.send("A pergunta pode ter no máximo 200 caracteres.")
            return

        if any(len(opcao) > 80 for opcao in opcoes):
            await ctx.send("Cada opção pode ter no máximo 80 caracteres.")
            return

        if ctx.channel.id in self.ativas:
            await ctx.send("Já existe uma enquete ativa neste canal!")
            return

        view = EnqueteView(ctx.author, pergunta, opcoes, tempo, self.ativas, ctx.channel.id)

        mensagem = await ctx.send(embed=view.criar_embed(), view=view)

        view.mensagem = mensagem
        self.ativas[ctx.channel.id] = view

    @commands.command(name="encerrarenquete")
    @commands.guild_only()
    async def encerrar_enquete(self, ctx: commands.Context):
        view = self.ativas.get(ctx.channel.id)

        if not view:
            await ctx.send("Não existe nenhuma enquete ativa neste canal.")
            return

        if (
            ctx.author.id != view.autor_id
            and not ctx.author.guild_permissions.manage_messages
        ):
            await ctx.send("Apenas quem criou a enquete ou a moderação pode encerrá-la.")
            return

        await view.encerrar()
        await ctx.send("🔒 Enquete encerrada com sucesso!")


async def setup(bot: commands.Bot):
    await bot.add_cog(Enquetes(bot))
