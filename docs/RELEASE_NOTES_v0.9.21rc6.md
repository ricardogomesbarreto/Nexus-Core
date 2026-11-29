# NEXUS CORE 0.9.21rc6 — candidata

- Transcrição explícita de textos em imagens/tela por OCR local por+eng, inclusive textos curtos, sem carregar Ollama. Se OCR falhar, informa a limitação sem inventar texto.
- Imagens selecionadas para transcrição preservam até 1536 px; demais operações continuam com limites anteriores.
- CLI de visão usa o perfil de recursos quando nenhum modelo é especificado; captura de tela pela CLI usa o mesmo caminho OCR do desktop.
- Diagnóstico de voz indica Piper, eSpeak ou indisponível, incluindo disponibilidade do reprodutor local.
- Mantém melhorias RC5 de voz, instalação, mapas e OCR; não altera o orçamento textual.

## Aceite
CI e teste físico de OCR, voz, tela/Wayland, câmera e 4 GB pendentes. Testar perguntas `Leia o texto da imagem` e `O que está escrito na tela?`. Consultar issue #119. Candidata, não versão estável.
