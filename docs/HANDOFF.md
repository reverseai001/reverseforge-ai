# Continuidade entre sessões e contas

Leia primeiro a [visão](VISION.md). Esta página diz onde o trabalho parou. Atualize e envie ao GitHub em cada etapa importante; uma sessão pode acabar sem aviso.

## Agora (28/12/2026)
- **Versão:** 3.9.0, pronta para revisão.
- **Branch mais nova:** `claude/wonderful-galileo-402xrb`. Ela contém `claude/v390-mod-search` (`21fbefa`), que não precisa mais ser usada.
- **`main` está em 3.1.2.** Não comece trabalho novo a partir dela enquanto os PRs abaixo estiverem abertos.

## PRs abertos, na ordem de integração
| PR | Conteúdo | Base |
| --- | --- | --- |
| #51, #52 | Documentos; teste da RTX 5070 | `main` |
| #53 | 3.2.0, workers na nuvem | `main` |
| #54 | 3.3.0, equipe de IA | `main` |
| #55 | 3.4.0, ferramentas e ambientes | #54 |
| #56 | 3.4.1, divisor do comparador | #55 |
| #57 | 3.5.0, arquivos e dispositivo | #56 |
| #58 | 3.6.0, dados do projeto para agentes | #57 |
| #59 | 3.7.0, Builds & releases | #58 |
| #60 | 3.8.0, conversas e contas | #59 |
| #61 | 3.9.0, pesquisa de mods, visão e este documento | #60 |

A branch da 3.9.0 contém todos os commits dos outros. Em 28/12/2026, nenhum tinha conflito nem comentário aberto. A integração na `main` depende do dono.

## Testes da 3.9.0
Preencher só com o que rodou de verdade.

| Teste | Resultado |
| --- | --- |
| Motor, Linux, Python 3.13 | 848 testes, OK, 9 ignorados (dependem do Windows ou de ferramentas ausentes) |
| Janela em um navegador, com o motor real; agentes simulados | 41 testes, `UI_OK` |
| Visual | 13 de 14 páginas dentro do limite; `mods` com 11,7%, à espera do dono |
| Sites reais, sem chave | Nexus, Thunderstore, Modrinth, GameBanana e GitHub: tudo passou; Nexus 322 de 322 mods de HUD, sem repetir |
| Linux e Windows no GitHub, com o instalador | [execução 52393926736](https://github.com/reverseai001/reverseforge-ai/actions/runs/52393926736), commit `8f70786`: 8 de 10 tarefas passaram. As duas `studio` falham só na imagem `mods`. O instalador foi gerado, instalado e aberto no Windows (`WINDOW_OK`) |
| Studio instalado no computador do dono | **não testado** |

Depois desse commit só mudaram documentos. **Instalador 3.9.0:** `studio-installer-windows` na mesma execução, até 04/01/2027, SHA-256 `b06a2dff8f2b34a6baddd2a567c1bed7c79c308882603d24b18c0aab43037304`.

## Esperando o dono
1. **Aprovar o visual novo de Mods & jogos.** A imagem de referência não foi trocada. Depois do sim: `node studio/tests/visual.test.js --accept mods`, e citar a imagem no PR.
2. Integrar os PRs na `main`.
3. Testar a versão instalada: [TESTES_REAIS.md](TESTES_REAIS.md), com a etapa 5c para a pesquisa.

## Próximo trabalho
1. **4.0:** `mod-search-agents` e `mod-research-report`. Os agentes pesquisam mods pelo MCP antes de criar algo, e a recomendação A a E fica no projeto. Usa `modsearch.py`, que já existe, e não precisa de nenhuma conta nova. Pontos de partida: `mcp_server.py` (permissões em `Grants`), `notes.py`, `chats.py`.
2. **4.1:** página de Integrações e APIs, Google Drive na janela, sites que pedem chave, assistente do Claude Code e do Codex.
3. **4.2:** oficina de mods: criar, importar, analisar, áreas, ferramentas na janela.
4. **4.3:** jogos instalados, compatibilidade em quatro estados, downloads, biblioteca.
5. **4.4:** índice de decompilação na janela, registro de ferramentas e as primeiras integrações.
6. **4.5 e 4.6:** modernização; Antigravity.
7. **5.0:** o fluxo central inteiro.

Detalhes e dependências em [ROADMAP.md](ROADMAP.md).

## Como verificar rápido
```bash
python -m unittest discover -s tests            # cerca de 4 minutos
node studio/tests/ui.test.js                    # com Playwright, cerca de 2 minutos; ONLY="texto" roda parte
node studio/tests/visual.test.js
python scripts/verify-nexus-live.py --allow-network --others     # sites reais, 20 segundos
```
Os testes completos no Linux e no Windows, com o instalador, são a ação manual **ReverseForge checks** do GitHub.
