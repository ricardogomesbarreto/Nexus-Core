# NEXUS CORE 0.9.21rc39 — otimização de latência e UI

- RC38: 2061 testes passaram, 11/13 etapas, escrita, OCR, voz, Qwen 5/5 e três ciclos mistos aprovados; dois gates desktop falharam: medianas iniciais 2,323/2,317 s, totais 9,318/9,281 s, UI 59/70 ms. Pico sessão 3.999.997.952 bytes e zero OOM. Moondream legado não homologado.
- Eco conversacional opt-in pede até 35 palavras e uma a duas frases em perguntas simples, preserva pedidos de detalhes, mantém teto de tokens e regras de ferramentas; não altera Humanizer/rascunhos.
- Tk evita redesenhar snapshot repetido, consome no máximo uma prévia acumulada por tick e descarta fila residual quando resposta final chega. Consulta status do monitor ativo a cada segundo, eventos passivos continuam imediatos; atualiza progresso apenas quando muda o segundo exibido. Coleta de lixo no thread Tk preservada.
- Três novos casos de regressão. Gates de 3/8 s, 50 ms, 4 GB e 13 etapas inalterados. Benefício de desempenho é hipótese a medir. Sem alteração de runtime, banco ou dependências. CI e aceite físico pendentes. Atualização via terminal após homologação.
