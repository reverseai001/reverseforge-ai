# Experimentos do desenvolvimento

O que já foi tentado, com o resultado e o motivo, para ninguém repetir sem razão. Um resultado negativo vale tanto quanto um positivo. Uma linha nova por experimento; repita um só quando a versão da ferramenta mudar ou houver motivo para duvidar, e diga qual. Números completos: [BENCHMARK.md](BENCHMARK.md).

| Data | Experimento | Resultado | Decisão |
| --- | --- | --- | --- |
| 31/12/2026 | Quantos shaders das amostras públicas um desmontador (SPIRV-Cross, SPIRV-Tools, DXC) teria para ler | 5 de 1.080, todos DirectX, de um projeto só; 1.069 em Oodle, 6 sem forma conhecida e nenhum SPIR-V | Nenhum integrado. **Corrigido no mesmo dia:** os 1.080 são peças, não shaders; ver a linha seguinte |
| 31/12/2026 | Causa dos 5 de 1.080: identificação, desmontador ou compactação | Compactação. O índice, que não é compactado, descreve 12.433 shaders em 1.076 grupos, 1.071 em Oodle | `pack-shaders` lê o índice: etapa, variantes e material (seção 23) |
| 31/12/2026 | Abrir o Oodle com o `kraken-decompressor` (PyPI) | Só lê um dos métodos; os 1.071 grupos de shaders usam outro, o Mermaid | Não usado. O `ooz` lê todos (seção 24) |
| 31/12/2026 | `oozextract`, que se declara MIT | É uma tradução do `ooz`, que é GPL-3.0; a licença é duvidosa | Não usado |
| 31/12/2026 | vkd3d do Ubuntu 24.04 para desmontar shaders SM5 | É de 2020 e não serve | Versão 1.19, compilada na máquina do teste |
| 31/12/2026 | Achar defeitos comparando a ampliação só com a textura original | 36 alarmes falsos em 116 | Comparar com uma ampliação comum: 2 em 116, e 0 em 128 de outro autor (seção 25) |
| 31/12/2026 | SwinIR (Apache-2.0) no lugar do Real-ESRGAN | Melhor que ele, e perto das regras, em texturas sem compressão. Em texturas já em BC1, como nos jogos, pior que as regras nos dois conjuntos | Não integrado (seção 26). Repetir só com texturas reais de um jogo ou com a placa de vídeo |
| 31/12/2026 | Gravar a textura pelo UnityPy (`set_image`) | Troca sem mudar mais nada, mas perde os dois menores mipmaps | O motor usa o UnityPy só para abrir e gravar o pacote; os blocos e níveis são dele (BENCHMARK 27 e 28) |
| 31/12/2026 | Classificador leve (floresta pequena) para o uso de uma textura | 84% contra 86% das regras, em texturas reais | Não integrado |
| 31/12/2026 | Movimentos pelo Blender a 24 quadros por segundo | Os picos de animações feitas a 30, 60 ou 120 se perdem | O motor diz quantos quadros cada movimento precisa (seção 31) |
| 31/12/2026 | Giros das *splines* do `.hkx`: zero em 2047 ou em 2049 | O PyNifly usa 2049; nos arquivos, 2047 aparece dez vezes mais que os vizinhos | 2047 (seção 32) |
| 31/12/2026 | Normais dos modelos da Unreal como o CUE4Parse as entrega | Arredondadas: só 54 de 182 modelos voltavam iguais | Vão as do próprio recurso: 190 de 190 (seção 30) |
| 31/12/2026 | Modelo do Skyrim pelo Blender, só com números para conferir | Os números fechavam com malhas giradas; só as imagens mostraram | Todo piloto de modelo compara imagens também (seção 21) |
| 31/12/2026 | Dar os inícios ao Ghidra sem antes dizer quais funções externas nunca retornam | No SQLite a análise foi de 182 para 347 s, com o conserto de cada chamada a `__stack_chk_fail` | Trampolins e lista de funções sem retorno vêm primeiro: 84 s (seção 16) |
| 31/12/2026 | Só rodar antes o analisador de funções sem retorno do Ghidra | Não mudou nada (338 s): nessa hora os trampolins ainda não são funções | Os trampolins viram funções antes |
| 31/12/2026 | Achar um VBF publicado por outros | Nenhum. Os `.vbf` do GitHub são de outros formatos (Volvo, Ford, VisualAge) | Só o FFXII do dono responde (TESTES_REAIS 6n) |
| 31/12/2026 | Ler o shader DXBC que aparece logo depois do começo de uma peça em Oodle | O começo parece inteiro, mas o resto está comprimido | A peça é só contada como shader em Oodle |
| 31/12/2026 | Importar textura PNG com o WolvenKit 9.1.1 no Linux | Recusa a imagem: a conversão dele só existe no Windows | O motor faz a textura, e o WolvenKit a confere no Windows do GitHub |
| 01/01/2027 | Achar um `.phyre` público com licença | Nenhum: os que existem são de jogos à venda. Um repositório com o PhyreEngine vazado não foi aberto | Arquivos nossos, e a conferência no FFXII do dono (TESTES_REAIS 6n) |
| 01/01/2027 | Segunda testemunha para esqueletos e movimentos do PhyreEngine, o ed8pkg2glb (MIT) | Rodado com autorização do dono, na versão fixa e isolado (`scripts/apart.py`): 115.794 conferências em 192 arquivos nossos, nenhuma diferença | Os testes ganharam o que jogos reais guardam e os nossos arquivos não tinham: classes do cabeçalho, campos ligados por número e ossos de cada parte como objetos (seção 34) |
| 01/01/2027 | Um material sozinho no mesmo campo em que outros objetos têm listas (`.phyre`) | O smbedit espera o número do passo; o ed8pkg2glb olha só o sinal. Os nossos arquivos de teste foram recusados por isso | O leitor aceita as duas formas; os testes gravam a que as duas leem igual (seção 34) |
| 01/01/2027 | Achar `.kf` públicos com licença | Mais de 400 repositórios. Há `.kf` em 12, quase todos sem licença; os do PyNifly derivam dos originais da Bethesda; os dois do PyFFI não têm movimento | O PyFFI (BSD) grava os arquivos de teste e lê os nossos (seção 31). Não repetir a busca sem um nome novo |
| 01/01/2027 | Achar clipes antigos (*Legacy*) da Unity, públicos e com licença | Seis, em dois projetos (MSCModLoader e AchievementCore). Todos só mudam transparência; nenhum move um objeto | Prova só com arquivos nossos (seção 28) |
| 01/01/2027 | Quadril de uma figura humana: aplicar o giro do corpo direto | 5,3° de erro contra o arquivo do autor. O giro é relativo ao que a figura guarda em repouso (`m_RootX`) | Corrigido: 0,00° a 0,04° |
| 01/01/2027 | Devolver um braço dobrado de lado, pesando a torção pelo quanto o cotovelo dobra | Até 44° errado | Pesar pelo quanto a torção muda o ângulo proibido |
| 01/01/2027 | Achar jogos públicos da Unreal 5.3 em diante, com licença e já empacotados | 1.269 repositórios vistos pela API; dezenas têm um jogo pronto em Releases (MIT) | Três servem de amostra (`-f only=unreal-acl`). Não repetir a busca: a lista está na seção 37 |
| 01/01/2027 | Comparar o `.dds` que o WolvenKit tira com os blocos guardados no jogo | Não serve: ele abre os blocos, vira a imagem e, sem compressão, entrega um nível só | Comparar pixel a pixel, com a imagem virada |
| 31/12/2026 | Dar ao Ghidra só os inícios das funções, sem as tabelas de saltos | Todas as funções achadas, mas a análise de saltos continuou em 310 s e as chamadas achadas caíram de 54 para 40% | Só vale junto com as tabelas (seção 16) |
| 31/12/2026 | Rodar a análise de saltos uma vez só, no fim | Não terminou em 430 s | Abandonado |
| 31/12/2026 | Dar ao Ghidra todos os destinos de todos os saltos de um interpretador (191 × 194) | Encheu 2 GB de memória do Java e parou | O primeiro salto leva a tabela, os repetidos levam um destino |
| 31/12/2026 | Criar funções a partir de toda tabela de endereços de código | 192 “funções” falsas dentro do laço do Python, e cada leitura até estourar o tempo | Endereços dentro de uma função com saltos sem destino não viram função |
| 31/12/2026 | angr 10.0.10 no lugar do Ghidra | Pior em 4 programas e de 1,5 a 3 vezes mais lento; só ele acertou 13 funções | Não integrado; candidato a segunda opinião (seção 16) |
| 31/12/2026 | Ler funções escolhidas no Ghidra sem nenhuma análise em volta | Pior: 18 de 31 funções do cJSON com o mesmo comportamento, contra 32 de 36 | Trocado por uma análise só em volta das escolhidas (28 de 35) |
| 31/12/2026 | rz-ghidra 0.9.0 no lugar do Ghidra | Mais leve, menos exato; caiu em 50 de 80 funções com DWARF | Não integrado (seção 15) |
| 31/12/2026 | Rizin 0.9.1 `aaa` como segunda opinião | Ajuda em ARM de 32 bits; em MIPS e PowerPC não. No PowerPC os dois concordaram em 137 inícios errados | Candidato, `second-reader-arm`. Concordância não é prova |
| 31/12/2026 | Pacote de evidências (`knowledge-pack`) pelo MCP | Não traz mais evidência pelos mesmos bytes | Não oferecido (seção 14) |
| 01/01/2027 | Mapas normais, de rugosidade e de altura feitos só da cor (PBRify) | Mais longe do mapa verdadeiro que um mapa liso ou um valor médio, em 27 e 25 de 30 materiais | Só como comando, com aviso; nenhum plano os usa (seção 39) |
| 01/01/2027 | Contar todo defeito apontado contra o método | O próprio original recebe os mesmos avisos em boa parte das texturas | Só conta o que o original não mostra (seção 38) |
| 01/01/2027 | Separar texturas por material só olhando a imagem (SigLIP 2, CLIP, DINOv2) | No aspecto de jogo antigo, 69% no melhor caso, contra 59% de responder sempre o mais comum. Metal e chão erram muito | Só como última voz, opcional, e só para pedra ou madeira com folga (seção 40) |
| 01/01/2027 | `auto` sem nenhum modelo de cor no computador | Caía no Lanczos sem avisar | Agora é recusado, com o motivo. Um método exato não é um remaster |
| 01/01/2027 | Dar a uma textura a categoria do único modelo que a usa | 22 de 38 certas em oito mods públicos; efeitos usam texturas de outras coisas | São precisos dois modelos de acordo: 30 de 32 (seção 41) |
