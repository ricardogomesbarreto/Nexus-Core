# NEXUS CORE 0.9.21rc9 — candidata de estabilidade prolongada

## Referência verificada
RC8: [CI 46270142296](https://github.com/ricardogomesbarreto/Nexus-Core/actions/runs/46270142296), 1924 testes aprovados, 8 respostas completas, 2 cancelamentos, mediana até primeiro texto 4,252 s, mediana de resposta completa 10,022 s, máximo 10,54 s, maior intervalo Tk 31 ms, pico cgroup 3.317.706.752 bytes, zero OOM. OCR integrado 0,214 s, 4/4 linhas e nenhuma consulta Ollama. Contêiner de 4 GB, 2 CPUs e sem swap. Voz desativada durante o ensaio textual.

## RC9
- Amplia o ensaio real de conversação de dez para vinte solicitações, com dezesseis respostas completas e quatro cancelamentos, mantendo limites de regressão.
- Instala Piper no ambiente descartável de aceitação e prepara a voz Faber PT-BR pelo instalador de modelos existente.
- Exercita LocalSpeaker com três frases e síntese neural real, valida WAV mono PCM de 16 bits não silencioso com reprodutor de teste, registra tempo de execução, duração do áudio, fator de tempo real, CPU e pico RSS cumulativo dos filhos. Verifica cancelamento antes do início. Não há reprodução física nem avaliação perceptiva da voz.
- Executa voz depois de descarregar o modelo textual e após o OCR; mantém limite compartilhado de 4 GB e zero OOM. Não comprova execução simultânea de visão e voz.
- Preserva o perfil ECO e o orçamento textual da RC8. Nenhuma alteração na prosódia ou nas dependências obrigatórias do usuário.

## Aceite
CI RC9 e homologação física pendentes (#119). RC8 deve ser publicada antes da promoção RC9. Não é uma versão estável.
