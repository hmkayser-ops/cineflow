"""Dados de demonstração. O reset explícito salva uma cópia do banco anterior."""
import argparse
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path

from modelos import Filme, Sala, Promocao
from repositorio import Repositorio, ARQUIVO_BANCO
from servicos import ServicoCadastro, ServicoSessao, ServicoPromocao


def popular(arquivo=ARQUIVO_BANCO):
    repo=Repositorio(arquivo)
    repo.criar_tabelas()
    if repo.listar_usuarios() or repo.listar_filmes() or repo.listar_salas():
        print('Banco existente preservado; migração da Sprint 3 aplicada.')
        return
    cadastro=ServicoCadastro(repo)
    for nome,email,perfil in [
        ('Gerente do Cinema','gerente@cineflow.test','gerente'),
        ('Atendente de Bilheteria','atendente@cineflow.test','atendente'),
        ('Operador de Portaria','portaria@cineflow.test','portaria')]:
        cadastro.cadastrar_usuario(nome,email,'cineflow123',perfil)
    hoje=date.today()
    filmes=[('O Último Trem','Ação',118,'14'),('Caminhos de Areia','Drama',97,'12'),
            ('A Casa no Morro','Terror',105,'16'),('Patas Valentes','Animação',88,'L')]
    ids_filmes=[cadastro.salvar_filme(Filme(0,t,g,d,c,hoje-timedelta(days=10),
                                           hoje+timedelta(days=90),True)) for t,g,d,c in filmes]
    ids_salas=[]
    for nome,fileiras,por_fileira,tresd in [('Sala 1',5,8,False),('Sala 2',4,6,False),('Sala 3',6,10,True)]:
        sala_id=cadastro.salvar_sala(Sala(0,nome,fileiras,por_fileira,True,suporta_3d=tresd))
        assentos=repo.listar_assentos(sala_id)
        tipos={a.id:('acessivel' if a.fileira=='A' and a.numero==1 else 'padrao') for a in assentos}
        cadastro.definir_planta(sala_id,tipos)
        ids_salas.append(sala_id)
    promo=ServicoPromocao(repo).cadastrar(Promocao(0,'Semana do cinema',20,hoje,hoje+timedelta(days=30)))
    # A primeira sessão abre a entrada imediatamente e começa em cerca de 15 minutos.
    base=datetime.now().replace(second=0,microsecond=0)+timedelta(minutes=15)
    servico=ServicoSessao(repo)
    for dia in range(3):
        for fi,si,minutos,formato,preco in [(0,0,0,'2D',30),(1,1,30,'2D',24),
                                          (2,2,60,'3D',38),(3,0,210,'2D',28)]:
            servico.programar(repo.buscar_filme(ids_filmes[fi]),repo.buscar_sala(ids_salas[si]),
                              base+timedelta(days=dia,minutes=minutos),formato,preco,
                              promo.id if fi==0 else None)
    print('Banco preparado: 4 filmes, 3 salas, 12 sessões e 1 promoção.')
    print('Usuários: gerente@cineflow.test, atendente@cineflow.test e portaria@cineflow.test.')
    print('Senha de demonstração: cineflow123')


def recriar():
    caminho=ARQUIVO_BANCO.resolve()
    if caminho.parent!=Path(__file__).resolve().parent or caminho.name!='cineflow.db':
        raise RuntimeError('Caminho do banco inesperado.')
    if caminho.exists():
        destino=caminho.parent/'instance'/'backups'
        destino.mkdir(parents=True,exist_ok=True)
        backup=destino/f'cineflow_{datetime.now():%Y%m%d_%H%M%S_%f}.db'
        # A API backup do SQLite produz uma cópia consistente, inclusive com WAL.
        import sqlite3
        with closing(sqlite3.connect(caminho)) as origem, closing(sqlite3.connect(backup)) as copia:
            origem.backup(copia)
        caminho.unlink()
        print(f'Banco anterior salvo em {backup}')
    popular()


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--resetar',action='store_true',help='recria o banco e salva backup do anterior')
    args=parser.parse_args()
    recriar() if args.resetar else popular()
