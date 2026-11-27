"""Persistência SQLite. Todo SQL da aplicação fica neste módulo."""
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, date, timedelta
from pathlib import Path

from modelos import (Usuario, Filme, Sala, Assento, Sessao, SessaoAssento,
                     Compra, Ingresso, Pagamento, Promocao, Auditoria)

ARQUIVO_BANCO = Path(__file__).parent / 'cineflow.db'
FORMATO = '%Y-%m-%d %H:%M:%S'

ESQUEMA = """
CREATE TABLE IF NOT EXISTS usuarios (
 id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT NOT NULL,
 email TEXT NOT NULL UNIQUE COLLATE NOCASE, senha_hash TEXT NOT NULL,
 perfil TEXT NOT NULL, ativo INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS filmes (
 id INTEGER PRIMARY KEY AUTOINCREMENT, titulo TEXT NOT NULL, genero TEXT NOT NULL,
 duracao_min INTEGER NOT NULL, classificacao TEXT NOT NULL,
 licenca_inicio TEXT NOT NULL, licenca_fim TEXT NOT NULL, ativo INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS salas (
 id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT NOT NULL UNIQUE,
 fileiras INTEGER NOT NULL, assentos_por_fileira INTEGER NOT NULL,
 ativa INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS assentos (
 id INTEGER PRIMARY KEY AUTOINCREMENT, sala_id INTEGER NOT NULL REFERENCES salas(id),
 fileira TEXT NOT NULL, numero INTEGER NOT NULL, UNIQUE(sala_id,fileira,numero));
CREATE TABLE IF NOT EXISTS sessoes (
 id INTEGER PRIMARY KEY AUTOINCREMENT, filme_id INTEGER NOT NULL REFERENCES filmes(id),
 sala_id INTEGER NOT NULL REFERENCES salas(id), inicio TEXT NOT NULL, fim TEXT NOT NULL,
 formato TEXT NOT NULL, preco_inteira REAL NOT NULL, status TEXT NOT NULL DEFAULT 'programada');
CREATE TABLE IF NOT EXISTS sessao_assentos (
 id INTEGER PRIMARY KEY AUTOINCREMENT, sessao_id INTEGER NOT NULL REFERENCES sessoes(id),
 assento_id INTEGER NOT NULL REFERENCES assentos(id), status TEXT NOT NULL DEFAULT 'livre',
 bloqueado_ate TEXT, UNIQUE(sessao_id,assento_id));
CREATE TABLE IF NOT EXISTS compras (
 id INTEGER PRIMARY KEY AUTOINCREMENT, sessao_id INTEGER NOT NULL REFERENCES sessoes(id),
 cliente_nome TEXT NOT NULL, total REAL NOT NULL DEFAULT 0,
 status TEXT NOT NULL DEFAULT 'aberta', criada_em TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS ingressos (
 id INTEGER PRIMARY KEY AUTOINCREMENT, compra_id INTEGER NOT NULL REFERENCES compras(id),
 sessao_assento_id INTEGER NOT NULL REFERENCES sessao_assentos(id),
 tipo TEXT NOT NULL, valor REAL NOT NULL, codigo TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS pagamentos (
 id INTEGER PRIMARY KEY AUTOINCREMENT, compra_id INTEGER NOT NULL REFERENCES compras(id),
 valor REAL NOT NULL, status TEXT NOT NULL, transacao_id TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS promocoes (
 id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT NOT NULL,
 percentual REAL NOT NULL CHECK(percentual > 0 AND percentual < 100),
 inicio TEXT NOT NULL, fim TEXT NOT NULL,
 dia_semana INTEGER, ativa INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS auditoria (
 id INTEGER PRIMARY KEY AUTOINCREMENT, usuario_id INTEGER REFERENCES usuarios(id),
 acao TEXT NOT NULL, entidade TEXT NOT NULL, entidade_id INTEGER,
 detalhes TEXT NOT NULL, criada_em TEXT NOT NULL, origem TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS tentativas_login (
 id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT NOT NULL,
 origem TEXT NOT NULL, instante TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_sessoes_sala_inicio ON sessoes(sala_id,inicio);
CREATE INDEX IF NOT EXISTS idx_ingressos_compra ON ingressos(compra_id);
CREATE INDEX IF NOT EXISTS idx_compras_sessao ON compras(sessao_id);
CREATE INDEX IF NOT EXISTS idx_login_chave ON tentativas_login(email,origem,instante);
"""


def _dt(texto):
    return datetime.fromisoformat(texto) if texto else None


def _texto(instante):
    return instante.strftime(FORMATO) if instante else None


class _Conexao(sqlite3.Connection):
    def __exit__(self, *erro):
        try:
            super().__exit__(*erro)
        finally:
            self.close()


class Repositorio:
    def __init__(self, arquivo=ARQUIVO_BANCO):
        self.arquivo = str(arquivo)

    def conectar(self):
        con = sqlite3.connect(self.arquivo, factory=_Conexao, timeout=15)
        con.row_factory = sqlite3.Row
        con.execute('PRAGMA foreign_keys = ON')
        return con

    @contextmanager
    def transacao(self):
        """BEGIN IMMEDIATE serializa os escritores do banco, não linhas isoladas."""
        con = self.conectar()
        try:
            con.execute('BEGIN IMMEDIATE')
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()

    @contextmanager
    def _usar(self, con=None):
        if con is not None:
            yield con
        else:
            with self.conectar() as nova:
                yield nova

    def criar_tabelas(self):
        """Migração aditiva e repetível: conserva os dados da Sprint 2."""
        with self.conectar() as con:
            con.executescript(ESQUEMA)
        colunas = {
            'salas': {'situacao': "TEXT NOT NULL DEFAULT 'ativa'",
                      'suporta_3d': 'INTEGER NOT NULL DEFAULT 0', 'manutencao_ate': 'TEXT'},
            'assentos': {'tipo': "TEXT NOT NULL DEFAULT 'padrao'"},
            'sessoes': {'preco_base': 'REAL NOT NULL DEFAULT 0',
                        'desconto_percentual': 'REAL NOT NULL DEFAULT 0',
                        'promocao_nome': "TEXT NOT NULL DEFAULT ''",
                        'idioma': "TEXT NOT NULL DEFAULT 'dublado'"},
            'sessao_assentos': {'tipo': "TEXT NOT NULL DEFAULT 'padrao'",
                               'reserva_compra_id': 'INTEGER REFERENCES compras(id)'},
            'compras': {'token_acesso': "TEXT NOT NULL DEFAULT ''",
                        'cancelada_em': 'TEXT', 'motivo_cancelamento': "TEXT NOT NULL DEFAULT ''"},
            'ingressos': {'utilizado_em': 'TEXT', 'operador_id': 'INTEGER REFERENCES usuarios(id)'},
            'pagamentos': {'criada_em': 'TEXT', 'estorno_de': 'INTEGER REFERENCES pagamentos(id)'}
        }
        with self.transacao() as con:
            for tabela, campos in colunas.items():
                existentes = {r['name'] for r in con.execute(f'PRAGMA table_info({tabela})')}
                for nome, definicao in campos.items():
                    if nome not in existentes:
                        con.execute(f'ALTER TABLE {tabela} ADD COLUMN {nome} {definicao}')
            con.execute("UPDATE salas SET situacao='inativa' WHERE ativa=0 AND situacao='ativa'")
            con.execute('UPDATE sessoes SET preco_base=preco_inteira WHERE preco_base=0')
            for r in con.execute("SELECT id FROM compras WHERE token_acesso='' ").fetchall():
                con.execute('UPDATE compras SET token_acesso=? WHERE id=?',
                            (secrets.token_urlsafe(24), r['id']))
            con.execute("""UPDATE sessao_assentos SET reserva_compra_id=(
                SELECT MAX(c.id) FROM compras c JOIN ingressos i ON i.compra_id=c.id
                WHERE i.sessao_assento_id=sessao_assentos.id AND c.status='aberta')
                WHERE status='bloqueado' AND reserva_compra_id IS NULL""")
            con.execute('CREATE UNIQUE INDEX IF NOT EXISTS idx_token_compra ON compras(token_acesso)')
            con.execute('CREATE UNIQUE INDEX IF NOT EXISTS idx_estorno_unico ON pagamentos(estorno_de) '
                        'WHERE estorno_de IS NOT NULL')

    # Usuários e autenticação
    @staticmethod
    def _usuario(r):
        return Usuario(r['id'], r['nome'], r['email'], r['senha_hash'], r['perfil'],
                       bool(r['ativo'])) if r else None

    def buscar_usuario(self, email, con=None):
        with self._usar(con) as db:
            return self._usuario(db.execute('SELECT * FROM usuarios WHERE lower(email)=?',
                                            (email.strip().lower(),)).fetchone())

    def buscar_usuario_id(self, usuario_id, con=None):
        with self._usar(con) as db:
            return self._usuario(db.execute('SELECT * FROM usuarios WHERE id=?',
                                            (usuario_id,)).fetchone())

    def listar_usuarios(self, con=None):
        with self._usar(con) as db:
            return [self._usuario(r) for r in db.execute('SELECT * FROM usuarios ORDER BY nome')]

    def salvar_usuario(self, u, con=None):
        with self._usar(con) as db:
            if u.id:
                db.execute('UPDATE usuarios SET nome=?,email=?,senha_hash=?,perfil=?,ativo=? WHERE id=?',
                           (u.nome,u.email.lower(),u.senha_hash,u.perfil,int(u.ativo),u.id))
                return u.id
            return db.execute('INSERT INTO usuarios(nome,email,senha_hash,perfil,ativo) VALUES(?,?,?,?,?)',
                              (u.nome,u.email.lower(),u.senha_hash,u.perfil,int(u.ativo))).lastrowid

    def falhas_login(self, email, origem, agora, con):
        corte = _texto(agora - timedelta(minutes=1))
        con.execute('DELETE FROM tentativas_login WHERE instante<=?', (corte,))
        return [_dt(r['instante']) for r in con.execute(
            'SELECT instante FROM tentativas_login WHERE email=? AND origem=? ORDER BY instante',
            (email, origem))]

    def registrar_falha_login(self, email, origem, agora, con):
        con.execute('INSERT INTO tentativas_login(email,origem,instante) VALUES(?,?,?)',
                    (email,origem,_texto(agora)))

    def limpar_falhas_login(self, email, origem, con):
        con.execute('DELETE FROM tentativas_login WHERE email=? AND origem=?', (email,origem))

    # Filmes
    @staticmethod
    def _filme(r):
        return Filme(r['id'],r['titulo'],r['genero'],r['duracao_min'],r['classificacao'],
                     date.fromisoformat(r['licenca_inicio']),date.fromisoformat(r['licenca_fim']),
                     bool(r['ativo'])) if r else None

    def listar_filmes(self, so_ativos=False, busca='', con=None):
        with self._usar(con) as db:
            return [self._filme(r) for r in db.execute(
                "SELECT * FROM filmes WHERE (?=0 OR ativo=1) AND (titulo LIKE ? OR genero LIKE ?) ORDER BY titulo",
                (int(so_ativos),f'%{busca}%',f'%{busca}%'))]

    def buscar_filme(self, filme_id, con=None):
        with self._usar(con) as db:
            return self._filme(db.execute('SELECT * FROM filmes WHERE id=?',(filme_id,)).fetchone())

    def salvar_filme(self, f, con=None):
        valores = (f.titulo,f.genero,f.duracao_min,f.classificacao,
                   f.licenca_inicio.isoformat(),f.licenca_fim.isoformat(),int(f.ativo))
        with self._usar(con) as db:
            if f.id:
                db.execute('UPDATE filmes SET titulo=?,genero=?,duracao_min=?,classificacao=?, '
                           'licenca_inicio=?,licenca_fim=?,ativo=? WHERE id=?', (*valores,f.id))
                return f.id
            return db.execute('INSERT INTO filmes(titulo,genero,duracao_min,classificacao,licenca_inicio,'
                              'licenca_fim,ativo) VALUES(?,?,?,?,?,?,?)',valores).lastrowid

    def excluir_filme(self, filme_id, con=None):
        with self._usar(con) as db:
            tem = db.execute('SELECT 1 FROM sessoes WHERE filme_id=?',(filme_id,)).fetchone()
            db.execute('UPDATE filmes SET ativo=0 WHERE id=?' if tem else 'DELETE FROM filmes WHERE id=?',
                       (filme_id,))
            return not tem

    # Salas e planta
    @staticmethod
    def _sala(r):
        return Sala(r['id'],r['nome'],r['fileiras'],r['assentos_por_fileira'],bool(r['ativa']),
                    r['situacao'],bool(r['suporta_3d']),_dt(r['manutencao_ate']),r['capacidade_real']) if r else None

    def listar_salas(self, so_ativas=False):
        with self.conectar() as db:
            return [self._sala(r) for r in db.execute(
                "SELECT s.*,(SELECT count(*) FROM assentos a WHERE a.sala_id=s.id AND a.tipo!='corredor') "
                "AS capacidade_real FROM salas s WHERE (?=0 OR ativa=1) ORDER BY nome",(int(so_ativas),))]

    def buscar_sala(self, sala_id, con=None):
        with self._usar(con) as db:
            return self._sala(db.execute(
                "SELECT s.*,(SELECT count(*) FROM assentos a WHERE a.sala_id=s.id AND a.tipo!='corredor') "
                'AS capacidade_real FROM salas s WHERE s.id=?',(sala_id,)).fetchone())

    def salvar_sala(self, s, con=None):
        with self._usar(con) as db:
            valores=(s.nome,s.fileiras,s.assentos_por_fileira,int(s.ativa),s.situacao,
                     int(s.suporta_3d),_texto(s.manutencao_ate))
            if s.id:
                db.execute('UPDATE salas SET nome=?,fileiras=?,assentos_por_fileira=?,ativa=?,situacao=?,'
                           'suporta_3d=?,manutencao_ate=? WHERE id=?',(*valores,s.id))
                return s.id
            sala_id=db.execute('INSERT INTO salas(nome,fileiras,assentos_por_fileira,ativa,situacao,'
                               'suporta_3d,manutencao_ate) VALUES(?,?,?,?,?,?,?)',valores).lastrowid
            db.executemany('INSERT INTO assentos(sala_id,fileira,numero) VALUES(?,?,?)',
                           [(sala_id,chr(65+i),n) for i in range(s.fileiras)
                            for n in range(1,s.assentos_por_fileira+1)])
            return sala_id

    def listar_assentos(self, sala_id, con=None):
        with self._usar(con) as db:
            return [Assento(r['id'],r['sala_id'],r['fileira'],r['numero'],r['tipo']) for r in db.execute(
                'SELECT * FROM assentos WHERE sala_id=? ORDER BY fileira,numero',(sala_id,))]

    def tem_sessoes_futuras(self, sala_id, agora, con):
        return bool(con.execute("SELECT 1 FROM sessoes WHERE sala_id=? AND status='programada' AND fim>?",
                                (sala_id,_texto(agora))).fetchone())

    def salvar_planta(self, tipos, con):
        con.executemany('UPDATE assentos SET tipo=? WHERE id=?',[(tipo,i) for i,tipo in tipos.items()])

    # Sessões
    @staticmethod
    def _sessao(r):
        return Sessao(r['id'],r['filme_id'],r['sala_id'],_dt(r['inicio']),_dt(r['fim']),r['formato'],
                      r['preco_inteira'],r['status'],r['filme_titulo'],r['sala_nome'],r['preco_base'],
                      r['desconto_percentual'],r['promocao_nome'],r['idioma']) if r else None

    _SESSAO_SQL = ('SELECT s.*,f.titulo AS filme_titulo,sa.nome AS sala_nome FROM sessoes s '
                   'JOIN filmes f ON f.id=s.filme_id JOIN salas sa ON sa.id=s.sala_id ')

    def listar_sessoes(self, dia=None, so_programadas=True, filme_id=None, sala_id=None):
        sql=self._SESSAO_SQL+'WHERE 1=1'
        par=[]
        if so_programadas:
            sql+=" AND s.status='programada'"
        if dia:
            sql+=' AND date(s.inicio)=?'; par.append(dia.isoformat())
        if filme_id:
            sql+=' AND s.filme_id=?'; par.append(filme_id)
        if sala_id:
            sql+=' AND s.sala_id=?'; par.append(sala_id)
        with self.conectar() as db:
            return [self._sessao(r) for r in db.execute(sql+' ORDER BY s.inicio',par)]

    def buscar_sessao(self, sessao_id, con=None):
        with self._usar(con) as db:
            return self._sessao(db.execute(self._SESSAO_SQL+'WHERE s.id=?',(sessao_id,)).fetchone())

    def sessoes_da_sala(self, sala_id, con=None):
        with self._usar(con) as db:
            return [(_dt(r['inicio']),_dt(r['fim'])) for r in db.execute(
                "SELECT inicio,fim FROM sessoes WHERE sala_id=? AND status='programada'",(sala_id,))]

    def salvar_sessao(self, s, con=None):
        with self._usar(con) as db:
            sessao_id=db.execute('INSERT INTO sessoes(filme_id,sala_id,inicio,fim,formato,preco_inteira,'
                                'status,preco_base,desconto_percentual,promocao_nome,idioma) '
                                'VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                                (s.filme_id,s.sala_id,_texto(s.inicio),_texto(s.fim),s.formato,
                                 s.preco_inteira,s.status,s.preco_base or s.preco_inteira,
                                 s.desconto_percentual,s.promocao_nome,s.idioma)).lastrowid
            db.execute('INSERT INTO sessao_assentos(sessao_id,assento_id,tipo) '
                       'SELECT ?,id,tipo FROM assentos WHERE sala_id=?',(sessao_id,s.sala_id))
            return sessao_id

    def cancelar_sessao(self, sessao_id, con):
        con.execute("UPDATE sessoes SET status='cancelada' WHERE id=?",(sessao_id,))

    def compras_da_sessao(self, sessao_id, con):
        return [self._compra(r) for r in con.execute('SELECT * FROM compras WHERE sessao_id=?',(sessao_id,))]

    # Mapa e compras
    @staticmethod
    def _lugar(r):
        return SessaoAssento(r['id'],r['sessao_id'],r['assento_id'],r['status'],_dt(r['bloqueado_ate']),
                             f"{r['fileira']}{r['numero']}",r['tipo'],r['reserva_compra_id'])

    _LUGAR_SQL=('SELECT sa.*,a.fileira,a.numero FROM sessao_assentos sa '
                'JOIN assentos a ON a.id=sa.assento_id ')

    def mapa_da_sessao(self, sessao_id, con=None):
        with self._usar(con) as db:
            return [self._lugar(r) for r in db.execute(self._LUGAR_SQL+
                    'WHERE sa.sessao_id=? ORDER BY a.fileira,a.numero',(sessao_id,))]

    def buscar_lugares(self, ids, con=None):
        if not ids:
            return []
        with self._usar(con) as db:
            return [self._lugar(r) for r in db.execute(self._LUGAR_SQL+
                    f"WHERE sa.id IN ({','.join('?' for _ in ids)})",list(ids))]

    @staticmethod
    def _compra(r):
        return Compra(r['id'],r['sessao_id'],r['cliente_nome'],r['total'],r['status'],_dt(r['criada_em']),
                      r['token_acesso'],_dt(r['cancelada_em']),r['motivo_cancelamento']) if r else None

    def buscar_compra(self, compra_id, con=None):
        with self._usar(con) as db:
            return self._compra(db.execute('SELECT * FROM compras WHERE id=?',(compra_id,)).fetchone())

    def criar_compra(self, c, con):
        return con.execute('INSERT INTO compras(sessao_id,cliente_nome,total,status,criada_em,token_acesso) '
                           'VALUES(?,?,?,?,?,?)',(c.sessao_id,c.cliente_nome,c.total,c.status,
                                                 _texto(c.criada_em),c.token_acesso)).lastrowid

    def reservar_lugares(self, ids, compra_id, limite, con):
        con.executemany("UPDATE sessao_assentos SET status='bloqueado',bloqueado_ate=?,reserva_compra_id=? WHERE id=?",
                        [(_texto(limite),compra_id,i) for i in ids])

    def criar_ingresso(self, i, con):
        return con.execute('INSERT INTO ingressos(compra_id,sessao_assento_id,tipo,valor,codigo) VALUES(?,?,?,?,?)',
                           (i.compra_id,i.sessao_assento_id,i.tipo,i.valor,i.codigo)).lastrowid

    @staticmethod
    def _ingresso(r):
        return Ingresso(r['id'],r['compra_id'],r['sessao_assento_id'],r['tipo'],r['valor'],r['codigo'],
                        _dt(r['utilizado_em']),r['operador_id']) if r else None

    def ingressos_da_compra(self, compra_id, con=None):
        with self._usar(con) as db:
            return [(self._ingresso(r),f"{r['fileira']}{r['numero']}") for r in db.execute(
                'SELECT i.*,a.fileira,a.numero FROM ingressos i '
                'JOIN sessao_assentos sa ON sa.id=i.sessao_assento_id '
                'JOIN assentos a ON a.id=sa.assento_id WHERE i.compra_id=? ORDER BY a.fileira,a.numero',
                (compra_id,))]

    def alterar_ingresso(self, ingresso_id, tipo, valor, con):
        con.execute('UPDATE ingressos SET tipo=?,valor=? WHERE id=?',(tipo,valor,ingresso_id))

    def alterar_total(self, compra_id, total, con):
        con.execute('UPDATE compras SET total=? WHERE id=?',(total,compra_id))

    def confirmar_compra(self, compra_id, con):
        con.execute("UPDATE sessao_assentos SET status='ocupado',bloqueado_ate=NULL,reserva_compra_id=NULL "
                    'WHERE reserva_compra_id=?',(compra_id,))
        con.execute("UPDATE compras SET status='paga' WHERE id=?",(compra_id,))

    def encerrar_compra(self, compra_id, motivo, agora, con):
        c=self.buscar_compra(compra_id,con)
        if c.status == 'paga':
            con.execute("UPDATE sessao_assentos SET status='livre',bloqueado_ate=NULL,reserva_compra_id=NULL "
                        'WHERE id IN (SELECT sessao_assento_id FROM ingressos WHERE compra_id=?)',(compra_id,))
        else:
            con.execute("UPDATE sessao_assentos SET status='livre',bloqueado_ate=NULL,reserva_compra_id=NULL "
                        'WHERE reserva_compra_id=?',(compra_id,))
        con.execute("UPDATE compras SET status='cancelada',cancelada_em=?,motivo_cancelamento=? WHERE id=?",
                    (_texto(agora),motivo,compra_id))

    def compras_expiradas(self, agora, con):
        return [self._compra(r) for r in con.execute(
            "SELECT DISTINCT c.* FROM compras c LEFT JOIN sessao_assentos sa ON sa.reserva_compra_id=c.id "
            "WHERE c.status='aberta' AND (c.criada_em<=? OR sa.bloqueado_ate<=?)",
            (_texto(agora-timedelta(minutes=10)),_texto(agora)))]

    # Pagamentos e estornos (registros separados)
    def salvar_pagamento(self, p, con):
        return con.execute('INSERT INTO pagamentos(compra_id,valor,status,transacao_id,criada_em,estorno_de) '
                           'VALUES(?,?,?,?,?,?)',(p.compra_id,p.valor,p.status,p.transacao_id,
                                                 _texto(p.criada_em or datetime.now()),p.estorno_de)).lastrowid

    def pagamentos_da_compra(self, compra_id, con=None):
        with self._usar(con) as db:
            return [Pagamento(r['id'],r['compra_id'],r['valor'],r['status'],r['transacao_id'],
                              _dt(r['criada_em']),r['estorno_de']) for r in db.execute(
                'SELECT * FROM pagamentos WHERE compra_id=? ORDER BY id',(compra_id,))]

    # Portaria
    def buscar_ingresso_codigo(self, codigo, con=None):
        with self._usar(con) as db:
            return self._ingresso(db.execute('SELECT * FROM ingressos WHERE codigo=?',(codigo,)).fetchone())

    def marcar_utilizado(self, ingresso_id, operador_id, agora, con):
        return con.execute('UPDATE ingressos SET utilizado_em=?,operador_id=? '
                           'WHERE id=? AND utilizado_em IS NULL',(_texto(agora),operador_id,ingresso_id)).rowcount

    # Promoções
    @staticmethod
    def _promocao(r):
        return Promocao(r['id'],r['nome'],r['percentual'],date.fromisoformat(r['inicio']),
                        date.fromisoformat(r['fim']),r['dia_semana'],bool(r['ativa'])) if r else None

    def listar_promocoes(self, con=None):
        with self._usar(con) as db:
            return [self._promocao(r) for r in db.execute('SELECT * FROM promocoes ORDER BY inicio,nome')]

    def buscar_promocao(self, promocao_id, con=None):
        with self._usar(con) as db:
            return self._promocao(db.execute('SELECT * FROM promocoes WHERE id=?',(promocao_id,)).fetchone())

    def salvar_promocao(self, p, con):
        return con.execute('INSERT INTO promocoes(nome,percentual,inicio,fim,dia_semana,ativa) VALUES(?,?,?,?,?,?)',
                           (p.nome,p.percentual,p.inicio.isoformat(),p.fim.isoformat(),p.dia_semana,int(p.ativa))).lastrowid

    def desativar_promocao(self, promocao_id, con):
        con.execute('UPDATE promocoes SET ativa=0 WHERE id=?',(promocao_id,))

    # Auditoria e relatórios
    def auditar(self, acao, entidade, entidade_id=None, detalhes='', usuario_id=None, origem='', con=None):
        with self._usar(con) as db:
            db.execute('INSERT INTO auditoria(usuario_id,acao,entidade,entidade_id,detalhes,criada_em,origem) '
                       'VALUES(?,?,?,?,?,?,?)',(usuario_id,acao,entidade,entidade_id,detalhes,
                                                _texto(datetime.now()),origem))

    def listar_auditoria(self, limite=200):
        with self.conectar() as db:
            return [Auditoria(r['id'],r['usuario_id'],r['acao'],r['entidade'],r['entidade_id'],r['detalhes'],
                               _dt(r['criada_em']),r['origem'],r['usuario_nome'] or 'Cliente / sistema') for r in db.execute(
                'SELECT a.*,u.nome AS usuario_nome FROM auditoria a LEFT JOIN usuarios u ON u.id=a.usuario_id '
                'ORDER BY a.id DESC LIMIT ?',(limite,))]

    def relatorio_ocupacao(self, inicio, fim, sala_id=None, sessao_id=None):
        """Uma linha por sessão. Subconsultas evitam multiplicar valores nos joins."""
        sql="""SELECT s.id,s.inicio,s.status,f.titulo AS filme,sa.nome AS sala,
            (SELECT count(*) FROM sessao_assentos m WHERE m.sessao_id=s.id AND m.tipo!='corredor') AS capacidade,
            (SELECT count(*) FROM ingressos i JOIN compras c ON c.id=i.compra_id
             WHERE c.sessao_id=s.id AND c.status='paga') AS vendidos,
            (SELECT count(*) FROM ingressos i JOIN compras c ON c.id=i.compra_id
             WHERE c.sessao_id=s.id AND c.status='paga' AND i.utilizado_em IS NOT NULL) AS entradas,
            (SELECT coalesce(sum(i.valor),0) FROM ingressos i JOIN compras c ON c.id=i.compra_id
             WHERE c.sessao_id=s.id AND c.status='paga') AS receita
            FROM sessoes s JOIN filmes f ON f.id=s.filme_id JOIN salas sa ON sa.id=s.sala_id
            WHERE date(s.inicio)>=? AND date(s.inicio)<=?"""
        par=[inicio.isoformat(),fim.isoformat()]
        if sala_id:
            sql+=' AND s.sala_id=?'; par.append(sala_id)
        if sessao_id:
            sql+=' AND s.id=?'; par.append(sessao_id)
        with self.conectar() as db:
            linhas=[dict(r) for r in db.execute(sql+' ORDER BY s.inicio,s.id',par)]
        for r in linhas:
            r['inicio']=_dt(r['inicio'])
            r['ocupacao']=round(100*r['vendidos']/r['capacidade'],2) if r['capacidade'] else 0
        return linhas
