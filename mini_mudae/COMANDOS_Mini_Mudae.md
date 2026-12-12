# Mini-Mudae — comandos

Prefixo: `$`. Todos funcionam só em servidores (não na DM do bot).

| Comando | Apelidos | O que faz |
|---|---|---|
| `$w` | `$wa`, `$waifu`, `$roll` | Sorteia uma waifu com raridade, nota, valor e botão 💖 Claim. Limite de 10 rolls por hora (as medalhas aumentam). Nos primeiros 10 s só quem deu o roll pode pegar. |
| `$tu [@membro]` | `$ru`, `$mu`, `$tempo` | Mostra em quanto tempo você pode dar claim de novo (cooldown de **2 h**, as medalhas reduzem), quantos rolls ainda tem e quantas recargas de rolls guardou. |
| `$rolls` | `$recarga`, `$recarregar` | Gasta **1 recarga** pra voltar aos 10 rolls na hora. Só vale **quando os rolls acabaram** (com rolls sobrando ele não gasta nada). Recargas se ganham em `$desafio` e `$boss` (veja abaixo). |
| `$harem [@membro]` | `$colecao`, `$mm` | Mostra o harem (sua coleção ou a de outro membro), com o valor total. **Paginado com botões ◀ ▶** (10 por página; só quem pediu vira a página). |
| `$harem nome <texto>` | | Dá um nome ao seu harem (até 50 caracteres). |
| `$harem cor <#hex>` | | Cor do embed do seu harem. Ex.: `$harem cor #ff66aa`. |
| `$harem descricao <texto>` | `desc`, `bio` | Descrição do seu harem (até 300 caracteres). |
| `$harem foto <waifu>` | `favorita`, `thumb` | Escolhe uma waifu sua como foto do perfil do harem. |
| `$harem limpar` | | Volta nome, descrição, cor e foto ao padrão. |
| `$ver <nome>` | `$ficha` | Ficha de uma waifu **sua**: imagem grande, raridade, nota, valor, ranking e favoritos. |
| `$buscar <nome>` | `$im`, `$busca`, `$procurar` | Procura uma personagem no catálogo e mostra rank, nota, valor e o dono no servidor (ou **livre**). Dá pra filtrar pela obra: `$buscar Rem \| Re:Zero`. |
| `$serie <obra>` | `$ima`, `$obra` | Lista as personagens de uma obra (paginado), cada uma com rank, nota, valor e dono/livre. |
| `$saldo` | `$k`, `$kakera`, `$ouro`, `$esmeraldas`, `$perfil` | Mostra seu ouro, sua coleção e quando pode pegar outra waifu. |
| `$daily` | `$dk`, `$diario` | Pega ouro 1 vez a cada 24 horas: normalmente **100**, mas pode vir **125, 150, 175, 200, 250, 300, 400, 500, 600, 750, 1000, 1500 ou até 2000** (tabela abaixo). As medalhas melhoram as chances. |
| `$dar @membro <waifu>` | `$give`, `$presentear`, `$gift` | Dá uma waifu sua de presente. Aparece um cartão com botões **Confirmar / Cancelar** (só você confirma, 60 s). |
| `$dar @membro ouro <quantia>` | | Dá ouro de presente, também com confirmação. |
| `$trocar @membro <sua waifu> \| <waifu dele(a)>` | `$troca`, `$trade` | Propõe uma troca. A outra pessoa tem 60 s pra **Aceitar / Recusar** (você também pode cancelar). A troca só vale se as duas waifus ainda forem dos donos no momento do aceite. |
| `$top [valor \| quantidade]` | `$ranking` | Ranking do servidor por valor total (padrão) ou por quantidade de waifus. Paginado; o rodapé mostra a sua posição. |
| `$caras` | `$top100`, `$maiscaras` | As 100 personagens mais valiosas do banco, com o dono de cada uma (paginado). |
| `$wish <nome> [\| obra]` | `$desejar` | Põe uma personagem na sua wishlist (**5 vagas**; a medalha Ouro do Leprechaun libera mais). Quando alguém der roll nela, o bot te marca. |
| `$unwish <nome> [\| obra]` | `$wr`, `$wishremove` | Tira uma personagem da sua wishlist. |
| `$wishlist [@membro]` | `$wl`, `$desejos` | Mostra a wishlist e quem é dono de cada personagem. |
| `$corrida` | `$cavalos` | **Só administradores.** Abre uma corrida com 5 cavalos. Cada um clica no cavalo, digita quanto apostar (60 s), e quem acertar recebe **5x**. Quando as apostas fecham, a corrida aparece animada numa mensagem nova. |
| `$roleta` | | Qualquer pessoa abre, sem pagar nada por isso. Aposte em 🔴 ou ⚫ (**2x**) ou 🟢 (**36x**), em 30 s. |
| `$anime <prêmio>` | `$adivinheanime`, `$cena` | **Só administradores.** Mostra uma cena de um anime popular; quem escrever o nome primeiro (inglês ou japonês) leva o prêmio + 1 recarga. Depois de 40 s vem outra cena, e depois a primeira letra. |
| `$desafio <prêmio> [top]` | `$quemeh` | **Só administradores.** Mostra uma waifu borrada; o primeiro a escrever o nome leva o prêmio **+ 1 recarga de rolls** (`RECARGAS_DESAFIO` no `desafio.py`; 0 desliga). `top` é de quantas mais famosas sortear (padrão 200). |
| `$duelo @membro <sua waifu> \| <waifu dele(a)>` | `$duel`, `$x1` | As duas brigam se a pessoa aceitar. Nota maior dá vantagem, mas a zebra pode ganhar. Não vale ouro. |
| `$boss <prêmio> [vida]` | | **Só administradores.** Todos atacam por 90 s; se o boss cair, o prêmio é dividido pelo dano (vida padrão 2000) e os **3 que mais bateram ganham 1 recarga de rolls** (`RECARGAS_TOP` no `boss.py`; 0 desliga). |
| `$medalhas [número]` | `$medalha`, `$trevos`, `$medals` | Mostra suas 6 medalhas (nível, custo do próximo e bloqueios) ou os detalhes de uma. |
| `$upar <número ou nome>` | `$comprarmedalha`, `$melhorar` | Compra a medalha (nível 1) ou sobe um nível, pagando em ouro (pede confirmação). |
| `$garantir <wishlist \| obra>` | `$guarantee` | **Bênção Divina.** Garante que o seu próximo `$w` seja da wishlist ou da obra escolhida. |
| `$renovar` | `$rt` | **Fortuna Celestial.** Reinicia rolls e cooldown do claim na hora. |
| `$conquistas [@membro]` | `$achievements` | Conquistas do mini-mudae (não viram cargos). |
| `$help [comando]` | `$ajuda`, `$comandos` | Lista todos os comandos. |
| `$vender <nome>` | `$divorce`, `$sell` | Vende uma waifu sua pelo valor dela. Ela volta pro sorteio. |
| `$loja` | `$shop`, `$lojinha` | Mostra a vitrine do servidor: **4 waifus livres** de raridades sorteadas, com preço. Troca a cada 3 h. Lendárias e Épicas são anunciadas no topo. |
| `$comprar <número>` | `$buy` | Compra a waifu daquele número na vitrine (pede confirmação). **1 compra por jogador em cada vitrine.** Não gasta nem espera o claim. |
| `$emoji [<emoji> \| padrao]` | `$emojiouro` | Mostra o emoji do ouro do servidor. Com a permissão *Gerenciar Servidor*, troca por outro (ex.: o emoji personalizado do ouro de leprechaun) ou volta ao padrão. |
| `$resetar` | `$reset` | **Só administradores.** Apaga waifus, ouro, rolls, recargas, tempos de espera e o perfil do harem de todos do servidor (pede confirmação). |

## Sorteio e raridades (estilo Mudae)
O sorteio é **uniforme**: toda personagem do catálogo tem a mesma chance de sair em cada roll, seja a mais famosa ou a menos conhecida. Só entram no sorteio as personagens que já têm ranking (`importar_anilist.py --so-rank`, veja `DEPLOY.md`).

A raridade não muda a chance, ela só define a cor e o emoji do cartão. Nota e valor seguem a posição no ranking do AniList:

| Raridade | Posição no ranking do AniList | Nota aproximada | Valor aproximado |
|---|---|---|---|
| 🌟 Lendária | 1–50 | 9.4 a 10 | 880 a 1000 |
| 🟣 Épica | 51–200 | 8.4 a 9.4 | 710 a 880 |
| 🔵 Rara | 201–500 | 6.8 a 8.4 | 460 a 710 |
| 🟢 Incomum | 501–1000 | 4.7 a 6.8 | 220 a 460 |
| ⚪ Comum | 1001 até o fim do catálogo | 1.0 a 4.7 (do 2000º em diante fica em 1.0) | 10 a 220 |

**Os valores não são redondos.** A nota segue a posição no ranking, mas o valor leva uma pequena variação fixa por personagem (sempre a mesma pra ela, a conta está em `calcular_nota_valor` no `waifus.py`). Então duas personagens da mesma faixa valem coisas como 11, 13, 15 ou 218 em vez de todas 10 ou 220. Na cauda do catálogo (a partir do 2000º) o valor fica entre 10 e 15; no topo, entre ~940 e 1000. Se mudar a conta, aumente `FORMULA_VALOR` no `waifus.py`: na próxima vez que o bot ligar ele recalcula o valor das waifus que já têm dono.

O catálogo tem **todas as personagens femininas do AniList** (importadas com `importar_anilist.py`). A posição é o ranking por favoritos entre elas. As faixas ficam na lista `RARIDADES` do `waifus.py`.

## Loja
A vitrine é a mesma pra todo mundo do servidor e quem comprar primeiro leva. Ela fica salva no banco, então reiniciar o bot não sorteia de novo. As trocas acontecem a cada 3 h (0h, 3h, 6h... 21h no horário de Brasília), e a vitrine nova é sorteada no primeiro `$loja` ou `$comprar` depois disso.

| Raridade | Chance por espaço | Chance de ter ao menos 1 na vitrine | Preço | Faixa aproximada de preço |
|---|---|---|---|---|
| 🌟 Lendária | 2% | ~8% | valor × 3 | 2550 a 3000 |
| 🟣 Épica | 7% | ~25% | valor × 2,5 | 1700 a 2200 |
| 🔵 Rara | 18% | ~55% | valor × 2 | 900 a 1400 |
| 🟢 Incomum | 28% | ~73% | valor × 2 | 400 a 900 |
| ⚪ Comum | 45% | ~91% | valor × 1,5 (mínimo 50) | 50 a 330 |

O preço é sempre maior que o valor da waifu. Como o `$vender` paga o valor cheio, comprar e revender dá prejuízo. Só entram na vitrine waifus sem dono; se alguém pegar uma no `$w` antes, ela aparece como indisponível. O `$resetar` também limpa a vitrine.

As fotos vão anexadas na mensagem (o bot precisa da permissão *Anexar Arquivos*; sem ela, usa os links). Se o link salvo de uma foto morreu, o bot busca o atual no AniList e atualiza o banco.

Os ajustes ficam no topo do `loja.py` (`ITENS_VITRINE`, `DURACAO_VITRINE`, `LIMITE_COMPRAS`, `PRECO_MINIMO`, `CHANCES` e `MULTIPLICADORES`).

## Regras do jogo
- Moeda: **ouro de leprechaun**. O emoji padrão vem da variável `EMOJI_OURO` do `.env` (se não existir, usa 🪙) e cada servidor pode trocar o seu com `$emoji`. A imagem do emoji está em `assets/ouro_leprechaun.png`: suba no servidor (Configurações → Emojis) com o nome `ouro` e use `$emoji <:ouro:ID>`.
- Os valores das waifus vão de 10 a 1000 de ouro (não arredondados, veja acima) (a coluna do banco continua se chamando `esmeraldas`, só o que aparece no Discord mudou).
- Limite de **10 rolls por hora** por jogador: a contagem começa no primeiro roll e reseta 1 hora depois (ou na hora, com `$rolls` e uma recarga).
- Limite de **1 claim por hora** por jogador.
- O botão Claim some depois de 60 segundos.
- **Proteção de claim:** nos primeiros 10 s só quem deu o roll pode pegar (constante `PROTECAO_CLAIM` no `waifus.py`; 0 desliga).
- A wishlist não muda a chance do sorteio, só avisa. O `$resetar` não apaga wishlists.

## Arquivos da pasta
- `banco.py`: banco de dados PostgreSQL/Neon (não tem comandos).
- `waifus.py`: `$w` (sorteio, raridades e botão Claim).
- `harem.py`: `$harem` (coleção paginada e perfil) e `$ver`.
- `catalogo.py`: `$buscar` e `$serie`.
- `paginas.py`: botões ◀ ▶ reutilizáveis.
- `util.py`: funções de apoio (busca, cor, emoji).
- `economia.py`: `$saldo`, `$daily`, `$vender` e `$emoji`.
- `trocas.py`: `$dar` e `$trocar` (com botões de confirmação).
- `ranking.py`: `$top`.
- `loja.py`: `$loja` e `$comprar`.
- `fotos.py`: baixa as fotos da loja.
- `tempo.py`: `$tu` e `$rolls`.
- `apostas.py`: `$corrida` e `$roleta`. Cada um pode apostar até **100 de ouro por hora**, somando os dois jogos (`LIMITE_APOSTAS` no `banco.py`).
- `desafio.py`: `$desafio`.
- `anime.py`: `$anime`.
- `duelo.py`, `boss.py`, `conquistas.py`: `$duelo`, `$boss` e `$conquistas`.
- `wishlist.py`: `$wish`, `$unwish` e `$wishlist`.
- `reset.py`: `$resetar`.

## Medalhas
São **6 medalhas** com **5 níveis** cada, compradas com ouro (`$upar`). Os bônus de todas **somam**. Só dá pra comprar a próxima quando a anterior estiver no **nível 5**. As imagens vêm em `assets/medalhas/` e já são usadas por padrão (não precisa configurar nada no servidor).

| # | Medalha | Efeitos (nível 1 → 5) |
|---|---|---|
| 1 | 🥉 Trevo de Bronze | +3% → +15% de chance de Rara, Épica e Lendária • +1 roll por hora no nível 3, +2 no nível 5 |
| 2 | 🥈 Trevo de Prata | Claim 10 → 50 min mais rápido (de 2 h até 1 h 10) • +3 → +15 pontos de % nos prêmios do daily de 125 a 400 |
| 3 | 🥇 Ouro do Leprechaun | 2% → 10% de chance do roll vir da wishlist • +2 → +10 vagas na wishlist |
| 4 | 💚 Tesouro Esmeralda | 1 → 3 claims extras a cada 24 h (ignoram o cooldown) • +0,5 → +3 pontos de % nos prêmios do daily de 500 a 2000 |
| 5 | 🔮 Fortuna Celestial | `$renovar` reinicia rolls e claim (espera de 24 h → 8 h) • +4% → +20% de chance de Lendária |
| 6 | 😇 Bênção Divina | `$garantir`: 1 → 3 rolls garantidos a cada 24 h (wishlist ou obra) • +10% → +50% de ouro em todo daily |

Custos (ouro) por nível: Bronze 1000/1100/1200/1300/1400 • Prata 1500/1600/1700/1800/1900 • Ouro 2000/2150/2300/2450/2600 • Esmeralda 2700/2850/3000/3150/3300 • Celestial 3400/3600/3800/4000/4200 • Divina 4400/4550/4700/4850/5000.

**Daily (sem medalhas):** 100 (≈57%) • 125 (12%) • 150 (9%) • 175 (6%) • 200 (5%) • 250 (3,5%) • 300 (2,5%) • 400 (1,8%) • 500 (1,2%) • 600 (0,8%) • 750 (0,6%) • 1000 (0,3%) • 1500 (0,15%) • 2000 (0,05%). A Prata aumenta as faixas de 125 a 400 e a Esmeralda as de 500 a 2000; a Bênção Divina soma % em cima do que cair.

Tudo isso (custos, efeitos, chances base do daily) fica na lista `MEDALHAS` e nas constantes do topo de `medalhas.py`. O cooldown do claim nunca fica abaixo de 30 min (`MIN_COOLDOWN_CLAIM` em `waifus.py`). A raridade das medalhas só muda os pesos do sorteio de quem a tem: sem medalha, o sorteio continua uniforme.
