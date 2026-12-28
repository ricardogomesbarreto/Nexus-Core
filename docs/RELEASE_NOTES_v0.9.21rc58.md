# NEXUS CORE 0.9.21rc58

## Leitura local no Ubuntu

Instale os componentes necessários com `sudo apt install poppler-utils util-linux tesseract-ocr tesseract-ocr-por tesseract-ocr-eng`. Mantenha o suporte de visão com Pillow. A transcrição dispensa o Ollama. Perguntas livres dependem de um modelo visual local compatível.

Em **Imagem/PDF**, selecione um arquivo autorizado de até 20 MiB e uma página de 1 a 5000. Confirme a leitura. O CORE abre o arquivo e processa uma página por autorização. A resposta fica visível na conversa. O original permanece intacto.

- “Leia o texto” prioriza a camada textual. Se houver apenas uma imagem, o CORE renderiza a página e usa Tesseract. Em páginas mistas, um cabeçalho textual pode impedir o OCR da parte digitalizada.
- Uma pergunta livre usa a imagem da página. A resposta do modelo precisa de conferência.
- Cada processo Poppler tem limite de 384 MiB de espaço de endereçamento, 10 segundos de CPU e cerca de 12 segundos de tempo total. A imagem tem até 1536 pixels no maior lado. O texto exibido tem até 12 mil caracteres. A conversão usa arquivo temporário anônimo.
- PDFs protegidos, páginas inexistentes e documentos que excedem os limites podem falhar. Não há leitura automática de todas as páginas.

## Validação pendente

Conferir a interface no Ubuntu, OCR com o modelo português, perguntas com Ollama e uso prolongado sob 4 GB. Os testes com texto incorporado e imagem digitalizada cobrem caminhos distintos.
