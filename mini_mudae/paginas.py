"""Paginação com botões ◀ ▶, usada pela coleção, pelo $serie e por outros comandos de lista."""
import discord
from discord.ext import commands


class Paginador(discord.ui.View):
    """Mostra uma lista de embeds, uma página por vez. Só quem pediu consegue virar a página."""

    def __init__(self, autor_id: int, paginas: list[discord.Embed], timeout: float = 120):
        super().__init__(timeout=timeout)
        self.autor_id = autor_id
        self.paginas = paginas
        self.indice = 0
        self.message = None
        self._atualizar_botoes()

    def _atualizar_botoes(self):
        self.anterior.disabled = self.indice <= 0
        self.proxima.disabled = self.indice >= len(self.paginas) - 1
        self.contador.label = f"{self.indice + 1}/{len(self.paginas)}"

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.autor_id:
            await interaction.response.send_message(
                "Só quem usou o comando pode virar a página. Use o comando você também 😉",
                ephemeral=True,
            )
            return False
        return True

    async def _mostrar(self, interaction: discord.Interaction):
        self._atualizar_botoes()
        await interaction.response.edit_message(embed=self.paginas[self.indice], view=self)

    @discord.ui.button(emoji="◀", style=discord.ButtonStyle.secondary)
    async def anterior(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.indice = max(0, self.indice - 1)
        await self._mostrar(interaction)

    @discord.ui.button(label="1/1", style=discord.ButtonStyle.secondary, disabled=True)
    async def contador(self, interaction: discord.Interaction, button: discord.ui.Button):
        pass  # só mostra "página/total"; fica sempre desativado

    @discord.ui.button(emoji="▶", style=discord.ButtonStyle.secondary)
    async def proxima(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.indice = min(len(self.paginas) - 1, self.indice + 1)
        await self._mostrar(interaction)

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True
        if self.message:
            try:
                await self.message.edit(view=self)
            except discord.HTTPException:
                pass


def montar_paginas(linhas: list[str], por_pagina: int, criar_embed) -> list[discord.Embed]:
    """Divide as linhas em páginas. `criar_embed(texto, pagina, total)` devolve o embed de cada página."""
    blocos = [linhas[i:i + por_pagina] for i in range(0, len(linhas), por_pagina)] or [[]]
    total = len(blocos)
    return [criar_embed("\n".join(bloco), i + 1, total) for i, bloco in enumerate(blocos)]


async def enviar_paginado(ctx: commands.Context, paginas: list[discord.Embed]):
    """Manda a primeira página; se houver mais de uma, junta os botões ◀ ▶."""
    if len(paginas) == 1:
        await ctx.send(embed=paginas[0])
        return
    view = Paginador(ctx.author.id, paginas)
    view.message = await ctx.send(embed=paginas[0], view=view)
