# ADR-001 — Limite de publicação

## Decisão
A publicação pública contém interface e modo demonstrativo. O backend Python local será integrado em etapa própria.

## Motivo
GitHub Pages não executa FastAPI e não pode receber credenciais institucionais com segurança. A interface não deve sugerir que uma consulta real foi executada sem validação do backend.
