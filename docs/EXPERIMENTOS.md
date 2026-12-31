# Experimentos do desenvolvimento

O que já foi tentado, com o resultado e o motivo, para ninguém repetir sem razão. Um resultado negativo vale tanto quanto um positivo. Uma linha nova por experimento; repita um só quando a versão da ferramenta mudar ou houver motivo para duvidar, e diga qual. Números completos: [BENCHMARK.md](BENCHMARK.md).

| Data | Experimento | Resultado | Decisão |
| --- | --- | --- | --- |
| 31/12/2026 | Ler funções escolhidas no Ghidra sem nenhuma análise em volta | Pior: 18 de 31 funções do cJSON com o mesmo comportamento, contra 32 de 36 | Trocado por uma análise só em volta das escolhidas (28 de 35) |
| 31/12/2026 | rz-ghidra 0.9.0 no lugar do Ghidra | Mais leve, menos exato; caiu em 50 de 80 funções com DWARF | Não integrado (seção 15) |
| 31/12/2026 | Rizin 0.9.1 `aaa` como segunda opinião | Ajuda em ARM de 32 bits; em MIPS e PowerPC não. No PowerPC os dois concordaram em 137 inícios errados | Candidato, `second-reader-arm`. Concordância não é prova |
| 31/12/2026 | Pacote de evidências (`knowledge-pack`) pelo MCP | Não traz mais evidência pelos mesmos bytes | Não oferecido (seção 14) |
