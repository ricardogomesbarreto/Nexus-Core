# NEXUS CORE 0.9.21rc5 — candidata

- Mantém o perfil de conversação e os limites de recursos da RC4.
- Captura de tela autorizada: OCR local opcional (Tesseract por+eng), imagem de até 1536 px, uma thread, timeout de 12 s; texto literal identificado como OCR, fallback multimodal quando não houver texto suficiente. Perguntas personalizadas continuam no modelo visual.
- Moondream: contexto de 2048 tokens, prompt padrão curto e diagnóstico de resposta vazia.
- Voz masculina Piper: pausas de 240 ms, ajuste de prosódia e log do motor; preservação do Piper instalado durante atualizações gerenciadas. Voz eSpeak de reserva sinalizada.
- Título da janela NEXUS CORE.

## Ubuntu
O instalador guiado oferece e verifica Tesseract com português e inglês; se essa etapa for dispensada, instale OCR opcional com `sudo apt install tesseract-ocr tesseract-ocr-por tesseract-ocr-eng`. Caso Piper esteja ausente, instale `piper-tts>=1.3,<2` no ambiente ativo, com o modelo Faber e seu JSON já configurados.

## Aceitação pendente
CI da candidata, execução real em Wayland, qualidade perceptiva da voz, reconhecimento de tela e medição de pico de RAM em 4 GB. Não é uma versão estável.
