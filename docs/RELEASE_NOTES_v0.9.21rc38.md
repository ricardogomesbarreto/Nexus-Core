# NEXUS CORE 0.9.21rc38 — gate integral de evidências

- RC37 visual Qwen 5/5, Moondream 2/5 (legado não homologado); CI integrada ainda em andamento na preparação.
- Registro obrigatório das 13 etapas de homologação com códigos de saída. Falha não é ignorada; etapas independentes restantes podem fornecer evidência, mas após OOM novos workloads não são iniciados e recebem código de falha. Ausência, duplicação, registros inválidos ou saída não zero bloqueiam aprovação.
- Gate final mede pico de memória da sessão completa (não apenas desktop) e exige <=4.000.000.000 bytes e zero oom/oom_kill. Mantidos os limites RC34 e todos os ensaios anteriores.
- 30 casos novos de teste do gate de sessão. Nenhuma mudança de runtime, banco, dependências ou comportamento de produção além da versão. CI integral e aceite físico pendentes; nenhuma garantia absoluta de estabilidade. Atualização futura pelo Git.
