# Ferramentas e dependências

**Situação:** versão 3.4.0, em andamento. Testada sem downloads reais; falta o teste no seu computador.

Em **Configurações → Preparar este computador**, escolha a tarefa. O Studio mostra o que já existe, o que falta, o que é opcional, os tamanhos e o espaço livre. Só instala depois do seu clique e testa no fim.

## Reutilizar o ambiente que você já tem
Se `venv-texturas` estiver na pasta do ReverseForge e tiver PyTorch com CUDA 12.8 ou mais novo, o Studio oferece **Usar este**. Ele inicia esse Python uma vez para testar a placa e não altera o ambiente. Isso evita baixar o PyTorch de novo. O CUDA Toolkit não é necessário.

## Pelo PowerShell
```powershell
reverseforge tools-needs texture-ai --device gpu
reverseforge tools-environments
reverseforge tools-use "$HOME\ReverseForge\venv-texturas" --authorized
reverseforge tools-check texture-ai --device gpu
reverseforge tools-install texture-ai --device gpu --approve CODIGO --authorized
```
`CODIGO` vem de `tools-needs` e só vale para aquela lista. `tools-use --default --authorized` volta ao ambiente padrão.

## Limites
- São instalados automaticamente só JDK, Ghidra, os pacotes de texturas, o PyTorch, os dois modelos Real-ESRGAN e o texconv. O resto aparece com a página oficial.
- Tamanhos desconhecidos aparecem como "não verificado". Os tamanhos em disco foram medidos no Linux ou são estimativas.
- Um ambiente escolhido por você nunca é alterado; o Studio mostra o comando para completar.
