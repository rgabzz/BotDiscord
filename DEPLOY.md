# Deploy: Render + Neon (com TODAS as waifus do AniList)

## Como funciona agora
- **Neon** guarda tudo: o catálogo de personagens (importado do AniList) e o progresso do jogo (waifus, ouro, rolls, perfil dos harens).
- **O bot não chama mais o AniList a cada `$w`.** Ele sorteia direto do catálogo no banco (mais rápido e sem risco de limite de requisições).
- **Render** só roda o `main.py`.

O AniList limita qualquer busca ordenada a 100 páginas (5.000 personagens), por isso o catálogo completo é importado por varredura de IDs com o `importar_anilist.py`.

---

## 1. Criar o banco no Neon
1. Crie um projeto em https://neon.com e, no painel, clique em **Connect** e copie a *connection string*.
2. Use a versão **pooled** (host com `-pooler`) ou a direta, tanto faz: o bot já trata as duas.
3. Coloque no `.env` do seu PC:
   ```
   DISCORD_TOKEN=...
   DATABASE_URL=postgresql://usuario:senha@ep-xxxx-pooler.regiao.aws.neon.tech/neondb?sslmode=require
   ```

## 2. Importar as waifus (uma vez, no seu PC)
```bash
pip install -r requirements.txt
python importar_anilist.py
```
- Varre os IDs do AniList de 50 em 50, guarda só personagens **femininas, com foto e com obra ligada**, e no fim calcula o ranking por favoritos.
- Respeita o limite de 90 req/min do AniList, então **leva algumas horas** na primeira vez.
- Pode apertar Ctrl+C a qualquer momento: o progresso fica salvo e é só rodar de novo pra continuar.
- Teste rápido: `python importar_anilist.py --inicio 1 --fim 20000`
- Só recalcular o ranking: `python importar_anilist.py --so-rank`
- Rode de novo de vez em quando (`--recomecar`) pra pegar personagens novas e atualizar os favoritos.

> O bot só sorteia depois que o ranking existir. Se rodar `$w` antes de importar, ele avisa que o catálogo não foi importado.

## 3. (Opcional) Levar os dados do bot antigo
Se você já tinha waifus/esmeraldas no `waifus.db` (SQLite):
```bash
python migrar_sqlite.py caminho/do/waifus.db
```

## 4. Testar localmente
```bash
python main.py
```

## 5. Subir no Render
1. Suba o código no GitHub (o `.env` está no `.gitignore`, não vai junto).
2. No Render: **New > Blueprint** e escolha o repositório (ele lê o `render.yaml`), ou crie manualmente um **Background Worker** com:
   - Build: `pip install -r requirements.txt`
   - Start: `python main.py`
3. Em **Environment**, defina `DISCORD_TOKEN` e `DATABASE_URL`.

### Plano do Render (importante)
| Opção | Custo | Observação |
|---|---|---|
| **Background Worker** | Pago | Roda 24h, é o jeito certo pra bot. Não existe worker grátis. |
| **Web Service grátis** | Grátis | Dorme após 15 min sem requisições HTTP (o bot cai). Dá pra segurar acordado com um monitor externo (UptimeRobot) chamando `https://SEU-APP.onrender.com/health` a cada 5 min. Funciona, mas é gambiarra e não é garantido. |

O `main.py` sobe o endpoint `/health` automaticamente quando existe a variável `PORT` (o que acontece no Web Service). No Worker ele não sobe nada.

## O `$w` só sorteia depois que o catálogo tem ranking
O `importar_anilist.py` só calcula o ranking (a posição por favoritos) **no final** da varredura. Enquanto isso, o `$w` responde que o catálogo ainda não tem ranking. Pra liberar o sorteio com o que já foi importado, rode em outro terminal `python importar_anilist.py --so-rank` (dá pra repetir quando a importação avançar). Ao pausar a importação com Ctrl+C, o ranking agora também é calculado.

## Busca rápida (`$buscar` e `$serie`) e perfil do harem
Na primeira vez que o bot sobe, ele cria sozinho as colunas novas do perfil (`jogadores.harem_*`), a tabela `config_servidor` (emoji por servidor) e, se o banco permitir, a extensão `pg_trgm` com os índices de busca em `personagens` (a criação dos índices pode levar alguns segundos). O Neon permite `pg_trgm`. Se a extensão não puder ser criada, o bot avisa no log e as buscas continuam funcionando, só sem o índice e sem a busca por semelhança (erros de digitação).
Se preferir rodar na mão, o mesmo está em `migracao_harem_busca.sql`.

## Emoji do ouro
Suba `assets/ouro_leprechaun.png` como emoji do seu servidor (nome `ouro`), pegue o ID digitando `\:ouro:` no chat e use `$emoji <:ouro:ID>`. Pra valer em todos os servidores por padrão, coloque o mesmo valor em `EMOJI_OURO` (no `.env` e no painel do Render).

## Problemas comuns
- **"Não consegui buscar uma waifu"**: o catálogo está vazio ou sem ranking. Rode o passo 2 (ou `--so-rank`).
- **Primeiro comando depois de um tempo parado fica lento**: o Neon suspende o banco quando ocioso e leva um instante pra acordar. O bot reconecta sozinho.
- **Bot não responde comandos**: confira se *Message Content Intent* está ligado no Discord Developer Portal.
