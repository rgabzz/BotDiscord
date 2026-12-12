import traceback

from discord.ext import commands


class Erros(commands.Cog):
    """Tratamento de erros de todos os comandos."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_command_error(self, ctx: commands.Context, error: commands.CommandError):
        if isinstance(error, commands.CommandNotFound):
            return

        if isinstance(error, commands.MissingRequiredArgument):
            await ctx.send(
                f"Faltou algo! Uso: `{ctx.clean_prefix}{ctx.command.qualified_name} {ctx.command.signature}`"
            )
        elif isinstance(error, commands.MemberNotFound):
            await ctx.send("Não achei esse membro.")
        elif isinstance(error, commands.BadArgument):
            await ctx.send("Argumento inválido. Confira o formato.")
        elif isinstance(error, commands.MissingPermissions):
            await ctx.send("Você não tem permissão pra usar esse comando.")
        elif isinstance(error, commands.BotMissingPermissions):
            faltando = ", ".join(error.missing_permissions)
            await ctx.send(f"Eu preciso destas permissões no canal: `{faltando}`")
        elif isinstance(error, commands.NoPrivateMessage):
            await ctx.send("Esse comando só funciona em servidores.")
        else:
            # Erro inesperado: mostra no terminal pra você poder corrigir
            traceback.print_exception(type(error), error, error.__traceback__)
            await ctx.send("Deu um erro inesperado 😵 (veja o terminal)")


async def setup(bot: commands.Bot):
    await bot.add_cog(Erros(bot))
