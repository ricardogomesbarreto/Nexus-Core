# NEXUS CORE 0.9.21rc34 — homologação bloqueada até aprovação

- Instrução geral de grounding Qwen3.5 (resposta concisa, não adivinhar identidade/marca/texto); pergunta original intacta. Não altera fixtures nem critérios de reconhecimento.
- Gate executável de latência/memória: 16 respostas, 4 cancelamentos, mediana inicial até 3 s, total até 8 s, UI até 50 ms, pico até 4 GB. Métricas ausentes, inválidas ou duplicadas reprovam. A latência é registrada antes das demais etapas, e a reprovação não elimina os testes seguintes. Zero OOM obrigatório.
- RC32: escrita real, OCR sintético, Piper e Vosk passaram; Moondream 2/5 e Qwen 4/5. RC33 alternativa Qwen 4/5, classificação da fotografia de foguete incorreta. Não relaxar os critérios.
- Nenhuma dependência, configuração de banco ou identidade alterada. Estabilidade e publicação dependem de CI integral e aceite físico; nenhuma aprovação presumida. Instalação futura via Git, sem atualizador offline.
