# ADR-002 — Runtime local

A V1.1 usa FastAPI + Uvicorn em 127.0.0.1:8765. O navegador acessa o frontend servido pelo backend local. O GitHub Pages continua como apresentação e ponto de download.

As credenciais não são enviadas ao frontend público, não são armazenadas no localStorage e não entram no Git. A janela de pasta usa zenity quando disponível.
