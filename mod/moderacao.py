import discord
from discord.ext import commands


class Moderacao(commands.Cog):
    """Comandos de moderação."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="limpar", aliases=["clear", "purge"])
    @commands.guild_only()
    @commands.has_permissions(manage_messages=True)
    @commands.bot_has_permissions(manage_messages=True, read_message_history=True)
    async def limpar(self, ctx: commands.Context, quantidade: int):
        """Apaga as últimas mensagens do canal. Uso: limpar <quantidade>"""
        if not 1 <= quantidade <= 100:
            await ctx.send("Escolha uma quantidade entre 1 e 100.")
            return

        # Apaga a mensagem do próprio comando, depois as anteriores
        await ctx.message.delete()

        try:
            apagadas = await ctx.channel.purge(limit=quantidade)
        except discord.HTTPException:
            await ctx.send("Não consegui apagar as mensagens 😕", delete_after=5)
            return

        await ctx.send(f"🧹 {len(apagadas)} mensagens apagadas.", delete_after=5)


async def setup(bot: commands.Bot):
    await bot.add_cog(Moderacao(bot))
