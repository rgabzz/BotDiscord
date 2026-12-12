"""Baixa as fotos das personagens pra mandar como anexo.

Com o link direto, quem carrega a imagem é o Discord, e às vezes ela não aparece.
Aqui o bot baixa o arquivo; se o link salvo morreu, pede o atual ao AniList.
"""
import asyncio
import os

import aiohttp

from . import banco

ANILIST_URL = os.getenv("ANILIST_URL", "https://graphql.anilist.co")
TIMEOUT = aiohttp.ClientTimeout(total=10)
TAMANHO_MAX = 2 * 1024 * 1024  # fotos do AniList são bem menores que isso
EXTENSOES = {"image/jpeg": "jpg", "image/png": "png", "image/gif": "gif", "image/webp": "webp"}
QUERY = "query ($id: Int) { Character(id: $id) { image { large } } }"


async def _baixar(sessao: aiohttp.ClientSession, url: str):
    """(bytes, extensão) da imagem, ou None se o link não funcionar."""
    for _ in range(2):  # uma segunda chance pra falhas passageiras
        try:
            async with sessao.get(url) as resp:
                extensao = EXTENSOES.get(resp.content_type)
                if resp.status != 200 or not extensao or (resp.content_length or 0) > TAMANHO_MAX:
                    print(f"Foto não baixou ({resp.status}, {resp.content_type}): {url}")
                    return None
                return await resp.read(), extensao
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as e:
            print(f"Foto não baixou ({type(e).__name__}): {url}")
    return None


async def _link_atual(sessao: aiohttp.ClientSession, character_id: int):
    """Link da foto que o AniList usa hoje, ou None se não houver foto."""
    try:
        async with sessao.post(ANILIST_URL, json={"query": QUERY, "variables": {"id": character_id}}) as resp:
            if resp.status != 200:
                return None
            dados = await resp.json()
        url = dados["data"]["Character"]["image"]["large"]
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, KeyError, TypeError):
        return None
    return url if url and "default.jpg" not in url else None


async def _foto(sessao: aiohttp.ClientSession, item: dict):
    foto = await _baixar(sessao, item["image"])
    if foto:
        return foto
    url = await _link_atual(sessao, item["id"])
    if not url or url == item["image"]:
        return None
    foto = await _baixar(sessao, url)
    if foto:  # só grava o link novo depois de confirmar que ele funciona
        await banco.atualizar_imagem(item["id"], url)
        item["image"] = url
    return foto


async def baixar_fotos(itens: list[dict]) -> list:
    """Uma entrada por item: (bytes, extensão) ou None."""
    async with aiohttp.ClientSession(timeout=TIMEOUT) as sessao:
        return await asyncio.gather(*(_foto(sessao, i) for i in itens))
