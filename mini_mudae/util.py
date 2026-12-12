"""Funções puras de apoio (não dependem do discord nem do banco)."""
import re

_HEX = re.compile(r"^[0-9a-f]+$")
_EMOJI_CUSTOM = re.compile(r"^<a?:\w{2,32}:(\d{15,25})>$")


def escapar_like(texto: str) -> str:
    """Escapa %, _ e \\ para usar o texto dentro de um LIKE/ILIKE."""
    return texto.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def separar_nome_serie(texto: str):
    """'Rem | Re:Zero' -> ('Rem', 'Re:Zero'). Sem '|' devolve (texto, None)."""
    if "|" in texto:
        nome, serie = texto.split("|", 1)
        return nome.strip(), (serie.strip() or None)
    return texto.strip(), None


def parse_cor(texto: str):
    """'#ff66aa', 'ff66aa', '0xff66aa' ou '#f6a' -> inteiro. Devolve None se for inválida."""
    t = texto.strip().lower().lstrip("#")
    if t.startswith("0x"):
        t = t[2:]
    if len(t) == 3 and _HEX.match(t):
        t = "".join(c * 2 for c in t)
    if len(t) == 6 and _HEX.match(t):
        return int(t, 16)
    return None


def id_emoji_custom(texto: str):
    """'<:ouro:123456789012345678>' -> 123456789012345678. Se não for custom, None."""
    m = _EMOJI_CUSTOM.match(texto.strip())
    return int(m.group(1)) if m else None


def emoji_valido(texto: str) -> bool:
    """Aceita emoji personalizado (<:nome:id>) ou um emoji unicode (nada de letras soltas)."""
    t = texto.strip()
    if id_emoji_custom(t) is not None:
        return True
    return 0 < len(t) <= 16 and not t.isascii() and not any(c.isspace() for c in t)


def tokens_busca(texto: str, maximo: int = 5):
    """Quebra a busca em palavras (a ordem não importa na hora de procurar)."""
    return texto.split()[:maximo]
