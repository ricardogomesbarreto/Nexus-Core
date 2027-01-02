# NEXUS CORE 0.9.21rc69

Ao executar novamente o instalador Linux na mesma versão ativa, o CORE verifica dependências, versão, plataforma e acesso ao PostgreSQL sem reinstalar pacotes nesse ambiente. Se a preparação de uma versão nova falhar antes da ativação, o instalador tenta remover apenas o ambiente recém-criado. Versões anteriores e registros de recuperação permanecem preservados.

Ao encerrar a sessão, a interface e o script de terminal consultam o estado do serviço depois do comando de parada. Se a mesma instância continuar ativa ou o estado não puder ser confirmado, o registro fica disponível para nova tentativa com `bash scripts/nexus_core_session.sh stop`. Serviços já ativos antes da sessão ou reiniciados por terceiros não devem ser interrompidos.

Para uma instalação pelo arquivo wheel em ambiente virtual dedicado, feche o CORE e use `python -m pip uninstall nexus-core` no mesmo ambiente. Esse procedimento preserva preferências, histórico, banco e modelos. Ele não remove os lançadores de uma instalação gerenciada. A validação automatizada de reinstalação utiliza dados fictícios em diretórios isolados.
