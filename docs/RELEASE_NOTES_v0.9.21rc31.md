# NEXUS CORE 0.9.21rc31 — candidata

- Recuperação de RAM após inferência Eco própria com lease de 0 ou 4 s: aguarda no máximo 5 s, sem descontar pesos residentes nem reduzir a margem de admissão. A espera é cancelável; pressão persistente bloqueia o modelo.
- Humanizer distingue erro de memória na segunda tentativa, sem repetir indefinidamente e preservando o original. CLI fornece diagnóstico estruturado e RAM disponível.
- Testes simulam recuperação, expiração e cancelamento. Sem alteração de banco, dependências ou identidade visual.
- RC30: 1998 testes aprovados; revisão e escrita reais aprovadas na CI, mediana 4,850/6,619 s, UI 52 ms, pico desktop 3,33 GB, OOM 0. Qwen3.5 5/5; Moondream 2/5, CI principal reprovada. Mantidos os benchmarks de visão; promoção estável bloqueada.
