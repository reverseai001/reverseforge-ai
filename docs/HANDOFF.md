# Continuidade entre sessões e contas

Leia primeiro a [visão](VISION.md). Esta página diz onde o trabalho parou. Atualize e envie ao GitHub em cada etapa importante; uma sessão pode acabar sem aviso.

## Agora (29/12/2026)
- **Versão:** 4.4.0, com a validação automática encerrada. Falta o teste do dono no computador dele.
- **Commit exato da 4.4.0:** `1d2145ec87af4f548978ae195a477d22e93e5588`. Os commits depois dele mudam só documentos.
- **Instalador:** [execução 52416435588](https://github.com/reverseai001/reverseforge-ai/actions/runs/52416435588), artefato `studio-installer-windows`, até 05/01/2027. SHA-256 `c4800296a14114eab7ffef5d3598d67eb3b41ab316a709678250050cc7830f78`.
- **Branch mais nova:** `claude/wonderful-galileo-402xrb`, tudo enviado. Ela contém `claude/v390-mod-search` (`21fbefa`), que não precisa mais ser usada.
- **`main` está em 3.1.2** (`9bbde5e`). Não comece trabalho novo a partir dela enquanto os PRs abaixo estiverem abertos.
- **Em andamento:** nada. A 4.5.0 não foi começada.

## PRs abertos, na ordem de integração
| PR | Conteúdo | Base hoje | Teste no GitHub |
| --- | --- | --- | --- |
| #51, #52 | Documentos; teste da RTX 5070 | `main` | só documentos |
| #53 | 3.2.0, workers na nuvem | `main` | passou, 52367193763 |
| #54 | 3.3.0, equipe de IA | `main` | passou em `cb532de`; o último commit (correção em 3 arquivos) foi testado dentro do #57 |
| #55 | 3.4.0, ferramentas e ambientes | #54 | não teve execução própria; testado dentro do #57 |
| #56 | 3.4.1, divisor do comparador | #55 | passou em `c7b2402`; a mesma correção do #54 foi testada dentro do #57 |
| #57 | 3.5.0, arquivos e dispositivo | #56 | passou, 52379449759 |
| #58 | 3.6.0, dados do projeto para agentes | #57 | passou, 52379882232 |
| #59 | 3.7.0, Builds & releases | #58 | passou, 52384420042 |
| #60 | 3.8.0, conversas e contas | #59 | passou, 52384417082 |
| #61 | 3.9.0 a 4.4.0 | #60 | passou, 52416435588 |

**Conferido em 29/12/2026:** cada branch contém a anterior, nenhum PR tem conflito nem comentário. Uma simulação local da integração, nesta ordem, terminou com arquivos idênticos aos da branch do #61.

**Como integrar** (decisão do dono, depois do bloco A de [TESTES_REAIS.md](TESTES_REAIS.md)):
1. Na ordem da tabela, sempre com **Create a merge commit**. Com *Squash* ou *Rebase*, os PRs seguintes passam a ter conflitos.
2. A partir do #55, mude a base do PR para `main` antes de integrar. Sem isso, ele entra na branch do PR anterior, e não na `main`.
3. Não apague nenhuma branch antes do fim. Depois do #61, rode **ReverseForge checks** na `main`.

**Fora da sequência:** #40 já está inteiro na `main` e pode ser fechado. #35 tem só dois documentos de desenho que não estão em lugar nenhum da `main` (`docs/STUDIO_DESIGN.md`, `docs/studio-preview.html`); não tem conflito, e o dono decide se quer guardá-los.

## Testes da 4.4.0
Só o que rodou de verdade.

| Teste | Resultado |
| --- | --- |
| Linux e Windows do GitHub, com o instalador | [execução 52416435588](https://github.com/reverseai001/reverseforge-ai/actions/runs/52416435588), commit `1d2145e`: 10 de 10 jobs passaram; motor com 942 testes nos dois sistemas; no Windows, o instalador foi criado, instalado e aberto (`WINDOW_OK`, `RESCUE_OK`, `VISUAL_OK`) |
| Motor, Linux, Python 3.13 | 942 testes, OK, 9 ignorados (dependem do Windows ou de ferramentas ausentes) |
| Janela em um navegador, com o motor real; agentes, sites e lojas de jogos simulados | 49 testes, `UI_OK` |
| Visual | 14 páginas, `VISUAL_OK`, sem trocar nenhuma imagem de referência |
| Tamanho do contexto, com o Claude Code e o Codex reais e um servidor local | ver [TOKENS.md](TOKENS.md); não mede qualidade |
| Versões anteriores com instalador | 4.2.0 [52405626637](https://github.com/reverseai001/reverseforge-ai/actions/runs/52405626637), 4.1.0 [52402297719](https://github.com/reverseai001/reverseforge-ai/actions/runs/52402297719), 3.9.0 [52395758342](https://github.com/reverseai001/reverseforge-ai/actions/runs/52395758342): tudo passou |
| Studio instalado no computador do dono; agentes, limites e lojas de jogos reais | **não testado** |

A 4.3.0 sozinha nunca teve uma execução toda verde; ela passou dentro da 4.4.0. As falhas achadas no caminho e a falha intermitente, com causa e correção, estão no fim de [STATUS.md](STATUS.md).

## Esperando o dono
1. Testar a versão instalada, na ordem de [TESTES_REAIS.md](TESTES_REAIS.md), e devolver a tabela do fim da página.
2. Dizer se aprova o visual da página **Diagnóstico** e do painel de desenvolvimento. Eles ainda não têm imagem de referência.
3. Integrar os PRs.

## Para retomar na 4.5.0
1. Parta do topo de `claude/wonderful-galileo-402xrb`, ou da `main` se o #61 já estiver integrado.
2. Leia os resultados do dono antes de começar. Uma falha dele vem antes de função nova.
3. **4.5:** tarefas `tool-choice` (a escolha das ferramentas e o motivo), `direct-development`, `research-wide`, `mod-search-mcp`, `mod-workshop-more` e `studio-knowledge-import`.
4. **4.6:** instalação controlada com backup, correção e atualização guiadas; Integrações e APIs, Google Drive na janela, downloads e biblioteca.
5. **4.7 e 4.8:** registro de ferramentas; modernização; Antigravity. **5.0:** o fluxo central inteiro.

O dono pediu a 4.3 e a 4.4 antes do que estava planejado; por isso as antigas 4.3 a 4.6 são hoje 4.5 a 4.8.

Os [requisitos permanentes](VISION.md) do dono valem para todas. Detalhes e dependências em [ROADMAP.md](ROADMAP.md).

## Onde está o código novo
- Oficina: `reverseforge/workshop.py`, `survey.py`, `modcheck.py`, `studio/ui/workshop.js`, `tests/test_v400.py`.
- Jogos: `reverseforge/gamefind.py`, `games.py`, `compat.py`, `studio/ui/games.js`, `tests/test_v420.py`, `tests/gamesfake.py`.
- Diagnóstico: `reverseforge/diagnostics.py`, `studio/ui/diagnostics.js`, `studio/src-tauri/src/rescue.rs`, `tests/test_v430.py`. Uma parte nova do programa registra com `diagnostics.operation` ou `diagnostics.log`.
- Desenvolvimento persistente: `reverseforge/teams.py`, `checkpoints.py`, `quota.py`, `studio/ui/develop.js`, `tests/test_v440.py`. O estado de uma tarefa só muda com a trava dela, e uma mudança arriscada chama `_mark` antes.
- Tokens: `reverseforge/budget.py`, partes de `agents.py`, `chats.py` e `mcp_server.py`, `scripts/measure-context.py`, [TOKENS.md](TOKENS.md), `tests/test_v410.py`.

## Como verificar rápido
```bash
python -m unittest discover -s tests            # cerca de 4 minutos
ls tests/test_*.py | sed 's#/#.#;s#.py$##' | xargs -n1 -P4 python -m unittest   # o mesmo em partes, cerca de 2 minutos
node studio/tests/ui.test.js                    # com Playwright, cerca de 2 minutos; ONLY="texto" roda parte
node studio/tests/visual.test.js
python scripts/verify-nexus-live.py --allow-network --others     # sites reais, 20 segundos
```
Os testes completos no Linux e no Windows, com o instalador, são a ação manual **ReverseForge checks** do GitHub.
