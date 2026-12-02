# NEXUS CORE 0.9.21rc33 — candidata de voz local

- Serialização de síntese e reprodução por instância, com espera limitada a 3 s, cancelamento antes de executar e liberação do lock em falha. Não mantém Piper residente nem executa processos de voz simultâneos.
- Reconhecedor contínuo verifica cancelamento antes e depois de carregar Vosk, e antes de aceitar transcrição final de uma fala.
- Diagnóstico visual longo permanece na conversa; fala curta e acionável para RAM insuficiente, quadro preto, OCR ilegível e cancelamento.
- Testes de concorrência, cancelamento e mensagens. Sem alteração de banco, dependências, modelos padrão ou proteção de memória. Nenhuma promessa de ganho de latência sem benchmark.
- CI e aceite físico pendentes. Não é versão estável; gate #128 preservado.
