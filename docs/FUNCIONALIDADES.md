# O que existe e o que falta

Situação em 28/12/2026, na versão 3.9.0. Conferido no código e nos testes, em relação à [visão](VISION.md). Atualize esta página quando um estado mudar.

| Estado | Significado |
| --- | --- |
| **Validada** | Funciona e foi testada de verdade no Windows do dono ou contra o serviço real |
| **Aguarda validação** | Está pronta e passa nos testes automáticos, com simulações onde indicado; falta o uso real |
| **Parcial** | Uma parte funciona |
| **Só por comando** | O motor faz, a janela não |
| **Ausente** | Não existe |
| **Bloqueada** | Depende de algo fora do código |

O dono testou o **motor 3.1.2 com o Studio 3.0.0**. O que veio depois ainda não rodou instalado no computador dele, mesmo quando corrige um problema achado lá.

## Interface e projetos
| Função | Estado | Observação |
| --- | --- | --- |
| Criar projeto, importar imagens, worker local, fila, persistência | Validada | Teste do dono na 3.1.2 |
| Comparador de texturas | Validada | Correção do divisor com zoom e pan (3.4.1) aguarda validação |
| Excluir arquivos e texturas importadas | Aguarda validação | 3.5.0 |
| Escolher CPU, GPU ou automático, e ver o que foi usado de verdade | Aguarda validação | 3.5.0; GPU simulada nos testes |
| Abrir pastas e exportar resultados | Aguarda validação | 3.5.0; o Explorer não foi testado |
| Builds & releases como página completa | Aguarda validação | 3.7.0 |
| Excluir conversas; renomear qualquer conta | Aguarda validação | 3.8.0 |
| Arrastar arquivos e importar pastas inteiras | Ausente | `studio-intake` |

## Agentes de IA
| Função | Estado | Observação |
| --- | --- | --- |
| Claude Code e Codex pela assinatura, chat no Studio | Validada | Teste do dono: respostas reais dos dois |
| Agentes consultam arquivos, tarefas, logs, resultados e workers | Aguarda validação | 3.6.0; corrige o que o dono encontrou |
| Equipe de IA: planejar, executar, revisar, testar | Aguarda validação | 3.3.0; só com agentes simulados |
| Notas compartilhadas do projeto | Aguarda validação | 3.3.0 |
| Agentes pesquisam mods sozinhos (MCP) | Ausente | `mod-search-agents`; a pesquisa do motor já serve de base |
| Recomendação A a E com evidências, sem pesquisas repetidas | Ausente | `mod-research-report` |
| Antigravity CLI | Ausente | `agent-antigravity`; avaliar documentação oficial |

## Mods & jogos
| Função | Estado | Observação |
| --- | --- | --- |
| Pesquisa com filtros em Nexus, Thunderstore, Modrinth, GameBanana e GitHub | Aguarda validação | 3.9.0; testada contra os cinco sites reais, falta a janela instalada |
| Lista, cartões, miniaturas, páginas, pesquisas salvas, histórico | Aguarda validação | 3.9.0 |
| Pesquisa completa, parcial, filtro local e externa separadas | Aguarda validação | 3.9.0 |
| CurseForge, mod.io e Steam Workshop na pesquisa | Ausente | Pedem chave: `mod-search-sources`, depois da página de integrações |
| ModDB | Bloqueada | Sem API pública; só link no navegador |
| Versões publicadas e o que declaram | Aguarda validação | Menos Nexus e GameBanana na janela |
| Criar mod, revisar permissão, dependências, conflitos, ensaio | Só por comando | `mod-scaffold`, `mod-review`, `mod-stack-plan`, `mod-stack-rehearse` |
| Empacotar | Aguarda validação | 3.7.0, em Builds & releases |
| Reconhecer a engine de uma pasta | Só por comando | `engine-profile`: Godot, Unity e outras, por nomes de arquivos |
| Detectar jogos instalados, versão e edição | Ausente | `game-detection` |
| Compatibilidade em quatro estados | Ausente | `mod-compatibility` |
| Biblioteca por projeto, downloads, backup | Ausente | `mod-library`, `mod-downloads` |
| Importar mod e áreas selecionáveis na oficina | Ausente | `mod-workshop` |

## Engenharia reversa e ferramentas
| Função | Estado | Observação |
| --- | --- | --- |
| Inspeção estática | Validada | Workers locais do dono |
| Decompilar com Ghidra pelo Studio | Aguarda validação | Ghidra real testado no GitHub, não pelo dono |
| Levar a decompilação ao índice | Só por comando | `knowledge-import`; tarefa `studio-knowledge-import` |
| Buscar funções no índice | Aguarda validação | |
| JADX, ILSpy, javap, Android | Parcial | Adaptadores por comando; na janela só a identidade do APK |
| angr, símbolos PDB e DWARF, comparação de comportamento | Só por comando | |
| Tarefas, tamanhos e instalação só do que falta | Aguarda validação | 3.4.0 |
| Registro com capacidade, licença, permissões e teste | Parcial | `tools-needs` e `capabilities` cobrem parte; `tool-registry` |
| BepInEx, SKSE, UE4SS, Fabric, Forge | Só por comando | Leitura e modelos; não rodam em um jogo |
| x64dbg, Rizin/Cutter, AssetRipper, UABEA, FModel, UnrealPak, Blender, MelonLoader | Ausente | Uma por vez, depois do registro |

## Gráficos e modernização
| Função | Estado | Observação |
| --- | --- | --- |
| Ampliação Lanczos pelo Studio | Validada | 512 para 1024, teste do dono |
| Real-ESRGAN na RTX 5070 | Parcial | O teste isolado passou (PR #52). **O fluxo completo pelo Studio atual não foi testado** |
| DDS, mipmaps, BC7, mapas básicos | Só por comando | |
| Monitor de CPU, GPU e memória | Validada | |
| Relatório do PresentMon | Aguarda validação | Falta uma captura real |
| Comparar desempenho antes e depois | Só por comando | `frame-compare` |
| RenderDoc | Ausente | `capture-import` |
| FSR, XeSS, shaders, iluminação, PBR em jogos | Ausente | Depende da engine e de um projeto autorizado |
| DLSS | Bloqueada | Precisa do SDK, de um projeto autorizado e de GPU compatível |

## Nuvem, Drive e integrações
| Função | Estado | Observação |
| --- | --- | --- |
| Conectar ao Drive e consultar espaço | Validada | Por comando, na conta do dono |
| Enviar, baixar, retomar e verificar arquivos | Só por comando | Só testado com um Drive simulado |
| Drive completo na janela | Ausente | `studio-drive-setup` |
| Chave do Nexus no cofre do Windows | Validada | `credential-check nexus` aceita; por comando |
| Página Integrações e APIs | Ausente | `studio-integrations` |
| Workers temporários no Google Cloud | Bloqueada | Pronto com simulação; precisa da aprovação da lista (`gcp-pilot`) |
