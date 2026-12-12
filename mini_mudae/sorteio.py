"""Sorteio no estilo Mudae.

- O pool de personagens é baixado UMA vez do AniList e guardado no SQLite.
- Cada roll sorteia localmente, sem chamar a API.
- Todas as personagens têm a MESMA chance (1 / tamanho do pool). Fama, nota e valor
  não influenciam. As únicas coisas que mexem nos pesos são:
    * raridade (config do jogador): reivindicadas pesam 1/raridade;
    * wishlist (do jogador): personagens desejadas pesam PESO_WISHLIST vezes mais;
    * séries desativadas pelo jogador: saem do pool dele.
"""
import asyncio
import random
import traceback

import aiohttp

from . import banco

# ---------- Configurações ----------
ANILIST_URL = "https://graphql.anilist.co"
POR_PAGINA = 50
PAGINAS = 40            # quantas páginas do ranking de favoritos baixar (40 x 50 = 2000 personagens)
PAUSA_ENTRE_PAGINAS = 1.0   # segundos; o AniList limita as requisições por minuto
NOTA_RANK_MAX = 2000    # posição do ranking que vale nota 1.0 (não muda se você aumentar PAGINAS)

GENERO_POOL = "Female"  # gênero sorteado nos rolls. Use None para sortear todos.
PESO_WISHLIST = 10      # personagem da wishlist tem peso 10x maior nos rolls do dono
MAX_WISHLIST = 20       # tamanho máximo da wishlist de cada jogador
RARIDADE_MAX = 100      # maior valor aceito no $setrare

QUERY = """
query ($page: Int, $porPagina: Int) {
  Page(page: $page, perPage: $porPagina) {
    characters(sort: FAVOURITES_DESC) {
      id
      gender
      favourites
      name { full }
      image { large }
      media(perPage: 1) { nodes { title { romaji } } }
    }
  }
}
"""

_carregando = False


def carregando() -> bool:
    """True enquanto o pool está sendo baixado."""
    return _carregando


def calcular_nota_valor(rank: int):
    """Só informação do cartão e da venda: NÃO afeta a chance de sair.
    Quanto mais popular no AniList (rank menor), maior a nota e o valor.
    Nota vai de 1.0 a 10.0 e o valor de 10 a 1000 esmeraldas."""
    posicao = min(max(rank - 1, 0), NOTA_RANK_MAX - 1) / (NOTA_RANK_MAX - 1)  # 0 = mais popular
    nota = round(10 - 9 * posicao ** 0.75, 1)
    valor = round(nota ** 2) * 10
    return nota, valor


# ---------- Carregar o pool do AniList ----------
async def _buscar_pagina(sessao: aiohttp.ClientSession, pagina: int):
    """Baixa uma página do ranking. Retorna a lista de personagens ou None se falhar."""
    for _ in range(5):
        try:
            async with sessao.post(
                ANILIST_URL,
                json={"query": QUERY, "variables": {"page": pagina, "porPagina": POR_PAGINA}},
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp:
                if resp.status == 429:  # limite de requisições: espera o tempo que o AniList pede
                    await asyncio.sleep(int(resp.headers.get("Retry-After", "30")) + 1)
                    continue
                if resp.status != 200:
                    await asyncio.sleep(3)
                    continue
                dados = await resp.json()
        except (aiohttp.ClientError, asyncio.TimeoutError):
            await asyncio.sleep(3)
            continue

        if not dados.get("data"):
            await asyncio.sleep(3)
            continue

        lote = []
        for i, c in enumerate(dados["data"]["Page"]["characters"]):
            imagem = (c.get("image") or {}).get("large")
            if not imagem or "default.jpg" in imagem:
                continue
            rank = (pagina - 1) * POR_PAGINA + i + 1
            nota, valor = calcular_nota_valor(rank)
            midias = c["media"]["nodes"]
            serie = (midias[0]["title"]["romaji"] if midias else None) or "Desconhecida"
            lote.append(
                {
                    "id": c["id"],
                    "name": c["name"]["full"],
                    "series": serie,
                    "image": imagem,
                    "genero": c["gender"],
                    "favoritos": c["favourites"],
                    "nota": nota,
                    "valor": valor,
                }
            )
        return lote
    return None


async def carregar_pool(forcar: bool = False) -> bool:
    """Baixa o pool do AniList para o SQLite. Se o pool já estiver completo, não faz nada
    (a não ser com forcar=True, que atualiza tudo). Retorna True se o pool ficou completo."""
    global _carregando
    if _carregando:
        return False
    if banco.pool_completo() and not forcar:
        return True

    _carregando = True
    try:
        print(f"Baixando o pool de personagens do AniList ({PAGINAS} páginas)...")
        async with aiohttp.ClientSession() as sessao:
            for pagina in range(1, PAGINAS + 1):
                lote = await _buscar_pagina(sessao, pagina)
                if lote is None:
                    print(f"Falha ao baixar a página {pagina}. O pool ainda não está completo.")
                    return False
                banco.salvar_personagens(lote)
                await asyncio.sleep(PAUSA_ENTRE_PAGINAS)
        banco.definir_pool_completo(True)
        print(f"Pool pronto: {banco.tamanho_pool(GENERO_POOL)} personagens sorteáveis.")
        return True
    except Exception:
        traceback.print_exc()
        return False
    finally:
        _carregando = False


# ---------- Sorteio ----------
def sortear(guild_id: int, user_id: int):
    """Sorteia uma personagem para o jogador. Retorna um dict (id, name, series, image,
    favoritos, nota, valor, desejada) ou None se o pool dele estiver vazio.

    Peso de cada candidata:
      livre             -> 1
      reivindicada      -> 1 / raridade   (raridade >= 1, config do jogador)
      desejada (wish)   -> peso x PESO_WISHLIST
    """
    candidatos = banco.candidatos_sorteio(guild_id, user_id, GENERO_POOL)
    if not candidatos:
        return None

    raridade = max(1.0, banco.raridade_do_jogador(guild_id, user_id))
    pesos = []
    for c in candidatos:
        peso = 1.0 / raridade if c["reivindicada"] else 1.0
        if c["desejada"]:
            peso *= PESO_WISHLIST
        pesos.append(peso)

    return random.choices(candidatos, weights=pesos, k=1)[0]
