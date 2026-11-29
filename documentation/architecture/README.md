# Arquitetura

O GitHub Pages hospeda somente o frontend. Consultas reais, OAuth Google e credenciais institucionais permanecem no backend local, ligado ao loopback. O frontend usa uma camada de tipos e um conversor determinístico de equações para manter a interface independente dos provedores.