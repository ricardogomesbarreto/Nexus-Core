# NEXUS CORE 0.9.21rc61

Abra **Áudio** no menu da janela. Ajuste a velocidade de 75% a 150% e o volume de 0% a 100%. Clique em **Aplicar à próxima fala**. Os valores são salvos nas preferências locais. As instalações anteriores começam com ambos em 100%. O volume afeta apenas o CORE.

- Ctrl+Shift+R pausa ou retoma o processo de fala em andamento no Linux. A escuta permanece suspensa durante a pausa. Um trecho já enviado ao dispositivo de áudio ainda pode tocar.
- Ctrl+Shift+S interrompe a fala atual. Ctrl+Shift+V liga ou desliga a leitura das próximas respostas.
- Piper e RHVoice usam FFmpeg quando a velocidade ou o volume são personalizados. O eSpeak NG usa controles próprios. Volume zero suprime a reprodução.
- Ctrl+Shift+K também funciona na prévia da câmera.

## Memória e privacidade

Digite **/memoria voz 5** para autorizar a memória de número 5 em perguntas de texto e voz, após confirmação. Substitua 5 pelo ID desejado. A resposta poderá ser ouvida por outras pessoas. **/memoria ativar 5** restringe a consulta automática às perguntas digitadas. **/memoria estado** mostra a seleção e **/memoria desativar** revoga a autorização. As escolhas de memória terminam com a sessão.

## Validação física

Com o volume baixo, teste cada voz. Faça uma pausa, retome e interrompa uma segunda resposta. Confira a volta da escuta e se o microfone não registra a fala do assistente. Reinicie o aplicativo para verificar os ajustes. Repita em PipeWire e ALSA. A tela virtual e os testes de processos locais não medem eco acústico nem a latência do equipamento.
