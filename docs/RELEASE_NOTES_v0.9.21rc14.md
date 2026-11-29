# NEXUS CORE 0.9.21rc14 — homologação final

- Formaliza política: 4 GB RAM meta mínima ECO, 8 GB recomendados, 16 GB ideais; CPUs AMD/Intel por núcleos e threads no README.
- Amplia o ensaio de 4 GB (2 CPUs, sem swap) com Vosk PT-BR real usando áudio sintético Piper convertido para PCM 16 kHz e duas imagens sintéticas de cores distintas via Moondream real, verificando descarregamento. Não usa câmera ou microfone físicos. Mantém 20 turnos, OCR e Piper, cancelamento e zero OOM.
- Gate de estabilidade: [issue #undefined](https://github.com/ricardogomesbarreto/Nexus-Core/issues/undefined), complementando #119 e #114. CI e aceite físico ainda pendentes. Não é estável.
