"""Leva os dados do waifus.db antigo (SQLite) para o Postgres/Neon.

    python migrar_sqlite.py [caminho/do/waifus.db]

Só use se você já tinha waifus/esmeraldas no bot antigo. Pode rodar mais de uma vez
(não duplica nada; o que já existe no Postgres é mantido).
"""
import asyncio
import os
import sqlite3
import sys

from dotenv import load_dotenv

from mini_mudae import banco

load_dotenv()


async def main():
    caminho = sys.argv[1] if len(sys.argv) > 1 else "waifus.db"
    if not os.path.exists(caminho):
        sys.exit(f"Não achei {caminho}.")
    url = os.getenv("DATABASE_URL")
    if not url:
        sys.exit("Defina DATABASE_URL no .env ou no ambiente.")

    lite = sqlite3.connect(caminho)
    colunas_w = {r[1] for r in lite.execute("PRAGMA table_info(waifus)")}
    colunas_j = {r[1] for r in lite.execute("PRAGMA table_info(jogadores)")}
    sel_w = "guild_id, character_id, name, series, image, owner_id, " + (
        "nota, valor" if {"nota", "valor"} <= colunas_w else "0, 0")
    waifus = lite.execute(f"SELECT {sel_w} FROM waifus").fetchall()
    sel_j = "guild_id, user_id, esmeraldas, ultimo_claim, " + (
        "rolls_usados, rolls_inicio" if "rolls_usados" in colunas_j else "0, 0")
    jogadores = lite.execute(f"SELECT {sel_j} FROM jogadores").fetchall()

    await banco.conectar(url)
    try:
        async with banco._pool.acquire() as con:
            async with con.transaction():
                await con.executemany(
                    "INSERT INTO waifus (guild_id, character_id, name, series, image, owner_id, nota, valor) "
                    "VALUES ($1,$2,$3,$4,$5,$6,$7,$8) ON CONFLICT DO NOTHING",
                    waifus,
                )
                await con.executemany(
                    "INSERT INTO jogadores (guild_id, user_id, esmeraldas, ultimo_claim, rolls_usados, rolls_inicio) "
                    "VALUES ($1,$2,$3,$4,$5,$6) ON CONFLICT DO NOTHING",
                    jogadores,
                )
        print(f"Migrado: {len(waifus)} waifus e {len(jogadores)} jogadores.")
    finally:
        await banco.fechar()


if __name__ == "__main__":
    asyncio.run(main())
