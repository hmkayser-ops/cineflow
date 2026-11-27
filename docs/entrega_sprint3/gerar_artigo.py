"""Gera o artigo final. Dependências de documentação: reportlab e Pillow.

Uso: python docs/entrega_sprint3/gerar_artigo.py [caminho_do_pdf]
Os textos e as figuras são mantidos no repositório para permitir revisões.
"""
import json
import re
import sys
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Frame, PageTemplate, Paragraph, Spacer,
    PageBreak, NextPageTemplate, Table, TableStyle, Image, KeepTogether)
from reportlab.platypus.tableofcontents import TableOfContents

ROOT=Path(__file__).resolve().parents[2]
DOCS=Path(__file__).parent
DIAGRAMAS=ROOT/'python'/'docs'/'diagramas'
TELAS=ROOT/'python'/'docs'/'telas'
SAIDA=Path(sys.argv[1]) if len(sys.argv)>1 else DOCS/'CineFlow_Sprint3_final.pdf'
SAIDA.parent.mkdir(parents=True,exist_ok=True)
try:
    fontes=Path('C:/Windows/Fonts')
    pdfmetrics.registerFont(TTFont('ArialCF',str(fontes/'arial.ttf')))
    pdfmetrics.registerFont(TTFont('ArialCF-Bold',str(fontes/'arialbd.ttf')))
    pdfmetrics.registerFont(TTFont('ArialCF-Italic',str(fontes/'ariali.ttf')))
    pdfmetrics.registerFontFamily('ArialCF',normal='ArialCF',bold='ArialCF-Bold',italic='ArialCF-Italic')
    F='ArialCF'
except (OSError,ValueError):
    F='Helvetica'

styles=getSampleStyleSheet()
styles.add(ParagraphStyle(name='CFBody',fontName=F,fontSize=10.4,leading=14.8,alignment=TA_JUSTIFY,
                          spaceAfter=7,splitLongWords=True))
styles.add(ParagraphStyle(name='CFSmall',parent=styles['CFBody'],fontSize=9,leading=12,alignment=TA_LEFT,spaceAfter=5))
styles.add(ParagraphStyle(name='CFH1',fontName=F+'-Bold',fontSize=14,leading=19,spaceAfter=12,keepWithNext=True))
styles.add(ParagraphStyle(name='CFH2',fontName=F+'-Bold',fontSize=11.5,leading=15.5,spaceBefore=9,spaceAfter=7,keepWithNext=True))
styles.add(ParagraphStyle(name='CFH3',fontName=F+'-Bold',fontSize=10.4,leading=14,spaceBefore=6,spaceAfter=3,keepWithNext=True))
styles.add(ParagraphStyle(name='CFList',parent=styles['CFBody'],leftIndent=14,firstLineIndent=-12,spaceAfter=4))
styles.add(ParagraphStyle(name='CFCaption',parent=styles['CFSmall'],fontSize=9.2,leading=12,spaceAfter=5))
styles.add(ParagraphStyle(name='CFTableCaption',parent=styles['CFCaption'],keepWithNext=True))
styles.add(ParagraphStyle(name='CFCell',fontName=F,fontSize=8.7,leading=11.7,spaceAfter=0,splitLongWords=True))
styles.add(ParagraphStyle(name='CFCellHead',parent=styles['CFCell'],fontName=F+'-Bold'))
styles.add(ParagraphStyle(name='CFCover',fontName=F,fontSize=12,leading=19,alignment=TA_CENTER,spaceAfter=10))
styles.add(ParagraphStyle(name='CFCoverTitle',parent=styles['CFCover'],fontName=F+'-Bold',fontSize=22,leading=29))
styles.add(ParagraphStyle(name='CFTOC0',fontName=F,fontSize=10.5,leading=17,spaceBefore=5))
styles.add(ParagraphStyle(name='CFTOC1',fontName=F,fontSize=8.8,leading=11.5,leftIndent=14,spaceBefore=1))

def texto(s):
    return escape(str(s)).replace('\n','<br/>')

def p(s,style='CFBody'):
    return Paragraph(texto(s),styles[style])

STORY=[]
FONTES_TEXTO=[]
FIGURAS=[]
TABELAS=[]
P= A4
L= landscape(A4)
M=52

def nova_pagina(tipo='Portrait'):
    STORY.extend([NextPageTemplate(tipo),PageBreak()])

def h1(s,nova=True):
    if nova: nova_pagina()
    STORY.append(p(s,'CFH1')); FONTES_TEXTO.append(s)

def h2(s):
    STORY.append(p(s,'CFH2')); FONTES_TEXTO.append(s)

def par(s):
    STORY.append(p(s)); FONTES_TEXTO.append(s)

def lista(itens,numerada=False):
    for i,s in enumerate(itens,1):
        prefixo=f'{i}. ' if numerada else '- '
        STORY.append(p(prefixo+s,'CFList')); FONTES_TEXTO.append(prefixo+s)

def tabela(titulo,cabecalho,linhas,larguras):
    numero=len(TABELAS)+1
    legenda=f'Tabela {numero} - {titulo}'
    TABELAS.append(legenda)
    STORY.append(p(legenda,'CFTableCaption'))
    dados=[[p(c,'CFCellHead') for c in cabecalho]]+[[p(c,'CFCell') for c in linha] for linha in linhas]
    t=Table(dados,colWidths=larguras,repeatRows=1,hAlign='LEFT')
    t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#e9e7e4')),
                           ('GRID',(0,0),(-1,-1),0.45,colors.HexColor('#bdbab5')),
                           ('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),6),
                           ('RIGHTPADDING',(0,0),(-1,-1),6),('TOPPADDING',(0,0),(-1,-1),6),
                           ('BOTTOMPADDING',(0,0),(-1,-1),6)]))
    STORY.extend([t,Spacer(1,9)])
    FONTES_TEXTO.append(legenda+'\n'+' | '.join(cabecalho))
    FONTES_TEXTO.extend(' | '.join(map(str,r)) for r in linhas)

def imagem_ajustada(caminho,maxw,maxh):
    with PILImage.open(caminho) as im:
        w,h=im.size
    razao=min(maxw/w,maxh/h)
    return Image(str(caminho),width=w*razao,height=h*razao,hAlign='CENTER')

def prancha(titulo,arquivo,legenda,land=False,fonte='Elaboração do grupo, conforme o código da Sprint 3.'):
    nova_pagina('Landscape' if land else 'Portrait')
    largura,altura=L if land else P
    maxw=largura-2*M-12
    maxh=altura-2*M-12
    numero=len(FIGURAS)+1
    caption=f'Figura {numero} - {legenda}'
    FIGURAS.append(caption)
    cab=p(titulo,'CFH2'); leg=p(caption,'CFCaption'); rod=p('Fonte: '+fonte,'CFSmall')
    alturas=sum(o.wrap(maxw,2000)[1] for o in [cab,leg,rod])+44
    im=imagem_ajustada(arquivo,maxw,maxh-alturas)
    STORY.extend([cab,Spacer(1,3),im,Spacer(1,9),leg,rod])
    FONTES_TEXTO.extend([titulo,caption,'Fonte: '+fonte])

def campo(rotulo,s):
    STORY.append(Paragraph('<b>'+texto(rotulo)+':</b> '+texto(s),styles['CFBody']))
    FONTES_TEXTO.append(rotulo+': '+s)

CASOS=[
dict(nome='Autenticar usuário',rf='RF01',descricao='Permite que um funcionário entre com e-mail e senha e utilize as funções do seu perfil.',
 ator='Gerente do Cinema, Atendente de Bilheteria ou Operador de Portaria.',
 basico=['O funcionário abre a tela Entrar e informa suas credenciais.',
         'O sistema normaliza o e-mail e consulta as falhas recentes para o mesmo e-mail e endereço de origem.',
         'O sistema confere a senha pelo hash e verifica se a conta está ativa.',
         'O sistema limpa as falhas da chave, registra o login e confirma a transação.',
         'A camada web limpa a sessão anterior, registra o usuário e gera um novo token de formulário.',
         'O gerente e o atendente são enviados à programação; a portaria abre a validação de ingressos.'],
 alternativos=['FA1 - Credenciais incorretas ou conta inativa: registra a falha e apresenta mensagem genérica, sem confirmar a existência do e-mail.',
               'FA2 - Cinco falhas em um minuto: novas tentativas são recusadas e a tela informa os segundos restantes. A janela é renovada pela passagem do tempo, sem bloquear outros endereços de origem.',
               'FA3 - Acesso a outra área: o perfil é conferido no servidor e o acesso é negado com HTTP 403.',
               'FA4 - Sair: um formulário POST registra o logout e limpa a sessão. Uma conta desativada perde acesso na próxima requisição.'],
 especiais='Senhas em hash pelo Werkzeug; formulários com CSRF; cookie HttpOnly e SameSite=Lax; chave da aplicação gerada localmente e preservada entre inicializações.',
 previas='Funcionário cadastrado e ativo.',posteriores='Sessão autenticada e registro de auditoria do login. Falhas de credenciais também são auditadas.',
 extensoes='Nenhum. A autenticação é uma sessão de trabalho, não uma inclusão repetida a cada operação.'),
dict(nome='Cadastrar filme',rf='RF02',descricao='Mantém o catálogo necessário à programação: título, gênero, duração, classificação e licença de exibição.',
 ator='Gerente do Cinema.',basico=['O gerente abre Filmes e escolhe cadastrar.',
 'O gerente informa título, gênero, duração em minutos, classificação e datas de início e fim da licença.',
 'O sistema confere título, duração, classificação, período e duplicidade de título.',
 'O sistema grava o filme ativo e a auditoria na mesma transação.',
 'A lista de filmes é atualizada e o registro pode ser usado na programação.'],
 alternativos=['FA1 - Dados inválidos ou título duplicado: o cadastro é recusado e a tela mostra o motivo.',
 'FA2 - Editar: o gerente abre o formulário preenchido, altera os dados e salva com as mesmas validações.',
 'FA3 - Excluir: se não há sessão vinculada, o registro é removido; caso contrário, o filme é desativado para preservar o histórico.',
 'FA4 - Buscar: a lista aceita pesquisa por título ou gênero.'],
 especiais='Duração de 1 a 600 minutos. Alterar o filme não recalcula os horários já gravados nas sessões existentes.',
 previas='Gerente autenticado.',posteriores='Catálogo atualizado e operação auditada.',extensoes='Nenhum.'),
dict(nome='Cadastrar sala e definir planta',rf='RF03',descricao='Registra a sala e define posições padrão, acessíveis e de corredor.',
 ator='Gerente do Cinema.',basico=['O gerente informa nome, quantidade de fileiras e assentos por fileira, situação e suporte a 3D.',
 'Se a sala estiver em manutenção, informa a previsão de liberação.',
 'O sistema valida os dados e cria sala e posições A1, A2, B1 etc. na mesma transação.',
 'O sistema abre o editor da planta, com todas as posições inicialmente padrão.',
 'O gerente escolhe o tipo de cada posição e salva. Este passo inclui Definir planta.',
 'O sistema verifica os tipos, a presença de assentos e a ausência de sessões futuras, grava a planta e a auditoria.',
 'A capacidade exibida corresponde às posições que não são corredor.'],
 alternativos=['FA1 - Nome repetido ou dimensões fora do limite: cadastro recusado. São permitidas 1 a 26 fileiras e 1 a 40 posições por fileira.',
 'FA2 - Todas as posições como corredor: a planta não é gravada.',
 'FA3 - Sessão futura programada na sala: alterações da planta são impedidas.',
 'FA4 - Alterar situação ou suporte a 3D: o gerente salva a configuração da sala. As sessões já existentes devem ser conferidas pela gerência.'],
 especiais='O tipo de cada posição é copiado para o mapa da sessão. A dimensão da sala fica fixa após o cadastro; outra dimensão requer nova sala.',
 previas='Gerente autenticado e nome de sala disponível.',posteriores='Sala e planta registradas; capacidade calculada sem corredores; auditoria gravada.',
 extensoes='Definir planta é uma inclusão obrigatória, e não uma extensão opcional.'),
dict(nome='Programar sessão',rf='RF04 e RF12',descricao='Agenda um filme numa sala, calcula o término, aplica uma promoção opcional e libera o mapa para venda.',
 ator='Gerente do Cinema.',basico=['O gerente seleciona filme ativo, sala, início, formato 2D ou 3D e idioma dublado ou legendado.',
 'O gerente informa a inteira base ou mantém o preço padrão do formato. Pode selecionar uma promoção.',
 'Em uma transação, o sistema relê filme e sala e verifica licença, situação, equipamento 3D e data futura.',
 'O sistema calcula o término: início + trailers + duração do filme + limpeza.',
 'O sistema confere a disponibilidade da sala durante todo o período.',
 'Se há promoção selecionada, verifica sua vigência e dia da semana e calcula a inteira final. A meia é metade desse valor.',
 'O sistema grava sessão, preços e identificação da promoção, copia a planta para o mapa, registra auditoria e confirma a transação.'],
 alternativos=['FA1 - Sobreposição: informa o período ocupado e orienta tentar após o término da sessão conflitante.',
 'FA2 - Filme inativo ou sem licença: não programa.',
 'FA3 - Sala inativa, em manutenção no horário ou sem equipamento 3D para o formato escolhido: não programa.',
 'FA4 - Início passado, formato, idioma, preço ou promoção inválidos: informa o motivo e não grava.'],
 especiais='Inteira base positiva, até R$ 10.000,00. Padrão: 2D R$ 30,00 e 3D R$ 38,00. Verificação de conflito e gravação ocorrem sob o mesmo BEGIN IMMEDIATE. Programação individual, sem lote automático.',
 previas='Gerente autenticado; filme e sala válidos; pelo menos um assento na planta.',posteriores='Sessão programada, mapa criado, valores preservados e auditoria gravada.',
 extensoes='Aplicar política promocional estende a programação quando uma promoção é selecionada. Verificar disponibilidade é uma inclusão obrigatória.'),
dict(nome='Cancelar sessão',rf='Apoio ao RF04',descricao='Retira uma sessão futura da programação e libera o intervalo da sala.',
 ator='Gerente do Cinema.',basico=['O gerente abre Sessões e escolhe Cancelar sessão.',
 'O gerente informa o motivo e confirma.',
 'Em uma transação, o sistema relê a sessão e verifica início, situação e compras vinculadas.',
 'As compras abertas são canceladas e suas reservas são liberadas.',
 'O sistema marca a sessão como cancelada, grava a auditoria e confirma.'],
 alternativos=['FA1 - Há compra paga: o cancelamento é bloqueado. O gerente deve cancelar e estornar as compras primeiro, respeitando as regras de RF09.',
 'FA2 - Sessão iniciada, inexistente ou já cancelada: informa a impossibilidade.',
 'FA3 - Motivo vazio: a operação não é aceita.'],
 especiais='Sessões canceladas não entram na programação pública nem no total de capacidade ofertada do relatório.',
 previas='Gerente autenticado e sessão futura programada.',posteriores='Sessão cancelada e horário disponível para nova programação; histórico preservado.',extensoes='Nenhum.'),
dict(nome='Consultar programação',rf='RF05',descricao='Mostra as sessões por data, filme e sala e permite abrir o mapa de compra.',
 ator='Cliente ou Atendente de Bilheteria. A consulta é pública.',
 basico=['O ator abre a programação e o sistema assume a data atual.',
 'O sistema cancela reservas vencidas e libera seus assentos.',
 'O ator pode filtrar data, filme e sala ou navegar para o dia anterior e o seguinte.',
 'O sistema lista sessões programadas, horário, filme, sala, formato, idioma, inteira, meia e lugares livres.',
 'Quando há promoção, seu nome e percentual são apresentados.',
 'O ator seleciona Comprar para abrir o mapa de uma sessão futura com disponibilidade.'],
 alternativos=['FA1 - Nenhuma sessão: mostra mensagem para os filtros informados.',
 'FA2 - Esgotada: informa a indisponibilidade de assentos.',
 'FA3 - Sessão iniciada: a programação pode exibi-la para consulta, mas a venda está encerrada.',
 'FA4 - Filtro inválido: informa o problema e retorna à programação.'],
 especiais='Sessões canceladas ficam fora da lista pública. A expiração é verificada nas requisições, sem processo de segundo plano.',
 previas='Nenhuma autenticação necessária.',posteriores='Programação consultada ou mapa aberto.',extensoes='Nenhum.'),
dict(nome='Comprar ingresso',rf='RF06',descricao='Reserva os lugares escolhidos e conduz o cliente à definição de meia-entrada e ao pagamento.',
 ator='Cliente ou Atendente de Bilheteria.',
 basico=['O ator abre o mapa de uma sessão futura.',
 'Escolhe um ou mais assentos disponíveis e informa o nome do cliente.',
 'Em uma transação, o sistema relê a sessão e os lugares, verifica o tipo e a disponibilidade e rejeita posições repetidas.',
 'O sistema cria a compra aberta com uma chave privada aleatória e bloqueia os lugares por até 10 minutos, associando-os à compra.',
 'Um item de ingresso é registrado por assento, inicialmente como inteira. Os códigos só são utilizáveis após pagamento.',
 'O sistema apresenta a página privada da compra, onde o ator pode declarar meia-entrada e confirmar o pagamento.',
 'Após aprovação, a compra fica paga e os assentos ocupados; os ingressos são exibidos para apresentação na portaria.'],
 alternativos=['FA1 - Lugar tomado por outra compra ou posição de corredor: informa os lugares indisponíveis e solicita nova escolha.',
 'FA2 - Nenhum assento, posição de outra sessão ou nome vazio: a compra não é aberta.',
 'FA3 - Prazo vencido: os assentos são liberados e o pagamento recusado; é preciso iniciar uma nova reserva.',
 'FA4 - Sessão iniciada ou cancelada: não permite nova compra.',
 'FA5 - Gateway recusa: registra a tentativa e mantém apenas o prazo original da reserva.'],
 especiais='O cliente não cria conta: acessa a compra pela chave privada no endereço. Gerente e atendente podem localizá-la por número ou código de ingresso. Somente o nome do cliente é solicitado.',
 previas='Sessão programada, futura e com pelo menos um assento livre.',posteriores='Compra paga com um ingresso por assento, ou compra aberta enquanto sua reserva permanece válida.',
 extensoes='Selecionar assentos e Efetuar pagamento são inclusões. Aplicar meia-entrada é extensão quando declarada. A promoção já integra o preço gravado da sessão.'),
dict(nome='Aplicar meia-entrada',rf='RF07',descricao='Define os ingressos que utilizarão o valor de meia-entrada e recalcula o total da compra.',
 ator='Cliente ou Atendente de Bilheteria.',
 basico=['O ator abre a compra ainda reservada.',
 'Marca quais ingressos são meia-entrada e escolhe Recalcular total.',
 'O sistema relê a compra e confirma que a reserva está vigente e pertence à própria compra.',
 'O sistema grava o tipo e o valor de cada ingresso, mantendo inteira para os demais.',
 'A soma dos ingressos é gravada como novo total e apresentada na tela.'],
 alternativos=['FA1 - Ingresso de outra compra: recusa a alteração.',
 'FA2 - Compra paga, cancelada ou expirada: não permite modificar os valores.',
 'FA3 - Retirada da marcação: o ingresso retorna ao valor de inteira da sessão.'],
 especiais='A meia é 50% da inteira vigente da sessão, inclusive quando promocional, com arredondamento em centavos. O sistema registra a declaração; a conferência do comprovante é realizada pela equipe na entrada.',
 previas='Compra aberta com reserva vigente.',posteriores='Tipos dos ingressos e total atualizados sem alterar o prazo de bloqueio.',
 extensoes='Estende Comprar ingresso no momento de definição dos tipos de ingresso.'),
dict(nome='Efetuar pagamento',rf='RF08',descricao='Simula a autorização financeira e confirma a venda de forma consistente com a reserva.',
 ator='Cliente ou Atendente de Bilheteria; Gateway de Pagamento como ator de apoio simulado.',
 basico=['O ator confirma Pagar na página da compra.',
 'O sistema relê compra, sessão, itens e reservas dentro de uma transação.',
 'O sistema confere se a compra continua aberta e se todos os lugares seguem reservados por ela dentro do prazo.',
 'O objeto Pagamento executa a autorização simulada e recebe um identificador de transação quando aprovado.',
 'O sistema registra a tentativa, confirma a compra e ocupa os lugares se houver aprovação.',
 'O sistema grava a auditoria, confirma a transação e mostra o resultado.'],
 alternativos=['FA1 - Valor terminado em ,99: o gateway recusa propositalmente, sem ocupar assentos ou emitir ingresso utilizável.',
 'FA2 - Compra já paga ou cancelada: não gera nova aprovação.',
 'FA3 - Reserva expirada ou pertencente a outra compra: impede a confirmação.'],
 especiais='A autorização é local e imediata. Não há coleta de cartão, CPF ou dados de pagamento real. As tentativas recusadas são preservadas.',
 previas='Compra aberta, sessão futura e reserva válida.',posteriores='Compra paga e lugares ocupados, ou tentativa recusada com compra ainda aberta no prazo original.',
 extensoes='É inclusão de Comprar ingresso. O estorno pertence ao cancelamento, não à autorização inicial.'),
dict(nome='Cancelar compra',rf='RF09',descricao='Cancela integralmente uma compra, libera os assentos e registra estorno simulado quando houve aprovação.',
 ator='Cliente, Atendente de Bilheteria ou Gerente do Cinema.',
 basico=['O cliente abre a página com a chave privada, ou o funcionário localiza a compra pelo número ou pelo código de um ingresso.',
 'O ator informa o motivo e confirma o cancelamento.',
 'Em uma transação, o sistema relê compra, sessão e ingressos e confere se a sessão ainda não iniciou e nenhum ingresso foi usado.',
 'Se a compra estiver paga, localiza a aprovação e cria um novo registro de estorno, ligado ao pagamento original.',
 'O sistema marca a compra cancelada com motivo e data e libera os lugares que pertencem à compra.',
 'O sistema grava a auditoria e confirma todas as alterações juntas.',
 'A página mostra a situação cancelada e conserva o histórico de aprovação e estorno.'],
 alternativos=['FA1 - Já cancelada: informa a situação existente e não repete estorno ou liberação.',
 'FA2 - Compra aberta sem aprovação: cancela a reserva sem criar estorno.',
 'FA3 - Sessão iniciada ou algum ingresso utilizado: recusa o cancelamento.',
 'FA4 - Motivo vazio, compra inexistente ou chave incorreta: não realiza a operação.',
 'FA5 - Histórico de aprovação inconsistente: bloqueia a operação e orienta a conferência pela gerência.'],
 especiais='Cancelamento da compra inteira, sem cancelamento parcial de assentos. O pagamento aprovado não é sobrescrito. Há índice que impede mais de um estorno para a mesma aprovação.',
 previas='Acesso autorizado à compra; sessão futura e nenhum ingresso utilizado.',posteriores='Compra cancelada, códigos inválidos para entrada, assentos disponíveis e estorno simulado registrado quando aplicável.',
 extensoes='Estornar pagamento estende Cancelar compra sob a condição de compra paga.'),
dict(nome='Validar ingresso na entrada',rf='RF10',descricao='Autoriza uma única entrada por ingresso e registra o funcionário responsável.',
 ator='Operador de Portaria ou Gerente do Cinema.',
 basico=['O operador abre Portaria, seleciona a sessão e digita o código do ingresso.',
 'O sistema confere o perfil e abre uma transação.',
 'O sistema localiza ingresso, compra e sessão e verifica pagamento, situação da sessão e correspondência com a sessão selecionada.',
 'O sistema verifica se o ingresso ainda não foi usado e se está dentro da janela de entrada.',
 'O sistema grava data, hora e operador com atualização condicionada a ingresso ainda não utilizado.',
 'O sistema registra a auditoria e confirma a transação.',
 'A tela mostra Entrada autorizada e o assento. A equipe pode conferir o comprovante de meia-entrada quando necessário.'],
 alternativos=['FA1 - Código inexistente: recusa e audita a tentativa.',
 'FA2 - Compra aberta ou cancelada, ou sessão cancelada: recusa.',
 'FA3 - Outra sessão selecionada: informa a divergência, sem consumir o ingresso.',
 'FA4 - Já utilizado: informa data e hora do primeiro uso e recusa a reutilização.',
 'FA5 - Fora da janela de entrada: recusa. O período vai de 30 minutos antes do início até antes do término da sessão.'],
 especiais='Validação e auditoria usam a mesma transação. Duas leituras simultâneas do mesmo ingresso autorizam uma só entrada. A recusa é gravada antes de retornar o erro à tela.',
 previas='Funcionário ativo com perfil portaria ou gerente; código apresentado e sessão selecionada.',posteriores='Ingresso utilizado e entrada auditada, ou recusa auditada sem modificar sua utilização.',extensoes='Nenhum.'),
dict(nome='Emitir relatório de ocupação',rf='RF11',descricao='Consulta ocupação comercial, entradas validadas e receita por sessão, sala e período.',
 ator='Gerente do Cinema.',
 basico=['O gerente abre Ocupação e informa as datas inicial e final.',
 'Se desejar, seleciona sala e sessão. O sistema valida o período.',
 'O repositório retorna uma linha por sessão, incluindo sessões sem vendas.',
 'O sistema conta a capacidade do mapa sem corredores, os ingressos de compras pagas e os ingressos já validados.',
 'O sistema soma os valores dos ingressos de compras pagas e calcula a ocupação de cada sessão.',
 'O sistema apresenta totais de capacidade ofertada, vendas, entradas, receita e ocupação ponderada.',
 'O gerente pode exportar os mesmos dados em CSV; a exportação é auditada.'],
 alternativos=['FA1 - Datas invertidas, inválidas ou intervalo superior a 367 dias: solicita correção.',
 'FA2 - Nenhuma sessão nos filtros: apresenta mensagem e totais zerados.',
 'FA3 - Sessão cancelada: aparece para conferência, mas não integra a capacidade ofertada do total.',
 'FA4 - Reservas ou compras canceladas: não entram nos ingressos vendidos nem na receita atual.'],
 especiais='Ocupação = vendidos / capacidade × 100. A ocupação total usa a soma de vendas dividida pela soma de capacidades, não a média simples dos percentuais. CSV em UTF-8, separado por ponto e vírgula.',
 previas='Gerente autenticado.',posteriores='Relatório exibido ou arquivo CSV gerado com os filtros solicitados.',extensoes='Nenhum.'),
dict(nome='Aplicar política promocional',rf='RF12',descricao='Define uma promoção percentual e aplica seus valores à programação de uma sessão elegível.',
 ator='Gerente do Cinema.',
 basico=['O gerente cadastra nome, percentual, início e fim da vigência e, opcionalmente, dia da semana.',
 'O sistema confere os dados e grava a promoção com auditoria.',
 'Ao programar uma sessão, o gerente seleciona uma promoção e confirma o preço base.',
 'O sistema verifica se a promoção está ativa e cobre a data e o dia da semana da sessão.',
 'O sistema aplica o desconto à inteira base e calcula a meia como metade da inteira final.',
 'A sessão guarda o preço base, o preço final, o nome e o percentual aplicados, preservando-os para as compras.'],
 alternativos=['FA1 - Percentual menor ou igual a zero, maior ou igual a 100, ou período invertido: o cadastro é recusado.',
 'FA2 - Promoção inexistente, inativa ou incompatível com a data: a programação é recusada.',
 'FA3 - Sem promoção selecionada: o preço final é a inteira base.',
 'FA4 - Desativar: impede novas aplicações; sessões já programadas mantêm os valores gravados.'],
 especiais='Uma promoção por sessão, sem acumular percentuais. Valores são arredondados em centavos. Exemplo: base R$ 30,00 e desconto de 20% resultam em inteira R$ 24,00 e meia R$ 12,00.',
 previas='Gerente autenticado; para aplicar, promoção válida na data da sessão.',posteriores='Promoção cadastrada ou sessão programada com preços promocionais preservados.',
 extensoes='Estende Programar sessão quando selecionada uma promoção vigente.'),
dict(nome='Gerenciar usuários',rf='Apoio ao RF01',descricao='Cadastra funcionários com um dos três perfis e permite ativar ou desativar contas.',
 ator='Gerente do Cinema.',
 basico=['O gerente abre Usuários e informa nome, e-mail, senha inicial e perfil.',
 'O sistema verifica campos, e-mail já utilizado, tamanho da senha e perfil permitido.',
 'O sistema gera o hash, cadastra a conta ativa e registra auditoria.',
 'Para alterar a disponibilidade de uma conta, o gerente escolhe Ativar ou Desativar.',
 'O sistema grava a situação e a auditoria. A conta desativada perde acesso na próxima requisição.'],
 alternativos=['FA1 - Dados inválidos ou e-mail duplicado: não cadastra.',
 'FA2 - Tentativa de desativar a própria conta ou o último gerente ativo: recusa.',
 'FA3 - Perfil sem permissão de gerência: acesso negado.'],
 especiais='Senha inicial de 8 a 128 caracteres. Não há edição de perfil nem recuperação de senha por e-mail nesta versão.',
 previas='Gerente autenticado.',posteriores='Conta cadastrada ou disponibilidade alterada com auditoria.',extensoes='Nenhum.'),
dict(nome='Consultar auditoria',rf='RNF05 e apoio à gerência',descricao='Permite conferir as operações e tentativas de validação registradas pelo sistema.',
 ator='Gerente do Cinema.',
 basico=['O gerente abre Auditoria.',
 'O sistema consulta os 200 registros mais recentes, em ordem decrescente.',
 'A tela apresenta data e hora, usuário, origem quando disponível, ação, entidade e detalhes.',
 'O gerente relaciona os identificadores da auditoria às compras, ingressos e sessões quando precisa conferir uma operação.'],
 alternativos=['FA1 - Sem registros: informa a ausência de eventos.',
 'FA2 - Perfil diferente de gerente: o acesso é negado.'],
 especiais='O limite é apenas da tela; o histórico completo permanece no banco. Não há exclusão de auditoria pela interface.',
 previas='Gerente autenticado.',posteriores='Eventos consultados sem alteração de seus dados.',extensoes='Nenhum.')
]

# Capa
STORY.extend([Spacer(1,34),p('UNIVERSIDADE LA SALLE (UNILASALLE)','CFCover'),
 p('Curso de Ciência da Computação\nLaboratório de Engenharia de Software','CFCover'),Spacer(1,76),
 p('CineFlow','CFCoverTitle'),p('Sistema de gestão de cinema','CFCover'),
 p('Projeto de Documentação e Implementação\nEntrega final - Sprint 3','CFCover'),Spacer(1,64),
 p('Henrique Marques Kayser\nRenan Pederiva Ferreira\nVinicius Martins','CFCover'),Spacer(1,68),
 p('Canoas, 27 de novembro de 2026\nEntrega prevista: 03 de dezembro de 2026','CFCover')])
nova_pagina()
STORY.append(p('Sumário','CFH1'))
toc=TableOfContents()
toc.levelStyles=[styles['CFTOC0'],styles['CFTOC1']]
STORY.append(toc)

h1('1. Visão geral do projeto')
par('O CineFlow é um sistema web para gerenciar a operação de um cinema. O fluxo começa no cadastro de filmes e salas, passa pela programação de sessões e pela venda com escolha de assento, e termina na validação do ingresso e na consulta da ocupação. O objetivo é evitar problemas concretos: duas vendas do mesmo lugar, sessões com horários sobrepostos, reutilização de ingresso e falta de dados para acompanhar as vendas.')
par('Esta versão consolida as Sprints 1, 2 e 3 e mantém a estrutura do trabalho anterior. Foram atualizados requisitos, casos de uso, diagramas de sequência, classes e atividades, além da implementação. A entrega utiliza a versão Python/Flask localizada na subpasta python do repositório, coerente com o artigo da Sprint 2. A implementação Laravel anterior foi preservada como histórico e não é iniciada pelos atalhos da entrega final.')
par('O escopo executável é um protótipo acadêmico de um complexo de cinema. A interface permanece simples, com formulários, tabelas e mapa de assentos em HTML e CSS. Não há aplicativo nativo, totem, cobrança real ou administração de várias unidades. O gateway e os estornos são simulados para permitir a demonstração sem serviços externos.')
h2('1.1 Atores')
tabela('Atores do sistema',['Ator','Responsabilidade'],[
 ['Cliente','Consulta a programação pública, reserva, paga e cancela a própria compra pela chave privada do endereço. Apresenta o código do ingresso na entrada.'],
 ['Atendente de Bilheteria','Utiliza a programação e a venda, localiza compras por número ou código e realiza cancelamentos autorizados.'],
 ['Operador de Portaria','Valida ingressos para a sessão selecionada. Não acessa os cadastros ou os relatórios gerenciais.'],
 ['Gerente do Cinema','Mantém filmes, salas, plantas, sessões, promoções e contas; cancela sessões e compras, consulta ocupação e auditoria e pode operar a portaria.'],
 ['Gateway de Pagamento','Ator de apoio representado por uma simulação local de autorização e estorno. Não há integração financeira real.']],[120,359])

h1('2. Gerenciamento do projeto (Scrum)')
h2('2.1 Papéis do grupo')
par('A divisão de papéis informada na Sprint 2 é mantida. Os três integrantes participam do desenvolvimento; os papéis organizam a priorização, o acompanhamento e a documentação.')
tabela('Papéis e responsabilidades',['Integrante','Papel','Responsabilidades'],[
 ['Henrique Marques Kayser','Product Owner e desenvolvedor','Priorizar o Product Backlog, conferir os requisitos e validar as entregas.'],
 ['Renan Pederiva Ferreira','Scrum Master e desenvolvedor','Acompanhar a sprint, organizar o quadro e tratar impedimentos de execução.'],
 ['Vinicius Martins','Desenvolvedor e documentação UML','Manter especificações e diagramas coerentes com a implementação e participar do desenvolvimento.']],[136,120,223])
h2('2.2 Ferramentas e acompanhamento')
tabela('Ferramentas do projeto',['Finalidade','Ferramenta ou material'],[
 ['Gerenciamento ágil','Trello, com Product Backlog e cartões de cada sprint.'],
 ['Versionamento','Git e repositório GitHub informado pelo grupo.'],
 ['Modelagem UML','Fontes PlantUML e imagens geradas na pasta python/docs/diagramas.'],
 ['Implementação','Python 3.10 ou superior, Flask 3.1.0, SQLite, Jinja2 e CSS próprio.'],
 ['Validação','unittest com bancos temporários; conferência do fluxo e das telas no navegador.']],[124,355])
par('Endereços informados na entrega anterior: Trello https://trello.com/b/UfDQUy2Y e GitHub https://github.com/hmkayser-ops/cineflow. O estado descrito neste artigo é o da implementação local validada em 27/11/2026. O fechamento de cartões, a publicação de commits e o envio ao LEX devem ser conferidos pelo grupo; esses serviços não foram alterados na revisão.')

h2('2.3 Product Backlog consolidado')
tabela('Distribuição dos requisitos por sprint',['ID','Funcionalidade','Sprint / data','Estado local'],[
 ['RF01','Autenticação com perfis','1 / 29/10','Implementado'],['RF02','Cadastrar, editar e excluir ou desativar filme','1 / 29/10','Implementado'],
 ['RF03','Cadastrar sala e definir planta','1 / 29/10','Implementado'],['RF04','Programar sessão e verificar conflitos','1 / 29/10','Implementado'],
 ['RF05','Consultar programação','2 / 12/11','Implementado'],['RF06','Comprar ingresso com reserva temporária','2 / 12/11','Implementado'],
 ['RF07','Aplicar meia-entrada','2 / 12/11','Implementado'],['RF08','Efetuar pagamento simulado','2 / 12/11','Implementado'],
 ['RF09','Cancelar compra com estorno e liberação','3 / 03/12','Implementado'],['RF10','Validar ingresso na entrada','3 / 03/12','Implementado'],
 ['RF11','Emitir relatório de ocupação','3 / 03/12','Implementado'],['RF12','Aplicar política promocional','3 / 03/12','Implementado']],[40,260,90,89])
h2('2.4 Incremento da Sprint 3 e critério de conclusão')
lista(['RF09 a RF12 funcionando nas telas e nas regras de negócio, sem remover as vendas e cadastros anteriores.',
 'Perfil de portaria, auditoria e limite de tentativas de login incorporados à versão Python.',
 'Correções de reserva expirada, posse da reserva, pagamento repetido e concorrência entre entrada e cancelamento.',
 'Requisitos, especificações e UML correspondentes ao código; capturas obtidas com a aplicação em execução.',
 'Testes automatizados e fluxo de navegador aprovados. O vídeo deve ser gravado com participação do grupo e enviado com os demais materiais.'])

h1('3. Requisitos e regras de negócio')
h2('3.1 Requisitos funcionais')
tabela('Requisitos funcionais atualizados',['ID','O sistema deve permitir...','Sprint'],[
 ['RF01','autenticar funcionários com e-mail e senha e aplicar os perfis gerente, atendente e portaria.','1 / apoio na 3'],
 ['RF02','cadastrar e editar filmes com duração, classificação e licença; excluir sem vínculo ou desativar quando houver sessões.','1'],
 ['RF03','cadastrar salas e definir planta com posições padrão, acessíveis e corredores, calculando a capacidade vendável.','1 / apoio na 3'],
 ['RF04','programar sessões futuras com filme, sala, formato e idioma, calcular término e impedir conflitos na sala.','1'],
 ['RF05','consultar sessões programadas por data, filme e sala, exibindo preços e lugares disponíveis.','2'],
 ['RF06','reservar lugares disponíveis por até 10 minutos e concluir a compra sem dupla venda.','2'],
 ['RF07','declarar meia-entrada por ingresso e recalcular o total antes do pagamento.','2'],
 ['RF08','simular autorização de pagamento e registrar tentativas aprovadas ou recusadas.','2'],
 ['RF09','cancelar compra antes do início e sem ingresso utilizado, liberar os lugares e registrar estorno simulado quando paga.','3'],
 ['RF10','validar ingresso pago para a sessão selecionada, registrar seu uso e impedir nova utilização.','3'],
 ['RF11','consultar ocupação por sessão, sala e período, distinguindo vendas de entradas, com exportação CSV.','3'],
 ['RF12','cadastrar promoção percentual por vigência e dia da semana e aplicá-la aos preços da sessão.','3']],[40,365,74])

h2('3.2 Requisitos não funcionais')
tabela('Requisitos não funcionais e evidências',['ID','Requisito','Atendimento e verificação'],[
 ['RNF01','Não vender o mesmo assento duas vezes na mesma sessão.','Transações BEGIN IMMEDIATE, releitura da disponibilidade e identificação da compra proprietária da reserva. Teste com duas reservas simultâneas.'],
 ['RNF02','Reserva temporária de no máximo 10 minutos.','Prazo gravado e conferido nas consultas e operações. Pagamento de reserva expirada é recusado, mesmo com um objeto antigo de compra.'],
 ['RNF03','Interface web utilizável em telas menores.','Formulários e menus se reorganizam; tabelas e mapas largos permitem rolagem própria. Conferência em 1200 × 900 e 390 × 844, sem transbordamento da página.'],
 ['RNF04','Proteger senhas e restringir acesso aos dados.','Hash pelo Werkzeug, três perfis, cinco falhas de login por e-mail e origem em um minuto, CSRF e chave privada da compra. Coleta do cliente limitada ao nome.'],
 ['RNF05','Registrar operações de sessão e validações de ingresso em auditoria.','Programação, cancelamento, validação aceita e recusada são auditados. Há também eventos de login, cadastros, compras e exportação.'],
 ['RNF06','Código único e ingresso não reutilizável.','Código aleatório de 16 caracteres hexadecimais com UNIQUE no banco. Data, hora e operador são gravados na validação; atualização condicional e transação impedem dupla entrada.']],[42,152,285])
par('Os controles de RNF04 são verificados no protótipo local. Retenção de dados, política de privacidade, infraestrutura com HTTPS e operação em produção não foram avaliadas nesta entrega. A expressão de atendimento refere-se aos controles implementados, sem declarar uma avaliação completa de conformidade com a LGPD.')

h2('3.3 Regras de negócio consolidadas')
tabela('Regras adotadas na implementação final',['Regra','Descrição'],[
 ['Horário da sala','Término = início + 15 min de trailers + duração do filme + 20 min de limpeza. Trailers e limpeza são configuráveis por variáveis de ambiente. Períodos que apenas encostam no término não se sobrepõem.'],
 ['Venda','Somente antes do início de sessão programada. Corredores não podem ser vendidos. Reserva de 10 minutos, sem renovação por troca de meia ou tentativa de pagamento.'],
 ['Preços','Uma promoção por sessão. Inteira final = preço base × (1 - percentual / 100). Meia = 50% da inteira final. Arredondamento monetário em centavos.'],
 ['Cancelamento','Integral, antes do início e sem nenhum ingresso utilizado. Compra paga gera um novo estorno; a aprovação original permanece no histórico.'],
 ['Entrada','Código deve existir, compra deve estar paga, sessão deve ser a selecionada e estar programada. A janela abre 30 minutos antes do início e termina no horário de término.'],
 ['Ocupação','Ingressos de compras pagas / capacidade vendável × 100. Reservas e compras canceladas não contam como vendas. Entradas são os ingressos pagos já utilizados.'],
 ['Histórico','Filmes vinculados são desativados. Mapas e tipos de assento são preservados por sessão; promoções são copiadas para os preços gravados.']],[100,379])
par('Exemplo de preço: uma sessão com inteira base de R$ 30,00 e promoção de 20% terá inteira final de R$ 24,00 e meia de R$ 12,00. Uma compra com uma inteira e uma meia soma R$ 36,00. Essa regra foi usada na demonstração e não pressupõe integração com um serviço externo de benefícios.')

h1('4. Diagrama de casos de uso')
par('O sistema é apresentado em dois recortes para manter o desenho legível: a base das Sprints 1 e 2 e as funcionalidades da Sprint 3 com os apoios gerenciais. Os atores e os nomes dos casos correspondem às especificações da seção 5.')
par('Selecionar assentos, Efetuar pagamento, Definir planta e Verificar disponibilidade são inclusões obrigatórias em seus fluxos. Aplicar meia-entrada e Aplicar política promocional são extensões condicionais. O estorno só estende o cancelamento quando a compra foi paga. O login permanece independente: o funcionário se autentica uma vez e executa várias operações na mesma sessão de trabalho.')
prancha('4.1 Casos de uso das Sprints 1 e 2',DIAGRAMAS/'00a_casos_base.png','Casos de uso da base do CineFlow.',land=True)
prancha('4.2 Casos de uso da Sprint 3 e apoios',DIAGRAMAS/'00b_casos_sprint3.png','Cancelamento, portaria, ocupação, promoções e apoios da gerência.')

h1('5. Especificação dos casos de uso')
par('As especificações abaixo descrevem a implementação final. As regras de cancelamento, janela de entrada e aplicação de promoção foram explicitadas para permitir uma demonstração reproduzível. Funcionalidades de versões anteriores que não fazem parte do protótipo executável, como programação em lote e alteração da dimensão de uma sala existente, são tratadas como limitações na seção 10, sem aparecer como já entregues.')
par('Cada caso de uso apresenta nome, breve descrição, ator principal, fluxo básico, alternativas, requisitos especiais, condições prévias e posteriores e pontos de extensão. As condições de acesso são conferidas no servidor, além da apresentação dos menus conforme o perfil.')

for numero,caso in enumerate(CASOS,1):
    nova_pagina()
    titulo=f'5.{numero} {caso["nome"]} ({caso["rf"]})'
    h2(titulo)
    campo('Nome',caso['nome'])
    campo('Breve descrição',caso['descricao'])
    campo('Ator principal',caso['ator'])
    STORY.append(p('Fluxo básico','CFH3')); lista(caso['basico'],True)
    STORY.append(p('Fluxos alternativos','CFH3')); lista(caso['alternativos'])
    campo('Requisitos especiais',caso['especiais'])
    campo('Condições prévias',caso['previas'])
    campo('Condições posteriores',caso['posteriores'])
    campo('Pontos de extensão',caso['extensoes'])

h1('6. Diagramas de sequência')
par('Os diagramas usam os nomes das classes e dos métodos do código Python. app.py identifica a camada de rotas Flask, não uma classe fictícia chamada App. Os serviços coordenam as regras e as transações; Repositorio concentra todo SQL. A autorização simulada pertence ao objeto Pagamento.')
par('BEGIN IMMEDIATE reserva a escrita no SQLite e serializa escritores do banco. Não é um bloqueio individual de linha como SELECT FOR UPDATE. A verificação que decide a operação e a gravação correspondente ocorrem na mesma transação. Quando há falha de regra, as alterações da operação são desfeitas. Na portaria e nas falhas de credenciais, a auditoria é confirmada antes do erro retornar à tela.')
for titulo,arquivo,legenda in [
 ('6.1 Autenticar usuário','02_seq_autenticar','Autenticação, tentativas e auditoria.'),
 ('6.2 Programar sessão','03_seq_programar_sessao','Programação sem conflito e aplicação opcional de promoção.'),
 ('6.3 Cadastrar sala e definir planta','06_seq_cadastrar_sala','Cadastro da sala e manutenção da planta.'),
 ('6.4 Comprar ingresso','04_seq_comprar_ingresso','Reserva, meia-entrada e pagamento simulado.'),
 ('6.5 Cancelar compra','08_seq_cancelar_compra','Cancelamento com preservação da aprovação e novo estorno.'),
 ('6.6 Validar ingresso','09_seq_validar_ingresso','Entrada única e auditoria de aceitação ou recusa.'),
 ('6.7 Emitir relatório de ocupação','10_seq_relatorio','Consulta agregada, totais e exportação.'),
 ('6.8 Aplicar política promocional','11_seq_promocao','Cadastro e aplicação da promoção na programação.')]:
    prancha(titulo,DIAGRAMAS/(arquivo+'.png'),legenda)

h1('7. Diagrama de classes')
par('O domínio possui onze classes principais: Usuario, Filme, Sala, Assento, Sessao, SessaoAssento, Compra, Ingresso, Pagamento, Promocao e Auditoria. A tabela de tentativas de login é apoio técnico da autenticação e não exige uma classe de domínio própria. Os diagramas são divididos em recortes de programação, vendas e serviços para permitir a leitura dos atributos e das relações.')
par('A composição indica partes do histórico de uma sala, sessão ou compra: a planta, o mapa, os ingressos e os pagamentos. Filme e sessão utilizam associação, pois o filme existe independentemente da sessão. O campo estorno_de relaciona o novo pagamento de estorno à aprovação original. A promoção não precisa permanecer ativa para preservar o preço: nome e percentual são copiados para a sessão no momento da programação.')
par('A camada web usa sete serviços: ServicoAutenticacao, ServicoCadastro, ServicoSessao, ServicoCompra, ServicoPortaria, ServicoPromocao e ServicoRelatorio. Consultas simples podem chamar Repositorio diretamente. Regras que envolvem validação e várias gravações passam pelo serviço, que entrega a mesma conexão aos métodos do repositório.')
for titulo,arquivo,legenda,land in [
 ('7.1 Domínio de programação','01a_classes_programacao','Filme, sala, planta, sessão e mapa.',True),
 ('7.2 Domínio de vendas e controle','01c_classes_vendas','Compra, ingresso, pagamento, usuário, promoção e auditoria.',False),
 ('7.3 Serviços de cadastro, sessão e compra','01b_classes_aplicacao','Rotas, serviços principais e acesso ao banco.',True),
 ('7.4 Serviços de autenticação e Sprint 3','01d_classes_apoio','Autenticação, promoções, portaria e ocupação.',True)]:
    prancha(titulo,DIAGRAMAS/(arquivo+'.png'),legenda,land)

h1('8. Diagramas de atividades')
par('A compra é apresentada em dois momentos, ligados pela página privada da reserva: seleção e bloqueio de assentos, seguidos de meia-entrada e pagamento. A separação mantém os fluxos e as decisões legíveis. As raias distinguem o ator do sistema. A promoção não é escolhida novamente na compra, pois já integra a inteira da sessão.')
par('Os novos diagramas da Sprint 3 detalham cancelamento e validação. No cancelamento, apenas compras pagas passam pelo estorno. Na portaria, qualquer verificação inválida leva à recusa auditada; somente a aprovação completa marca o ingresso como utilizado. Esses fluxos utilizam as mesmas regras descritas nos casos de uso e nos diagramas de sequência.')
for titulo,arquivo,legenda,land in [
 ('8.1 Comprar ingresso: reserva','05a_atividade_reservar','Escolha de lugares e abertura da reserva.',True),
 ('8.2 Comprar ingresso: pagamento','05b_atividade_pagar','Meia-entrada, conferência da reserva e autorização simulada.',True),
 ('8.3 Cancelar compra','12_atividades_cancelar_compra','Decisões do cancelamento e do estorno.',False),
 ('8.4 Validar ingresso na entrada','13_atividades_validar_ingresso','Verificações, uso único e registro de auditoria.',False)]:
    prancha(titulo,DIAGRAMAS/(arquivo+'.png'),legenda,land)

h1('9. Implementação e evidências')
h2('9.1 Tecnologias e execução')
tabela('Tecnologias da versão final',['Camada','Tecnologia'],[
 ['Aplicação','Python 3.10 ou superior com Flask 3.1.0.'],['Banco','SQLite, acessado pela biblioteca sqlite3 do Python.'],
 ['Interface','HTML com Jinja2 e CSS próprio, sem etapa de compilação do front-end.'],
 ['Segurança de senha','Werkzeug, dependência do Flask, para gerar e conferir o hash.'],
 ['Testes','unittest e bancos temporários; verificação adicional no navegador.'],
 ['Documentação','PlantUML para UML; geração do artigo em PDF com ReportLab.']],[120,359])
par('No Windows, o usuário executa iniciar.bat na pasta principal. No macOS ou Linux, executa sh iniciar.sh. Esses atalhos abrem a versão Python em http://127.0.0.1:5000. Na primeira execução é necessária internet para instalar o Flask no ambiente virtual. O banco de demonstração é criado apenas quando está vazio; um banco existente recebe a migração da Sprint 3 sem ser apagado.')
tabela('Usuários criados em um banco de demonstração vazio',['Perfil','E-mail','Senha'],[
 ['Gerente','gerente@cineflow.test','cineflow123'],['Atendente','atendente@cineflow.test','cineflow123'],
 ['Portaria','portaria@cineflow.test','cineflow123']],[100,259,120])
par('Em um banco da Sprint 2, o gerente deve cadastrar o operador pela tela Usuários. A atualização não insere novas contas de exemplo em um banco já utilizado. A chave da sessão é gerada em python/instance/chave_sessao ou pode ser fornecida por CINEFLOW_SECRET. CINEFLOW_TRAILERS e CINEFLOW_LIMPEZA permitem ajustar os tempos de ocupação da sala.')

h2('9.2 Organização em camadas')
tabela('Arquivos e responsabilidades',['Arquivo ou pasta','Responsabilidade'],[
 ['python/app.py','Receber requisições, conferir perfil e CSRF, converter campos, chamar serviços ou consultas e renderizar as telas. A função criar_app permite usar bancos isolados nos testes.'],
 ['python/servicos.py','Aplicar regras de cadastro, autenticação, sessão, compra, promoção, portaria e relatório; coordenar as transações.'],
 ['python/repositorio.py','Concentrar SQL, consultas, mapeamento para objetos e migração aditiva. O contexto transacao faz commit ou rollback e fecha a conexão.'],
 ['python/modelos.py','Classes de domínio e regras locais: senha, licença, capacidade, disponibilidade, meia, elegibilidade da promoção e gateway simulado.'],
 ['python/templates','Telas Jinja2 com navegação por perfil, formulários e CSS simples.'],
 ['python/dados_demo.py','Criar exemplos em banco vazio ou recriar dados por comando explícito, salvando antes uma cópia consistente do banco anterior.'],
 ['python/testes e python/docs','Testes, resultado da validação, fontes UML, imagens e capturas da aplicação.']],[133,346])

h2('9.3 Modelo de dados e atualização do banco')
tabela('Tabelas utilizadas',['Tabela','Conteúdo e mudança relevante'],[
 ['usuarios','Nome, e-mail, senha em hash, perfil e situação; aceita gerente, atendente e portaria.'],
 ['filmes','Título, gênero, duração, classificação, licença e situação.'],
 ['salas','Grade, situação, equipamento 3D e previsão de liberação de manutenção.'],
 ['assentos','Posições da planta com tipo padrão, acessível ou corredor.'],
 ['sessoes','Filme, sala, horários, formato, idioma, situação e cópia dos preços e da promoção aplicada.'],
 ['sessao_assentos','Mapa por sessão, cópia do tipo de posição, estado, prazo e identificação da compra que possui a reserva.'],
 ['compras','Cliente, total, situação, data de abertura, chave privada, motivo e data de cancelamento.'],
 ['ingressos','Compra, posição, tipo, valor, código único e dados de uso na portaria.'],
 ['pagamentos','Cada tentativa e cada estorno. estorno_de referencia a aprovação, com índice único para impedir estorno duplicado.'],
 ['promocoes','Nome, percentual, vigência, dia da semana opcional e situação.'],
 ['auditoria','Ação, entidade, usuário, detalhes, origem e instante do evento.'],
 ['tentativas_login','Falhas por e-mail e origem na janela de um minuto.']],[120,359])
par('A migração usa criação de tabelas ausentes e adição das novas colunas, com valores padrão compatíveis com a Sprint 2. Compras antigas recebem chave privada e reservas ainda abertas são associadas às compras correspondentes. A inicialização pode ser repetida sem duplicar dados. Um teste específico constrói o esquema antigo, aplica a migração duas vezes e verifica que compra, valor e reserva foram preservados.')

h2('9.4 Testes automatizados')
contagem=json.loads((ROOT/'python'/'docs'/'contagem_testes.json').read_text(encoding='utf-8'))
total_testes=sum(contagem.values())
par(f'A verificação final executou {total_testes} testes automatizados, todos aprovados. Os 26 testes das Sprints 1 e 2 foram mantidos e as novas verificações cobrem cancelamento, estorno, portaria, promoções, relatório, migração, autenticação, permissões e proteção dos formulários. Cada teste usa um banco temporário próprio; nenhum depende do banco de demonstração.')
rotulos={
 'TestModelos':('Modelos','Capacidade, planta, meia, licença, código e disponibilidade.'),
 'TestProgramarSessao':('Programação','Término, mapa, sobreposição, datas, licença e preço.'),
 'TestComprarIngresso':('Compra','Reserva, total, meia, autorização, recusa e assentos válidos.'),
 'TestGatewaySimulado':('Gateway','Aprovação e recusa de valores terminados em ,99.'),
 'TestAutenticacao':('Autenticação','Janela de falhas, origem, usuário inativo e proteção da gerência.'),
 'TestCancelamento':('Cancelamento','Estorno, reservas, repetição, revenda, uso anterior e simultaneidade.'),
 'TestPortaria':('Portaria','Entrada única, sessão, pagamento, horário, perfil e disputas concorrentes.'),
 'TestPromocoesRelatorio':('Promoções e ocupação','Vigência, dia da semana, preço preservado, filtros, vendas e total ponderado.'),
 'TestRegressoes':('Regressões e migração','Reserva antiga, pagamento repetido, dupla reserva, planta, 3D e banco legado.'),
 'TestWeb':('Fluxos web','CSRF, chave privada, Unicode inválido, perfis, telas, CSV e compra completa.')}
tabela('Grupos de testes executados',['Grupo','Quantidade','Cobertura verificada'],
 [[rotulos[n][0],str(q),rotulos[n][1]] for n,q in contagem.items()],[110,65,304])
par('Foram testadas disputas com duas operações simultâneas: reserva do mesmo assento, pagamento da mesma compra, dois cancelamentos, duas validações e cancelamento contra entrada. O resultado esperado é uma só reserva, aprovação, entrada ou estorno, conforme o caso, sem deixar uma compra cancelada com ingresso utilizado. A validação não mede capacidade de carga de produção; verifica a consistência dessas regras no SQLite local.')
par('Comando no Windows após a primeira inicialização: cd python e .venv\\Scripts\\python -m unittest discover -s testes -v. Em macOS/Linux: cd python e ./.venv/bin/python -m unittest discover -s testes -v. O registro completo do resultado está em python/docs/resultado_testes.txt.')

h2('9.5 Verificação no navegador e rastreabilidade')
par('O fluxo foi conferido em navegador Chromium com a aplicação Flask em execução e banco de demonstração separado. Foram verificadas 16 situações: cadastro de promoção, programação com desconto, reserva pública, meia promocional, pagamento, cancelamento e estorno, entrada autorizada, recusa de reutilização, recusa de compra cancelada, impedimento de cancelamento após uso, relatório e CSV, auditoria, usuários, planta, controle de perfil e layout móvel.')
tabela('Rastreabilidade entre requisito, implementação e evidência',['Requisito','Ponto principal do código','Evidência de validação'],[
 ['RF01','ServicoAutenticacao; controle de perfil nas rotas','TestAutenticacao e TestWeb; login, três perfis e acesso negado.'],
 ['RF02','ServicoCadastro.salvar_filme e excluir_filme','Validações de cadastro; tela de manutenção e auditoria.'],
 ['RF03','ServicoCadastro.salvar_sala e definir_planta','TestModelos e TestRegressoes; planta com acessibilidade e corredor no navegador.'],
 ['RF04','ServicoSessao.programar e cancelar','TestProgramarSessao e TestRegressoes; programação com promoção no navegador.'],
 ['RF05','Rota / e Repositorio.listar_sessoes','Consulta com filtros e conferência de disponibilidade; navegador em duas larguras.'],
 ['RF06','ServicoCompra.abrir','TestComprarIngresso e TestRegressoes; disputa de reserva e fluxo público.'],
 ['RF07','ServicoCompra.definir_meias','TestComprarIngresso e TestPromocoesRelatorio; compra de inteira + meia.'],
 ['RF08','ServicoCompra.pagar e Pagamento.autorizar','TestGatewaySimulado, TestComprarIngresso e pagamento no navegador.'],
 ['RF09','ServicoCompra.cancelar','TestCancelamento; cancelamento com aprovação preservada e novo estorno.'],
 ['RF10','ServicoPortaria.validar','TestPortaria; entrada aceita, reutilização e compra cancelada recusadas.'],
 ['RF11','ServicoRelatorio.ocupacao e Repositorio.relatorio_ocupacao','TestPromocoesRelatorio e TestWeb; relatório e arquivo CSV conferidos.'],
 ['RF12','ServicoPromocao e ServicoSessao.programar','TestPromocoesRelatorio; cadastro e programação com desconto no navegador.']],[60,200,219])

h2('9.6 Capturas da versão final')
par('As figuras seguintes foram obtidas no fluxo de verificação, com dados fictícios. A compra demonstrada usa inteira promocional de R$ 24,00 e meia de R$ 12,00. A compra cancelada gera estorno de R$ 24,00. No relatório, permanecem dois ingressos pagos e uma entrada, resultando em 5% de ocupação em uma sala com 40 lugares e R$ 36,00 de receita atual.')
for titulo,arquivo,legenda in [
 ('9.6.1 Programação pública','14_programacao_sprint3','Programação com promoção, preços e disponibilidade.'),
 ('9.6.2 Políticas promocionais','13_promocoes_sprint3','Promoções cadastradas e formulário de vigência e percentual.'),
 ('9.6.3 Compra e meia promocional','15_compra_meia_promocional','Uma inteira e uma meia sobre o preço promocional: total R$ 36,00.'),
 ('9.6.4 Ingressos emitidos','16_ingressos_sprint3','Códigos únicos emitidos após a aprovação do pagamento.'),
 ('9.6.5 Cancelamento com estorno','17_cancelamento_estorno','Aprovação original e estorno separados no histórico.'),
 ('9.6.6 Entrada autorizada','18_portaria_autorizada','Portaria registra utilização e informa o assento.'),
 ('9.6.7 Reutilização recusada','19_portaria_reutilizacao','O mesmo código não autoriza uma segunda entrada.'),
 ('9.6.8 Ocupação por sessão','20_relatorio_ocupacao','Duas vendas, uma entrada, 5% de ocupação e R$ 36,00 de receita.'),
 ('9.6.9 Auditoria','21_auditoria_sprint3','Consulta gerencial com cadastros, exportação e validação de ingressos.'),
 ('9.6.10 Planta de assentos','23_planta_acessivel_corredor','Exemplo com posição acessível, corredor e assento padrão.')]:
    caminho=TELAS/(arquivo+'_conteudo.png')
    if not caminho.exists(): caminho=TELAS/(arquivo+'.png')
    prancha(titulo,caminho,legenda,land=True,fonte='Captura da aplicação em execução, em 27/11/2026.')

nova_pagina()
h2('9.6.11 Interface em tela menor')
par('A programação e o mapa foram conferidos em 390 × 844 pixels. Conteúdos largos utilizam rolagem dentro da tabela ou do mapa, preservando a largura da página e a posição física das fileiras.')
numero=len(FIGURAS)+1
caption=f'Figura {numero} - Programação e mapa em tela de 390 × 844 pixels.'
FIGURAS.append(caption)
imagens=[imagem_ajustada(TELAS/(n+'.png'),216,470) for n in ['25_programacao_mobile','26_mapa_mobile']]
STORY.append(Table([imagens],colWidths=[238,238],hAlign='CENTER'))
STORY.extend([Spacer(1,10),p(caption,'CFCaption'),p('Fonte: Capturas da aplicação em execução, em 27/11/2026.','CFSmall')])

h1('10. Validação final e limitações')
h2('10.1 Conferência da solicitação da Sprint 3')
tabela('Materiais da entrega final e responsabilidades restantes',['Item do enunciado','Estado nesta revisão'],[
 ['Requisitos funcionais e não funcionais atualizados','Consolidados na seção 3 e relacionados à implementação e às evidências da seção 9.'],
 ['Diagrama e especificação de casos de uso atualizados','Recortes da seção 4 e especificações da seção 5, com RF09 a RF12 e apoios gerenciais.'],
 ['Diagramas de sequência atualizados','Oito fluxos da seção 6, incluindo as funcionalidades da Sprint 3.'],
 ['Diagrama de classes atualizado','Domínio e serviços da seção 7; fontes PlantUML no repositório.'],
 ['Diagramas de atividades atualizados','Compra, cancelamento e validação na seção 8.'],
 ['Implementação final','Versão Python com RF01 a RF12, testes aprovados, fontes UML e capturas.'],
 ['Vídeo com participação do grupo','Ainda deve ser gravado pelo grupo. Roteiro e sequência de demonstração no Apêndice A.'],
 ['Postagem no LEX e apresentação','Responsabilidade do grupo. O enunciado fixa 03/12 para a Sprint 3 e exige participação na apresentação.']],[210,269])

h2('10.2 Limitações assumidas')
lista(['Pagamento e estorno são simulações locais. Não existe integração com adquirente, cartão ou serviço de cobrança.',
 'O ingresso é validado por código digitado. Leitura por câmera, QR Code, envio por e-mail e aplicativo nativo ficam fora desta implementação.',
 'A programação é feita sessão a sessão. O lote de até duas semanas, descrito como possibilidade em versão anterior, não faz parte da entrega Python.',
 'O catálogo mantém os dados necessários à programação. Título original, sinopse e distribuidora não possuem campos próprios nesta versão.',
 'A planta permite tipos de posição, mas as dimensões da sala não são alteradas depois do cadastro; uma nova dimensão requer nova sala. A desativação substitui a remoção física de salas pela interface.',
 'Não há cancelamento parcial de uma compra nem estorno automático em massa ao cancelar sessão. Compras pagas precisam ser canceladas individualmente antes.',
 'Contas podem ser cadastradas, ativadas e desativadas. Alteração de perfil, redefinição de senha e recuperação por e-mail não foram implementadas.',
 'A expiração é aplicada nas requisições; não há processo permanente de limpeza. Toda operação de pagamento reconfere o prazo e a posse da reserva.',
 'A tela de auditoria mostra os 200 eventos mais recentes. Paginação completa, políticas de retenção, implantação HTTPS e testes de carga de produção ficam como evolução.'])
par('Esses limites não impedem a demonstração dos doze requisitos funcionais do Product Backlog, mas delimitam os fluxos de apoio e a infraestrutura que podem ser afirmados como presentes no protótipo. Não se atribui à versão final uma funcionalidade que existe apenas na implementação Laravel anterior ou em uma especificação futura.')

h2('10.3 Resultado')
par(f'A Sprint 3 fecha o ciclo de uma sessão no protótipo: a gerência programa com preços e promoção, o cliente compra com escolha de assento e meia, a bilheteria cancela com estorno simulado, a portaria valida uma única entrada e o gerente consulta ocupação e histórico. Os {total_testes} testes automatizados e as verificações no navegador sustentam as regras apresentadas. O material técnico está consolidado para a entrega; o vídeo e o envio ao LEX permanecem como atividades do grupo.')

h1('Apêndice A. Roteiro sugerido para o vídeo')
par('O enunciado solicita vídeo na Sprint 3 e participação dos integrantes. O roteiro a seguir é uma sugestão de organização, sem duração obrigatória indicada no enunciado. Deve ser gravado pelo grupo com a aplicação em execução e o artigo final disponível. A sugestão distribui falas para que todos apresentem uma parte do trabalho.')
tabela('Sequência sugerida de gravação',['Tempo sugerido','Responsável sugerido','Demonstração e fala'],[
 ['0:00 a 0:45','Henrique','Apresentar grupo, disciplina, objetivo do CineFlow e as funcionalidades distribuídas nas três sprints.'],
 ['0:45 a 1:45','Henrique','Mostrar papéis Scrum, quadro do projeto e repositório. Abrir o diagrama de casos de uso e explicar o que a Sprint 3 acrescentou.'],
 ['1:45 a 3:15','Renan','Entrar como gerente, mostrar filme, sala e promoção. Programar uma sessão com desconto e explicar inteira e meia.'],
 ['3:15 a 4:45','Renan','Na programação pública, reservar dois assentos, marcar uma meia e pagar. Mostrar códigos e valor total; mencionar a reserva de 10 minutos.'],
 ['4:45 a 5:45','Vinicius','Criar outra compra, pagar e cancelar antes da sessão. Mostrar aprovação e estorno separados e o assento liberado.'],
 ['5:45 a 6:45','Vinicius','Entrar como portaria e validar um ingresso da primeira compra. Repetir o código e mostrar a recusa de reutilização.'],
 ['6:45 a 7:45','Henrique ou Renan','Abrir ocupação e auditoria. Explicar a diferença entre vendidos e entradas, a exclusão da compra cancelada e a exportação CSV.'],
 ['7:45 a 9:00','Todos','Apresentar as camadas e os diagramas principais, mostrar o resultado dos testes e mencionar os limites do protótipo. Encerrar identificando a contribuição de cada integrante.']],[82,104,293])
par('Preparação: fechar o servidor e recriar os dados de demonstração, se desejado, pelo script de reset com confirmação. A primeira sessão começa cerca de 15 minutos após a geração, permitindo comprar e validar dentro da janela de entrada. Se a gravação demorar, usar uma sessão futura próxima, sem alterar artificialmente o relógio. Guardar os endereços privados das compras para retornar a elas durante a demonstração.')
par('Conferência antes do envio: confirmar que o áudio e a tela estão legíveis; que cada integrante participou; que as telas demonstradas correspondem ao código entregue; que o PDF, o código e o vídeo são as versões finais; e que a postagem no LEX atende ao prazo informado pelo professor.')

h1('Apêndice B. Execução e manutenção dos exemplos')
lista(['Instalar Python 3.10 ou superior e executar iniciar.bat na pasta principal do CineFlow, ou sh iniciar.sh em macOS/Linux.',
 'Entrar como gerente, atendente ou portaria usando as contas de demonstração da seção 9.1, em banco vazio. Em banco antigo, criar o operador na tela Usuários.',
 'Utilizar os menus correspondentes ao perfil. O cliente usa a programação sem login e precisa guardar a chave do endereço da compra.',
 'Para validar, selecionar a sessão correta e apresentar um ingresso pago, ainda não utilizado, dentro da janela de entrada.',
 'Para cancelar, usar a página privada ou Buscar compra na bilheteria e informar um motivo. A sessão não pode ter iniciado e nenhum ingresso da compra pode ter sido utilizado.',
 'Para recriar exemplos, encerrar o servidor e executar resetar-dados.bat ou sh resetar-dados.sh. Confirmar apenas quando quiser substituir os dados atuais. O banco anterior é salvo em python/instance/backups.',
 'Para rodar os testes, usar o comando da seção 9.4. Os testes criam bancos temporários e não reutilizam as compras da apresentação.'])
par('Os arquivos .puml permitem revisar os diagramas no PlantUML. As imagens utilizadas no artigo ficam junto das fontes em python/docs/diagramas. O gerador deste artigo e o texto extraído da versão final permanecem em docs/entrega_sprint3. Para regenerar o PDF a partir do fonte, são necessárias as bibliotecas ReportLab e Pillow, que são dependências da documentação, não da aplicação Flask.')

h1('Referências e materiais do projeto')
lista(['GRUPO CINEFLOW. CineFlow: Sistema de gestão de cinema. Projeto de Documentação e Implementação, entrega da Sprint 2. Documento fornecido pelo grupo, versão de 12/11/2026.',
 'LABORATÓRIO DE ENGENHARIA DE SOFTWARE. Projeto: Documentação e Implementação. Enunciado fornecido no arquivo Trabalho_LES_G2.pdf, com critérios das Sprints 1, 2 e 3.',
 'PLANTUML. Downloads e documentação da ferramenta. Disponível em: https://plantuml.com/en/download. Acesso em: 27 nov. 2026. Diagramas desta revisão gerados com PlantUML 1.2026.10.',
 'CINEFLOW. Código-fonte local da versão Python, testes e fontes UML, consolidados em 27/11/2026. Repositório informado pelo grupo: https://github.com/hmkayser-ops/cineflow.',
 'CINEFLOW. Quadro de acompanhamento informado na Sprint 2. Disponível em: https://trello.com/b/UfDQUy2Y. O fechamento do quadro deve ser conferido pelo grupo.'],True)


def pagina(canvas,doc):
    largura,altura=canvas._pagesize
    canvas.saveState()
    if doc.page>1:
        canvas.setFont(F,8)
        canvas.setFillColor(colors.HexColor('#666666'))
        canvas.drawString(M,altura-30,'CineFlow - Projeto de Documentação e Implementação')
        canvas.drawRightString(largura-M,27,f'Sprint 3 | {doc.page}')
    canvas.restoreState()


class Artigo(BaseDocTemplate):
    def beforeDocument(self):
        self.indice_titulo=0

    def afterFlowable(self,flowable):
        if isinstance(flowable,Paragraph) and flowable.style.name in ('CFH1','CFH2'):
            titulo=flowable.getPlainText()
            if titulo=='Sumário': return
            self.indice_titulo+=1
            chave=f'titulo_{self.indice_titulo}'
            nivel=0 if flowable.style.name=='CFH1' else 1
            self.canv.bookmarkPage(chave)
            self.canv.addOutlineEntry(titulo,chave,nivel,closed=True)
            # O sumário lista capítulos; os marcadores do PDF também detalham os casos e figuras.
            if nivel==0:
                self.notify('TOCEntry',(nivel,titulo,self.page,chave))


doc=Artigo(str(SAIDA),pagesize=A4,title='CineFlow - Entrega final da Sprint 3',
           author='Henrique Marques Kayser; Renan Pederiva Ferreira; Vinicius Martins',
           subject='Documentação, UML e implementação do CineFlow',
           leftMargin=M,rightMargin=M,topMargin=M,bottomMargin=M)
templates=[]
for nome,(w,h) in [('Portrait',P),('Landscape',L)]:
    frame=Frame(M,M,w-2*M,h-2*M,id=nome+'Frame',leftPadding=6,rightPadding=6,topPadding=6,bottomPadding=6)
    templates.append(PageTemplate(id=nome,frames=[frame],onPage=pagina,pagesize=(w,h)))
doc.addPageTemplates(templates)
doc.multiBuild(STORY)
(DOCS/'texto_artigo.txt').write_text('\n\n'.join(FONTES_TEXTO),encoding='utf-8')
(DOCS/'indice_figuras_tabelas.json').write_text(json.dumps({'figuras':FIGURAS,'tabelas':TABELAS},ensure_ascii=False,indent=2),encoding='utf-8')
print(SAIDA)
