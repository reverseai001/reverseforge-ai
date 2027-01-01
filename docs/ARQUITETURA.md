# Arquitetura do motor avançado e auditoria da Etapa A

Situação em 31/12/2026, branch `claude/advanced-engine-a`. Responde ao pedido do dono "Advanced Engine, Universal Modding & Cloud Agents". A visão está em [VISION.md](VISION.md), as ferramentas uma a uma em [INTEGRACOES.md](INTEGRACOES.md) e as medidas em [BENCHMARK.md](BENCHMARK.md).

## 1. O que muda, em uma frase
O motor continua um só. O que cresce em volta dele são **adaptadores por tecnologia**, cada um registrado com licença, versão, limites e prova, e todos entregam resultados ao mesmo índice que os agentes já consultam.

## 2. Camadas
| Camada | Responsabilidade | Onde está | O que falta |
| --- | --- | --- | --- |
| Agentes | Claude Code, Codex e outros, na nuvem ou no computador | Eles falam com o motor pelo MCP | Nada novo: funcionam sem a janela do Studio |
| MCP central | Poucas ferramentas, com permissão por projeto e respostas limitadas e em páginas | `mcp_server.py` | Regra: capacidade nova entra em uma ferramenta que já existe |
| Conhecimento | Índice por programa, notas, pesquisa e evidências | `knowledge.py`, `notes.py`, `research.py` | Conhecimento por tecnologia (seção 4) |
| Tarefas | Tipos conhecidos, fila, limites, checkpoints, retomada | `worker.py`, `jobs.py`, `shared.py` | Tipos novos, um por adaptador aprovado |
| Leitores | Quem lê este programa, com que profundidade, e quando chamar o próximo | `readers.py`, `crosscheck.py` | Mais leitores, só com medida (seção 3b) |
| Adaptadores | Ligam uma ferramenta de fora ou um leitor nosso a um tipo de tarefa | `ghidra.py`, `outline.py`, `quickmap.py`, `dds.py`, `upscale.py` | Os da matriz, um por vez |
| Registro | O que existe aqui e se funciona; o que se conhece e sob qual licença | `registry.py`, `toolbox.py`, `needs.py`; `integrations.py` | Crescer com cada piloto |
| Armazenamento | Projeto, hashes, transferência conferida, Google Drive opcional | `projects.py`, `stores.py`, `drive.py` | Tela do pacote de passagem (seção 5) |

**Regra de um adaptador:** entra arquivo registrado, com hash; roda em uma pasta da tarefa, com limite de tempo, memória e espaço; sai um resultado com hash, ferramenta, versão e o que ficou de fora. Nenhum adaptador aceita comando livre. Falha termina com um motivo legível, e um arquivo ruim não derruba os outros.

## 3. Registro de provedores
Não há um segundo registro. São duas listas com funções diferentes, e uma aponta para a outra:

- **`registry.py`**: o que o motor executa hoje, o que cada ferramenta pode tocar e a prova mais nova **neste computador**.
- **`docs/integrations.json`**, lida por `integrations.py`: tudo o que foi pesquisado, por tecnologia. Guarda id, função, versão, commit, fonte, licença, hash, sistemas, forma de ligação, formatos, dependências, limites, isolamento, recuperação, prova, risco e critério de aceite.

| Estado | O que exige |
| --- | --- |
| Só pesquisada | Página oficial e licença lidas, ou a falta delas dita |
| Instalada em piloto | Rodou de verdade em um teste nosso, com a prova escrita |
| Integrada | É uma linha do `registry.py`, usada por uma tarefa ou comando |
| Testada | Há teste ou medição que se repete |
| Validada em uso real | Rodou no computador do dono |

O código recusa um estado sem prova, uma ferramenta "em uso" que não está no registro e um programa sem licença marcado para execução ou reuso.

```
reverseforge integrations --technology unreal      # uma página de linhas curtas
reverseforge integrations --text ff16tools         # uma ferramenta, completa
```

**Forma de ligação, em ordem de preferência:** MCP externo, biblioteca, linha de comando, reaproveitar código com licença compatível, escrever o nosso. Programa GPL só roda como processo separado, sem código copiado e sem ir no nosso instalador. Isso é regra do projeto, não parecer jurídico.

## 3b. Vários leitores, um índice
Diretriz do dono, 31/12/2026: juntar qualidade, profundidade, precisão, velocidade e cobertura, sem trocar uma ferramenta por outra só porque é mais rápida. O motor não escolhe "a melhor ferramenta". Ele escolhe **quem responde a esta pergunta, sobre este programa, com esta profundidade**.

| Profundidade | Pergunta | Quem responde | Custo |
| --- | --- | --- | --- |
| 1. Mapa | Onde estão as funções, quem chama quem, que textos usam | Mapa rápido (`map`); `outline` para .NET, Java e cabeçalhos | Segundos |
| 2. Código | O que a função faz | **Ghidra** (`decompile`); ILSpy e JADX (`source`) | Minutos |
| 3. Comportamento | O código recuperado faz o mesmo? | `scripts/bench-engine.py`, etapa `swap`, em programas próprios | Só com caso de teste |

**Escolha** (`readers.py`): cada leitor diz para que formato e processador foi **medido**. `route` recebe o programa e o objetivo (mapear, entender, código, conferir) e devolve os leitores em ordem, com o motivo. Se o mapa não foi medido naquele processador, o programa vai direto ao Ghidra.

**Escalonamento automático** (tarefa `map` com `deepen: auto`): o mapa sai em segundos e, na mesma tarefa, o motor decide o que aprofundar.

| Situação | Decisão |
| --- | --- |
| Até 3.000 funções | Ghidra no programa inteiro: custa quase o mesmo e o código sai melhor |
| Mais de um quarto dos inícios é palpite, ou o mapa não terminou | Ghidra no programa inteiro |
| Programa grande com mapa firme | Ghidra só nas funções duvidosas e centrais, até 40, com os inícios vindos do mapa |
| O mapa não lê este processador | Ghidra no programa inteiro |

**Quando uma ferramenta falha:** se o Ghidra não terminar o programa inteiro, a mesma tarefa pede só as funções escolhidas; se isso também falhar, o mapa é o resultado, e `escalation.json` guarda cada falha com o motivo. Nada disso aparece como leitura completa. Se duas análises parecidas neste computador já falharam, ou pedem mais tempo do que resta, a tarefa começa direto pelas funções escolhidas e diz por quê. Um programa que só o Ghidra lê não tem substituto: a tarefa falha e diz isso.

A decisão e os motivos ficam em `escalation.json`. Depois, qualquer função pode ser pedida pelo endereço (`decompile` com `functions`).

**Quatro profundidades, em uma palavra:** `quick` (mapa), `targeted` (mapa e o Ghidra onde importa), `deep` (Ghidra) e `complete` (Ghidra em até 20.000 funções). `state` diz, por programa, até onde ele foi lido, quantas funções estão sem código e por que não está completo. Leitura cortada pelo tempo nunca conta como completa.

**O mapa ajuda o Ghidra:** antes da análise, os inícios firmes e as tabelas de saltos lidas pelo mapa entram no projeto do Ghidra (`RFOptions.java`). Isso ataca a causa da demora em programas grandes (BENCHMARK, seção 16) sem desligar nenhum analisador.

**Versão nova:** `versions.py` acha o que não mudou só pelos dois arquivos, e o Ghidra lê o resto ([MEMORIA.md](MEMORIA.md)).

**Validação cruzada** (`crosscheck.py`): toda leitura fica guardada, com ferramenta, versão e certeza. `show` de uma função avisa quando a outra ferramenta diz algo diferente, e `show differences` lista as divergências com os dois lados. Nada é corrigido em silêncio.

**Testemunhas independentes:** duas ferramentas só contam como duas se o motor por baixo for outro. O Ghidra e o mapa são independentes para inícios e chamadas. O Ghidra e o rz-ghidra **não** são: usam o mesmo descompilador.

**Cinco medidas, que nunca se misturam** (BENCHMARK, seção 15): velocidade, cobertura, precisão, decompilação e comportamento. O mapa e o Ghidra não competem em tempo: um não escreve código.

| Ferramenta | Papel | Situação |
| --- | --- | --- |
| Ghidra | Análise profunda e pseudo-C | Em uso, provedor principal |
| Mapa rápido | Triagem, inícios para o Ghidra e segunda testemunha | Em uso |
| BSim | Funções iguais entre versões | Em uso, dentro de `match.py` |
| Rizin | Segunda opinião em ARM de 32 bits | Opcional; vira tarefa com um caso real |
| rz-ghidra | Descompilar sem Java | Opcional; medido: usa bem menos memória e tempo, mas erra mais parâmetros e reproduz menos comportamentos (BENCHMARK, seção 15) |
| REA, GhidrAssistMCP, BinDiff | Comparação e perguntas que o índice não responde | Opcionais, preservados com seus critérios |

## 4. Conhecimento por tecnologia, não por jogo
Os jogos citados pelo dono são exemplos. O que se aprende em um só ajuda outro se for guardado pela tecnologia:

| Eixo | Exemplos | Já existe | Falta |
| --- | --- | --- | --- |
| Engine e versão | Unity Mono ou IL2CPP, Unreal 4 ou 5, REDengine, próprias | Detecção em `games.py`; Godot lido por dentro | Versão exata da Unreal; engines próprias |
| Programa | PE, ELF, x86, x64, ARM64 | Ghidra e mapa rápido | Mach-O e PowerPC só com um caso real |
| Pacotes e dados | PAK, UTOC, bundles, VBF, WHITE_IMG, PCK | ZIP, MSI, PCK, APK | Os demais, um adaptador por vez |
| Texturas e materiais | DDS, KTX, PBR | DDS completo, ampliação, tipos de mapa | KTX, relação entre modelo, material e textura |
| Modelos e animação | glTF, FBX, formatos próprios | Nada | Blender sem janela, como piloto |
| Shaders e API gráfica | DXBC, DXIL, SPIR-V | Só a detecção da API | Compilar, desmontar e traduzir |
| Carregadores e scripts | BepInEx, UE4SS, Reloaded-II, redscript | Modelos e revisão de alguns | Prova dentro de um jogo |

**Memória técnica:** onde cada tipo de conhecimento fica, o que o confirma e quando ele é consultado está em [MEMORIA.md](MEMORIA.md). O que foi pesquisado e decidido sobre cada motor está em [PESQUISA_MOTORES.md](PESQUISA_MOTORES.md).

**Ficha de tecnologia** (próximo passo, tarefa `tech-knowledge`): um arquivo por tecnologia, com o que se sabe, a fonte, a certeza (observado, inferido, declarado) e em quais projetos foi confirmado. Dados de um jogo do dono ficam no projeto privado; só o conhecimento geral, com fonte pública ou experiência própria, vai ao repositório.

**Modernização comparada:** um jogo mais novo da mesma família pode servir de referência de técnica (por exemplo, Tales of Arise para Tales of Berseria Remastered). Compara-se o efeito e se escreve uma implementação nossa. Nenhum código, shader ou recurso passa de um jogo ao outro.

## 5. Nuvem, GitHub Actions e o computador do dono
| Ambiente | Faz | Não faz |
| --- | --- | --- |
| VM Ubuntu | Agentes, análise estática, Ghidra, testes, documentos | Placa de vídeo, Windows, jogo |
| GitHub Actions | Testes no Windows e no Linux, instalador | Guardar arquivos do dono: o repositório é público, então só exemplos próprios |
| Computador do dono, RTX 5070 | IA em texturas, jogo, carregadores, medição de FPS | Ficar ligado à espera |

O que já serve para passar trabalho de um lado ao outro: tarefas com entradas identificadas por SHA-256, fila que pode ser compartilhada pelo Drive, transferência que confere cada parte, checkpoints e `flow` com os modos local, nuvem e híbrido.

**Pacote de passagem** (`handover.py`, [JOBS.md](JOBS.md)), para etapas que uma pessoa faz fora da fila: arquivos por hash, o próximo passo, a ferramenta com versão e página oficial, como saber que deu certo e como desfazer. Na volta, o motor confere os hashes da entrada e a saída esperada, e só então libera o passo seguinte. Sem arquivo do jogo no pacote, só o nome e o hash. Falta uma tela no Studio.

## 6. Modo especialista guiado
Usa `guide.py`, `explore.py`, `needs.py` e `modplan.py`, que já dão um próximo passo por vez. O plano de um jogo passa a responder, nesta ordem: qual jogo, edição e versão; quais arquivos e como achá-los; engine e formatos; ferramentas e onde obtê-las; o que roda na nuvem e o que roda no computador; pastas; critério de sucesso; volta ao jogo; teste e restauração. **Falta:** as fichas da seção 4 e o pacote da seção 5, que alimentam esse plano.

## 7. Auditoria: existe, falta, integrar, reaproveitar, desenvolver
| Área | Já existe e está medido ou testado | Falta | Decisão |
| --- | --- | --- | --- |
| Funções e chamadas | Ghidra com exportação própria; **mapa rápido, novo** | MSVC sem medida; 32 bits sem tabela é o ponto fraco | Desenvolver (feito), com Capstone para as instruções |
| Pseudo-C, estruturas, classes C++ | `pseudo.py`, `structures.py`, `classes.py` | C++ com símbolos | Continuar o nosso |
| Comparar versões | `changes.py`, `match.py`, com as assinaturas do BSim | — | Mantido; BinDiff só como comparação |
| Outros analisadores | Pilotos de REA, GhidrAssistMCP, Rizin e rz-ghidra | O Rizin acrescenta em ARM de 32 bits; os outros não venceram o que há | Opcionais, cada um com o critério que o traz para dentro (seção 3b) |
| .NET, Java e Android | ILSpy, JADX, leitores próprios | Versões novas das duas ferramentas | Atualizar com o teste que já existe |
| IL2CPP | Só a detecção | Nomes de métodos | Integrar o Cpp2IL por comando, ligado ao mapa rápido |
| Pacotes Unreal | Só a detecção | Listar e ler | Integrar CUE4Parse ou repak por comando |
| Pacotes REDengine | `redarchive.py`, `cr2w.py`, `redtex.py`, `redmesh.py`, `redmove.py`: ler, mudar e gravar | O jogo abrir o resultado; um corpo de personagem | WolvenKit só como testemunha, no GitHub |
| FFX/X-2 e FFXII (VBF) | Nada | Listar e extrair | Desenvolver um leitor pequeno; vbf-fs (BSD-3) como referência |
| Final Fantasy XVI | Nada | Pacotes e texturas | Nenhum caminho com agentes: o FF16Tools proíbe o uso por IA (AGENTS.md dele, 01/01/2027). Só a pessoa, à mão |
| Trilogia FFXIII | Nada | Pacotes | WhiteBinTools por comando, processo separado |
| Texturas | DDS, BC1 a BC7, ampliação, conjuntos | KTX, material inteiro | KTX-Software e Blender, como pilotos |
| Modelos 3D | Nada | Ler, converter, conferir | Blender sem janela |
| Shaders | Nada | Compilar, desmontar, traduzir | DXC e SPIRV-Cross por comando |
| Quadros e desempenho | Leitor do PresentMon | Captura real; leitura do RenderDoc | Teste do dono; depois RenderDoc |
| Análise dinâmica | Comparação de comportamento em contêiner | Frida, GDB | Só na Etapa E, com aprovação a cada execução |

### Auditoria de 31/12/2026: o que está ligado de verdade
| Parte | Estado | Falta |
| --- | --- | --- |
| Programas: mapa, Ghidra, versões, memória, escolha do leitor | **Integrado**: tarefas, MCP e memória | Conferência do dono; tela da memória |
| Pacotes: listar, tirar, dizer o que é cada arquivo | **Integrado** em comandos; a lista também no Studio | `.uasset` do editor |
| Pacotes: trocar e regravar (`repack.py`, `rework.py`) | **Integrado** em comandos, com recibo; BSA, BA2 e VBF; PAK, só o pacote pequeno; tarefas `package-study` e `package-change` na fila e para agentes | UTOC; tela |
| Memória de pacotes (`studies.py`) | **Integrado**: consultada antes de estudar, planejar e trocar. Antes desta data a memória só servia a programas | Semelhança entre arquivos quase iguais; por enquanto só iguais |
| Escolha entre provedores | Programas: `readers.py`. Pacotes: um leitor por formato, nosso | Segunda testemunha automática (repak, retoc, bsatool) quando a pessoa a tiver |
| Texturas | **Integrado**: DDS, níveis, ampliação, conjuntos | KTX; cubos |
| Modelos, materiais, shaders | Só reconhecidos, com o que citam | Converter e editar; desmontar shaders |
| Esqueletos e animações | Nada | Piloto da Etapa E |
| angr, Rizin | **Experimental**: medidos e não integrados, cada um com o critério que o traria | Mais programas em que ganhem |
| RenderDoc, DXC, SPIRV-Cross, Blender, AssetRipper | **Só documentados** em INTEGRACOES.md | Piloto com ganho medido |

Nada foi achado em duplicidade: `studies.db` guarda o que é privado de pacotes, `engine.db` o que vale para todos e o índice do projeto o que é de um programa.

### Riscos, custos e dependências
| Risco | O que se faz |
| --- | --- |
| Arquivos comerciais em um repositório público | Testes públicos só com exemplos próprios; dados de jogos ficam no projeto privado do dono |
| Licenças GPL e projetos sem licença | Processo separado, ou só referência; a lista recusa o resto |
| Fahrenheit não aceita contribuições feitas com IA | Nada de issue ou PR nosso lá; mods em repositório próprio |
| Muitas ferramentas em .NET | Um só .NET SDK, que o ReverseForge já instala (cerca de 0,8 GB) |
| Versões novas quebram adaptadores | Versão e hash fixos; troca só depois do teste do adaptador |
| Custo da VM | Nenhum recurso novo. O mapa rápido usa cerca de 100 MB de memória; o Ghidra, até 1,4 GB |
| Unreal, REDengine e JRPGs só se provam no jogo | Etapa C depende do computador e das cópias do dono |

## 8. Etapas
| Etapa | Conteúdo | Situação |
| --- | --- | --- |
| A | Auditoria, matriz e arquitetura | Escrita neste documento |
| B | Motor e MCP: mapa rápido, registro de integrações, medição do pacote de evidências | Primeiro piloto entregue |
| C | Pilotos em FFX/X-2, Unreal e REDengine | **Espera a aprovação do dono** |
| D | Expansão: outras JRPGs, Unity, Godot, RAGE | Depois da C |
| E | Gráficos, modelos, shaders e análise em execução | Depois da C |

### Modernização gráfica (diretrizes de 31/12/2026)
O texto do dono está em [DIRETRIZES.md](DIRETRIZES.md). As decisões de arquitetura que ele pede:

- **Um formato aberto no meio.** Cada leitor de modelo (`nif.py` hoje) entrega as mesmas listas: vértices, UV, normais, cores, faces, ossos e pesos. `gltf.py` leva ao editor e traz de volta, sem conhecer jogo nenhum. Um motor novo traz só o leitor dele.
- **O que não é conhecido fica byte a byte.** Um bloco sem leitor é nomeado e devolvido igual. A mudança toca só os blocos que precisa.
- **Um caminho só.** Modelos e texturas entram e saem por `rework.py`, com o mesmo recibo e a mesma conferência. Não há comando, fila ou memória à parte.
- **Um modelo de IA é uma linha de uma lista.** `texture_models.json` traz autor, licença, arquitetura, escala, para que serve, origem do treino e hash; `upscale.py` roda todos pelo mesmo caminho, com os mesmos blocos, cores e conferência dos métodos exatos. Os pesos são lidos só como dados e nunca vão no repositório.
- **Duas notas, nunca uma.** `looks.py` mede à parte a fidelidade (os mesmos valores) e a aparência (o mesmo tipo de superfície). `texture_advice.py` junta as medidas ao objetivo da pessoa; `texture_trial.py` e a prévia 3D deixam os olhos dela decidirem.
- **O que um jogo tem de próprio é dado, não código.** Um pacote de conhecimento (`texture_packs/*.json`) diz pastas, finais de nome e o lugar dos mods, com fontes e licenças. Um jogo novo é um arquivo novo; `texture_kinds.py` não conhece nenhum pelo nome.
- **Três respostas separadas por textura:** objeto, mapa e material, cada uma com confiança, autor e motivo. Duas fontes da mesma força que discordam deixam a resposta aberta.
- **Um mod é uma escolha sobre resultados prontos.** `modpacks.py` só junta o que a fila já fez, no formato que `modinstall.py` já instala e desfaz. Não há segunda fila nem segundo instalador.
- **Ferramentas de fora são testemunhas.** Nifly, PyNifly e o `nif.xml` são GPL-3.0, e este repositório não tem licença: o código deles não entra aqui. O Blender abre e devolve o arquivo em uma máquina isolada do GitHub.
- **Cache e aprendizado são coisas diferentes.** O cache devolve a resposta de um arquivo igual. A memória diz o que vale para um arquivo que nunca foi visto, com evidência e confiança.

### Etapa C proposta: três pilotos pequenos
| Piloto | O que se faz | Na nuvem | No computador do dono | Aceito quando |
| --- | --- | --- | --- | --- |
| FFX/X-2 HD | Leitor de VBF nosso, só leitura | Formato e testes com um VBF escrito por nós | Rodar na cópia dele e devolver só a lista com hashes | A lista confere com o tamanho do arquivo, e três arquivos abrem |
| Unreal | Listar e ler pacotes por um adaptador do CUE4Parse ou do repak | Adaptador e testes com pacotes próprios | Um jogo escolhido por ele, sem criptografia | A mesma lista em duas ferramentas independentes |
| REDengine | Criar e reler um `archive` pelo WolvenKit | Teste no GitHub Actions com recurso próprio | Um mod mínimo no Cyberpunk 2077 dele | O mod aparece e é desfeito sem deixar nada |
