# Projetos independentes e colaboração sem APIs (v0.5)

Instale o motor ReverseForge com `python -m pip install -e /caminho/reverseforge-ai` no Linux/Codespaces. Cada alvo autorizado ganha uma pasta ou um repositório privado separado. O motor público nunca deve receber seus dados. A v0.5 não cria repositórios remotos, não envia nada ao GitHub automaticamente e não chama modelos.

## Criar e retomar

Em uma pasta que já existe e está fora do repositório público do motor, execute (o destino não pode existir):
```sh
reverseforge project-init ./jogo-a --slug jogo-a --title "Jogo A autorizado" --authorized
reverseforge project-init ./app-b --slug app-b --title "App B autorizado" --authorized
reverseforge project-status ./jogo-a
reverseforge project-history ./jogo-a
```

Cada projeto recebe ID aleatório, `project.json` (registro de eventos), `AGENTS.md` e diretórios ignorados `inputs/`, `runs/`, `private/`. Use **um repositório privado por projeto** para compartilhar apenas metadados e código que você tem permissão para publicar. A pasta ignorada não é sincronizada; os clones precisam de acesso autorizado separado aos insumos. Nunca publique binários, senhas, código proprietário ou evidências no motor público. O ignore não é uma barreira de segurança: confira cada commit.

## Tarefas

O coordenador informa o projeto pelo caminho, ID e revisão obtidos de `project-status`. O comando rejeita uma revisão antiga ou o ID de outro projeto. Prioridade 1 é a mais alta; `--depends tarefa` pode ser repetido para dependências existentes. Exemplo, usando uma pasta de demonstração:
```sh
P=./jogo-a
ID=$(reverseforge project-status "$P" | python -c 'import sys,json; print(json.load(sys.stdin)["project_id"])')
reverseforge project-task "$P" estudo add --actor human --project-id "$ID" --revision 0 --note "Analisar exemplo original"
reverseforge project-task "$P" estudo claim --actor gpt --project-id "$ID" --revision 1 --note "Reserva da tarefa"
reverseforge project-task "$P" estudo submit --actor gpt --project-id "$ID" --revision 2 --note "Relatório e testes no commit de exemplo"
reverseforge project-task "$P" estudo review-changes --actor claude --project-id "$ID" --revision 3 --note "Revisar tratamento da entrada"
reverseforge project-task "$P" estudo submit --actor gpt --project-id "$ID" --revision 4 --note "Correção e novos testes no commit de exemplo"
reverseforge project-task "$P" estudo review-pass --actor gemini --project-id "$ID" --revision 5 --note "Revisão independente concluída"
reverseforge project-task "$P" estudo approve --actor human --project-id "$ID" --revision 6 --note "Aprovo após revisão"
```
Em trabalho real use a revisão atual, não números fixos. Inclua referência ao commit, testes realmente executados e limitações em cada nota. As notas devem ser metadados não sensíveis. O autor não pode revisar sua própria tarefa; até três submissões por tarefa, depois uma revisão negativa bloqueia o trabalho para decisão do coordenador. Uma tarefa aprovada pelo revisor ainda aguarda confirmação humana. Os rótulos `--actor` representam papéis declarados, não identidade autenticada. O histórico é revalidado em cada leitura, não é inviolável nem uma assinatura de autoria.

## Sincronizar entre GPT, Claude e Gemini

1. Dê a cada IA o link do **repositório privado do projeto**, acesso próprio e o link do motor. Não compartilhe chaves.
2. Cada IA deve sincronizar main, ler AGENTS.md e executar project-status e project-history. O projeto tem apenas um ledger, em vez de muitos documentos redundantes que podem divergir.
3. Reserve uma tarefa em branch e PR; só execute após a reserva ser aprovada e incorporada em main. Se duas reservas concorrerem, apenas uma deve entrar; rebase, valide o estado e descarte a reserva perdedora. O bloqueio local é só do mesmo diretório, não entre clones.
4. Faça o trabalho em branch, abra PR com resultados, depois registre submissão. Outro agente revisa o PR e registra revisão. O coordenador aprova após revisão. Revalide project-status no candidato de merge; nunca resolva conflitos de ledger automaticamente.
5. Para trocar de alvo, use outro repositório e confirme ID e revisão. Resultados privados não passam para a memória global sem autorização.

Não há despacho automático de sessões ChatGPT/Claude/Gemini. Você inicia cada plataforma com o prompt abaixo e pode reutilizá-lo. Não é necessário comprar APIs para este fluxo manual.

## Prompt reutilizável

Desde a v1.9, `reverseforge agent-prompt claude --project ./jogo-a --file /caminho/reverseforge-ai/docs/roadmap.json` gera um prompt curto com o ID, a revisão e as tarefas abertas do projeto. O fluxo principal usa ChatGPT e Claude; `gemini` continua aceito nos registros. O prompt manual abaixo ainda vale.

> Acesse o repositório privado deste projeto [LINK DO PROJETO] e o motor https://github.com/reverseai001/reverseforge-ai. Meu objetivo autorizado é [OBJETIVO]. Leia AGENTS.md e docs/PROJECTS.md do motor. Sincronize main e consulte o ledger do projeto, confirmando o ID e a revisão. Use seu próprio papel (gpt, claude ou gemini), reserve por PR uma tarefa disponível, aguarde a incorporação da reserva, implemente e teste em branch. Registre a referência do PR/commit, os resultados reais e limitações. Leia o histórico antes de trabalhar; não sobrescreva outro agente. Revise tarefas de outros agentes quando apropriado; não se aprove como humano. Não compartilhe dados privados no motor público. Se não houver tarefa disponível, informe o bloqueio e proponha a próxima tarefa ao coordenador.

O fluxo de revisão trata tarefas e registra feedback; ainda não liga automaticamente diagnósticos do Docker ao ledger nem executa propostas arbitrárias. V0.4 continua disponível para sessões de evidência e sintaxe. Não confunda aprovação da tarefa com equivalência funcional.
