"""Ajustes do sorteio de cada jogador: wishlist, raridade e séries desativadas."""
import discord
from discord.ext import commands

from . import banco, sorteio


def cortar(texto: str, limite: int) -> str:
    return texto if len(texto) <= limite else texto[: limite - 1] + "…"


def separar_nome_serie(texto: str):
    """'Rem | Re:Zero' -> ('Rem', 'Re:Zero'). Sem '|' devolve (texto, None)."""
    if "|" in texto:
        nome, serie = texto.split("|", 1)
        return nome.strip(), (serie.strip() or None)
    return texto.strip(), None


async def pool_pronto(ctx: commands.Context) -> bool:
    if banco.pool_completo():
        return True
    await ctx.send("📥 Ainda estou baixando as personagens do AniList. Tenta de novo em instantes!")
    return False


async def escolher_personagem(ctx: commands.Context, achadas: list, termo: str):
    """Recebe linhas (id, nome, série, ...) e devolve a escolhida.
    Se não der pra decidir, avisa o jogador e devolve None."""
    if not achadas:
        await ctx.send("Não achei nenhuma personagem com esse nome.")
        return None

    exatas = [a for a in achadas if a[1].casefold() == termo.casefold()]
    if len(exatas) == 1:
        return exatas[0]
    if len(achadas) == 1:
        return achadas[0]

    candidatas = exatas or achadas
    nomes = "\n".join(f"• **{cortar(a[1], 40)}** — {cortar(a[2], 50)}" for a in candidatas[:5])
    extra = f"\n... e mais {len(candidatas) - 5}" if len(candidatas) > 5 else ""
    exemplo = f"{ctx.clean_prefix}{ctx.command.name} {candidatas[0][1]} | {candidatas[0][2]}"
    await ctx.send(f"Achei mais de uma:\n{nomes}{extra}\nSeja mais específico, ex.: `{cortar(exemplo, 150)}`")
    return None


async def escolher_serie(ctx: commands.Context, achadas: list, termo: str):
    """Igual a escolher_personagem, mas para séries: linhas (série, quantidade)."""
    if not achadas:
        await ctx.send("Não achei nenhuma série com esse nome.")
        return None

    exatas = [a for a in achadas if a[0].casefold() == termo.casefold()]
    if len(exatas) == 1:
        return exatas[0]
    if len(achadas) == 1:
        return achadas[0]

    nomes = "\n".join(f"• **{cortar(a[0], 60)}** ({a[1]})" for a in achadas[:5])
    extra = f"\n... e mais {len(achadas) - 5}" if len(achadas) > 5 else ""
    await ctx.send(f"Achei mais de uma:\n{nomes}{extra}\nEscreva o nome da série com mais detalhes.")
    return None


class Desejos(commands.Cog):
    """Wishlist, raridade e séries desativadas: mudam só o SEU sorteio."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    # ---------- Wishlist ----------
    @commands.command(name="wish")
    @commands.guild_only()
    async def wish(self, ctx: commands.Context, *, nome: str):
        """Põe uma personagem na sua wishlist. Uso: wish <nome> [| série]"""
        if not await pool_pronto(ctx):
            return
        nome, serie = separar_nome_serie(nome)
        if not nome:
            await ctx.send(f"Uso: `{ctx.clean_prefix}wish <nome> [| série]`")
            return

        achadas = banco.buscar_personagens(nome, sorteio.GENERO_POOL, serie)
        escolhida = await escolher_personagem(ctx, achadas, nome)
        if escolhida is None:
            return

        resultado = banco.adicionar_wish(ctx.guild.id, ctx.author.id, escolhida[0], sorteio.MAX_WISHLIST)
        if resultado == "ja_tem":
            await ctx.send(f"**{escolhida[1]}** já está na sua wishlist.")
        elif resultado == "cheia":
            await ctx.send(
                f"Sua wishlist está cheia ({sorteio.MAX_WISHLIST}). "
                f"Tire alguém com `{ctx.clean_prefix}unwish <nome>`."
            )
        else:
            await ctx.send(
                f"💫 **{escolhida[1]}** ({cortar(escolhida[2], 50)}) entrou na sua wishlist! "
                f"Ela tem **{sorteio.PESO_WISHLIST}x** mais chance de sair nos seus rolls."
            )

    @commands.command(name="wishlist", aliases=["wl", "desejos"])
    @commands.guild_only()
    async def wishlist(self, ctx: commands.Context, membro: discord.Member = None):
        """Mostra a wishlist (sua ou de outro membro). Uso: wishlist [@membro]"""
        membro = membro or ctx.author
        linhas = banco.lista_wish(ctx.guild.id, membro.id)

        if not linhas:
            await ctx.send(f"{membro.display_name} ainda não tem ninguém na wishlist.")
            return

        texto = ""
        mostradas = 0
        for _, nome, serie, dono_id in linhas:
            if dono_id is None:
                situacao = "🔓 livre"
            else:
                dono = ctx.guild.get_member(dono_id)
                situacao = f"🔒 de {dono.display_name if dono else 'alguém'}"
            linha = f"**{cortar(nome, 40)}** — {cortar(serie, 40)} • {situacao}\n"
            if len(texto) + len(linha) > 3900:
                break
            texto += linha
            mostradas += 1
        if mostradas < len(linhas):
            texto += f"... e mais {len(linhas) - mostradas}"

        embed = discord.Embed(
            title=f"Wishlist de {membro.display_name} ({len(linhas)}/{sorteio.MAX_WISHLIST})",
            description=texto,
            color=discord.Color.purple(),
        )
        await ctx.send(embed=embed)

    @commands.command(name="unwish")
    @commands.guild_only()
    async def unwish(self, ctx: commands.Context, *, nome: str):
        """Tira uma personagem da sua wishlist. Uso: unwish <nome> [| série]"""
        nome, serie = separar_nome_serie(nome)
        if not nome:
            await ctx.send(f"Uso: `{ctx.clean_prefix}unwish <nome> [| série]`")
            return

        termo = nome.casefold()
        serie_cf = serie.casefold() if serie else None
        achadas = [
            l for l in banco.lista_wish(ctx.guild.id, ctx.author.id)
            if termo in l[1].casefold() and (serie_cf is None or serie_cf in l[2].casefold())
        ]
        if not achadas:
            await ctx.send("Não achei ninguém com esse nome na sua wishlist.")
            return
        escolhida = await escolher_personagem(ctx, achadas, nome)
        if escolhida is None:
            return

        banco.remover_wish(ctx.guild.id, ctx.author.id, escolhida[0])
        await ctx.send(f"Tirei **{escolhida[1]}** da sua wishlist.")

    # ---------- Raridade ----------
    @commands.command(name="setrare")
    @commands.guild_only()
    async def setrare(self, ctx: commands.Context, valor: float = None):
        """Define quanto as já reivindicadas aparecem menos nos seus rolls. Uso: setrare [n]"""
        atual = banco.raridade_do_jogador(ctx.guild.id, ctx.author.id)
        if valor is None:
            await ctx.send(
                f"Sua raridade atual é **{atual:g}**. Use `{ctx.clean_prefix}setrare <n>` "
                f"(de 1 a {sorteio.RARIDADE_MAX}) para mudar."
            )
            return

        if not 1 <= valor <= sorteio.RARIDADE_MAX:
            await ctx.send(f"Use um valor de 1 a {sorteio.RARIDADE_MAX}.")
            return

        banco.definir_raridade(ctx.guild.id, ctx.author.id, valor)
        if valor == 1:
            await ctx.send("🎚️ Raridade **1**: personagens livres e já reivindicadas têm a mesma chance.")
        else:
            await ctx.send(
                f"🎚️ Raridade **{valor:g}**: as já reivindicadas agora aparecem **{valor:g}x menos** "
                "que as livres nos seus rolls (mas ainda podem sair)."
            )

    # ---------- Séries desativadas ----------
    @commands.command(name="disable")
    @commands.guild_only()
    async def disable(self, ctx: commands.Context, *, serie: str):
        """Tira uma série do seu pool. Uso: disable <série>"""
        if not await pool_pronto(ctx):
            return

        achadas = banco.buscar_series(serie, sorteio.GENERO_POOL)
        escolhida = await escolher_serie(ctx, achadas, serie)
        if escolhida is None:
            return

        nome_serie, qtd = escolhida
        if not banco.desativar_serie(ctx.guild.id, ctx.author.id, nome_serie):
            await ctx.send(f"**{nome_serie}** já está desativada.")
            return

        restante = banco.tamanho_pool_jogador(ctx.guild.id, ctx.author.id, sorteio.GENERO_POOL)
        await ctx.send(
            f"🚫 **{nome_serie}** saiu do seu pool ({qtd} personagens). "
            f"Seu pool agora tem **{restante}** personagens."
        )

    @commands.command(name="enable")
    @commands.guild_only()
    async def enable(self, ctx: commands.Context, *, serie: str):
        """Devolve ao seu pool uma série que você desativou. Uso: enable <série>"""
        desativadas = banco.series_desativadas(ctx.guild.id, ctx.author.id, sorteio.GENERO_POOL)
        termo = serie.casefold()
        achadas = [d for d in desativadas if termo in d[0].casefold()]
        escolhida = await escolher_serie(ctx, achadas, serie)
        if escolhida is None:
            return

        banco.reativar_serie(ctx.guild.id, ctx.author.id, escolhida[0])
        restante = banco.tamanho_pool_jogador(ctx.guild.id, ctx.author.id, sorteio.GENERO_POOL)
        await ctx.send(
            f"✅ **{escolhida[0]}** voltou ao seu pool. Seu pool agora tem **{restante}** personagens."
        )

    @commands.command(name="disabled")
    @commands.guild_only()
    async def disabled(self, ctx: commands.Context):
        """Mostra as séries que você desativou e o tamanho do seu pool."""
        desativadas = banco.series_desativadas(ctx.guild.id, ctx.author.id, sorteio.GENERO_POOL)
        tamanho = banco.tamanho_pool_jogador(ctx.guild.id, ctx.author.id, sorteio.GENERO_POOL)

        if not desativadas:
            await ctx.send(f"Você não desativou nenhuma série. Seu pool tem **{tamanho}** personagens.")
            return

        texto = f"Seu pool tem **{tamanho}** personagens.\n\n"
        mostradas = 0
        for nome, qtd in desativadas:
            linha = f"🚫 **{cortar(nome, 60)}** ({qtd})\n"
            if len(texto) + len(linha) > 3900:
                break
            texto += linha
            mostradas += 1
        if mostradas < len(desativadas):
            texto += f"... e mais {len(desativadas) - mostradas}"

        embed = discord.Embed(title="Séries desativadas", description=texto, color=discord.Color.dark_grey())
        await ctx.send(embed=embed)


async def setup(bot: commands.Bot):
    await bot.add_cog(Desejos(bot))
