# NEXUS CORE 0.9.21rc30 — candidata

- Proteção de tamanho do modelo em todo Eco, margem de 512 MiB; lease até 4 s somente com folga e streaming.
- Política concisa opt-in no Eco; escrita e ferramentas mantêm limites.
- Retry único de revisão IA somente se eco literal, com timeout restante limitado a 30 s; validação preservada. CLI retorna attempts.
- Benchmark registra pico cgroup e tentativas. Sem novas dependências ou mudanças no PostgreSQL e ícone.
- RC29: 1991 testes aprovados, mediana primeiro texto 6,604 s, total 8,814 s, UI 34 ms, 0 OOM; escrita e visão reprovadas. CI RC30 e aceite físico pendentes.
