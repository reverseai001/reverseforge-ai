# ReverseForge v0.8 — distribuição de mods

## Dois perfis de entrega

- `common`: mod independente, distribuído manualmente, por repositório autorizado ou pelo mecanismo de distribuição do jogo.
- `nexus`: mesmo pacote ZIP, com rascunho da página Nexus, requisitos e opções de permissão, créditos e transparência de IA. Nenhum upload automático, aprovação ou compatibilidade universal.

Cada jogo/versão/loader define a estrutura do arquivo. Vortex, Mod Organizer 2, FOMOD e instalações manuais não são intercambiáveis; declare o método apropriado e teste no ambiente do alvo autorizado. Não empacote o executável original, ativos proprietários, dependências de terceiros sem licença ou arquivos privados. Dependências externas são listadas com links, versões e instruções, não baixadas ou incluídas automaticamente.

## Pré-requisitos de cada lançamento

1. Jogo, versões realmente verificadas, plataformas, versão do mod, descrição, licença/permissões.
2. Dependências obrigatórias e opcionais: SDK/loader, outros mods, versão e link oficial.
3. Layout explícito de cada arquivo dentro do ZIP; origem e direito de distribuição por arquivo.
4. Instruções de instalação, configuração, ordem de carregamento, conflitos, atualização e desinstalação.
5. Changelog, testes declarados com referências, revisão humana. Testar numa cópia autorizada e registrar instalação limpa, comportamento, compatibilidade e reversão. Sem esses testes não tratar como pronto para publicação.
6. Para Nexus: créditos, preferências de uso/forks, classificação de IA e detalhes reais. Conferir a página do jogo, categoria, imagens, arquivos e exigências atuais na publicação manual.

A política [File Submission Guidelines](https://help.nexusmods.com/article/28-file-submission-guidelines) e [AI Policy Changes 2026](https://help.nexusmods.com/article/180-ai-policy-changes-2026) exige transparência sobre IA; novos uploads durante a transição já devem preencher os campos atualizados, e a transição termina em 2 de janeiro de 2027. Registre as ferramentas e o que geraram. Use a classificação real (AI-Generated Content para conteúdo majoritariamente gerado, AI Media se a mídia/página usa IA, AI Assisted se desenvolvimento humano com apoio limitado e evidência). Não use conteúdo de terceiros em workflows de IA ou forks sem autorização aplicável. Credite os autores e fontes, reavalie permissões e regras a cada release. O manifesto não prova permissões nem substitui julgamento do autor/plataforma.

## Comandos

```sh
reverseforge mod-release-init release.json --channel nexus --slug meu-mod
# Preencha o manifesto; consulte examples/releases/score-nexus.json
reverseforge mod-package release.json --payload ./staging --out runs/release-0.1.0 --authorized
reverseforge mod-release-verify runs/release-0.1.0
```

O destino precisa ser novo e fora de staging. O ZIP contém somente arquivos explicitamente autorizados e mapeados; não inclui relatórios, segredos, arquivos de projeto ou documentação interna por padrão. Cap de 128 arquivos, 32 MiB por arquivo e 128 MiB total. O empacotador rejeita travessia, caminhos absolutos, colisões Windows sem distinção de maiúsculas, symlinks e alguns nomes comuns de segredos. Não detecta todo conteúdo sensível ou malware. Leia o conteúdo antes de distribuir. Para mods maiores, o limite precisa de revisão técnica.

## Saída

- `<id>-<versão>.zip` — arquivo de payload reproduzível no mesmo ambiente.
- `INSTALL_AND_RELEASE.md` — instalação, desinstalação, compatibilidade, dependências, créditos, testes e avisos.
- `CHANGELOG.md` — alterações.
- `NEXUS_DRAFT.md` — somente no perfil nexus; texto a revisar e adaptar manualmente. As informações de direitos e evidências não devem divulgar dados privados.
- `release-receipt.json` — SHA-256 do ZIP, arquivos e tamanhos; pode ser anexado ao ledger em runs/. O verificador não extrai arquivos. Recibo não assinado, integridade não prova identidade, ausência de malware ou funcionamento do mod.

Se alguma validação declarada não passar ou faltar revisão humana, o estado é `draft`; do contrário, `candidate_for_review`. Isso não é selo de aprovação/compatibilidade. A ferramenta nunca publica no Nexus, instala mods nem executa payloads.

## Exemplo original

```sh
reverseforge mod-scaffold --kind rules-demo --slug example_mod --out runs/score-payload --authorized
reverseforge mod-demo --rules runs/score-payload/rules.json --coins 3 --enemies 2 --finished
reverseforge mod-package examples/releases/score-nexus.json --payload runs/score-payload --out runs/score-release --authorized
reverseforge mod-release-verify runs/score-release
```

O exemplo usa apenas o jogo de pontuação original, resultado 330. Não é um jogo publicado no Nexus; o pacote é rascunho demonstrativo.

[Validação da v0.8 na nuvem](https://github.com/reverseai001/reverseforge-ai/actions/runs/52138440424): 72 testes, demonstração original de empacotamento e verificação ZIP, WABT real. Nenhum upload Nexus.

## Pela janela do Studio

Em **Builds & releases**, marque os arquivos e use **Empacotar**. O Studio usa o mesmo código dos comandos acima.

- O pacote fica em `runs/releases/<id>-<versão>/` do projeto, com o manifesto. Um pacote existente nunca é substituído: mude a versão.
- Cada arquivo é conferido com o SHA-256 do resultado antes de entrar. Texturas feitas com Real-ESRGAN só entram com a IA declarada.
- Pacotes maiores são divididos em ZIPs independentes. Acima de 2 GB, use `mod-package-parts`.
- **Conferir** relê todos os bytes. **Exportar** confere antes e copia para uma pasta sua, sem substituir nada. **Excluir** mostra a lista e só apaga o que o Studio criou.
- Sem revisão ou sem um teste aprovado, o pacote é um rascunho. O teste informado é a sua declaração; o Studio não testa o jogo.
- Nada é publicado nem enviado.

### Campos já preenchidos (4.6.0)
Ao abrir, o formulário traz o que o projeto sabe: nome, identificador, próxima versão livre, resumo, passos de instalação e remoção, origem dos arquivos, método, escala, tamanho e dispositivo. Se os mesmos arquivos já estiveram em um pacote, o novo parte dele. Nenhuma IA é usada (`reverseforge/packdraft.py`).

- Tudo pode ser mudado. O que você escreveu só volta para a sugestão se você pedir e confirmar.
- **Uso geral** não pede jogo, versão nem plataforma. Um jogo vinculado aparece como opção.
- Direitos, teste e revisão nunca são preenchidos. Sem declarar os direitos, o pacote pode ser criado, mas fica como rascunho e não vira rascunho do Nexus Mods.
- Lanczos é um método clássico e não é declarado como IA. O Real-ESRGAN é.

### Situações separadas
| Situação | Quem decide | O que significa |
| --- | --- | --- |
| Rascunho, ou revisado e testado | Você | Só passa com revisão, teste aprovado e direitos declarados |
| Íntegro ou danificado, com data | O motor | Os arquivos conferem com os hashes do recibo |
| Exportado, com data | O motor | Uma cópia conferida saiu do projeto |

Elas ficam guardadas em `private/packages.json`. **Revisão, teste e direitos** muda as declarações depois: os textos e o recibo são escritos de novo, e o ZIP não muda. Integridade não prova direitos, segurança nem compatibilidade.

**Exportar pacote** mostra antes a lista de arquivos e o destino, com o pacote completo ou só o ZIP. Nada é substituído: se o nome já existe, a cópia recebe um número.

Também dá para criar um pacote com arquivos do projeto, pelo menu do arquivo, e com o resultado aceito de uma equipe de IA.
