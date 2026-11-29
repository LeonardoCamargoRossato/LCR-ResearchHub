# Execução local

Baixe o pacote pelo botão **Baixar arquivo para rodar localmente** na página inicial.

No Linux Mint, execute no terminal:

    unzip LCR-ResearchHub-main.zip
    cd LCR-ResearchHub-main
    bash code/scripts/setup.sh
    bash code/scripts/start.sh

A aplicação abre em http://127.0.0.1:8765. O frontend local é servido pelo FastAPI na mesma origem. O GitHub Pages não é usado durante a execução local.

A configuração inicial instala o ambiente Python, as dependências e compila o frontend. A execução cotidiana usa somente start.sh. O runtime atual já verifica a saúde do backend e prepara o seletor nativo de pastas; os conectores científicos oficiais serão adicionados nos próximos commits.
