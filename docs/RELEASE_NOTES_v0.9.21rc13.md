# NEXUS CORE 0.9.21rc13 — diagnóstico de hardware

## Referência RC12
[CI 46282664951](https://github.com/ricardogomesbarreto/Nexus-Core/actions/runs/46282664951): 1933 testes, 20 turnos (16 completos, 4 cancelados), mediana de primeiro texto 2,936 s e resposta completa 14,929 s, maior intervalo Tk 47 ms, pico cgroup 3.361.071.104 bytes, zero OOM. OCR integrado 0,235 s, Piper mediana 0,633 s. Ambiente de 4 GB, duas CPUs, sem swap, testes sequenciais; não certifica câmera, áudio físico ou inferência multimodal.

## RC13
- Diagnóstico passivo `python -m nexus.platforms.hardware`: RAM efetiva e disponível, CPUs lógicas acessíveis, arquitetura, espaço livre do volume pessoal, perfil e sugestões. Não altera o perfil nem inicia serviços; não é benchmark de inferência.
- Instalador mostra diagnóstico e alertas antes de instalar pacotes. Preserva autorização e dependências existentes.
- Testes de classificação por RAM utilizável, alertas e ausência de afirmação de homologação.

## Requisitos de engenharia propostos
| Componente | Mínimo ECO | Recomendado | Ideal |
|---|---|---|---|
| RAM nominal | 4 GB | 8 GB | 16 GB |
| CPU x86-64 | 2 núcleos | 4 núcleos / 8 threads | 8 núcleos |
| Disco livre | 15 GiB SSD | 30 GiB SSD NVMe | 60 GiB SSD NVMe |
| SWAP sugerida | 4 GB | 4 GB | 4–8 GB |
| Sistema | Ubuntu 24.04 LTS | Ubuntu 24.04 LTS | Ubuntu LTS compatível |

GPU dedicada opcional. Python 3.12+; PostgreSQL local; Qwen3 1.7B; Tesseract por+eng; Vosk e Piper/RHVoice conforme instalação. Perfil ECO prefere Moondream, Balanced prefere Gemma3 4B. Mesmo 8 GB não garante visão sob pressão de memória. Classificação usa RAM efetiva (3500/7000/14000 MiB), não capacidade nominal. Espaço e swap são sugestões, não requisitos homologados. Outras distribuições permanecem somente diagnósticas no instalador. CI RC13 e aceite físico pendentes (#119); publicação sequencial das candidatas.
