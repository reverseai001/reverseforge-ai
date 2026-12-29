# Worker temporário no Google Cloud

**Situação:** implementado e testado só com um `gcloud` simulado. **Nenhum recurso real foi criado.** O primeiro uso real é a etapa `gcp-pilot` e depende da sua aprovação da lista.

O GitHub continua sendo o lugar do código, das revisões e da CI. O Google Cloud só empresta uma máquina Linux por algumas horas. O modo Local não precisa de nada disto.

## O que a máquina faz
1. Instala a versão exata do ReverseForge que está na `main`.
2. Pega tarefas do projeto na fila compartilhada do Google Drive, como em [WORKERS.md](WORKERS.md).
3. Guarda os resultados no Drive, com conferência de SHA-256.
4. Apaga a si mesma depois de 15 minutos sem tarefas. Se isso falhar, o Google a apaga no prazo que você escolheu, de 1 a 12 horas.

Seu computador pode ficar desligado. Uma página `Andamento.txt`, na pasta do projeto no Drive, mostra tarefas e workers, e abre no celular. Ela é atualizada cerca de uma vez por minuto enquanto existe algum worker. O texto do motivo de uma falha pode citar um arquivo do projeto.

## Antes do primeiro uso
- O Google Drive precisa estar conectado (`DRIVE_OK` em [CONFIGURACAO.md](CONFIGURACAO.md)).
- O projeto precisa estar no modo Cloud ou Hybrid, com envio permitido por você.
- O `gcloud` precisa estar instalado e conectado: `gcloud auth login`.
- Confira no console se a conta ainda está na **avaliação gratuita**. O programa não consegue ver isso. **Não faça upgrade da conta.**
- A versão do seu ReverseForge precisa ser igual à da `main`.

## Pelo Studio
Abra **Workers › Workers na nuvem › Planejar worker**. A janela mostra o que já está pronto, o que falta, quais tarefas da fila serviriam e a estimativa de cada prazo. **Conferir com o Google** só lê. Informe o ID do projeto no Google Cloud (não é a pasta do Google Drive), escolha tamanho e prazo e use **Ver recursos e custo**. Ver a lista não cria nada. A criação só começa com **Criar com esta lista** e continua mesmo se você fechar a janela.

## Pelo PowerShell
```powershell
reverseforge cloud-check PASTA_DO_PROJETO --cloud-project SEU_PROJETO --online
reverseforge cloud-plan PASTA_DO_PROJETO --cloud-project SEU_PROJETO
reverseforge cloud-create PASTA_DO_PROJETO --cloud-project SEU_PROJETO --approve CODIGO --authorized
reverseforge cloud-status PASTA_DO_PROJETO --online
reverseforge cloud-log PASTA_DO_PROJETO
reverseforge cloud-remove PASTA_DO_PROJETO --authorized
reverseforge cloud-remove PASTA_DO_PROJETO --approve CODIGO --authorized
```
O código vale para exatamente aquela lista, no mesmo dia (horário UTC). Mudar máquina, prazo, disco, zona ou versão exige outro código. O primeiro `cloud-remove` só mostra o que seria removido.

## O que é criado
| Recurso | Detalhe |
| --- | --- |
| Serviços | Compute Engine, Secret Manager e IAM ativados no projeto. O `cloud-remove` não os desativa |
| Conta de serviço | lê só o segredo abaixo e pode administrar só a própria máquina, para poder apagá-la |
| Segredo | a conexão com o Drive, enviada pela entrada padrão do `gcloud`, nunca em argumentos ou logs |
| Rede | uma rede e uma sub-rede próprias, sem regra de entrada |
| Máquina | `e2-standard-2` (2 vCPU, 8 GB) ou `e2-standard-4`, Debian 12, 30 GB, endereço temporário |

Estimativa do padrão, 2 horas: **0,15 USD** de crédito, sem tráfego de rede, com preços de 28/12/2026. O `cloud-remove` apaga tudo da tabela, menos a ativação dos serviços, e depois confere item por item.

## Custo
- Os valores são **estimativas pelo tempo ligado, não a cobrança**. Se a máquina se apagou antes, a estimativa fica maior que o real. A cobrança real só aparece no console.
- Este programa para de planejar quando a soma estimada passa do limite, 5 USD no início: `reverseforge cloud-limit --usd 10`. O Google não conhece esse limite.
- Alertas de orçamento do Google só avisam. [Eles não param o uso nem a cobrança](https://docs.cloud.google.com/billing/docs/how-to/budgets). Também existem [limites que pausam alguns serviços](https://docs.cloud.google.com/billing/docs/how-to/budgets-spend-caps), mas eles não param o custo fixo de máquinas e discos.
- A avaliação dá 300 USD por 90 dias e [não permite GPUs nem Windows Server](https://docs.cloud.google.com/free/docs/free-cloud-features). A ampliação com IA na placa continua no seu computador.

## Se algo parar no meio
- **A criação falhou:** repita o mesmo pedido. O que já existe é reconhecido e não é criado de novo. Ou remova tudo.
- **O computador desligou durante a criação:** `cloud-status` mostra "incompleta". Continue ou remova.
- **A máquina sumiu durante uma tarefa:** a reserva da tarefa vence em 10 minutos e outro worker a recomeça. Resultados não são publicados duas vezes.
- **Sem resposta do Google:** a remoção diz "incompleta", nunca "removida". Repita ou confira no console.

## Limites
- Um worker por projeto de cada vez, só em `us-central1`.
- A lista do que foi criado fica neste computador. Outro computador não a vê.
- Não testado: permissões reais, tempo de instalação na máquina e a autoexclusão. Se ela for recusada, vale o prazo do Google.
