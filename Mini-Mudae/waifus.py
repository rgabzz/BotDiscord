import random
import sqlite3

import aiohttp
import discord
from discord.ext import commands

ANILIST_URL = "https://graphql.anilist.co"
PAGINAS = 40  # sorteia entre as ~2000 personagens mais favoritadas (40 páginas x 50)

QUERY = """
query ($page: Int) {
  Page(page: $page, perPage: 50) {
    characters(sort: FAVOURITES_DESC) {
      id
      gender
      name { full }
      image { large }
      media(perPage: 1) { nodes { title { romaji } } }
    }
  }
}
"""


# ---------- API do AniList ----------
async def buscar_waifu():
    """Sorteia uma personagem feminina do AniList. Retorna um dict ou None."""
    async with aiohttp.ClientSession() as sessao:
        for _ in range(5):  # tenta algumas vezes caso a página venha sem resultado
            pagina = random.randint(1, PAGINAS)
            try:
                async with sessao.post(
                    ANILIST_URL,
                    json={"query": QUERY, "variables": {"page": pagina}},
                    timeout=aiohttp.ClientTimeout(total=10),
                ) as resp:
                    if resp.status != 200:
                        continue
                    dados = await resp.json()
            except aiohttp.ClientError:
                continue

            candidatas = [
                c
                for c in dados["data"]["Page"]["characters"]
                if c["gender"] == "Female"
                and c["image"]["large"]
                and "default.jpg" not in c["image"]["large"]
            ]
            if not candidatas:
                continue

            c = random.choice(candidatas)
            midias = c["media"]["nodes"]
            return {
                "id": c["id"],
                "name": c["name"]["full"],
                "series": midias[0]["title"]["romaji"] if midias else "Desconhecida",
                "image": c["image"]["large"],
            }
    return None


# ---------- Botão de claim ----------
class ClaimView(discord.ui.View):
    def __init__(self, waifu: dict, db: sqlite3.Connection):
        super().__init__(timeout=60)
        self.waifu = waifu
        self.db = db
        self.message = None

    @discord.ui.button(label="Claim", emoji="💖", style=discord.ButtonStyle.primary)
    async def claim(self, interaction: discord.Interaction, button: discord.ui.Button):
        w = self.waifu
        try:
            with self.db:
                self.db.execute(
                    "INSERT INTO waifus VALUES (?, ?, ?, ?, ?, ?)",
                    (interaction.guild_id, w["id"], w["name"], w["series"], w["image"], interaction.user.id),
                )
        except sqlite3.IntegrityError:
            await interaction.response.send_message("Essa waifu já tem dono 😢", ephemeral=True)
            return

        embed = interaction.message.embeds[0]
        embed.color = discord.Color.gold()
        embed.set_footer(text=f"💖 Reivindicada por {interaction.user.display_name}")
        button.disabled = True
        await interaction.response.edit_message(embed=embed, view=self)
        self.stop()

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True
        if self.message:
            try:
                await self.message.edit(view=self)
            except discord.HTTPException:
                pass


# ---------- Cog ----------
class Waifus(commands.Cog):
    """Sistema de waifus: sortear, reivindicar e ver coleção."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.db = sqlite3.connect("waifus.db")
        self.db.execute(
            """
            CREATE TABLE IF NOT EXISTS waifus (
                guild_id     INTEGER NOT NULL,
                character_id INTEGER NOT NULL,
                name         TEXT    NOT NULL,
                series       TEXT    NOT NULL,
                image        TEXT    NOT NULL,
                owner_id     INTEGER NOT NULL,
                PRIMARY KEY (guild_id, character_id)
            )
            """
        )
        self.db.commit()

    async def cog_unload(self):
        self.db.close()

    def dono_da_waifu(self, guild_id: int, character_id: int):
        row = self.db.execute(
            "SELECT owner_id FROM waifus WHERE guild_id = ? AND character_id = ?",
            (guild_id, character_id),
        ).fetchone()
        return row[0] if row else None

    @commands.command(name="w", aliases=["waifu", "roll"])
    @commands.guild_only()
    async def rolar(self, ctx: commands.Context):
        """Sorteia uma waifu."""
        async with ctx.typing():
            waifu = await buscar_waifu()

        if waifu is None:
            await ctx.send("Não consegui buscar uma waifu agora, tenta de novo 😅")
            return

        embed = discord.Embed(title=waifu["name"], description=waifu["series"], color=discord.Color.pink())
        embed.set_image(url=waifu["image"])

        dono_id = self.dono_da_waifu(ctx.guild.id, waifu["id"])
        if dono_id:
            membro = ctx.guild.get_member(dono_id)
            nome = membro.display_name if membro else "alguém"
            embed.color = discord.Color.gold()
            embed.set_footer(text=f"💖 Já pertence a {nome}")
            await ctx.send(embed=embed)
            return

        view = ClaimView(waifu, self.db)
        view.message = await ctx.send(embed=embed, view=view)

    @commands.command(name="colecao", aliases=["harem", "mm"])
    @commands.guild_only()
    async def colecao(self, ctx: commands.Context, membro: discord.Member = None):
        """Mostra a coleção de waifus. Uso: colecao [@membro]"""
        membro = membro or ctx.author
        linhas = self.db.execute(
            "SELECT name, series FROM waifus WHERE guild_id = ? AND owner_id = ? ORDER BY name",
            (ctx.guild.id, membro.id),
        ).fetchall()

        if not linhas:
            await ctx.send(f"{membro.display_name} ainda não tem nenhuma waifu.")
            return

        texto = "\n".join(f"**{nome}** — {serie}" for nome, serie in linhas[:40])
        if len(linhas) > 40:
            texto += f"\n... e mais {len(linhas) - 40}"
        embed = discord.Embed(
            title=f"Coleção de {membro.display_name} ({len(linhas)})",
            description=texto,
            color=discord.Color.pink(),
        )
        await ctx.send(embed=embed)


async def setup(bot: commands.Bot):
    await bot.add_cog(Waifus(bot))
