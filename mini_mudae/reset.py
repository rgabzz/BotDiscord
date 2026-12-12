import discord
from discord.ext import commands

from . import banco


class ConfirmarReset(discord.ui.View):
    def __init__(self, autor_id: int, guild_id: int):
        super().__init__(timeout=30)
        self.autor_id = autor_id
        self.guild_id = guild_id
        self.message = None

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.autor_id:
            await interaction.response.send_message(
                "Só quem usou o comando pode responder.", ephemeral=True
            )
            return False
        return True

    @discord.ui.button(label="Confirmar reset", emoji="⚠️", style=discord.ButtonStyle.danger)
    async def confirmar(self, interaction: discord.Interaction, button: discord.ui.Button):
        waifus, jogadores = await banco.resetar_servidor(self.guild_id)
        await interaction.response.edit_message(
            content=(
                f"✅ Tudo reiniciado! Foram apagadas **{waifus}** waifus "
                f"e os dados de **{jogadores}** jogadores."
            ),
            view=None,
        )
        self.stop()

    @discord.ui.button(label="Cancelar", style=discord.ButtonStyle.secondary)
    async def cancelar(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content="Reset cancelado. Nada foi apagado.", view=None)
        self.stop()

    async def on_timeout(self):
        if self.message:
            try:
                await self.message.edit(content="⌛ Tempo esgotado. Nada foi apagado.", view=None)
            except discord.HTTPException:
                pass


class Reset(commands.Cog):
    """Reinício do jogo de waifus (só administradores)."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="resetar", aliases=["reset"])
    @commands.guild_only()
    @commands.has_permissions(administrator=True)
    async def resetar(self, ctx: commands.Context):
        """Apaga waifus, esmeraldas e tempos de espera de TODOS os jogadores do servidor."""
        waifus, jogadores = await banco.contagem_servidor(ctx.guild.id)
        view = ConfirmarReset(ctx.author.id, ctx.guild.id)
        view.message = await ctx.send(
            f"⚠️ **Atenção!** Isso vai apagar **{waifus}** waifus e as esmeraldas e o tempo de espera "
            f"de **{jogadores}** jogadores deste servidor. **Não dá pra desfazer.** Quer continuar?",
            view=view,
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(Reset(bot))
