# Documentação final da Sprint 3

`CineFlow_Sprint3_final.pdf` consolida requisitos, casos de uso, UML, implementação, validação, capturas e um roteiro de vídeo.

`gerar_artigo.py` é o fonte editável do artigo. Para gerar novamente, instale ReportLab e Pillow em um ambiente Python e execute, a partir da raiz do projeto:

```text
python docs/entrega_sprint3/gerar_artigo.py
```

O gerador utiliza as imagens em `python/docs/diagramas` e `python/docs/telas`, e a contagem de testes em `python/docs/contagem_testes.json`. `texto_artigo.txt` guarda o texto sem diagramação, e `indice_figuras_tabelas.json` relaciona as legendas.

O resultado completo dos testes está em `python/docs/resultado_testes.txt`. O roteiro separado fica em `docs/roteiro_video.txt`. A gravação do vídeo e a postagem no LEX devem ser feitas pelo grupo.
