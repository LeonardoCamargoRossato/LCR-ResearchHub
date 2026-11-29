# ADR-003 — Coleta científica e exportação local

**Estado** — Implementado. Integrações externas aguardam credenciais autorizadas.

O FastAPI serve o frontend no mesmo endereço de loopback. As rotas locais verificam o cliente, Host, Origin e a sessão volátil antes das operações sensíveis. A descoberta retorna a versão e a sessão somente nesse contexto. O Uvicorn ignora cabeçalhos de proxy.

Cada provedor tem um adaptador com URL fixa e credenciais em cabeçalhos. A coleta tem um único worker por pesquisa e executa Scopus antes da Web of Science. Falhas por base preservam a outra saída. O cancelamento aguarda a chamada em curso. O processamento mantém registros científicos em memória durante a execução do backend. O SQLite guarda o histórico metodológico e referências a exportações. Após reiniciar, os arquivos já gerados servem como fontes de download.

O seletor Zenity concede um identificador opaco para um diretório existente. A exportação usa descritores de diretório, valida sua identidade, publica sem sobrescrever arquivos e registra os identificadores dos arquivos gerados.

O website distribui um ZIP versionado no próprio Pages, gerado de uma lista de arquivos do produto. O build registra o commit de origem. O mesmo frontend usa caminhos relativos para funcionar no Pages e na raiz do servidor local.
