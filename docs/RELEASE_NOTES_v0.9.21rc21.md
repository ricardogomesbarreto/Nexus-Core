# NEXUS CORE 0.9.21rc21 — manuscritos, visão e armazenamento

- OCR solicitado explicitamente pela webcam preserva até 1536 pixels no maior lado, sem aumentar a resolução da inferência multimodal comum. A resolução real depende do dispositivo. Descrições limitadas pelo modelo são sinalizadas como parciais; isso não prova precisão visual.
- Área de manuscritos local, explícita, em ~/Nexus-Manuscripts: criar artigo/livro/relatório, gerar prévia de seção ou revisão via Humanizer/Ollama local, guardar texto aprovado e referências fornecidas pelo autor, reunir seções numeradas em Markdown. Não sobrescreve arquivos, usa política de caminho existente, não executa ações a partir do texto gerado. Limites: 256 seções, 64 KiB por seção e 8 MiB por exportação. A prévia permanece limitada ao contexto RC20; não é geração autônoma de livro. Referências são transcritas, não verificadas; ABNT/APA/IEEE automáticas ainda pendentes.
- Integração inicial com Craft: o Markdown exportado pode ser convertido para DOCX/PDF pela ferramenta WordCraft existente, mediante pedido explícito com caminho de origem e destino e confirmação. PdfCraft existente extrai texto de PDF por solicitação; ainda não há pipeline integrado de revisão e exportação final. CLIs opcionais precisam estar instaladas e compatíveis.
- Diagnóstico somente leitura: python -m nexus.platforms.storage. Inventaria diretórios conhecidos, espaço e versões gerenciadas; protege current, previous e o ambiente em execução. Se referências/metadados forem inconsistentes, bloqueia classificação como candidato. Não apaga nada, não usa sudo, não soma caminhos compartilhados e não declara candidatos seguros para exclusão. Pode não contabilizar dados inacessíveis.
- Testes de resolução OCR e truncamento; FFmpeg real com fonte sintética de maior resolução; testes de projetos, preservação de arquivos, referências, prévia e inventário. Mantém Humanizer real, ensaio multimodal e limite 4 GB. CI alternativa Qwen3.5 repetida, sem retirar casos reprovados. CI RC20 ainda em execução na última consulta; não há confirmação de metas da RC21.
- Radeon 610M do notebook: driver amdgpu ativo. Não remover CUDA/ROCm/Vulkan manualmente; validar backend utilizado pelo Ollama e compatibilidade antes de escolher distribuição compacta. PostgreSQL e dados de versões anteriores não são modificados. Redução de dependências e limpeza efetiva permanecem pendentes de análise.
- Gate #128 aberto, política 4/8/16 GB preservada; nenhuma promoção estável antecipada.

## Exemplo de uso (após instalar a candidata em ambiente isolado)
```bash
python -m nexus.platforms.storage
python -m nexus.agent.manuscript create redes livro "Fundamentos de redes"
printf '%s\n' 'Esboço de capítulo sobre TCP/IP' | python -m nexus.agent.manuscript preview capitulo
printf '%s\n' 'Texto revisado e aprovado pelo autor.' | python -m nexus.agent.manuscript add redes 1 "Introdução"
printf '%s\n' 'Referência real conferida pelo autor.' | python -m nexus.agent.manuscript reference redes 1
python -m nexus.agent.manuscript export redes rascunho
```
Substitua os exemplos por conteúdo e referências reais. Para converter, use pedido explícito no desktop: "Converta /home/USUARIO/Nexus-Manuscripts/redes/rascunho.md em /home/USUARIO/Nexus-Manuscripts/redes/rascunho.docx" e confirme a ação. Não inventar fontes.

## Resultado confirmado da RC20
CI 46303358482: 1971 testes pytest aprovados; desktop mediana 4,981 s até primeiro texto, 9,563 s total, UI 58 ms; 16 respostas e 4 cancelamentos. A revisão real Humanizer foi recusada pela verificação de elementos protegidos; não homologada. RC21 adiciona lista literal explícita de elementos a preservar no pedido, mantendo a validação e o teste. Nenhum ganho de qualidade ou latência presumido.
