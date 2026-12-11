"""Banco de dados (SQLite) compartilhado pelos módulos do jogo de waifus."""
import sqlite3
import time
from pathlib import Path

ARQUIVO_DB = Path(__file__).resolve().parent.parent / "waifus.db"  # fica na raiz do projeto
COOLDOWN_CLAIM = 60 * 60  # 1 waifu por hora (em segundos)
MAX_ROLLS = 10            # rolls por janela
JANELA_ROLLS = 60 * 60    # a janela de rolls dura 1 hora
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
        rolls_usados INTEGER NOT NULL DEFAULT 0,
        rolls_inicio INTEGER NOT NULL DEFAULT 0,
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
_colunas_j = {linha[1] for linha in db.execute("PRAGMA table_info(jogadores)")}
if "rolls_usados" not in _colunas_j:
    db.execute("ALTER TABLE jogadores ADD COLUMN rolls_usados INTEGER NOT NULL DEFAULT 0")
if "rolls_inicio" not in _colunas_j:
    db.execute("ALTER TABLE jogadores ADD COLUMN rolls_inicio INTEGER NOT NULL DEFAULT 0")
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


# ---------- Rolls ----------
def rolls_info(guild_id: int, user_id: int):
    """Retorna (rolls restantes, timestamp em que a janela reseta).
    Se o jogador não tem janela ativa, volta (MAX_ROLLS, 0)."""
    row = db.execute(
        "SELECT rolls_usados, rolls_inicio FROM jogadores WHERE guild_id = ? AND user_id = ?",
        (guild_id, user_id),
    ).fetchone()
    agora = int(time.time())
    if not row or agora - row[1] >= JANELA_ROLLS:
        return MAX_ROLLS, 0
    return MAX_ROLLS - row[0], row[1] + JANELA_ROLLS


def usar_roll(guild_id: int, user_id: int):
    """Gasta 1 roll. Retorna (conseguiu, rolls restantes, timestamp em que a janela reseta)."""
    with db:
        row = db.execute(
            "SELECT rolls_usados, rolls_inicio FROM jogadores WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id),
        ).fetchone()
        agora = int(time.time())
        if not row or agora - row[1] >= JANELA_ROLLS:
            usados, inicio = 0, agora  # começa uma janela nova
        else:
            usados, inicio = row

        if usados >= MAX_ROLLS:
            return False, 0, inicio + JANELA_ROLLS

        usados += 1
        db.execute(
            """
            INSERT INTO jogadores (guild_id, user_id, rolls_usados, rolls_inicio) VALUES (?, ?, ?, ?)
            ON CONFLICT (guild_id, user_id)
            DO UPDATE SET rolls_usados = excluded.rolls_usados, rolls_inicio = excluded.rolls_inicio
            """,
            (guild_id, user_id, usados, inicio),
        )
    return True, MAX_ROLLS - usados, inicio + JANELA_ROLLS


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
