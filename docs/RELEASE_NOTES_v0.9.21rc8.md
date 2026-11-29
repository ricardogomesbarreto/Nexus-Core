# NEXUS CORE 0.9.21rc8 — candidata de desempenho

## Referência RC6
CI pós-merge [46269304145](https://github.com/ricardogomesbarreto/Nexus-Core/actions/runs/46269304145): 1919 testes aprovados; desktop Tk, PostgreSQL e Qwen3 1.7B em contêiner limitado a 4.000.000.000 bytes, sem swap, duas CPUs. Oito respostas completas e dois cancelamentos em dez turnos; média até o primeiro texto 3,99 s, média de resposta completa 10,14 s; pico cgroup 3.311.267.840 bytes; maior intervalo da interface 33 ms; zero OOM. Voz desativada durante o ensaio. Não é aceite físico geral.

## RC8
- Benchmark de OCR real com captura sintética, 5 repetições em 1536 e 768 px, Tesseract por+eng, uma thread. Registra mediana, máximo, CPU, máximo RSS cumulativo dos filhos e linhas reconhecidas.
- Testa também a integração LocalVision, impedindo consultas/inferência Ollama durante OCR.
- Acrescenta resumo JSON de latência textual, limite de 30 s para primeiro texto, 90 s para resposta completa e 500 ms para intervalo máximo do loop Tk. Estes são limites de regressão de CI, não promessas de latência.
- Ensaio compartilhado de 4 GB sem swap exige zero eventos OOM e OOM-kill.
- Preserva orçamento de inferência textual, proteção de memória e vozes da RC7.

## Ensaio isolado de desenvolvimento
Tesseract local, imagem sintética, sem NEXUS CORE/Ollama/PostgreSQL: 1536 px mediana 0,251 s, máximo 0,268 s, CPU média 0,255 s; 768 px mediana 0,201 s, máximo 0,205 s, CPU média 0,195 s; 4/4 linhas em todas as dez execuções. RSS máximo cumulativo dos filhos de 114544 KiB. Ambiente distinto da CI e do notebook, não generalizável a telas complexas. Integração completa ainda depende da CI RC8.

## Aceite
RC7 precisa ser publicada antes do merge RC8. CI e teste físico permanecem pendentes (#119). Não é uma versão estável.
