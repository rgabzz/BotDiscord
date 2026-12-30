"""$help: lista todos os comandos, separados por categoria, e explica um comando específico."""
import discord
from discord.ext import commands

# Comando novo? Coloque aqui: (nome, como usar, o que faz)
CATEGORIAS = [
    ("🎲", "Rolls e waifus", [
        ("w", "", "Sorteia uma waifu pra pegar"),
        ("tu", "[@membro]", "Tempo do claim e rolls restantes"),
        ("rolls", "", "Usa 1 recarga pra voltar ao máximo de rolls (ganha em boss e desafio)"),
        ("buscar", "<nome>", "Procura uma personagem"),
        ("serie", "<obra>", "Personagens de uma obra"),
        ("caras", "", "Top 100 mais caras"),
        ("wish", "<nome>", "Põe na sua wishlist (5 vagas; medalha aumenta)"),
        ("unwish", "<nome>", "Tira da wishlist"),
        ("wishlist", "[@membro]", "Mostra a wishlist"),
    ]),
    ("💖", "Harem e ouro", [
        ("harem", "[@membro]", "Coleção de waifus"),
        ("harem nome", "<texto>", "Nome do seu harem"),
        ("harem cor", "<#hex>", "Cor do seu harem"),
        ("harem descricao", "<texto>", "Descrição do seu harem"),
        ("harem foto", "<waifu>", "Foto do seu harem"),
        ("harem limpar", "", "Volta o harem ao padrão"),
        ("ver", "<waifu>", "Ficha de uma waifu sua"),
        ("saldo", "", "Seu ouro e perfil"),
        ("daily", "", "Ouro diário (100, mas pode vir de 125 a 1000)"),
        ("vender", "<waifu>", "Vende uma waifu"),
        ("loja", "", "Waifus livres à venda (troca a cada 3 h)"),
        ("comprar", "<número>", "Compra uma waifu da loja"),
        ("dar", "@membro <waifu | ouro x>", "Dá um presente"),
        ("trocar", "@membro <sua> | <dele>", "Propõe uma troca"),
        ("top", "[valor | quantidade]", "Ranking do servidor"),
        ("emoji", "[emoji]", "Emoji do ouro (trocar: quem gerencia o servidor)"),
    ]),
    ("🍀", "Medalhas", [
        ("medalhas", "[número]", "Suas medalhas e o efeito de cada uma"),
        ("upar", "<número>", "Compra ou melhora uma medalha com ouro"),
        ("garantir", "<wishlist | obra>", "Roll garantido (Bênção Divina)"),
        ("renovar", "", "Reinicia rolls e claim (Fortuna Celestial)"),
    ]),
    ("🎮", "Jogos", [
        ("duelo", "@membro <sua> | <dele>", "Duas waifus brigam"),
        ("boss", "<prêmio> [vida]", "🔒 Admin: todos atacam um boss"),
        ("corrida", "", "🔒 Admin: corrida de cavalos com apostas"),
        ("roleta", "", "Roleta com apostas"),
        ("desafio", "<prêmio> [top]", "🔒 Admin: adivinhe a waifu borrada"),
        ("anime", "<prêmio>", "🔒 Admin: adivinhe o anime pela cena"),
        ("conquistas", "[@membro]", "Suas conquistas do mini-mudae"),
    ]),
    ("🎵", "Música", [
        ("tocar", "<link ou nome>", "Toca o áudio de um vídeo do YouTube"),
        ("pausar", "", "Pausa a música"),
        ("continuar", "", "Retoma a música"),
        ("pular", "", "Vai pra próxima"),
        ("fila", "", "Próximas músicas"),
        ("parar", "", "Limpa a fila e sai da call"),
    ]),
    ("🧰", "Utilidades e moderação", [
        ("help", "[comando]", "Esta ajuda"),
        ("ping", "", "Testa se o bot está vivo"),
        ("dado", "[lados]", "Rola um dado"),
        ("lembrete", "<minutos> <texto>", "Te lembra depois"),
        ("enquete", '"Pergunta" "Op 1" "Op 2"', "Cria uma enquete"),
        ("encerrarenquete", "", "Encerra a enquete do canal"),
        ("limpar", "<quantidade>", "🔒 Apaga mensagens (Gerenciar Mensagens)"),
        ("resetar", "", "🔒 Admin: zera o jogo do servidor"),
    ]),
]


class Ajuda(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="help", aliases=["ajuda", "comandos"])
    async def ajuda(self, ctx: commands.Context, *, nome: str = None):
        """Mostra os comandos. Uso: help [comando]"""
        p = ctx.clean_prefix
        if nome:
            await self._detalhe(ctx, nome.removeprefix(p).lower())
            return

        embed = discord.Embed(
            title="📖 Comandos do bot",
            description=f"Use `{p}help <comando>` pra ver os atalhos. 🔒 = precisa de permissão.",
            color=discord.Color.blurple(),
        )
        for emoji, categoria, itens in CATEGORIAS:
            # o Discord limita cada campo a 1024 caracteres, então divide se precisar
            blocos = [""]
            for comando, uso, texto in itens:
                chamada = f"{p}{comando} {uso}".strip()
                linha = f"`{chamada}` {texto}\n"
                if len(blocos[-1]) + len(linha) > 1024:
                    blocos.append("")
                blocos[-1] += linha
            for i, bloco in enumerate(blocos):
                titulo = f"{emoji} {categoria}" + (" (cont.)" if i else "")
                embed.add_field(name=titulo, value=bloco, inline=False)
        await ctx.send(embed=embed)

    async def _detalhe(self, ctx: commands.Context, nome: str):
        comando = self.bot.get_command(nome)
        if comando is None:
            await ctx.send(f"Não conheço esse comando. Veja a lista com `{ctx.clean_prefix}help`.")
            return
        nome = comando.qualified_name
        uso, texto = next(
            ((u, t) for _, _, itens in CATEGORIAS for c, u, t in itens if c == nome),
            (comando.signature, comando.help or "Sem descrição."),
        )
        chamada = f"{ctx.clean_prefix}{nome} {uso}".strip()
        embed = discord.Embed(title=f"`{chamada}`", description=texto, color=discord.Color.blurple())
        if comando.aliases:
            embed.add_field(name="Atalhos", value=", ".join(f"`{ctx.clean_prefix}{a}`" for a in comando.aliases))
        await ctx.send(embed=embed)


async def setup(bot: commands.Bot):
    await bot.add_cog(Ajuda(bot))
