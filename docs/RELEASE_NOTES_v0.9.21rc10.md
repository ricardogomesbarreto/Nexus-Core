# NEXUS CORE 0.9.21rc10 — candidata de recuperação de voz

## Referência RC9
[CI 46278361748](https://github.com/ricardogomesbarreto/Nexus-Core/actions/runs/46278361748): 1924 testes aprovados, 20 turnos, 16 completos e 4 cancelados. Mediana até primeiro texto 3,841 s, mediana completa 8,752 s, maior intervalo Tk 27 ms, pico cgroup 3.328.905.216 bytes e zero OOM. OCR integrado 0,211 s. Piper/Faber: três sínteses válidas, mediana 0,550 s, máximo 0,600 s, fator de tempo real mediano 0,145. Ensaio sequencial em contêiner de 4 GB, duas CPUs e sem swap; não certifica hardware ou naturalidade.

## RC10
- Sondagem cooperativa de cancelamento na síntese e reprodução local a cada 200 ms, limite global de 60 s por subprocesso, encerramento e espera de até 1 s antes de escalar para kill. Não reenvia texto após timeout de sondagem. Limpeza atua apenas no processo da operação cancelada.
- Compartilha o comportamento entre Piper, RHVoice e eSpeak, sem mudar prosódia ou orçamento de recursos.
- Testes de subprocesso real, cancelamento com escalonamento e preservação da entrada. Ensaio de Piper acrescenta bloqueio deliberado no reprodutor de teste, cancelamento e síntese subsequente.

## Aceite
CI RC10 e homologação física pendentes (#119). As candidatas anteriores devem ser publicadas em sequência. Não é versão estável.
