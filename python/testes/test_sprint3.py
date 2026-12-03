"""Testes de integração das regras da Sprint 3 e regressões de concorrência."""
import csv
import io
import re
import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path

from test_cineflow import BaseComBanco
from modelos import Filme, Sala, Usuario, Promocao
from servicos import (ErroDeRegra, LoginBloqueado, ServicoCadastro, ServicoPromocao,
                      ServicoPortaria, ServicoRelatorio, ServicoAutenticacao)
from werkzeug.security import generate_password_hash
from app import criar_app
from repositorio import Repositorio, ESQUEMA

HASH_TESTE=generate_password_hash('senha123',method='pbkdf2:sha256:1000')


class BaseSprint3(BaseComBanco):
    def setUp(self):
        super().setUp()
        self.cadastro=ServicoCadastro(self.repo)
        self.promocao=ServicoPromocao(self.repo)
        self.portaria=ServicoPortaria(self.repo)
        self.relatorio=ServicoRelatorio(self.repo)
        self.autenticacao=ServicoAutenticacao(self.repo)
        self.gerente=self.repo.salvar_usuario(Usuario(0,'Gerente','gerente@teste',HASH_TESTE,'gerente',True))
        self.operador=self.repo.salvar_usuario(Usuario(0,'Portaria','portaria@teste',HASH_TESTE,'portaria',True))
        self.atendente=self.repo.salvar_usuario(Usuario(0,'Atendente','atendente@teste',HASH_TESTE,'atendente',True))
        self.sessao=self.programar(datetime.now()+timedelta(minutes=20))

    def comprar(self, quantidade=1, pagar=True, inicio=0, sessao=None):
        s=sessao or self.sessao
        mapa=self.repo.mapa_da_sessao(s.id)
        c=self.compra_servico.abrir(s,[l.id for l in mapa[inicio:inicio+quantidade]],'Cliente')
        if pagar: self.compra_servico.pagar(c)
        return c

    def codigo(self,c):
        return self.compra_servico.ingressos_da_compra(c.id)[0][0].codigo

    @staticmethod
    def disputar(a,b):
        barreira=threading.Barrier(2)
        def tentar(f):
            barreira.wait()
            try:
                return 'ok',f()
            except ErroDeRegra as e:
                return 'erro',str(e)
        with ThreadPoolExecutor(max_workers=2) as pool:
            futuros=[pool.submit(tentar,f) for f in (a,b)]
            return [f.result() for f in futuros]


class TestCancelamento(BaseSprint3):
    def test_cancelar_paga_estorna_libera_e_preserva_aprovacao(self):
        c=self.comprar(2)
        self.assertTrue(self.compra_servico.cancelar(c.id,'Desistência',self.atendente))
        self.assertEqual(self.repo.buscar_compra(c.id).status,'cancelada')
        pagamentos=self.repo.pagamentos_da_compra(c.id)
        self.assertEqual([p.status for p in pagamentos],['aprovado','estornado'])
        self.assertEqual(pagamentos[1].estorno_de,pagamentos[0].id)
        self.assertEqual(pagamentos[1].valor,60)
        self.assertTrue(all(l.status=='livre' for l in self.repo.mapa_da_sessao(self.sessao.id)))

    def test_cancelar_aberta_nao_cria_estorno(self):
        c=self.comprar(pagar=False)
        self.compra_servico.cancelar(c.id,'Desistência')
        self.assertEqual(self.repo.pagamentos_da_compra(c.id),[])

    def test_cancelamento_repetido_nao_estorna_duas_vezes(self):
        c=self.comprar()
        self.compra_servico.cancelar(c.id,'Primeiro')
        self.assertFalse(self.compra_servico.cancelar(c.id,'Repetido'))
        self.assertEqual(len(self.repo.pagamentos_da_compra(c.id)),2)

    def test_cancelamento_repetido_nao_libera_assento_revendido(self):
        c=self.comprar()
        self.compra_servico.cancelar(c.id,'Primeiro')
        nova=self.comprar()
        self.compra_servico.cancelar(c.id,'Repetido')
        self.assertEqual(self.repo.mapa_da_sessao(self.sessao.id)[0].status,'ocupado')
        self.assertEqual(self.repo.buscar_compra(nova.id).status,'paga')

    def test_nao_cancela_ingresso_utilizado(self):
        c=self.comprar()
        self.portaria.validar(self.codigo(c),self.sessao.id,self.operador)
        with self.assertRaises(ErroDeRegra): self.compra_servico.cancelar(c.id,'Desistência')
        self.assertEqual(len(self.repo.pagamentos_da_compra(c.id)),1)

    def test_nao_cancela_apos_inicio(self):
        c=self.comprar()
        with self.assertRaises(ErroDeRegra):
            self.compra_servico.cancelar(c.id,'Tarde',agora=self.sessao.inicio)

    def test_cancelamento_exige_motivo(self):
        c=self.comprar()
        with self.assertRaises(ErroDeRegra): self.compra_servico.cancelar(c.id,' ')

    def test_cancelamentos_simultaneos_geram_um_estorno(self):
        c=self.comprar()
        self.disputar(lambda:self.compra_servico.cancelar(c.id,'Um'),
                      lambda:self.compra_servico.cancelar(c.id,'Dois'))
        self.assertEqual(sum(p.status=='estornado' for p in self.repo.pagamentos_da_compra(c.id)),1)


class TestPortaria(BaseSprint3):
    def test_ingresso_pago_e_aceito_uma_vez(self):
        c=self.comprar()
        ingresso,s=self.portaria.validar(self.codigo(c).lower(),self.sessao.id,self.operador)
        self.assertIsNotNone(ingresso.utilizado_em)
        self.assertEqual(ingresso.operador_id,self.operador)
        with self.assertRaises(ErroDeRegra): self.portaria.validar(self.codigo(c),s.id,self.operador)
        acoes=[a.acao for a in self.repo.listar_auditoria()]
        self.assertIn('validar',acoes); self.assertIn('validacao_recusada',acoes)

    def test_codigo_inexistente_e_auditado(self):
        with self.assertRaises(ErroDeRegra): self.portaria.validar('NAOEXISTE',self.sessao.id,self.operador)
        self.assertEqual(self.repo.listar_auditoria()[0].acao,'validacao_recusada')

    def test_compra_aberta_nao_entra(self):
        c=self.comprar(pagar=False)
        with self.assertRaises(ErroDeRegra): self.portaria.validar(self.codigo(c),self.sessao.id,self.operador)

    def test_compra_cancelada_nao_entra(self):
        c=self.comprar(); self.compra_servico.cancelar(c.id,'Desistência')
        with self.assertRaises(ErroDeRegra): self.portaria.validar(self.codigo(c),self.sessao.id,self.operador)

    def test_ingresso_de_outra_sessao_nao_entra(self):
        c=self.comprar()
        with self.assertRaises(ErroDeRegra): self.portaria.validar(self.codigo(c),999,self.operador)

    def test_nao_aceita_fora_da_janela_de_entrada(self):
        c=self.comprar()
        for agora in [self.sessao.inicio-timedelta(minutes=31),self.sessao.fim]:
            with self.assertRaises(ErroDeRegra):
                self.portaria.validar(self.codigo(c),self.sessao.id,self.operador,agora=agora)

    def test_atendente_nao_valida_ingresso(self):
        c=self.comprar()
        with self.assertRaises(ErroDeRegra): self.portaria.validar(self.codigo(c),self.sessao.id,self.atendente)

    def test_leituras_simultaneas_autorizam_so_uma_entrada(self):
        c=self.comprar()
        validar=lambda:self.portaria.validar(self.codigo(c),self.sessao.id,self.operador)
        resultados=self.disputar(validar,validar)
        self.assertEqual([r[0] for r in resultados].count('ok'),1)

    def test_cancelamento_e_entrada_simultaneos_nao_deixam_cancelada_utilizada(self):
        c=self.comprar()
        resultados=self.disputar(lambda:self.compra_servico.cancelar(c.id,'Desistência'),
                                lambda:self.portaria.validar(self.codigo(c),self.sessao.id,self.operador))
        self.assertEqual([r[0] for r in resultados].count('ok'),1)
        atual=self.repo.buscar_compra(c.id)
        ing=self.repo.buscar_ingresso_codigo(self.codigo(c))
        self.assertFalse(atual.status=='cancelada' and ing.utilizado_em)


class TestPromocoesRelatorio(BaseSprint3):
    def promo(self,**kw):
        valores=dict(id=0,nome='Promo teste',percentual=20,inicio=date.today(),fim=date.today()+timedelta(days=7))
        valores.update(kw)
        return self.promocao.cadastrar(Promocao(**valores),self.gerente)

    def test_promocao_aplica_na_inteira_e_meia_com_snapshot(self):
        p=self.promo()
        s=self.sessao_servico.programar(self.filme,self.sala,self.amanha,'2D',30,p.id)
        self.assertEqual(s.preco_base,30); self.assertEqual(s.preco_inteira,24); self.assertEqual(s.preco_meia(),12)
        self.promocao.desativar(p.id)
        self.assertEqual(self.repo.buscar_sessao(s.id).preco_inteira,24)
        c=self.comprar(2,sessao=s,pagar=False)
        itens=self.repo.ingressos_da_compra(c.id)
        self.assertEqual(self.compra_servico.definir_meias(c,{itens[0][0].id}),36)

    def test_promocao_fora_da_vigencia_e_recusada(self):
        p=self.promo(fim=date.today())
        with self.assertRaises(ErroDeRegra):
            self.sessao_servico.programar(self.filme,self.sala,self.amanha,'2D',30,p.id)

    def test_promocao_de_outro_dia_e_recusada(self):
        p=self.promo(dia_semana=(self.amanha.weekday()+1)%7)
        with self.assertRaises(ErroDeRegra):
            self.sessao_servico.programar(self.filme,self.sala,self.amanha,'2D',30,p.id)

    def test_desconto_invalido_e_recusado(self):
        for percentual in [0,100,-10,float('nan')]:
            with self.assertRaises(ErroDeRegra): self.promo(percentual=percentual)

    def test_relatorio_exclui_canceladas_e_reservas(self):
        paga=self.comprar(2)
        cancelada=self.comprar(inicio=2)
        self.compra_servico.cancelar(cancelada.id,'Desistência')
        self.comprar(inicio=3,pagar=False)
        self.portaria.validar(self.codigo(paga),self.sessao.id,self.operador)
        linhas,total=self.relatorio.ocupacao(self.sessao.inicio.date(),self.sessao.inicio.date())
        self.assertEqual(linhas[0]['vendidos'],2); self.assertEqual(total['entradas'],1)
        self.assertEqual(total['receita'],60); self.assertEqual(total['ocupacao'],33.33)

    def test_relatorio_ocupacao_total_e_ponderada_e_filtros_funcionam(self):
        self.comprar(3)
        outra=self.repo.buscar_sala(self.repo.salvar_sala(Sala(0,'Sala B',1,2,True)))
        s=self.sessao_servico.programar(self.filme,outra,self.sessao.inicio,'2D',20)
        self.comprar(2,sessao=s)
        dia=self.sessao.inicio.date()
        _,total=self.relatorio.ocupacao(dia,dia)
        self.assertEqual(total['ocupacao'],62.5)  # 5/8, não a média 75%
        linhas,total=self.relatorio.ocupacao(dia,dia,sala_id=outra.id,sessao_id=s.id)
        self.assertEqual(len(linhas),1); self.assertEqual(total['receita'],40)

    def test_relatorio_preserva_sessao_sem_vendas_e_exclui_cancelada_do_total(self):
        s=self.programar(self.amanha)
        self.sessao_servico.cancelar(s.id,'Sem público')
        linhas,total=self.relatorio.ocupacao(date.today(),self.amanha.date())
        self.assertEqual(len(linhas),2); self.assertEqual(total['capacidade'],6)
        self.assertEqual(total['ocupacao'],0)

    def test_relatorio_periodo_invertido_e_recusado(self):
        with self.assertRaises(ErroDeRegra): self.relatorio.ocupacao(self.amanha.date(),date.today())


class TestRegressoes(BaseSprint3):
    def test_reserva_vencida_nao_paga_e_nao_afeta_novo_comprador(self):
        antiga=self.comprar(pagar=False)
        with self.repo.conectar() as con:
            con.execute("UPDATE sessao_assentos SET bloqueado_ate='2000-01-01 00:00:00' WHERE reserva_compra_id=?",(antiga.id,))
        nova=self.comprar()
        with self.assertRaises(ErroDeRegra): self.compra_servico.pagar(antiga)
        self.assertEqual(self.repo.buscar_compra(nova.id).status,'paga')
        self.assertEqual(self.repo.mapa_da_sessao(self.sessao.id)[0].status,'ocupado')

    def test_pagamentos_simultaneos_geram_uma_aprovacao(self):
        c=self.comprar(pagar=False)
        resultados=self.disputar(lambda:self.compra_servico.pagar(c),lambda:self.compra_servico.pagar(c))
        self.assertEqual([r[0] for r in resultados].count('ok'),1)
        self.assertEqual(len(self.repo.pagamentos_da_compra(c.id)),1)

    def test_reservas_simultaneas_nao_vendem_o_mesmo_lugar(self):
        mapa=self.repo.mapa_da_sessao(self.sessao.id)
        resultados=self.disputar(lambda:self.compra_servico.abrir(self.sessao,[mapa[0].id],'A'),
                                lambda:self.compra_servico.abrir(self.sessao,[mapa[0].id],'B'))
        self.assertEqual([r[0] for r in resultados].count('ok'),1)

    def test_objeto_compra_desatualizado_nao_altera_meia_de_compra_paga(self):
        c=self.comprar(pagar=False)
        self.compra_servico.pagar(self.repo.buscar_compra(c.id))
        with self.assertRaises(ErroDeRegra): self.compra_servico.definir_meias(c,set())

    def test_nao_vende_sessao_cancelada(self):
        self.sessao_servico.cancelar(self.sessao.id,'Cancelada')
        with self.assertRaises(ErroDeRegra): self.comprar()

    def test_nao_cancela_sessao_com_compra_paga(self):
        self.comprar()
        with self.assertRaises(ErroDeRegra): self.sessao_servico.cancelar(self.sessao.id,'Cancelada')

    def test_sala_sem_3d_recusa_3d(self):
        with self.assertRaises(ErroDeRegra):
            self.sessao_servico.programar(self.filme,self.sala,self.amanha,'3D',38)

    def test_planta_futura_nao_pode_ser_alterada(self):
        tipos={a.id:'padrao' for a in self.repo.listar_assentos(self.sala.id)}
        with self.assertRaises(ErroDeRegra): self.cadastro.definir_planta(self.sala.id,tipos)

    def test_corredor_nao_e_vendido_nem_entra_na_capacidade(self):
        sala_id=self.cadastro.salvar_sala(Sala(0,'Planta teste',1,3,True))
        assentos=self.repo.listar_assentos(sala_id)
        self.cadastro.definir_planta(sala_id,{a.id:('corredor' if a.numero==2 else 'acessivel') for a in assentos})
        s=self.sessao_servico.programar(self.filme,self.repo.buscar_sala(sala_id),self.amanha,'2D',30)
        mapa=self.repo.mapa_da_sessao(s.id)
        with self.assertRaises(ErroDeRegra): self.compra_servico.abrir(s,[mapa[1].id],'Cliente')
        linhas,_=self.relatorio.ocupacao(s.inicio.date(),s.inicio.date(),sessao_id=s.id)
        self.assertEqual(linhas[0]['capacidade'],2)

    def test_migracao_e_repetivel_preserva_dados(self):
        c=self.comprar()
        self.repo.criar_tabelas(); self.repo.criar_tabelas()
        self.assertEqual(self.repo.buscar_compra(c.id).token_acesso,c.token_acesso)
        self.assertEqual(self.repo.buscar_compra(c.id).status,'paga')

    def test_filme_duplicado_e_recusado_sem_criar_novo_registro(self):
        f=Filme(0,self.filme.titulo.upper(),'Drama',100,'12',date.today(),self.amanha.date(),True)
        with self.assertRaises(ErroDeRegra): self.cadastro.salvar_filme(f)
        self.assertEqual(len(self.repo.listar_filmes()),1)

    def test_excluir_filme_com_sessao_desativa_e_preserva_sessao(self):
        self.assertFalse(self.cadastro.excluir_filme(self.filme.id,self.gerente))
        self.assertFalse(self.repo.buscar_filme(self.filme.id).ativo)
        self.assertEqual(self.repo.buscar_sessao(self.sessao.id).filme_id,self.filme.id)

    def test_migracao_do_esquema_sprint2_preserva_compra_e_associa_reserva(self):
        arquivo=self.arquivo.with_name('legado.db')
        with sqlite3.connect(arquivo) as con:
            # As nove tabelas iniciais conservam exatamente as colunas da Sprint 2.
            con.executescript(ESQUEMA.split('CREATE TABLE IF NOT EXISTS promocoes')[0])
            con.execute("INSERT INTO usuarios VALUES(1,'Antigo','antigo@teste',?,'gerente',1)",(HASH_TESTE,))
            con.execute("INSERT INTO filmes VALUES(1,'Legado','Drama',100,'12','2026-01-01','2030-12-31',1)")
            con.execute("INSERT INTO salas VALUES(1,'Antiga',1,1,1)")
            con.execute("INSERT INTO assentos VALUES(1,1,'A',1)")
            con.execute("INSERT INTO sessoes VALUES(1,1,1,'2027-01-01 20:00:00','2027-01-01 22:15:00','2D',30,'programada')")
            con.execute("INSERT INTO sessao_assentos VALUES(1,1,1,'bloqueado','2027-01-01 19:55:00')")
            con.execute("INSERT INTO compras VALUES(1,1,'Cliente antigo',30,'aberta','2027-01-01 19:45:00')")
            con.execute("INSERT INTO ingressos VALUES(1,1,1,'inteira',30,'ANTIGO01')")
        con.close()
        migrado=Repositorio(arquivo)
        migrado.criar_tabelas(); migrado.criar_tabelas()
        self.assertEqual(migrado.buscar_compra(1).cliente_nome,'Cliente antigo')
        self.assertTrue(migrado.buscar_compra(1).token_acesso)
        self.assertEqual(migrado.buscar_lugares([1])[0].reserva_compra_id,1)
        self.assertEqual(migrado.buscar_sessao(1).preco_base,30)


class TestAutenticacao(BaseSprint3):
    def test_cinco_falhas_bloqueiam_e_janela_expira(self):
        agora=datetime.now().replace(microsecond=0)
        for _ in range(5):
            with self.assertRaises(ErroDeRegra): self.autenticacao.autenticar('GERENTE@TESTE','errada','127.0.0.1',agora)
        with self.assertRaises(LoginBloqueado): self.autenticacao.autenticar('gerente@teste','senha123','127.0.0.1',agora)
        u=self.autenticacao.autenticar('gerente@teste','senha123','127.0.0.1',agora+timedelta(seconds=61))
        self.assertEqual(u.id,self.gerente)

    def test_bloqueio_e_separado_por_origem(self):
        for _ in range(5):
            with self.assertRaises(ErroDeRegra): self.autenticacao.autenticar('gerente@teste','errada','A')
        self.assertEqual(self.autenticacao.autenticar('gerente@teste','senha123','B').id,self.gerente)

    def test_usuario_inativo_nao_entra(self):
        u=self.repo.buscar_usuario_id(self.operador); u.ativo=False; self.repo.salvar_usuario(u)
        with self.assertRaises(ErroDeRegra): self.autenticacao.autenticar('portaria@teste','senha123','A')

    def test_gerente_nao_desativa_a_propria_conta(self):
        with self.assertRaises(ErroDeRegra): self.cadastro.alternar_usuario(self.gerente,self.gerente)


class TestWeb(BaseSprint3):
    def setUp(self):
        super().setUp()
        self.app=criar_app(self.arquivo,teste=True)
        self.cliente=self.app.test_client()

    def entrar(self,email='gerente@teste'):
        self.cliente.get('/login')
        with self.cliente.session_transaction() as s: token=s['csrf']
        return self.cliente.post('/login',data={'csrf_token':token,'email':email,'senha':'senha123'})

    def post(self,url,**dados):
        self.cliente.get('/')
        with self.cliente.session_transaction() as s: dados['csrf_token']=s['csrf']
        return self.cliente.post(url,data=dados)

    def test_formulario_sem_csrf_e_negado(self):
        self.assertEqual(self.cliente.post('/login',data={'email':'gerente@teste','senha':'senha123'}).status_code,400)

    def test_chaves_com_unicode_sao_negadas_sem_erro_interno(self):
        self.cliente.get('/login')
        self.assertEqual(self.cliente.post('/login',data={'csrf_token':'inválido'}).status_code,400)
        c=self.comprar()
        self.assertEqual(self.cliente.get(f'/compra/{c.id}?chave=inválida').status_code,403)

    def test_cliente_precisa_da_chave_para_abrir_e_cancelar_compra(self):
        c=self.comprar()
        self.assertEqual(self.cliente.get(f'/compra/{c.id}').status_code,403)
        self.assertEqual(self.cliente.get(f'/compra/{c.id}?chave={c.token_acesso}').status_code,200)
        self.assertEqual(self.post(f'/compra/{c.id}',acao='cancelar',motivo='Teste').status_code,403)
        self.assertEqual(self.repo.buscar_compra(c.id).status,'paga')

    def test_atendente_nao_acessa_gerencia_ou_portaria(self):
        self.entrar('atendente@teste')
        for rota in ['/filmes','/salas','/sessoes','/promocoes','/usuarios','/auditoria','/relatorios/ocupacao','/portaria']:
            self.assertEqual(self.cliente.get(rota).status_code,403,rota)
        self.assertEqual(self.cliente.get('/compras').status_code,200)

    def test_portaria_nao_acessa_gerencia(self):
        self.entrar('portaria@teste')
        self.assertEqual(self.cliente.get('/portaria').status_code,200)
        self.assertEqual(self.cliente.get('/usuarios').status_code,403)

    def test_gerente_abre_todas_as_telas(self):
        self.entrar()
        for rota in ['/','/filmes','/salas','/sessoes','/promocoes','/usuarios','/auditoria','/relatorios/ocupacao','/portaria','/compras']:
            self.assertEqual(self.cliente.get(rota).status_code,200,rota)

    def test_sessao_aberta_perde_acesso_apos_desativacao(self):
        self.entrar('portaria@teste')
        self.cadastro.alternar_usuario(self.operador,self.gerente)
        self.assertEqual(self.cliente.get('/portaria').status_code,302)

    def test_relatorio_csv_reflete_compras_pagas(self):
        self.comprar(2)
        self.entrar()
        dia=self.sessao.inicio.date().isoformat()
        resposta=self.cliente.get(f'/relatorios/ocupacao?inicio={dia}&fim={dia}&exportar=csv')
        self.assertEqual(resposta.status_code,200)
        linhas=list(csv.reader(io.StringIO(resposta.data.decode('utf-8-sig')),delimiter=';'))
        self.assertEqual(linhas[1][6],'2'); self.assertEqual(linhas[1][9],'60,00')

    def test_fluxo_http_reserva_meia_pagamento_cancelamento(self):
        mapa=self.repo.mapa_da_sessao(self.sessao.id)
        resposta=self.post(f'/sessao/{self.sessao.id}/comprar',lugares=[str(mapa[0].id),str(mapa[1].id)],cliente_nome='Maria')
        url=resposta.headers['Location']
        compra_id=int(re.search(r'/compra/(\d+)',url).group(1))
        itens=self.repo.ingressos_da_compra(compra_id)
        self.post(url,acao='meias',meia=[str(itens[0][0].id)])
        self.assertEqual(self.repo.buscar_compra(compra_id).total,45)
        self.post(url,acao='pagar')
        self.assertEqual(self.repo.buscar_compra(compra_id).status,'paga')
        self.post(url,acao='cancelar',motivo='Desistência')
        self.assertEqual(self.repo.buscar_compra(compra_id).status,'cancelada')


if __name__=='__main__':
    unittest.main()
