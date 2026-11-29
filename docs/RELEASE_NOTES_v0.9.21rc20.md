# NEXUS CORE 0.9.21rc20 — escrita natural e Humanizer

Adaptação local de Humanizer 4.0.0 (Siqi Chen, MIT, https://github.com/blader/humanizer), a partir do ZIP fornecido. Licença original em THIRD_PARTY_HUMANIZER_LICENSE.txt e no wheel. A adaptação não executa o plugin Claude/Cursor nem instala modelo adicional.

- Conversação recebe orientação curta de escrita natural sem segundo passe automático.
- Comandos de texto: /humanizer ou /revisar, /artigo, /livro, /capitulo, /relatorio, /email, /sumario, /aula. Também reconhece pedidos explícitos de escrita e revisão em linguagem natural. /livro gera esboço e /capitulo gera uma seção; não promete livro completo.
- Revisão de até 320 caracteres por vez, contexto de criação até 600. Amostra opcional: `/humanizer Amostra: ...` seguida de nova linha `Texto: ...`. A amostra informa estilo, não fatos.
- Proteção sintática de números, links, trechos entre aspas e código inline. Se a revisão alterar elementos protegidos ou atingir limite de geração, mostra o original; não é verificação semântica de todos os fatos. Não edita arquivos nem publica, não inventa bibliografia. Mantém permissões de ferramentas. Manuscritos longos e exportação integrada DOCX/PDF são próximos trabalhos; não há promessa de escapar de detectores de IA.
- Nova suíte de testes unitários e ensaio real Qwen3 1.7B em 4 GB. Metas de desempenho mantidas, sem resultados RC20 ainda.

## RC19 e ambiente físico

CI RC19: 1958 testes pytest aprovados; desktop medianas 6,901 s/10,210 s, UI 41 ms. Moondream 2/5, Qwen3.5 4/5 com falha no foguete; ambas CI integrais reprovadas. Webcam física capturou quadro e Vosk funcionou no notebook informado pelo usuário, mas precisão visual permanece insuficiente. Gate #128 aberto.

Diagnóstico do usuário: current aponta v0.9.19.dev1 (309 MiB), previous v0.9.12 (308 MiB); v0.9.11 (308 MiB) e v0.9.21rc4 (317 MiB) são candidatos a revisão de retenção, não remoção automática. PostgreSQL 19 main ativo antes de parar, 16 e 18 parados; todos os dados devem ser preservados até inventário/backup. Ollama 4,6 GiB inclui CUDA e ROCm; não remover bibliotecas manualmente. Serviços encerrados sob demanda; 1,9 GiB RAM disponível e 2,6 GiB swap ocupada após parar não provam consumo do CORE. 
