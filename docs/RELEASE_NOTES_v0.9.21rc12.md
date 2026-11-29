# NEXUS CORE 0.9.21rc12 — candidata multimodal

## Referência RC11
[CI 46281591639](https://github.com/ricardogomesbarreto/Nexus-Core/actions/runs/46281591639): 1930 testes aprovados, 20 turnos, 16 completos e 4 cancelados; mediana até primeiro texto 5,459 s, mediana completa 10,643 s, maior intervalo Tk 50 ms, pico cgroup 3.376.148.480 bytes, zero OOM. OCR integrado 0,279 s; Piper/Faber mediana 0,840 s, recuperação após cancelamento aprovada. Contêiner 4 GB, duas CPUs, sem swap; testes sequenciais, sem hardware físico.

## RC12
- Análise visual com callback de cancelamento usa transporte NDJSON limitado, quando disponível. Mantém imagem autorizada, opções do modelo e barreira de memória; não publica descrições parciais. Fecha resposta HTTP ao detectar cancelamento entre trechos; não tenta carregar outro modelo automaticamente.
- Transporte verifica cancelamento imediatamente após leitura, inclusive EOF, antes de interpretar a resposta. Conserva orçamento e cadência da conversação textual.
- Sem callback ou com adaptador sem streaming, mantém rota anterior.
- Testes com transporte HTTP simulado verificam imagem, conclusão, fechamento e cancelamento. Não é uma prova de inferência real multimodal em 4 GB. Cancelamento durante abertura da conexão ou leitura bloqueada ainda pode depender do timeout; não garante liberação imediata do modelo pelo servidor.
- Preserva ensaios de 20 turnos, OCR e Piper.

## Aceite
CI RC12 e homologação física pendentes (#119). Publicar candidatas anteriores em sequência. Não é versão estável.
