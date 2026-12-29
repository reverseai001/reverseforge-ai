# Continuidade entre sessões e contas

Leia primeiro a [visão](VISION.md). Esta página diz onde o trabalho parou. Atualize e envie ao GitHub em cada etapa importante; uma sessão pode acabar sem aviso.

## Agora (29/12/2026)
- **Versão pronta:** 4.5.0, testada aqui e no GitHub. **Em desenvolvimento:** 4.6.0. O número da versão só muda quando ela terminar.
- **Branch mais nova:** `claude/v460-integrations`, criada a partir de `claude/v450-tools-and-research`. Tudo enviado.
- **Pedidos do dono em andamento:** issues #63 a #69. Cada uma tem comentários com o que foi feito e como foi testado.
- **Último instalador com validação completa:** 4.5.0, [execução 52430424169](https://github.com/reverseai001/reverseforge-ai/actions/runs/52430424169), commit `47cce6f80c43d6cec4ad2cc1e008fcf5206f974b`, artefato `studio-installer-windows`, até 05/01/2027. SHA-256 `b2c2b5852835e1a319251a0287563f383492f98a6f5ec0c1ffdcfa5ef1521071`.
- **`main` está em 3.1.2** (`9bbde5e`). Não comece trabalho novo a partir dela enquanto os PRs abaixo estiverem abertos.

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
| #62 | 4.5.0 | #61 | passou, 52430424169 |

**Conferido em 29/12/2026:** cada branch contém a anterior, nenhum PR tem conflito nem comentário. Uma simulação local da integração, nesta ordem, terminou com arquivos idênticos aos da branch do #61.

**Como integrar** (decisão do dono, depois do bloco A de [TESTES_REAIS.md](TESTES_REAIS.md)):
1. Na ordem da tabela, sempre com **Create a merge commit**. Com *Squash* ou *Rebase*, os PRs seguintes passam a ter conflitos.
2. A partir do #55, mude a base do PR para `main` antes de integrar. Sem isso, ele entra na branch do PR anterior, e não na `main`.
3. Não apague nenhuma branch antes do fim. Depois do #61, rode **ReverseForge checks** na `main`.

**Fora da sequência:** #40 já está inteiro na `main` e pode ser fechado. #35 tem só dois documentos de desenho que não estão em lugar nenhum da `main` (`docs/STUDIO_DESIGN.md`, `docs/studio-preview.html`); não tem conflito, e o dono decide se quer guardá-los.

## Testes da 4.5.0
Só o que rodou de verdade.

| Teste | Resultado |
| --- | --- |
| Motor, Linux, Python 3.13 | 993 testes, OK, 13 ignorados nessa rodada (Windows ou ferramentas ausentes). Os 4 de compilação passaram à parte, com o SDK do .NET 8.0.428 |
| Janela em um navegador, com o motor real; agentes, sites e lojas de jogos simulados | 54 testes, `UI_OK` |
| Visual | 14 páginas, `VISUAL_OK`, sem trocar nenhuma imagem de referência |
| ILSpy, JADX, compilador de C#, 7-Zip e bsdtar reais | passou, no Linux |
| Pesquisa nos serviços reais | passou; o Stack Overflow pediu uma pausa, e isso foi mostrado |
| Linux e Windows do GitHub, com o instalador | 10 de 10 trabalhos passaram, [execução 52430424169](https://github.com/reverseai001/reverseforge-ai/actions/runs/52430424169). A rodada anterior, 52428868262, falhou no Windows; causa e correção em [STATUS.md](STATUS.md) |
| Studio instalado no computador do dono; agentes, limites, lojas de jogos e mods em um jogo real | **não testado** |

A 4.4.0 passou inteira na [execução 52416435588](https://github.com/reverseai001/reverseforge-ai/actions/runs/52416435588). Falhas antigas, com causa e correção, estão em [STATUS.md](STATUS.md).

## Esperando o dono
1. Testar a versão instalada, na ordem de [TESTES_REAIS.md](TESTES_REAIS.md), e devolver a tabela do fim da página.
2. Dizer se aprova o visual da página **Diagnóstico** e do painel de desenvolvimento. Eles ainda não têm imagem de referência.
3. Integrar os PRs.

## Para retomar
1. Parta do topo de `claude/v460-integrations`.
2. Leia os resultados do dono antes de começar. Uma falha dele vem antes de função nova.
3. **4.6:** Integrações e APIs na janela, Google Drive na janela, downloads e biblioteca de mods, instalação controlada com backup e restauração, correção e atualização guiadas (`mod-repair`), agentes que compilam o que escrevem (`team-build`).
4. **4.7 e 4.8:** registro de ferramentas; modernização; Antigravity. **5.0:** o fluxo central inteiro.

O dono pediu a 4.3 e a 4.4 antes do que estava planejado; por isso as antigas 4.3 a 4.6 são hoje 4.5 a 4.8.

Os [requisitos permanentes](VISION.md) do dono valem para todas. Detalhes e dependências em [ROADMAP.md](ROADMAP.md).

## Onde está o código novo
- 4.6.0: `integrations`, `drive`, `modlibrary.py`, `modinstall.py`, `agentsetup.py`; `proof.py` e `proof_run.py` (testes dos agentes), `activity.py` (o que trabalha e o que espera), `startup.py` (início do worker), `modrepair.py` e `dotnet_links.py` (diagnóstico de mods), `modinventory.py` (gerenciadores de mods), `packdraft.py` (sugestões do pacote), `usagelog.py` (consumo sem texto), `tests/test_v460.py` a `test_v469.py`.
- 4.5.0: `reverseforge/outline.py` (mapa de programas), `research.py` (pesquisa e cache), `choice.py` (ferramentas e motivos), `modbuild.py` (compilação), `archives.py` (7z e RAR), `studio/ui/research.js`, `tests/test_v450.py`, `tests/webfake.py`. A execução do plano é `workshop.carry`.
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
