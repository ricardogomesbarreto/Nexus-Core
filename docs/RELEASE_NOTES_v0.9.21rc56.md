# NEXUS CORE 0.9.21rc56

A escuta contínua preserva o byte pendente quando uma leitura termina no meio de uma amostra PCM de 16 bits. O indicador mostra o pico entre atualizações. Uma hipótese parcial pode encerrar a espera, mas só uma transcrição confirmada pelo Vosk pode iniciar uma ação. Quando o resultado final vem vazio, a escuta segue o fluxo de nova tentativa.

## Aceite pendente no Ubuntu

1. Selecione PipeWire. Faça cinco perguntas curtas em português, com uma pausa entre elas. Confira se cada pergunta aparece uma única vez e anote o tempo até a transcrição.
2. Faça uma pausa em silêncio e produza ruído sem falar. Confira se o medidor reage ao ruído e se nenhum comando é executado.
3. Interrompa a escuta no meio da fala e confirme que o trecho cancelado não chega ao chat. Retome e faça outra pergunta.
4. Repita com ALSA. Registre entrada, modelo, pico, transcrições corretas e falhas por tentativa, sem salvar gravações pessoais.

Os testes simulados verificam o transporte dos bytes e a decisão de enviar o texto. A precisão do modelo, o microfone físico e a estabilidade com 4 GB exigem validação separada.
