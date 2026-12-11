import os
import traceback

import discord
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")

PREFIXO = "$"

# Cada item é "pasta.arquivo" (sem o .py).
# Pra adicionar uma função nova: crie o arquivo na pasta e coloque o nome aqui.
EXTENSOES = [
    "erros",
    "outras_funcoes.basico",
    "outras_funcoes.enquetes",
    "mod.moderacao",
    "mini_mudae.waifus",
    "mini_mudae.economia",
    "mini_mudae.reset",
    "mini_mudae.tempo",
]

intents = discord.Intents.default()
intents.message_content = True


class MeuBot(commands.Bot):
    async def setup_hook(self):
        for extensao in EXTENSOES:
            try:
                await self.load_extension(extensao)
                print(f"Carregado: {extensao}")
            except Exception:
                print(f"ERRO ao carregar {extensao}:")
                traceback.print_exc()

    async def on_ready(self):
        print(f"Bot online como {self.user}")


bot = MeuBot(command_prefix=PREFIXO, intents=intents)

if not TOKEN:
    raise SystemExit("Defina DISCORD_TOKEN no arquivo .env")

bot.run(TOKEN)
