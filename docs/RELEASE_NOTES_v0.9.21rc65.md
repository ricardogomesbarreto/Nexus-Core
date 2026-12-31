# NEXUS CORE 0.9.21rc65

O decodificador JPEG recebe dimensões proporcionais à foto validada. Isso permite reduzir a resolução antes de carregar os pixels quando há suporte no decodificador. O limite de entrada, a correção de orientação e a remoção de metadados permanecem ativos.

Na segunda tentativa de leitura de texto pela câmera, a imagem com contraste ajustado segue em tons de cinza para o Tesseract. O CORE libera a imagem intermediária antes da chamada externa.

O ensaio de 4 GB passa de três para seis ciclos de texto, OCR e visão. Entre os dois blocos, o Piper gera fala e o Vosk transcreve o áudio em processo separado. O teste usa imagens e áudio sintéticos. A homologação de câmera e microfone físicos continua pendente.
