# NEXUS CORE 0.9.21rc36 — repetibilidade de homologação

- RC35: CI principal e Qwen aprovadas, 2022 testes, 16 respostas/4 cancelamentos, mediana 0,933/7,090 s, UI 45 ms, pico desktop 3.098.812.416 bytes, OOM 0. Qwen 5/5 em duas execuções; Moondream 2/5 e não homologado.
- RC36 preserva comportamento de produção e runtime RC35, acrescentando três ciclos reais de alternância texto, OCR e visão, incluindo referências numéricas, OCR, três cores, escolha automática de Qwen e descarregamento entre operações.
- Após os ensaios multimodais e de voz, uma segunda sessão desktop com 16 respostas e quatro cancelamentos reexecuta o gate original. Cada sessão deve passar independentemente; sem média que oculte reprovação. Todos os testes anteriores e zero OOM continuam exigidos.
- Moondream permanece em workflow independente, sem suprimir falhas. Nenhum download automático ou atualização do runtime no notebook. Instalação via Git somente após homologação. Gate #128 e aceite físico pendentes.
