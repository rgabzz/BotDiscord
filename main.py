import os
import traceback

import discord
from discord.ext import commands
from dotenv import load_dotenv

import keepalive
from mini_mudae import banco
from mini_mudae.waifus import FORMULA_VALOR, calcular_nota_valor

load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")

PREFIXO = "$"

# Cada item é "pasta.arquivo" (sem o .py).
# Pra adicionar uma função nova: crie o arquivo na pasta e coloque o nome aqui.
EXTENSOES = [
    "erros",
    "outras_funcoes.ajuda",
    "outras_funcoes.basico",
    "outras_funcoes.enquetes",
    "outras_funcoes.musica",
    "mod.moderacao",
    "mini_mudae.waifus",
    "mini_mudae.harem",
    "mini_mudae.catalogo",
    "mini_mudae.trocas",
    "mini_mudae.ranking",
    "mini_mudae.economia",
    "mini_mudae.reset",
    "mini_mudae.tempo",
    "mini_mudae.wishlist",
    "mini_mudae.apostas",
    "mini_mudae.desafio",
    "mini_mudae.anime",
    "mini_mudae.conquistas",
    "mini_mudae.duelo",
    "mini_mudae.boss",
    "mini_mudae.loja",
    "mini_mudae.medalhas",
]

intents = discord.Intents.default()
intents.message_content = True


class MeuBot(commands.Bot):
    runner_saude = None

    async def setup_hook(self):
        await banco.conectar()  # PostgreSQL (Neon), via DATABASE_URL
        try:
            # o valor das waifus mudou: atualiza as que já têm dono (roda só 1 vez por versão da conta)
            n = await banco.recalcular_valores(calcular_nota_valor, FORMULA_VALOR)
            if n:
                print(f"Valores recalculados: {n} waifus.")
        except Exception:
            traceback.print_exc()
        self.runner_saude = await keepalive.iniciar()  # só sobe se existir $PORT

        for extensao in EXTENSOES:
            try:
                await self.load_extension(extensao)
                print(f"Carregado: {extensao}")
            except Exception:
                print(f"ERRO ao carregar {extensao}:")
                traceback.print_exc()

    async def close(self):
        if self.runner_saude:
            await self.runner_saude.cleanup()
        await banco.fechar()
        await super().close()

    async def on_ready(self):
        print(f"Bot online como {self.user}")


bot = MeuBot(command_prefix=PREFIXO, intents=intents, help_command=None)

if not TOKEN:
    raise SystemExit("Defina DISCORD_TOKEN no arquivo .env")

bot.run(TOKEN)
