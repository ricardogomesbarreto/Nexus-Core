# NEXUS CORE 0.9.21rc57

A prévia ao vivo descarta quadros iniciais ilegíveis ou quase pretos enquanto a câmera ajusta a exposição. O prazo inicial permanece em 12 segundos. A captura pelo portal combina transparência com fundo preto e interrompe a análise se a seleção ficar totalmente preta. Uma tela intencionalmente preta também ativa esse aviso.

## Validação pendente no Ubuntu com Wayland

1. Abra Câmera com a tampa fechada. Abra a tampa antes de 12 segundos e confira se a prévia aparece sem reiniciar. Desligue a câmera e confira o indicador físico.
2. Repita mantendo a tampa fechada e verifique se o aviso orienta a conferir iluminação e privacidade.
3. Em Tela, selecione uma área com texto visível. Confira a prévia. Cancele a próxima seleção e confirme que nenhuma análise começa.
4. Em Janela, verifique se apenas o conteúdo autorizado aparece. Em portais antigos, confira a orientação para seleção manual sem captura automática da tela inteira.

Os testes automatizados usam JPEGs gerados em memória e arquivos de portal simulados. Não substituem a validação da webcam e do compositor reais.
