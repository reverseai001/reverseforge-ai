# Da leitura à modificação

Um fluxo completo, e não dezenas pela metade: descobrir o que é um arquivo dentro do pacote de um jogo, ver quem o usa, trocá-lo e receber um pacote novo já conferido. Atende ao pedido do dono de 31/12/2026, registrado na [issue #78](https://github.com/reverseai001/reverseforge-ai/issues/78).

## O fluxo
```bash
reverseforge pack-study JOGO.bsa                                  # o que há no pacote, e quem usa o quê. A segunda vez vem da memória
reverseforge pack-plan JOGO.bsa textures/a.dds --beside MOD.esp   # o que é este arquivo, quem o cita e como ele seria gravado
reverseforge pack-take JOGO.bsa "textures\a.dds" PASTA --authorized
reverseforge pack-edit JOGO.bsa NOVO.bsa --put textures/a.dds minha.png --mipmaps all --authorized
reverseforge pack-check NOVO.bsa.receipt.json --original JOGO.bsa # o resultado e o original ainda são os do recibo
```
- Uma PNG vira textura **no formato da antiga**, com o mesmo cabeçalho e o mesmo número de sRGB. Um arquivo pronto entra como está, desde que seja do mesmo tipo.
- `--only-changed` cria um pacote pequeno, só com o que mudou, para jogos que carregam vários.
- **O original nunca é alterado.** O resultado é sempre um arquivo novo, então voltar atrás é usar o antigo. Para pôr o resultado em um jogo vinculado, com backup e volta, o caminho é o mesmo dos outros mods (`modinstall.py`).

## O que é conferido antes de dizer que deu certo
1. O pacote novo é aberto de novo, como se viesse de outra pessoa, e o hash de cada nome é refeito.
2. O arquivo trocado tem o conteúdo pedido; **todos os outros** têm os mesmos bytes guardados que tinham.
3. O original continua com o mesmo SHA-256.
4. Se algo não bate, o resultado é apagado e o motivo aparece.

O recibo diz isso e também o que **não** foi conferido: se o jogo mostra o resultado, só o jogo aberto responde.

## O que cada formato suporta hoje
| Pacote | Lista | Extrai | Troca e regrava | Cria do zero | Testemunha de fora para a gravação | Em um motor aberto | Em jogo comercial |
| --- | --- | --- | --- | --- | --- | --- | --- |
| BSA 105 (Skyrim SE) | Sim | Sim | Sim | Sim | Três mods públicos refeitos **byte a byte**; o bsatool lê os 422 arquivos de um pacote nosso e só vê a troca | **OpenMW 0.48**: carregou o pacote e mostrou a troca | Não |
| BSA 103 e 104 | Sim | Sim (menos XMem) | Sim | Sim | Mods e testes públicos: igual, menos marcas do cabeçalho | Não | Não |
| BSA do Morrowind | Sim | Sim | Sim | Sim | Um arquivo do bsa-rs refeito byte a byte | Não | Não |
| BA2 1, 7, 8, 2 e 3 | Sim | Sim (menos PlayStation) | Sim | Só a versão 1 | Volta aos mesmos bytes quando não há compressão; divisão das texturas igual à dos pacotes públicos | Não | Não |
| VBF (FFX/X-2 e FFXII) | Sim | Sim | Sim, inteiro; ou só o que mudou, em **arquivos soltos** com as pastas do jogo (`--only-changed`, ou `graphics-plan --loose`) | Sim | Arquivos nossos; a lista do VBF real do FFXII foi lida pelo dono (89.415 entradas, 26 sem explicação) | Não | **Em parte:** o jogo mostrou texturas trocadas por fora, mas não um VBF regravado |
| PAK 3, 4, 5, 7, 8 e 11 (Unreal 4 e 5) | Sim | Sim; Oodle só com o `ooz` | **Só um pacote pequeno à parte**, sem compressão (`--only-changed`) | Sim | Idêntico ao do repak, **byte a byte**, nas seis versões | Não | Não |
| PAK de outras versões | Sim | Sim; Oodle só com o `ooz` | PAK 12 a 15: o pacote pequeno sai na versão 11. PAK 1, 2, 6, 9 e 10: **Não** | Não | O repak lista e extrai o pacote pequeno | Não | Não |
| UTOC (Unreal 4.25 a 6.0) | Sim | Sim; Oodle só com o `ooz` | **Só um pacote pequeno à parte** (`.utoc`, `.ucas` e `.pak`), sem compressão; cada arquivo com o tamanho que tinha, menos texturas da Unreal 5 | Não | O retoc confere o da 5.1 e o da 5.8; o CUE4Parse lê os três. Ainda sem o pacote de um motor para comparar na Unreal 4 | Não | Não |
| ARCHIVE (REDengine 4) | Sim | Sim; Oodle só com o `ooz` | Sim, inteiro ou só o que mudou (`--only-changed`), sem compressão | Sim | Oito mods públicos refeitos **byte a byte**; o WolvenKit lê tudo o que gravamos | Não | Não |
| UnityFS (Unity), com o UnityPy instalado | Sim | Texturas em DDS ou PNG, malhas e animações em GLB; o resto como está guardado | Texturas, malhas e animações | Não | O AssetStudio vê as 13 texturas e as 16 malhas trocadas como o motor | Não | Não |

| Recurso | Reconhece | Interpreta | Converte para editar | Volta ao formato |
| --- | --- | --- | --- | --- |
| Textura DDS: BC1, BC3, BC4, BC5, BC7, RGBA8 | Sim | Formato, tamanho, níveis | PNG | Sim |
| Textura DDS: outros formatos, cubo | Sim | Formato, tamanho, níveis | Não | Só um `.dds` pronto |
| Modelo NIF do Skyrim de 2011, do SE e do Fallout 4 (fluxos 83, 100, 130, 132 e 139) | Sim | Geometria, materiais, nós, pesos; o que não é conhecido fica byte a byte | GLB, com texturas (`pack-take --as glb`) | Sim. Com ossos também; cabeças do SE, só com os mesmos vértices |
| Modelo NIF do Morrowind, Oblivion, Fallout 76 e Starfield | Sim | Jogo, partes, texturas citadas | **Não** | Só um arquivo pronto |
| Modelo COLLADA e OpenSceneGraph | Sim | Texturas citadas | Já é texto | Entra como está |
| Plugin (`.esm`, `.esp`, `.omwaddon`) | Sim | Nomes de texturas e modelos nos registros sem compressão | Não | Não |
| Shader DXBC, DXIL e SPIR-V | Sim | Etapa e modelo | Não | Não |
| Biblioteca de shaders da Unreal 5 (UTOC) | Sim | Etapa de cada shader, grupos, tamanhos e **qual material usa quais** (`pack-shaders`), mesmo com o código em Oodle | Não | Não |
| Textura da Unreal 4 e 5, plana: BC1, BC3, BC4, BC5, BC7, BGRA8 e cinza de 8 bits (`G8`); só como DDS: BC2, BC6H, `G16`, `R16F` e `FloatRGBA` | Sim | Formato, tamanho e onde está cada nível, também no `.ubulk` | PNG ou DDS (`pack-take --as png`) | Sim, em um pacote pequeno (PAK ou UTOC). **Maior ou menor** (2, 4 vezes…) na Unreal 4 em PAK e na Unreal 5 em UTOC; no resto, o mesmo tamanho |
| Textura da Unity, plana: BC1, BC3, BC4, BC5, BC7 e 8 bits por canal | Sim | Formato, tamanho, níveis, uso nos materiais, normal com o x no alfa | PNG ou DDS | Sim, também maior, se nenhum sprite a recorta |
| Outras texturas da Unity (Crunch, ETC, ASTC, BC6H) | Sim | Igual | PNG ou DDS | Não |
| Malha da Unity (2017 ou mais nova; testada em 2019 e 2022) | Sim | Pontos, normais, UV, cores, partes, materiais, ossos e pesos | GLB, com texturas e esqueleto | Sim, com pesos. Vértices novos só com um material e sem formas ou canais a mais. A que estava compactada (*Mesh Compression*) volta na forma comum, maior |
| Animação da Unity (`AnimationClip`; testada de 2018 a 2022) | Sim | Lugar, giro e tamanho de cada objeto; o resto só contado | GLB, sem a malha | Sim, as curvas que já existem e com a mesma duração |
| Animação de figura humana da Unity (*Humanoid*), com a figura no mesmo pacote | Sim | Os ossos da figura, tirados dos músculos | GLB, sem a malha | Sim, o que os músculos permitem; o recibo diz o resto em graus |
| Material e outros objetos da Unity | Só o tipo e o nome; do material, as texturas | **Não** | Não | Não |
| Textura da Unreal em BC2 e BC6H | Sim | Igual | BC2: PNG ou DDS. BC6H: só DDS | Só um `.dds` pronto |
| Outras texturas da Unreal: virtual, cubo, volume, ASTC, ETC2, cinza, ponto flutuante | Sim | Formato e tamanho | **Não** | Não |
| Modelo da Unreal 4 e 5, com o CUE4Parse instalado; testado na 4.2x, 5.0, 5.1, 5.8 e 6.0 | Sim | Pontos, normais, UV, partes, níveis e ossos | GLB, sem as texturas | Sim, em um pacote pequeno: lugares, UV, normais e pesos dos **mesmos vértices**. Nanite: não |
| Material da Unreal 5 | Sim | Classe e dependências (5.3 ou mais nova) | **Não** | Não |
| Recurso da REDengine 4 (CR2W: `.mi`, `.ent`, `.app`, `.inkwidget` e outros) | Sim | Todos os campos, com nome e tipo | JSON (`--as json`) | Sim: valores mudados, novos e retirados; o resto fica como estava |
| Textura da REDengine 4 (`.xbm`), plana: BC1, BC3, BC4, BC5, BC7 e 8 bits | Sim | Formato, tamanho, níveis e uso nos materiais | PNG ou DDS | Sim, também maior |
| Modelo da REDengine 4 (`.mesh`) | Sim | Pontos, normais, UV, cores, partes, níveis, materiais, ossos e pesos | GLB, com texturas e esqueleto (a ordem dos ossos vem do `.rig` que tiver mais deles, no pacote ou num pacote ao lado; sem ele, ficam soltos, e isso é dito) | Sim: pontos, pesos pintados e, sem dados extras (`parameters`), vértices novos |
| Movimentos da REDengine 4 (`.anims`, um arquivo com vários) | Sim; a forma `animAnimationBufferSimd` não | Lugar, giro e tamanho de cada osso; o esqueleto vem do `.rig` do mesmo pacote | GLB, um arquivo com todos os movimentos | Sim; só as linhas mudadas são gravadas. Os números que não movem ossos ficam como estavam |
| Textura do PhyreEngine no Windows (`.dds.phyre`, de FFX/X-2 HD e FFXII): BC1 a BC5, BC7 e 8 bits | Sim | Formato, tamanho e níveis | PNG ou DDS, na posição em que o jogo a guarda (BC2, cinza e só alfa: DDS) | Sim, também maior. **Só testado com arquivos nossos** |
| Modelo do PhyreEngine no Windows (`.dae.phyre` e parentes) | Sim | Pontos, normais, UV, cores, partes, nós, ossos, pesos e texturas dos materiais | GLB, com texturas e esqueleto | Sim, também com outros vértices e faces. **Só testado com arquivos nossos** |
| Movimento do PhyreEngine (`PAnimationClip`) | Sim | Lugar, giro e tamanho; as outras curvas só contadas | GLB, com o modelo ou sozinho | Sim, também com outras chaves, dentro da duração que o movimento já tem. **Só testado com arquivos nossos** |
| Movimentos dentro de um NIF (portas, engrenagens, efeitos; Skyrim e Fallout 4) | Sim | Giro, lugar e tamanho de cada nó; sequências e avisos (*events*) | GLB, junto com o modelo | Sim. Só a lista que mudou é gravada |
| Animação de personagem do Skyrim, de 2011 e do SE (`.hkx`) | Sim | Todos os quadros, simples ou em *splines*, com os nomes dos ossos e os avisos | GLB, com o esqueleto se ele estiver no pacote | Sim, em quadros simples: o arquivo mudado fica maior |
| Animação de personagem do Fallout 4 (`.hkx`) | Sim | Todos os quadros, só em *splines* | GLB, com o esqueleto se ele estiver no pacote | Sim, em *splines*; o osso que ninguém mudou fica com os mesmos bytes |
| Movimento da Unreal (`AnimSequence`, 4.25 ou mais nova) na compactação própria da engine ou em ACL 2.0 e 2.1, com o CUE4Parse instalado; testado em jogos públicos da 5.0, 5.4 e 5.5 (na 5.8 o CUE4Parse não lê, e o GLB não sai) | Sim | Chaves de lugar, giro e tamanho de cada osso, quadros e duração | GLB com o esqueleto | Sim, em um pacote pequeno: os ossos que o movimento **já move**, no **mesmo tempo**. O arquivo pode ter outros objetos ao lado, e eles ficam como estão |
| Movimento em arquivo próprio do Fallout 3 e New Vegas (`.kf`) | Sim | Listas de chaves e curvas suaves de cada osso, avisos e ciclo | GLB, com o `skeleton.nif` se ele estiver no pacote | Sim. **Só testado com arquivos nossos e do PyFFI** |
| Comportamento (`.hkx`) | Só o tipo | **Não** | Não | Não |

“Suporte completo” só vale para uma linha com todas as colunas. **Hoje nenhuma tem a última coluna: nenhum jogo comercial foi testado.**

## O primeiro marco: de ponta a ponta, mostrado por um motor
![A grama do jogo aberto: sem pacote, com o pacote original, com a textura trocada e com o original de volta](images/pilot-openmw.webp)

*Em cima: sem nenhum pacote nosso, e com o pacote original. Embaixo: com a textura trocada, e com o original de volta.*

O jogo é o [Example Suite](https://gitlab.com/OpenMW/example-suite) do OpenMW, aberto e com recursos em CC0. O motor é o OpenMW 0.48 do Ubuntu, em uma máquina isolada do GitHub, sem placa de vídeo. `scripts/pilot-openmw.py`; resultado em `benchmarks/results/pilot-openmw-1.json`.

| Passo pedido | O que aconteceu |
| --- | --- |
| Identificar e consultar a memória | BSA 105, 422 arquivos; nada conhecido na primeira vez |
| Escolher como ler, analisar e achar dependências | O plugin `the_hub.omwaddon` cita a textura da grama |
| Extrair | O mesmo SHA-256 do arquivo de origem |
| Modificar | Cores de outono e os 11 níveis (mipmaps); o original só tinha 1 |
| Reconstruir e reempacotar | 1 de 422 arquivos mudou; nomes conferidos |
| Validar por fora | O `bsatool` lê os 422 e só acha diferença na textura trocada, com o conteúdo pedido |
| Validar em execução | 92,7% da imagem com a cor nova; 0% antes e 0% depois de voltar ao original |
| Repetir | Mesmo pacote: 0 arquivos abertos. Pacote trocado: 1 de 422 |
| Instalar e desfazer | `tests/test_repack.py` põe o pacote em um jogo de teste vinculado, com backup, e devolve o jogo igual |

- **Controle:** sem nenhum pacote nosso, 5,8% dos pontos já diferem do pacote original (a água se move). Com a troca, 91,8%.
- O motor não abriu parte dos modelos COLLADA **nem sem o nosso pacote**: é o leitor COLLADA dessa versão, e não a gravação.
- **O que isso não prova:** que o Skyrim aceita o pacote. O OpenMW lê o formato do Skyrim SE com código próprio.

## O jogo atualizou: levar a mudança para a versão nova
```
pack-carry MEU_MOD.bsa.receipt.json JOGO_NOVO.bsa
pack-carry MEU_MOD.bsa.receipt.json JOGO_NOVO.bsa --out MEU_MOD_2.bsa --authorized
```
O recibo guarda o SHA-256 de cada arquivo antes da troca. Sem `--out`, o motor só diz o que ainda serve; com ele, refaz a troca na versão nova e deixa outro recibo.

| Na versão nova, o arquivo | O que acontece |
| --- | --- |
| É o mesmo de antes da troca | A mudança entra de novo |
| Foi mudado pela atualização, sumiu ou não pode ser lido | Nada é gravado, e o arquivo é citado: pôr o seu por cima apagaria a correção do jogo. `--leave-changed` segue só com os outros |
| É parte de uma textura da Unreal cuja outra parte mudou | A textura inteira fica de fora |

O pacote do mod precisa estar ao lado do recibo, porque é dele que sai o conteúdo. Medido em 32 pacotes públicos com versões novas feitas por nós: BENCHMARK 20.

## Uma segunda testemunha, se você tiver uma
`pack-check RECIBO --witness` (ou `pack-check PACOTE --witness`) pede a outro programa que abra o mesmo pacote: o `repak` para PAK até a versão 12 e o `bsatool`, do OpenMW, para BSA. Ele compara a lista inteira e o conteúdo de até 20 arquivos, os trocados primeiro. Se o programa estiver fora do PATH, diga onde: `--witness CAMINHO`.

- Sem o programa, nada muda, e a resposta diz que ele não foi achado. O ReverseForge não traz nem baixa nenhum dos dois.
- Uma diferença aparece com o nome do arquivo. Ela diz que um dos dois está errado, **não qual**.
- Com o bsatool de verdade, no piloto do GitHub: 422 arquivos nas duas listas e 20 de 20 conteúdos iguais.
- Com o repak de verdade: os 13 PAKs públicos que ele abre (dois da versão 11 e onze da 12) dão a mesma lista, e os 100 conteúdos comparados são iguais. Os onze da versão 15, que ele não abre, aparecem como “cannot read it”, não como erro nosso.

## Unreal: o pacote pequeno
`pack-edit JOGO.pak --put CAMINHO ARQUIVO --only-changed` grava só os arquivos trocados, com a mesma raiz do original. O nome do arquivo novo precisa terminar em `_P`: é assim que a Unreal dá a ele prioridade sobre o pacote do jogo. O original não é tocado, e desfazer é tirar o arquivo novo da pasta.

- **O que foi mostrado:** o repak lista e extrai os mesmos arquivos em 23 pacotes públicos (`benchmarks/results/packs-2.json`).
- **O que não foi mostrado:** nenhum jogo da Unreal carregou um pacote destes. Um jogo que exige assinatura (`.sig`) ou índice criptografado recusa o pacote, e isso não é contornado. Se o jogo guarda o arquivo em um UTOC, faça o pacote pequeno a partir desse `.utoc`: o PAK pode não valer sobre ele.

### Trocar uma textura da Unreal
```
pack-plan JOGO.pak CAMINHO/T_Parede.uasset
pack-take JOGO.pak CAMINHO/T_Parede.uasset PASTA --as png --authorized
pack-edit JOGO.pak Meu_mod_P.pak --put CAMINHO/T_Parede.uasset nova.png --only-changed --authorized
```
Com a mesma largura e altura, o motor grava os pontos novos nos mesmos lugares do `.uexp` e do `.ubulk`, e leva junto o `.uasset`, sem mudar nenhuma tabela dele.

**Outro tamanho, na Unreal 4 (PAK) e na Unreal 5 (UTOC):** a imagem pode ser 2, 4 ou mais vezes maior ou menor. O motor refaz os níveis, os lugares e os tamanhos gravados no arquivo, e o relê antes de entregar. Um pedido em palavras faz isso para várias texturas: `graphics-plan JOGO.pak "texturas do fundo 2x" trabalho --authorized`, e depois `graphics-run`. Sai `ReverseForge_P.pak`, ou os três arquivos de um contêiner, que vão **ao lado** do pacote do jogo. Um arquivo com mais do que a textura é recusado, com o motivo. O jogo pode ter um limite de tamanho por grupo de texturas; nesse caso ele mostra um nível menor, e o motor não vê isso de fora.

- **Como ele sabe onde estão os pontos:** a sequência dos níveis precisa fechar do primeiro ao último de um só jeito, com cada medida no lugar e o `.ubulk` usado até o último byte. Se não fecha, a textura é recusada.
- **Medido** (`scripts/pilot-unreal-textures.py`, BENCHMARK 20 e 35): 711 das 837 texturas legíveis das amostras públicas, entre elas 623 de dois jogos da Unreal 4. As outras são recusadas com o motivo.
- **Falta:** nenhum jogo mostrou uma textura trocada assim. De um UTOC a textura também volta, no pacote pequeno abaixo.

### Trocar um modelo da Unreal
```
pack-take JOGO.utoc CAMINHO/SM_Balde.uasset PASTA --as glb --authorized
pack-edit JOGO.utoc Meu_mod_P.utoc --put CAMINHO/SM_Balde.uasset PASTA/SM_Balde.glb --only-changed --authorized
```
Precisa do CUE4Parse, como na leitura ([PACOTES.md](PACOTES.md)). Saem três arquivos, que andam juntos: `.utoc`, `.ucas` e `.pak`. Para desfazer, tire os três da pasta.

- **Muda:** o lugar, a UV e a normal dos vértices que já existem, e o tamanho gravado no recurso. Em um modelo com ossos, também os pesos, entre os ossos que aquela parte já usa. No Blender, exporte com *Data, Mesh, Attributes* ligado.
- **Não muda:** a forma usada nas colisões, as sombras suaves de longe, as cores dos vértices e os outros níveis de detalhe. A resposta diz isso.
- **Recusado, com o motivo:** Nanite, vértices ou faces novos, esqueleto em outra pose, contêiner cifrado.
- **Medido** (BENCHMARK 30): 190 dos 192 modelos de um projeto público; os pesos, em três modelos (BENCHMARK 37). **Nenhum motor da Unreal carregou um pacote destes ainda.**

## Modelos: do pacote ao Blender e de volta
```
mkdir pasta
reverseforge pack-take jogo.bsa meshes/item.nif pasta --as glb --textures texturas.bsa --authorized
# edite pasta/item.glb no Blender e exporte como GLB
reverseforge pack-edit jogo.bsa novo.bsa --put meshes/item.nif pasta/item.glb --authorized
```
- **A forma aberta é o glTF** (`gltf.py`), que não sabe nada de jogo nenhum. `nif.py` é o primeiro leitor; outro formato entrega as mesmas listas.
- **Na volta só muda o que você mudou.** As partes que o leitor não conhece (física, marcadores, cores e luzes que mudam com o tempo) ficam byte a byte. Um `.glb` sem mudança devolve o mesmo arquivo.
- **Recusado, com o motivo:** esqueleto em outra pose, objeto espelhado, osso que a peça não tinha, vértice sem peso e vértices novos em uma cabeça do Skyrim SE. A física não acompanha a forma nova.
- **Armaduras e roupas:** vértices e faces podem mudar. Exporte com o esqueleto e dê peso a cada vértice novo. Cada face nova entra na parte do corpo (no Fallout 4, no segmento) da face antiga mais próxima. **Se uma peça do Skyrim tem dois arquivos, `_0` e `_1`, mude os dois igual:** o jogo mistura um com o outro, ponto a ponto.
- **Medido** (BENCHMARK 21): 48 modelos, 122 idas e voltas pelo Blender 4.0.2, conferidas pelo Nifly, um leitor independente. **Nenhum jogo nem motor mostrou ainda um modelo mudado assim.**

### Movimentos: portas, efeitos e personagens
Os mesmos dois comandos servem. Um `.nif` com movimentos já sai com eles no `.glb`, uma animação para cada sequência (`Open`, `Close`). Um `.hkx` de personagem sai com o esqueleto, se o `skeleton.hkx` estiver no mesmo pacote.

1. A resposta do `pack-take` diz `frames_each_second`. **Ponha esse número no Blender antes de importar** (*Output Properties, Frame Rate*). O padrão dele é 24, e os picos de um movimento feito a 30 ou 60 se perdem entre dois quadros.
2. Mude as animações e exporte com elas. Não troque os nomes dos objetos nem dos ossos.
3. `pack-edit` compara cada curva com a antiga e grava só as que mudaram.

- **Não vira mudança:** a pose que o Blender mostrava ao exportar, e o giro de uma peça que encolheu até sumir.
- **Não entra, e a resposta diz:** movimento em uma peça que não tinha lista para ele, uma animação nova e tamanhos diferentes por eixo.
- **Mais longo:** o tempo novo é gravado. No Skyrim, a duração de alguns movimentos de personagem também fica em listas à parte, que não mudam aqui.
- **Unity:** uma animação (`AnimationClip/…`) sai com os objetos que ela move, sem as malhas. Lugar, giro e tamanho voltam; cores, interruptores e scripts ficam como estão.
- **Medido** (BENCHMARK 28, 31 e 32): 85 modelos, 139 animações públicas e 84 clipes da Unity. **Nenhum jogo mostrou um movimento mudado.**

## Para que serve cada textura
`texture-purpose` diz se uma imagem é cor, normal, rugosidade, canais juntos e outras, e o tratamento que pede. O material que a usa é a resposta; formato, pixels e nomes são só indícios, com peso. `texture-learn` aprende os hábitos de nomes de um projeto cujos materiais dão a resposta, e outro projeto aproveita sem ter nenhum arquivo igual. Vale também para um `.bsa` ou `.ba2` com modelos, e o `graphics-plan` aprende sozinho com os pacotes que lê. `texture-forget` desfaz. Medidas: BENCHMARK 22.

## Shaders: por que quase nenhum se abria
Os “1.080 shaders” eram **peças**, e quase todas são grupos com vários shaders. A causa medida é a compactação, e não o desmontador nem a identificação:

| Pergunta | Resposta medida no projeto público AutonomousExcavator (Unreal 5) |
| --- | --- |
| Quantos shaders há de verdade? | **12.433**, em 1.076 grupos, para DirectX 11 (SM5) e 12 (SM6) |
| Quantos grupos estão abertos? | 5. Os outros 1.071 estão compactados em Oodle, no método Mermaid |
| O que se sabe sem abrir? | A etapa de todos: na maioria pixel, compute e vertex; poucos de geometry, mesh e ray tracing |
| De quem são? | Os 5.361 da parte do projeto pertencem a 133 materiais, mapas e outros arquivos, todos com nome. Os 7.072 globais são do motor e não têm material |

`pack-shaders` mostra isso. Com o `ooz` instalado ([PACOTES.md](PACOTES.md)), `pack-shaders jogo.utoc --take PASTA --find MATERIAL --authorized` escreve os shaders de um material em arquivos, prontos para o `dxc` (SM6) ou o `vkd3d-compiler` (SM5).

**A prova da causa** (`scripts/pilot-shaders.py`, `benchmarks/results/shaders-2.json`), em uma máquina do GitHub:

| Hipótese | O que foi feito | Resultado |
| --- | --- | --- |
| A identificação falha | 12 shaders nossos, de DXC, vkd3d 1.19 e glslang, com etapa conhecida | 12 de 12 reconhecidos, com a etapa certa |
| Os desmontadores falham | Os mesmos 12 | 12 de 12 desmontados |
| **A compactação esconde o código** | Os grupos do projeto público abertos pelo `ooz` | **1.076 de 1.076 grupos; 12.433 de 12.433 shaders reconhecidos, todos com a etapa que o índice diz** |
| O código da Unreal é diferente | 240 sorteados, no `dxc` e no `vkd3d-compiler` | 240 desmontados; em 219 aparecem texturas ou buffers |

**Limites:** é um projeto só, para DirectX. Um desmonte mostra em que posição o shader lê uma textura, e não o nome dela. Nenhum shader foi modificado, e nenhuma modernização de shader é prometida.

## De um pedido em palavras a um pacote conferido
```bash
$rf graphics-plan mod.bsa "deixe as texturas de parede 2x com ia" trabalho --authorized   # só planeja; trabalho é uma pasta nova
$rf graphics-run trabalho --authorized                                                    # faz, confere e registra; retoma se parou
$rf graphics-plan mod.bsa "texturas 2x" outro --put meshes/casa/porta.nif porta.glb --authorized   # e o modelo que você mudou, no mesmo pacote
$rf graphics-show trabalho                                                                # em que passo está
```
São 13 passos, e o plano mostra qual parte do motor faz cada um: identificar a tecnologia; consultar a memória; ver os recursos; achar quem usa quem; decidir o que é possível; escolher o método; planejar; tirar as texturas; ampliar; regravar; conferir; preparar a instalação e a volta; guardar o que se aprendeu.

- **O que faz hoje:** texturas 2 ou 4 vezes maiores, em BSA, BA2, VBF, pacotes da Unity, PAK da Unreal 4 e UTOC da Unreal 5 (nos dois últimos, um pacote pequeno ao lado), no mesmo formato e com mipmaps. O uso de cada textura vem do modelo que a cita. Modelos em outro pacote entram com `--beside`.
- **O que você mudou entra junto (`--put`):** um modelo ou movimento em `.glb`, que saiu com `pack-take --as glb` e voltou do Blender, uma imagem ou um arquivo pronto. O plano testa cada um antes de qualquer trabalho e recusa o que não serve; uma imagem recebe o tratamento do uso que o material dela diz; no fim, cada um precisa estar no pacote com os bytes do plano. Sem um pedido de tamanho ou de texturas, só esses arquivos mudam.
- **O que não faz, e diz:** iluminação, sombras, shaders, melhorar sozinho modelos e animações, DLSS, FSR ou XeSS e mudança de motor. Para cada um, o plano dá o motivo e outro caminho.
- **O pedido é lido por palavras fixas**, sem IA e sem tokens. Se nada for entendido, ele diz.
- **Fica de fora, com o motivo:** interface, cube maps, formatos que o motor não grava e o que passaria do tamanho máximo.
- **Nada vai para o jogo.** O pacote novo fica na pasta, com o recibo, os passos para instalar e os passos para voltar.

**Provado:** um mod público do Skyrim SE com quatro texturas, do pedido ao pacote conferido, pelas regras e sem o modelo de IA. **Não provado:** nenhum jogo mostrou o resultado, e o caminho com IA dentro deste fluxo só foi testado por partes.

## O especialista: um passo simples por vez
Para quem não conhece as ferramentas. A pessoa diz qual é o jogo e o que quer; o motor faz o que dá para fazer sozinho e pede um passo de cada vez, em português (`specialist.py`).
```bash
reverseforge specialist-start "C:\caminho\do\jogo" "texturas do chão 2x" C:\meu-caso --authorized
reverseforge specialist-go C:\meu-caso --authorized      # faz tudo até precisar de você; `next.say` diz o que fazer
reverseforge specialist-tell C:\meu-caso yes             # você viu a mudança no jogo? yes ou no
```
- **O que ele faz sozinho:** reconhece a engine, a versão e os pacotes; consulta a memória, inclusive o que já deu certo ou errado em outros jogos com o mesmo tipo de pacote; escolhe o pacote pelos nomes; tira modelos, movimentos e imagens para o editor; planeja, guarda o original, faz o pacote novo e o confere.
- **O que ele pede a você:** escolher o arquivo quando há muitos, mudar no editor, copiar o resultado para o jogo e dizer se apareceu. Ele não acredita na palavra: olha o hash do arquivo editado e do que está no jogo. Só “vi no jogo” vem de você.
- **O jogo nunca é escrito pelo motor.** No Skyrim o resultado são arquivos soltos, que o jogo lê antes do pacote: nada é substituído, e voltar é apagar. Na Unreal é um pacote pequeno ao lado. Nos outros, a cópia do pacote antigo fica no caso.
- **O que não dá é dito com o motivo** e com o que as pessoas usam no lugar. Em um jogo com programa antitrapaça ele não muda nada.
- **O caso é um arquivo** (`case.json`): outro agente, ou outro dia, continua dele. Para a memória do motor vai só o tipo do pacote e se deu certo, sem nome nem caminho.
- **Medido** em três jogos públicos da Unreal, 4.7, 4.2x e 5.1, até o passo “olhe no jogo” (BENCHMARK 35). Os do Skyrim e de outras engines foram jogos montados pelos testes.
- **Se o pedido cita algo que nenhum arquivo tem no nome,** ele diz isso, e não muda todos no lugar.
- **Limites:** nenhuma pessoa viu ainda uma mudança dele em um jogo. Ainda sem tela no Studio. Pelo MCP um agente não conduz um caso; a pergunta `state` com o pedido já lhe diz o caminho no jogo vinculado (qual pacote, quantos arquivos e qual tarefa pedir), sem ferramenta nova ([TOKENS.md](TOKENS.md)).

## Pelos agentes e pela fila
Três tipos de tarefa fechada fazem o mesmo que os comandos. Nenhum executa texto nem comando:

- **`package-study`**: um pacote importado e, se houver, os plugins que o citam. Dá `study.json` e, com `take`, cópias de até 20 arquivos de dentro dele.
- **`package-change`**: o pacote e os arquivos novos. `put` diz qual arquivo vai para qual caminho; `only_changed` faz o pacote pequeno. Dá o pacote novo e o recibo.

- **`package-graphics`**: o fluxo acima. No Studio: **Texturas IA**, **Pacote de jogo**. A primeira tarefa só mostra o plano, com os 13 passos, o que não será feito e por quê; **Fazer o pacote novo** cria a segunda. O resultado traz os passos para instalar e para voltar atrás, e lembra que nenhum jogo foi aberto. Um pacote da Unity só entra na fila de um computador com o UnityPy. `wish` é o pedido; sem `change`, sai só o plano, em `graphics.json`. Com mais de um pacote, `package` diz qual muda. `put` junta os arquivos que a pessoa mudou, como em `package-change`; no Studio, **Arquivos que você mudou**.

Um agente só pode pedir o tipo que o dono liberou para o projeto. O resultado fica na pasta da tarefa: **colocar no jogo continua sendo um passo do dono**, com cópia de segurança e volta. Um `.utoc` entra junto com o `.ucas` de mesmo nome (e os `_s1.ucas`…, se houver): cada um é importado, e a tarefa os junta de novo. Sem o `.ucas` ela nem entra na fila, e diz qual falta. O resultado são três arquivos, que vão juntos para a pasta do jogo.

## A memória dos pacotes
Antes de ler, `studies.py` pergunta o que já se sabe. Cada arquivo é reconhecido pelo SHA-256 do que está **guardado** no pacote; nada é descompactado só para descobrir que é igual.

- O mesmo pacote: nada é aberto. Uma versão nova: só o que mudou. Outro mod com arquivos em comum: só os dele.
- A resposta diz de onde veio (`from_memory`) e com qual pacote anterior este se parece (`near`). Se nenhum byte é igual, por exemplo porque foi comprimido de outro jeito, ele procura pelos nomes e diz que é só por eles (`names only`).
- Se o motor passa a dizer algo diferente sobre os mesmos bytes, o número `assets.ANALYSIS` sobe e as respostas antigas deixam de valer. Uma leitura que parou no limite nunca é guardada como inteira.
- **Privado:** `memory/studies.db` guarda nomes de dentro dos pacotes, fica neste computador e não entra em exportação. Para a memória geral vai só o que vale para o tipo de pacote (“pacotes BSA 105 trazem texturas BC7”), como inferência, sem nome nem hash.
- Cada troca, certa ou recusada, fica registrada com o motivo, e `pack-plan` mostra isso antes da próxima.

Medidas: [BENCHMARK.md](BENCHMARK.md), seção 20.

## Ferramentas gráficas: o que fazer com cada uma
| Ferramenta | Licença | Decisão | Por quê |
| --- | --- | --- | --- |
| OpenMW e bsatool | GPL-3.0 | **Usadas agora**, como processo separado, só no teste do GitHub | Motor aberto que carrega BSA: é a única prova em execução que não depende do dono |
| repak e retoc | MIT/Apache-2.0 e MIT | Testemunhas de PAK e UTOC | Usadas na leitura (os dois) e na gravação de PAK (repak) |
| WolvenKit | GPL-3.0 | Só testemunha, no teste do GitHub | No Linux não converte texturas, e cada chamada leva cerca de 8 s. O motor lê e grava sem ele |
| SPIRV-Cross, SPIRV-Tools, DXC | Apache-2.0, Apache-2.0 e NCSA | Programas à parte, usados por você | Funcionam: 12 de 12 shaders nossos e 240 de 240 de um projeto público. O que faltava era abrir o Oodle e tirar cada shader do grupo; `pack-shaders --take` faz isso |
| vkd3d (`vkd3d-compiler`) | LGPL-2.1 ou mais nova | Programa à parte | Lê o DirectX 11 (SM5), que o DXC não lê. Use a versão 1.19 ou perto dela; a do Ubuntu 24.04 é de 2020 e não serve |
| RenderDoc | MIT | Depois, com aprovação a cada execução | Responde qual textura o quadro usa de verdade; precisa do jogo aberto |
| AssetRipper e UABEA | GPL-3.0 e MIT | Referência para a Unity | Entram com o piloto da Unity |
| CUE4Parse | Apache-2.0 | Opcional, à parte | Lê os modelos da Unreal; o motor confere e grava |
| FModel | GPL-3.0 | Referência | Janela para pessoas; usa o CUE4Parse por dentro |
| Nifly e PyNifly | GPL-3.0 | Só testemunhas, no teste do GitHub | Outro leitor de `.nif` e de `.hkx`; nada do código deles está no motor |
| serde-hkx | MIT ou Apache-2.0 | Só testemunha | Lê todas as classes de um `.hkx`, mas não abre os quadros |
| Kit da Havok | Fechado | **Não** | Sem licença que permita usar; o motor lê e grava sem ele |
| Noesis | Fechada | Só referência manual | Sem licença que permita integrar |

Versões, endereços e critérios: [INTEGRACOES.md](INTEGRACOES.md).
