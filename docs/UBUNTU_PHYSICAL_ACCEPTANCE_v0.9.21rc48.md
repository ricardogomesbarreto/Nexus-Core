# Aceite físico — NEXUS CORE 0.9.21-rc.48

Estado: PENDENTE. A CI aprovada do PR #175 não certifica notebook físico de 4 GB. O notebook anterior tinha 6694 MiB efetivos; testes nele são evidência de 8 GB nominais, não de 4 GB. Use um computador de 4 GB nominais sem GPU dedicada para fechar esse requisito. Não desative swap nem force limites no computador de uso diário.

## Preparação (sem excluir dados)
```bash
cd "$HOME/Projetos/Nexus-Core"
git status --short
git fetch origin
git switch main
git pull --ff-only
git rev-parse HEAD
python3 scripts/install_linux.py
~/.local/bin/nexus-core --version
free -h
nproc
printf 'Sessão: %s\n' "$XDG_SESSION_TYPE"
```
Se houver alterações rastreadas locais, preserve-as antes de trocar de branch. Instale a alternativa Qwen2.5 1.5B e o modelo visual Qwen3.5 0.8B se oferecidos e desejados, mantendo os modelos antigos. Registre versão e SHA. Não compartilhe credenciais ou dados pessoais.

## Ensaios em ECO e Balanced
```bash
NEXUS_RESOURCE_PROFILE=eco python3 scripts/observe_desktop.py --interval 2
```
Feche normalmente e repita com NEXUS_RESOURCE_PROFILE=balanced. Em cada perfil: 20 perguntas diferentes (16 concluídas, 4 canceladas durante geração), incluindo DNS, issue, tag, perguntas de matemática, história e uma pergunta de continuidade contextual. Compare as respostas com referências confiáveis; marque imprecisão crítica como FALHA. Envie seis perguntas antes de concluir a primeira, verifique FIFO, rascunho, cancelamento e ausência de repetição. O modo fila não executa ações. Teste sessão prolongada de 50 perguntas, anotando RAM/swap mínima e máxima, latência e congelamentos. Não use dados pessoais nos prompts.

## Dispositivos e integridade
Siga os procedimentos dos roteiros [0.9.17](UBUNTU_PHYSICAL_ACCEPTANCE_v0.9.17.md) e [0.9.18](UBUNTU_PHYSICAL_ACCEPTANCE_v0.9.18.md). Teste duas falas consecutivas com microfone real, Piper e RHVoice, interrupção e retomada; OCR de tela autorizada, câmera, imagem e análise visual; escrita e revisão; arquivo local fictício, autorização negada/aprovada, bibliotecas e ferramentas opcionais. Teste serviços preexistentes e próprios em sessões separadas, nunca pare os utilizados por outros aplicativos. Verifique após fechar:
```bash
free -h
systemctl is-active ollama.service
systemctl is-active postgresql
pgrep -af 'nexus|ollama|postgres|piper|vosk'
```
O nome da unidade PostgreSQL pode variar; verifique o cluster real (por exemplo postgresql@19-main.service). Compare com o estado anterior; não exija inatividade de serviços alheios. A restauração deve ocorrer somente em ambiente descartável.

## Registro
| Item | ECO | Balanced | Evidência |
|---|---|---|---|
| Hardware, SHA, versão, sessão gráfica | PENDENTE | PENDENTE | |
| 20 turnos/4 cancelamentos | PENDENTE | PENDENTE | |
| Rajada de seis e FIFO | PENDENTE | PENDENTE | |
| Qualidade semântica humana | PENDENTE | PENDENTE | |
| Sessão prolongada, RAM/swap, latência | PENDENTE | PENDENTE | |
| Microfone/voz real | PENDENTE | PENDENTE | |
| Câmera, OCR e visão | PENDENTE | PENDENTE | |
| Escrita, ferramentas e autorizações | PENDENTE | PENDENTE | |
| Encerramento e integridade | PENDENTE | PENDENTE | |

Registre na #128 com evidências revisadas. A falta de dispositivo, ausência de modelo ou teste não executado não é aprovação. O observador fornece amostras, não medição exaustiva de pico nem veredito de qualidade. Issue #176 acompanha precisão e pressão. Release estável bloqueada até aceite físico e CI final.
