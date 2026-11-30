# API local — V1.2

A aplicação local usa FastAPI em 127.0.0.1:8765. O frontend nunca chama APIs científicas diretamente.

## Rotas

- GET /api/health
- GET /api/providers
- GET /api/connections
- POST /api/connections/{provider}/configure
- POST /api/connections/{provider}/validate
- DELETE /api/connections/{provider}
- POST /api/research
- GET /api/research
- GET /api/research/{id}
- POST /api/research/{id}/run
- POST /api/research/{id}/export
- POST /api/storage/select-folder

Credenciais são recebidas pelo backend local, mantidas em memória nesta versão e nunca retornadas integralmente, registradas no SQLite ou enviadas ao GitHub Pages.

## Estados

Cada provedor pode estar não configurado, configurado, conectado, com erro, limitado ou indisponível. Uma busca pode terminar como completed, error ou not_configured por provedor; uma falha parcial preserva os demais resultados.
