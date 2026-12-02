# NEXUS CORE 0.9.21rc37 — recuperação de rascunhos

- RC36: 2022 testes passaram; primeiro desktop 16/4, mediana 1,325/4,670 s, UI 42 ms, pico 3.079.389.184 bytes, OOM 0. Qwen 5/5; Moondream legado 2/5. CI principal interrompida por artigo truncado antes dos ciclos mistos e segundo desktop.
- Rascunhos truncados podem ser regenerados uma única vez, com mesmo tema, instruções de segurança preservadas, limite de 192 tokens e timeout até 30 s dentro do prazo restante. Se falhar, mantém rascunho inicial explicitamente parcial; não salva arquivos, não mascara truncamento. Cancelamento descarta resultado tardio. Revisões mantêm proteção existente.
- CLI, desktop e ensaio real compartilham a política. A falha de escrita é registrada e mantém reprovação final, permitindo prosseguir nos ensaios independentes. Ambos gates de desktop e ciclos multimodais continuam obrigatórios.
- Sem mudança de runtime, banco, dependências ou limite de RAM. CI RC37 e aceite físico pendentes; sem promoção estável. Atualização via terminal quando homologada.
