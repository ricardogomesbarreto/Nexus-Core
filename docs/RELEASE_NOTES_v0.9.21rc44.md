# NEXUS CORE 0.9.21-rc.44

Candidata corretiva baseada na RC42 (RC43 não aprovada). Corrige falso desconto de memória no cgroup v2 ilimitado; mantém reserva de segurança e impede contornar a admissão no perfil normal. Alternativa de texto leve instalada `qwen3:0.6b` para padrão automático, sem download implícito e sem downgrade de JSON/ações. O log identifica o modelo leve. Reavalia a cada turno, voltando ao padrão quando há margem. Mantém autorização de ferramentas, OCR local, voz, dados PostgreSQL e desligamento seguro. Migração dev/rc preserva slots anteriores; verificação automática de releases continua estável-only.

Aceite obrigatório: ambos perfis com Brave aberto em Ubuntu físico (6,5 GiB efetivos); texto leve/normal, escrita, voz real, câmera, OCR, ações autorizadas, cancelamento e fechamento; CI integrada de 4 GB e zero OOM. Sem aceite integral nesta etapa.

O instalador oferece o modelo leve com consentimento. A visão no perfil normal também verifica a memória para transportes reais; quando a seleção é automática, pode usar Qwen visual instalado antes do envio de uma imagem, preservando escolha explícita. A visão compacta permanece dependente da homologação local.
