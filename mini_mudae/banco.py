"""Banco de dados (PostgreSQL / Neon) compartilhado pelos módulos do jogo de waifus.

Todas as funções são async. A conexão é aberta uma vez em `conectar()`
(chamada no setup_hook do bot) e fechada em `fechar()`.
"""
import asyncio
import os
import random
import time
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import asyncpg

COOLDOWN_CLAIM = 60 * 60  # 1 waifu por hora (em segundos)
MAX_ROLLS = 10            # rolls por janela
JANELA_ROLLS = 60 * 60    # a janela de rolls dura 1 hora
EMOJI_ESMERALDA = "💚"    # troque por um emoji personalizado se quiser

_pool: asyncpg.Pool | None = None

# Erros de conexão que valem uma nova tentativa (o Neon suspende o compute
# quando fica ocioso e derruba conexões antigas do pool).
_ERROS_CONEXAO = (
    asyncpg.PostgresConnectionError,
    asyncpg.InterfaceError,
    ConnectionError,
    OSError,
    TimeoutError,
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS personagens (
    id        INTEGER PRIMARY KEY,           -- id do personagem no AniList
    name      TEXT    NOT NULL,
    series    TEXT    NOT NULL,
    image     TEXT    NOT NULL,
    favoritos INTEGER NOT NULL DEFAULT 0,
    rank      INTEGER                        -- 1 = mais favoritada; preenchido por importar_anilist.py
);
CREATE INDEX IF NOT EXISTS personagens_rank_idx ON personagens (rank);

CREATE TABLE IF NOT EXISTS waifus (
    guild_id     BIGINT  NOT NULL,
    character_id INTEGER NOT NULL,
    name         TEXT    NOT NULL,
    series       TEXT    NOT NULL,
    image        TEXT    NOT NULL,
    owner_id     BIGINT  NOT NULL,
    nota         REAL    NOT NULL DEFAULT 0,
    valor        INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (guild_id, character_id)
);
CREATE INDEX IF NOT EXISTS waifus_owner_idx ON waifus (guild_id, owner_id);

CREATE TABLE IF NOT EXISTS jogadores (
    guild_id     BIGINT  NOT NULL,
    user_id      BIGINT  NOT NULL,
    esmeraldas   INTEGER NOT NULL DEFAULT 0,
    ultimo_claim BIGINT  NOT NULL DEFAULT 0,
    rolls_usados INTEGER NOT NULL DEFAULT 0,
    rolls_inicio BIGINT  NOT NULL DEFAULT 0,
    PRIMARY KEY (guild_id, user_id)
);

CREATE TABLE IF NOT EXISTS meta (
    chave TEXT PRIMARY KEY,
    valor TEXT NOT NULL
);
"""


# ---------- Conexão ----------
def preparar_dsn(url: str) -> tuple[str, dict]:
    """Limpa a URL do Neon pro asyncpg.

    O Neon entrega `?sslmode=require&channel_binding=require`; o asyncpg não
    entende o channel_binding, então tiramos os parâmetros e pedimos SSL direto.
    Se a URL usa o pooler do Neon (`-pooler` no host, PgBouncer em modo
    transação), o cache de prepared statements precisa ficar desligado.
    """
    partes = urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(partes.query) if k not in ("sslmode", "channel_binding")]
    dsn = urlunsplit(partes._replace(query=urlencode(query)))

    extras: dict = {}
    host = partes.hostname or ""
    local = host in ("localhost", "127.0.0.1", "::1")
    if not local:
        extras["ssl"] = "require"
    if "-pooler" in host:
        extras["statement_cache_size"] = 0
    return dsn, extras


async def criar_pool(url: str, **kwargs) -> asyncpg.Pool:
    dsn, extras = preparar_dsn(url)
    return await asyncpg.create_pool(
        dsn,
        min_size=1,
        max_size=5,
        max_inactive_connection_lifetime=120,  # menor que os 5 min de ociosidade do Neon
        command_timeout=30,
        **extras,
        **kwargs,
    )


async def conectar(url: str | None = None):
    global _pool
    url = url or os.getenv("DATABASE_URL")
    if not url:
        raise SystemExit("Defina DATABASE_URL (string de conexão do Neon).")
    _pool = await criar_pool(url)
    async with _pool.acquire() as con:
        await con.execute(SCHEMA)


async def fechar():
    global _pool
    if _pool:
        await _pool.close()
        _pool = None


async def _com_retry(operacao):
    """Roda `operacao(pool)` e tenta de novo se a conexão tiver caído."""
    ultimo = None
    for tentativa in range(3):
        try:
            return await operacao(_pool)
        except _ERROS_CONEXAO as e:
            ultimo = e
            await asyncio.sleep(0.5 * (tentativa + 1))
    raise ultimo


async def _fetch(sql, *args):
    return await _com_retry(lambda p: p.fetch(sql, *args))


async def _fetchrow(sql, *args):
    return await _com_retry(lambda p: p.fetchrow(sql, *args))


async def _fetchval(sql, *args):
    return await _com_retry(lambda p: p.fetchval(sql, *args))


# ---------- Catálogo de personagens (importado do AniList) ----------
async def total_ranqueado() -> int:
    """Quantas personagens têm posição no ranking."""
    return await _fetchval("SELECT COALESCE(MAX(rank), 0) FROM personagens") or 0


async def personagem_por_rank(rank: int):
    row = await _fetchrow(
        "SELECT id, name, series, image, favoritos, rank FROM personagens WHERE rank = $1",
        rank,
    )
    return dict(row) if row else None


async def sortear_personagem(rank_ini: int, rank_fim: int):
    """Sorteia uma personagem com rank entre rank_ini e rank_fim (inclusive).
    O rank é denso (1..N), então basta sortear um número e buscar pelo índice."""
    total = await total_ranqueado()
    if total == 0:
        return None
    rank_fim = min(rank_fim, total)
    if rank_ini > rank_fim:
        rank_ini = max(1, rank_fim - 49)  # catálogo menor que a faixa: usa o fim da lista
    return await personagem_por_rank(random.randint(rank_ini, rank_fim))


# ---------- Waifus ----------
async def dono_da_waifu(guild_id: int, character_id: int):
    return await _fetchval(
        "SELECT owner_id FROM waifus WHERE guild_id = $1 AND character_id = $2",
        guild_id, character_id,
    )


async def registrar_claim(guild_id: int, user_id: int, w: dict) -> bool:
    """Salva a waifu no jogador e inicia o tempo de espera.
    Retorna False se a waifu já tiver dono."""
    async def op(pool):
        async with pool.acquire() as con:
            async with con.transaction():
                inseriu = await con.fetchval(
                    """
                    INSERT INTO waifus (guild_id, character_id, name, series, image, owner_id, nota, valor)
                    VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
                    ON CONFLICT (guild_id, character_id) DO NOTHING
                    RETURNING 1
                    """,
                    guild_id, w["id"], w["name"], w["series"], w["image"], user_id, w["nota"], w["valor"],
                )
                if not inseriu:
                    return False
                await con.execute(
                    """
                    INSERT INTO jogadores (guild_id, user_id, ultimo_claim) VALUES ($1, $2, $3)
                    ON CONFLICT (guild_id, user_id) DO UPDATE SET ultimo_claim = excluded.ultimo_claim
                    """,
                    guild_id, user_id, int(time.time()),
                )
                return True
    return await _com_retry(op)


async def proximo_claim(guild_id: int, user_id: int) -> int:
    """Timestamp (em segundos) de quando o jogador poderá pegar outra waifu."""
    ultimo = await _fetchval(
        "SELECT ultimo_claim FROM jogadores WHERE guild_id = $1 AND user_id = $2",
        guild_id, user_id,
    )
    return ultimo + COOLDOWN_CLAIM if ultimo is not None else 0


async def lista_colecao(guild_id: int, user_id: int):
    rows = await _fetch(
        """
        SELECT name, series, nota, valor FROM waifus
        WHERE guild_id = $1 AND owner_id = $2
        ORDER BY valor DESC, name
        """,
        guild_id, user_id,
    )
    return [tuple(r) for r in rows]


async def resumo(guild_id: int, user_id: int):
    """Retorna (quantidade de waifus, valor total da coleção)."""
    row = await _fetchrow(
        "SELECT COUNT(*), COALESCE(SUM(valor), 0) FROM waifus WHERE guild_id = $1 AND owner_id = $2",
        guild_id, user_id,
    )
    return row[0], int(row[1])


async def buscar_waifus(guild_id: int, user_id: int, termo: str):
    """Waifus do jogador cujo nome contém o termo. Retorna (character_id, nome, valor)."""
    termo = termo.casefold()
    rows = await _fetch(
        "SELECT character_id, name, valor FROM waifus WHERE guild_id = $1 AND owner_id = $2 ORDER BY name",
        guild_id, user_id,
    )
    return [tuple(r) for r in rows if termo in r["name"].casefold()]


async def vender_waifu(guild_id: int, user_id: int, character_id: int):
    """Remove a waifu do jogador e paga o valor dela. Retorna o valor, ou None se não existir."""
    async def op(pool):
        async with pool.acquire() as con:
            async with con.transaction():
                valor = await con.fetchval(
                    """
                    DELETE FROM waifus
                    WHERE guild_id = $1 AND character_id = $2 AND owner_id = $3
                    RETURNING valor
                    """,
                    guild_id, character_id, user_id,
                )
                if valor is None:
                    return None
                await con.execute(
                    """
                    INSERT INTO jogadores (guild_id, user_id, esmeraldas) VALUES ($1, $2, $3)
                    ON CONFLICT (guild_id, user_id) DO UPDATE SET esmeraldas = jogadores.esmeraldas + excluded.esmeraldas
                    """,
                    guild_id, user_id, valor,
                )
                return valor
    return await _com_retry(op)


# ---------- Rolls ----------
async def rolls_info(guild_id: int, user_id: int):
    """Retorna (rolls restantes, timestamp em que a janela reseta).
    Se o jogador não tem janela ativa, volta (MAX_ROLLS, 0)."""
    row = await _fetchrow(
        "SELECT rolls_usados, rolls_inicio FROM jogadores WHERE guild_id = $1 AND user_id = $2",
        guild_id, user_id,
    )
    agora = int(time.time())
    if not row or agora - row["rolls_inicio"] >= JANELA_ROLLS:
        return MAX_ROLLS, 0
    return MAX_ROLLS - row["rolls_usados"], row["rolls_inicio"] + JANELA_ROLLS


async def usar_roll(guild_id: int, user_id: int):
    """Gasta 1 roll. Retorna (conseguiu, rolls restantes, timestamp em que a janela reseta)."""
    async def op(pool):
        async with pool.acquire() as con:
            async with con.transaction():
                # trava a linha do jogador pra dois $w simultâneos não furarem o limite
                await con.execute(
                    "INSERT INTO jogadores (guild_id, user_id) VALUES ($1, $2) ON CONFLICT DO NOTHING",
                    guild_id, user_id,
                )
                row = await con.fetchrow(
                    "SELECT rolls_usados, rolls_inicio FROM jogadores "
                    "WHERE guild_id = $1 AND user_id = $2 FOR UPDATE",
                    guild_id, user_id,
                )
                agora = int(time.time())
                if agora - row["rolls_inicio"] >= JANELA_ROLLS:
                    usados, inicio = 0, agora  # começa uma janela nova
                else:
                    usados, inicio = row["rolls_usados"], row["rolls_inicio"]

                if usados >= MAX_ROLLS:
                    return False, 0, inicio + JANELA_ROLLS

                usados += 1
                await con.execute(
                    "UPDATE jogadores SET rolls_usados = $3, rolls_inicio = $4 "
                    "WHERE guild_id = $1 AND user_id = $2",
                    guild_id, user_id, usados, inicio,
                )
                return True, MAX_ROLLS - usados, inicio + JANELA_ROLLS
    return await _com_retry(op)


# ---------- Esmeraldas ----------
async def saldo(guild_id: int, user_id: int) -> int:
    valor = await _fetchval(
        "SELECT esmeraldas FROM jogadores WHERE guild_id = $1 AND user_id = $2",
        guild_id, user_id,
    )
    return valor or 0


# ---------- Reset ----------
async def contagem_servidor(guild_id: int):
    """Retorna (quantidade de waifus, quantidade de jogadores) do servidor."""
    waifus = await _fetchval("SELECT COUNT(*) FROM waifus WHERE guild_id = $1", guild_id)
    jogadores = await _fetchval("SELECT COUNT(*) FROM jogadores WHERE guild_id = $1", guild_id)
    return waifus, jogadores


async def resetar_servidor(guild_id: int):
    """Apaga waifus, esmeraldas e tempos de espera de todos os jogadores do servidor."""
    async def op(pool):
        async with pool.acquire() as con:
            async with con.transaction():
                w = await con.execute("DELETE FROM waifus WHERE guild_id = $1", guild_id)
                j = await con.execute("DELETE FROM jogadores WHERE guild_id = $1", guild_id)
                return int(w.split()[-1]), int(j.split()[-1])
    return await _com_retry(op)
