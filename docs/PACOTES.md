# Pacotes de jogos

Listar o que há em um pacote, sem extrair nem executar, e copiar **um** arquivo de cada vez para uma pasta sua. O pacote só é lido.

```bash
reverseforge pack-list JOGO.pak --find Textures --limit 20   # resposta curta; --hash lê o conteúdo e dá o SHA-256
reverseforge pack-take JOGO.pak "Caminho/arquivo.uasset" PASTA --authorized
```
No Studio, um pacote do projeto mostra a mesma lista em **Ver o que há dentro**.

| Formato | Onde aparece | Lista | Conteúdo |
| --- | --- | --- | --- |
| VBF | FFX/X-2 HD e FFXII The Zodiac Age | Sim | Sim |
| PAK, versões 1 a 11 | Unreal Engine 4 e 5 | Sim | Sem compressão, Zlib e Gzip. Oodle, Zstd e LZ4 só aparecem com o nome da compressão |
| UTOC com UCAS, versões 1 a 8 | Unreal Engine 4.25 ou mais nova | Sim | Igual ao PAK. O `.ucas` precisa estar ao lado do `.utoc` |
| ARCHIVE, versão 12 | Cyberpunk 2077 (REDengine 4) | Sim; o nome só existe se o autor o deixou | Só o que não está em Oodle |

## O que a lista diz e o que não diz
- `count` e `bytes` são sempre do pacote inteiro. `partial: true` avisa que a lista mostrada foi cortada; `types` resume o resto por extensão.
- Só um arquivo com SHA-256 foi lido até o fim. `damaged`, `unsupported`, `password`, `deleted` e `elsewhere` dizem por que outro não foi.
- **Criptografia:** o motor informa que existe e para. Ele não pede, não procura e não aceita chave.
- `header_agrees` compara o índice com a soma guardada no pacote (VBF e PAK). UTOC e ARCHIVE não têm uma soma que o leitor confira.
- No UTOC o conteúdo está na forma que o jogo carrega, e não no `.uasset` do editor.

## Como foi conferido
Nenhum jogo foi usado. Os arquivos são nossos.

| Formato | Quem escreveu o pacote | Resultado |
| --- | --- | --- |
| PAK | repak 0.2.3, 12 versões, com e sem compressão (`scripts/pilot-packs.py`, `packs-1.json`) | Lista igual à do repak em todos; conteúdo igual em todos os que o leitor abre; nenhum conteúdo errado |
| UTOC | retoc 0.1.5, 8 versões (`scripts/pilot-containers.py`, `containers-1.json`) | 1.504 nomes e conteúdos iguais em cada uma, e a peça sem nome aparece como sem nome |
| ARCHIVE | WolvenKit 9.1.1 no Linux, com arquivos CR2W feitos de JSON nosso | O WolvenKit devolve os mesmos bytes; nosso leitor lista os mesmos caminhos |
| VBF | O próprio teste, pelo formato que o vbf-fs documenta | Lido por inteiro. **Falta outra testemunha:** só um VBF verdadeiro responde |

`tests/test_packs.py` também altera bytes dos índices ao acaso: a resposta é uma lista ou um erro claro, nunca um conteúdo errado.

- O repak grava um índice quebrado quando comprime um arquivo vazio, e ele mesmo não o lê de volta. Nosso leitor também recusa.
- O WolvenKit não importou textura PNG no Linux. Isso fica para o Windows.
- **Ferramentas externas:** repak (Apache-2.0 ou MIT), retoc (MIT) e WolvenKit (GPL-3.0) rodaram como programas separados. Nada delas foi copiado nem é distribuído. O formato PAK/UTOC foi estudado no código do repak e do retoc; o ARCHIVE, nos bytes de arquivos nossos.

## Um formato novo
Um módulo com a classe `Pack` (`rows`, `pieces`, `about`, `agrees`), uma linha em `PACKS` de `inside.py` e uma em `identify.py`. Lista, limites, exportação, comandos e Studio são os mesmos para todos.

## Teste no computador do dono
Está em [TESTES_REAIS.md, 6m](TESTES_REAIS.md).
