# Diagramas da Sprint 3

Os arquivos `.puml` são as fontes editáveis. As imagens PNG foram geradas com PlantUML 1.2026.10 e correspondem às classes e aos fluxos da versão Python.

- `00a` e `00b`: casos de uso por recorte. `00_casos_de_uso.puml` reúne os dois desenhos.
- `01a` e `01c`: classes do domínio de programação e de vendas.
- `01b` e `01d`: serviços da aplicação. `01_classes` mantém a visão completa do domínio.
- `02`, `03`, `04`, `06`, `08`, `09`, `10` e `11`: sequências.
- `05a`, `05b`, `12` e `13`: atividades. `05_atividades_comprar_ingresso` mantém a visão completa da compra.

Para gerar as imagens com Java e o JAR oficial do PlantUML disponível localmente:

```text
java -Djava.awt.headless=true -jar caminho/plantuml.jar -charset UTF-8 -tpng *.puml
```

O renderizador não é necessário para executar o CineFlow. A geração das imagens depende apenas da documentação; a aplicação continua usando Flask e SQLite.
