# Medição física local — RC52 ou posterior

Este roteiro complementa o aceite manual da issue #128. A CI não certifica hardware real. Use um equipamento nominal de 4 GB para esse requisito; registre separadamente testes em 8 GB. Não altere swap, limites do kernel ou serviços de terceiros.

No checkout aprovado e com a aplicação fechada, instale a versão candidata com scripts/install_linux.py e confirme ~/.local/bin/nexus-core --version e git rev-parse HEAD. Registre RAM total de free -h, CPUs (nproc), Ubuntu e XDG_SESSION_TYPE. Não publique identificadores da máquina.

Em cada perfil, inicie uma sessão do observador existente, feche a janela normalmente e analise um único log:

```bash
cd "$HOME/Projetos/Nexus-Core"
umask 077
set -o pipefail
NEXUS_RESOURCE_PROFILE=eco python3 scripts/observe_desktop.py --interval 2 2>&1 | tee "$HOME/nexus-eco.log"
python3 scripts/report_physical_session.py "$HOME/nexus-eco.log"
NEXUS_RESOURCE_PROFILE=balanced python3 scripts/observe_desktop.py --interval 2 2>&1 | tee "$HOME/nexus-balanced.log"
python3 scripts/report_physical_session.py "$HOME/nexus-balanced.log"
```

O analisador é local e imprime somente métricas agregadas, estados fixos e avisos; não lê históricos de conversação, não inicia serviços e não envia nada. Código de saída 1 significa evidência incompleta ou falha registrada, não causa diagnosticada. Código 0 não aprova o hardware. O tempo é despacho até conclusão e não inclui fila ou voz. A amostragem não mede pico exato; não confundir RSS da árvore de processos com RAM total incluindo Ollama/PostgreSQL. A mediana da primeira resposta visível precisa de observação independente.

Teste 20 turnos com 4 cancelamentos, rajadas, 50 perguntas por perfil, precisão factual com referências (use também a [revisão semântica curta](SEMANTIC_REVIEW.md)), áudio real, câmera, OCR, ferramentas, autorização e preservação de serviços preexistentes. Confira o estado das unidades reais antes e depois de fechar. Use o roteiro [RC48](UBUNTU_PHYSICAL_ACCEPTANCE_v0.9.21rc48.md) para os demais passos. Registre o relatório agregado e os resultados manuais na #128; não publique logs brutos sem revisão. Ausência de dispositivo ou execução não é aprovação.

Este complemento não altera o motor, o orçamento de RAM, o instalador nem a política de serviços. Não substitui a CI.
