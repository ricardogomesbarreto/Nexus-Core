# NEXUS CORE 0.9.21rc35 — candidata corretiva

- RC34: 2021 testes aprovados; desktop mediana 7,643/11,314 s, UI 68 ms, pico 3.329.929.216 bytes, 16/4 turnos, OOM kill 0. Qwen 5/5; Moondream 2/5; CI principal reprovada.
- Preferência por Qwen3.5:0.8b já instalado no Eco; escolha explícita sempre tem precedência. Sem instalação ou atualização automática do Ollama do usuário; instalador legado preservado.
- Homologação integrada usa Ollama 0.40.17 com SHA256 já utilizado na CI visual RC34, Qwen3.5:0.8b e Qwen3:1.7b. Todos os demais testes e os limites RC34 são mantidos. Moondream continua testado separadamente no runtime anterior, como compatibilidade legada, sem suprimir reprovação. Não se declara compatibilidade estável do Moondream.
- Instrução concisa de conversação mais curta; não altera escrita, ferramentas, orçamento de memória ou saída máxima.
- Nenhum ganho de latência comprovado nesta candidata. CI, repetibilidade, integração e aceite físico obrigatórios. Atualização via Git, sem arquivos offline. Gate #128 mantido.
