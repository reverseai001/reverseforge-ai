# Roteiro de testes reais no Windows

Para o dono do projeto, no computador com a RTX 5070. A etapa 7 (RTX 5070) já passou. O resto ainda está **sem teste real**; até agora só houve testes simulados e em computadores do GitHub. Você pode parar depois de qualquer bloco.

## Ordem para a versão 5.2.0
| Bloco | Etapas | Usa a sua assinatura | Decide |
| --- | --- | --- | --- |
| A. Instalar por cima da 5.1.0 | 2 | não | Se nada se perdeu no seu computador. Sem isto, não siga |
| B. O que você achou na 5.1.0 | 5z, 5y, 5w, 5v, 5u, 5x, 6a, 6f, 6h | não | Se os problemas que você relatou acabaram |
| C. Agentes | 5t, 6g, 6j | sim, pouco (5t passo 4 e 6j) | Se as perguntas simples não gastam e se um painel basta |
| D. Placa e jogos | 6c, 6d, 6e, 6i, 7 | não | Se a previsão de memória e a edição do Skyrim estão certas |
| E. O que ainda falta das versões anteriores | 3, 4, 5, 5b a 5s que não estão acima, 6 | alguns | Backup em outro computador, mod em um jogo de verdade, Antigravity |

- **Se tiver pouco tempo, faça só A e B.** Os dois respondem o que mais importa.
- Se A falhar, pare e mande o erro. Se algo falhar depois, a página **Diagnóstico** gera o pacote para mostrar o erro.

**Regras**
- Nada pago: não ative faturamento, créditos extras nem chaves de API pagas.
- Nada é apagado sozinho, nem no computador nem no Drive. Os pilotos só limpam as pastas temporárias que eles mesmos criaram, no seu computador.
- Nunca cole chaves, links de login ou e-mails no chat. As saídas dos pilotos não contêm esses dados e podem ser copiadas.

## Espaço no SSD (20 a 30 GB livres)
| Etapa | Durante | Depois |
| --- | --- | --- |
| 1. Código do ReverseForge | 20 MB | 20 MB |
| 2. Studio, pelo instalador pronto | 130 MB | 100 MB |
| 3 e 4. Pilotos do Claude Code e do Codex | alguns MB | nada |
| 6. Google Drive | cerca de 200 MB | nada no computador; 40 MB no Drive |
| 7. RTX 5070, com o ambiente que já está pronto | nada a mais | nada a mais |

- Os tamanhos do Claude Code, do Codex, do Python e do Git não estão na tabela. Instale só o que ainda não tem.
- Não instale Rust, Node.js nem as ferramentas de C++ da Microsoft para este roteiro. Elas só servem para gerar o instalador, que já vem pronto. O Ghidra também não é necessário aqui.

Veja o espaço antes e depois de cada etapa:
```powershell
"{0:N1} GB livres" -f ((Get-PSDrive C).Free/1GB)
```

## 1. Código
Precisa de Git e Python 3.11 ou mais novo. No PowerShell:
```powershell
git clone https://github.com/reverseai001/reverseforge-ai.git
cd reverseforge-ai
python --version
python -m reverseforge.cli capabilities
```
A `main` está na 5.2.0. Se a pasta já existia, atualize-a, dentro dela:
```powershell
git switch main
git pull
```

## 2. ReverseForge Studio
1. Faça antes um backup do projeto mais importante (**Armazenamento**) e, se quiser, deixe uma **Inspeção estática** na fila com o worker parado. Feche o Studio. Abra a [execução 52676788045](https://github.com/reverseai001/reverseforge-ai/actions/runs/52676788045) (versão 5.2.0) e baixe **studio-installer-windows** no fim da página. É preciso estar conectado ao GitHub. O arquivo fica disponível até 06/01/2027; depois disso, peça uma execução nova. O código do instalador deve ser `911d06e66c386b5b582050d9f79fa3fe219ac32beb70f50098aeee3fe78f16d2`.
2. Extraia o ZIP e compare o código do instalador com o do arquivo `SHA256.txt` que vem junto:
```powershell
Get-FileHash .\*-setup.exe -Algorithm SHA256
Get-Content .\SHA256.txt
```
3. Instale. Ele vale só para o seu usuário e não pede administrador. Não há assinatura digital, então o SmartScreen avisa; continue só se os dois códigos forem iguais.
4. Abra o Studio e confira: as páginas abrem, o texto está nítido em 2560×1440, e a página **Gráficos & GPU** mostra a RTX 5070.
5. Em **Configurações**, Studio e Motor devem mostrar **5.2.0**.
6. Abra um projeto antigo: conversas, tarefas da equipe, anotações, texturas, jogos vinculados e resultados devem continuar lá. A tarefa que ficou na fila deve terminar depois que você iniciar o worker.
7. Para voltar à 5.1.0, instale-a por cima. Isso não foi testado: use o backup se algo não abrir.

**Passou se** o Studio abre em um Windows 11 comum e o visual é o aprovado.

## 3. Claude Code
Use a sua assinatura, com o programa oficial já instalado e conectado. O primeiro comando só mostra o que seria enviado; o segundo envia 5 mensagens curtas e usa um pouco do seu limite.
```powershell
python scripts\agents-pilot.py claude
python scripts\agents-pilot.py claude --authorized
```
Ele confere a resposta em partes, a continuação da conversa, o "não" e o "sim" para criar um arquivo, a parada e as janelas oficiais de uso.

**Passou se** aparece `AGENTS_OK claude`.

## 4. Codex
```powershell
python scripts\agents-pilot.py codex
python scripts\agents-pilot.py codex --authorized
```
**Passou se** aparece `AGENTS_OK codex`. É o primeiro teste com o Codex verdadeiro. Se falhar, copie a linha `AGENTS_FAILED`.

## 5. Os dois agentes dentro do Studio
Crie um projeto novo só para o teste, sem arquivos seus.

| O que fazer | O que deve acontecer |
| --- | --- |
| Em **Chat com IA**, enviar uma mensagem | O Studio pergunta antes do primeiro envio de cada provedor |
| Pedir "Crie o arquivo teste.txt com a palavra oi" | Um cartão mostra a alteração inteira e espera você |
| Recusar, e depois pedir de novo e permitir | O arquivo só aparece na segunda vez |
| Pedir uma lista longa e clicar em **Retirar** na permissão de envio | A resposta para, e o Studio diz se o fim foi confirmado |
| Pedir uma lista longa e fechar o Studio no meio | No Gerenciador de Tarefas, o `claude.exe`, `codex.exe` ou `node.exe` daquela resposta some em poucos segundos |
| Comparar **Contas de IA** com a página oficial de uso | As porcentagens combinam. Cada janela diz de onde e quando veio o número; o que o programa não informa aparece como desconhecido |

**Duas janelas:** abra o Studio duas vezes, as duas em **Contas de IA**. Em uma, use **Sair**. Em poucos segundos a outra deve mostrar "Sem login" e tirar os números de uso. Entre de novo pela primeira. Sair da conta principal também desconecta o programa no terminal.

Se outro Claude Code ou Codex estiver aberto, por exemplo no VS Code, ele não deve ser encerrado. Anote se isso acontecer.

**Várias contas:** só teste se você já tem mais de uma, por exemplo pessoal e do trabalho. A troca é sempre manual. O Studio não troca de conta quando um limite acaba, e ela não serve para contornar limites do provedor.

## 5b. Equipe de IA (versão 3.3.0 ou mais nova)
Faça depois da etapa 5, em um projeto de teste sem arquivos privados.
1. Em **Equipe de IA**, crie a tarefa: `Escreva um arquivo notas.md com três dicas curtas para organizar texturas.`
2. Planejar: Codex. Executar: Claude Code. Revisar: Codex. Modo assistido, 2 rodadas, 15 minutos.
3. Aprove o plano, continue e responda às perguntas do agente.
4. Confira no histórico se quem revisou deu um veredito claro. Aceite e veja o arquivo no projeto.

Anote o que apareceu se a tarefa pausar com "veredito claro".

## 5c. Pesquisa de mods (versão 3.9.0 ou mais nova)
Não precisa de chave nem baixa mods.
1. Confira em **Configurações** se Studio e Motor mostram a mesma versão, 3.9.0 ou maior.
2. Em **Mods & jogos**, escreva `Skyrim Special Edition` e clique em **Reconhecer jogo**. Nexus Mods deve ficar marcado, com mais de 100 mil mods.
3. Procure `hud`. O Nexus deve informar cerca de 300 no site, com miniaturas.
4. Vá até a página 3: nenhum mod da página 1 deve aparecer de novo.
5. Em **Mais filtros**, exclua uma categoria e ponha um mínimo de downloads. O total deve cair.
6. Salve a pesquisa, feche o Studio, abra de novo e use-a em **Pesquisas salvas**.
7. **Página** deve abrir o site certo no navegador.

**Passou se** os totais mudam com os filtros e nada se repete. Repita com um jogo seu e anote o que faltou.

## 5d. Consumo de tokens (versão 4.1.0 ou mais nova)
Usa um pouco da sua cota.
1. No **Chat com IA**, abra uma conversa nova com o Codex, contexto **Aprofundado**, e envie: `Qual é a situação deste projeto?`
2. Abra a linha de tokens abaixo da resposta e anote novos, cache, escritos e chamadas.
3. Repita em outra conversa nova com **Equilibrado**, e depois com **Econômico**. Mesma pergunta, mesmo modelo.
4. Faça o mesmo com o Claude Code.
5. Em **Parar uma resposta depois de**, escolha 20.000 e peça algo longo. A resposta deve parar com o aviso de limite.
6. Clique em **Consumo do projeto** e confira a soma.

**Passou se** Equilibrado lê menos que Aprofundado no Codex e as respostas continuam úteis. Compare a qualidade: isso nenhum teste automático mede.

## 5j. Comparar o custo de uma tarefa (versão 4.6.0 ou mais nova)
Usa cota da sua assinatura, por isso o Studio não faz este teste sozinho.
1. Em **Equipe de IA**, crie a tarefa da calculadora: `Crie calculadora.py com soma(a, b) e um teste em unittest.` Escolha os mesmos agentes, modelos e esforço do seu teste da 4.4.0 e **Rodar sempre nesta tarefa** nos testes.
2. Deixe terminar e abra **Consumo do projeto**. Anote o total da tarefa e de cada fase.
3. Compare com a 4.4.0: 24.601 tokens novos e 86.907 do cache, sem resultado aprovado.
4. Repita a mesma tarefa logo em seguida, em outra equipe. A primeira é a medida **fria** e a segunda a **quente**, porque o cache do provedor ainda vale. Não some as duas nem compare uma com a outra.
5. Use **Exportar tabela** para guardar os números e exclua uma das conversas. O total não pode mudar.

**Passou se** a tarefa termina aprovada, com o teste rodado, e o total continua igual depois da exclusão.

## 5e. Oficina de mods (versão 4.0.0 ou mais nova)
Use só arquivos que você pode usar e alterar. Nada é instalado no jogo.
1. Em **Mods & jogos**, abra **Analisar jogo ou programa** e escolha a pasta de um jogo. Engine e bibliotecas devem aparecer, e a pasta não pode mudar.
2. Em **Criar novo mod**, descreva o que quer, traga algumas texturas e marque a área de texturas.
3. Deixe analisar e pesquisar. Confira se os mods achados são do jogo certo e se a recomendação diz o motivo.
4. Aprove o plano só com a tarefa de texturas e execute. O resultado deve aparecer no trabalho e em **Builds & releases**.
5. Repita com o Claude Code ou o Codex como pesquisador.
6. Em **Testes e compatibilidade**, compare dois mods em ZIP e faça o ensaio.

**Passou se** cada etapa terminou sem comandos e os originais não mudaram.

## 5f. Jogos instalados (versão 4.2.0 ou mais nova)
Esta etapa só pode ser confirmada no seu computador: os testes automáticos usam lojas simuladas.
1. Em **Mods & jogos**, **Analisar jogo ou programa**, clique em **Procurar neste computador**. Compare com os jogos que você tem na Steam, Epic, GOG e Xbox. Anote os que faltam ou aparecem com nome ou pasta errados.
2. Vincule um jogo e espere o índice. Confira versão, compilação, motor e executável com o que você sabe. **Desconhecida** é uma resposta válida; uma versão errada não é.
3. Vincule outro pela pasta, e um terceiro só pelo executável.
4. Compare o tamanho do projeto antes e depois: o jogo não pode ser copiado.
5. Depois de uma atualização do jogo, clique em **Detectar versão de novo**. Deve aparecer o aviso de que o jogo mudou.
6. No **Chat com IA**, peça: `Quais arquivos de configuração este jogo tem? Leia o mais importante.` O agente deve pedir a cópia, e nada pode vir antes de você permitir.
7. Em **Testes e compatibilidade**, compare um mod com o jogo e registre se funcionou.

**Passou se** os jogos certos apareceram, nenhuma versão foi inventada, e o jogo continua abrindo como antes.

## 5g. Diagnóstico (versão 4.3.0 ou mais nova)
1. Abra **Diagnóstico**, no fim do menu. Confira se as ações que você acabou de fazer aparecem, e se os filtros funcionam.
2. No Gerenciador de Tarefas, finalize o `python.exe` que está abaixo do ReverseForge Studio. Deve aparecer o aviso de motor parado.
3. No aviso, clique em **Salvar diagnóstico** e escolha uma pasta. Abra o ZIP e leia `SUMMARY.md`. Isso funciona sem o motor.
4. Clique em **Reconectar**. O menu deve mostrar **1** em **Diagnóstico**, e a página, o relatório do encerramento.
5. Clique em um erro, depois em **Exportar este erro**. Veja cada parte antes de salvar. Procure no pacote o seu nome de usuário, seu e-mail e qualquer chave: nada disso pode aparecer. Se aparecer, não envie o pacote e avise.
6. Em **Diagnóstico detalhado**, ligue **Detalhado**. Ele deve desligar sozinho depois de 30 minutos.
7. Com o Studio fechado, rode no PowerShell (ajuste a pasta):
```powershell
& "$env:LOCALAPPDATA\ReverseForge Studio\reverseforge-studio.exe" --diagnostics "$env:USERPROFILE\Desktop"
```

**Passou se** o ZIP foi criado nas três formas e não tem segredos nem dados pessoais.

## 5h. Desenvolvimento persistente (versão 4.4.0 ou mais nova)
Usa a sua assinatura do Claude Code e do Codex. Escolha um pedido pequeno, com duas ou três partes.
1. Em **Equipe de IA**, crie uma tarefa com alguém em **Planejar**. Clique em **Começar** e aprove o plano. Clique em **Abrir painel**: as etapas devem aparecer.
2. Continue e clique em **Pausar** durante uma resposta. Ela deve terminar antes da pausa.
3. Continue e, durante outra resposta, finalize o `python.exe` do Studio no Gerenciador de Tarefas. Clique em **Reconectar**, volte ao painel e continue. Nada que estava aprovado pode ter sumido.
4. Pause e use **Transferir** para o outro agente. Confira na conversa nova se ele entendeu onde o trabalho parou.
5. Em **Checkpoints**, compare e restaure um mais antigo. Os arquivos devem voltar, e a conversa anterior deve continuar no Chat com IA.
6. Reinicie o Windows durante uma resposta e continue depois.
7. Em **Contas de IA**, **Avisos**, escolha um ponto de parada abaixo do uso atual. A equipe deve parar antes da próxima resposta. Depois volte ao valor normal.

**Passou se** o trabalho continuou nos passos 3, 4 e 6 sem repetir etapas aprovadas, e nenhuma conta foi trocada sozinha.

## 5i. Do pedido ao mod (versão 4.5.0 ou mais nova)
Os passos 1 a 4 não usam a sua assinatura. Use um jogo Unity seu, sem anti-cheat, e de preferência com o BepInEx já instalado.
1. Em **Mods & jogos**, **Criar novo mod**, escolha **Desenvolver direto**, vincule o jogo e escreva o pedido com as suas palavras, por exemplo `Quero corrigir a velocidade do jogador`. Você não precisa escolher arquivos.
2. Confira o plano: cada passo diz por que foi escolhido. Aprove e execute. Os passos devem terminar em ordem.
3. Em **Engenharia reversa**, procure uma palavra do jogo. Classes e textos devem aparecer sem nenhuma importação.
4. Se você já tem o SDK do .NET, o passo **Compilar o modelo** deve terminar com uma DLL. Se não tem, a tela deve dizer o que falta; não precisa instalar só para este teste (ocupa cerca de 600 MB).
5. Traga um mod em 7z ou RAR para **Analisar jogo ou programa** e clique em **Abrir pacote**.
6. No **Chat com IA**, peça: `Procure um projeto aberto que faça algo parecido e diga a licença dele.` O agente deve pedir antes de pesquisar. Repita com o outro agente: a resposta guardada deve ser usada.
7. Confira que a pasta do jogo não mudou.

**Passou se** você não precisou dizer quais arquivos ou ferramentas usar, os motivos fazem sentido, e nada foi instalado no jogo.

## 5k. Corrigir um mod e medir o desempenho (versão 4.6.0 ou mais nova)
Use um jogo Unity seu, sem anti-cheat, e um mod em DLL que parou de funcionar ou que você queira conferir. Só o passo 3 usa a sua assinatura.
1. Em **Mods & jogos**, vincule o jogo. Em **Importar mod existente**, use **Diagnosticar um mod** e escolha a DLL. Nada muda no jogo.
2. Leia os achados. Cada um deve mostrar a evidência, e o que é só indício deve dizer isso.
3. Se quiser, peça a correção aos agentes, aprove o plano e veja a conferência: resolvido, continua e novo.
4. Instale, abra o jogo, veja se o mod funciona e depois tire o mod. Os arquivos do jogo devem voltar.
5. Baixe o programa de console na [página oficial do PresentMon](https://github.com/GameTechDev/PresentMon/releases). Em **Gráficos & GPU**, **Gravar**, escolha o arquivo e o jogo aberto. Grave a mesma cena três vezes como **Antes** e três como **Depois**.
6. Se o Windows não deixar gravar, a mensagem ensina a entrar no grupo certo. O Studio não pede administrador sozinho.
7. **Comparar capturas** deve abrir com os lados já marcados. Confira se o FPS médio parece com o que você viu.

**Passou se** os achados fazem sentido, o jogo voltou ao que era, e as seis gravações foram comparadas.

## 5l. Pacote pré-preenchido (versão 4.6.0 ou mais nova)
1. Em **Builds & releases**, crie um pacote com uma textura ampliada. O formulário deve abrir preenchido, sem direitos nem testes declarados por você.
2. Confira que revisão, integridade e exportação aparecem separadas.
3. Depois da 5.1.0: escolha de novo um arquivo que já está em um pacote. O Studio pergunta se é um pacote novo ou uma nova versão. Nos dois casos o resumo deve falar do arquivo de agora, com o método certo.
4. Exporte duas vezes para a mesma pasta. Na segunda, o Studio deve avisar que o nome já existe e usar outro, sem gravar por cima.

**Passou se** nada foi inventado no formulário e a primeira cópia ficou como estava.

## 5m. Backup e continuidade (versão 4.7.0 ou mais nova)
Use um projeto de teste, não o seu trabalho principal. Os passos 1 a 4 não usam agentes.
1. Em **Armazenamento**, no cartão de backup do projeto inteiro, clique em **Ver o que vai** e confira a lista. Escolha uma pasta em outro disco e clique em **Fazer backup**.
2. Mude um arquivo e faça outro backup. Ele deve copiar só o que mudou.
3. Em **Versões**, clique em **Conferir** e depois em **Restaurar**, em uma pasta nova. O projeto original não pode mudar.
4. Se tiver outro computador, abra lá a pasta do backup e restaure.
5. Com a Equipe de IA escrevendo arquivos, desligue a internet, ou finalize o `python.exe` do Studio no Gerenciador de Tarefas. Abra o painel de novo e continue. Etapas aprovadas não podem ser repetidas.
6. O mesmo backup para o Google Drive só depois da etapa 6, e só se você quiser enviar esse projeto.

**Passou se** a cópia restaurada abre com conversas, tarefas e arquivos, e o trabalho interrompido continuou.

## 5n. Limpeza (versão 4.7.0 ou mais nova)
Não usa agentes. Faça na cópia restaurada da etapa 5m.
1. Em **Equipe de IA**, **Organizar**, arquive uma tarefa e exclua outra. O Studio mostra antes o que sai. Resultados aceitos ficam.
2. Em **Fila de tarefas**, use **Limpar fila**.
3. Em **Diagnóstico**, use **Limpar registros**.
4. Em **Projetos**, use **Remover projeto…** e mova a cópia para a lixeira. Restaure pela **Lixeira**.

**Passou se** nada saiu sem aparecer na lista antes, e o projeto voltou inteiro.

## 5o. Novidades da 4.8 (versão 4.8.0 ou mais nova)
Os passos 1 a 4 não usam agentes.
1. Em **Configurações**, no cartão **Sobre**, clique em **Mudar** ao lado de Aparência. Teste 125% e a largura toda. Ctrl e 0 volta ao padrão.
2. Amplie uma textura com IA. No detalhe da tarefa, **O que usou deste computador** deve mostrar tempo, memória e a RTX 5070. Compare com o Gerenciador de Tarefas.
3. Em **Workers**, clique em **Planejar worker**. Leia **O que é preciso** e as tarefas que serviriam. Não crie nada: hoje a versão da `main` é outra, e a janela deve dizer isso em **Conferir com o Google**.
4. Em **Equipe de IA**, **Nova tarefa**, escreva um objetivo e veja a equipe proposta, os limites e a estimativa. Ainda não começa nada.
5. Com a sua assinatura: em **Chat com IA**, clique em **Sem projeto** e pergunte ao agente quais projetos ele vê. Ele não deve ver nenhum.
6. Com a sua assinatura: comece a tarefa do passo 4 e deixe passar por duas revisões. Anote os tokens; depois da primeira rodada, cada agente recebe só o que mudou.

**Passou se** os números batem com o Windows, nada foi criado na nuvem e o agente sem projeto não viu os seus projetos.

## 5p. Novidades da 4.9 (versão 4.9.0 ou mais nova)
Os passos 1 a 7 não usam agentes. Use só um jogo, um APK e texturas que você pode analisar.
1. Em **Workers**, clique em **Ver ferramentas** e teste as que você tem, como Ghidra e JADX. Cada uma deve dizer para que serve, a versão e se funcionou.
2. Em **Mods & jogos**, abra a **Biblioteca de mods** e clique em **Ver quais iniciariam**, com um jogo vinculado que tenha BepInEx, UE4SS ou SKSE. Compare com os mods que o jogo carrega de fato.
3. Em **Engenharia reversa**, escolha uma DLL ou um EXE e siga os três passos: leia o que é, execute o mapa, clique em **Ver no índice**.
4. Abra um item, clique em **Guardar como evidência** e depois em **Gerar relatório**. O relatório separa o que foi observado do que é hipótese.
5. Em **Android**, escolha um APK e execute o mapa. Guarde uma evidência sobre uma classe dele e clique em **Criar um app original**. Adicione uma função com dois exemplos e clique em **Gerar projeto Android**.
6. Em **Texturas IA**, clique em **Usar uma pasta inteira** e escolha uma pasta com texturas suas, de 20 a 100 arquivos. Responda o que o Studio não reconheceu, escolha **GPU** e clique em **Fazer uma amostra**. Compare o original e o resultado.
7. Clique em **Fazer o que falta**, depois em **Pausar**, feche o Studio, abra de novo e clique em **Continuar**. No fim, use **Copiar para uma pasta**.
8. Com a sua assinatura: em um item do índice, clique em **Perguntar a um agente**. O texto aparece no chat e só vai quando você enviar.

**Passou se** nenhum programa analisado foi aberto, a lista de mods bate com o jogo, a pasta de texturas original não mudou, nada foi refeito depois da pausa e nada foi enviado sem o seu clique. **Compilar e testar** precisa do Android SDK e do Gradle; deixe para depois se você não os tem.

## 5s. Do pedido ao pacote (versão 5.1.0 ou mais nova)
1. **Mods & jogos → Criar novo mod**, com um jogo vinculado. Use um jogo de um jogador e sem anti-cheat.
2. Siga só o cartão **Próximo passo**, até o fim. Anote onde você não soube o que fazer.
3. Abra o jogo e registre o resultado de verdade, bom ou ruim. Depois tire o mod em **Biblioteca de mods** e confira se o jogo voltou ao que era.

## 5t. Perguntas sem IA e velocidade do Drive (versão 5.2.0 ou mais nova)
Precisa de um projeto com ao menos uma anotação sobre uma função. Só o passo 4 usa a sua cota.
1. Em **Equipe de IA**, **Nova tarefa**, cole: `Liste, em até cinco linhas, a evidência de engenharia reversa já registrada neste projeto, com o arquivo e a função citada. Use apenas a memória existente, sem consultar arquivos, sem pesquisar na internet, sem executar tarefas ou comandos e sem alterar nada.` Deve aparecer **O Studio responde isto sem IA**. Clique em **Responder aqui** e confira a anotação, o arquivo e a função.
2. Envie o mesmo texto no **Chat com IA**, dentro do projeto. Deve aparecer **Resposta do projeto**, com a marca **Sem IA**, e nenhuma linha de tokens.
3. Envie `Por que esta função lê esse arquivo?`. Isto não é uma consulta: a pergunta deve seguir para o agente. Se não quiser gastar cota, pule este passo.
4. Repita o passo 2 e clique em **Enviar ao agente só estas anotações**. Anote tokens novos, cache e chamadas. No teste da 5.1.0 foram 33.354 novos, 72.501 do cache e 5 chamadas.
5. Em **Armazenamento**, envie ao Drive uns 20 arquivos pequenos. A velocidade não pode voltar a zero a cada arquivo, o tempo que falta deve fazer sentido, e a linha deve dizer **N de M arquivos prontos**. Anote quanto demorou: na 5.1.0, 22 arquivos (8,4 MB) levaram quase 2 minutos.

**Passou se** os passos 1 e 2 respondem sem agente, o passo 4 usa uma chamada, e o tempo do passo 5 bate com o relógio.

## 5u. Mod Organizer 2 e pacotes (versão 5.2.0 ou mais nova)
1. No projeto ligado ao Skyrim: **Mods & jogos → Biblioteca de mods → Ler de novo**. O Mod Organizer 2 deve aparecer como **Lido**, com o perfil e o número de mods que você vê nele.
2. Se não aparecer, abra **Onde o Studio procurou** e anote. Depois use **Escolher pasta do Mod Organizer 2** e escolha a pasta do programa.
3. Se aparecer **Outra pasta deste jogo**, confira se o caminho é a cópia que ele usa e clique em **Usar este**.
4. Em um projeto ligado ao Final Fantasy XII, repita o passo 1 e veja o que o Vortex diz.
5. **Engenharia reversa**, com duas análises do mesmo programa: em **Índice de funções e classes** cada uma tem o botão **Ver**. Abra uma função de cada; não pode aparecer "No such entry in this run".

**Passou se** a lista e a ordem são as do Mod Organizer 2 e nada mudou nele.

## 5v. Plano de um mod, sem IA (versão 5.2.0 ou mais nova)
Repete o teste do aviso de inventário, no projeto ligado ao Skyrim. Não gasta cota.
1. **Mods & jogos → Criar novo mod**, com o mesmo pedido que você usou na 5.1.0, em **Desenvolver direto**. Clique em **Analisar e montar o plano**.
2. Leia **Plano do mod**. Ele deve falar do seu pedido, com testes, dúvidas, limites e como desfazer. Anote o que está errado ou falta: as regras não entendem o texto.
3. **Mudar o plano**: troque uma linha e salve. Escolha o modelo **SKSE64**, refaça o plano e veja se a sua linha continua.
4. Aprove e execute. O próximo passo deve dizer que é **só a estrutura inicial** e que a compilação não foi testada.
5. Abra a pasta criada: `PLANO.md` tem o seu plano, e `README.md` diz em português o que instalar e os comandos. Se tiver CMake e Visual Studio, rode os dois comandos e anote se a DLL saiu.
6. **Ferramentas de desenvolvimento**: o modelo do seu jogo deve vir escolhido.

**Passou se** você entendeu, sem ajuda, o que foi feito, o que não foi e o que falta.

## 5w. Resultados de texturas, um por um (versão 5.2.0 ou mais nova)
Use as quatro texturas do teste da 5.1.0. Não gasta cota.
1. **Texturas IA**: amplie a mesma textura duas vezes, com métodos ou escalas diferentes. No fim da página, ou pelo botão **2 resultados**, devem aparecer os dois, com miniatura, método, tamanho, placa ou processador e duração.
2. Clique em cada um: a comparação deve mudar. Marque os dois e use **Comparar os dois**.
3. No menu de um deles, **Excluir só este resultado**. O outro e a textura original devem continuar. Feche o Studio, abra e confira de novo.
4. **Usar uma pasta inteira**, com as quatro. Em **Ver uma por uma**, tire uma do plano. O plano deve dizer três. Faça o lote.
5. Depois do lote, o plano deve dizer que as três estão prontas, e não “para calcular”. Em **Ver uma por uma**, exclua um resultado: deve sobrar uma para calcular, e a pasta original não muda.
6. **Testar métodos** deve mostrar antes quais métodos e texturas usa. **Copiar para uma pasta** deve explicar o destino e oferecer **Abrir a pasta** no fim. Confira se nenhum nome termina em `.png.png`.
7. Em **Ver métodos**, cada método deve dizer a RAM e a memória da placa que ocupou. Compare com o Gerenciador de Tarefas durante um novo teste e anote os dois números.
8. Abra **O que os resultados preservaram**. Use uma normal e uma máscara entre as texturas: a direção e os valores devem mudar pouco, e a IA não entra nelas.

**Passou se** só sumiu o que você excluiu, e os números do plano ficaram certos.

## 5x. Sino de atividades (versão 5.2.0 ou mais nova)
1. Abra o Studio sem nada rodando. **Esperado:** o sino aparece no alto, sem número. Clique nele: a gaveta diz que nada espera você e que nada trabalha agora.
2. Em **Configurações**, teste as ferramentas com alguma faltando. **Esperado:** a linha do histórico diz "A operação terminou. Resultado: reprovado" e o que não respondeu ou ainda não está instalado; não fica verde.
3. Rode uma tarefa rápida (Inspeção estática) e uma decompilação. **Esperado:** as duas aparecem no histórico com a duração, mesmo que terminem antes de você olhar. Se o Ghidra parou no limite de funções, a linha é um alerta e diz quantas de quantas.
4. Clique em **Abrir** na linha. **Esperado:** a tarefa abre por cima da lista; ao fechar, você volta à lista e a linha está lida.
5. Feche o Studio e abra de novo. **Esperado:** o histórico continua lá.
6. **Limpar histórico**. **Esperado:** pede confirmação; a lista fica vazia, e a Fila de tarefas e os resultados continuam iguais.
7. Estreite a janela até a navegação lateral sumir e clique no botão do canto. **Esperado:** a navegação abre.

## 5y. Instalar e remover ferramentas (versão 5.2.0 ou mais nova)
1. **Workers → Ver ferramentas → Faltam**. Marque duas pequenas, por exemplo **JADX** (117 MB) e **CMake**, e clique em **Instalar 2 escolhidas**. **Esperado:** a lista diz quanto baixa e quanto ocupa, e nada começa antes de **Instalar o que falta**.
2. Durante o download, veja a ferramenta, a etapa, os MB, a velocidade e o tempo que falta. Clique em **Parar** no meio. **Esperado:** "Você parou. O que já foi baixado continua guardado".
3. Instale de novo. **Esperado:** continua de onde parou, não do zero, e termina com "Instalação concluída e verificada".
4. Feche a janela no meio de uma instalação e clique no aviso no alto do Studio. **Esperado:** o andamento volta a aparecer.
5. Em **Detalhes** do JADX: **Testar agora** e depois **Reparar**. **Esperado:** os dois terminam bem.
6. Filtro **Instaladas pelo ReverseForge → Remover** no CMake. **Esperado:** antes de remover, a janela diz o tamanho e a pasta. Depois ele aparece em **Faltam** de novo. O CMake que já estava no computador, se havia, continua.
7. Se você já tem o JADX ou o Ghidra em outra pasta: **Detalhes → Já tenho em uma pasta**. **Esperado:** aceita a pasta certa e recusa uma errada, dizendo o que falta.
8. Anote o que ficou confuso. Não precisa entender o **Registro técnico**.

## 5z. Análise guiada (versão 5.2.0 ou mais nova)
1. Em **Engenharia reversa**, a lista não mostra mais arquivos internos. Se você tem planos de texturas, eles ficam em **Internos do Studio**. Um JSON que você trouxe continua na lista.
2. Escolha um programa seu e **Entender um programa**. Siga só o botão de **Próximo passo**, sem escolher ferramentas. Esperado: um plano, depois o que foi achado, o que pode significar e o que não se sabe.
3. Escolha **Encontrar a lógica de uma função** e escreva em português o que ela faz (“onde salva o jogo”). O trecho sugerido é um palpite: diga se ele acertou.
4. **Ler** o trecho, **Guardar como evidência** e **Gerar relatório**. Confira se o relatório diz de que arquivo e função veio a frase.
5. Em **Índice**, toque em **Por quê?** ou **Até onde foi**. Esperado: a diferença entre a tarefa ter terminado, um limite ter sido atingido e o programa ter sido lido inteiro.
6. **Exploração livre (avançado)** tem que ser a página de antes.

## 6a. Google Drive e backup mais claros (versão 5.2.0 ou mais nova)
1. **Armazenamento → Enviar ou restaurar**. **Esperado:** Originais e Resultados separados. Dois resultados da mesma imagem se distinguem por escala, método e data.
2. Pesquise um nome, use os filtros e abra a lista de arquivos de um resultado. O que você marcou continua marcado.
3. **Abrir pasta no Google Drive**. **Esperado:** abre a pasta do projeto, não a página inicial do Drive. **Copiar link** copia o mesmo endereço.
4. **Backups do projeto → Versões guardadas → Conferir**. **Esperado:** o resultado fica escrito na versão, também depois de fechar e abrir o Studio.
5. Use a seta **Voltar** em cada painel. **Esperado:** volta um passo, sem perder o que estava marcado. O **X** fecha tudo.
6. Dê um nome a uma versão. Faça outro backup e exclua a versão mais velha. **Esperado:** antes, a janela diz quanto espaço volta e o que fica. Depois, **Conferir** a versão que ficou: tem que estar inteira. No Drive, a versão excluída está na lixeira do Google.

## 6b. Atualização do Studio (versão 5.2.0 ou mais nova)
1. No fim do menu, clique no número da versão. **Esperado:** Procurar atualização, O que mudou, Abrir a página oficial.
2. **Procurar atualização**. **Esperado, enquanto nada estiver publicado:** “Nenhuma versão foi publicada”. Isso está certo.
3. Desligue a internet e procure de novo. **Esperado:** um aviso que diz o que houve, e o Studio continua funcionando.
4. O caminho completo (achar, baixar, instalar e abrir com os dados de antes) só pode ser testado depois que você autorizar a publicação de uma versão.

## 6c. Memória e histórico do computador (versão 5.2.0 ou mais nova)
1. **Texturas IA**, escolha uma imagem de 512 × 512, Real-ESRGAN, GPU. **Esperado:** antes de iniciar, a previsão de RAM e de memória da placa. Anote os dois números.
2. Inicie, espere o fim e abra os detalhes da tarefa. Compare com o que foi previsto. Isto é o que mais falta medir.
3. Escolha a mesma imagem outra vez. **Esperado:** agora a previsão diz que vem de tarefas deste computador.
4. Repita com **Memória da placa: até 25%**. **Esperado:** usa menos placa e demora mais.
5. **Gráficos & GPU → Histórico → 1 hora**. **Esperado:** horas embaixo de cada gráfico, uma faixa mais clara onde a tarefa trabalhou, e o valor do momento ao passar o mouse.
6. **Salvar tabela (CSV)** e abra no Excel.

## 6d. Motor, tecnologia gráfica e edição do Skyrim (versão 5.2.0 ou mais nova)
1. Abra **Mods & jogos → Analisar jogo ou programa** no projeto do Skyrim, **sem** clicar em Atualizar índice. **Esperado:** Motor: Creation Engine, e a linha **Edição**.
2. Em **Tecnologias gráficas**, confira de onde cada uma vem. Um DLSS que veio com um mod deve dizer "veio com um mod".
3. Em **Testes e compatibilidade**, escolha o jogo e um mod que você **já sabe** que funciona. **Esperado:** nenhum "Algo não combina". Anote se aparecer; é o erro que mais importa achar.
4. Repita com um mod feito para outra edição (VR, ou do Skyrim de 2011). **Esperado:** aviso em amarelo ou vermelho, com o arquivo e o motivo.
5. Se você usa o Mod Organizer 2, leia os gerenciadores antes: um plugin que está em outro mod aparece como "pode estar em um mod do gerenciador".

## 6e. Workers, tempos e movimento (versão 5.2.0 ou mais nova)
1. Abra **Workers**. **Esperado:** uma linha por computador, mesmo depois de vários inícios. Um que não responde pode sair da lista; as tarefas e os arquivos ficam.
2. Rode uma ampliação pequena. **Esperado:** a tarefa separa “Esperou na fila” de “Trabalhou”.
3. Abra e feche painéis e avisos. **Esperado:** movimento curto, sem travar o clique. Com **Efeitos de animação** desligado no Windows, nenhum movimento.

## 6f. Resultados, diferenças e arquivos para agentes (versão 5.2.0 ou mais nova)
1. Abra **Builds & releases** no projeto do `where.exe`. **Esperado:** um grupo por tarefa, “Funções decompiladas” em vez de só `functions.jsonl`. Busque pelo nome do programa e troque para **Por origem**.
2. Marque um grupo de análise e clique em **Empacotar**. **Esperado:** o Studio pergunta antes de pôr relatórios no pacote.
3. Em **Equipe de IA → Nova tarefa**, escreva um pedido que cita um arquivo e abra **Arquivos do projeto para os agentes**. **Esperado:** o arquivo citado vem primeiro, com nome claro, origem e estimativa de tokens. Não precisa começar a tarefa.
4. Em uma tarefa antiga com mudanças, abra uma diferença. **Esperado:** números de linha, busca, e **Arquivo inteiro** antes e depois.
5. Em **Mods & jogos → Criar novo mod**, escreva “Um aviso quando o peso do inventário estiver perto do limite, sem mexer nas texturas”. **Esperado:** o Studio mostra QoL e Interface, não Texturas. Não precisa criar o trabalho.

## 6g. Modelo e esforço recomendados (versão 5.2.0 ou mais nova)
Nenhuma tarefa precisa começar, e nada gasta cota.
1. **Equipe de IA → Nova tarefa**: escreva “Explique em uma frase o que este programa faz” e aperte **Ver modelos recomendados**. **Esperado:** uma equipe pequena, com um modelo leve, o motivo, a fonte e a data. Nada muda antes de apertar **Usar**.
2. Troque por um pedido grande, de engenharia reversa. **Esperado:** modelos mais capazes para quem planeja e revisa.
3. Em **Por quê, e outras opções**, confira se só aparecem modelos que a sua conta oferece.
4. Em uma conversa parada, aperte **Qual modelo usar?**.

## 6h. Situação dos mods (versão 5.2.0 ou mais nova)
1. **Mods & jogos → Biblioteca → Mods no seu jogo → Ler os gerenciadores de mods**. **Esperado:** o Mod Organizer 2 aparece, com o perfil certo. Se usa o r2modman, ele também.
2. Em **Explorar mods**, com o jogo vinculado, procure um mod que você tem e um que não tem. **Esperado:** “Já está ativo” em um. Pare o mouse na etiqueta do outro: ela diz por que não está instalado ou por que não dá para saber.
3. Aperte **Já tenho** em um mod. **Esperado:** “Marcado por você”, separado da situação lida.

## 6i. Tela do mod e comparação (versão 5.2.0 ou mais nova)
1. **Mods & jogos → Explorar mods**: procure um mod que você conhece e clique no título. **Esperado:** imagens, **Precisa de** com nomes, versões e arquivos, licença e descrição. Compare com a página oficial.
2. Clique em uma imagem e use as setas. Em **Precisa de**, abra **Detalhes** de uma exigência e volte.
3. Marque **Comparar** em dois ou três mods e aperte **Comparar**. O que o site não informa aparece como “não informado”.
4. **Traduzir com um agente**: a conversa abre com o texto pronto e nada é enviado. Só aperte **Enviar** se quiser gastar cota.
5. Mude alguns filtros e aperte **Limpar filtros**. **Esperado:** o jogo, os sites e as palavras ficam.

## 6j. Tarefa de IA em um painel só (versão 5.2.0 ou mais nova)

Este teste usa a sua assinatura. Escolha um pedido pequeno, com limite de 1 rodada.

1. Em **Equipe de IA**, crie uma tarefa com quem planeja, executa e revisa. Abra o painel. O plano deve aparecer ali, com **Aprovar e começar**.
2. Aprove e clique em **Acompanhar a conversa**. O texto deve aparecer enquanto o agente escreve. Feche a gaveta: o painel continua no mesmo lugar.
3. Se um agente pedir permissão, clique em **Responder ao agente** e responda na gaveta.
4. Na gaveta, clique em **Abrir no Chat com IA** e depois em **Voltar à tarefa**. Você deve voltar ao painel da mesma tarefa.
5. Se a revisão pedir mudanças e a rodada acabar, leia a explicação. **Aceitar como está** não deve gastar tokens: compare **Uso** antes e depois.
6. Se houver **Pendências da tarefa**, marque uma como **Resolvida** e guarde outra no projeto. Só a guardada deve aparecer na memória do projeto.
7. Clique em **Registros**. Eles devem abrir ao lado, só com os desta tarefa.

## 6k. Correções da issue #76 (ainda sem instalador novo publicado)
Use uma cópia de teste. Nada aqui executa um programa nem abre um jogo.
1. **Engenharia reversa:** adicione um instalador `.msi` seu. No instalador da etapa P1, o Studio diz que não reconhece o formato, sem a palavra “nativo” e sem oferecer análises. A partir da P2, ele reconhece o MSI (6l, item 1).
2. No mesmo lugar, um programa que consulta a memória (`GlobalMemoryStatusEx`) aparece em **Memória e sistema**, e não em Gráficos.
3. Comece uma decompilação, cancele em **Fila de tarefas** e volte. O plano diz “Cancelada por você” e oferece **Continuar**. Repita pela fila: o plano passa a “Na fila” ou “Executando”, sem oferecer outra igual.
4. **Mods & jogos > Ferramentas de desenvolvimento:** prepare o modelo **Demonstração** e use **Criar trabalho com ele**, com o pedido “Validar o fluxo; sem alterar jogos reais”. O nome vem preenchido, a estrutura aparece como já feita, a proibição aparece no plano, e não há testes de menu ou de save.
5. Feche e abra o Studio. O trabalho mostra o mesmo.
6. **Biblioteca de mods:** um pacote que você não revisou aparece como Rascunho. **Preparar** leva a ele em Builds & releases.

## 6l. Issue #76, etapas P2 e P3 (instalador da branch `claude/qa-520-p3`)
Use uma cópia de teste. Nada aqui executa um instalador nem abre um jogo.
1. **Engenharia reversa:** abra um `.msi` real, um APK e um ZIP. O MSI mostra propriedades, arquivos e ações; o APK, os processadores e de onde veio essa informação; o ZIP, todas as entradas. Exporte uma lista. O MSI não pode abrir o instalador.
2. **Fila de tarefas:** cancele uma tarefa e repita. Ela aparece como cancelada por você, sem erro, e em **Execuções** há duas. Duas tarefas do mesmo tipo mostram arquivos diferentes na lista.
3. **Workers:** com a fila vazia, o worker aparece como ativo e aguardando, com os minutos até parar. Espere os dez minutos: ele deve passar a Parado. Isto nunca foi esperado até o fim num teste.
4. **Mods & jogos > Testes e compatibilidade:** compare dois ZIPs com o mesmo arquivo dentro. Sem escolher, o botão fica desligado e diz quanto falta. Troque um deles por um arquivo de texto com nome `.zip`: o nome e o motivo aparecem. Feche e abra o Studio: a comparação está em **Comparações e ensaios guardados**.
5. **Texturas IA:** marque uma textura de cor, uma normal e uma de rugosidade. Cada uma recebe um tipo, com aviso de mistura e uma tarefa por tipo. Com uma comparação aberta, espere outra tarefa: ela aparece na faixa **resultado novo**, sem trocar a comparação.
6. **Projetos > Novo projeto > Escolher pasta** e **Abrir pasta:** o diálogo do Windows começa na pasta onde está o último projeto. Anote se começar em outro lugar.
7. **Biblioteca de mods:** em **Restaurar backup da biblioteca**, escolha um mod comum. Ele é recusado com o motivo, e a biblioteca continua igual. Depois faça um backup e restaure em outro projeto.
8. **Builds & releases:** gere o pacote de uma análise e exporte o **kit completo**. Ele tem o ZIP, as instruções, o manifesto e o recibo, e as instruções não falam em instalar.
9. **Diagnóstico:** termine o worker pelo Gerenciador de Tarefas e abra o Studio de novo. O relatório diz a última atividade e quando percebeu, e “causa desconhecida” se o Windows nada registrou.

## 6n. Skyrim e FINAL FANTASY XII do seu computador (branch `claude/advanced-engine-a`, sem instalador ainda)
Estes dois jogos respondem o que nenhuma amostra pública respondeu. **Antes:** `git fetch`, `git switch claude/advanced-engine-a`. Nada é escrito na pasta do jogo, e o jogo não é aberto.

| Arquivo | Local provável (Steam) | O que ele responde |
| --- | --- | --- |
| `FFXII_TZA.vbf` | `steamapps\common\FINAL FANTASY XII THE ZODIAC AGE` | Se o leitor de VBF, feito só com arquivos nossos, lê um VBF verdadeiro |
| `Skyrim - Textures0.bsa` e `Skyrim - Meshes0.bsa` (Special Edition), ou `Skyrim - Textures.bsa` e `Skyrim - Meshes.bsa` (edição de 2011) | `steamapps\common\Skyrim Special Edition\Data` ou `steamapps\common\Skyrim\Data` | Se BSA grande, com LZ4 ou Zlib, é lido inteiro e em quanto tempo |

Se o nome for um pouco diferente, use o maior arquivo `.vbf` ou `.bsa` da pasta.

**O que o dono já viu (relatado em 01/01/2027). São provas parciais, e cada uma vale só para o que diz:**

| Visto no FFXII de verdade | O que isso prova | O que isso não prova |
| --- | --- | --- |
| 89.415 entradas do VBF lidas, `header_agrees: true`, `damaged: 26` | O leitor lê a lista de um VBF verdadeiro | Por que 26 entradas contam como estragadas. Pode ser um limite do leitor; não está dito que o arquivo esteja corrompido |
| Na busca `crystal`, 49 de 50 texturas reconhecidas | O leitor de `.phyre` lê texturas do jogo | O motivo da que falta |
| Texturas da PhyreEngine trocadas por fora do pacote, vistas no portão sul de Rabanastre | O jogo aceita uma textura trocada assim | Um **VBF regravado** pelo motor |
| Uma textura BC3 de 1024 para 2048, com 12 níveis, vista no jogo | O jogo aceita outro tamanho e os níveis | Outros formatos e tipos de textura |

Modelos, esqueletos e movimentos do FFXII **não foram vistos no jogo**. O Skyrim ainda não foi testado.

**Próximo comando, e o mais útil agora** (só lê; o tempo não foi medido em um VBF desse tamanho). Troque o caminho:
```powershell
python -m reverseforge.cli pack-odd "D:\Steam\steamapps\common\FINAL FANTASY XII THE ZODIAC AGE\FFXII_TZA.vbf" --look crystal > estranhos.json
```
Mande `estranhos.json`. Ele tem só contagens e motivos, sem nenhum nome do jogo (com `--names` ele mostra os nomes, só para você). **Responde:** o motivo das 26 entradas, e o da textura que faltou.

**Um comando só.** Ele acha os dois jogos pela Steam, só lê as pastas deles e escreve tudo em uma pasta sua.
1. No PowerShell, na pasta do ReverseForge:
```powershell
python -m pip install -e ".[textures,bc7,map]"
python scripts/local-games.py C:\teste-rf --authorized
```
Precisa de 5 GB livres. Se um jogo não for achado, acrescente `--folder "CAMINHO DO JOGO"`. O tempo não foi medido com um jogo deste tamanho; cada leitura longa para sozinha em 10 minutos, e o relatório diz quando parou.

2. Mande só `C:\teste-rf\report.json`. Ele tem contagens, tempos e sim ou não; nenhum arquivo nem nome de arquivo do jogo.

**Passa se**, em cada jogo: `names_disagree` é 0, `damaged` é 0 ou o `pack-odd` explica cada caso, `refused` está vazio e `from_memory_again` é `true`. No Skyrim, `change.right` também é `true`.
**Não passa se:** aparecer um erro sem explicação. `damaged` maior que 0 em um jogo que funciona é mais provavelmente um limite do leitor: mande o `pack-odd`. No FFXII `change` pode vir vazio: o VBF tem dezenas de GB e não é copiado.

3. **Ver no Skyrim (opcional, é a prova que falta).** O comando deixou em `C:\teste-rf\mod` uma textura do chão tingida de vermelho.
   1. Copie a pasta `Data` de lá para dentro da pasta do Skyrim. Ela só **acrescenta** um arquivo solto em `Data\textures\...`; anote o caminho. Se o Windows perguntar se quer substituir, **cancele**: já existe um mod nesse lugar.
   2. Abra o jogo em um save qualquer, sem salvar por cima, e procure o chão ou objeto vermelho. Tire uma foto.
   3. **Para desfazer:** apague só esse arquivo. O jogo volta à textura do BSA.

**Para desfazer tudo:** apague `C:\teste-rf`. O jogo não foi alterado pelo comando.

**O que ainda precisa de um jogo comercial:**

| Pergunta | Quem responde |
| --- | --- |
| O leitor de VBF lê um VBF verdadeiro? | **Sim, a lista** (01/01/2027); 26 entradas ainda sem explicação |
| Um BSA grande com LZ4 é lido inteiro, e em quanto tempo? | Passo 1, Skyrim |
| O Skyrim mostra uma textura que o motor gravou? | Passo 3 |
| O Skyrim carrega um **BSA** gravado por nós? | Depois do passo 3, com um plugin de teste |
| O motor lê as texturas `.phyre` do FFXII? | Passo 1: em `phyre`, `same_bytes` é igual a `looked_at` e `textures_back` é o total de texturas |
| O motor lê os modelos, ossos e movimentos do FFXII? | Passo 1: em `phyre`, `models` mostra `parts_not_read` e `came_back_the_same`; `streams` e `samplers` dizem que nomes o jogo usa; `not_read` diz os motivos. Nenhum nome de arquivo aparece |
| A imagem de uma textura do FFXII sai em pé ou virada? | Depois do passo 1, com uma textura tirada em PNG |
| O FFXII aceita um VBF regravado? | Depois do passo 1, e só com uma cópia do jogo |

## 6p. Comparar modelos de IA em uma textura sua (branch `claude/advanced-engine-a`, sem instalador ainda)
Um comando amplia uma textura com vários métodos na sua placa, grava cada um como o jogo guarda e faz uma página com todos lado a lado, na mesma superfície 3D, com a mesma luz e o mesmo zoom.
1. No PowerShell, na pasta do ReverseForge (os modelos ocupam cerca de 300 MB; `texture-models` mostra a licença de cada um):
```powershell
$py = "$HOME\ReverseForge\venv-texturas\Scripts\python.exe"
& $py -m pip install -e ".[textures,bc7]"
& $py -m reverseforge.cli texture-models --download --authorized --only pbrify-v4 pbrify-rplksrd-v3 pbrify-span-v4 realistic-rescaler
& $py -m reverseforge.cli texture-trial "C:\caminho\textura.png" C:\teste-3d --scale 2 --format bc3 --device gpu --authorized
```
   Se a textura tiver um mapa normal, acrescente `--normal "C:\caminho\normal.png"`.
2. Abra `C:\teste-3d\preview.html`. Arraste para girar, use a roda para o zoom e as teclas de 1 a 9 para ver um método só. Clique em **Esconder os nomes**, escolha o melhor e só depois mostre os nomes.
3. Repita com três texturas diferentes, cada uma em uma pasta nova: uma parede ou chão, um rosto ou roupa, e uma com letras.

**Mande** `C:\teste-3d\report.json` (tempos, memória e números; sem nome nem caminho da sua textura) e diga qual opção escolheu com os nomes escondidos. **Não mande** `preview.html` nem as imagens: eles contêm a textura do jogo.

**Passa se** todos os métodos terminarem na RTX 5070, a página abrir, e a luz e o zoom mudarem em todos ao mesmo tempo.
**Não passa se** faltar memória sem uma explicação, ou uma imagem sair com outra cor, com emendas ou virada.
**Para desfazer:** apague `C:\teste-3d`. Nada no jogo muda.


### Texturas: o que cada validação prova
| Validação | Estado | O que falta |
| --- | --- | --- |
| **Benchmark isolado dos modelos na RTX 5070** | Concluído pelo dono: 16 de 16 modelos, 56 resultados de cor, normais e mapas de valores. Não repetir | Nada |
| **Validação integrada pelo ReverseForge** | PBRify V4 e SPAN V4, 2x e 4x, pelo motor na RTX 5070 | UltraSharp V2 e RealisticRescaler pelo motor (6s ou 6u), pausa e queda com lote na placa (6u), e o fluxo todo pelo Studio (6t) |
| **Testes automatizados** | Motor e janela, Linux e Windows do GitHub, com imagens nossas. Os modelos reais rodaram só no processador; nos testes da janela a lista de modelos é preenchida pelo teste | Nada que dependa do dono |
| **Validação visual** | Preferências do dono na tabela abaixo: gosto, não medida | Mapas de valores presos pelo motor, e o tecido em roughness, que ficou sem modelo |
| **Validação dentro do jogo** | Uma textura BC3 solta vista no FFXII | Pacotes ZIP feitos pelo motor, outros tipos de mapa, a volta e o FPS (6q, 6r) |

### Motor sem o Studio (pedido de 02/01/2027): o que está em que pé
Quatro coisas diferentes. Uma nunca vale pela outra. Os testes automatizados rodam no Linux e no Windows, sem placa de vídeo.

| Parte | Implementado | Testes automatizados | Aprovado na RTX 5070 | Feito em um jogo |
| --- | --- | --- | --- | --- |
| Diagnóstico (`doctor`) e acerto do ambiente (`tools-align`) | Sim | Sim; os quatro modelos reais só no processador | **Não** | Não se aplica |
| Modelo verdadeiro em fila, log, recibo, resumo e manifesto | Sim | Sim, com modelos reais no processador | **Não** | Não se aplica |
| Pausa, queda do processo e retomada sem refazer o que ficou pronto | Sim | Sim, com um processo derrubado de verdade, no processador | **Não** | Não se aplica |
| Quatro IAs em 2x e 4x pelo motor | Sim | Sim, no processador | PBRify V4 e SPAN V4, em 01/01/2027 | Uma textura BC3, com o Real-ESRGAN |
| Pipeline da pasta até os ZIPs (`texture-pipeline`) | Sim | Sim | **Não** | **Não** |
| Tirar só as texturas pedidas de um pacote | Sim | Sim, com um VBF nosso | Não usa a placa | **Não** com o VBF do jogo |
| Palavras que as correções ensinam | Sim | Sim, e medido com 880 nomes públicos | Não usa a placa | **Não** |
| Cálculo rápido na placa (`--precision fast`) | Sim | Só a diferença na imagem, no processador | **Não**: o ganho de tempo é desconhecido | **Não** |
| Lotes para o chaiNNer e volta aos ZIPs, com PyTorch (`chainner`) | Sim | Sim, com o chaiNNer 0.26.1 real no processador e o PBRify SPAN V4 | **Não** | **Não** |
| Engines do TensorRT (`chainner engines`) | Sim | Só com substitutos; a exportação para ONNX, com os modelos reais no processador | **Não** | **Não** |
| Agente que conduz pelo MCP (`texture_work`) | Sim | Sim, com um servidor de verdade e um cliente do teste; nenhum modelo de linguagem participou | **Não** | **Não** |

### Checkpoint 6p — 01/01/2027: RTX 5070, modelos preferidos e classificação

**Não repetir** os benchmarks já concluídos. Evidência local do dono, conferida pelo GPT: `integration-20270101-190001.zip` (SHA-256 `07eb36514cf03f3612c758f8b97c4c50e1d040b2cf86b86c9a99e878f1295f15`); não anexar imagens, modelos, caminhos do usuário nem o ZIP ao repositório. Motor 5.2.0, branch de desenvolvimento; a versão exata do commit da execução não consta no recibo.

| Prova local | Resultado | Limite |
| --- | --- | --- |
| Inferência nativa DAT e SPAN V4 em 2x/4x | 4/4 via CUDA na RTX 5070 | Uma pedra procedural de 256×256; não é lote de jogo |
| DDS BC3/DXT5 | 6/6 cabeçalhos, tamanho total por blocos e nível 0 conferidos com leitor independente; 512²/10 níveis e 1024²/11 níveis | Não comprova outros formatos nem reintegração |
| Originais | 6/6 tamanhos e SHA-256 conferidos com manifesto | Sem modificação |
| Prévia 3D | HTML 2x e 4x presentes; captura do dono mostra 2x aberto em navegador Windows | Não comprova todos os controles nem o Studio inteiro |
| Inventário em lote | Seis arquivos vistos, sem erro, partial=false, SQLite íntegro | Classificação ampla; sem processamento em lote |

| Modelo | 2x (s) | 4x (s) | VRAM reservada (MiB) | Defeitos apontados |
| --- | ---: | ---: | ---: | --- |
| PBRify V4 DAT | 1,03 | 1,20 | 3310 | halo; detalhe inventado |
| PBRify SPAN V4 | 0,11 | 0,27 | 470 | nenhum detectado |

O relatório mede fidelidade após reduzir e ampliar de novo e aparência, não qualidade universal. O DAT exagerou nesta pedra sintética; não invalida a preferência visual em materiais reais. Os pesos 4x rendem saída 2x por redução; não afirmar que são pesos nativos 2x.

**Histórico do laboratório externo (dono, 01/01):** 16/16 modelos no smoke test da GPU, depois HDcube Compact baixado e hash conferido separadamente; 13 modelos de cor × 4 materiais Poly Haven e quatro referências de interpolação = 56 resultados, 0 falhas. Normais: três materiais e pedra em execução separada, fonte da pedra preservada apesar de 43 pixels com Z negativo (34 abaixo de -0,02); normal RG0/BC1/BC7 não superou as bases no erro angular médio dos casos mostrados. Normal V3 é gerador 1x, não super-resolução. Mapas escalares PBR: primeiro download da pedra sofreu timeout, depois o dono avaliou AO/height de pedra. Não confundir esse laboratório externo com integração nativa. As escolhas do dono são preferências visuais, não uma prova de precisão física.

| Material / mapa | Preferência | Alternativa / observação |
| --- | --- | --- |
| Pedra, madeira, metal / albedo | PBRify V4 DAT | UltraSharp V2; no metal é mais parecido com a referência |
| Tecido / albedo | UltraSharp V2 | único satisfatório |
| Metal / reconstrução criativa | RealisticRescaler | adicionou detalhe bem-vindo, não fidelidade |
| Madeira / roughness, AO | UltraSharp V2 | — |
| Madeira / height | UltraSharp V2 | PBRify V4 |
| Pedra / AO | UltraSharp V2 | PBRify V4 |
| Pedra / height | PBRify V4 | SPAN V4 |
| Tecido / roughness | nenhum satisfatório | pendente |
| Tecido / AO | PBRify V4 | ainda faltou informação |
| Tecido / height | PBRify V4 | UltraSharp V2 |
| Metal / roughness | UltraSharp V2 | — |
| Metal / AO | PBRify V4 | UltraSharp V2 |
| Metal / metalness | PBRify V4 | — |
| Metal / height | UltraSharp V2 | PBRify V4 |
| Sintético / metalness | UltraSharp V2 | SPAN V4 |
| Sintético / roughness | PBRify V4 | — |

**Bugs comprovados, corrigidos depois deste checkpoint (`7ce1f33` a `28a9b1f`, com testes de regressão):** banco do lote guarda albedo=color, normal=normal, roughness/AO/height/metallic=data; apenas normal tem concordância nome/pixels. Os seis mapas de um único material têm seis IDs de material. Plano persistido usa scale=2, method=best, model=x4plus; no código, dados não recebem modelo e o plano pode escolher método clássico. O perfil pedido pelo dono deve ser explícito (DAT, UltraSharp V2, SPAN, RealisticRescaler, 2x/4x); sem fallback silencioso para Lanczos ou Real-ESRGAN, sem download de modelos descartados. UltraSharp local opt-in ainda falta; RealisticRescaler já consta no catálogo, mas falta teste nativo no Windows. Mapas escalares, normais e canais empacotados precisam de guardas, revisão e métricas adequadas; geração de normal pela cor é inferência.

**Próxima ação naquele dia, já feita no código:** tarefas `texture-profile-local` e `texture-semantic-groups`; separar finalidade do mapa, material e categoria de conteúdo, agrupar mapas irmãos, aceitar correções e confiança, pesquisar regras de outros mods/engines, escolher IA por material/finalidade e objetivo com override. Só depois testar lote pequeno, retomada, mipmaps e ZIPs independentes por categoria/escala, com manifesto de conflitos e dependências. Não repetir testes concluídos nem extrair um VBF inteiro para esta prova. A validação em jogo e FPS permanece em `texture-game-validation`; a textura solta BC3 já vista anteriormente não prova um VBF regravado.

## 6q. Um caso inteiro no FFXII, com arquivos soltos (branch `claude/advanced-engine-a`, sem instalador ainda)
Você já viu o jogo aceitar texturas trocadas por fora do pacote. Aqui o motor faz o caminho todo e entrega **só os arquivos mudados**; o VBF não é copiado nem regravado. **Antes:** um carregador de arquivos soltos no jogo, como o [External File Loader](https://www.nexusmods.com/finalfantasy12/mods/170).
1. No PowerShell, na pasta do ReverseForge, trocando o caminho:
```powershell
$py = "$HOME\ReverseForge\venv-texturas\Scripts\python.exe"
& $py -m reverseforge.cli specialist-start "D:\Steam\steamapps\common\FINAL FANTASY XII THE ZODIAC AGE" "texturas crystal 2x" C:\caso-ff12 --authorized
& $py -m reverseforge.cli specialist-go C:\caso-ff12 --authorized
```
   O plano lê o começo de cada textura do pacote. Quanto isso demora em um VBF desse tamanho não foi medido; se parar, o mesmo comando continua.
2. Siga o que `next.say` disser. Os arquivos ficam em `C:\caso-ff12\work\result\open`; copie-os, com as pastas, para `mods\deploy\ff12data` na pasta do jogo. Três fontes dizem essa mesma pasta ([PESQUISA_TEXTURAS.md](PESQUISA_TEXTURAS.md)); se a sua troca funcionou em outra, use a sua e me diga.
3. Repita o `specialist-go`: ele acha os arquivos pelo conteúdo. Abra o jogo, olhe, e diga `specialist-tell C:\caso-ff12 yes` (ou `no`).

**Passa se** a textura maior aparecer no jogo e sumir depois de apagar os arquivos copiados.
**Não passa se** o jogo travar, a textura sair preta, virada ou embaralhada, ou o motor não achar os arquivos copiados. Mande só a saída do `specialist-show C:\caso-ff12`, depois de tirar dela os nomes que você não quiser mostrar.
**Para desfazer:** apague só os arquivos que você copiou.

O mesmo serve para um modelo ou movimento (`"mudar o modelo 3D"`). Isso ainda **não foi visto no jogo** com nenhum arquivo.

## 6r. Mods de texturas por categoria no FFXII (branch `claude/advanced-engine-a`, sem instalador ainda)
Um personagem só, para ser rápido. Detalhes em [TEXTURE_PACKS.md](TEXTURE_PACKS.md). **Antes:** o External File Loader instalado e a 6p feita (modelos no computador).
1. No PowerShell, na pasta do ReverseForge, trocando o caminho do jogo:
```powershell
$py = "$HOME\ReverseForge\venv-texturas\Scripts\python.exe"; $p = "C:\ff12-projeto"
& $py -m reverseforge.cli project-init $p --slug ff12 --title FF12 --authorized
& $py -m reverseforge.cli texture-models --download --only ultrasharp-v2 pbrify-v4 --authorized
& $py -m reverseforge.cli texture-packs take "D:\Steam\steamapps\common\FINAL FANTASY XII THE ZODIAC AGE\FFXII_TZA.vbf" --out C:\ff12-tex --find "**/c1004/**" --authorized
$t = (& $py -m reverseforge.cli texture-set add $p C:\ff12-tex --authorized | ConvertFrom-Json).id
& $py -m reverseforge.cli texture-set scan $p $t --authorized
& $py -m reverseforge.cli texture-kinds sort $p $t --game ffxii
& $py -m reverseforge.cli texture-set settle $p $t --scale 2 --model auto --goal remaster
& $py -m reverseforge.cli texture-set run $p $t --device gpu --authorized
& $py -m reverseforge.cli work-here $p --probe-gpu --authorized
& $py -m reverseforge.cli texture-packs build $p $t --out C:\ff12-mods --title "Teste Vaan" --authorized
```
2. Copie a pasta `mods` do ZIP para a pasta do jogo, abra o jogo e olhe o Vaan.
3. Apague os arquivos da lista `arquivos.sha256` e abra de novo.

**Passa se** o `sort` chamar as texturas de `characters`, o Vaan aparecer com a textura nova e voltar ao normal depois de apagar.
**Não passa se** `take` não achar texturas, `build` disser que um arquivo não serve, ou o jogo travar ou mostrar a textura preta ou embaralhada. Mande a saída do comando que parou.

## 6s. Texturas: um comando confere tudo (branch `claude/advanced-engine-a`, sem instalador ainda)
Use este antes da 6p e da 6r. Ele faz as próprias imagens: nenhum jogo é aberto e nenhuma textura sua é lida.
1. No PowerShell, trocando o caminho da primeira linha:
```powershell
cd C:\caminho\reverseforge-ai
git fetch origin claude/advanced-engine-a; git switch claude/advanced-engine-a; git pull --ff-only; & "$HOME\ReverseForge\venv-texturas\Scripts\python.exe" scripts\verify-textures-local.py --device gpu --download --authorized
```
   Baixa só os modelos que faltarem (até 410 MB nos quatro) e mostra a licença de cada um. O UltraSharp V2 é **só para uso não comercial**. Se você já tem o arquivo, acrescente `--import "C:\caminho\modelo.pth"`.
2. Ele diz `OK`, `FALHOU` ou `PENDENTE` em cada ponto: as cinco falhas, os quatro modelos em 2x e 4x, DDS, normais e dados, parada e continuação, ZIPs, exclusão e SHA-256. Termina com o caminho de um ZIP.
3. Abra `compare\preview.html`, dentro da pasta de mesmo nome do ZIP, e diga qual resultado prefere com os nomes escondidos.

   **Com os modelos que você já tem**, troque `--download` por `--folder "C:\pasta\dos\modelos"`: nada é baixado nem copiado.

**Mande** o ZIP inteiro: só tem imagens feitas pelo script, os números e o nome da placa.
**Passa se** a última linha for `TEXTURES_LOCAL_OK` com 0 pendentes.
**Não passa se** houver `FALHOU`, ou `PENDENTE` em um dos quatro modelos.
**Para desfazer:** apague a pasta `ReverseForge\validation` do seu usuário.

## 6t. Texturas de ponta a ponta no Studio (branch `claude/advanced-engine-a`)
Faça depois da 6s. Use uma **cópia** de 10 a 30 texturas suas, com cor, normal e mapas de valores. Nenhum PowerShell é preciso.
1. Instale o Studio desta branch: artefato **studio-installer-windows** da [execução 53228555589](https://github.com/reverseai001/reverseforge-ai/actions/runs/53228555589), disponível até 09/01/2027. Confira o código como na etapa 2; deve ser `52c46424b7cd0121771e061ce3dc506ef6122fdd947657ce7f40dd4348e2629d`.
2. **Texturas IA**, **Usar uma pasta inteira**: escolha a cópia. Em **Modelos**, indique a pasta dos quatro modelos. Eles devem aparecer como presentes, sem download.
3. **Objetos, materiais e mapas:** classifique e corrija uma textura errada. Classifique de novo: a correção deve ficar.
4. **Perfis e regras:** copie o perfil, mude a ordem de um material, salve e use na pasta. Feche e abra o Studio: tudo deve continuar lá.
5. Marque duas ou três texturas, **Testar modelos**, com os quatro. Compare em 2D e em **Ver em 3D**. Em um resultado de que gostou, use **Só neste material**.
6. **Fazer tudo** em 2x. Pause no meio, feche o Studio, abra e continue. Depois faça também em 4x.
7. Em **Normais e dados**, escolha a IA em teste, mapa por mapa. Roughness, AO, height e metalness devem dizer que é um teste; um mapa empacotado deve ficar no original, com o motivo.
8. **Criar pacotes** por categoria, em 2x e 4x. **Conferir ZIPs** deve dizer que 2x e 4x são alternativas. **Liberar espaço** deve mostrar o tamanho antes e deixar os originais e o plano.

**Mande** o que falhou, com a tela, e o pacote do **Diagnóstico**. Diga quais modelos preferiu. **Não mande** texturas de jogos.
**Passa se** as oito etapas terminarem na RTX 5070 e os originais ficarem iguais.
**Não passa se** um modelo que falta for trocado por outro, uma parada perder o que já estava pronto, ou algo for apagado sem estar na lista.
**Para desfazer:** exclua o projeto de teste no Studio. Os modelos ficam onde estavam.

## 6u. O motor sem o Studio (branch `claude/advanced-engine-a`)
Tudo no PowerShell, com o Studio fechado. As partes 1 a 3 usam imagens feitas pelo próprio teste. Nada é baixado, menos o pacote que faltar na parte 1, e só depois do seu código.

**0. Preparar.** Troque os três caminhos:
```powershell
cd C:\caminho\reverseforge-ai
$env:PYTHONPATH = (Get-Location).Path
$amb = "$HOME\ReverseForge\venv-texturas"
$lab = "C:\caminho\FF12-Lab\gpu-env"
$py = "$amb\Scripts\python.exe"
git fetch origin claude/advanced-engine-a; git switch claude/advanced-engine-a; git pull --ff-only
```
**1. Acertar o ambiente.** O segundo comando não muda nada: mostra em `add` o que falta e em `code` o código. Se `status` for `aligned`, pule o terceiro:
```powershell
& $py -m reverseforge.cli tools-use $amb --authorized
& $py -m reverseforge.cli tools-align --also $lab
& $py -m reverseforge.cli tools-align --also $lab --approve CODIGO --authorized
```
**2. Diagnóstico**, com uma imagem pequena em cada modelo:
```powershell
& $py -m reverseforge.cli texture-models --folder "C:\pasta\dos\quatro\modelos" --authorized   # só se eles ainda não aparecem
& $py -m reverseforge.cli doctor --device gpu --infer --also $lab
```
**3. Conferir o motor na placa**, com pausa e queda no meio do lote:
```powershell
& $py scripts\verify-engine.py --device gpu --also $lab --authorized
& $py scripts\verify-engine.py --list                                        # as etapas
& $py scripts\verify-engine.py --device gpu --only pause crash --authorized  # só algumas; cada uma vale sozinha
```
Para comparar só o cálculo rápido com o normal, em tempo, memória e imagem:
```powershell
& $py scripts\verify-engine.py --device gpu --only speed --authorized
```
O ZIP traz, para cada modelo, uma imagem com o normal, o rápido e a diferença aumentada 32 vezes. O rápido só vira padrão depois que você vir isto.

Se `pause` ou `crash` disser `PENDENTE` porque o lote acabou cedo demais, acrescente `--batch 200`.

**4. Um caso seu, do pacote do jogo aos ZIPs.** O jogo só é lido:
```powershell
& $py -m reverseforge.cli texture-pipeline recipe > C:\ff12\receita.json
notepad C:\ff12\receita.json                                                 # troque os caminhos; comece com um mapa só
& $py -m reverseforge.cli texture-pipeline plan C:\ff12\receita.json --authorized
& $py -m reverseforge.cli texture-pipeline run C:\ff12\receita.json --authorized --follow
& $py -m reverseforge.cli texture-pipeline run C:\ff12\receita.json --authorized --follow   # de novo: nada deve ser refeito
```
**Mande** o ZIP `motor-...zip` da parte 3 e a resposta do `doctor`. **Não mande** texturas do jogo.
**Passa se** a parte 2 terminar com `"ready": true`, a parte 3 com `ENGINE_OK` e 0 pendentes, e a segunda passada da parte 4 disser que já estava pronto.
**Não passa se** uma textura pronta for refeita depois da pausa ou da queda, ou se fila, log e pacote disserem modelos diferentes.
**Isto não prova** nada dentro do jogo: para isso, as etapas 6q e 6r.
**Para desfazer:** apague as pastas da receita. Para tirar um pacote acrescentado na parte 1: `& $py -m pip uninstall etcpak`.

## 6v. Produção 2x com o chaiNNer (branch `claude/advanced-engine-a`)
Tudo no PowerShell, com o Studio e o chaiNNer fechados. O que é cada coisa: [CHAINNER.md](CHAINNER.md). O jogo só é lido.

**0. Preparar**, uma vez por janela do PowerShell. Troque os caminhos se forem outros:
```powershell
cd C:\ReverseAI\ReverseForge-Lab
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$env:PYTHONPATH = (Get-Location).Path; $env:PYTHONUTF8 = "1"
$py = "C:\ReverseAI\FF12-Lab\gpu-env\Scripts\python.exe"
git fetch origin claude/advanced-engine-a; git switch claude/advanced-engine-a; git pull --ff-only
function rf { & $py -m reverseforge.cli @args }
```
**1. O chaiNNer.** Na janela dele: Dependency Manager, instale **PyTorch**, **ONNX** e **TensorRT** no Python integrado. Depois abra Settings uma vez e feche o programa.
```powershell
rf texture-models --folder "C:\ReverseAI\FF12-Lab\models" --authorized   # só aponta para os quatro modelos; nada é copiado
rf chainner env --authorized
```
Procure `"usable": true`, `"made_for": true` e, em `tensorrt_numbers`, `fp16` e `bf16`. O que faltar aparece em `notes`. Se ele não achar o programa, acrescente `--program "C:\...\chaiNNer.exe"` a este e aos próximos comandos.

**2. A engine que você já compilou.** Ela fica onde está e nada é compilado de novo:
```powershell
rf chainner adopt "C:\ReverseAI\FF12-Lab\models\TensorRT\4x-PBRify_UpscalerV4_BF16_RTX5070_256.engine" --model pbrify-v4 --precision bf16 --authorized
rf chainner speed --models pbrify-v4 --authorized | Out-File C:\ReverseAI\FF12-Lab\velocidade.json -Encoding utf8
```
No primeiro, procure `state` (`ready` ou `refused`, com o motivo em `why`) e `behaves_like`, que diz se ela calcula mesmo como BF16. No segundo, `faster_in_a_long_batch` diz quem ganha em lote e `tensorrt_pays_from_megapixels`, a partir de que tamanho. Se a engine for recusada, pule o `speed` e siga com PyTorch.

**3. Ver o que há no jogo.** Lê nomes, tabelas e modelos do pacote. A primeira vez demora mais:
```powershell
$lab = "C:\ReverseAI\FF12-Lab"; $vbf = "C:\Program Files (x86)\Steam\steamapps\common\FINAL FANTASY XII THE ZODIAC AGE\FFXII_TZA.vbf"
rf chainner inventory $vbf --game ffxii --csv $lab\inventario2.csv | Out-File $lab\inventario2.json -Encoding utf8
$i = Get-Content $lab\inventario2.json -Raw | ConvertFrom-Json; $i.mapas; $i.package_says; $i.measures.map; $i.measures.stuff
```
- Em `mapas`, `Normal` deve subir cerca de 3.036 e `Specular` cerca de 3.000. Cor deve cair, e desconhecidos devem subir.
- Em `package_says`, `tables` deve mostrar dois números. Um texto no lugar do número, `not_read` alto ou `samplers_not_known` diz o que ainda não entendemos: **mande só esse bloco**, que não tem nomes de arquivos.

**3b. Medir a precisão.** Faça a seção [6w](#6w-o-reconhecimento-medido-no-seu-jogo-branch-claudeadvanced-engine-a) antes da produção em massa. Depois dela, o primeiro lote está na [6x](#6x-o-primeiro-lote-real-2x-branch-claudeadvanced-engine-a), que detalha a parte 4 abaixo.

**4. O primeiro lote.** Pequeno, com materiais conhecidos: troque `Buscar = "**/c1004/**"` por `Primeiro = 12`. Ou escolha um personagem ou mapa em `$k.Buscar`:
```powershell
Set-ExecutionPolicy -Scope Process Bypass      # vale só para esta janela
$k = @{ Projeto = "C:\ReverseAI\FF12-Lab\projeto"; Texturas = "C:\ReverseAI\FF12-Lab\texturas"; Saida = "C:\ReverseAI\FF12-Lab\lotes"; Pacote = $vbf; Buscar = "**/c1004/**" }
.\scripts\produzir.ps1 @k -SoInventario                     # tira essas texturas, classifica e para
.\scripts\produzir.ps1 @k -Limite 20 -Lotes 1               # um lote
.\scripts\produzir.ps1 @k -Zips C:\ReverseAI\FF12-Lab\zips  # o resto, e um ZIP por categoria
```
- Ele usa o mais rápido que a parte 2 mediu. `-Motor pytorch` ou `-Motor tensorrt` decide por você. `-Onde theme=monstros` e `-Modelo pbrify-v4` escolhem texturas. Se o chaiNNer não for achado: `-ChaiNNer "C:\...\chaiNNer.exe"`.
- Parou, caiu a luz, apertou Ctrl+C: repita o mesmo comando.
- Em outra janela, para acompanhar: `Get-Content C:\ReverseAI\FF12-Lab\lotes\producao.json`.
- Para outras texturas do jogo, use outra pasta em `Projeto`, `Texturas`, `Saida` e `Zips`.

Corrigir uma pasta inteira, antes do primeiro lote:
```powershell
$p = $k.Projeto; $t = (rf texture-set add $p $k.Texturas --authorized | ConvertFrom-Json).id
rf texture-kinds correct $p $t --where "path=**/pasta/**" --to object=ground stuff=stone
```
As palavras: `object` aceita `ground`, `sky`, `architecture`, `walls`, `vegetation`, `water`, `characters`, `skin`, `clothes`, `weapons`, `creatures`, `objects`, `interface`, `effects`, `other`; `stuff` aceita `stone`, `wood`, `fabric`, `metal`, `skin`, `hair`, `leather`, `glass`, `sand`, `earth`, `water`, `plant`, `other`.

**Ajustar uma chain à mão**, no lugar do segundo comando da parte 4:
```powershell
$lote = (rf chainner prepare $p $t --limit 20 --out $k.Saida --authorized | ConvertFrom-Json).batch
Invoke-Item $lote                     # abra chain.chn no chaiNNer, ajuste e aperte Run
rf chainner take $lote --authorized
rf chainner clean $lote               # mostra o que sairia; com --authorized, apaga
```

**5. No jogo.** Instale um ZIP no Vortex, com o External File Loader, e abra o jogo.

Se algo falhar, este teste separa o programa do jogo, com sete imagens pequenas: `& $py scripts\verify-chainner.py --models pbrify-v4 --authorized`.

**6. A organização dos mods que você já tem**, só pastas e quantidades:
```powershell
Get-ChildItem "$env:APPDATA\Vortex\finalfantasy12\mods" -Recurse -File -Include *.dds,*.phyre | Group-Object { ($_.FullName.Substring("$env:APPDATA\Vortex\finalfantasy12\mods".Length+1) -split '\\' | Select-Object -SkipLast 1 | Select-Object -First 9) -join '/' } | Sort-Object Count -Descending | Select-Object Count,Name -First 80 | Out-File C:\ReverseAI\FF12-Lab\vortex-pastas.txt
```
**Mande** a resposta do `env` e do `adopt`, `velocidade.json`, `lotes\producao.json` e o `vortex-pastas.txt`. **Não mande** texturas do jogo nem dos mods.
**Passa se** a parte 4 terminar com `Estado: finished` sem linhas `FALTA`, `RECUSADA` ou `ERRO`, e o jogo mostrar a textura nova. A engine ser recusada, ou perder no tempo, não reprova: é uma resposta.
**Não passa se** a cor mudar ou aparecer uma emenda.
**Para desfazer:** tire o ZIP pelo Vortex. As pastas em `FF12-Lab` criadas aqui são `projeto`, `texturas`, `lotes` e `zips`; as engines ficam em `$HOME\ReverseForge\chainner\engines`.

## 6w. O reconhecimento medido no seu jogo (branch `claude/advanced-engine-a`)
Um comando, rodado duas vezes. Ele só lê o jogo. O que é cada coisa: [RECONHECIMENTO.md](RECONHECIMENTO.md), 8.

**0. Preparar:** a parte 0 da seção 6v.

**1. Primeira rodada.** Baixa o DINOv2 small (88 MB, Apache-2.0), separa a amostra, olha as texturas de cor e monta duas pastas:
```powershell
Set-ExecutionPolicy -Scope Process Bypass      # vale só para esta janela
$v = @{ Projeto = "C:\ReverseAI\FF12-Lab\visao"; Saida = "C:\ReverseAI\FF12-Lab\validacao"; Pacote = "C:\Program Files (x86)\Steam\steamapps\common\FINAL FANTASY XII THE ZODIAC AGE\FFXII_TZA.vbf" }
.\scripts\validar-visao.ps1 @v -Instalar -Dinov3
```
`-Dinov3` também baixa e usa o DINOv3 small (86 MB), que levou os rótulos de objeto mais longe no benchmark público, e registra nesse computador que você aceita a licença da Meta. Sem ele, só o DINOv2 é usado. Se parar no meio, repita o comando.

**2. Você rotula**, em `C:\ReverseAI\FF12-Lab\validacao`, olhando a pasta `folhas` de cada uma e usando as palavras de `palavras.txt`:
- `amostra\rotular.csv` **mede**. 200 linhas; 60 já ajudam. Comece pela coluna `mapa`.
- `folhas\rotular.csv` **ensina**. 60 linhas, cada uma representa muitas texturas.
- Se não der para saber, escreva `nao sei`. Linha vazia não conta.

**3. Segunda rodada:** o mesmo comando. O `-Qwen 4b` é opcional (mais 3 GB): mede as sugestões do Qwen3-VL, que não viram resposta.

**Mande** as linhas que ele escreve no fim e os arquivos `4-olhar.json`, `7-medida.json`, `8-ensinar.json`, `9-dinov2.json`, `9-dinov3.json`, `10-qwen.json` e `11-final.json` que existirem: só têm números. **Não mande** `2-antes`, `5-depois`, `6-folhas`, `12-inventario`, as figuras nem os CSV: citam ou mostram o jogo.
**Passa se** a linha “Mapas que iriam por engano para um modelo de cor” disser 0, com pelo menos 30 mapas rotulados.
**Não passa se** ela disser outro número. Não produza em massa nesse caso.
**O que a precisão decide:** se um modelo visual acertar menos de 90% no seu jogo, ele fica desligado (`-SemVisao` em `produzir.ps1`), e isso também é uma resposta.
**Em seguida:** a [6x](#6x-o-primeiro-lote-real-2x-branch-claudeadvanced-engine-a), que usa o que foi aprendido aqui.
**Para desfazer:** apague `FF12-Lab\visao` e `FF12-Lab\validacao`. Os modelos ficam na pasta de modelos do ReverseForge; os vetores, em `$HOME\ReverseForge\texture-vectors`.

**Resultado da primeira rodada (dono, 02/01/2027):** concluída no FFXII real. 2.099 modelos lidos, 33.792 texturas medidas, 9.128 imagens vistas por DINOv2 e DINOv3 na RTX 5070 ([BENCHMARK 52](BENCHMARK.md)). 60 figuras representam 3.721 das 10.018 texturas sem resposta. **Não repita.** Falta a parte 2 (rotular) e a 3 (segunda rodada). O acerto ainda não foi medido.

## 6x. O primeiro lote real 2x (branch `claude/advanced-engine-a`)
Depois da [6w](#6w-o-reconhecimento-medido-no-seu-jogo-branch-claudeadvanced-engine-a), com a linha “Mapas que iriam por engano para um modelo de cor” em 0. O plano maior é o [PR #80](https://github.com/reverseai001/reverseforge-ai/pull/80), fase B. O jogo só é lido.

**O que já vem da 6w, sem refazer:** os rótulos de `folhas`, as figuras já olhadas e as tabelas e modelos do pacote. Ficam em `$HOME\ReverseForge`, não no projeto. **Não apague essa pasta.** `visao` e `validacao` podem sair depois. Os rótulos de `amostra` só medem e não entram sozinhos (parte 7).

**0. Preparar:** as partes 0 e 1 da [6v](#6v-produção-2x-com-o-chainner-branch-claudeadvanced-engine-a), uma vez. Depois, nesta janela:
```powershell
Set-ExecutionPolicy -Scope Process Bypass
$lab = "C:\ReverseAI\FF12-Lab\lote1"; New-Item -ItemType Directory -Force $lab | Out-Null
$vbf = "C:\Program Files (x86)\Steam\steamapps\common\FINAL FANTASY XII THE ZODIAC AGE\FFXII_TZA.vbf"
$k = @{ Projeto = "$lab\projeto"; Texturas = "$lab\texturas"; Saida = "$lab\lotes"; Pacote = $vbf; Motor = "pytorch" }
```
**1. Escolher e conferir, sem usar a placa.** Doze materiais já reconhecidos, com todos os mapas:
```powershell
.\scripts\produzir.ps1 @k -Primeiro 12 -SoInventario
```
- `dinov2-small: 0 figuras novas` prova que o que foi visto na 6w está sendo usado. Um número maior só quer dizer que a 6w não olhou todas.
- `PLANO` diz quantas texturas vão para cada modelo; `ORIGINAL`, as que ficam como estão e por quê.
- `Mapas que nao sao cor e iriam para um modelo de cor` tem de ser **0**. Se não for, pare e mande a linha.
- `Lista para conferir` é um CSV com a resposta de cada textura. Olhe as colunas `mapa` e `material`; classe errada se corrige agora (parte 5).

Para ver no jogo com facilidade, prefira um personagem ou lugar que você conhece: troque `-Primeiro 12` por `-Buscar "**/c1004/**"`, com outra pasta em `$lab`.

**2. Um lote, e olhar:**
```powershell
.\scripts\produzir.ps1 @k -Limite 20 -Lotes 1 -Folhas "$lab\folhas-1"
```
Abra `folhas-1`. Cada linha mostra original e resultado, inteiros e no tamanho real. `conferir.csv` diz que número é que arquivo, e a coluna `olhar primeiro` traz o que o motor estranhou.

**3. O resto e os ZIPs.** `-Zips` e `-Folhas` pedem sempre pastas novas:
```powershell
.\scripts\produzir.ps1 @k -Limite 20 -Folhas "$lab\folhas-2" -Zips "$lab\zips-1.0.0"
```
Parou no meio: repita o comando, com outro nome em `-Folhas` se a pasta já existir.

**4. Aprovar.** Todas as linhas precisam valer:

| O quê | Aprovado | Reprovado |
| --- | --- | --- |
| Fim do comando | `Estado: finished`, sem `FALTA`, `RECUSADA` nem `ERRO` | Qualquer uma dessas linhas |
| Conta fechada | Prontas + `ORIGINAL` explicam todas as texturas do inventário | Alguma textura sem explicação |
| Mapas técnicos | Nenhum normal, specular ou `_dir` nas folhas | Um só já reprova **a regra**, não só a textura |
| Cor e brilho | Iguais ao original a olho | Cor mudada, mais claro ou mais escuro |
| Detalhe | Mais nítido sem inventar | Desenho, letra ou rosto que não existia; halo; grão exagerado |
| Emendas | Nenhuma linha no meio nem na borda que se repete | Linha visível |
| Recortes (grades, cabelo, folhas) | Borda limpa, mesmos furos | Franja, furo fechado |
| ZIP | `Instalam em qualquer ordem: True` | `False` |
| No jogo, pelo Vortex e External File Loader | Textura nova aparece, sem falha por 10 minutos, e a mudança de área funciona | Textura preta, rosa, trocada ou piscando; travamento |
| Volta | Desativar o ZIP devolve o original | Não devolve |

**Decisão por modelo:** sem reprovação, o modelo segue para o lote de centenas. Um ou dois defeitos de imagem: corrija só essas (parte 5). O mesmo defeito em três ou mais texturas do mesmo modelo ou material: pare esse grupo e me mande a descrição, porque a causa é a regra. Mapa técnico em modelo de cor: pare tudo.

O automático usa a sua ordem: UltraSharp V2 em geral e em tecido; PBRify V4 em pedra, madeira e metal. **PBRify SPAN V4 e RealisticRescaler não entram sozinhos:** são as alternativas da parte 5.

**5. Corrigir só o que saiu ruim.** `$x` é o caminho copiado de `conferir.csv`. Cópias com o mesmo conteúdo vão junto:
```powershell
$p = $k.Projeto; $t = (rf texture-set add $p $k.Texturas --authorized | ConvertFrom-Json).id
$x = "gamedata/.../nome.dds"
```
| Problema | Comando |
| --- | --- |
| Classe errada | `rf texture-kinds correct $p $t --paths $x --to map=normal` (ou `stuff=metal`, `object=walls`). Vale também para os próximos projetos |
| Emenda na borda de algo que se repete | `.\scripts\produzir.ps1 @k -Refazer $x -Bordas repetir -Folhas "$lab\folhas-r1"` |
| Outro modelo | `rf texture-set settle $p $t --paths $x --model realistic-rescaler` (`pbrify-v4`, `pbrify-span-v4`, `ultrasharp-v2`) |
| Nenhum modelo serve | `rf texture-set settle $p $t --paths $x --model keep` |
| Voltar atrás nas duas últimas | `rf texture-set settle $p $t --paths $x --model auto` |
| `RECUSADA` ou `FALTA` | `.\scripts\produzir.ps1 @k -Repetir`. Se voltar, troque o modelo ou use `keep` |

Depois, refaça só o que mudou e monte a versão seguinte:
```powershell
.\scripts\produzir.ps1 @k -Folhas "$lab\folhas-3" -Zips "$lab\zips-1.0.1" -Versao 1.0.1
```
- O que estava pronto não é refeito. Os ZIPs são remontados dos resultados guardados; no Vortex, troque só o da categoria corrigida.
- `IGUAL` quer dizer que a mesma configuração deu a mesma imagem: mude as bordas ou o modelo.
- Enquanto o novo resultado não é aceito, vale o anterior.

**6. Mande** as linhas `PLANO`, `ORIGINAL` e `Mapas que nao sao cor…` da parte 1, a tabela da parte 4 preenchida e a saída disto, que só tem números:
```powershell
Get-Content "$lab\lotes\producao.json" -Raw | ConvertFrom-Json | Select-Object state,batches,taken,seconds,seconds_for_each_texture | ConvertTo-Json
```
**Não mande** texturas, folhas nem CSV.

**7. Só depois da minha resposta sobre a 6w**, para os rótulos de `amostra` também ensinarem:
```powershell
rf texture-sample score C:\ReverseAI\FF12-Lab\validacao\amostra --learn --authorized
```
Depois disso a amostra não mede mais nada. Se o classificador ainda precisar de correção, ela é a única régua: espere.

**Para desfazer:** tire o ZIP pelo Vortex e apague `FF12-Lab\lote1`. O que foi aprendido fica em `$HOME\ReverseForge`.

## 6o. O especialista guiado no Skyrim (branch `claude/advanced-engine-a`, sem instalador ainda)
**Antes:** a 6n feita, e o Skyrim instalado pela Steam. O motor não escreve na pasta do jogo: quem copia é você.
1. No PowerShell, na pasta do ReverseForge, trocando o caminho pelo do seu Skyrim:
```powershell
python -m reverseforge.cli specialist-start "D:\Steam\steamapps\common\Skyrim Special Edition" "mudar o modelo 3D de uma espada" C:\caso-1 --authorized
python -m reverseforge.cli specialist-go C:\caso-1 --authorized
```
2. Siga só o que `next.say` disser, e repita o segundo comando depois de cada passo.
3. No fim: `python -m reverseforge.cli specialist-tell C:\caso-1 yes` (ou `no`).

**Passa se** cada mensagem bastar para saber o que fazer, a mudança aparecer no jogo e a volta indicada desfizer tudo.
**Não passa se:** um passo pedir algo que você não entende, o motor disser que está pronto sem estar, ou algum arquivo do jogo mudar sem você copiar. Anote a frase de `next.say` em que travou.

## 6m. Pacotes de um jogo seu (branch `claude/advanced-engine-a`, sem instalador ainda)
**Antes:** o código da branch (`git fetch`, depois `git switch claude/advanced-engine-a`) e um jogo seu já instalado. Nada é escrito na pasta do jogo.
1. Escolha um pacote e liste-o, trocando o caminho pelo seu:
```powershell
python -m reverseforge.cli pack-list "C:\caminho\FFX_Data.vbf" --limit 5 > lista.txt
python -m reverseforge.cli pack-list "C:\caminho\pakchunk0-Windows.utoc" --limit 5 > lista-ue.txt
python -m reverseforge.cli pack-list "C:\caminho\basegame_1_engine.archive" --limit 5 > lista-red.txt
```
2. Copie um arquivo pequeno da lista para uma pasta vazia: `pack-take PACOTE "caminho/da/lista" C:\teste --authorized`.
3. Confira no `FFX_Data.vbf`: `header_agrees` é `true` e `damaged` é `0`.

**Passa se:** a lista aparece em menos de um minuto; `damaged` é 0; o arquivo copiado abre ou tem o começo esperado. Um pacote criptografado deve responder que está criptografado; isso também é acerto.
**Não passa se:** aparecer um erro sem explicação ou `damaged` maior que 0 em um jogo que funciona.
**O que mandar:** só `count`, `bytes`, `damaged`, `header_agrees`, `about` e o tempo. Não mande arquivos do jogo.
**Para desfazer:** apague `C:\teste` e as listas. O jogo não foi alterado.

## 5r. O que dá para modernizar (versão 5.0.0 ou mais nova)
1. **Mods & jogos → Analisar jogo ou programa**, em um jogo vinculado e indexado: **O que dá para modernizar**.
2. Confira se o que aparece em "Visto" é verdade nesse jogo: motor, API gráfica, texturas soltas, DLSS, FSR ou XeSS, carregador de mods.
3. Anote qualquer linha errada ou otimista demais. "Há um caminho" não é promessa de resultado.

## 5q. Antigravity (versão 5.0.0 ou mais nova)
Só se você tem uma conta do Google com acesso ao Antigravity. Em contas pessoais, o Google avisa que pode usar o que você envia para melhorar os produtos dele: comece com um projeto de teste.
1. **Contas de IA → Antigravity → Instalar**. Confira o endereço e o tamanho e aprove. A linha passa a **Sem login**.
2. **Entrar**. A página do Google abre no navegador. No fim, a linha diz **Conectada**.
3. Se você já usa o Antigravity no terminal, veja se ele continuou como estava e anote: não é documentado se os dois dividem o login.
4. **Chat com IA → Nova conversa**, conta **Antigravity**, modo **Assistido**: peça "crie um arquivo nota.txt com uma frase". A pergunta tem de aparecer antes do arquivo. Recuse uma vez e permita na outra.
5. Troque o modelo e o esforço e mande outra mensagem. Em **Uso das assinaturas**, o limite aparece como desconhecido: está certo assim.
6. **Equipe de IA** com o Claude Code executando e o Antigravity revisando, numa tarefa pequena.
7. Se aparecer um limite do plano, anote o texto exato: ele nunca foi visto com uma conta real.

## 6. Google Drive
Siga a seção 1 de [CONFIGURACAO.md](CONFIGURACAO.md) para conectar. Depois:
```powershell
python -m reverseforge.cli drive-status --allow-network
python scripts\drive-pilot.py --mib 40 --authorized
python scripts\shared-pilot.py --authorized
```
Teste também uma queda: comece um envio grande com `transfer-run`, desligue a rede no meio, ligue de novo e repita o mesmo comando.

**Passou se** aparecem `DRIVE_OK` e `SHARED_OK`, e o envio interrompido continua de onde parou. As pastas dos pilotos ficam no Drive até você decidir.

## 7. RTX 5070
**Validado em 28/12/2026 no computador do dono.** `scripts/verify-upscale.py --device gpu` terminou com `UPSCALE_OK (gpu)`: os dois modelos, 2x e 4x, `fp16`, recuperação quando falta memória de vídeo e um job completo. Tempos e memória estão em [STATUS.md](STATUS.md). As imagens desse teste são geradas por cálculo. Em 01/01/2027 o dono ampliou também uma textura real do FFXII na mesma placa: Lanczos 1,14 s, `x2plus` 7,22 s e `x4plus` 10,85 s. Isso prova que os modelos rodam ali; não diz qual fica mais bonito. Para isso, veja a 6p.

**Validação independente em 01/01/2027.** O dono rodou a 5.2.0 na RTX 5070, e o GPT analisou os arquivos do pacote `integration-20270101-190001.zip`. O pacote não está no repositório; os números abaixo são os do relatório.

| | 2x | 4x | Memória reservada na placa |
| --- | --- | --- | --- |
| PBRify Upscaler V4 (DAT) | 1,03 s | 1,20 s | cerca de 3.310 MiB |
| PBRify SPAN V4 | 0,11 s | 0,27 s | cerca de 470 MiB |

- **Confirmado:** CUDA na placa; quatro execuções de IA sem falha; seis DDS BC3 com cabeçalho, dimensões e tamanho dos mipmaps certos (512×512 com 10 níveis, 1024×1024 com 11); SHA-256 das seis texturas originais igual; visualizador 3D funcionando; banco SQLite íntegro.
- **Achado:** cinco falhas. Estão corrigidas na branch, cada uma com um teste em `tests/test_texture_profiles.py`, e **a correção ainda não rodou no computador do dono** (6s).
- **Não prova:** nada dentro de um jogo.

### Em que pé está cada parte
| Parte | Implementado | Testes automáticos | RTX 5070 | Conferido por outro (GPT) | Dentro do jogo | Situação |
| --- | --- | --- | --- | --- | --- | --- |
| PBRify V4 DAT e SPAN V4, 2x e 4x | sim | sim | **sim** | **sim** | não | pronto |
| UltraSharp V2 e RealisticRescaler no mesmo fluxo | sim | sim, e modelos reais no processador | não | não | não | falta a placa |
| DDS BC3, mipmaps e cabeçalho | sim | sim | **sim** | **sim**, seis arquivos | uma textura, feita por fora do pacote | pronto |
| DDS BC1, BC4, BC5, BC7 e cabeçalho DX10 como os do original | sim | sim | não | não | não | falta a placa |
| Originais intactos, por SHA-256 | sim | sim | **sim** | **sim**, seis arquivos | – | pronto |
| Finalidade, material e conteúdo separados (falha 1) | sim | sim | não | a falha, sim; a correção, não | – | falta o dono |
| Mapas do mesmo material juntos (falha 2) | sim | sim | não | a falha, sim; a correção, não | – | falta o dono |
| Plano sem `x4plus`, perfis editáveis (falha 3) | sim | sim | não | a falha, sim; a correção, não | – | falta o dono |
| Comparação sem Lanczos (falha 5) | sim | sim | não | a falha, sim; a correção, não | – | falta o dono |
| Sem modelo, o original fica e o plano diz por quê | sim | sim | não | não | – | falta o dono |
| Lote que para e continua | sim | sim | não | não | – | falta o dono |
| Mods separados, conflitos e exclusão dos temporários | sim | sim | não | não | não | falta um jogo |
| Telas do Studio para perfis e regras | parte: modelo, normais e dados | no navegador do GitHub | não | não | – | parcial; regras só por comando |
| Escolha por categoria a partir das notas do laboratório do dono | o lugar existe (perfis) | sim | – | – | – | **pendente**: as notas não estão no projeto |

Não é preciso instalar mais nada nem repetir o teste. O ambiente `venv-texturas` fica como está, e o CUDA Toolkit não é necessário. Para repetir depois de uma atualização de driver:
```powershell
& "$HOME\ReverseForge\venv-texturas\Scripts\python.exe" scripts\verify-upscale.py --device gpu --authorized
```
Em outro computador, sem PyTorch, use a seção 1c de [CONFIGURACAO.md](CONFIGURACAO.md). Ela precisa de 16 GB livres durante a instalação. Se o seu nome de usuário do Windows tiver acento, veja também a seção 1b.

**Falta, com o worker do Studio:** na 4.4.0 o worker com Python 3.11 não começou. Em **Workers**, inicie o worker local; ele deve mostrar o Python e ficar ligado. Se não ligar, a tela diz o motivo e a tarefa espera na fila.

**Falta, com texturas suas:** no Studio, amplie uma textura em **Texturas IA** e olhe o resultado no comparador, com zoom, nas bordas e na transparência. O original não é alterado.

**Passou se** o resultado parece com o original, sem emendas nem mudança de cor. Anote se o computador ficou utilizável durante o trabalho.

## Resultado
Copie esta tabela no chat, preenchida, com as linhas finais dos pilotos:

| Etapa | Passou, falhou ou não testado | Observação |
| --- | --- | --- |
| 2. Studio | | |
| 3. Claude Code | | |
| 4. Codex | | |
| 5g. Diagnóstico | | |
| 5k. Corrigir um mod e desempenho | | |
| 5l. Pacote | | |
| 5m. Backup e continuidade | | |
| 5n. Limpeza | | |
| 5o. Novidades da 4.8 (anote os tokens) | | |
| 5p. Novidades da 4.9 | | |
| 5t. Perguntas sem IA e Drive (anote tokens e tempo) | | |
| 5u. Mod Organizer 2 e pacotes | | |
| 5v. Plano de um mod | | |
| 5w. Resultados de texturas | | |
| 5x. Sino de atividades | | |
| 5y. Instalar e remover ferramentas | | |
| 5z. Análise guiada | | |
| 6a. Google Drive e backup | | |
| 6b. Atualização do Studio | | |
| 6c. Memória e histórico | | |
| 6d. Motor e edição do Skyrim | | |
| 6e. Workers, tempos e movimento | | |
| 6f. Resultados, diferenças e arquivos | | |
| 6g. Modelo e esforço recomendados | | |
| 6h. Situação dos mods | | |
| 6i. Tela do mod e comparação | | |
| 6j. Tarefa de IA em um painel só | | |
| 5f. Jogos instalados | | |
| 5c. Pesquisa de mods | | |
| 5. Agentes no Studio | | |
| 5. Duas janelas | | |
| 5b. Equipe de IA | | |
| 5h. Desenvolvimento persistente | | |
| 5d. Tokens (anote os números) | | |
| 5j. Custo de uma tarefa (anote os números) | | |
| 5e. Oficina de mods | | |
| 5i. Do pedido ao mod | | |
| 6. Google Drive | | |
| 6s. Texturas, um comando (mande o ZIP) | | |
| 7. Uma textura sua | | |
| GB livres no início e no fim | | |

Se algo falhar no Studio, abra **Diagnóstico**, clique no erro e em **Exportar este erro**. Confira as partes antes de enviar.

Uma falha não estraga o resto: pare naquela etapa, copie a mensagem e siga para a próxima que não depende dela.

## Se quiser desfazer
Nada disso é automático; você decide.
- **Studio:** Aplicativos instalados, no Windows. Seus projetos ficam.
- **RTX:** a pasta `ReverseForge` do seu usuário tem o ambiente da placa (`venv`) e os modelos (`models`); o deste roteiro é `venv-texturas`. Ela também tem a lista de projetos, as contas do Studio (`agents`) e o que mais você instalou, então não apague a pasta inteira.
- **Drive:** as pastas dos pilotos podem ir para a lixeira pelo site do Drive. `drive-disconnect --allow-network` desconecta sem apagar nada.

## 6y. Onde vai o tempo do reconhecimento (opcional, branch `claude/advanced-engine-a`)
Não atrasa a 6w nem a 6x: faça quando o computador estiver livre. Mede leitura, decodificação, preparo, modelo e armazenamento em 1.500 texturas espalhadas pelo pacote. Só lê o pacote e o `eyes.db`; o armazenamento é medido em um arquivo temporário. Recusa-se a começar se a placa estiver ocupada ou se o `eyes.db` foi escrito há menos de dois minutos.
```powershell
$py = "C:\ReverseAI\FF12-Lab\gpu-env\Scripts\python.exe"
& $py scripts\bench-eyes.py "C:\Program Files (x86)\Steam\steamapps\common\FINAL FANTASY XII THE ZODIAC AGE\FFXII_TZA.vbf" --out C:\ReverseAI\FF12-Lab\medida-olhos --precisions
```
- `--precisions` também compara FP32, FP16 e BF16 com 8, 16, 32, 64 e 128 imagens por vez. Com `--labels C:\ReverseAI\FF12-Lab\validacao\amostra`, depois de rotular, diz quantos materiais cada precisão acerta.
- Use o mesmo Python da 6w. Nada é instalado.

**Mande** `medida.json`: só tem números, sem nomes do jogo. Ele traz também os tempos que a sua 6w já anotou (`your_real_passes`).
**O que decide:** a leitura única (`texture_fast`) só entra no motor se for pelo menos 1,5 vez mais rápida no seu computador, com os mesmos vetores (cosseno mínimo de 0,999 e as mesmas imagens). Outra precisão só entra se não mudar resposta nenhuma dos exemplos públicos.
**Para desfazer:** apague `FF12-Lab\medida-olhos`.
