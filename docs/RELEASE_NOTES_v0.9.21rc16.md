# NEXUS CORE 0.9.21rc16 — captura fotográfica e recuperação visual

## Evidência RC14 corrigida
[CI 46286258816](https://github.com/ricardogomesbarreto/Nexus-Core/actions/runs/46286258816): 1943 testes aprovados; 20 turnos, 16 completos e 4 cancelados; mediana de primeiro texto 6,766 s, mediana completa 13,661 s, maior intervalo Tk 44 ms; OCR integrado 0,367 s; Piper mediana 1,034 s. Vosk real reconheceu 5/5 palavras de áudio sintético em 0,893 s. O ensaio integral falhou no Moondream real (descrição vazia, done_reason stop, eval_count 1) com imagem sintética válida. Não chegou ao relatório final de memória/OOM. Não confundir falha de inferência com falha do dispositivo.

## RC16
- FFmpeg redimensiona foto autorizada antes da codificação PNG, preserva proporção e limita threads de filtro/codificação. Mantém aquecimento de oito quadros, limite de captura e validação.
- Validação de quadros ao vivo antes da inferência rejeita imagens pretas, corrompidas ou excessivas. Não envia tais quadros ao modelo.
- Moondream com resposta final vazia via streaming: uma tentativa sem streaming com mesma imagem, pergunta, modelo, barreira de memória e tempo restante do pedido. Nunca repete após cancelamento. Não garante correção do modelo nem interrupção imediata da leitura bloqueada.
- Ensaio FFmpeg real com fonte sintética Full HD; desenvolvimento isolado gerou PNG 512x288, 35089 bytes. Novo teste integrado de câmera sintética e quadro preto sob 4 GB; ensaio multimodal real original preservado. Não certifica V4L2 físico, câmera, reconhecimento de objetos complexos ou leitura de imagens reais.
- Preserva política 4/8/16 GB, benchmarks pareados RC15 e gates #128/#119. CI pendente. RC14 falhou; não promover como estável. RC16 consolida correções das candidatas precedentes, sem necessidade de publicar uma candidata reprovada.
