# NEXUS CORE 0.9.21rc54

Candidata para homologação. Depende das mudanças dos PRs #184 e #185. A publicação estável continua condicionada às issues [#128](https://github.com/ricardogomesbarreto/Nexus-Core/issues/128) e [#176](https://github.com/ricardogomesbarreto/Nexus-Core/issues/176).

## Conversa no desktop

Quando a resposta final já está na fila, a janela prioriza essa resposta. Se a prévia ainda ocupa o fim da conversa e coincide com o início da resposta, o Tk acrescenta apenas o trecho que falta. Se o texto mudou, houve uma mensagem intermediária ou o histórico ultrapassou o limite, o aplicativo mantém o caminho normal de substituição. Cancelamentos descartam a prévia.

## Medição em 4 GB

Na [execução anterior](https://github.com/ricardogomesbarreto/Nexus-Core/actions/runs/50570113809), a segunda passagem teve intervalo máximo de 54,591 ms. O coletor registrou 37,147 ms de coleta de memória nesse intervalo. A leitura não identifica sozinha a causa da pausa.

O relatório agora discrimina o tempo de coleta durante o envio (`send_gc_ms`) e entre as amostras de atualização (`ui_gc_wall_ms`). A medição do primeiro intervalo ainda começa antes do envio. O limite de 50 ms, a coleta de objetos Tk na thread gráfica e o teto de 4 GB permanecem iguais.

## Roteiro proposto até 0.9.21 estável

A numeração é uma previsão. Cada etapa pode exigir outra candidata se houver regressão. Não há promessa de precisão absoluta.

| Etapa | Evidência para encerrar a etapa |
|---|---|
| RC54 · interface e fila | Repetir as duas passagens da interface, máximo de 50 ms entre atualizações, medianas de 3 s até o primeiro texto e 8 s até a conclusão. Medir separadamente a fila e repetir 50 perguntas por perfil sem travamentos, duplicações ou falta de memória. |
| RC55 · precisão em português | Aplicar a [revisão semântica](SEMANTIC_REVIEW.md) em ECO e Equilibrado, revisar as respostas abertas e corrigir erros críticos, sobretudo confirmações de ações que ninguém executou. Conferir continuidade, cancelamento e repetição. |
| RC56 · voz | Testar duas falas seguidas, silêncio, ruído, transcrição, indicador de volume, vozes disponíveis, interrupção e retomada com microfone e saída de som reais. |
| RC57 · visão | Validar câmera, foto, arquivos, compartilhamento de tela e janela via Wayland, recusa de permissão, OCR, imagem escura e recuperação após falha. |
| RC58 · memória e ferramentas | Verificar recuperação de histórico e preferências, exclusão, permissões, arquivos, ferramentas locais e restauração do PostgreSQL. Distinguir memória de conversa de treinamento do modelo. |
| RC59 · distribuição e aceite | Executar instalação limpa, atualização, reversão, preservação dos dados e encerramento sem processos órfãos. Repetir o [ensaio físico](PHYSICAL_SESSION_REPORT.md) em Ubuntu/Wayland de 4 GB e verificar separadamente 8 GB. |
| 0.9.21 estável | Confirmar a CI completa no commit integrado, evidências humanas e físicas, revisão de segurança, pacote reproduzível e soma SHA-256. Só então publicar a versão estável. |

Os testes automatizados e os ensaios de hardware têm finalidades diferentes. Identifique a versão exata, o perfil e o ambiente em cada resultado. Não publique conteúdos pessoais das sessões.
