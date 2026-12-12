# Mini-Mudae — comandos

Prefixo: `$`. Todos funcionam só em servidores (não na DM do bot).

| Comando | Apelidos | O que faz |
|---|---|---|
| `$w` | `$waifu`, `$roll` | Sorteia uma waifu com raridade, nota, valor e botão 💖 Claim. Limite de 10 rolls por hora. |
| `$tu [@membro]` | `$tempo` | Mostra em quanto tempo você pode dar claim de novo e quantos rolls ainda tem. |
| `$harem [@membro]` | `$colecao`, `$mm` | Mostra o harem (sua coleção ou a de outro membro), com o valor total. **Paginado com botões ◀ ▶** (10 por página; só quem pediu vira a página). |
| `$harem nome <texto>` | | Dá um nome ao seu harem (até 50 caracteres). |
| `$harem cor <#hex>` | | Cor do embed do seu harem. Ex.: `$harem cor #ff66aa`. |
| `$harem descricao <texto>` | `desc`, `bio` | Descrição do seu harem (até 300 caracteres). |
| `$harem foto <waifu>` | `favorita` | Escolhe uma waifu sua como foto do perfil do harem. |
| `$harem limpar` | | Volta nome, descrição, cor e foto ao padrão. |
| `$ver <nome>` | `$ficha` | Ficha de uma waifu **sua**: imagem grande, raridade, nota, valor, ranking e favoritos. |
| `$buscar <nome>` | `$busca`, `$procurar` | Procura uma personagem no catálogo e mostra rank, nota, valor e o dono no servidor (ou **livre**). Dá pra filtrar pela obra: `$buscar Rem \| Re:Zero`. |
| `$serie <obra>` | `$obra` | Lista as personagens de uma obra (paginado), cada uma com rank, nota, valor e dono/livre. |
| `$saldo` | `$ouro`, `$esmeraldas`, `$perfil` | Mostra seu ouro, sua coleção e quando pode pegar outra waifu. |
| `$vender <nome>` | `$sell` | Vende uma waifu sua pelo valor dela. Ela volta pro sorteio. |
| `$emoji [<emoji> \| padrao]` | `$emojiouro` | Mostra o emoji do ouro do servidor. Com a permissão *Gerenciar Servidor*, troca por outro (ex.: o emoji personalizado do ouro de leprechaun) ou volta ao padrão. |
| `$resetar` | `$reset` | **Só administradores.** Apaga waifus, ouro, rolls, tempos de espera e o perfil do harem de todos do servidor (pede confirmação). |

## Raridades (chance de sair em cada roll)
| Raridade | Chance | Posição no ranking do AniList | Nota aproximada | Valor aproximado |
|---|---|---|---|---|
| 🌟 Lendária | 2% | 1–50 | 9.4 a 10 | 880 a 1000 |
| 🟣 Épica | 6% | 51–200 | 8.4 a 9.4 | 710 a 880 |
| 🔵 Rara | 15% | 201–500 | 6.8 a 8.4 | 460 a 710 |
| 🟢 Incomum | 27% | 501–1000 | 4.7 a 6.8 | 220 a 460 |
| ⚪ Comum | 50% | 1001 até o fim do catálogo | 1.0 a 4.7 (do 2000º em diante fica em 1.0) | 10 a 220 |

O catálogo tem **todas as personagens femininas do AniList** (importadas com `importar_anilist.py`, veja `DEPLOY.md`). A posição é o ranking por favoritos entre elas.
As chances ficam na lista `RARIDADES` do `waifus.py` e dá pra mudar à vontade.

## Regras do jogo
- Moeda: **ouro de leprechaun**. O emoji padrão vem da variável `EMOJI_OURO` do `.env` (se não existir, usa 🪙) e cada servidor pode trocar o seu com `$emoji`. A imagem do emoji está em `assets/ouro_leprechaun.png`: suba no servidor (Configurações → Emojis) com o nome `ouro` e use `$emoji <:ouro:ID>`.
- Os valores das waifus vão de 10 a 1000 de ouro (a coluna do banco continua se chamando `esmeraldas`, só o que aparece no Discord mudou).
- Limite de **10 rolls por hora** por jogador: a contagem começa no primeiro roll e reseta 1 hora depois.
- Limite de **1 claim por hora** por jogador.
- O botão Claim some depois de 60 segundos.

## Arquivos da pasta
- `banco.py`: banco de dados PostgreSQL/Neon (não tem comandos).
- `waifus.py`: `$w` (sorteio, raridades e botão Claim).
- `harem.py`: `$harem` (coleção paginada e perfil) e `$ver`.
- `catalogo.py`: `$buscar` e `$serie`.
- `paginas.py`: botões ◀ ▶ reutilizáveis.
- `util.py`: funções de apoio (busca, cor, emoji).
- `economia.py`: `$saldo`, `$vender` e `$emoji`.
- `tempo.py`: `$tu`.
- `reset.py`: `$resetar`.
