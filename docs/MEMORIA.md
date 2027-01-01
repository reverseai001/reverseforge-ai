# Memória técnica permanente

O que o ReverseForge aprende fica com ele, e não com um agente, uma conversa ou um provedor de IA. Nenhum modelo é treinado. Atende à seção 3 da [issue #78](https://github.com/reverseai001/reverseforge-ai/issues/78).

## Três níveis, cada um em um lugar só
| Nível | O que guarda | Onde fica | Quem escreve |
| --- | --- | --- | --- |
| 1. Projeto | Funções, estruturas, chamadas, descobertas, erros e correções de um programa | Índice (`private/knowledge/`), notas (`notes.py`), comparação de versões (`private/versions/`) | As tarefas; agentes propõem, uma pessoa aceita |
| 2. Tecnologia | O que vale para um formato, uma engine, uma biblioteca | `memory/engine.db`, na pasta do ReverseForge | Pessoas e agentes, sempre com evidência |
| 3. Motor | Qual ferramenta serviu para quê, com que ajuste, e onde falhou; tempo e memória de cada análise | O mesmo arquivo | Pessoas, agentes e, sozinhas, as tarefas |

Os fatos gerais que já foram medidos vêm com o programa, em `reverseforge/memory_facts.json`. Uma versão nova troca os dela e não toca nos seus. As bases antigas continuam como estavam.

## Quando um fato é confirmado
O estado sai da evidência, não da quantidade de vezes que algo foi dito.

| Estado | O que exige |
| --- | --- |
| Confirmado (`confirmed`) | Uma medida, uma fonte oficial ou uma pessoa |
| Inferido (`inferred`) | Foi visto uma vez |
| Hipótese (`hypothesis`) | Alguém só disse, mesmo que muitas vezes |
| Contraditório (`contradicted`) | Há evidência contra. Os dois lados ficam guardados |
| Obsoleto (`obsolete`) | Não vale mais, por exemplo em uma versão nova. Continua legível, com o motivo e o que entrou no lugar |

Cada fato guarda origem, evidência, ferramenta e versão, hash quando há arquivo público, para que casos vale, data e histórico. O mesmo fato dito de novo só ganha mais uma evidência. Um agente não pode dizer que uma pessoa confirmou.

## Privacidade
A memória é de todos os projetos. Por isso ela recusa caminhos do computador e endereços de e-mail, e as medidas de análise guardam tamanho, formato e tempo, mas não nome, hash nem caminho do programa. **O programa não reconhece sozinho um segredo escrito em palavras comuns:** o que é de um jogo seu vai nas notas do projeto.

## Consulta automática
1. **Antes de uma leitura pedida por um agente** (`job_submit`): se o mesmo arquivo já foi lido inteiro pela mesma ferramenta e versão, a resposta diz onde está e nenhuma tarefa é criada. Senão, vem junto o que se espera de tempo e memória, pelas análises parecidas deste computador, e os fatos confirmados para aquele caso.
2. **Ao escolher ferramentas** (`state` com um desejo): até três fatos sobre as tecnologias citadas.
3. **Ao abrir uma função** (`show`): se ela é a mesma de uma versão anterior, a resposta aponta para lá.
4. **Depois de cada leitura**: tempo, memória, resultado e motivo da falha entram sozinhos.
5. **Antes de ler um pacote de jogo** (`pack-study`, `pack-plan`, `pack-edit`): o que já se sabe de cada arquivo, pelo hash do que está guardado, vem de `memory/studies.db`. Só o resto é aberto. Esse arquivo é privado: tem nomes de dentro dos pacotes e não entra em exportação. Detalhes em [MODIFICACAO.md](MODIFICACAO.md).

Se a memória não puder ser lida, tudo funciona como antes, sem ela.

## Aprender em um projeto e usar em outro
Guardar uma resposta para não ler o mesmo arquivo duas vezes é cache. Aprender é acertar em um arquivo que nunca foi visto. O primeiro caso medido são as texturas: quando os materiais de um projeto dizem para que cada imagem serve, `texture-learn` guarda **quais palavras do fim do nome acompanham cada uso**, com contagens por origem, sem nome de arquivo, de jogo nem hash.

- **Medido em nove projetos públicos, cada um julgado só com o que os outros ensinaram:** o tratamento certo subiu de 75% para 82% das 2.810 texturas; quando ele responde, acerta 99% (BENCHMARK 22).
- **Medido em mods de sete autores, cada um julgado só com os outros:** de 77% para 96% das 459 texturas sem nome repetido, com um erro nos dois casos. O que ajuda é um hábito da engine: nos mods da Bethesda, o nome sem final é a cor.
- **Nunca passa por cima do material:** um hábito é “provável”, o material é “certo”.
- **Corrigir:** `texture-forget` tira uma origem inteira. `memory-export` e `memory-import` levam os hábitos junto.
- **Modelos, movimentos e imagens postos de volta** (desde 01/01/2027): cada mudança feita em um pacote ensina o próximo jogo com o mesmo tipo de pacote: quantas deram certo, quantas com vértices novos, quantas foram recusadas e as três últimas razões. Aparece antes do trabalho, como `earlier_changes`, em `pack-plan`, `graphics-plan` e no especialista. Nomes de arquivo, peça e osso saem das razões. Uma recusa anterior é um aviso, não uma proibição. Provado com dois pacotes nossos sem arquivo em comum; ainda não com jogos.
- **Métodos de ampliar texturas** (desde 01/01/2027): cada comparação terminada guarda método, escala, formato, família do material (pedra, madeira, tecido, metal, chão), números e tempo, sem nome nem caminho. A partir de quatro texturas do mesmo caso, `texture-advice` passa a usar o que foi medido neste computador, e não mais os materiais públicos. A sua escolha entre os métodos é guardada à parte, porque é a única palavra sobre gosto.
- **O que uma textura mostra** (desde 01/01/2027): uma correção sua fica guardada pela soma da imagem e vale como certeza para os **mesmos bytes** em qualquer projeto. Em pastas parecidas do mesmo jogo é só uma dica, depois de três texturas sem nenhuma contrária. Nunca vira regra para outro jogo; `--only-here` não guarda nada. Uso: [TEXTURE_PACKS.md](TEXTURE_PACKS.md).
- **Cada conselho diz de onde vem:** *confirmado* (medido aqui), *deduzido* (materiais públicos do mesmo caso) ou *hipótese* (o caso medido mais perto). Nada passa de um para outro sem medida.
- **Limite:** nos hábitos, só nomes de texturas, por enquanto. Estruturas e formatos são a tarefa `memory-similar`.

## Comandos
```
reverseforge memory-look "ghidra switch" --for tool=ghidra --for size=8000000
reverseforge memory-show K-…
reverseforge memory-add technology "VBF" "O cabeçalho termina com um MD5" --for format=VBF --evidence source --ref "página oficial" --by agent:claude
reverseforge memory-weigh K-… --evidence measured --ref "teste X" --against
reverseforge memory-retire K-… "mudou na versão 2" --replaced-by K-…
reverseforge memory-status
reverseforge memory-export memoria.json      # levar para outro computador
reverseforge memory-import memoria.json      # juntar: nada é apagado, e o que difere é mostrado
```

## Versão nova de um programa
`versions.py` compara os dois arquivos em segundos, antes de qualquer análise. Uma função só é “a mesma” quando as instruções são iguais e cada endereço dentro dela leva ao mesmo lugar: a função equivalente, o mesmo texto, a mesma tabela, os mesmos dados. **Nenhum endereço é reaproveitado pelo número.** Na dúvida, a função conta como mudada. Medidas: [BENCHMARK.md](BENCHMARK.md), seção 17.

A tarefa `map` com `since` (id do arquivo antigo) e `deepen: auto` manda ao Ghidra só o que mudou. Limite: ela não vê o que muda só em dados além dos primeiros 4 KB de cada lugar, nem para onde aponta um ponteiro que o sistema preenche.

## O que falta
- Tela no Studio para ver e corrigir a memória.
- Fichas completas por tecnologia (`tech-knowledge`): entram com os pilotos da Etapa C.
- O pacote de passagem entre a nuvem e o computador do dono (`hybrid-handoff`).
