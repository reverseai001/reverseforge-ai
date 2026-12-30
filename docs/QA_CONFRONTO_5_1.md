# Testes da 5.1.0 confrontados com o código

Feito em 29/12/2026, sobre o commit `4415ce5`, antes de programar. Origem dos itens: [QA_STUDIO_5_1.md](QA_STUDIO_5_1.md) e as issues #63 a #69 e #71 a #74.

**Como ler.** O estado diz o que existe **no código**, não que funcionou no computador do dono.

| Estado | Significado |
| --- | --- |
| Já existe | O código faz o que foi pedido. Não refazer. Se o dono não testou, continua "Aguarda validação" em [FUNCIONALIDADES.md](FUNCIONALIDADES.md) |
| Parcial | Uma parte existe; a coluna diz o que falta |
| Falta | Não foi achado no código |
| Não reproduzido | O relato não pôde ser repetido aqui; a coluna diz por quê |

A prova é o arquivo e a função lidos, ou o teste que cobre o caso. Nenhum item foi testado no Windows nem com contas reais nesta conferência.

## Ordem proposta
| Ordem | Item | Por quê |
| --- | --- | --- |
| 1 (P0) | RF-48, velocidade e envio do Google Drive | Número errado na tela, com a causa confirmada no código. **Corrigido em 29/12/2026**, falta o Drive real |
| 2 (P0) | RF-27, 6.13, 6.27, issue #69: pergunta simples sem gastar uma equipe | Gasta a cota do dono. **Programado em 29/12/2026**, falta medir com uma conta real |
| 3 (P1, defeito) | RF-62 e RF-42 (resumo falso no pacote) | São pequenos e mostram informação errada. **Corrigidos em 29/12/2026** |
| 4 (P1) | 6.40 e 6.41, Mod Organizer 2 | O programa que o dono usa não é achado. **Corrigido em 29/12/2026**, falta o computador do dono |
| 5 (P1) | 6.36, plano de mod | O "plano" só gerava um modelo. **Programado em 29/12/2026**, com 6.35, 6.37, 6.38 e 6.39; falta o dono |
| 6 (P1) | RF-43, RF-44 e RF-45, resultados de texturas | |
| 7 (P1) | RF-52, central de atividades | Pronto, aguarda o dono |
| 8 (P1) | RF-56, RF-57 e RF-58, instalar e desinstalar ferramentas | Pronto, aguarda o dono |
| 9 (P1) | RF-61 e RF-60, resultados legíveis, e a análise guiada da 6.20 | Pronto, aguarda o dono |
| 10 (P1) | RF-47, RF-49, RF-50 e RF-51, Drive e backup | Pronto, aguarda o dono |
| Depois | ~~RF-54, 46, 09, 08~~; P2: ~~RF-53, 55~~ | |

Os itens 3 e 9 mexem na mesma página. O 3 vem antes porque é um defeito pequeno.

## RF-01 a RF-14 e RF-23 a RF-42 (testes da 4.4 a 4.6)
| Item | Estado | Prova e o que falta |
| --- | --- | --- |
| RF-01 pesquisa automática com as mesmas fontes da manual | Já existe | `modsearch.py` reconhece o jogo pelo título da loja; `tests/test_v467.py`, `test_manual_automatic_and_agents_ask_the_same` |
| RF-02 equipe flexível, um agente só | Já existe | `teams.py`, `studio/ui/teams.js` ("Ninguém: quero só o plano", "Ninguém: eu reviso"); `test_v465.py`, `test_one_agent_alone` |
| RF-03 medição de tokens | Já existe | `usagelog.py`, `budget.py`; `test_v469.py`. Só o que cada programa informa |
| RF-04 contexto menor | Parcial | Perfis, páginas e envio só do que mudou existem ([TOKENS.md](TOKENS.md)). O que faltava está em RF-27 |
| RF-05 inventário de MO2 e Vortex | Pronto, aguarda o dono | `modinventory.py`, só leitura: MO2 (também portátil, ver 6.40), Vortex e, agora, r2modman e Thunderstore Mod Manager, com perfis, versões e dependências que faltam. O Nexus Mods App foi encerrado pela Nexus em janeiro de 2026 e não será lido. Instalar com cópia e desfazer é do Studio (`modinstall.py`); ele não escreve nas listas dos gerenciadores. `tests/test_v705.py`, com arquivos criados para o teste: nenhum desses programas foi usado |
| RF-06 situação de cada mod | Pronto, aguarda o dono | Ativo, desativado, com versão mais nova, não instalado ou desconhecido, só a partir de uma lista lida, com o motivo ao passar o mouse. “Já tenho” virou “Marcado por você”, com a diferença explicada. Sem lista lida, o Studio diz isso e oferece ler (`modinventory.state`, `tests/test_v705.py`) |
| RF-07 jogo e versão preenchidos | Já existe | `mods.js:26` preenche com o jogo vinculado; `games.version` diz a fonte |
| RF-08 compatibilidade por edição | Feito, falta o seu teste | `editions.py`: Skyrim de 2011, SE, 1.6 ou mais novo (AE) e VR, e Fallout 4 pela versão. Lido do próprio mod: formato e cabeçalho dos plugins, versão dos pacotes BSA, dados das bibliotecas do SKSE, plugins de que ele precisa. Nome e página só avisam, nunca recusam. O jogo não é atualizado. Changelog e requisitos escritos na página não são lidos. Fallout 4 não tem regra para bibliotecas do F4SE nem para BA2 |
| RF-09 motor e tecnologia gráfica | Feito, falta o seu teste | A Creation Engine já era reconhecida desde a 4.6; o que aparecia era o índice feito por uma versão anterior, que nunca era relido. Agora ele é reavaliado sozinho. Cada tecnologia diz de onde vem: o programa carrega, o programa cita, arquivo no lugar do Windows, veio com um mod, ou só o arquivo existe. Uso real com o jogo aberto continua sem prova, e a tela diz isso |
| RF-10 acesso a arquivos por pedido | Já existe | Pedido de arquivos por agentes (4.2.0) e "O Studio escolhe os arquivos do jogo", que se desmarca (`workshop.js:76`) |
| RF-11 detalhes do mod | Feito, falta o seu teste | Título ou imagem abre a tela do mod: imagens, o que ele exige pelo nome, compatibilidade, versões e arquivos (Nexus e GameBanana incluídos, sem chave), licença e permissões, links, descrição, Baixar e Enviar ao gerenciador. O que o site não informa é dito (`moddetails.py`, `details.js`). Lido de verdade no Nexus, Modrinth, GameBanana e Thunderstore; GitHub, CurseForge, mod.io e Steam só com respostas simuladas |
| RF-12 filtros e pesquisas salvas | Feito, falta o seu teste | Coluna de filtros com rolagem própria e **Procurar** sempre à vista, **Limpar filtros**, três tamanhos de cartão com botões alinhados, comparação de até quatro mods e tradução da descrição por um agente, que só prepara a mensagem: nada é enviado sem você (`mods.js`, `details.js`) |
| RF-13 mais fontes | Já existe | Oito fontes em `API_SITES` (`mods.js:3`); CurseForge, mod.io e Steam pedem chave. ModDB não tem API |
| RF-14 detecção só por lojas | Já existe | `gamefind.py`; pasta ou executável à mão. Nenhuma busca geral no disco |
| RF-23 modelo e esforço por função | Já existe | `teams.model`; `test_v465.py`, `test_model_and_name` |
| RF-24 observado, inferido e hipótese | Já existe | `workshop.py:484-485`; `test_v467.py`, `test_what_the_engine_knows_keeps_its_class` |
| RF-25 recomendar modelo e esforço | Pronto, aguarda o dono | Para cada função da equipe e para a conversa: modelo e esforço pelo tamanho e tipo do pedido, entre os que a conta tem, com o motivo, um mais leve, um mais capaz, a fonte e a data. Nada muda sem o clique, e um modelo que a conta deixou de oferecer é recusado antes do envio (`modeladvice.py`, `tests/test_v704.py`). Limites: é indicação pela documentação, não medida; o Claude Code não lista os modelos da conta; para contas do Google só o esforço é indicado |
| RF-26 escolher as fontes | Já existe | `test_v467.py`, `test_only_the_chosen_ones` |
| RF-27 tokens em perguntas simples | Programado depois desta conferência; falta medir com uma conta real | Ver "Tokens", abaixo |
| RF-28 histórico de consumo sem a conversa | Já existe | `usagelog.py`; `test_the_numbers_stay_when_the_conversation_goes` |
| RF-29 contas carregando | Já existe | `teams.js:109` espera as contas e abre o formulário no mesmo clique |
| RF-30 título e tempo da tarefa | Já existe | `teams.rename`; tempo dos agentes no painel. Tempo por etapa não conferido |
| RF-31 aprovar o plano | Já existe | "Aprovar e começar" (`teams.js:96`). O caso do dono, com dois cliques, **não foi reproduzido** aqui |
| RF-32 aviso de que algo espera o dono | Já existe | `activity.py` e a faixa `#needs`; `test_v466.py`, `test_a_team_works_and_then_waits_for_a_decision` |
| RF-33 teste que nenhum agente podia rodar | Já existe | `proof.py`; `test_v465.py`, `test_the_task_of_the_owner` |
| RF-34 tarefa em um painel só | Feito, falta o seu teste | O painel mostra as fases, decide o plano e o resultado, e abre a conversa e os registros ao lado, sem trocar de tela. O Chat tem **Voltar à tarefa**. Pendências ditas pelos agentes ficam na tarefa, sem repetição, e não na memória do projeto. Rodadas esgotadas: o painel diz o que se repete, e **Aceitar como está** segue sem chamar agente (`tests/test_v708.py` e um teste da janela, com agentes simulados) |
| RF-35 tabelas nas respostas | Já existe | `chat.js:27` desenha tabelas. A sobreposição vista pelo dono **não foi reproduzida**: falta o texto original |
| RF-36 diferenças de arquivos | Pronto, aguarda o dono | Uma coluna, lado a lado ou o arquivo inteiro antes e depois, com números de linha, busca, copiar o texto ou o caminho, e ampliar (`develop.js`, `checkpoints.whole`, `tests/test_v440.py`) |
| RF-37 retorno visual ao clicar | Já existe | `busy` em `kit.js:54`. Atividades longas: ver RF-52 |
| RF-38 e RF-40 worker que não iniciava | Já existe | `test_v464.py`, `test_every_file_can_be_read_by_3_11` e `test_the_case_of_the_owner` |
| RF-39 imagem pedida depois de excluída | Já existe | `removed` em `files.js:70`, usado em `pages.js:218` |
| RF-41 PresentMon pela janela | Já existe | `framecapture.py`. O dono adiou o teste (6.17); nenhuma captura real |
| RF-42 formulário e estados do pacote | Corrigido depois desta conferência, aguarda o dono | O formulário pergunta se é um pacote novo ou uma nova versão, o resumo é sempre dos arquivos de agora, e o que mudou vem dos hashes (`tests/test_v468.py`). Como estava: preenchimento e estados separados existem, e o dono viu a correção (6.24). **Defeito confirmado:** `packWords` (`releases.js`) usa `same.summary`, e `packdraft.draft` escolhe o pacote anterior só por um nome de arquivo igual. Resultado do Real-ESRGAN recebe o resumo "Lanczos" |

## RF-43 a RF-62 (testes da 5.1.0)
| Item | Estado | Prova e o que falta |
| --- | --- | --- |
| RF-43 resultados por textura | Pronto, aguarda o dono | Texturas IA mostra os resultados de cada textura com miniatura, método, tamanho, formato, onde foi calculado, data e duração. Cada um pode ser comparado, aberto, exportado, refeito e excluído sozinho; dois resultados podem ser comparados entre si. `tests/test_v650.py` e um teste da janela |
| RF-44 escolha por arquivo no lote | Pronto, aguarda o dono | “Ver uma por uma” e “Ver” em cada grupo: busca, filtro por situação, seleção múltipla. Tirar do plano, tirar da lista e excluir resultado são ações separadas; os originais nunca mudam. `tests/test_v650.py` e um teste da janela |
| RF-45 plano claro | Feito, falta o seu teste | O plano diz quantas estão prontas e quantas faltam. “Testar métodos” mostra antes o que vai fazer, a cópia explica a pasta de destino e abre no fim, e os nomes não ganham mais `.png.png`. Cada método diz a RAM e a memória da placa que ocupou e quanto deslocou as cores. **O que os resultados preservaram** diz, por tipo, quanto mudaram a direção das normais, os valores das máscaras, a área visível, a transparência e o que a compressão DDS tirou (`tests/test_v707.py`). A memória da placa só foi testada com uma placa simulada. O teste com as quatro texturas é seu |
| RF-46 memória e progresso | Pronto, aguarda uma placa real | A previsão usa o tamanho do resultado e o que tarefas iguais já usaram neste computador (`forecast.py`, `tests/test_v690.py`), avisa quando falta memória, e deixa escolher quanto da placa usar. O histórico tem período de 2 min a 1 h, hora, tarefas e tabela CSV (`telemetry.js`). A conta da placa vem de uma só tarefa do dono. Sem pausa de tarefa no meio de uma imagem |
| RF-47 organização no Drive | Pronto, aguarda o dono | Originais e Resultados, com método, escala, data e origem; filtros, pesquisa, arquivos de cada tarefa e registros do motor à parte (`drive.js`, `tests/test_v670.py`). Miniaturas das imagens que estão neste computador; o que só está no Drive não é baixado para isso |
| RF-48 velocidade e previsão erradas | Corrigido depois desta conferência, aguarda o Drive real | Agora a velocidade é a dos últimos 30 s e a previsão a dos últimos 2 min, somando os arquivos; arquivos até 5 MiB vão em um pedido, pela mesma conexão (`tests/test_v640.py`, Drive simulado). **Causa que havia:** `Runner._count` (`moves.py`) apaga as amostras a cada arquivo, e `state` aplica a velocidade do arquivo atual a tudo o que resta. O envio usa ao menos três pedidos por arquivo (`DriveStore.put`), cada um com conexão nova (`net._request`) |
| RF-49 abrir no Google Drive | Pronto, aguarda o dono | `drive.place` acha a pasta real, do projeto ou a conectada; abrir e copiar o link. Só testado com um Drive simulado |
| RF-50 backup compreensível | Pronto, aguarda o dono | Conferência guardada com a versão, nome da versão, excluir uma versão sem tocar nas outras, abrir a pasta (`backup.py`, `tests/test_v670.py`) |
| RF-51 Voltar nos painéis | Pronto, aguarda o dono | Seta Voltar e Esc voltam ao painel de baixo, que fica como estava; o X fecha tudo (`drawer` em `kit.js`) |
| RF-52 central de atividades | Pronto, aguarda o dono | O sino fica sempre visível, com o número de avisos não lidos. O histórico (até 400) fica guardado no computador (`notices.py`) e diz se deu certo, se terminou com ressalva ou se falhou. Ação terminada e resultado reprovado são coisas diferentes. Filtros, busca, abrir, marcar como lido e limpar sem tocar em tarefas. Fica para depois: pausar uma tarefa e avisos do Windows |
| RF-53 animações | Feito, falta o seu teste | Abertura de painéis e avisos em 160 a 220 ms; o painel some na hora e só uma forma vazia se desfaz; a barra continua de onde estava; sem total conhecido, a barra passa em vez de inventar porcentagem; o botão mostra se deu certo ou falhou. A opção do sistema para menos movimento desliga tudo. Cores e formas não mudaram |
| RF-54 atualizador | Pronto, aguarda uma versão publicada | Versão no fim do menu, procurar, notas, baixar com SHA-256, instalar só com nada em andamento (`updater.py`, `studio/ui/updates.js`, `tests/test_v680.py` e um teste da janela). GitHub e instalador simulados. Sem assinatura de editor e sem volta à versão anterior |
| RF-55 estados e mensagens | Feito, falta o seu teste | A lista de workers repetia o mesmo computador, porque cada início ganhava outro nome: agora é uma linha por computador, com inícios e último sinal, e os que não respondem podem sair da lista sem tocar em tarefas ou arquivos. A tarefa separa “Esperou na fila” de “Trabalhou”, com décimos de segundo. 401, 403, 404, 429 e 5xx têm frases próprias |
| RF-56 instalar tudo o que é possível | Pronto, aguarda o dono | `toolbox.py`: JDK 25 e 17, Ghidra, JADX, Gradle, .NET SDK, ILSpy, CMake e, no Windows, GCC, da página oficial, com versão e SHA-256 fixados. Várias de uma vez, com as dependências. Android SDK, Visual C++ e driver NVIDIA continuam manuais, por licença ou instalador próprio, com página oficial e “Já tenho em uma pasta”. **Defeito achado no teste real:** o .NET SDK 10 não traz mais as classes que os mods em C# usam; o pacote oficial delas vem junto |
| RF-57 desinstalar ferramentas | Pronto, aguarda o dono | Instalar, testar, reparar, atualizar, remover, mostrar a pasta, página oficial, versão, tamanho, licença e última prova. Antes de remover, diz o que deixa de funcionar e quem ainda precisa. Só sai o que o ReverseForge instalou (`tests/test_v652.py`) |
| RF-58 progresso da preparação | Pronto, aguarda o dono | Ferramenta, etapa, bytes, velocidade, tempo que falta e tempo total; parar e retomar; registro técnico recolhido; motivo da falha em português. Na etapa do `pip` não há porcentagem, porque ele não informa |
| RF-59 catálogo com filtros | Pronto, aguarda o dono | Busca, filtros por situação, seleção múltipla (`studio/ui/tools.js`) |
| RF-60 JSON interno entre os programas | Corrigido, aguarda o dono | O que o Studio cria para si (planos de pastas de texturas) sai da lista e fica em “Internos do Studio”, com a contagem. Um JSON que a pessoa trouxe nunca some. Filtros por programas, imagens e outros (`filecare.role`, `tests/test_v660.py`) |
| RF-61 resultados legíveis | Pronto, aguarda o dono | O relatório de uma tarefa aparece em frases, com o texto original recolhido. Trecho com número de linha, busca, copiar, ampliar e “Carregar o resto”; fatos e estruturas em tabelas; “Até onde foi” separa tarefa terminada, limite pedido e programa inteiro lido; o detalhe acompanha a rolagem (`explore.py`, `studio/ui/explore.js`) |
| RF-62 "No such entry in this run" | Corrigido depois desta conferência, aguarda o dono | A análise acompanha cada item da lista, das referências e das evidências, e as análises anteriores abrem sozinhas (`tests/test_v642.py` e um teste da janela). **Causa que havia:** os números das entradas só valem dentro de uma análise, e a janela abre com `id` e `binary`, sem `run` (`Pages.reverse`). `knowledge.show` já aceita `run`. A ação exata do dono não foi reproduzida |

## Seções 6.6 a 6.42
| Seção | Estado | Observação |
| --- | --- | --- |
| 6.6 motor em desenvolvimento | Já existe | Está nesta branch, fora da 5.1.0 |
| 6.7 a 6.10 índice, referências, evidência | Aprovado pelo dono | Menos RF-61 e RF-62 |
| 6.11, 6.12 relatório e evidência que continua | Aprovado pelo dono | |
| 6.13 pergunta simples cara | Programado depois desta conferência; falta medir com uma conta real | Ver "Tokens" |
| 6.14 a 6.16 GPU | Aprovado pelo dono | O que a 6.16 pedia a mais no histórico está pronto e aguarda o dono |
| 6.17 PresentMon | Não testado | O dono adiou |
| 6.18, 6.19 Builds & releases confusa | Pronto, aguarda o dono | Um grupo por tarefa, origem ou ferramenta, com busca, filtros e ordem. “Funções decompiladas” em vez de `functions.jsonl`, e o nome do arquivo embaixo. Registros técnicos ficam à parte e não entram no pacote sem aviso (`packages.groups`, `tests/test_v703.py`). O nome da página espera a sua decisão |
| 6.20 profissional por dentro, simples por fora | Primeira aplicação pronta em Engenharia reversa, aguarda o dono | A página pergunta o que se quer descobrir (entender, achar a lógica, dependências, um recurso) e mostra o plano, o que foi achado, o que isso pode significar, o que não se sabe e um próximo passo. São regras, sem IA. O uso antigo continua em “Exploração livre (avançado)”. Vale para as outras telas também |
| 6.21, 6.22 pacote herda dados errados | Corrigido depois desta conferência, aguarda o dono | Ver RF-42. A seleção que mudou sozinha **não foi reproduzida**; o dono esclareceu em 6.23 |
| 6.23, 6.24 seleção e conferência | Aprovado pelo dono | |
| 6.25, 6.26 formulário da equipe | Pronto, aguarda o dono | A lista diz o que cada arquivo é e de onde veio, põe primeiro os que o pedido cita, soma o tamanho e estima os tokens; registros do Studio ficam fechados. Vale também para a conversa. Uma tarefa encerrada diz como terminou (`files.js`, `teams.js`) |
| 6.27 equipe grande para consulta simples | Programado depois desta conferência; falta medir com uma conta real | Ver "Tokens" |
| 6.28, 6.29 modelo e esforço | Aprovado pelo dono | |
| 6.30 a 6.33 oficina, começo | Já existe | Formulário longo; diretriz 6.20 |
| 6.34 áreas deduzidas | Pronto, aguarda o dono | O formulário mostra, enquanto você escreve, as áreas entendidas e a palavra de cada uma. O que o pedido exclui (“sem mexer na iluminação”) e “entender as opções” não viram mais áreas; aviso e inventário viram QoL e interface. Continuam sendo regras por palavras, não compreensão (`choice.areas`, `tests/test_v450.py`). “Não foi preciso” e “leia a página dele” já tinham mudado com o plano do mod |
| 6.35 catálogo de modelos | **Programado em 29/12/2026** | Os modelos do jogo vêm primeiro; os outros ficam em um grupo separado (`modplan.fitting`) |
| 6.36 plano só gera um modelo | **Programado em 29/12/2026** | Card **Plano do mod**: o que faz, testes, dúvidas, limites, arquivos, ferramentas e como desfazer, em três fases: planejar, preparar a estrutura, implementar. Sai por regras, sem IA, e cada linha pode ser mudada (`modplan.py`, `tests/test_v643.py`). As regras não entendem o pedido; quem escreve o código continua sendo você ou uma equipe |
| 6.37 texto diz que compila | **Corrigido em 29/12/2026** | A trilha diz que é só a estrutura, e que a compilação não foi testada |
| 6.38 arquivos do modelo | **Programado em 29/12/2026** | READMEs em português, com o que instalar, os comandos e onde sai o arquivo; `PLANO.md` vai junto. Um teste roda os comandos do SKSE64 como estão no README, só no Windows com CMake e Visual Studio |
| 6.39 ferramentas soltas do projeto | **Programado em 29/12/2026** | A aba sugere o modelo do jogo vinculado e lista as estruturas já feitas no projeto |
| 6.40, 6.41 Mod Organizer 2 não achado | Corrigido depois desta conferência, aguarda o dono | Procura também no programa dos links da Nexus, nos programas instalados e em pastas comuns, diz onde procurou e por que não usou, e aceita a pasta do programa (`tests/test_v467.py` e um teste da janela, com pastas escritas à mão; nenhum Mod Organizer real rodou). O Vortex diz para quais jogos guarda mods. O CurseForge aparece como não lido. **Causa que havia:** `_organizers` só lê `%LOCALAPPDATA%/ModOrganizer/*/ModOrganizer.ini`. A instalação portátil nunca é achada. Quando o MO2 é de outra pasta de jogo, a tela diz só "Não encontrado" |
| 6.42 ponto de parada | Feito aqui | Esta página |

## Tokens: o que acontecia na 5.1.0
Medida do dono, 6.13: 33.354 tokens novos em 5 chamadas, para uma pergunta de 274 bytes sobre uma nota já guardada.

1. `teams.propose` mede só o tamanho do texto. Um pedido com mais de 200 caracteres vira equipe "média": um agente executa e outro revisa. O pedido do dono dizia "sem executar", "sem arquivos" e "sem pesquisar"; nada disso é lido.
2. Não há resposta local. As notas, os arquivos e as tarefas estão no computador e podem ser listados sem nenhum modelo.
3. A ferramenta de notas dos agentes devolve só tipo e texto. Para citar a fonte, o agente precisa de mais chamadas.
4. O limite de tokens só para **depois** da chamada que passou dele (`agents._used`).

**O que mudou em 29/12/2026** (`localask.py`, `tests/test_v641.py`; detalhes em [TOKENS.md](TOKENS.md)): o texto é lido por regras; a consulta ao que está guardado é respondida pelo Studio, sem agente; quem quiser um agente pode enviar só as anotações, sem ferramentas; a equipe proposta para uma pergunta é um agente e uma rodada; e cada anotação leva o arquivo e a função. O ponto 4 continua como era. Provado com agentes simulados: nenhuma chamada na resposta local e uma chamada com só as anotações. Os tokens reais ainda não foram medidos.

O que já existe e fica: medição, histórico, CSV, perfis, modelo e esforço por função.

## Issues
| Issue | Situação no código |
| --- | --- |
| #63 equipe e testes | Já existe; falta repetir com contas reais |
| #64 fontes e evidências | Já existe; o MO2 (6.40) foi corrigido depois desta conferência |
| #65 worker com Python 3.11 | Já existe (`test_v464.py`) |
| #66 reteste das integrações | Depende do dono |
| #67 retorno das operações | RF-52 e RF-58 prontos, aguardam o dono |
| #68 pacotes | RF-42 corrigido depois desta conferência |
| #69 tokens | Parcial: RF-27 programado; a economia não foi medida com uma conta real |
| #71 continuidade e backup | Já existe; RF-48 e RF-50 corrigidos depois desta conferência |
| #72 texturas | RF-43, RF-44 e RF-45 prontos; falta o seu teste com a placa real |
| #73 ciclo de vida | Já existe |
| #74 Android e engenharia reversa | RF-60 e RF-61 prontos, aguardam o dono |
