"""Importa TODAS as personagens femininas do AniList pro banco (Postgres/Neon).

Por que varrer por ID? O AniList corta qualquer busca ordenada em 100 páginas
(50 por página = 5.000 personagens), então não dá pra listar o catálogo inteiro
pelo ranking de favoritos. Aqui pedimos blocos de 50 IDs por vez (`id_in`),
filtramos as personagens femininas com imagem e gravamos tudo no banco.

Uso (rode no seu PC, com DATABASE_URL apontando pro Neon, NÃO precisa rodar no Render):

    python importar_anilist.py                # varre e retoma de onde parou
    python importar_anilist.py --recomecar    # volta pro ID 1
    python importar_anilist.py --so-rank      # só recalcula o ranking
    python importar_anilist.py --inicio 1 --fim 20000   # teste rápido

É retomável: o progresso fica na tabela `meta`. Respeita o limite de requisições
do AniList (90/min) e espera quando levar 429. Leva algumas horas na primeira vez.
Pode rodar de novo de vez em quando pra pegar personagens novas e atualizar favoritos.
"""
import argparse
import asyncio
import os
import sys
import time

import aiohttp
from dotenv import load_dotenv

from mini_mudae import banco

load_dotenv()

ANILIST_URL = os.getenv("ANILIST_URL", "https://graphql.anilist.co")
POR_REQUISICAO = 50
INTERVALO_MIN = float(os.getenv("ANILIST_INTERVALO", "0.8"))  # ~75 req/min, abaixo do limite de 90
LOTES_VAZIOS_PARA_PARAR = 200   # 200 x 50 = 10.000 IDs seguidos sem nada => acabou o catálogo
SALVAR_A_CADA = 10              # grava no banco e salva o progresso a cada N requisições
CHAVE_PROGRESSO = "importar_proximo_id"

QUERY = """
query ($ids: [Int]) {
  Page(page: 1, perPage: 50) {
    characters(id_in: $ids) {
      id
      gender
      favourites
      name { full }
      image { large }
      media(perPage: 1, sort: POPULARITY_DESC) { nodes { title { romaji } } }
    }
  }
}
"""


class AniListIndisponivel(Exception):
    pass


async def pedir_lote(sessao: aiohttp.ClientSession, ids: list[int]) -> list[dict]:
    """Busca até 50 personagens por ID. Trata 429 e erros temporários com retentativas."""
    for tentativa in range(8):
        try:
            async with sessao.post(
                ANILIST_URL,
                json={"query": QUERY, "variables": {"ids": ids}},
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp:
                if resp.status == 429:
                    espera = int(resp.headers.get("Retry-After", "60")) + 1
                    print(f"  limite do AniList (429): esperando {espera}s...")
                    await asyncio.sleep(espera)
                    continue
                if resp.status >= 500:
                    raise aiohttp.ClientError(f"HTTP {resp.status}")
                dados = await resp.json(content_type=None)
                if resp.status != 200 or dados.get("errors"):
                    raise aiohttp.ClientError(f"HTTP {resp.status}: {dados.get('errors')}")
                return dados["data"]["Page"]["characters"]
        except (aiohttp.ClientError, asyncio.TimeoutError) as e:
            espera = min(5 * 2**tentativa, 120)
            print(f"  erro ({e}); tentando de novo em {espera}s...")
            await asyncio.sleep(espera)
    raise AniListIndisponivel(f"AniList não respondeu para os IDs {ids[0]}-{ids[-1]}")


def filtrar(personagens: list[dict], incluir_sem_obra: bool) -> list[tuple]:
    """Fica só com personagens femininas, com imagem de verdade (e com obra, por padrão)."""
    linhas = []
    for c in personagens:
        if c.get("gender") != "Female":
            continue
        imagem = (c.get("image") or {}).get("large")
        if not imagem or "default.jpg" in imagem:
            continue
        nome = ((c.get("name") or {}).get("full") or "").strip()
        if not nome:
            continue
        midias = ((c.get("media") or {}).get("nodes")) or []
        if not midias and not incluir_sem_obra:
            continue
        serie = midias[0]["title"]["romaji"] if midias else "Desconhecida"
        linhas.append((c["id"], nome, serie or "Desconhecida", imagem, c.get("favourites") or 0))
    return linhas


async def gravar(pool, linhas: list[tuple]):
    if not linhas:
        return
    async with pool.acquire() as con:
        await con.executemany(
            """
            INSERT INTO personagens (id, name, series, image, favoritos)
            VALUES ($1, $2, $3, $4, $5)
            ON CONFLICT (id) DO UPDATE SET
                name = excluded.name, series = excluded.series,
                image = excluded.image, favoritos = excluded.favoritos
            """,
            linhas,
        )


async def salvar_progresso(pool, proximo_id: int):
    async with pool.acquire() as con:
        await con.execute(
            """
            INSERT INTO meta (chave, valor) VALUES ($1, $2)
            ON CONFLICT (chave) DO UPDATE SET valor = excluded.valor
            """,
            CHAVE_PROGRESSO, str(proximo_id),
        )


async def ler_progresso(pool) -> int:
    async with pool.acquire() as con:
        v = await con.fetchval("SELECT valor FROM meta WHERE chave = $1", CHAVE_PROGRESSO)
    return int(v) if v else 1


async def calcular_ranking(pool):
    """Posição de cada personagem por favoritos (1 = mais favoritada). Ranking denso 1..N."""
    print("Calculando ranking...")
    async with pool.acquire() as con:
        await con.execute(
            """
            UPDATE personagens p SET rank = r.rn
            FROM (SELECT id, ROW_NUMBER() OVER (ORDER BY favoritos DESC, id) AS rn FROM personagens) r
            WHERE p.id = r.id AND p.rank IS DISTINCT FROM r.rn
            """
        )
        total = await con.fetchval("SELECT COUNT(*) FROM personagens")
    print(f"Ranking pronto: {total} personagens no catálogo.")


async def varrer(pool, inicio: int, fim: int | None, incluir_sem_obra: bool):
    atual = inicio
    vazios = 0
    pendentes: list[tuple] = []
    requisicoes = 0
    guardadas_total = 0
    t0 = time.monotonic()
    ultima = 0.0

    try:
        async with aiohttp.ClientSession(headers={"Accept": "application/json"}) as sessao:
            while fim is None or atual <= fim:
                limite = atual + POR_REQUISICAO - 1
                if fim is not None:
                    limite = min(limite, fim)
                ids = list(range(atual, limite + 1))

                # respeita o intervalo mínimo entre requisições
                espera = INTERVALO_MIN - (time.monotonic() - ultima)
                if espera > 0:
                    await asyncio.sleep(espera)
                ultima = time.monotonic()

                personagens = await pedir_lote(sessao, ids)
                requisicoes += 1
                vazios = 0 if personagens else vazios + 1
                novas = filtrar(personagens, incluir_sem_obra)
                pendentes.extend(novas)
                atual = limite + 1

                if requisicoes % SALVAR_A_CADA == 0:
                    await gravar(pool, pendentes)
                    guardadas_total += len(pendentes)
                    pendentes = []
                    await salvar_progresso(pool, atual)
                    dec = time.monotonic() - t0
                    print(f"ID {atual:>8} | {guardadas_total} waifus guardadas | {requisicoes} req | {dec/60:.1f} min")

                if fim is None and vazios >= LOTES_VAZIOS_PARA_PARAR:
                    print(f"{LOTES_VAZIOS_PARA_PARAR * POR_REQUISICAO} IDs seguidos sem personagens: fim do catálogo.")
                    break

    finally:
        # salva o que já foi baixado, inclusive se o usuário apertar Ctrl+C
        await gravar(pool, pendentes)
        guardadas_total += len(pendentes)
        await salvar_progresso(pool, atual)
    print(f"Varredura concluída até o ID {atual - 1}. {guardadas_total} waifus gravadas nesta execução.")


async def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--recomecar", action="store_true", help="ignora o progresso salvo e começa do ID 1")
    ap.add_argument("--so-rank", action="store_true", help="não varre; só recalcula o ranking")
    ap.add_argument("--inicio", type=int, help="ID inicial (padrão: continua de onde parou)")
    ap.add_argument("--fim", type=int, help="ID final (padrão: automático, para quando o catálogo acaba)")
    ap.add_argument("--incluir-sem-obra", action="store_true", help="inclui personagens sem nenhuma obra ligada")
    args = ap.parse_args()

    url = os.getenv("DATABASE_URL")
    if not url:
        sys.exit("Defina DATABASE_URL (string de conexão do Neon) no .env ou no ambiente.")
    await banco.conectar(url)
    pool = banco._pool
    try:
        if not args.so_rank:
            if args.inicio is not None:
                inicio = args.inicio
            elif args.recomecar:
                inicio = 1
            else:
                inicio = await ler_progresso(pool)
            print(f"Importando a partir do ID {inicio} (Ctrl+C para pausar; dá pra retomar depois)...")
            try:
                await varrer(pool, inicio, args.fim, args.incluir_sem_obra)
            except (KeyboardInterrupt, asyncio.CancelledError):
                print("Pausado. Rode de novo pra continuar.")
                # calcula o ranking do que já foi baixado, pra o bot já poder sortear
                await calcular_ranking(pool)
                return
        await calcular_ranking(pool)
    finally:
        await banco.fechar()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
