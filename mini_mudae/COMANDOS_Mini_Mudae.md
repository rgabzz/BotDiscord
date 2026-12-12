# Mini-Mudae — comandos

Prefixo: `$`. Todos funcionam só em servidores (não na DM do bot).

| Comando | Apelidos | O que faz |
|---|---|---|
| `$w` | `$waifu`, `$roll` | Sorteia uma waifu com raridade, nota, valor e botão 💖 Claim. Limite de 10 rolls por hora. |
| `$tu [@membro]` | `$tempo` | Mostra em quanto tempo você pode dar claim de novo e quantos rolls ainda tem. |
| `$colecao [@membro]` | `$harem`, `$mm` | Mostra a coleção (sua ou de outro membro) e o valor total. |
| `$saldo` | `$esmeraldas`, `$perfil` | Mostra suas esmeraldas, sua coleção e quando pode pegar outra waifu. |
| `$vender <nome>` | `$sell` | Vende uma waifu sua pelo valor dela. Ela volta pro sorteio. |
| `$resetar` | `$reset` | **Só administradores.** Apaga waifus, esmeraldas, rolls e tempos de espera de todos do servidor (pede confirmação). |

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
- Moeda: esmeralda 💚 (o emoji se troca em `banco.py`).
- Limite de **10 rolls por hora** por jogador: a contagem começa no primeiro roll e reseta 1 hora depois.
- Limite de **1 claim por hora** por jogador.
- O botão Claim some depois de 60 segundos.

## Arquivos da pasta
- `banco.py`: banco de dados PostgreSQL/Neon (não tem comandos).
- `waifus.py`: `$w` e `$colecao`.
- `economia.py`: `$saldo` e `$vender`.
- `tempo.py`: `$tu`.
- `reset.py`: `$resetar`.
