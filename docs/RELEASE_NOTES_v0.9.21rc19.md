# NEXUS CORE 0.9.21rc19 — teste físico e modelo visual alternativo

## Resultados RC18
Moondream: 2/5 casos visuais (gato, café), falhou nas duas cores e foguete. Qwen3.5 0.8B experimental: 4/5 (cores, gato, café), falhou no foguete. Execuções com runtimes Ollama diferentes, sem equivalência de benchmark; ambos reportaram oom_kill 0. OCR aprovado. RC18 CI principal 1955 testes pytest aprovados, desktop medianas 6,049 s/10,059 s, UI 48 ms, OCR 0,236 s, FFmpeg sintético 0,098 s, Piper 0,633 s, Vosk 3/5 palavras (limiar >=3). CI integral reprovada pela visão. Não são resultados de webcam física.

## RC19
- LocalVision aceita qwen3.5 explicitamente; contexto visual 2048, temperatura zero, think=false, streaming limitado, proteção de memória e keepalive do perfil. Não instala nem troca modelo padrão automaticamente; runtime Ollama compatível exigido (ensaio anterior v0.40.17).
- Suíte alternativa utiliza a implementação real, não adaptador experimental. Mantém os cinco casos, inclusive o foguete reprovado. Metas de latência e aceite físico permanecem.
- Testes de payload, imagem, política de recursos e rejeição antes de inferência. CI pendente.

## Teste físico
Clone a branch release/0.9.21rc19 em diretório separado do ambiente instalado e crie venv Python 3.12+; instale .[voice,vision,maps] e piper-tts>=1.3,<2. Use os modelos locais existentes; a opção qwen3.5:0.8b requer download pelo Ollama compatível. Execute --camera-list, --camera-test INDEX, --vision-camera INDEX --vision-question "Leia o texto" sem modelo explícito, --vision-camera INDEX --vision-model moondream:latest --vision-question "Que objeto aparece na foto?" e repita com qwen3.5:0.8b. Confira a resposta contra objeto conhecido. Teste também --voice-check e --microphone-test. Para desktop, use as credenciais privadas existentes apenas em ambiente local, com backup prévio dos dados, e NEXUS_VISION_MODEL=qwen3.5:0.8b. Não compartilhe fotos privadas ou credenciais. Gate #128 aberto; não é versão estável.
