"""Regras de negócio. As transações chamam apenas métodos do Repositorio."""
import math
import os
import secrets
from datetime import datetime, timedelta

from werkzeug.security import generate_password_hash
from modelos import Sessao, Compra, Ingresso, Pagamento, Usuario, dinheiro

MINUTOS_TRAILERS = int(os.environ.get('CINEFLOW_TRAILERS', '15'))
MINUTOS_LIMPEZA = int(os.environ.get('CINEFLOW_LIMPEZA', '20'))
MINUTOS_BLOQUEIO = 10
MINUTOS_ANTECEDENCIA_ENTRADA = 30
PRECOS_PADRAO = {'2D': 30.00, '3D': 38.00}


class ErroDeRegra(Exception):
    """Uma regra impediu a operação. Sua mensagem pode ser mostrada na tela."""


class LoginBloqueado(ErroDeRegra):
    def __init__(self, segundos):
        self.segundos = segundos
        super().__init__(f'Muitas tentativas. Tente novamente em {segundos} segundos.')


class ServicoAutenticacao:
    def __init__(self, repo):
        self.repo = repo

    def autenticar(self, email, senha, origem, agora=None):
        agora = agora or datetime.now()
        email = email.strip().lower()[:254]
        erro = None
        with self.repo.transacao() as con:
            falhas = self.repo.falhas_login(email, origem, agora, con)
            usuario = self.repo.buscar_usuario(email, con)
            if len(falhas) >= 5:
                segundos = max(1, math.ceil((falhas[0] + timedelta(minutes=1) - agora).total_seconds()))
                erro = LoginBloqueado(segundos)
            elif not usuario or not usuario.verificar_senha(senha) or not usuario.ativo:
                self.repo.registrar_falha_login(email, origem, agora, con)
                self.repo.auditar('login_recusado', 'usuario', detalhes='Credenciais inválidas ou conta inativa.',
                                  origem=origem, con=con)
                erro = ErroDeRegra('E-mail ou senha incorretos, ou usuário desativado.')
            else:
                self.repo.limpar_falhas_login(email, origem, con)
                self.repo.auditar('login', 'usuario', usuario.id, usuario_id=usuario.id, origem=origem, con=con)
        # Levantar depois do commit conserva as tentativas e a auditoria da recusa.
        if erro:
            raise erro
        return usuario


class ServicoCadastro:
    def __init__(self, repo):
        self.repo = repo

    def salvar_filme(self, filme, usuario_id=None):
        if not filme.titulo.strip() or len(filme.titulo) > 150:
            raise ErroDeRegra('Informe um título de até 150 caracteres.')
        if not 1 <= filme.duracao_min <= 600:
            raise ErroDeRegra('A duração precisa ficar entre 1 e 600 minutos.')
        if filme.licenca_fim < filme.licenca_inicio:
            raise ErroDeRegra('A data de fim da licença é anterior à de início.')
        if filme.classificacao not in ('L','10','12','14','16','18'):
            raise ErroDeRegra('Classificação indicativa inválida.')
        filme.titulo = filme.titulo.strip()
        with self.repo.transacao() as con:
            if any(f.id != filme.id and f.titulo.casefold() == filme.titulo.casefold()
                   for f in self.repo.listar_filmes(con=con)):
                raise ErroDeRegra('Já existe filme com esse título.')
            filme_id = self.repo.salvar_filme(filme, con)
            self.repo.auditar('alterar' if filme.id else 'cadastrar', 'filme', filme_id,
                              filme.titulo, usuario_id, con=con)
        return filme_id

    def excluir_filme(self, filme_id, usuario_id=None):
        with self.repo.transacao() as con:
            if not self.repo.buscar_filme(filme_id,con):
                raise ErroDeRegra('Filme não encontrado.')
            excluido = self.repo.excluir_filme(filme_id, con)
            self.repo.auditar('excluir' if excluido else 'desativar', 'filme', filme_id,
                              usuario_id=usuario_id, con=con)
        return excluido

    def salvar_sala(self, sala, usuario_id=None):
        if not sala.nome.strip() or len(sala.nome) > 80:
            raise ErroDeRegra('Informe um nome de sala de até 80 caracteres.')
        if not 1 <= sala.fileiras <= 26 or not 1 <= sala.assentos_por_fileira <= 40:
            raise ErroDeRegra('Use de 1 a 26 fileiras e de 1 a 40 assentos por fileira.')
        if sala.situacao not in ('ativa', 'inativa', 'manutencao'):
            raise ErroDeRegra('Situação da sala inválida.')
        if sala.situacao == 'manutencao' and not sala.manutencao_ate:
            raise ErroDeRegra('Informe a previsão de liberação da manutenção.')
        sala.ativa = sala.situacao != 'inativa'
        with self.repo.transacao() as con:
            anterior = self.repo.buscar_sala(sala.id,con) if sala.id else None
            if sala.id and not anterior:
                raise ErroDeRegra('Sala não encontrada.')
            if anterior and (anterior.fileiras, anterior.assentos_por_fileira) != (sala.fileiras,sala.assentos_por_fileira):
                raise ErroDeRegra('Para outra dimensão de planta, cadastre uma nova sala. O histórico é preservado.')
            sala_id = self.repo.salvar_sala(sala, con)
            self.repo.auditar('alterar' if sala.id else 'cadastrar', 'sala', sala_id,
                              sala.nome, usuario_id, con=con)
        return sala_id

    def definir_planta(self, sala_id, tipos, usuario_id=None):
        with self.repo.transacao() as con:
            assentos = self.repo.listar_assentos(sala_id,con)
            if not assentos or set(tipos) != {a.id for a in assentos}:
                raise ErroDeRegra('Planta inválida para esta sala.')
            if any(t not in ('padrao','acessivel','corredor') for t in tipos.values()):
                raise ErroDeRegra('Tipo de assento inválido.')
            if all(t == 'corredor' for t in tipos.values()):
                raise ErroDeRegra('A sala precisa de pelo menos um assento.')
            if self.repo.tem_sessoes_futuras(sala_id,datetime.now(),con):
                raise ErroDeRegra('Não é possível alterar a planta com sessões futuras programadas.')
            self.repo.salvar_planta(tipos,con)
            self.repo.auditar('definir_planta','sala',sala_id,usuario_id=usuario_id,con=con)

    def cadastrar_usuario(self, nome, email, senha, perfil, usuario_id=None):
        nome, email = nome.strip(), email.strip().lower()
        if not nome or len(nome)>100 or '@' not in email or len(email)>254:
            raise ErroDeRegra('Informe nome e e-mail válidos.')
        if len(senha)<8 or len(senha)>128:
            raise ErroDeRegra('Use uma senha de 8 a 128 caracteres.')
        if perfil not in ('gerente','atendente','portaria'):
            raise ErroDeRegra('Perfil inválido.')
        with self.repo.transacao() as con:
            if self.repo.buscar_usuario(email,con):
                raise ErroDeRegra('Já existe usuário com esse e-mail.')
            novo = Usuario(0,nome,email,generate_password_hash(senha),perfil,True)
            novo.id=self.repo.salvar_usuario(novo,con)
            self.repo.auditar('cadastrar','usuario',novo.id,perfil,usuario_id,con=con)
        return novo

    def alternar_usuario(self, alvo_id, usuario_id):
        with self.repo.transacao() as con:
            alvo=self.repo.buscar_usuario_id(alvo_id,con)
            if not alvo:
                raise ErroDeRegra('Usuário não encontrado.')
            if alvo.id == usuario_id:
                raise ErroDeRegra('Você não pode desativar sua própria conta.')
            if alvo.ativo and alvo.eh_gerente():
                gerentes=[u for u in self.repo.listar_usuarios(con) if u.ativo and u.eh_gerente()]
                if len(gerentes)<=1:
                    raise ErroDeRegra('Mantenha ao menos um gerente ativo.')
            alvo.ativo=not alvo.ativo
            self.repo.salvar_usuario(alvo,con)
            self.repo.auditar('ativar' if alvo.ativo else 'desativar','usuario',alvo.id,
                              usuario_id=usuario_id,con=con)


class ServicoPromocao:
    def __init__(self, repo):
        self.repo = repo

    def cadastrar(self, p, usuario_id=None):
        if not p.nome.strip() or len(p.nome)>80:
            raise ErroDeRegra('Informe um nome de promoção de até 80 caracteres.')
        if not math.isfinite(p.percentual) or not 0 < p.percentual < 100:
            raise ErroDeRegra('O desconto deve ser maior que 0 e menor que 100%.')
        if p.fim < p.inicio or (p.dia_semana is not None and p.dia_semana not in range(7)):
            raise ErroDeRegra('Período ou dia da semana inválido.')
        with self.repo.transacao() as con:
            p.id=self.repo.salvar_promocao(p,con)
            self.repo.auditar('cadastrar','promocao',p.id,f'{p.nome}: {p.percentual:g}%',usuario_id,con=con)
        return p

    def desativar(self, promocao_id, usuario_id=None):
        with self.repo.transacao() as con:
            if not self.repo.buscar_promocao(promocao_id,con):
                raise ErroDeRegra('Promoção não encontrada.')
            self.repo.desativar_promocao(promocao_id,con)
            self.repo.auditar('desativar','promocao',promocao_id,usuario_id=usuario_id,con=con)


class ServicoSessao:
    def __init__(self, repo):
        self.repo = repo

    def calcular_fim(self, filme, inicio):
        return inicio + timedelta(minutes=MINUTOS_TRAILERS+filme.duracao_min+MINUTOS_LIMPEZA)

    def ha_conflito(self, sala_id, inicio, fim):
        return any(inicio<b and a<fim for a,b in self.repo.sessoes_da_sala(sala_id))

    def programar(self, filme, sala, inicio, formato, preco_inteira=None,
                  promocao_id=None, idioma='dublado', usuario_id=None):
        if not filme or not sala:
            raise ErroDeRegra('Filme ou sala não encontrado.')
        if inicio.tzinfo is not None or inicio <= datetime.now():
            raise ErroDeRegra('Não dá para programar uma sessão no passado ou com fuso inválido.')
        if formato not in PRECOS_PADRAO or idioma not in ('dublado','legendado'):
            raise ErroDeRegra('Formato ou idioma inválido.')
        preco_base = PRECOS_PADRAO[formato] if preco_inteira is None else preco_inteira
        if not math.isfinite(preco_base) or not 0 < preco_base <= 10000:
            raise ErroDeRegra('O preço da inteira precisa ser maior que zero e de até R$ 10.000.')
        preco_base=dinheiro(preco_base)
        with self.repo.transacao() as con:
            filme=self.repo.buscar_filme(filme.id,con)
            sala=self.repo.buscar_sala(sala.id,con)
            if not filme or not filme.ativo:
                raise ErroDeRegra('O filme está inativo ou não existe.')
            if not filme.licenca_cobre(inicio.date()):
                raise ErroDeRegra(f'A licença de "{filme.titulo}" não cobre essa data.')
            if not sala or not sala.ativa:
                raise ErroDeRegra('A sala está inativa ou não existe.')
            if sala.situacao=='manutencao' and (not sala.manutencao_ate or inicio<sala.manutencao_ate):
                raise ErroDeRegra('A sala está em manutenção nesse horário.')
            if formato=='3D' and not sala.suporta_3d:
                raise ErroDeRegra('Esta sala não tem suporte a 3D.')
            if sala.capacidade() == 0:
                raise ErroDeRegra('A sala precisa ter assentos.')
            fim=self.calcular_fim(filme,inicio)
            for a,b in self.repo.sessoes_da_sala(sala.id,con):
                if inicio<b and a<fim:
                    raise ErroDeRegra(f'A sala {sala.nome} já tem sessão nesse horário '
                                      f'({a:%d/%m %H:%M} às {b:%H:%M}). Tente após {b:%H:%M}.')
            promo=self.repo.buscar_promocao(promocao_id,con) if promocao_id else None
            if promocao_id and (not promo or not promo.aplica(inicio.date())):
                raise ErroDeRegra('A promoção não está ativa para a data e o dia da semana da sessão.')
            desconto=promo.percentual if promo else 0
            preco=dinheiro(preco_base*(1-desconto/100))
            if preco<=0:
                raise ErroDeRegra('O desconto deixa o preço abaixo de um centavo.')
            s=Sessao(0,filme.id,sala.id,inicio,fim,formato,preco,'programada',
                     filme.titulo,sala.nome,preco_base,desconto,promo.nome if promo else '',idioma)
            s.id=self.repo.salvar_sessao(s,con)
            self.repo.auditar('programar','sessao',s.id,
                              f'{filme.titulo}; {sala.nome}; {inicio:%d/%m/%Y %H:%M}; desconto {desconto:g}%',
                              usuario_id,con=con)
        return s

    def cancelar(self, sessao_id, motivo, usuario_id=None):
        if not motivo.strip():
            raise ErroDeRegra('Informe o motivo do cancelamento da sessão.')
        with self.repo.transacao() as con:
            s=self.repo.buscar_sessao(sessao_id,con)
            if not s or s.status!='programada':
                raise ErroDeRegra('Sessão não encontrada ou já cancelada.')
            if s.inicio<=datetime.now():
                raise ErroDeRegra('Não é possível cancelar uma sessão já iniciada.')
            compras=self.repo.compras_da_sessao(sessao_id,con)
            if any(c.status=='paga' for c in compras):
                raise ErroDeRegra('Cancele e estorne as compras pagas antes de cancelar a sessão.')
            for c in compras:
                if c.status=='aberta':
                    self.repo.encerrar_compra(c.id,'Sessão cancelada: '+motivo.strip(),datetime.now(),con)
            self.repo.cancelar_sessao(sessao_id,con)
            self.repo.auditar('cancelar','sessao',sessao_id,motivo.strip()[:300],usuario_id,con=con)


class ServicoCompra:
    def __init__(self, repo):
        self.repo=repo

    def _liberar_expirados(self, agora, con):
        liberados=0
        for c in self.repo.compras_expiradas(agora,con):
            lugares=self.repo.mapa_da_sessao(c.sessao_id,con)
            liberados+=sum(l.reserva_compra_id==c.id and l.status=='bloqueado' for l in lugares)
            self.repo.encerrar_compra(c.id,'Prazo de reserva vencido.',agora,con)
            self.repo.auditar('expirar','compra',c.id,'Reserva não paga em 10 minutos.',con=con)
        return liberados

    def liberar_expirados(self):
        with self.repo.transacao() as con:
            return self._liberar_expirados(datetime.now(),con)

    def abrir(self, sessao, ids_lugares, cliente_nome, usuario_id=None):
        if not ids_lugares:
            raise ErroDeRegra('Escolha pelo menos um assento.')
        if len(ids_lugares)!=len(set(ids_lugares)):
            raise ErroDeRegra('Não repita o mesmo assento.')
        if not cliente_nome.strip() or len(cliente_nome)>100:
            raise ErroDeRegra('Informe o nome do cliente, com até 100 caracteres.')
        agora=datetime.now()
        with self.repo.transacao() as con:
            self._liberar_expirados(agora,con)
            atual=self.repo.buscar_sessao(sessao.id,con) if sessao else None
            if not atual or atual.status!='programada' or atual.inicio<=agora:
                raise ErroDeRegra('Esta sessão foi cancelada ou já começou; a venda está encerrada.')
            lugares=self.repo.buscar_lugares(ids_lugares,con)
            if len(lugares)!=len(ids_lugares) or any(l.sessao_id!=atual.id for l in lugares):
                raise ErroDeRegra('Assento inválido para esta sessão.')
            tomados=[l.codigo for l in lugares if not l.disponivel(agora)]
            if tomados:
                raise ErroDeRegra('Estes assentos acabaram de ser tomados ou são corredores: '+', '.join(tomados)+'. Escolha outros.')
            c=Compra(0,atual.id,cliente_nome.strip(),dinheiro(atual.preco_inteira*len(lugares)),
                     'aberta',agora,secrets.token_urlsafe(24))
            c.id=self.repo.criar_compra(c,con)
            self.repo.reservar_lugares(ids_lugares,c.id,agora+timedelta(minutes=MINUTOS_BLOQUEIO),con)
            for l in lugares:
                self.repo.criar_ingresso(Ingresso(0,c.id,l.id,'inteira',atual.preco_inteira,Ingresso.gerar_codigo()),con)
            self.repo.auditar('abrir','compra',c.id,f'{len(lugares)} assento(s) reservado(s).',usuario_id,con=con)
        return c

    def _exigir_reserva(self, compra_id, agora, con):
        c=self.repo.buscar_compra(compra_id,con)
        if not c or c.status!='aberta':
            raise ErroDeRegra('Esta compra já foi finalizada ou cancelada.')
        s=self.repo.buscar_sessao(c.sessao_id,con)
        if s.status!='programada' or s.inicio<=agora:
            raise ErroDeRegra('A venda para esta sessão está encerrada.')
        itens=self.repo.ingressos_da_compra(c.id,con)
        lugares=self.repo.buscar_lugares([i.sessao_assento_id for i,_ in itens],con)
        if (c.criada_em+timedelta(minutes=MINUTOS_BLOQUEIO)<=agora or not itens
                or any(l.status!='bloqueado' or l.reserva_compra_id!=c.id or not l.bloqueado_ate
                       or l.bloqueado_ate<=agora for l in lugares)):
            raise ErroDeRegra('O prazo da reserva venceu. Escolha os assentos novamente.')
        return c,s,itens

    def definir_meias(self, compra, ids_meia):
        self.liberar_expirados()
        with self.repo.transacao() as con:
            c,s,itens=self._exigir_reserva(compra.id,datetime.now(),con)
            if not set(ids_meia)<={i.id for i,_ in itens}:
                raise ErroDeRegra('Ingresso inválido para esta compra.')
            total=0
            for i,_ in itens:
                meia=i.id in ids_meia
                valor=s.preco_meia() if meia else s.preco_inteira
                self.repo.alterar_ingresso(i.id,'meia' if meia else 'inteira',valor,con)
                total+=valor
            total=dinheiro(total)
            self.repo.alterar_total(c.id,total,con)
        compra.total=total
        return total

    def pagar(self, compra, usuario_id=None):
        self.liberar_expirados()
        with self.repo.transacao() as con:
            c,s,itens=self._exigir_reserva(compra.id,datetime.now(),con)
            p=Pagamento(0,c.id,c.total,'pendente','',datetime.now())
            # O gateway é local e imediato; autorização e confirmação ficam na mesma transação.
            aprovado=p.autorizar()
            p.id=self.repo.salvar_pagamento(p,con)
            if aprovado:
                self.repo.confirmar_compra(c.id,con)
            self.repo.auditar('pagar' if aprovado else 'pagamento_recusado','compra',c.id,
                              f'R$ {c.total:.2f}; {p.transacao_id}',usuario_id,con=con)
        compra.status='paga' if aprovado else 'aberta'
        compra.total=c.total
        return p

    def cancelar(self, compra_id, motivo, usuario_id=None, agora=None):
        if not motivo.strip() or len(motivo)>300:
            raise ErroDeRegra('Informe um motivo de cancelamento de até 300 caracteres.')
        agora=agora or datetime.now()
        with self.repo.transacao() as con:
            c=self.repo.buscar_compra(compra_id,con)
            if not c:
                raise ErroDeRegra('Compra não encontrada.')
            if c.status=='cancelada':
                return False
            s=self.repo.buscar_sessao(c.sessao_id,con)
            if s.inicio<=agora:
                raise ErroDeRegra('Não é possível cancelar após o início da sessão.')
            if any(i.utilizado_em for i,_ in self.repo.ingressos_da_compra(c.id,con)):
                raise ErroDeRegra('Não é possível cancelar uma compra com ingresso já utilizado.')
            if c.status=='paga':
                aprovados=[p for p in self.repo.pagamentos_da_compra(c.id,con) if p.status=='aprovado']
                if len(aprovados)!=1:
                    raise ErroDeRegra('O histórico de pagamento precisa ser conferido pela gerência.')
                aprovado=aprovados[0]
                estorno=Pagamento(0,c.id,aprovado.valor,'estornado','EST-'+secrets.token_hex(6).upper(),
                                  agora,aprovado.id)
                self.repo.salvar_pagamento(estorno,con)
            self.repo.encerrar_compra(c.id,motivo.strip(),agora,con)
            self.repo.auditar('cancelar','compra',c.id,motivo.strip(),usuario_id,con=con)
        return True

    def ingressos_da_compra(self, compra_id):
        return self.repo.ingressos_da_compra(compra_id)

    def buscar_compra(self, compra_id):
        return self.repo.buscar_compra(compra_id)


class ServicoPortaria:
    def __init__(self, repo):
        self.repo=repo

    def validar(self, codigo, sessao_id, operador_id, agora=None, origem=''):
        agora=agora or datetime.now()
        codigo=codigo.strip().upper()
        erro=None
        with self.repo.transacao() as con:
            operador=self.repo.buscar_usuario_id(operador_id,con)
            if not operador or not operador.ativo or operador.perfil not in ('portaria','gerente'):
                raise ErroDeRegra('A validação é permitida somente à portaria e à gerência.')
            i=self.repo.buscar_ingresso_codigo(codigo,con)
            c=self.repo.buscar_compra(i.compra_id,con) if i else None
            s=self.repo.buscar_sessao(c.sessao_id,con) if c else None
            if not i:
                erro='Código de ingresso não encontrado.'
            elif c.status!='paga':
                erro='Ingresso sem pagamento ou de compra cancelada.'
            elif s.id!=sessao_id:
                erro='O ingresso pertence a outra sessão.'
            elif s.status!='programada':
                erro='Esta sessão foi cancelada.'
            elif i.utilizado_em:
                erro=f'Ingresso já utilizado em {i.utilizado_em:%d/%m/%Y às %H:%M:%S}.'
            elif agora<s.inicio-timedelta(minutes=MINUTOS_ANTECEDENCIA_ENTRADA) or agora>=s.fim:
                erro='Entrada fora do horário: de 30 minutos antes do início até o término da sessão.'
            elif self.repo.marcar_utilizado(i.id,operador_id,agora,con)!=1:
                erro='Ingresso já utilizado.'
            self.repo.auditar('validacao_recusada' if erro else 'validar','ingresso',i.id if i else None,
                              erro or f'Entrada autorizada na sessão {s.id}.',operador_id,origem,con)
            if not erro:
                i.utilizado_em=agora
                i.operador_id=operador_id
        if erro:
            raise ErroDeRegra(erro)
        return i,s


class ServicoRelatorio:
    def __init__(self, repo):
        self.repo=repo

    def ocupacao(self, inicio, fim, sala_id=None, sessao_id=None):
        if fim<inicio:
            raise ErroDeRegra('A data final deve ser igual ou posterior à inicial.')
        if (fim-inicio).days>366:
            raise ErroDeRegra('Consulte um período de até 367 dias.')
        linhas=self.repo.relatorio_ocupacao(inicio,fim,sala_id,sessao_id)
        # Sessões canceladas são mostradas, mas não entram na capacidade ofertada.
        ofertadas=[r for r in linhas if r['status']=='programada']
        total={'capacidade':sum(r['capacidade'] for r in ofertadas),
               'vendidos':sum(r['vendidos'] for r in ofertadas),
               'entradas':sum(r['entradas'] for r in ofertadas),
               'receita':dinheiro(sum(r['receita'] for r in ofertadas))}
        total['ocupacao']=round(100*total['vendidos']/total['capacidade'],2) if total['capacidade'] else 0
        return linhas,total
