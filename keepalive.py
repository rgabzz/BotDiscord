"""Mini servidor HTTP de saúde.

O Render exige que web services escutem em $PORT. Só sobe se a variável PORT
existir (no Render web service ela existe; em Background Worker e no seu PC não).
"""
import os

from aiohttp import web


async def iniciar():
    porta = os.getenv("PORT")
    if not porta:
        return None

    async def saude(_request):
        return web.Response(text="ok")

    app = web.Application()
    app.router.add_get("/", saude)
    app.router.add_get("/health", saude)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", int(porta)).start()
    print(f"Servidor de saúde na porta {porta}")
    return runner
