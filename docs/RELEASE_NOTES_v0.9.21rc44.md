# NEXUS CORE 0.9.21-rc.44

Candidata corretiva baseada na RC42 (RC43 não aprovada). Corrige falso desconto de memória no cgroup v2 ilimitado; mantém reserva de segurança e impede contornar a admissão no perfil normal. Alternativa de texto leve instalada `qwen3:0.6b` para padrão automático, sem download implícito e sem downgrade de JSON/ações. O log identifica o modelo leve. Reavalia a cada turno, voltando ao padrão quando há margem. Mantém autorização de ferramentas, OCR local, voz, dados PostgreSQL e desligamento seguro. Migração dev/rc preserva slots anteriores; verificação automática de releases continua estável-only.

Aceite obrigatório: ambos perfis com Brave aberto em Ubuntu físico (6,5 GiB efetivos); texto leve/normal, escrita, voz real, câmera, OCR, ações autorizadas, cancelamento e fechamento; CI integrada de 4 GB e zero OOM. Sem aceite integral nesta etapa.

O instalador oferece o modelo leve com consentimento. A visão no perfil normal também verifica a memória para transportes reais; quando a seleção é automática, pode usar Qwen visual instalado antes do envio de uma imagem, preservando escolha explícita. A visão compacta permanece dependente da homologação local.

O gate de CI agora exige 15 etapas, incluindo download explícito no container descartável e inferências reais nos dois modelos de texto em Eco e Balanced. Para reproduzir o cenário de 1.726 MiB, a etapa limita somente a leitura de admissão a um valor menor ou igual à RAM realmente disponível; não injeta falsa margem nem altera o limite de 4 GB. O retorno ao modelo normal usa a medição real. O smoke de wheel usa a tag RC42 fixada por SHA e testa ida e volta para RC44. Isso não substitui a medição no notebook de 8 GB.
