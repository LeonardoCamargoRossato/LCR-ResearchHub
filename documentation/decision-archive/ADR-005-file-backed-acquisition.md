# ADR-005 — Aquisição incremental em arquivos

A v1.3 mantém o runtime React/FastAPI. O catálogo prioriza fontes do inventário de 01/12/2026. Evidência histórica de acesso, capacidade do adaptador e validação do perfil atual são exibidas separadamente.

A implantação começa pelo catálogo e pelas credenciais, prossegue com planos de consulta e rodadas, depois valida recuperação, interface e pacote. O histórico v1.2 permanece intacto. A v1.3 usa arquivos locais e lê a base anterior somente para migrar registros existentes.

Cada página persistida tem cursor de entrada, cursor de continuação, metadados e controles no mesmo arquivo atômico. Esses checkpoints são a fonte de verdade de retomada. ControleAquisicao.xlsx, ResumoPesquisa.xlsx e Resultados.xlsx são projeções que podem ser reconstruídas após interrupção. O diretório selecionado recebe projeções sem acesso fora da raiz autorizada. Rodadas adicionais descartam fontes concluídas, preservam a janela de backoff e ocupam até 30 segundos para iniciar chamadas.
