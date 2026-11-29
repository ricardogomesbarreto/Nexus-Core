# NEXUS CORE 0.9.21rc11 — candidata de cancelamento OCR

## Referência RC10 verificada
[CI 46279638809](https://github.com/ricardogomesbarreto/Nexus-Core/actions/runs/46279638809): 1927 testes aprovados, 20 turnos, 16 completos e 4 cancelados. Mediana até primeiro texto 3,403 s; mediana completa 14,509 s; maior intervalo Tk 29 ms; pico cgroup 3.329.990.656 bytes; zero OOM. OCR integrado 0,230 s. Piper/Faber: mediana 0,746 s, máximo 0,796 s, recuperação após cancelamento aprovada. Limite de 4 GB, duas CPUs, sem swap. Ensaios sequenciais; não certificam dispositivos físicos. A maior duração textual em relação à RC9 requer comparação controlada; executores distintos.

## RC11
- OCR de tela e transcrição com callback de cancelamento usam subprocesso monitorado a cada 200 ms, mantendo prazo total de 12 s, uma thread e a resolução anterior.
- Cancelamento encerra e recolhe o subprocesso OCR, descarta a resposta e não carrega o modelo multimodal em contingência.
- A rota sem callback conserva o comportamento anterior. Não modifica o transporte Ollama nem cancela instantaneamente inferência multimodal ou captura via portal.
- Testes de subprocesso real, integridade da entrada após sondagem, ausência de fallback após cancelamento e OCR integrado real pela rota monitorada.
- Preserva os orçamentos de conversação e voz e os ensaios de 20 turnos em 4 GB.

## Aceite
CI RC11 e homologação física pendentes (#119). Publicar as candidatas anteriores em sequência. Não é versão estável.
