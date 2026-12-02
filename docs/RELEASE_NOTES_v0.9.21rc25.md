# NEXUS CORE 0.9.21rc25 — revisão conservadora e confiança OCR

## Evidências RC24
- Instalação física reutilizando o ambiente RC23 e pip check aprovados.
- Revisões por modelo rejeitadas por protected_markers em 14,126 s e 14,408 s; artigo completo em 18,871 s. Nenhum texto original foi sobrescrito.
- OCR de webcam: primeira captura sem texto, segunda reconheceu "NEXUS CORE" e "A 086" em 5,110 s. Comparação física MJPEG/YUYV: nenhum texto no MJPEG, fragmentos no YUYV. Não se comprovou vantagem de um formato; a qualidade da foto não foi examinada.
- RAM disponível 2,5 GiB e swap 3,9/4 GiB após parada, com atividade de swap em vmstat.
- CI 46312536188: 1983 pytest aprovados, 16 respostas completas/4 canceladas, mediana primeiro texto 6,327 s e total 10,179 s, máximo intervalo UI 113 ms, falha real de revisão por marcadores. CI alternativa 46312536155: Qwen 4/5, foguete novamente reprovado, oom_kill 0. Não há estabilidade integral.

## RC25
- Revisão por modelo volta a usar texto original e instruções curtas, sem exigir reprodução de marcadores artificiais. Validação literal permanece obrigatória, rejeitando também marcadores reservados. Não garante preservação semântica de todos os fatos.
- Revisão conservadora local expande apenas expressões específicas, fora de segmentos protegidos, com verificação final. A prévia identifica model=local-rule; não confundir com sucesso do modelo. O comando preview revisar --model-only permite testar IA sem a regra.
- Teste real de escrita inclui o caso de múltiplos números; em rejeição, registra exclusivamente a resposta às amostras sintéticas fixas, nunca textos privados do usuário.
- OCR de câmera usa TSV do Tesseract, calcula média de confiança por palavra e sinaliza leitura incerta abaixo de 70. Trata-se de indicador heurístico, não probabilidade calibrada de acerto. Não inventa texto nem aumenta a resolução. Não força formatos MJPEG/YUYV. Teste real de OCR sintético adicional.
- Não altera dependências, banco de dados ou instalação gerenciada. Limite de 4 GB preservado, sem garantia de latência. CI, revisão real, qualidade física da foto e precisão visual continuam gates abertos. Não promover versão estável antes de aprovação #128.
