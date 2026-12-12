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

from .util import escapar_like, tokens_busca

COOLDOWN_CLAIM = 2 * 60 * 60  # 1 claim a cada 2 horas (em segundos); a medalha de prata reduz
JANELA_EXTRA = 24 * 60 * 60   # janela dos claims extras, dos garantidos e do reset das medalhas
DAILY_OURO = 100                  # ouro base do $daily (o valor real é sorteado em medalhas.sortear_daily)
COOLDOWN_DAILY = 24 * 60 * 60     # 1 daily a cada 24 h (em segundos)
MAX_ROLLS = 10            # rolls por janela
JANELA_ROLLS = 60 * 60    # a janela de rolls dura 1 hora
LIMITE_APOSTAS = 100      # máximo de ouro que cada um pode apostar por janela ($corrida + $roleta)
JANELA_APOSTAS = 60 * 60  # a janela de apostas dura 1 hora
# Emoji da moeda (ouro de leprechaun). Padrão do bot: variável EMOJI_OURO no .env
# (ex.: <:ouro:123456789012345678>). Cada servidor pode trocar o seu com `$emoji`.
EMOJI_PADRAO = os.getenv("EMOJI_OURO", "🪙")

_pool: asyncpg.Pool | None = None
_emojis: dict[int, str] = {}   # emoji configurado por servidor (cache em memória)
_trgm = False                  # True se a extensão pg_trgm está ativa (busca por semelhança)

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
CREATE INDEX IF NOT EXISTS personagens_series_idx ON personagens (series);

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
-- Perfil do harem ($harem nome/cor/descricao/foto)
ALTER TABLE jogadores ADD COLUMN IF NOT EXISTS harem_nome      TEXT;
ALTER TABLE jogadores ADD COLUMN IF NOT EXISTS harem_descricao TEXT;
ALTER TABLE jogadores ADD COLUMN IF NOT EXISTS harem_cor       INTEGER;
ALTER TABLE jogadores ADD COLUMN IF NOT EXISTS harem_favorita  INTEGER;  -- character_id da waifu da foto

-- Ouro diário ($daily): quando foi o último resgate
ALTER TABLE jogadores ADD COLUMN IF NOT EXISTS ultimo_daily BIGINT NOT NULL DEFAULT 0;

-- Recargas de rolls ($rolls): ganhas em $boss e $desafio, gastas pra voltar aos 10 rolls
ALTER TABLE jogadores ADD COLUMN IF NOT EXISTS recargas INTEGER NOT NULL DEFAULT 0;

-- Emoji da moeda por servidor ($emoji)
CREATE TABLE IF NOT EXISTS config_servidor (
    guild_id BIGINT PRIMARY KEY,
    emoji    TEXT   NOT NULL
);

-- Wishlist ($wish): o bot avisa quem deseja a personagem quando ela sai num roll
CREATE TABLE IF NOT EXISTS wishlist (
    guild_id     BIGINT  NOT NULL,
    user_id      BIGINT  NOT NULL,
    character_id INTEGER NOT NULL,
    PRIMARY KEY (guild_id, user_id, character_id)
);
CREATE INDEX IF NOT EXISTS wishlist_personagem_idx ON wishlist (guild_id, character_id);

-- Apostas em andamento ($corrida, $roleta). O ouro fica "preso" aqui até o resultado;
-- se o bot reiniciar no meio, ele devolve tudo ao ligar.
CREATE TABLE IF NOT EXISTS apostas (
    rodada   TEXT    NOT NULL,
    guild_id BIGINT  NOT NULL,
    user_id  BIGINT  NOT NULL,
    opcao    TEXT    NOT NULL,
    valor    INTEGER NOT NULL CHECK (valor > 0),
    PRIMARY KEY (rodada, user_id)
);

-- Limite de ouro apostado por hora
ALTER TABLE jogadores ADD COLUMN IF NOT EXISTS apostado        INTEGER NOT NULL DEFAULT 0;
ALTER TABLE jogadores ADD COLUMN IF NOT EXISTS apostado_inicio BIGINT  NOT NULL DEFAULT 0;

-- Conquistas do mini-mudae e os contadores que liberam algumas delas
CREATE TABLE IF NOT EXISTS estatisticas (
    guild_id BIGINT  NOT NULL,
    user_id  BIGINT  NOT NULL,
    chave    TEXT    NOT NULL,
    valor    INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (guild_id, user_id, chave)
);
CREATE TABLE IF NOT EXISTS conquistas (
    guild_id  BIGINT NOT NULL,
    user_id   BIGINT NOT NULL,
    conquista TEXT   NOT NULL,
    PRIMARY KEY (guild_id, user_id, conquista)
);

-- Vitrine da loja ($loja / $comprar). `janela` = quando a vitrine começou
CREATE TABLE IF NOT EXISTS loja (
    guild_id     BIGINT  NOT NULL,
    posicao      INTEGER NOT NULL,
    janela       BIGINT  NOT NULL,
    character_id INTEGER NOT NULL,
    preco        INTEGER NOT NULL CHECK (preco > 0),
    comprador    BIGINT,                      -- NULL = ainda à venda
    PRIMARY KEY (guild_id, posicao)
);

-- Medalhas ($medalhas / $upar): 6 medalhas com 5 níveis, compradas com ouro
CREATE TABLE IF NOT EXISTS medalhas (
    guild_id BIGINT  NOT NULL,
    user_id  BIGINT  NOT NULL,
    medalha  TEXT    NOT NULL,
    nivel    INTEGER NOT NULL CHECK (nivel BETWEEN 1 AND 5),
    PRIMARY KEY (guild_id, user_id, medalha)
);
-- Claims extras (Tesouro Esmeralda), renovar (Fortuna Celestial) e roll garantido (Bênção Divina)
ALTER TABLE jogadores ADD COLUMN IF NOT EXISTS claims_extra_usados INTEGER NOT NULL DEFAULT 0;
ALTER TABLE jogadores ADD COLUMN IF NOT EXISTS claims_extra_inicio  BIGINT  NOT NULL DEFAULT 0;
ALTER TABLE jogadores ADD COLUMN IF NOT EXISTS reset_ultimo         BIGINT  NOT NULL DEFAULT 0;
ALTER TABLE jogadores ADD COLUMN IF NOT EXISTS busca_usos           INTEGER NOT NULL DEFAULT 0;
ALTER TABLE jogadores ADD COLUMN IF NOT EXISTS busca_inicio         BIGINT  NOT NULL DEFAULT 0;
ALTER TABLE jogadores ADD COLUMN IF NOT EXISTS busca_alvo           TEXT;

CREATE TABLE IF NOT EXISTS meta (
    chave TEXT PRIMARY KEY,
    valor TEXT NOT NULL
);
"""

# Busca rápida por nome/obra ($buscar, $serie). Fica separado do SCHEMA porque criar
# extensão exige permissão; se falhar, a busca continua funcionando (só mais devagar).
SCHEMA_TRGM = """
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE INDEX IF NOT EXISTS personagens_name_trgm_idx   ON personagens USING gin (name   gin_trgm_ops);
CREATE INDEX IF NOT EXISTS personagens_series_trgm_idx ON personagens USING gin (series gin_trgm_ops);
"""

CAMPOS_PERFIL = ("harem_nome", "harem_descricao", "harem_cor", "harem_favorita")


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


class _Conexao(asyncpg.Connection):
    """O asyncpg faz uma ida extra ao banco toda vez que devolve a conexão ao pool, pra
    limpar estado de sessão (LISTEN, SET, locks...). O bot não usa nada disso, então
    pulamos essa limpeza: cada consulta fica com uma viagem a menos até o Neon."""

    def get_reset_query(self):
        return ""


async def criar_pool(url: str, **kwargs) -> asyncpg.Pool:
    dsn, extras = preparar_dsn(url)
    return await asyncpg.create_pool(
        dsn,
        min_size=1,
        max_size=5,
        max_inactive_connection_lifetime=280,  # menor que os 5 min de ociosidade do Neon
        connection_class=_Conexao,
        command_timeout=30,
        **extras,
        **kwargs,
    )


async def conectar(url: str | None = None):
    global _pool, _trgm
    url = url or os.getenv("DATABASE_URL")
    if not url:
        raise SystemExit("Defina DATABASE_URL (string de conexão do Neon).")
    _pool = await criar_pool(url)
    async with _pool.acquire() as con:
        await con.execute(SCHEMA)
        try:
            # a 1ª criação dos índices pode passar dos 30 s do command_timeout do pool
            await con.execute(SCHEMA_TRGM, timeout=600)
            _trgm = True
        except (asyncpg.PostgresError, asyncio.TimeoutError) as e:
            _trgm = False
            print(f"AVISO: pg_trgm indisponível ({e}). $buscar e $serie funcionam, só sem índice/semelhança.")
    await carregar_emojis()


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
        "SELECT id, name, series, image, favoritos, rank FROM personagens "
        "WHERE rank >= $1 ORDER BY rank LIMIT 1",
        rank,
    )
    return dict(row) if row else None


_SEL_SORTEIO = """
    SELECT p.id, p.name, p.series, p.image, p.favoritos, p.rank, w.owner_id,
           ARRAY(SELECT l.user_id FROM wishlist l
                 WHERE l.guild_id = $1 AND l.character_id = p.id) AS desejada_por
    FROM personagens p
    LEFT JOIN waifus w ON w.guild_id = $1 AND w.character_id = p.id
"""


async def sortear_personagem(guild_id: int, ini: int = 1, fim: int | None = None):
    """Sorteia uma personagem (todas da faixa com a mesma chance) já com o dono no servidor
    (`owner_id`) e quem a tem na wishlist (`desejada_por`). Tudo numa consulta só.
    `ini`/`fim` limitam a faixa do ranking (sem eles, sorteia o catálogo inteiro).
    O rank é denso (1..N), então basta sortear um número e buscar pelo índice."""
    row = await _fetchrow(
        _SEL_SORTEIO + """
        WHERE p.rank >= (SELECT $2::int + floor(random() * (COALESCE($3::int, MAX(rank)) - $2::int + 1))::int
                         FROM personagens)
        ORDER BY p.rank
        LIMIT 1
        """,
        guild_id, ini, fim,
    )
    return dict(row) if row else None


async def sortear_da_wishlist(guild_id: int, user_id: int):
    """Uma personagem aleatória da wishlist do jogador (dá preferência às que estão livres)."""
    row = await _fetchrow(
        _SEL_SORTEIO + """
        JOIN wishlist mine ON mine.guild_id = $1 AND mine.user_id = $2 AND mine.character_id = p.id
        ORDER BY (w.owner_id IS NOT NULL), random()
        LIMIT 1
        """,
        guild_id, user_id,
    )
    return dict(row) if row else None


async def sortear_da_serie(guild_id: int, serie: str):
    """Uma personagem aleatória da obra (dá preferência às que estão livres)."""
    row = await _fetchrow(
        _SEL_SORTEIO + """
        WHERE p.series = $2 AND p.rank IS NOT NULL
        ORDER BY (w.owner_id IS NOT NULL), random()
        LIMIT 1
        """,
        guild_id, serie,
    )
    return dict(row) if row else None


async def mais_caras(guild_id: int, limite: int = 100):
    """As personagens mais valiosas do catálogo (o valor segue o ranking), com o dono."""
    rows = await _fetch(
        f"""
        SELECT {_COLS_PERSONAGEM} FROM personagens p {_JOIN_DONO}
        WHERE p.rank IS NOT NULL
        ORDER BY p.rank
        LIMIT $2
        """,
        guild_id, limite,
    )
    return [dict(r) for r in rows]


# ---------- Wishlist ----------
async def adicionar_wish(guild_id: int, user_id: int, character_id: int, maximo: int) -> str:
    """Retorna 'ok', 'ja_tem' ou 'cheia'."""
    async def op(pool):
        async with pool.acquire() as con:
            async with con.transaction():
                # trava por jogador, pra dois $wish simultâneos não furarem o limite
                await con.execute("SELECT pg_advisory_xact_lock(hashtextextended($1, 0))", f"wish:{guild_id}:{user_id}")
                row = await con.fetchrow(
                    "SELECT COUNT(*) AS qtd, COALESCE(bool_or(character_id = $3), false) AS tem "
                    "FROM wishlist WHERE guild_id = $1 AND user_id = $2",
                    guild_id, user_id, character_id,
                )
                if row["tem"]:
                    return "ja_tem"
                if row["qtd"] >= maximo:
                    return "cheia"
                await con.execute(
                    "INSERT INTO wishlist (guild_id, user_id, character_id) VALUES ($1, $2, $3)",
                    guild_id, user_id, character_id,
                )
                return "ok"
    return await _com_retry(op)


async def lista_wish(guild_id: int, user_id: int):
    """Wishlist do jogador, da mais à menos popular, com o dono de cada uma no servidor."""
    rows = await _fetch(
        f"""
        SELECT {_COLS_PERSONAGEM} FROM wishlist l
        JOIN personagens p ON p.id = l.character_id
        {_JOIN_DONO}
        WHERE l.guild_id = $1 AND l.user_id = $2
        ORDER BY p.rank NULLS LAST, p.name
        """,
        guild_id, user_id,
    )
    return [dict(r) for r in rows]


async def remover_wish(guild_id: int, user_id: int, character_id: int):
    await _fetch(
        "DELETE FROM wishlist WHERE guild_id = $1 AND user_id = $2 AND character_id = $3",
        guild_id, user_id, character_id,
    )


# ---------- Waifus ----------
async def registrar_claim(guild_id: int, user_id: int, w: dict,
                          cooldown: int = COOLDOWN_CLAIM, extras: int = 0) -> str:
    """Salva a waifu no jogador e inicia o tempo de espera, tudo junto.
    `cooldown` é a espera do jogador (a medalha de prata reduz) e `extras` quantos claims
    extras ele tem a cada 24 h (Tesouro Esmeralda): se estiver em espera, gasta um deles.
    Retorna 'ok', 'ok_extra' (usou um claim extra), 'espera' ou 'tem_dono'."""
    async def op(pool):
        async with pool.acquire() as con:
            try:
                async with con.transaction():
                    agora = int(time.time())
                    # só atualiza se o tempo de espera já passou (e trava a linha do jogador)
                    liberado = await con.fetchval(
                        """
                        INSERT INTO jogadores (guild_id, user_id, ultimo_claim) VALUES ($1, $2, $3)
                        ON CONFLICT (guild_id, user_id) DO UPDATE SET ultimo_claim = excluded.ultimo_claim
                            WHERE jogadores.ultimo_claim + $4 <= excluded.ultimo_claim
                        RETURNING 1
                        """,
                        guild_id, user_id, agora, cooldown,
                    )
                    extra = False
                    if not liberado:
                        if extras <= 0:
                            return "espera"
                        usou = await con.fetchval(
                            """
                            UPDATE jogadores SET
                                claims_extra_usados = CASE WHEN $3 - claims_extra_inicio >= $4
                                                           THEN 1 ELSE claims_extra_usados + 1 END,
                                claims_extra_inicio = CASE WHEN $3 - claims_extra_inicio >= $4
                                                           THEN $3 ELSE claims_extra_inicio END
                            WHERE guild_id = $1 AND user_id = $2
                              AND ($3 - claims_extra_inicio >= $4 OR claims_extra_usados < $5)
                            RETURNING 1
                            """,
                            guild_id, user_id, agora, JANELA_EXTRA, extras,
                        )
                        if not usou:
                            return "espera"
                        extra = True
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
                        raise _Abortar  # desfaz o tempo de espera (ou o claim extra)
                    return "ok_extra" if extra else "ok"
            except _Abortar:
                return "tem_dono"
    return await _com_retry(op)


async def proximo_claim(guild_id: int, user_id: int, cooldown: int = COOLDOWN_CLAIM) -> int:
    """Timestamp (em segundos) de quando o jogador poderá pegar outra waifu."""
    ultimo = await _fetchval(
        "SELECT ultimo_claim FROM jogadores WHERE guild_id = $1 AND user_id = $2",
        guild_id, user_id,
    )
    return ultimo + cooldown if ultimo is not None else 0


async def claims_extra_restantes(guild_id: int, user_id: int, extras: int) -> int:
    """Quantos claims extras ainda restam na janela de 24 h."""
    row = await _fetchrow(
        "SELECT claims_extra_usados, claims_extra_inicio FROM jogadores WHERE guild_id = $1 AND user_id = $2",
        guild_id, user_id,
    )
    if not row or int(time.time()) - row["claims_extra_inicio"] >= JANELA_EXTRA:
        return extras
    return max(extras - row["claims_extra_usados"], 0)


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
                    "UPDATE jogadores SET harem_favorita = NULL "
                    "WHERE guild_id = $1 AND user_id = $2 AND harem_favorita = $3",
                    guild_id, user_id, character_id,
                )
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
async def rolls_info(guild_id: int, user_id: int, maximo: int = MAX_ROLLS):
    """Retorna (rolls restantes, timestamp em que a janela reseta).
    Se o jogador não tem janela ativa, volta (maximo, 0). `maximo` = 10 + rolls das medalhas."""
    row = await _fetchrow(
        "SELECT rolls_usados, rolls_inicio FROM jogadores WHERE guild_id = $1 AND user_id = $2",
        guild_id, user_id,
    )
    agora = int(time.time())
    if not row or agora - row["rolls_inicio"] >= JANELA_ROLLS:
        return maximo, 0
    return max(maximo - row["rolls_usados"], 0), row["rolls_inicio"] + JANELA_ROLLS


async def usar_roll(guild_id: int, user_id: int, maximo: int = MAX_ROLLS):
    """Gasta 1 roll. Retorna (conseguiu, rolls restantes, timestamp em que a janela reseta).
    É um comando SQL só: rápido, e dois $w simultâneos não furam o limite."""
    agora = int(time.time())
    row = await _fetchrow(
        """
        INSERT INTO jogadores (guild_id, user_id, rolls_usados, rolls_inicio) VALUES ($1, $2, 1, $3)
        ON CONFLICT (guild_id, user_id) DO UPDATE SET
            rolls_usados = CASE WHEN excluded.rolls_inicio - jogadores.rolls_inicio >= $4
                                THEN 1 ELSE jogadores.rolls_usados + 1 END,
            rolls_inicio = CASE WHEN excluded.rolls_inicio - jogadores.rolls_inicio >= $4
                                THEN excluded.rolls_inicio ELSE jogadores.rolls_inicio END
            WHERE excluded.rolls_inicio - jogadores.rolls_inicio >= $4 OR jogadores.rolls_usados < $5
        RETURNING rolls_usados, rolls_inicio
        """,
        guild_id, user_id, agora, JANELA_ROLLS, maximo,
    )
    if row:
        return True, maximo - row["rolls_usados"], row["rolls_inicio"] + JANELA_ROLLS
    _, reseta_em = await rolls_info(guild_id, user_id, maximo)
    return False, 0, reseta_em


# ---------- Recargas de rolls ($rolls) ----------
async def recargas(guild_id: int, user_id: int) -> int:
    """Quantas recargas de rolls o jogador tem guardadas."""
    return await _fetchval(
        "SELECT recargas FROM jogadores WHERE guild_id = $1 AND user_id = $2", guild_id, user_id
    ) or 0


_SOMAR_RECARGAS = """
    INSERT INTO jogadores (guild_id, user_id, recargas) VALUES ($1, $2, $3)
    ON CONFLICT (guild_id, user_id) DO UPDATE SET recargas = jogadores.recargas + excluded.recargas
"""


async def somar_recargas(guild_id: int, user_id: int, quantia: int = 1):
    await _fetch(_SOMAR_RECARGAS, guild_id, user_id, quantia)


async def usar_recarga(guild_id: int, user_id: int, maximo: int = MAX_ROLLS):
    """Gasta 1 recarga e volta os rolls ao máximo. Só vale quando os rolls acabaram.
    Retorna (situação, número):
      ('ok', recargas que sobraram)
      ('ainda_tem', rolls que ainda restam)   -> não gasta a recarga
      ('sem_recarga', 0)                      -> rolls zerados e nenhuma recarga guardada
    """
    async def op(pool):
        async with pool.acquire() as con:
            async with con.transaction():
                row = await con.fetchrow(
                    "SELECT recargas, rolls_usados, rolls_inicio FROM jogadores "
                    "WHERE guild_id = $1 AND user_id = $2 FOR UPDATE",
                    guild_id, user_id,
                )
                if not row:  # nunca jogou: está com todos os rolls
                    return "ainda_tem", maximo
                janela_ativa = int(time.time()) - row["rolls_inicio"] < JANELA_ROLLS
                restantes = max(maximo - row["rolls_usados"], 0) if janela_ativa else maximo
                if restantes > 0:
                    return "ainda_tem", restantes
                if row["recargas"] <= 0:
                    return "sem_recarga", 0
                # janela zerada: o próximo $w abre uma janela nova com os 10 rolls
                await con.execute(
                    "UPDATE jogadores SET recargas = recargas - 1, rolls_usados = 0, rolls_inicio = 0 "
                    "WHERE guild_id = $1 AND user_id = $2",
                    guild_id, user_id,
                )
                return "ok", row["recargas"] - 1
    return await _com_retry(op)


# ---------- Ouro (a coluna do banco continua se chamando "esmeraldas") ----------
async def saldo(guild_id: int, user_id: int) -> int:
    valor = await _fetchval(
        "SELECT esmeraldas FROM jogadores WHERE guild_id = $1 AND user_id = $2",
        guild_id, user_id,
    )
    return valor or 0


# ---------- Emoji da moeda (ouro) ----------
def emoji_moeda(guild_id: int | None = None) -> str:
    """Emoji do ouro neste servidor (o do `$emoji`, ou o padrão do bot)."""
    return _emojis.get(guild_id, EMOJI_PADRAO)


async def carregar_emojis():
    rows = await _fetch("SELECT guild_id, emoji FROM config_servidor")
    _emojis.clear()
    _emojis.update({r["guild_id"]: r["emoji"] for r in rows})


async def definir_emoji(guild_id: int, emoji: str | None):
    """Define o emoji do ouro do servidor. `None` volta ao padrão."""
    if emoji is None:
        await _fetch("DELETE FROM config_servidor WHERE guild_id = $1", guild_id)
        _emojis.pop(guild_id, None)
        return
    await _fetch(
        """
        INSERT INTO config_servidor (guild_id, emoji) VALUES ($1, $2)
        ON CONFLICT (guild_id) DO UPDATE SET emoji = excluded.emoji
        """,
        guild_id, emoji,
    )
    _emojis[guild_id] = emoji


# ---------- Perfil do harem ----------
async def perfil_harem(guild_id: int, user_id: int) -> dict:
    """Nome, descrição, cor e waifu favorita (foto) do harem. Campos vazios vêm como None."""
    row = await _fetchrow(
        """
        SELECT j.harem_nome, j.harem_descricao, j.harem_cor, w.name AS fav_nome, w.image AS fav_imagem
        FROM jogadores j
        LEFT JOIN waifus w ON w.guild_id = j.guild_id
                          AND w.character_id = j.harem_favorita
                          AND w.owner_id = j.user_id
        WHERE j.guild_id = $1 AND j.user_id = $2
        """,
        guild_id, user_id,
    )
    if not row:
        return {"nome": None, "descricao": None, "cor": None, "fav_nome": None, "fav_imagem": None}
    return {
        "nome": row["harem_nome"],
        "descricao": row["harem_descricao"],
        "cor": row["harem_cor"],
        "fav_nome": row["fav_nome"],
        "fav_imagem": row["fav_imagem"],
    }


async def definir_perfil(guild_id: int, user_id: int, campo: str, valor):
    """Grava um campo do perfil (harem_nome, harem_descricao, harem_cor ou harem_favorita)."""
    if campo not in CAMPOS_PERFIL:  # o nome da coluna entra no SQL, então só aceita a lista fixa
        raise ValueError(f"campo de perfil inválido: {campo}")
    await _fetch(
        f"""
        INSERT INTO jogadores (guild_id, user_id, {campo}) VALUES ($1, $2, $3)
        ON CONFLICT (guild_id, user_id) DO UPDATE SET {campo} = excluded.{campo}
        """,
        guild_id, user_id, valor,
    )


async def limpar_perfil(guild_id: int, user_id: int):
    await _fetch(
        "UPDATE jogadores SET harem_nome = NULL, harem_descricao = NULL, harem_cor = NULL, "
        "harem_favorita = NULL WHERE guild_id = $1 AND user_id = $2",
        guild_id, user_id,
    )


async def ficha_waifu(guild_id: int, user_id: int, character_id: int):
    """Dados completos de uma waifu do jogador (com rank e favoritos do catálogo), ou None."""
    row = await _fetchrow(
        """
        SELECT w.character_id, w.name, w.series, w.image, w.nota, w.valor, p.rank, p.favoritos
        FROM waifus w
        LEFT JOIN personagens p ON p.id = w.character_id
        WHERE w.guild_id = $1 AND w.character_id = $2 AND w.owner_id = $3
        """,
        guild_id, character_id, user_id,
    )
    return dict(row) if row else None


# ---------- Busca no catálogo ($buscar, $serie) ----------
_COLS_PERSONAGEM = "p.id, p.name, p.series, p.image, p.favoritos, p.rank, w.owner_id"
_JOIN_DONO = "LEFT JOIN waifus w ON w.guild_id = $1 AND w.character_id = p.id"


def _condicoes(coluna: str, texto: str, params: list) -> list[str]:
    """Uma condição ILIKE por palavra (todas precisam aparecer, em qualquer ordem)."""
    condicoes = []
    for t in tokens_busca(texto):
        params.append(f"%{escapar_like(t)}%")
        condicoes.append(f"{coluna} ILIKE ${len(params)}")
    return condicoes


async def buscar_catalogo(guild_id: int, nome: str, serie: str | None = None, limite: int = 10):
    """Procura personagens no catálogo pelo nome (e, opcionalmente, pela obra).

    Cada resultado traz o dono no servidor (`owner_id`, None = livre). Retorna
    (lista de até `limite` resultados, se existem mais que isso)."""
    params: list = [guild_id, nome]  # $1 = servidor, $2 = nome digitado (pra priorizar o nome exato)
    cond = _condicoes("p.name", nome, params)
    if serie:
        cond += _condicoes("p.series", serie, params)
    rows = await _fetch(
        f"""
        SELECT {_COLS_PERSONAGEM} FROM personagens p {_JOIN_DONO}
        WHERE {" AND ".join(cond)}
        ORDER BY (lower(p.name) = lower($2)) DESC, p.rank NULLS LAST, p.id
        LIMIT {limite + 1}
        """,
        *params,
    )

    if not rows and _trgm:  # nada literal: tenta por semelhança (erros de digitação)
        params = [guild_id, nome]
        cond = ["p.name % $2"]
        if serie:
            cond += _condicoes("p.series", serie, params)
        rows = await _fetch(
            f"""
            SELECT {_COLS_PERSONAGEM} FROM personagens p {_JOIN_DONO}
            WHERE {" AND ".join(cond)}
            ORDER BY similarity(p.name, $2) DESC, p.rank NULLS LAST, p.id
            LIMIT {limite + 1}
            """,
            *params,
        )
    return [dict(r) for r in rows[:limite]], len(rows) > limite


async def buscar_series(termo: str, limite: int = 6):
    """Obras cujo nome combina com o termo. Retorna ([(obra, qtd de personagens)], se há mais)."""
    params: list = [termo]
    cond = _condicoes("series", termo, params)
    rows = await _fetch(
        f"""
        SELECT series, COUNT(*) AS qtd FROM personagens
        WHERE {" AND ".join(cond)}
        GROUP BY series
        ORDER BY (lower(series) = lower($1)) DESC, qtd DESC, series
        LIMIT {limite + 1}
        """,
        *params,
    )
    if not rows and _trgm:
        rows = await _fetch(
            f"""
            SELECT series, COUNT(*) AS qtd FROM personagens
            WHERE series % $1
            GROUP BY series
            ORDER BY similarity(series, $1) DESC, qtd DESC
            LIMIT {limite + 1}
            """,
            termo,
        )
    return [(r["series"], r["qtd"]) for r in rows[:limite]], len(rows) > limite


async def personagens_da_serie(guild_id: int, serie: str):
    """Todas as personagens de uma obra (nome exato da obra), da mais à menos popular, com o dono."""
    rows = await _fetch(
        f"""
        SELECT {_COLS_PERSONAGEM} FROM personagens p {_JOIN_DONO}
        WHERE p.series = $2
        ORDER BY p.rank NULLS LAST, p.name
        """,
        guild_id, serie,
    )
    return [dict(r) for r in rows]


# ---------- Daily ----------
async def resgatar_daily(guild_id: int, user_id: int, quantia: int = DAILY_OURO):
    """Dá o ouro diário (`quantia`, sorteada em medalhas.sortear_daily) se já passou o tempo de espera.
    Retorna (ok, novo_saldo, quando_pode_pegar_de_novo). Se ok for False, novo_saldo é None."""
    agora = int(time.time())
    novo = await _fetchval(
        """
        INSERT INTO jogadores (guild_id, user_id, esmeraldas, ultimo_daily) VALUES ($1, $2, $3, $4)
        ON CONFLICT (guild_id, user_id) DO UPDATE
            SET esmeraldas = jogadores.esmeraldas + excluded.esmeraldas,
                ultimo_daily = excluded.ultimo_daily
            WHERE jogadores.ultimo_daily + $5 <= excluded.ultimo_daily
        RETURNING esmeraldas
        """,
        guild_id, user_id, quantia, agora, COOLDOWN_DAILY,
    )
    if novo is not None:
        return True, novo, agora + COOLDOWN_DAILY
    ultimo = await _fetchval(
        "SELECT ultimo_daily FROM jogadores WHERE guild_id = $1 AND user_id = $2",
        guild_id, user_id,
    )
    return False, None, (ultimo or 0) + COOLDOWN_DAILY


# ---------- Presentes e trocas ----------
class _Abortar(Exception):
    """Cancela a transação (nada é gravado)."""


async def transferir_waifu(guild_id: int, de: int, para: int, character_id: int) -> bool:
    """Passa uma waifu de `de` para `para`. False se `de` não for mais o dono."""
    async def op(pool):
        async with pool.acquire() as con:
            try:
                async with con.transaction():
                    ok = await con.fetchval(
                        "UPDATE waifus SET owner_id = $3 "
                        "WHERE guild_id = $1 AND character_id = $2 AND owner_id = $4 RETURNING 1",
                        guild_id, character_id, para, de,
                    )
                    if not ok:
                        raise _Abortar
                    await con.execute(
                        "UPDATE jogadores SET harem_favorita = NULL "
                        "WHERE guild_id = $1 AND user_id = $2 AND harem_favorita = $3",
                        guild_id, de, character_id,
                    )
                    return True
            except _Abortar:
                return False
    return await _com_retry(op)


async def trocar_waifus(guild_id: int, user_a: int, waifu_a: int, user_b: int, waifu_b: int) -> bool:
    """Troca a waifu de A pela de B de uma vez só. False (sem mudar nada) se alguma não for mais do dono."""
    async def op(pool):
        async with pool.acquire() as con:
            try:
                async with con.transaction():
                    sql = (
                        "UPDATE waifus SET owner_id = $3 "
                        "WHERE guild_id = $1 AND character_id = $2 AND owner_id = $4 RETURNING 1"
                    )
                    if not await con.fetchval(sql, guild_id, waifu_a, user_b, user_a):
                        raise _Abortar
                    if not await con.fetchval(sql, guild_id, waifu_b, user_a, user_b):
                        raise _Abortar
                    for dono, cid in ((user_a, waifu_a), (user_b, waifu_b)):
                        await con.execute(
                            "UPDATE jogadores SET harem_favorita = NULL "
                            "WHERE guild_id = $1 AND user_id = $2 AND harem_favorita = $3",
                            guild_id, dono, cid,
                        )
                    return True
            except _Abortar:
                return False
    return await _com_retry(op)


async def transferir_ouro(guild_id: int, de: int, para: int, quantia: int):
    """Passa ouro de `de` para `para`. Retorna o novo saldo de quem deu, ou None se não tinha o bastante."""
    async def op(pool):
        async with pool.acquire() as con:
            async with con.transaction():
                restante = await con.fetchval(
                    "UPDATE jogadores SET esmeraldas = esmeraldas - $3 "
                    "WHERE guild_id = $1 AND user_id = $2 AND esmeraldas >= $3 RETURNING esmeraldas",
                    guild_id, de, quantia,
                )
                if restante is None:
                    return None
                await con.execute(
                    """
                    INSERT INTO jogadores (guild_id, user_id, esmeraldas) VALUES ($1, $2, $3)
                    ON CONFLICT (guild_id, user_id) DO UPDATE SET esmeraldas = jogadores.esmeraldas + excluded.esmeraldas
                    """,
                    guild_id, para, quantia,
                )
                return restante
    return await _com_retry(op)


# ---------- Ranking do servidor ($top) ----------
async def ranking_servidor(guild_id: int, por: str = "valor"):
    """[(user_id, qtd de waifus, valor total)] do maior pro menor. `por` = 'valor' ou 'quantidade'."""
    if por == "valor":
        ordem = "total DESC, qtd DESC"
    elif por == "quantidade":
        ordem = "qtd DESC, total DESC"
    else:  # o critério entra no SQL, então só aceita os dois valores fixos
        raise ValueError(f"critério de ranking inválido: {por}")
    rows = await _fetch(
        f"""
        SELECT owner_id, COUNT(*) AS qtd, COALESCE(SUM(valor), 0) AS total
        FROM waifus WHERE guild_id = $1
        GROUP BY owner_id
        ORDER BY {ordem}, owner_id
        """,
        guild_id,
    )
    return [(r["owner_id"], r["qtd"], int(r["total"])) for r in rows]


# ---------- Jogos ----------
_SOMAR_OURO = """
    INSERT INTO jogadores (guild_id, user_id, esmeraldas) VALUES ($1, $2, $3)
    ON CONFLICT (guild_id, user_id) DO UPDATE SET esmeraldas = jogadores.esmeraldas + excluded.esmeraldas
"""


async def somar_ouro(guild_id: int, user_id: int, quantia: int):
    await _fetch(_SOMAR_OURO, guild_id, user_id, quantia)


async def apostar(rodada: str, guild_id: int, user_id: int, opcao: str, valor: int) -> str:
    """Desconta o ouro e guarda a aposta. Retorna 'ok', 'sem_ouro', 'limite' ou 'ja_apostou'."""
    async def op(pool):
        async with pool.acquire() as con:
            try:
                async with con.transaction():
                    agora = int(time.time())
                    # confere saldo e limite no mesmo comando, pra duas apostas juntas não furarem
                    pagou = await con.fetchval(
                        """
                        UPDATE jogadores SET
                            esmeraldas = esmeraldas - $3,
                            apostado = CASE WHEN $4 - apostado_inicio >= $5 THEN $3 ELSE apostado + $3 END,
                            apostado_inicio = CASE WHEN $4 - apostado_inicio >= $5 THEN $4 ELSE apostado_inicio END
                        WHERE guild_id = $1 AND user_id = $2 AND esmeraldas >= $3
                          AND CASE WHEN $4 - apostado_inicio >= $5 THEN 0 ELSE apostado END + $3 <= $6
                        RETURNING 1
                        """,
                        guild_id, user_id, valor, agora, JANELA_APOSTAS, LIMITE_APOSTAS,
                    )
                    if not pagou:
                        saldo_atual = await con.fetchval(
                            "SELECT esmeraldas FROM jogadores WHERE guild_id = $1 AND user_id = $2",
                            guild_id, user_id,
                        )
                        return "sem_ouro" if (saldo_atual or 0) < valor else "limite"
                    entrou = await con.fetchval(
                        "INSERT INTO apostas (rodada, guild_id, user_id, opcao, valor) "
                        "VALUES ($1, $2, $3, $4, $5) ON CONFLICT DO NOTHING RETURNING 1",
                        rodada, guild_id, user_id, opcao, valor,
                    )
                    if not entrou:
                        raise _Abortar  # devolve o ouro descontado
                    return "ok"
            except _Abortar:
                return "ja_apostou"
    return await _com_retry(op)


async def limite_apostas(guild_id: int, user_id: int):
    """Retorna (quanto ainda pode apostar, timestamp em que o limite volta; 0 se está cheio)."""
    row = await _fetchrow(
        "SELECT apostado, apostado_inicio FROM jogadores WHERE guild_id = $1 AND user_id = $2",
        guild_id, user_id,
    )
    if not row or int(time.time()) - row["apostado_inicio"] >= JANELA_APOSTAS:
        return LIMITE_APOSTAS, 0
    return max(LIMITE_APOSTAS - row["apostado"], 0), row["apostado_inicio"] + JANELA_APOSTAS


async def pagar_rodada(rodada: str, vencedora: str, multiplicador: int):
    """Encerra a rodada: paga quem acertou e apaga as apostas, tudo junto.
    Retorna [(user_id, opção, valor apostado, ouro recebido)]."""
    async def op(pool):
        async with pool.acquire() as con:
            async with con.transaction():
                rows = await con.fetch(
                    "DELETE FROM apostas WHERE rodada = $1 RETURNING guild_id, user_id, opcao, valor", rodada
                )
                resultado = []
                for r in rows:
                    ganho = r["valor"] * multiplicador if r["opcao"] == vencedora else 0
                    if ganho:
                        await con.execute(_SOMAR_OURO, r["guild_id"], r["user_id"], ganho)
                    resultado.append((r["user_id"], r["opcao"], r["valor"], ganho))
                return resultado
    return await _com_retry(op)


async def devolver_apostas(rodada: str | None = None) -> int:
    """Devolve o ouro de apostas sem resultado (de uma rodada, ou de todas). Retorna quantas."""
    async def op(pool):
        async with pool.acquire() as con:
            async with con.transaction():
                rows = await con.fetch(
                    "DELETE FROM apostas WHERE $1::text IS NULL OR rodada = $1 "
                    "RETURNING guild_id, user_id, valor",
                    rodada,
                )
                for r in rows:
                    await con.execute(_SOMAR_OURO, r["guild_id"], r["user_id"], r["valor"])
                    # aposta devolvida não conta no limite
                    await con.execute(
                        "UPDATE jogadores SET apostado = GREATEST(apostado - $3, 0) "
                        "WHERE guild_id = $1 AND user_id = $2",
                        r["guild_id"], r["user_id"], r["valor"],
                    )
                return len(rows)
    return await _com_retry(op)


# ---------- Boss e conquistas ----------
_SOMAR_STAT = """
    INSERT INTO estatisticas (guild_id, user_id, chave, valor) VALUES ($1, $2, $3, 1)
    ON CONFLICT (guild_id, user_id, chave) DO UPDATE SET valor = estatisticas.valor + 1
"""


async def somar_stat(guild_id: int, user_id: int, chave: str):
    await _fetch(_SOMAR_STAT, guild_id, user_id, chave)


async def poder_harem(guild_id: int, user_id: int) -> int:
    """Soma das notas das 5 melhores waifus do jogador (0 a 50)."""
    return round(await _fetchval(
        "SELECT COALESCE(SUM(nota), 0) FROM (SELECT nota FROM waifus "
        "WHERE guild_id = $1 AND owner_id = $2 ORDER BY nota DESC LIMIT 5) t",
        guild_id, user_id,
    ))


async def recalcular_valores(calcular, versao: str) -> int:
    """Recalcula o valor das waifus JÁ PEGAS com `calcular(rank, character_id) -> (nota, valor)`.
    Roda uma única vez por `versao` (fica anotado na tabela meta). Retorna quantas atualizou."""
    if await _fetchval("SELECT valor FROM meta WHERE chave = 'formula_valor'") == versao:
        return 0
    rows = await _fetch(
        "SELECT DISTINCT w.character_id, p.rank FROM waifus w "
        "JOIN personagens p ON p.id = w.character_id WHERE p.rank IS NOT NULL"
    )
    novos = [(cid, calcular(rank, cid)[1]) for cid, rank in ((r["character_id"], r["rank"]) for r in rows)]

    async def op(pool):
        async with pool.acquire() as con:
            async with con.transaction():
                await con.executemany("UPDATE waifus SET valor = $2 WHERE character_id = $1", novos)
                await con.execute(
                    "INSERT INTO meta (chave, valor) VALUES ('formula_valor', $1) "
                    "ON CONFLICT (chave) DO UPDATE SET valor = excluded.valor",
                    versao,
                )
    await _com_retry(op)
    return len(novos)


async def premiar_boss(guild_id: int, partes: dict, recargas_por_jogador: dict | None = None):
    """Paga cada participante (e as recargas de rolls, se houver) e conta o boss derrotado, tudo junto."""
    async def op(pool):
        async with pool.acquire() as con:
            async with con.transaction():
                for user_id, ouro in partes.items():
                    await con.execute(_SOMAR_OURO, guild_id, user_id, ouro)
                    await con.execute(_SOMAR_STAT, guild_id, user_id, "bosses")
                for user_id, qtd in (recargas_por_jogador or {}).items():
                    await con.execute(_SOMAR_RECARGAS, guild_id, user_id, qtd)
    await _com_retry(op)


async def dados_conquistas(guild_id: int, user_id: int) -> dict:
    """Todos os números que as conquistas usam."""
    row = await _fetchrow(
        """
        SELECT COUNT(*) AS waifus,
               COUNT(*) FILTER (WHERE p.rank <= 50) AS lendarias,
               COUNT(*) FILTER (WHERE p.rank > 1000) AS comuns,
               COALESCE((SELECT esmeraldas FROM jogadores WHERE guild_id = $1 AND user_id = $2), 0) AS ouro
        FROM waifus w LEFT JOIN personagens p ON p.id = w.character_id
        WHERE w.guild_id = $1 AND w.owner_id = $2
        """,
        guild_id, user_id,
    )
    dados = dict(row)
    stats = await _fetch(
        "SELECT chave, valor FROM estatisticas WHERE guild_id = $1 AND user_id = $2", guild_id, user_id
    )
    dados.update({r["chave"]: r["valor"] for r in stats})
    dados["falido"] = int(dados["ouro"] == 0 and dados.get("derrotas_aposta", 0) > 0)
    return dados


async def liberar_conquistas(guild_id: int, user_id: int, ids: list) -> list:
    """Grava as conquistas e retorna só as que ainda não tinha."""
    if not ids:
        return []
    rows = await _fetch(
        "INSERT INTO conquistas (guild_id, user_id, conquista) "
        "SELECT $1, $2, unnest($3::text[]) ON CONFLICT DO NOTHING RETURNING conquista",
        guild_id, user_id, ids,
    )
    return [r["conquista"] for r in rows]


async def conquistas_de(guild_id: int, user_id: int) -> set:
    rows = await _fetch(
        "SELECT conquista FROM conquistas WHERE guild_id = $1 AND user_id = $2", guild_id, user_id
    )
    return {r["conquista"] for r in rows}


# ---------- Loja ----------
_TRAVA_LOJA = "SELECT pg_advisory_xact_lock(hashtextextended($1, 0))"


async def vitrine(guild_id: int, janela: int):
    """Itens da vitrine da janela pedida (lista vazia se ainda não foi sorteada)."""
    rows = await _fetch(
        f"""
        SELECT l.posicao, l.preco, l.comprador, {_COLS_PERSONAGEM}
        FROM loja l
        JOIN personagens p ON p.id = l.character_id
        {_JOIN_DONO}
        WHERE l.guild_id = $1 AND l.janela = $2
        ORDER BY l.posicao
        """,
        guild_id, janela,
    )
    return [dict(r) for r in rows]


async def gerar_vitrine(guild_id: int, janela: int, faixas: list, quantidade: int, calcular_preco):
    """Sorteia a vitrine da `janela` só com waifus livres. Não faz nada se ela já existe.

    `faixas` = [(raridade, rank inicial, rank final ou None, peso)]. Primeiro sorteia a
    raridade pelo peso, depois uma personagem livre dentro dela; raridade esgotada sai
    do sorteio. `calcular_preco(rank, character_id)` dá o preço."""
    async def op(pool):
        async with pool.acquire() as con:
            async with con.transaction():
                # dois $loja juntos não podem sortear duas vitrines
                await con.execute(_TRAVA_LOJA, f"loja:{guild_id}")
                if await con.fetchval(
                    "SELECT 1 FROM loja WHERE guild_id = $1 AND janela = $2 LIMIT 1", guild_id, janela
                ):
                    return
                await con.execute("DELETE FROM loja WHERE guild_id = $1", guild_id)
                disponiveis = list(faixas)
                escolhidas: list[int] = []
                while len(escolhidas) < quantidade and disponiveis:
                    faixa = random.choices(disponiveis, weights=[f[3] for f in disponiveis], k=1)[0]
                    _, inicio, fim, _ = faixa
                    row = await con.fetchrow(
                        f"""
                        SELECT p.id, p.rank FROM personagens p {_JOIN_DONO}
                        WHERE p.rank >= $2 AND ($3::int IS NULL OR p.rank <= $3)
                          AND w.owner_id IS NULL AND p.id <> ALL($4::int[])
                        ORDER BY random()
                        LIMIT 1
                        """,
                        guild_id, inicio, fim, escolhidas,
                    )
                    if not row:
                        disponiveis.remove(faixa)
                        continue
                    escolhidas.append(row["id"])
                    await con.execute(
                        "INSERT INTO loja (guild_id, posicao, janela, character_id, preco) "
                        "VALUES ($1, $2, $3, $4, $5)",
                        guild_id, len(escolhidas), janela, row["id"],
                        calcular_preco(row["rank"], row["id"]),
                    )
    await _com_retry(op)


async def comprar_da_loja(guild_id: int, user_id: int, janela: int, posicao: int,
                          nota: float, valor: int, limite: int):
    """Cobra o ouro e entrega a waifu, tudo junto (não mexe no tempo do claim).

    Retorna (situação, saldo). Situação: 'ok', 'mudou', 'vendida', 'tem_dono',
    'limite' ou 'sem_ouro'. O saldo só vem no 'ok'."""
    async def op(pool):
        async with pool.acquire() as con:
            try:
                async with con.transaction():
                    await con.execute(_TRAVA_LOJA, f"loja:{guild_id}")
                    item = await con.fetchrow(
                        "SELECT character_id, preco, comprador FROM loja "
                        "WHERE guild_id = $1 AND posicao = $2 AND janela = $3",
                        guild_id, posicao, janela,
                    )
                    if not item:
                        return "mudou", None
                    if item["comprador"]:
                        return "vendida", None
                    if limite:
                        compras = await con.fetchval(
                            "SELECT COUNT(*) FROM loja WHERE guild_id = $1 AND janela = $2 AND comprador = $3",
                            guild_id, janela, user_id,
                        )
                        if compras >= limite:
                            return "limite", None
                    saldo_novo = await con.fetchval(
                        "UPDATE jogadores SET esmeraldas = esmeraldas - $3 "
                        "WHERE guild_id = $1 AND user_id = $2 AND esmeraldas >= $3 RETURNING esmeraldas",
                        guild_id, user_id, item["preco"],
                    )
                    if saldo_novo is None:
                        return "sem_ouro", None
                    inseriu = await con.fetchval(
                        """
                        INSERT INTO waifus (guild_id, character_id, name, series, image, owner_id, nota, valor)
                        SELECT $1, id, name, series, image, $3, $4, $5 FROM personagens WHERE id = $2
                        ON CONFLICT (guild_id, character_id) DO NOTHING
                        RETURNING 1
                        """,
                        guild_id, item["character_id"], user_id, nota, valor,
                    )
                    if not inseriu:
                        raise _Abortar  # devolve o ouro descontado
                    await con.execute(
                        "UPDATE loja SET comprador = $3 WHERE guild_id = $1 AND posicao = $2",
                        guild_id, posicao, user_id,
                    )
                    return "ok", saldo_novo
            except _Abortar:
                return "tem_dono", None
    return await _com_retry(op)


async def atualizar_imagem(character_id: int, url: str):
    """Troca o link da foto no catálogo e nas waifus que já têm dono."""
    await _fetch("UPDATE personagens SET image = $2 WHERE id = $1", character_id, url)
    await _fetch("UPDATE waifus SET image = $2 WHERE character_id = $1", character_id, url)


# ---------- Reset ----------
async def contagem_servidor(guild_id: int):
    """Retorna (quantidade de waifus, quantidade de jogadores) do servidor."""
    waifus = await _fetchval("SELECT COUNT(*) FROM waifus WHERE guild_id = $1", guild_id)
    jogadores = await _fetchval("SELECT COUNT(*) FROM jogadores WHERE guild_id = $1", guild_id)
    return waifus, jogadores


async def resetar_servidor(guild_id: int):
    """Apaga waifus, ouro e tempos de espera de todos os jogadores do servidor."""
    async def op(pool):
        async with pool.acquire() as con:
            async with con.transaction():
                await con.execute("DELETE FROM apostas WHERE guild_id = $1", guild_id)
                await con.execute("DELETE FROM loja WHERE guild_id = $1", guild_id)
                await con.execute("DELETE FROM estatisticas WHERE guild_id = $1", guild_id)
                await con.execute("DELETE FROM conquistas WHERE guild_id = $1", guild_id)
                await con.execute("DELETE FROM medalhas WHERE guild_id = $1", guild_id)
                w = await con.execute("DELETE FROM waifus WHERE guild_id = $1", guild_id)
                j = await con.execute("DELETE FROM jogadores WHERE guild_id = $1", guild_id)
                return int(w.split()[-1]), int(j.split()[-1])
    return await _com_retry(op)


# ---------- Medalhas ----------
async def medalhas_do_jogador(guild_id: int, user_id: int) -> dict:
    """{id da medalha: nível} das medalhas que o jogador tem."""
    rows = await _fetch(
        "SELECT medalha, nivel FROM medalhas WHERE guild_id = $1 AND user_id = $2", guild_id, user_id
    )
    return {r["medalha"]: r["nivel"] for r in rows}


async def evoluir_medalha(guild_id: int, user_id: int, medalha: str, nivel_novo: int, custo: int,
                          requisito: str | None, nivel_max: int):
    """Compra a medalha (nível 1) ou sobe um nível, cobrando o ouro, tudo junto.
    `requisito` = medalha anterior, que precisa estar no nível máximo.
    Retorna (situação, saldo). Situação: 'ok', 'sem_ouro', 'bloqueada', 'mudou' ou 'maximo'."""
    async def op(pool):
        async with pool.acquire() as con:
            async with con.transaction():
                await con.execute(_TRAVA_LOJA, f"medalha:{guild_id}:{user_id}")
                rows = await con.fetch(
                    "SELECT medalha, nivel FROM medalhas WHERE guild_id = $1 AND user_id = $2", guild_id, user_id
                )
                niveis = {r["medalha"]: r["nivel"] for r in rows}
                atual = niveis.get(medalha, 0)
                if atual >= nivel_max:
                    return "maximo", None
                if atual + 1 != nivel_novo:
                    return "mudou", None
                if requisito and niveis.get(requisito, 0) < nivel_max:
                    return "bloqueada", None
                saldo_novo = await con.fetchval(
                    "UPDATE jogadores SET esmeraldas = esmeraldas - $3 "
                    "WHERE guild_id = $1 AND user_id = $2 AND esmeraldas >= $3 RETURNING esmeraldas",
                    guild_id, user_id, custo,
                )
                if saldo_novo is None:
                    return "sem_ouro", None
                await con.execute(
                    """
                    INSERT INTO medalhas (guild_id, user_id, medalha, nivel) VALUES ($1, $2, $3, $4)
                    ON CONFLICT (guild_id, user_id, medalha) DO UPDATE SET nivel = excluded.nivel
                    """,
                    guild_id, user_id, medalha, nivel_novo,
                )
                return "ok", saldo_novo
    return await _com_retry(op)


async def usar_renovar(guild_id: int, user_id: int, espera: int):
    """Fortuna Celestial: volta os rolls e o claim (e os claims extras) ao começo.
    Retorna (ok, timestamp da próxima renovação)."""
    agora = int(time.time())
    ok = await _fetchval(
        """
        UPDATE jogadores SET rolls_usados = 0, rolls_inicio = 0, ultimo_claim = 0,
                             claims_extra_usados = 0, claims_extra_inicio = 0, reset_ultimo = $3
        WHERE guild_id = $1 AND user_id = $2 AND reset_ultimo + $4 <= $3
        RETURNING 1
        """,
        guild_id, user_id, agora, espera,
    )
    if ok:
        return True, agora + espera
    ultimo = await _fetchval(
        "SELECT reset_ultimo FROM jogadores WHERE guild_id = $1 AND user_id = $2", guild_id, user_id
    )
    if ultimo is None:  # jogador sem linha ainda: não tem o que renovar, mas pode usar depois
        await _fetch(
            "INSERT INTO jogadores (guild_id, user_id, reset_ultimo) VALUES ($1, $2, $3) "
            "ON CONFLICT DO NOTHING", guild_id, user_id, agora,
        )
        return True, agora + espera
    return False, ultimo + espera


async def busca_info(guild_id: int, user_id: int, maximo: int):
    """Bênção Divina. Retorna (alvo armado ou None, usos que restam, quando a janela de 24 h reseta)."""
    row = await _fetchrow(
        "SELECT busca_usos, busca_inicio, busca_alvo FROM jogadores WHERE guild_id = $1 AND user_id = $2",
        guild_id, user_id,
    )
    if not row:
        return None, maximo, 0
    agora = int(time.time())
    if agora - row["busca_inicio"] >= JANELA_EXTRA:
        return row["busca_alvo"], maximo, 0
    return row["busca_alvo"], max(maximo - row["busca_usos"], 0), row["busca_inicio"] + JANELA_EXTRA


async def armar_busca(guild_id: int, user_id: int, alvo: str, maximo: int):
    """Gasta 1 uso e deixa o próximo roll garantido ('wishlist' ou 'serie:<obra>').
    Retorna (ok, usos que restam, quando a janela reseta)."""
    agora = int(time.time())
    row = await _fetchrow(
        """
        INSERT INTO jogadores (guild_id, user_id, busca_usos, busca_inicio, busca_alvo) VALUES ($1, $2, 1, $3, $5)
        ON CONFLICT (guild_id, user_id) DO UPDATE SET
            busca_usos = CASE WHEN excluded.busca_inicio - jogadores.busca_inicio >= $4
                              THEN 1 ELSE jogadores.busca_usos + 1 END,
            busca_inicio = CASE WHEN excluded.busca_inicio - jogadores.busca_inicio >= $4
                                THEN excluded.busca_inicio ELSE jogadores.busca_inicio END,
            busca_alvo = excluded.busca_alvo
            WHERE excluded.busca_inicio - jogadores.busca_inicio >= $4 OR jogadores.busca_usos < $6
        RETURNING busca_usos, busca_inicio
        """,
        guild_id, user_id, agora, JANELA_EXTRA, alvo, maximo,
    )
    if row:
        return True, maximo - row["busca_usos"], row["busca_inicio"] + JANELA_EXTRA
    _, _, reseta_em = await busca_info(guild_id, user_id, maximo)
    return False, 0, reseta_em


async def limpar_busca(guild_id: int, user_id: int):
    """Tira o roll garantido armado (depois que ele foi usado)."""
    await _fetch(
        "UPDATE jogadores SET busca_alvo = NULL WHERE guild_id = $1 AND user_id = $2", guild_id, user_id
    )


async def busca_alvo_armado(guild_id: int, user_id: int):
    """O roll garantido que o jogador deixou armado ('wishlist' ou 'serie:<obra>'), ou None."""
    return await _fetchval(
        "SELECT busca_alvo FROM jogadores WHERE guild_id = $1 AND user_id = $2", guild_id, user_id
    )
