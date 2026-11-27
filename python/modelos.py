"""Classes do domínio do CineFlow.

Cada classe aqui corresponde a uma do diagrama de classes e a uma tabela do
banco. São classes de dados simples: guardam os campos e as poucas regras que
dependem só do próprio objeto.
"""
from dataclasses import dataclass
from datetime import datetime, date
import secrets

from werkzeug.security import check_password_hash


@dataclass
class Usuario:
    id: int
    nome: str
    email: str
    senha_hash: str
    perfil: str          # gerente | atendente | portaria
    ativo: bool

    def verificar_senha(self, senha: str) -> bool:
        return check_password_hash(self.senha_hash, senha)

    def eh_gerente(self) -> bool:
        return self.perfil == 'gerente'


@dataclass
class Filme:
    id: int
    titulo: str
    genero: str
    duracao_min: int
    classificacao: str
    licenca_inicio: date
    licenca_fim: date
    ativo: bool

    def licenca_cobre(self, dia: date) -> bool:
        """O filme só pode ser programado dentro do período de licença."""
        return self.licenca_inicio <= dia <= self.licenca_fim


@dataclass
class Sala:
    id: int
    nome: str
    fileiras: int
    assentos_por_fileira: int
    ativa: bool
    situacao: str = 'ativa'
    suporta_3d: bool = False
    manutencao_ate: datetime | None = None
    capacidade_real: int | None = None

    def capacidade(self) -> int:
        return (self.capacidade_real if self.capacidade_real is not None
                else self.fileiras * self.assentos_por_fileira)


@dataclass
class Assento:
    id: int
    sala_id: int
    fileira: str
    numero: int
    tipo: str = 'padrao'  # padrao | acessivel | corredor

    def codigo(self) -> str:
        return f'{self.fileira}{self.numero}'


@dataclass
class Sessao:
    id: int
    filme_id: int
    sala_id: int
    inicio: datetime
    fim: datetime
    formato: str         # 2D | 3D
    preco_inteira: float
    status: str          # programada | cancelada
    # preenchidos pelo repositório, para a tela não precisar buscar de novo
    filme_titulo: str = ''
    sala_nome: str = ''
    preco_base: float = 0.0
    desconto_percentual: float = 0.0
    promocao_nome: str = ''
    idioma: str = 'dublado'

    def preco_meia(self) -> float:
        """Neste protótipo, a meia é 50% da inteira vigente da sessão."""
        return dinheiro(self.preco_inteira / 2)


@dataclass
class SessaoAssento:
    id: int
    sessao_id: int
    assento_id: int
    status: str                      # livre | bloqueado | ocupado
    bloqueado_ate: datetime | None
    codigo: str = ''                 # vem do assento, para desenhar o mapa
    tipo: str = 'padrao'             # cópia do tipo na programação
    reserva_compra_id: int | None = None

    def disponivel(self, agora: datetime) -> bool:
        """Livre, ou bloqueado por alguém que deixou o prazo vencer."""
        if self.tipo == 'corredor':
            return False
        if self.status == 'livre':
            return True
        if self.status == 'bloqueado' and self.bloqueado_ate and self.bloqueado_ate <= agora:
            return True
        return False


@dataclass
class Compra:
    id: int
    sessao_id: int
    cliente_nome: str
    total: float
    status: str          # aberta | paga | cancelada
    criada_em: datetime
    token_acesso: str = ''
    cancelada_em: datetime | None = None
    motivo_cancelamento: str = ''


@dataclass
class Ingresso:
    id: int
    compra_id: int
    sessao_assento_id: int
    tipo: str            # inteira | meia
    valor: float
    codigo: str
    utilizado_em: datetime | None = None
    operador_id: int | None = None

    @staticmethod
    def gerar_codigo() -> str:
        """Código único do ingresso, conferido na entrada da sala."""
        return secrets.token_hex(8).upper()


@dataclass
class Pagamento:
    id: int
    compra_id: int
    valor: float
    status: str          # pendente | aprovado | recusado
    transacao_id: str
    criada_em: datetime | None = None
    estorno_de: int | None = None

    def autorizar(self) -> bool:
        """Gateway simulado: aprova, menos quando o valor termina em centavos
        .99, que usamos para demonstrar a recusa."""
        aprovado = round(self.valor % 1, 2) != 0.99
        self.status = 'aprovado' if aprovado else 'recusado'
        self.transacao_id = secrets.token_hex(6).upper() if aprovado else ''
        return aprovado


@dataclass
class Promocao:
    id: int
    nome: str
    percentual: float
    inicio: date
    fim: date
    dia_semana: int | None = None  # 0 = segunda; None = todos os dias
    ativa: bool = True

    def aplica(self, dia: date) -> bool:
        return (self.ativa and self.inicio <= dia <= self.fim
                and (self.dia_semana is None or self.dia_semana == dia.weekday()))


@dataclass
class Auditoria:
    id: int
    usuario_id: int | None
    acao: str
    entidade: str
    entidade_id: int | None
    detalhes: str
    criada_em: datetime
    origem: str = ''
    usuario_nome: str = ''


def dinheiro(valor) -> float:
    """Arredondamento monetário em centavos, inclusive no desconto e na meia."""
    from decimal import Decimal, ROUND_HALF_UP
    return float(Decimal(str(valor)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))
