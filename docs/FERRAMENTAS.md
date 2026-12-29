# Ferramentas, dependências e ambientes Python

No Studio: **Configurações → Preparar este computador**. Escolha uma tarefa. O Studio mostra o que ela precisa, o que já existe, quanto falta baixar e quanto ocupa. Nada é baixado antes de você aprovar a lista.

## Usar um ambiente que já existe
O Studio tem um Python próprio, pequeno, que cuida da janela. **As tarefas podem rodar em outro Python**, por exemplo um ambiente que já tem o PyTorch. Assim, nada precisa ser baixado de novo.

1. Abra **Preparar este computador** e escolha **Ampliar texturas com IA**.
2. Se um ambiente em `ReverseForge`, na sua pasta de usuário, já tiver tudo, ele aparece no topo com **Usar este**.
3. Para outro lugar, use **Escolher outra pasta** e aponte a pasta do ambiente ou de uma instalação do Python.

- O ambiente é iniciado uma vez para conferir. Se há placa NVIDIA e PyTorch, a placa faz um cálculo, comparado com o do processador. Se falhar, o ambiente não é escolhido.
- **O Studio nunca altera um ambiente seu.** Se faltar algo nele, a janela mostra o comando para você decidir.
- É preciso Python 3.11 ou mais novo. Para a linha RTX 50, PyTorch com CUDA 12.8 ou mais novo.
- Um ambiente criado com `--system-site-packages` também usa os pacotes do Python que o criou. O Studio conta com eles.
- **Voltar ao padrão do Studio** desfaz a escolha. Um worker ligado termina a tarefa atual e continua com o novo Python.
- Só escolha pastas de confiança: o Python delas passa a executar as tarefas.

Em **Gráficos & GPU**, **Testar agora** usa o Python escolhido. Se ele não tem o PyTorch, **Escolher ambiente** leva a esta janela.

## Instalar só o que falta
- JDK, Ghidra, Pillow, NumPy, etcpak, PyTorch, Spandrel e os modelos podem ser instalados pelo Studio, em uma pasta sua, sem administrador. Os demais aparecem com o endereço oficial.
- A aprovação vale só para a lista mostrada. Se algo mudar, o Studio pede de novo.
- Sem espaço livre suficiente, nada começa. Nada é apagado para abrir espaço.
- CUDA Toolkit, ComfyUI e chaiNNer não são necessários para ampliar texturas.
- **Testar** inicia ou lê cada parte uma vez. "Encontrado" não é o mesmo que "testado".

## O que cada ferramenta faz, e a prova de que ela funciona
Em **Workers → Ver ferramentas** (4.9) está a lista inteira: para que o ReverseForge usa cada uma hoje, arquivos, licença, permissões, versão e a prova mais recente neste computador.

| Estado | O que quer dizer |
| --- | --- |
| **Testada aqui** | Uma tarefa terminou bem com esta versão, ou o teste processou um programa pequeno feito pelo próprio ReverseForge e conferiu o resultado |
| **Inicia** | Só respondeu com a versão ou foi carregada no Python das tarefas |
| **Encontrada** | Está no computador, e nada prova ainda que funciona |
| **Teste falhou** | O motivo aparece em **Detalhes** |
| **Só conhecida** | O ReverseForge ainda não usa a ferramenta |

- **Testar agora** usa só esse programa pequeno, nunca um arquivo seu. JADX, ILSpy e o compilador C# têm o teste completo.
- Outra versão da ferramenta precisa de uma prova nova; a antiga aparece como "Teste de outra versão".
- Ghidra, texconv, Android SDK, Visual C++, driver NVIDIA e PresentMon não têm teste próprio aqui. Para o Ghidra, a prova é uma decompilação concluída.
- A licença foi lida no repositório ou no pacote oficial em 29/12/2026. Onde há "Termos do fabricante", leia a página oficial.

## No PowerShell
```powershell
reverseforge tools-needs texture-ai
reverseforge tools-environments
reverseforge tools-use "$HOME\ReverseForge\venv-texturas" --authorized
reverseforge tools-use --default --authorized
reverseforge tools-check texture-ai
reverseforge tools-list
reverseforge tools-try jadx --authorized
reverseforge tools-install texture-ai --approve CODIGO --authorized
```

A escolha fica em `tools.json`, na pasta `ReverseForge`. A variável `REVERSEFORGE_PYTHON` serve só para desenvolver o Studio sem o instalador; ela não troca o Python das tarefas.
