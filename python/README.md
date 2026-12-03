# CineFlow em Python - Sprint 3

Esta é a implementação descrita na documentação final. Use `iniciar.bat` (Windows) ou `sh iniciar.sh` (macOS/Linux). Python 3.10 ou superior é necessário; a primeira instalação do Flask requer internet.

Acesse http://127.0.0.1:5000. Contas de demonstração: `gerente@cineflow.test`, `atendente@cineflow.test` e `portaria@cineflow.test`, todas com senha `cineflow123`. Em bancos antigos, cadastre o operador pela tela Usuários.

A inicialização conserva dados existentes e aplica a migração da Sprint 3. Para recriar os exemplos, feche o servidor e execute `resetar-dados.bat` ou `sh resetar-dados.sh`. Há confirmação e backup antes do reset.

Testes no Windows: `.venv\Scripts\python -m unittest discover -s testes -v`.
Testes em macOS/Linux: `./.venv/bin/python -m unittest discover -s testes -v`.

Regras, limitações e instruções completas estão no README da pasta principal. O banco SQLite é local; pagamento e estorno são simulados. A chave de sessão é criada em `instance/chave_sessao`, ou fornecida pela variável `CINEFLOW_SECRET`. Os tempos de trailers e limpeza podem ser ajustados por `CINEFLOW_TRAILERS` e `CINEFLOW_LIMPEZA`.

As fontes UML e as imagens finais ficam em `docs/diagramas/`. A rotina de expiração é executada nas consultas de programação, mapa e compra, e antes das operações de compra; não existe tarefa de segundo plano.
