# NEXUS CORE 0.9.21rc32 — candidata visual

- Foto MJPEG preferencial 1280×720 (OCR) ou 640×480 (objetos), 30 fps; fallback único para negociação V4L2 padrão e exposição mais longa. 8 s por captura, sem gravação persistente. Quadro preto continua rejeitado.
- OCR de câmera com segunda passagem opcional de contraste e PSM6 quando confiança abaixo de 70; exige confiança >=70, ganho >=10 e não reduz quantidade de caracteres alfanuméricos. Confiança não equivale a precisão calibrada. Não interpreta objetos via OCR.
- Diagnóstico inclui memória mínima estimada, margem de 512 MiB preservada. Sem alterações em dependências, banco ou modelos padrão. Qwen3.5 explicitamente selecionável.
- RC31: 2002 testes aprovados, pico desktop 3,39 GB e zero OOM; CI principal e alternativa reprovadas. Testes físicos MJPEG confirmam negociação a 30 fps, mas não comprovam qualidade nem latência. CI RC32 e aceite físico pendentes; sem promoção estável.
