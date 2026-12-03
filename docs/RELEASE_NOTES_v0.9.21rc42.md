# NEXUS CORE 0.9.21rc42 — recuperação de dados

- RC41: CI de PR 2070 testes, 13/13 etapas, primeiro texto 1,328/1,320 s, total 7,437/7,645 s, UI 42/39 ms, pico sessão 3.999.997.952 bytes, zero OOM, Qwen 5/5, instalação limpa/downgrade/upgrade aprovados. Tag anotada RC41 aponta para main 6bd6702aa60e06fe1f31c615af0121239809e968 e prerelease confirmada. Moondream 2/5 legado não homologado.
- RC42 preserva código funcional salvo versão; ensaio PostgreSQL cria dois bancos descartáveis na CI, usa APIs reais, verifica rollback, backup pg_dump, restauração pg_restore, comparação de linhas, sequências e índices, reabertura e novos registros sem alteração da origem. Não toca no banco do usuário. Smoke de distribuição atualizado RC41↔RC42.
- Testes implementados, resultados RC42 ainda pendentes. Sem alegação de aceite físico ou de estabilidade absoluta; gate #128 mantido. Atualização via terminal, sem atualizador offline.
