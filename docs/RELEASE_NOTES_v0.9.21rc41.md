# NEXUS CORE 0.9.21rc41 — candidata de fechamento

- RC40: CI principal aprovada, 2070 testes, 13/13 etapas, 32 respostas e 8 cancelamentos, mediana inicial 1,320/1,278 s, total 7,059/7,437 s, UI 32/41 ms, pico da sessão 3.999.997.952 bytes, zero OOM. Qwen 5/5 na CI integrada e independente. Moondream legado 3/5, não homologado.
- RC41 preserva o runtime e o orçamento RC40, exceto número da versão. Consolida histórico com main sem perder commits anteriores. Acrescenta smoke de distribuição: builds de RC40 e RC41, teste ZIP, hashes, instalação limpa RC41 em venv, downgrade RC40 e upgrade RC41, pip check, versão, presença do ícone e marcador de estado XDG. Isso não substitui backup/rollback real de PostgreSQL nem aceite físico.
- CI do SHA integrado e publicação de prerelease pelo workflow existente; versão estável permanece bloqueada pelo gate #128. Nenhuma atualização automática de serviços ou modelos do usuário. Instalação pelo terminal, sem atualizador offline.
