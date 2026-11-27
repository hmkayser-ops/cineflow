"""Rotas Flask do CineFlow. Regras em servicos.py, SQL em repositorio.py."""
import csv
import io
import os
import secrets
import sqlite3
from datetime import date, datetime, timedelta
from functools import wraps
from pathlib import Path

from flask import (Flask, Response, abort, flash, g, redirect, render_template,
                   request, session, url_for)

from modelos import Filme, Sala, Promocao
from repositorio import Repositorio, ARQUIVO_BANCO
from servicos import (ErroDeRegra, LoginBloqueado, ServicoAutenticacao, ServicoCadastro,
                      ServicoCompra, ServicoSessao, ServicoPromocao, ServicoPortaria,
                      ServicoRelatorio, MINUTOS_BLOQUEIO, PRECOS_PADRAO,
                      MINUTOS_TRAILERS, MINUTOS_LIMPEZA)


def criar_app(arquivo=ARQUIVO_BANCO, teste=False):
    app=Flask(__name__)
    if teste:
        chave='chave-exclusiva-dos-testes'
    else:
        chave=os.environ.get('CINEFLOW_SECRET')
        if not chave:
            pasta=Path(__file__).parent/'instance'
            pasta.mkdir(exist_ok=True)
            caminho=pasta/'chave_sessao'
            try:
                with caminho.open('x',encoding='utf-8') as saida:
                    saida.write(secrets.token_hex(32))
            except FileExistsError:
                pass
            chave=caminho.read_text(encoding='utf-8').strip()
    app.config.update(SECRET_KEY=chave,TESTING=teste,SESSION_COOKIE_HTTPONLY=True,
                      SESSION_COOKIE_SAMESITE='Lax',MAX_CONTENT_LENGTH=1024*1024)
    repo=Repositorio(arquivo)
    repo.criar_tabelas()
    compra_s=ServicoCompra(repo)
    sessao_s=ServicoSessao(repo)
    cadastro=ServicoCadastro(repo)
    autenticacao=ServicoAutenticacao(repo)
    promocao_s=ServicoPromocao(repo)
    portaria_s=ServicoPortaria(repo)
    relatorio_s=ServicoRelatorio(repo)
    app.extensions['cineflow_repo']=repo

    def exige_perfil(*perfis):
        def decorar(f):
            @wraps(f)
            def interna(*a,**kw):
                if not g.usuario:
                    flash('Faça login para continuar.')
                    return redirect(url_for('login'))
                if g.usuario.perfil not in perfis:
                    abort(403)
                return f(*a,**kw)
            return interna
        return decorar

    @app.before_request
    def conferir_acesso():
        g.usuario=repo.buscar_usuario_id(session['usuario_id']) if session.get('usuario_id') else None
        if g.usuario and not g.usuario.ativo:
            session.clear()
            g.usuario=None
        if 'csrf' not in session:
            session['csrf']=secrets.token_urlsafe(24)
        if request.method=='POST':
            recebido=request.form.get('csrf_token','')
            if not recebido.isascii() or not secrets.compare_digest(recebido,session['csrf']):
                abort(400,description='O formulário expirou. Recarregue a página e tente novamente.')

    @app.after_request
    def cabecalhos(resposta):
        resposta.headers['X-Content-Type-Options']='nosniff'
        resposta.headers['Referrer-Policy']='same-origin'
        if request.path.startswith(('/compra','/portaria','/auditoria','/usuarios','/relatorios')):
            resposta.headers['Cache-Control']='no-store'
        return resposta

    @app.context_processor
    def dados_do_topo():
        return {'usuario_nome':g.usuario.nome if g.usuario else None,
                'perfil':g.usuario.perfil if g.usuario else None,'csrf_token':session.get('csrf',''),
                'agora':datetime.now()}

    @app.errorhandler(400)
    @app.errorhandler(403)
    @app.errorhandler(404)
    def erro_web(erro):
        mensagens={403:'Seu perfil não permite abrir esta área ou a chave da compra está incorreta.',
                   404:'Página ou registro não encontrado.'}
        return render_template('erro.html',codigo=erro.code,
                               mensagem=mensagens.get(erro.code,erro.description)),erro.code

    def uid():
        return g.usuario.id if g.usuario else None

    def numero_opcional(texto):
        return int(texto) if texto else None

    def compra_autorizada(compra_id):
        c=repo.buscar_compra(compra_id)
        if not c:
            abort(404)
        funcionario=g.usuario and g.usuario.perfil in ('gerente','atendente')
        chave=request.args.get('chave','')
        if not funcionario and (not chave.isascii() or not secrets.compare_digest(chave,c.token_acesso)):
            abort(403)
        return c

    @app.route('/login',methods=['GET','POST'])
    def login():
        status=200
        if request.method=='POST':
            try:
                usuario=autenticacao.autenticar(request.form.get('email',''),request.form.get('senha',''),
                                                request.remote_addr or '')
                session.clear()
                session['usuario_id']=usuario.id
                session['csrf']=secrets.token_urlsafe(24)
                return redirect(url_for('portaria' if usuario.perfil=='portaria' else 'programacao'))
            except LoginBloqueado as e:
                flash(str(e)); status=429
            except ErroDeRegra as e:
                flash(str(e)); status=401
        return render_template('login.html'),status

    @app.route('/sair',methods=['POST'])
    def sair():
        if g.usuario:
            repo.auditar('logout','usuario',uid(),usuario_id=uid(),origem=request.remote_addr or '')
        session.clear()
        return redirect(url_for('programacao'))

    @app.route('/')
    def programacao():
        compra_s.liberar_expirados()
        try:
            dia=date.fromisoformat(request.args.get('dia') or date.today().isoformat())
            filme_id=numero_opcional(request.args.get('filme_id'))
            sala_id=numero_opcional(request.args.get('sala_id'))
        except ValueError:
            flash('Filtro inválido. Informe uma data e selecione filme e sala.')
            return redirect(url_for('programacao'))
        sessoes=repo.listar_sessoes(dia,filme_id=filme_id,sala_id=sala_id)
        agora=datetime.now()
        livres={s.id:sum(l.disponivel(agora) for l in repo.mapa_da_sessao(s.id)) for s in sessoes}
        return render_template('programacao.html',sessoes=sessoes,dia=dia,livres=livres,
                               ontem=dia-timedelta(days=1),amanha=dia+timedelta(days=1),
                               filmes=repo.listar_filmes(),salas=repo.listar_salas(),
                               filme_id=filme_id,sala_id=sala_id)

    @app.route('/filmes')
    @exige_perfil('gerente')
    def filmes():
        editar=repo.buscar_filme(numero_opcional(request.args.get('editar'))) if request.args.get('editar','').isdigit() else None
        return render_template('filmes.html',filmes=repo.listar_filmes(busca=request.args.get('busca','')),
                               editar=editar)

    @app.route('/filmes/novo',methods=['POST'])
    @exige_perfil('gerente')
    def filme_novo():
        f=request.form
        try:
            filme=Filme(int(f.get('id') or 0),f['titulo'].strip(),f.get('genero',''),int(f['duracao_min']),
                        f['classificacao'],date.fromisoformat(f['licenca_inicio']),
                        date.fromisoformat(f['licenca_fim']),f.get('ativo','1')=='1')
            if filme.id and not repo.buscar_filme(filme.id):
                abort(404)
            cadastro.salvar_filme(filme,uid())
            flash('Filme salvo.')
        except (ErroDeRegra,ValueError,KeyError) as e:
            flash(str(e) if isinstance(e,ErroDeRegra) else 'Preencha os dados do filme corretamente.')
        return redirect(url_for('filmes'))

    @app.route('/filmes/<int:filme_id>/excluir',methods=['POST'])
    @exige_perfil('gerente')
    def filme_excluir(filme_id):
        try:
            flash('Filme excluído.' if cadastro.excluir_filme(filme_id,uid())
                  else 'O filme tem sessões e foi desativado.')
        except ErroDeRegra as e:
            flash(str(e))
        return redirect(url_for('filmes'))

    @app.route('/salas')
    @exige_perfil('gerente')
    def salas():
        lista=repo.listar_salas()
        return render_template('salas.html',salas=lista,plantas={s.id:repo.listar_assentos(s.id) for s in lista})

    @app.route('/salas/nova',methods=['POST'])
    @exige_perfil('gerente')
    def sala_nova():
        f=request.form
        try:
            s=Sala(0,f['nome'].strip(),int(f['fileiras']),int(f['assentos_por_fileira']),True,
                   f.get('situacao','ativa'),f.get('suporta_3d')=='1',
                   datetime.fromisoformat(f['manutencao_ate']) if f.get('manutencao_ate') else None)
            sala_id=cadastro.salvar_sala(s,uid())
            flash('Sala cadastrada. Confira a planta de assentos.')
            return redirect(url_for('planta',sala_id=sala_id))
        except (ErroDeRegra,ValueError,KeyError,sqlite3.IntegrityError) as e:
            flash(str(e) if isinstance(e,ErroDeRegra) else 'Confira os campos; o nome da sala deve ser único.')
        return redirect(url_for('salas'))

    @app.route('/salas/<int:sala_id>/situacao',methods=['POST'])
    @exige_perfil('gerente')
    def sala_situacao(sala_id):
        s=repo.buscar_sala(sala_id)
        if not s: abort(404)
        try:
            s.situacao=request.form.get('situacao','')
            s.suporta_3d=request.form.get('suporta_3d')=='1'
            s.manutencao_ate=datetime.fromisoformat(request.form['manutencao_ate']) if request.form.get('manutencao_ate') else None
            cadastro.salvar_sala(s,uid())
            flash('Situação da sala atualizada. As sessões existentes devem ser conferidas pela gerência.')
        except (ErroDeRegra,ValueError) as e:
            flash(str(e) if isinstance(e,ErroDeRegra) else 'Data de liberação inválida.')
        return redirect(url_for('salas'))

    @app.route('/salas/<int:sala_id>/planta',methods=['GET','POST'])
    @exige_perfil('gerente')
    def planta(sala_id):
        s=repo.buscar_sala(sala_id)
        if not s: abort(404)
        assentos=repo.listar_assentos(sala_id)
        if request.method=='POST':
            try:
                cadastro.definir_planta(sala_id,{a.id:request.form.get(f'tipo_{a.id}','') for a in assentos},uid())
                flash('Planta salva.')
                return redirect(url_for('salas'))
            except ErroDeRegra as e:
                flash(str(e))
        return render_template('planta.html',sala=s,assentos=assentos)

    @app.route('/sessoes')
    @exige_perfil('gerente')
    def sessoes():
        return render_template('sessoes.html',sessoes=repo.listar_sessoes(so_programadas=False),
                               filmes=repo.listar_filmes(True),salas=repo.listar_salas(True),
                               promocoes=repo.listar_promocoes(),precos=PRECOS_PADRAO,
                               trailers=MINUTOS_TRAILERS,limpeza=MINUTOS_LIMPEZA)

    @app.route('/sessoes/nova',methods=['POST'])
    @exige_perfil('gerente')
    def sessao_nova():
        f=request.form
        try:
            filme=repo.buscar_filme(int(f['filme_id']))
            sala=repo.buscar_sala(int(f['sala_id']))
            inicio=datetime.fromisoformat(f['inicio'])
            preco=float(f['preco_inteira']) if f.get('preco_inteira') else None
            s=sessao_s.programar(filme,sala,inicio,f['formato'],preco,
                                 numero_opcional(f.get('promocao_id')),f.get('idioma','dublado'),uid())
            flash(f'Sessão {s.id} programada. Inteira R$ {s.preco_inteira:.2f}; meia R$ {s.preco_meia():.2f}.')
        except (ErroDeRegra,ValueError,KeyError) as e:
            flash(str(e) if isinstance(e,ErroDeRegra) else 'Preencha filme, sala, início, formato e preço corretamente.')
        return redirect(url_for('sessoes'))

    @app.route('/sessoes/<int:sessao_id>/cancelar',methods=['POST'])
    @exige_perfil('gerente')
    def sessao_cancelar(sessao_id):
        try:
            sessao_s.cancelar(sessao_id,request.form.get('motivo',''),uid())
            flash('Sessão cancelada e horário liberado.')
        except ErroDeRegra as e:
            flash(str(e))
        return redirect(url_for('sessoes'))

    @app.route('/sessao/<int:sessao_id>/comprar',methods=['GET','POST'])
    def comprar(sessao_id):
        compra_s.liberar_expirados()
        s=repo.buscar_sessao(sessao_id)
        if not s: abort(404)
        if s.status!='programada' or s.inicio<=datetime.now():
            flash('A venda para esta sessão está encerrada.')
            return redirect(url_for('programacao',dia=s.inicio.date().isoformat()))
        if request.method=='POST':
            try:
                c=compra_s.abrir(s,[int(i) for i in request.form.getlist('lugares')],
                                 request.form.get('cliente_nome',''),uid())
                return redirect(url_for('compra',compra_id=c.id,chave=c.token_acesso))
            except (ErroDeRegra,ValueError) as e:
                flash(str(e) if isinstance(e,ErroDeRegra) else 'Assento inválido.')
        fileiras={}
        for l in repo.mapa_da_sessao(sessao_id):
            fileiras.setdefault(l.codigo[0],[]).append((l,l.disponivel(datetime.now())))
        return render_template('mapa.html',sessao=s,fileiras=fileiras)

    @app.route('/compra/<int:compra_id>',methods=['GET','POST'])
    def compra(compra_id):
        c=compra_autorizada(compra_id)
        compra_s.liberar_expirados()
        if request.method=='POST':
            try:
                acao=request.form.get('acao')
                if acao=='meias':
                    total=compra_s.definir_meias(c,{int(i) for i in request.form.getlist('meia')})
                    flash(f'Total atualizado: R$ {total:.2f}.')
                elif acao=='pagar':
                    p=compra_s.pagar(c,uid())
                    flash('Pagamento aprovado. Ingressos emitidos.' if p.status=='aprovado'
                          else 'Pagamento recusado. Você pode tentar novamente dentro do prazo da reserva.')
                elif acao=='cancelar':
                    cancelou=compra_s.cancelar(c.id,request.form.get('motivo',''),uid())
                    flash('Compra cancelada. Assentos liberados; pagamento estornado quando existente.'
                          if cancelou else 'Esta compra já estava cancelada.')
                else:
                    raise ErroDeRegra('Operação inválida.')
            except (ErroDeRegra,ValueError) as e:
                flash(str(e) if isinstance(e,ErroDeRegra) else 'Seleção de ingresso inválida.')
            return redirect(url_for('compra',compra_id=c.id,chave=c.token_acesso))
        c=repo.buscar_compra(c.id)
        return render_template('compra.html',compra=c,sessao=repo.buscar_sessao(c.sessao_id),
                               itens=compra_s.ingressos_da_compra(c.id),
                               expira=c.criada_em+timedelta(minutes=MINUTOS_BLOQUEIO),
                               pagamentos=repo.pagamentos_da_compra(c.id))

    @app.route('/compras',methods=['GET','POST'])
    @exige_perfil('gerente','atendente')
    def compras():
        if request.method=='POST':
            try:
                if request.form.get('codigo','').strip():
                    i=repo.buscar_ingresso_codigo(request.form['codigo'].strip().upper())
                    c=repo.buscar_compra(i.compra_id) if i else None
                else:
                    c=repo.buscar_compra(int(request.form.get('compra_id','')))
                if not c: raise ErroDeRegra('Compra não encontrada.')
                return redirect(url_for('compra',compra_id=c.id))
            except (ErroDeRegra,ValueError):
                flash('Compra não encontrada. Informe o número da compra ou o código de um ingresso.')
        return render_template('compras.html')

    @app.route('/portaria',methods=['GET','POST'])
    @exige_perfil('gerente','portaria')
    def portaria():
        resultado=None
        selecionada=request.form.get('sessao_id',request.args.get('sessao_id',''))
        if request.method=='POST':
            try:
                ingresso,s=portaria_s.validar(request.form.get('codigo',''),int(selecionada),uid(),
                                             origem=request.remote_addr or '')
                assento=repo.buscar_lugares([ingresso.sessao_assento_id])[0].codigo
                resultado={'ingresso':ingresso,'sessao':s,'assento':assento}
                flash('Entrada autorizada. O ingresso foi marcado como utilizado.')
            except (ErroDeRegra,ValueError) as e:
                flash(str(e) if isinstance(e,ErroDeRegra) else 'Selecione a sessão da portaria.')
        return render_template('portaria.html',sessoes=repo.listar_sessoes(),
                               selecionada=str(selecionada),resultado=resultado)

    @app.route('/promocoes',methods=['GET','POST'])
    @exige_perfil('gerente')
    def promocoes():
        if request.method=='POST':
            try:
                p=Promocao(0,request.form['nome'].strip(),float(request.form['percentual']),
                           date.fromisoformat(request.form['inicio']),date.fromisoformat(request.form['fim']),
                           numero_opcional(request.form.get('dia_semana')))
                promocao_s.cadastrar(p,uid())
                flash('Promoção cadastrada. Selecione-a ao programar uma sessão.')
            except (ErroDeRegra,ValueError,KeyError) as e:
                flash(str(e) if isinstance(e,ErroDeRegra) else 'Confira nome, percentual e período da promoção.')
            return redirect(url_for('promocoes'))
        return render_template('promocoes.html',promocoes=repo.listar_promocoes())

    @app.route('/promocoes/<int:promocao_id>/desativar',methods=['POST'])
    @exige_perfil('gerente')
    def promocao_desativar(promocao_id):
        try:
            promocao_s.desativar(promocao_id,uid())
            flash('Promoção desativada. Preços das sessões existentes foram preservados.')
        except ErroDeRegra as e:
            flash(str(e))
        return redirect(url_for('promocoes'))

    @app.route('/relatorios/ocupacao')
    @exige_perfil('gerente')
    def relatorios():
        try:
            inicio=date.fromisoformat(request.args.get('inicio') or date.today().isoformat())
            fim=date.fromisoformat(request.args.get('fim') or inicio.isoformat())
            sala_id=numero_opcional(request.args.get('sala_id'))
            sessao_id=numero_opcional(request.args.get('sessao_id'))
            linhas,total=relatorio_s.ocupacao(inicio,fim,sala_id,sessao_id)
        except (ErroDeRegra,ValueError) as e:
            flash(str(e) if isinstance(e,ErroDeRegra) else 'Filtro de relatório inválido.')
            return redirect(url_for('relatorios'))
        if request.args.get('exportar')=='csv':
            saida=io.StringIO(newline='')
            escritor=csv.writer(saida,delimiter=';')
            escritor.writerow(['Sessão','Início','Filme','Sala','Situação','Capacidade','Vendidos','Entradas','Ocupação (%)','Receita (R$)'])
            def celula(v):
                s=str(v)
                return "'"+s if s.startswith(('=','+','-','@','\t','\r')) else s
            for r in linhas:
                escritor.writerow([r['id'],r['inicio'].strftime('%d/%m/%Y %H:%M'),celula(r['filme']),celula(r['sala']),
                                    r['status'],r['capacidade'],r['vendidos'],r['entradas'],
                                    f"{r['ocupacao']:.2f}".replace('.',','),f"{r['receita']:.2f}".replace('.',',')])
            repo.auditar('exportar','relatorio',detalhes=f'{inicio} a {fim}',usuario_id=uid())
            return Response('\ufeff'+saida.getvalue(),mimetype='text/csv; charset=utf-8',
                            headers={'Content-Disposition':'attachment; filename=ocupacao_cineflow.csv'})
        return render_template('relatorios.html',linhas=linhas,total=total,inicio=inicio,fim=fim,
                               sala_id=sala_id,sessao_id=sessao_id,salas=repo.listar_salas(),
                               sessoes=repo.listar_sessoes(so_programadas=False))

    @app.route('/usuarios',methods=['GET','POST'])
    @exige_perfil('gerente')
    def usuarios():
        if request.method=='POST':
            try:
                cadastro.cadastrar_usuario(request.form.get('nome',''),request.form.get('email',''),
                                           request.form.get('senha',''),request.form.get('perfil',''),uid())
                flash('Usuário cadastrado.')
            except ErroDeRegra as e:
                flash(str(e))
            return redirect(url_for('usuarios'))
        return render_template('usuarios.html',usuarios=repo.listar_usuarios())

    @app.route('/usuarios/<int:usuario_id>/alternar',methods=['POST'])
    @exige_perfil('gerente')
    def usuario_alternar(usuario_id):
        try:
            cadastro.alternar_usuario(usuario_id,uid())
            flash('Situação do usuário atualizada.')
        except ErroDeRegra as e:
            flash(str(e))
        return redirect(url_for('usuarios'))

    @app.route('/auditoria')
    @exige_perfil('gerente')
    def auditoria():
        return render_template('auditoria.html',registros=repo.listar_auditoria())

    return app


if __name__=='__main__':
    criar_app().run(host='127.0.0.1',port=5000,debug=False)
