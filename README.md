# CineFlow - Sprint 3

Sistema web de gestão de cinema da disciplina Laboratório de Engenharia de Software (Unilasalle).

Grupo: Henrique Marques Kayser (Product Owner e desenvolvimento), Renan Pederiva Ferreira (Scrum Master e desenvolvimento), Vinicius Martins (desenvolvimento e documentação UML).

## Executar a versão do artigo

A entrega final utiliza **Python 3.10+, Flask 3.1.0 e SQLite**, na pasta `python/`.

No Windows, dê dois cliques em **iniciar.bat**, nesta pasta. No macOS/Linux, execute `sh iniciar.sh`. O endereço é http://127.0.0.1:5000. Na primeira execução é necessária internet para instalar o Flask. O script cria um ambiente virtual e os dados de demonstração apenas em um banco vazio. Bancos da Sprint 2 recebem uma migração que preserva seus dados.

| Perfil | E-mail | Senha de demonstração |
|---|---|---|
| Gerente | gerente@cineflow.test | cineflow123 |
| Atendente | atendente@cineflow.test | cineflow123 |
| Portaria | portaria@cineflow.test | cineflow123 |

Em banco antigo, o gerente cadastra o usuário de portaria na tela Usuários. A atualização não cria contas de demonstração em um banco já utilizado.

## Requisitos entregues

| Sprint | Data prevista | Funcionalidades | Estado do código |
|---|---|---|---|
| 1 | 29/10/2026 | RF01 autenticação; RF02 filmes; RF03 salas e planta; RF04 sessões | Implementados |
| 2 | 12/11/2026 | RF05 programação; RF06 compra; RF07 meia-entrada; RF08 pagamento simulado | Implementados |
| 3 | 03/12/2026 | RF09 cancelamento e estorno; RF10 portaria; RF11 ocupação; RF12 promoções | Implementados |

A entrega também inclui auditoria, três perfis, limite de cinco falhas de login por e-mail e origem em um minuto, formulários com CSRF, chave privada da compra, edição de filmes, tipos de assento, sala em manutenção e suporte a 3D.

O vídeo da apresentação deve ser gravado pelo grupo e enviado ao LEX com a documentação final. O roteiro está no apêndice do artigo e em `docs/roteiro_video.txt`. Não há envio automático ao LEX, GitHub ou Trello.

## Regras da Sprint 3

- Cancelamento integral antes do início da sessão e sem ingresso já utilizado. O estorno é simulado e gera um novo registro ligado ao pagamento aprovado. Repetir o cancelamento não duplica o estorno.
- Portaria confere sessão, pagamento, cancelamento, horário e uso anterior. A entrada abre 30 minutos antes e encerra no término da sessão. Validações aceitas e recusadas geram auditoria.
- Ocupação comercial = ingressos de compras pagas / capacidade da sessão. O relatório filtra período, sala e sessão, separa vendas de entradas e exporta CSV. Reservas e compras canceladas não contam como vendas; corredores não contam como assentos. O total é ponderado pela capacidade e desconsidera sessões canceladas.
- Uma promoção percentual por sessão, válida no período e no dia da semana escolhido. Inteira final = base com desconto; meia = 50% da inteira final. Os valores gravados não mudam quando a promoção é desativada.
- Reservas vencidas não podem ser pagas. Cada assento guarda qual compra tem sua reserva. Transações `BEGIN IMMEDIATE` serializam os escritores do SQLite e evitam dupla venda, dupla entrada e pagamento repetido.

## Testes

No Windows, depois da primeira inicialização:

```bat
cd python
.venv\Scripts\python -m unittest discover -s testes -v
```

No macOS/Linux: `cd python && ./.venv/bin/python -m unittest discover -s testes -v`.

Os testes usam bancos temporários e cobrem regressões das Sprints 1 e 2, as quatro funcionalidades da Sprint 3, permissões, CSRF e disputas entre operações simultâneas. O resultado da verificação da entrega está em `docs/resultado_testes.txt`.

## Demonstração e reinicialização

A primeira sessão de demonstração começa cerca de 15 minutos após a criação dos dados, permitindo comprar e validar imediatamente. As demais sessões são distribuídas nos três dias seguintes.

Para criar novas datas, feche o servidor e execute `resetar-dados.bat` (ou `sh resetar-dados.sh`). O script pede confirmação e salva o banco anterior em `python/instance/backups/` antes de recriar os dados.

## Organização

- `python/app.py`: rotas e controle de acesso.
- `python/servicos.py`: regras e coordenação das transações.
- `python/repositorio.py`: todo SQL e migração aditiva.
- `python/modelos.py`: classes do domínio.
- `python/templates/`: interface simples em HTML e CSS.
- `python/docs/diagramas/`: diagramas finais e fontes PlantUML.
- `python/docs/telas/`: capturas da aplicação.
- `docs/entrega_sprint3/`: artigo e materiais finais.

A implementação Laravel anterior em `app/`, `resources/` e demais pastas foi preservada como histórico. Ela não é a versão executada pelos atalhos desta entrega; suas instruções originais estão em `README_LARAVEL.md`.

## Limites do protótipo

Pagamento e estorno são simulações; não há cobrança real. O ingresso utiliza código digitado, sem câmera/QR. A aplicação demonstra um complexo de cinema local, sem aplicativo nativo, totem ou administração de múltiplas unidades. A programação é feita sessão a sessão. A dimensão da sala é fixa após o cadastro; para outra dimensão, crie uma nova sala. A consulta de auditoria mostra os 200 eventos mais recentes, com o histórico completo no banco. O servidor local não é uma configuração de produção.
