# Pesquisa de motores de análise (31/12/2026)

Resposta à seção 2 da [issue #78](https://github.com/reverseai001/reverseforge-ai/issues/78). Diz o que foi lido, o que foi medido aqui e o que se decidiu. **Medido** quer dizer nesta VM, com os nossos programas e a verdade do ligador ([BENCHMARK.md](BENCHMARK.md)); **lido** quer dizer na página do autor ou em um estudo. Licenças, versões e critérios de cada ferramenta ficam em [INTEGRACOES.md](INTEGRACOES.md); aqui fica o motivo.

## Decisão de cada uma
| Ferramenta | Licença | Cuidado (GitHub, 31/12/2026) | O que faz bem | Limite | Decisão |
| --- | --- | --- | --- | --- | --- |
| Ghidra 12.2, com BSim | Apache-2.0 | ativo | Descompila, tipos, muitos processadores, assinaturas de funções | Análise repetida em programas grandes; medido e tratado (BENCHMARK, seção 16) | **Em uso**, análise profunda |
| Mapa rápido (nosso) + Capstone 5 | Apache-2.0 + BSD-3 | nosso | Inícios e chamadas em segundos em x86, x64 e ARM64 | Não escreve código | **Em uso**, primeira etapa |
| **angr 10.0.10** | BSD-2 | ativo; pacotes prontos para Windows, Linux e macOS, x64 e ARM64 | **Descompilador próprio, independente do Ghidra**; menos memória | Medido em 4 programas: mesmo comportamento em 109 de 142 funções, contra 138 de 159 do Ghidra; 1,5 a 3 vezes mais lento; 530 MB instalado. Só ele acertou 13 funções | **Não integrado.** Candidato a segunda opinião em funções escolhidas (BENCHMARK, seção 16) |
| Rizin 0.9.1 | LGPL-3.0 | ativo | Segunda opinião em ARM de 32 bits | Só 55% do que acrescenta está certo | Candidato, espera caso real |
| rz-ghidra / r2ghidra | LGPL-3.0 / própria | ativos | Leve | É o descompilador do Ghidra: não é outra testemunha | Não |
| radare2 | LGPL-3.0 e outras | ativo | Muitos formatos | Mesma origem do Rizin; não foi medido aqui | Não agora |
| FunProbe | MIT | parado desde 06/2025; pede .NET 6 e uma cópia do B2R2 já compilada | Inícios em binários sem tabela, 6 processadores; 6 s em média por binário no artigo | Só ELF e só inícios. O nosso ponto fraco é o Windows de 32 bits, que ele não lê | Não agora; ideia para ELF sem tabela |
| rev.ng | GPL-2.0 no conjunto | ativo | Fluxo de dados por LLVM | No estudo FuncPEval não terminou o Chromium em 7 dias; no DecBench acerta 1/3 das estruturas do Ghidra | Não |
| DDisasm 1.8 | AGPL-3.0 | ativo no código; última versão publicada em 12/2023; tarefas de Windows desligadas em 12/2026 | Remontar o assembly | Só pelo Docker; AGPL; resolve outro problema | Não |
| RetDec 5 | MIT | manutenção limitada, dito pelos autores; última versão em 12/2022 | Leitura de compilador e empacotador | Desenvolvimento quase parado | Não |
| PyGhidra | Apache-2.0 | vem com o Ghidra | Ghidra dentro do Python, uma sessão só | Troca o modo de iniciar, não a análise; o tempo de iniciar é de cerca de 10 s | Só se muitas perguntas curtas por hora justificarem |
| LibGhidra, GhidraSQL | Human-Origin Source License: usar sem mudar pode; **portar, imitar a API ou usar IA para estudar a implementação não pode** | ativos | Perguntas em SQL ao Ghidra aberto | O nosso índice já responde perguntas. Licença incompatível com aprender do código | **Não usar, não ler o código** |
| BinDiff / BinExport | Apache-2.0 | ativos | Comparar versões | O nosso `match` faz isso sem outra instalação | Opcional |
| Diaphora, ghidriff | AGPL-3.0, GPL-3.0 | ativos | Comparar versões | Pedem IDA, ou repetem o que temos | Só referência |
| capa, FLOSS | Apache-2.0 | ativos | Dizer o que um programa **faz** por regras | Feitos para malware | Ideia para mais tarde |
| IDA Pro, Binary Ninja | pagas | — | Referência de qualidade e de velocidade | Compra não autorizada | Referência; nada foi comprado nem testado |

## O que as fontes dizem
- **O autor do Ghidra confirma a causa da lentidão:** os analisadores que usam o descompilador (Parameter ID, convenção de chamada, switch) são os que se desligam para acelerar ([discussão 5443](https://github.com/NationalSecurityAgency/ghidra/discussions/5443)). Um executável de 1,6 MB que levava uma hora era um programa .NET, que o Ghidra não lê bem ([8491](https://github.com/NationalSecurityAgency/ghidra/discussions/8491)); o nosso motor já manda .NET para o ILSpy.
- **Versões:** um usuário mediu a 10.1.5 bem mais rápida que a 11.x em um ELF de C++ com mais de 500 MB; não há resposta que explique a causa ([8429](https://github.com/NationalSecurityAgency/ghidra/issues/8429)). Trocar para uma versão de 2022 perderia correções e BSim; não foi testado aqui.
- **DLL de 250 MB:** a pergunta de como acelerar não tinha resposta ([9289](https://github.com/NationalSecurityAgency/ghidra/issues/9289)).
- **Binary Ninja** tem o mesmo problema e a mesma saída: analisar tudo só quando se pede, com `analysis.mode` menor que `full` ([guia](https://docs.binary.ninja/guide/troubleshooting.html)). É o que as nossas etapas fazem.
- **FuncPEval** ([arXiv 2504.21520](https://arxiv.org/html/2504.21520v1)), Chromium x64 do Windows, F1 dos inícios: IDA 98,4%, DeepDi 97%, SMDA 95,5%, Ghidra 10.0.4 92,5%. Ghidra e IDA levaram horas.
- **DecBench** ([decbench.com](https://decbench.com/), 30/12/2026), 35.399 funções otimizadas, estrutura do código igual à fonte: angr 37,0%, IDA 34,6%, Binary Ninja 27,7%, Ghidra 24,1%, rev.ng 7,3%. **Cuidado:** a medida usa uma biblioteca do projeto angr (`cfgutils`), e nenhuma medida pergunta se o código faz o mesmo. Por isso o angr foi medido aqui com a nossa.
- **SAILR**, o algoritmo do angr: os próprios autores avisam que o descompilador é mais lento por ser em Python ([USENIX Security 2024](https://adamdoupe.com/publications/sailr-usenix2024.md)).

## O que ficou de fora
- O vídeo indicado (`9avSjDHKQ90`, “Automated Reverse Engineering with LibGhidra, GhidraSQL, and AI Agents”) não foi assistido: só o título foi lido.
- A busca por relatos no Reddit não trouxe medidas que se possam conferir.
- Nenhuma ferramenta paga foi testada.
