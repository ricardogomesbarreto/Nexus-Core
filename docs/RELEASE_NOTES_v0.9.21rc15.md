# NEXUS CORE 0.9.21rc15 — otimização textual controlada

## Bloqueio identificado na RC14
[CI 46285673418](https://github.com/ricardogomesbarreto/Nexus-Core/actions/runs/46285673418) concluiu 20 turnos (16 completos e 4 cancelados), mediana até primeiro texto 4,024 s, mediana completa 9,075 s, maior intervalo Tk 37 ms, OCR 0,219 s e Piper mediana 0,547 s. O ensaio integral falhou na instalação do modelo Vosk oficial: a estrutura legada tem final.mdl na raiz, não am/final.mdl. Pico final e zero OOM não foram registrados nesse ensaio interrompido. Corrigida validação da estrutura legada em RC14, preservando limites de extração e origem HTTPS. Aguardar CI corrigida e ensaio multimodal.

## RC15
- Política opt-in de concisão em conversação no perfil ECO compacto: recomenda 2–3 frases curtas, preserva explicações detalhadas solicitadas. Não muda limites de tokens, contexto, memória, ferramentas ou perfil Balanced.
- Benchmark pareado no mesmo executor, quatro perguntas com duas políticas em ordem alternada, modelo descarregado antes de cada chamada. Registra latência inicial e total e tokens de saída. Não substitui avaliação semântica ou teste GUI; ganhos ainda não confirmados.
- Mantém testes de 20 turnos, Vosk, Piper, OCR e visão, limite 4 GB/2 CPUs sem swap. Metas de mediana até 3 s e 8 s; UI até 50 ms; OCR até 2 s; Piper até 1 s; zero OOM. Não confundir metas com limites de regressão mais amplos.
- Política oficial de hardware: 4 GB meta mínima, 8 GB recomendado, 16 GB ideal. Gate #128 continua aberto, inclusive aceite físico, segurança, atualização e recuperação. Não publicar estável sem evidências.
