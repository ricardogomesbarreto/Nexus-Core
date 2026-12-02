# NEXUS CORE 0.9.21rc40 — margem de CPU interativa

- RC39: 2064 testes, 12/13 etapas; desktop 16/4 em ambas sessões, mediana inicial 1,022/1,067 s, total 2,933/2,926 s, UI 46/68 ms, pico sessão 3.999.997.952 bytes e zero OOM. Qwen 5/5, três ciclos mistos, escrita e voz aprovados. Moondream legado continua não homologado.
- Única falha integrada RC39: UI de 68 ms no terceiro turno da segunda sessão, cancelado durante carregamento frio. Causa exata ainda não instrumentada. RC40 testa num_thread=1 apenas para conversação streaming opt-in no Eco compacto, para reduzir competição pelo CPU; não é garantia de afinidade ou reserva exclusiva. Perfil Eco maior, balanced, escrita, visão e não streaming preservados. Orçamento de contexto/tokens, admissão de RAM e lease não mudam.
- Diagnóstico por turno separa duração do envio e máximo root.update do intervalo original de UI. Nenhum limite alterado. Seis casos parametrizados de regressão.
- CI e aceite físico pendentes; sem promoção estável. Atualização final pelo terminal, sem arquivos offline.
