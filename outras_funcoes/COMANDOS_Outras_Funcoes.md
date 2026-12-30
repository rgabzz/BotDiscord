# Outras funções — comandos

Prefixo: `$`.

## Básicos (`basico.py`)
| Comando | O que faz |
|---|---|
| `$ping` | Mostra a latência do bot. |
| `$dado [lados]` | Rola um dado (2 a 1000 lados, padrão 6). Ex: `$dado 20` |
| `$lembrete <minutos> <mensagem>` | Te avisa no canal depois de X minutos (1 a 1440). Ex: `$lembrete 10 tirar o bolo` |

## Enquetes (`enquetes.py`)
| Comando | O que faz |
|---|---|
| `$enquete "Pergunta" "Opção 1" "Opção 2" ...` | Cria uma enquete com botões (2 a 10 opções). |
| `$enquete "Pergunta" "Op 1" "Op 2" --tempo 30` | Igual, mas encerra sozinha em 30 minutos (padrão 60, máximo 10080). |
| `$encerrarenquete` | Encerra a enquete ativa do canal. Só quem criou ou quem tem *Gerenciar mensagens*. |

Observações: as enquetes só funcionam em servidores, cada canal pode ter uma enquete ativa por vez, e se o bot reiniciar os botões das enquetes abertas deixam de funcionar.

## Música (`musica.py`)
| Comando | O que faz |
|---|---|
| `$tocar <link ou nome>` (ou `$play`) | Toca o áudio ou adiciona à fila. |
| `$pausar` / `$continuar` | Pausa e retoma. |
| `$pular` | Vai pra próxima. |
| `$fila` | Mostra as 10 próximas. |
| `$parar` | Limpa a fila e sai do canal de voz. |
