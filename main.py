import os

import discord
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")

PREFIXO = "$"

# Cada nome aqui é um arquivo .py com uma função do bot.
# Se você mover os arquivos para uma pasta (ex: cogs/), troque por "cogs.basico", etc.
EXTENSOES = [
    "erros",
    "Outras_Funções.basico",
    "Outras_Funções.enquetes",
    "Mini-Mudae.waifus",
    "Mini-Mudae.economia",
    "Mini-Mudae.reset",
    "mod.moderacao",
]

intents = discord.Intents.default()
intents.message_content = True


class MeuBot(commands.Bot):
    async def setup_hook(self):
        for extensao in EXTENSOES:
            await self.load_extension(extensao)
            print(f"Carregado: {extensao}")

    async def on_ready(self):
        print(f"Bot online como {self.user}")


bot = MeuBot(command_prefix=PREFIXO, intents=intents)

if not TOKEN:
    raise SystemExit("Defina DISCORD_TOKEN no arquivo .env")

bot.run(TOKEN)
