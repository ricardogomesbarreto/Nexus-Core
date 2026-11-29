# NEXUS CORE 0.9.21rc7 — candidata

- Perfil ECO prefere Moondream também em máquinas acima de 5 GiB; instalador alinhado. Se o modelo preferencial não estiver instalado e houver alternativas, escolhe a menor com tamanho conhecido. Mantém a barreira de memória antes de enviar imagens.
- Seleção explícita por parâmetro prevalece sobre variável de ambiente; modelo explícito ausente não é substituído automaticamente.
- Resposta visual recebida após cancelamento é descartada. Não implica interrupção imediata de inferência remota local.
- Diagnóstico passivo de microfone usa o mesmo seletor PipeWire/ALSA do reconhecimento, sem capturar áudio.
- Preserva OCR, Piper, dependências, PostgreSQL e orçamento textual da RC6.

## Aceitação
Testes automatizados e homologação física pendentes. Não declarar 4 GB homologados sem evidência. Issue #119.
