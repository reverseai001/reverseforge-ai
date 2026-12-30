# Equipe de IA

**Situação:** implementado e testado com programas simulados no lugar do Claude Code e do Codex. **Falta o teste com as suas contas reais.**

Vários agentes trabalham em uma tarefa, um por vez: **planejar → executar → revisar → validar**. Planejar e validar são opcionais. Use a página **Equipe de IA** do Studio.

## Como usar
1. **Nova tarefa:** descreva o que fazer e como saber que está pronto. Desde a 4.8.0, o Studio propõe a equipe, os limites e uma estimativa, sem chamar um modelo. Use **Criar e começar**, ou mude contas, modo e limites em **Ajustar equipe e limites**.
2. **Começar:** na primeira vez, o Studio pergunta se este projeto pode ser enviado a cada provedor.
3. **Plano:** você aprova, aprova com observação ou pede outro.
4. **Execução e revisão:** se o revisor pedir mudanças, começa outra rodada, até o limite.
   Com um jogo vinculado, escolha **Compilar código C# depois de cada resposta**. O Studio compila o que o agente escreveu com as DLLs do jogo e devolve os erros a ele antes da revisão.
5. **Resultado:** confira os arquivos. **Aceitar e guardar** copia para o projeto. **Pedir mudanças** abre outra rodada.

## O que é garantido pelo programa
- **Um só escreve.** Cada agente tem conversa e pasta próprias. Quem planeja, revisa ou valida não pode alterar arquivos, usar comandos nem criar tarefas, mesmo que peça.
- **A revisão vale para bytes exatos.** O motor anota o SHA-256 de cada arquivo entregue ao revisor. Se algo mudar depois, o resultado não pode ser aceito.
- **Dúvida não é aprovação.** Só vale uma última linha exata, `VERDICT: APPROVE` ou `VERDICT: CHANGES`. Qualquer outra coisa pausa a tarefa.
- **Limites:** 1 a 6 rodadas e 5 a 480 minutos de trabalho dos agentes. Só você aumenta.
- **Contas nunca mudam sozinhas,** também no limite da assinatura. A troca é manual; a nova conta recebe os arquivos feitos até ali.
- **Compilação:** só o compilador C# do SDK do .NET roda, no motor; o agente não o inicia, e nada do mod ou do jogo é executado. O jogo só é lido. Depois de três correções sem sucesso, ou se o agente devolver o mesmo código, a tarefa pausa e você decide. Se faltar algo neste computador, como o SDK ou o loader, a revisão segue e é avisada disso.
- **A DLL vem da fonte aprovada.** Ela entra no projeto quando você aceita, e só se foi compilada exatamente dos arquivos revisados. Das DLLs intermediárias, o motor guarda só a última.
- **Nenhum arquivo dos agentes é apagado,** e todas as etapas e decisões ficam no histórico.

A aprovação de um agente **não prova** que o trabalho está certo, e compilar **não prova** que o mod funciona no jogo. Testes reais continuam necessários.

## Memória do projeto
São anotações curtas que todos os agentes recebem ao começar uma conversa: decisões, fatos observados, inferências, hipóteses e pendências. Agentes só **propõem**, com linhas `NOTE (observed): texto`. Eles recebem apenas o que você aceitou. Pelo PowerShell:
```powershell
reverseforge note-list PASTA_DO_PROJETO
reverseforge note-add PASTA_DO_PROJETO decision "Usar BC7 nas texturas de cor"
reverseforge note-decide PASTA_DO_PROJETO N-ID accepted
reverseforge notes-ask PASTA_DO_PROJETO "Liste as evidências já registradas, com o arquivo e a função"
```
O último comando responde pelo que está guardado, sem agente e sem gastar tokens. É a mesma resposta que o Studio mostra no Chat e em **Nova tarefa** quando o texto é só uma consulta. Se o texto pede investigar, comparar ou criar algo, ele não é tratado como consulta.

Clientes MCP com permissão de leitura no projeto veem as anotações aceitas com a ferramenta `notes`.

## Limites
- O revisor recebe só arquivos de texto, até 200 mil caracteres no total. Imagens e binários aparecem como "não vistos" e ficam fora do resultado aceito.
- A tarefa para quando o Studio fecha. Ao abrir de novo, a etapa pode ser continuada.
- Não há comando para equipes, porque as perguntas dos agentes precisam de uma janela para você responder.
- Conversas já abertas não recebem anotações novas.
- As equipes rodam só neste computador, não em workers na nuvem.
