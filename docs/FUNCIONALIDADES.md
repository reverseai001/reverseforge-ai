# O que existe e o que falta

Situação em 28/12/2026, na versão 4.4.0. Conferido no código e nos testes, em relação à [visão](VISION.md). Atualize esta página quando um estado mudar.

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
| Agente escolhe as pesquisas, e o motor consulta os sites | Aguarda validação | 4.0.0, dentro da oficina; testado com agente simulado |
| Agentes pesquisam mods em qualquer conversa (MCP) | Ausente | `mod-search-mcp` |
| Recomendação com motivos, fontes, licença e permissão, guardada no projeto | Aguarda validação | 4.0.0; as notas aceitas são compartilhadas entre agentes. Evitar pesquisas repetidas entre agentes ainda falta |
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
| Central com oito seções | Aguarda validação | 4.0.0; visual aprovado pelo dono |
| Fluxo da oficina: arquivos, objetivo, análise, pesquisa, recomendação, plano aprovado, tarefa real, resultado | Aguarda validação | 4.0.0; as tarefas reais são inspeção, Ghidra, texturas, modelo de mod, consulta de versões e equipe de IA |
| Criar mod por modelo, registrar permissão, comparar mods, ensaiar em cópia | Aguarda validação | 4.0.0; compara arquivos, não roda o jogo |
| Empacotar | Aguarda validação | 3.7.0, em Builds & releases |
| Reconhecer engine, loaders, bibliotecas gráficas e anti-cheat de uma pasta | Aguarda validação | 4.0.0; por nomes e cabeçalhos, só leitura |
| Compatibilidade em quatro estados | Aguarda validação | 4.2.0; declarada, inferida, desconhecida ou comprovada pelo seu teste, que deixa de valer quando o jogo muda |
| Biblioteca: trabalhos e mods de todos os projetos | Parcial | 4.0.0 lista os trabalhos; downloads, instalação e backup faltam (`mod-library`, `mod-downloads`, `mod-install`) |
| Importar mod e áreas selecionáveis | Aguarda validação | 4.0.0; ZIP, arquivos e pastas; 7z e rar faltam (`mod-workshop-more`) |

## Requisitos permanentes
Pedidos do dono em 28/12/2026; o texto completo está na [visão](VISION.md). Só o que funciona na janela conta.

| Requisito | Estado | Observação |
| --- | --- | --- |
| Escolher a pasta de um jogo e ver engine, tecnologias e arquivos | Aguarda validação | 4.0.0 |
| Escolher só o executável e achar o resto | Aguarda validação | 4.2.0 |
| Achar jogos da Steam, Epic, GOG, Xbox e instalações manuais | Aguarda validação | 4.2.0; testado com registros simulados das lojas, falta o computador do dono. Um jogo fora das lojas é vinculado pela pasta ou pelo executável, não achado sozinho |
| Vincular a instalação sem copiar tudo | Aguarda validação | 4.2.0; só os arquivos pedidos são copiados |
| Índice local incremental com hashes | Aguarda validação | 4.2.0; SHA-256 de programas e textos. Pacotes grandes de recursos entram com tamanho e data, sem hash |
| Agentes descobrem e pedem os arquivos de que precisam | Aguarda validação | 4.2.0; testado com agentes simulados e o servidor MCP real |
| Escolha automática das ferramentas | Parcial | O plano da oficina sugere inspeção, Ghidra e texturas conforme os arquivos, e o motor escolhe os arquivos do jogo; `tool-choice` |
| Versão instalada, com fonte e confiança | Aguarda validação | 4.2.0; correção à mão, nova detecção e versão desconhecida. A mais recente só aparece quando a loja a anotou; SteamDB abre no navegador, porque não permite leitura automática |
| Pesquisa manual | Aguarda validação | 3.9.0 |
| Pesquisa delegada aos agentes | Parcial | 4.0.0 só para mods; `research-wide` para ferramentas, bibliotecas e documentação |
| Desenvolvimento direto, sem pesquisa | Parcial | A consulta aos sites pode ficar de fora, mas ainda não é uma escolha própria; `direct-development` |
| Fluxo do pedido ao resultado | Parcial | Até a tarefa e o pacote; faltam correção guiada, instalação, backup e restauração |
| Saber de onde vêm os tokens | Aguarda validação | 4.1.0; medido com os programas reais e um servidor local, ver [TOKENS.md](TOKENS.md) |
| Perfis econômico, equilibrado e aprofundado | Aguarda validação | 4.1.0 |
| Ferramentas ligadas só quando servem, respostas curtas com próxima página | Aguarda validação | 4.1.0 |
| Limite de tokens por resposta e avisos | Aguarda validação | 4.1.0; para depois da chamada que passou do limite |
| Consumo por mensagem, conversa, agente, tarefa e projeto | Aguarda validação | 4.1.0; só o que cada programa informa |
| Resumo e compactação | Parcial | Conversa nova com um extrato da anterior; não há resumo por modelo |
| Cache de pesquisas e análises entre agentes | Parcial | Índice, inspeções e resultados são reutilizados; pesquisas de mods e pastas ainda não |
| Log central, estruturado, com níveis e correlação | Aguarda validação | 4.3.0; janela, motor, workers, agentes, MCP, internet, Google Drive, nuvem e hardware. O log de um worker em outro computador fica naquele computador; aqui aparece só o resultado da tarefa |
| Página Diagnóstico com filtro e pesquisa | Aguarda validação | 4.3.0; texto, parte, projeto, período, gravidade e operação; limite de espaço e modo detalhado por 30 minutos |
| Detecção de encerramento inesperado e relatório | Aguarda validação | 4.3.0; motor, worker, instalação e nuvem. O fim inesperado da própria janela fica no log dela, mas não gera relatório |
| Pacote ZIP com SUMMARY.md, sem segredos, com prévia | Aguarda validação | 4.3.0; a ocultação usa regras e pode falhar, por isso cada parte é mostrada antes |
| Exportar com o motor parado | Aguarda validação | 4.3.0; botão no aviso de motor parado e `"ReverseForge Studio" --diagnostics PASTA`, sem Python nem janela |
| Desenvolvimento persistente, com etapas, subtarefas e dependências | Aguarda validação | 4.4.0; o plano vira etapas, cada uma com revisão própria. Um agente trabalha por vez, mesmo quando duas etapas não dependem uma da outra |
| Checkpoints, diferenças e restauração | Aguarda validação | 4.4.0; depois de cada resposta, antes de cada mudança arriscada e quando você quiser. Arquivo acima de 512 MB fica fora, e isso é dito |
| Iniciar, pausar, continuar, parar, repetir, pular, restaurar, encerrar | Aguarda validação | 4.4.0 |
| Transferir uma etapa ou o trabalho para outro agente | Aguarda validação | 4.4.0; testado entre Claude Code e Codex simulados, falta com as contas reais |
| Dois agentes nunca mudam os mesmos arquivos sem coordenação | Aguarda validação | 4.4.0; pastas separadas, trava por conversa, aviso quando duas tarefas fazem o mesmo arquivo e junção com nova revisão |
| Painel de desenvolvimento | Aguarda validação | 4.4.0; em **Equipe de IA**, **Abrir painel**. Os testes são os que os agentes contam; o Studio não os repete |
| Cotas por conta, com janelas, renovação, fonte e hora | Aguarda validação | 4.4.0; avisos e ponto de parada configuráveis, com checkpoint antes. Limite por modelo aparece só quando o programa informa. Não há retomada automática depois da renovação |
| Testes de recuperação | Aguarda validação | 4.4.0; motor morto de verdade, escrita interrompida, estado e checkpoint danificados, duas tarefas ao mesmo tempo. O desligamento do computador só foi simulado |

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
