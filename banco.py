"""Banco de dados (SQLite) compartilhado pelos módulos do jogo de waifus."""
import sqlite3
import time

ARQUIVO_DB = "waifus.db"
COOLDOWN_CLAIM = 60 * 60  # 1 waifu por hora (em segundos)
EMOJI_ESMERALDA = "💚"    # troque por um emoji personalizado se quiser

db = sqlite3.connect(ARQUIVO_DB)

db.execute(
    """
    CREATE TABLE IF NOT EXISTS waifus (
        guild_id     INTEGER NOT NULL,
        character_id INTEGER NOT NULL,
        name         TEXT    NOT NULL,
        series       TEXT    NOT NULL,
        image        TEXT    NOT NULL,
        owner_id     INTEGER NOT NULL,
        nota         REAL    NOT NULL DEFAULT 0,
        valor        INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (guild_id, character_id)
    )
    """
)
db.execute(
    """
    CREATE TABLE IF NOT EXISTS jogadores (
        guild_id     INTEGER NOT NULL,
        user_id      INTEGER NOT NULL,
        esmeraldas   INTEGER NOT NULL DEFAULT 0,
        ultimo_claim INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (guild_id, user_id)
    )
    """
)

# Migração: bancos criados na versão antiga não têm as colunas nota e valor
_colunas = {linha[1] for linha in db.execute("PRAGMA table_info(waifus)")}
if "nota" not in _colunas:
    db.execute("ALTER TABLE waifus ADD COLUMN nota REAL NOT NULL DEFAULT 0")
if "valor" not in _colunas:
    db.execute("ALTER TABLE waifus ADD COLUMN valor INTEGER NOT NULL DEFAULT 0")
db.commit()


# ---------- Waifus ----------
def dono_da_waifu(guild_id: int, character_id: int):
    row = db.execute(
        "SELECT owner_id FROM waifus WHERE guild_id = ? AND character_id = ?",
        (guild_id, character_id),
    ).fetchone()
    return row[0] if row else None


def registrar_claim(guild_id: int, user_id: int, w: dict):
    """Salva a waifu no jogador e inicia o tempo de espera.
    Levanta sqlite3.IntegrityError se a waifu já tiver dono."""
    with db:
        db.execute(
            """
            INSERT INTO waifus (guild_id, character_id, name, series, image, owner_id, nota, valor)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (guild_id, w["id"], w["name"], w["series"], w["image"], user_id, w["nota"], w["valor"]),
        )
        db.execute(
            """
            INSERT INTO jogadores (guild_id, user_id, ultimo_claim) VALUES (?, ?, ?)
            ON CONFLICT (guild_id, user_id) DO UPDATE SET ultimo_claim = excluded.ultimo_claim
            """,
            (guild_id, user_id, int(time.time())),
        )


def proximo_claim(guild_id: int, user_id: int) -> int:
    """Timestamp (em segundos) de quando o jogador poderá pegar outra waifu."""
    row = db.execute(
        "SELECT ultimo_claim FROM jogadores WHERE guild_id = ? AND user_id = ?",
        (guild_id, user_id),
    ).fetchone()
    return row[0] + COOLDOWN_CLAIM if row else 0


def lista_colecao(guild_id: int, user_id: int):
    return db.execute(
        """
        SELECT name, series, nota, valor FROM waifus
        WHERE guild_id = ? AND owner_id = ?
        ORDER BY valor DESC, name
        """,
        (guild_id, user_id),
    ).fetchall()


def resumo(guild_id: int, user_id: int):
    """Retorna (quantidade de waifus, valor total da coleção)."""
    return db.execute(
        "SELECT COUNT(*), COALESCE(SUM(valor), 0) FROM waifus WHERE guild_id = ? AND owner_id = ?",
        (guild_id, user_id),
    ).fetchone()


def buscar_waifus(guild_id: int, user_id: int, termo: str):
    """Waifus do jogador cujo nome contém o termo. Retorna (character_id, nome, valor)."""
    termo = termo.casefold()
    linhas = db.execute(
        "SELECT character_id, name, valor FROM waifus WHERE guild_id = ? AND owner_id = ? ORDER BY name",
        (guild_id, user_id),
    ).fetchall()
    return [l for l in linhas if termo in l[1].casefold()]


def vender_waifu(guild_id: int, user_id: int, character_id: int):
    """Remove a waifu do jogador e paga o valor dela. Retorna o valor, ou None se não existir."""
    with db:
        row = db.execute(
            "SELECT valor FROM waifus WHERE guild_id = ? AND character_id = ? AND owner_id = ?",
            (guild_id, character_id, user_id),
        ).fetchone()
        if not row:
            return None
        db.execute(
            "DELETE FROM waifus WHERE guild_id = ? AND character_id = ?",
            (guild_id, character_id),
        )
        db.execute(
            """
            INSERT INTO jogadores (guild_id, user_id, esmeraldas) VALUES (?, ?, ?)
            ON CONFLICT (guild_id, user_id) DO UPDATE SET esmeraldas = esmeraldas + excluded.esmeraldas
            """,
            (guild_id, user_id, row[0]),
        )
    return row[0]


# ---------- Esmeraldas ----------
def saldo(guild_id: int, user_id: int) -> int:
    row = db.execute(
        "SELECT esmeraldas FROM jogadores WHERE guild_id = ? AND user_id = ?",
        (guild_id, user_id),
    ).fetchone()
    return row[0] if row else 0


# ---------- Reset ----------
def contagem_servidor(guild_id: int):
    """Retorna (quantidade de waifus, quantidade de jogadores) do servidor."""
    waifus = db.execute("SELECT COUNT(*) FROM waifus WHERE guild_id = ?", (guild_id,)).fetchone()[0]
    jogadores = db.execute("SELECT COUNT(*) FROM jogadores WHERE guild_id = ?", (guild_id,)).fetchone()[0]
    return waifus, jogadores


def resetar_servidor(guild_id: int):
    """Apaga waifus, esmeraldas e tempos de espera de todos os jogadores do servidor."""
    with db:
        waifus = db.execute("DELETE FROM waifus WHERE guild_id = ?", (guild_id,)).rowcount
        jogadores = db.execute("DELETE FROM jogadores WHERE guild_id = ?", (guild_id,)).rowcount
    return waifus, jogadores
