# -*- coding: utf-8 -*-
"""Classificador de operações grandes de opções (tela Volume Anômalo).

Recebe as séries de UM ativo negociadas no pregão e devolve as combinações
de pernas que têm a assinatura de uma operação única, classificadas pelo que
os grandes participantes de fato fazem no balcão de diretos da B3.

O que os dados permitem e o que não permitem
--------------------------------------------
A fonte é o agregado do dia por série: quantidade, negócios, financeiro e
variação do open interest. Não há horário, corretora nem agressor. Portanto:

* a COMBINAÇÃO é inferida por coincidência de quantidade, concentração
  (poucos negócios) e sentido da variação do OI;
* o LADO de cada perna é sempre presumido pela convenção da estrutura.

Regras que vieram de conferir pregões reais (COTAHIST de 11 e 15/12/2026)
-------------------------------------------------------------------------
* CALL + PUT de MESMO strike, vencimento e quantidade é quase sempre box de
  3 pontas (a terceira é a ação), e não straddle: apareceu em strikes 46%
  fora do dinheiro, onde um straddle não faz sentido. É operação de
  financiamento, não aposta de direção.
* O volume da ação confirma: no box a ação também passa pelo pregão. Se o
  papel negociou menos que a perna de opção, não houve box de 3 pontas ali.
* Quantidade igual em vencimentos diferentes com o curto perto de vencer é
  rolagem, não trava de calendário.
"""
from collections import defaultdict
from datetime import date
from itertools import combinations

CATEGORIAS = {
    'financiamento': 'Financiamento (box / renda fixa)',
    'rolagem':       'Rolagem',
    'protecao':      'Proteção (hedge)',
    'direcional':    'Direcional',
    'volatilidade':  'Volatilidade',
    'calendario':    'Calendário / THL',
    'bloco':         'Bloco isolado',
}

_CONF = ('baixa', 'média', 'alta')

TOL_FROUXA = 0.10     # mesma folga de 10% que a B3 aceita no box de 3 pontas
TOL_JUSTA  = 0.03     # exigida quando a coincidência é mais fácil de ocorrer
DIAS_CURTO = 10       # vencimento "em cima": saída por rolagem é o natural
MAX_SERIES = 40       # por ativo; acima disso só as de maior lote médio


# ── utilidades ─────────────────────────────────────────────────────────

def _dif(*qs):
    m = max(qs)
    return (m - min(qs)) / m if m else 1.0


def _data(iso):
    try:
        return date.fromisoformat(iso)
    except (TypeError, ValueError):
        return None


def dias_uteis(ini, fim):
    """Dias de semana entre duas datas (sem feriados: serve para taxa aprox.)."""
    if not ini or not fim or fim <= ini:
        return 0
    total = (fim - ini).days
    sem, resto = divmod(total, 7)
    return sem * 5 + sum(1 for i in range(1, resto + 1)
                         if (ini.weekday() + i) % 7 < 5)


def _medio(p):
    return (p['qtd'] / p['trades']) if p.get('trades') else p['qtd']


def _forca(p, min_medio):
    """Quão institucional é a perna, de 0 (giro pulverizado) a 1 (direto)."""
    m = _medio(p)
    if m >= min_medio and ((p.get('trades') or 0) <= 5 or m >= 100000):
        return 1.0
    if m >= 2.5 * min_medio:
        return 0.7
    return 0.4 if m >= min_medio else 0.0


def _sinais_oi(pernas):
    """Sinal relevante do ΔOI de cada perna; None = a fonte não informou.

    Só conta como abertura ou encerramento quando o OI mexeu pelo menos 20%
    do que a série negociou; abaixo disso a posição só trocou de mãos.
    """
    out = []
    for p in pernas:
        v = p.get('var_oi')
        if v is None:
            out.append(None)
        elif abs(v) < 0.2 * p['qtd']:
            out.append(0)
        else:
            out.append(1 if v > 0 else -1)
    return out


def spot_por_paridade(series):
    """Preço do ativo estimado pela paridade put-call da cadeia INTEIRA.

    Reserva para quando a cotação da ação não vem. No strike em que CALL e
    PUT custam quase o mesmo, o ativo está praticamente no strike.
    """
    por_k = defaultdict(dict)
    for s in series:
        if s.get('strike') and s.get('preco'):
            por_k[(s['exp'], s['strike'])][s['side']] = s['preco']
    melhor = None
    for (_e, k), v in por_k.items():
        if 'call' in v and 'put' in v:
            d = abs(v['call'] - v['put'])
            if melhor is None or d / k < melhor[0]:
                melhor = (d / k, k + v['call'] - v['put'])
    # Sem nenhum strike perto do dinheiro a estimativa não vale.
    return round(melhor[1], 2) if melhor and melhor[0] < 0.08 else None


def taxa_implicita(spot, call, put, strike, du):
    """Taxa anual embutida em comprar ação + PUT e vender CALL no strike."""
    pv = spot - (call - put)
    if not spot or pv <= 0 or du < 15:
        return None       # prazo curto: centavos de ruído viram taxa absurda
    t = (strike / pv) ** (252.0 / du) - 1
    return round(t * 100, 1) if 0.02 < t < 0.40 else None


# ── montagem dos candidatos ────────────────────────────────────────────

class _Ativo:
    """Contexto de um ativo: séries elegíveis, preço, data e volume à vista."""

    def __init__(self, series, spot, vol_acao, data_ref, qtd_min, min_medio):
        self.spot = spot
        self.vol_acao = vol_acao
        self.hoje = _data(data_ref)
        self.min_medio = min_medio
        piso = 0.9 * qtd_min      # perna parceira pode ficar logo abaixo do corte
        pool = [s for s in series
                if (s.get('qtd') or 0) >= max(piso, 1)
                and s.get('side') in ('call', 'put') and s.get('strike')]
        pool.sort(key=lambda s: -_medio(s))
        self.pool = pool[:MAX_SERIES]
        self.forca = {s['symbol']: _forca(s, min_medio) for s in self.pool}
        self.fortes = [s for s in self.pool if self.forca[s['symbol']] > 0]

    def mny(self, p):
        """Distância do strike ao ativo: 0.10 = strike 10% acima."""
        return p['strike'] / self.spot - 1 if self.spot else 0.0

    def dias(self, p):
        e = _data(p['exp'])
        return (e - self.hoje).days if e and self.hoje else 999

    def du(self, p):
        return dias_uteis(self.hoje, _data(p['exp']))

    def acao_cobre(self, qtd):
        """A ação negociou o bastante para haver uma ponta à vista? None = sem dado."""
        if not self.vol_acao:
            return None
        return self.vol_acao >= 0.9 * qtd

    def cand(self, kind, pernas, lados, bonus=0.0, qs=None, **extra):
        qs = qs or [p['qtd'] for p in pernas]
        d = _dif(*qs)
        f = min(self.forca[p['symbol']] for p in pernas)
        return dict(kind=kind, pernas=pernas, lados=lados, dif=d, forca=f,
                    score=50 * (1 - d / TOL_FROUXA) + 25 * f + bonus, **extra)


def _cands_mesmo_strike(a):
    """CALL + PUT de mesmo strike e vencimento."""
    out = []
    for c in a.pool:
        if c['side'] != 'call':
            continue
        for p in a.pool:
            if p['side'] != 'put' or p['exp'] != c['exp']:
                continue
            if abs(p['strike'] - c['strike']) > 0.002 * c['strike']:
                continue
            d = _dif(c['qtd'], p['qtd'])
            fc, fp = a.forca[c['symbol']], a.forca[p['symbol']]
            # Uma das pernas pode trazer giro de varejo somado ao bloco, mas
            # aí a quantidade precisa bater de perto.
            if d > TOL_FROUXA or max(fc, fp) == 0 or (min(fc, fp) == 0 and d > TOL_JUSTA):
                continue
            out.append(a.cand('mesmo_strike', [c, p], ['SELL', 'BUY'], 30))
    return out


def _cands_box4(a, pares):
    """Dois pares de mesmo strike, mesma quantidade e vencimento."""
    out = []
    for x, y in combinations(pares, 2):
        (c1, p1), (c2, p2) = x['pernas'], y['pernas']
        if c1['exp'] != c2['exp']:
            continue
        if c1['strike'] > c2['strike']:
            c1, p1, c2, p2 = c2, p2, c1, p1
        largura = (c2['strike'] - c1['strike']) / c2['strike']
        # Strikes colados dão um financiamento irrisório: são dois boxes de
        # 3 pontas lado a lado, não um de 4.
        if largura < 0.10 or _dif(c1['qtd'], p1['qtd'], c2['qtd'], p2['qtd']) > TOL_JUSTA:
            continue
        out.append(a.cand('box4', [c1, p1, c2, p2], ['BUY', 'SELL', 'SELL', 'BUY'], 45))
    return out


def _cands_mesmo_venc(a):
    """Estruturas de um vencimento só, com todas as pernas concentradas."""
    out = []
    por_exp = defaultdict(list)
    for s in a.fortes:
        por_exp[s['exp']].append(s)

    for grupo in por_exp.values():
        calls = sorted((s for s in grupo if s['side'] == 'call'), key=lambda s: s['strike'])
        puts  = sorted((s for s in grupo if s['side'] == 'put'),  key=lambda s: s['strike'])

        # Travas verticais, rolagem de strike e proporções 1:N
        for lista in (calls, puts):
            for lo, hi in combinations(lista, 2):
                if hi['strike'] - lo['strike'] <= 0.002 * hi['strike']:
                    continue
                eh_call = lo['side'] == 'call'
                d = _dif(lo['qtd'], hi['qtd'])
                if d <= TOL_FROUXA:
                    s1, s2 = _sinais_oi([lo, hi])
                    if s1 and s2 and s1 != s2:
                        sai, entra = (lo, hi) if s1 < 0 else (hi, lo)
                        out.append(a.cand('rolagem_strike', [sai, entra], ['BUY', 'SELL'], 12))
                    else:
                        out.append(a.cand('trava', [lo, hi],
                                          ['BUY', 'SELL'] if eh_call else ['SELL', 'BUY'], 8))
                    continue
                # Proporção: a quantidade maior fica na ponta mais fora do
                # dinheiro (a vendida). Exige casamento justo, porque com
                # vários múltiplos possíveis a coincidência fica fácil.
                perto, longe = (lo, hi) if eh_call else (hi, lo)
                for n in (2, 3):
                    if (_dif(perto['qtd'] * n, longe['qtd']) <= 0.02
                            and min(perto['preco'], longe['preco']) >= 0.02):
                        out.append(a.cand('ratio', [perto, longe], ['BUY', 'SELL'], -10,
                                          qs=[perto['qtd'] * n, longe['qtd']], n=n))
            # Borboleta 1:2:1
            for x, y, z in combinations(lista, 3):
                qs = [x['qtd'], y['qtd'] / 2.0, z['qtd']]
                if _dif(*qs) <= TOL_JUSTA:
                    out.append(a.cand('borboleta', [x, y, z], ['BUY', 'SELL', 'BUY'], 18, qs=qs))
            # Condor: quatro strikes, mesma quantidade
            for q4 in combinations(lista, 4):
                if _dif(*[s['qtd'] for s in q4]) <= TOL_JUSTA:
                    out.append(a.cand('condor', list(q4), ['BUY', 'SELL', 'SELL', 'BUY'], 18))

        # Iron condor / iron butterfly
        for p1, p2 in combinations(puts, 2):
            for c1, c2 in combinations(calls, 2):
                if (p1['strike'] < p2['strike'] <= c1['strike'] < c2['strike']
                        and _dif(p1['qtd'], p2['qtd'], c1['qtd'], c2['qtd']) <= TOL_JUSTA):
                    out.append(a.cand('iron', [p1, p2, c1, c2],
                                      ['BUY', 'SELL', 'SELL', 'BUY'], 40))
        # Fence (2 PUTs + 1 CALL) e seagull (2 CALLs + 1 PUT)
        for p1, p2 in combinations(puts, 2):
            for c in calls:
                if (p2['strike'] < c['strike']
                        and _dif(p1['qtd'], p2['qtd'], c['qtd']) <= TOL_JUSTA):
                    out.append(a.cand('fence', [p1, p2, c], ['SELL', 'BUY', 'SELL'], 15))
        for c1, c2 in combinations(calls, 2):
            for p in puts:
                if (p['strike'] < c1['strike']
                        and _dif(c1['qtd'], c2['qtd'], p['qtd']) <= TOL_JUSTA):
                    out.append(a.cand('seagull', [p, c1, c2], ['SELL', 'BUY', 'SELL'], 15))

        # CALL + PUT de strikes diferentes
        for c in calls:
            for p in puts:
                d = _dif(c['qtd'], p['qtd'])
                if d > TOL_FROUXA or abs(p['strike'] - c['strike']) <= 0.002 * c['strike']:
                    continue
                mc, mp = a.mny(c), a.mny(p)
                if not a.spot:
                    kind, lados, b = 'combo', [None, None], 0
                elif mc <= -0.07 and mp >= 0.07:
                    kind, lados, b = 'guts', ['BUY', 'BUY'], 10
                elif mc <= -0.07 and mp < 0:
                    kind, lados, b = 'call_itm_put', ['SELL', 'BUY'], 6
                elif p['strike'] < c['strike']:
                    if a.acao_cobre(c['qtd']) is False:
                        kind, lados, b = 'strangle', ['BUY', 'BUY'], 4
                    else:
                        kind, lados, b = 'collar', ['SELL', 'BUY'], 5
                else:
                    kind, lados, b = 'combo', ['SELL', 'BUY'], 0
                out.append(a.cand(kind, [c, p], lados, b))
    return out


def _cands_vencimentos(a):
    """Mesma quantidade, mesmo lado, vencimentos diferentes."""
    out = []
    for x, y in combinations(a.fortes, 2):
        if x['side'] != y['side'] or x['exp'] == y['exp']:
            continue
        curta, longa = (x, y) if x['exp'] < y['exp'] else (y, x)
        d = _dif(x['qtd'], y['qtd'])
        sc, sl = _sinais_oi([curta, longa])
        if sc == -1 and sl == 1:                  # sai do curto, entra no longo
            if d <= TOL_FROUXA:
                out.append(a.cand('rolagem', [curta, longa], ['BUY', 'SELL'], 22, oi_ok=True))
            continue
        if d > TOL_JUSTA or (sc == -1 and sl == -1):
            continue                              # encerrar as duas não é rolagem
        if sc == 1 and sl == 1:
            out.append(a.cand('calendario', [curta, longa], ['SELL', 'BUY'], 8, oi_ok=True))
        elif a.dias(curta) <= DIAS_CURTO:
            out.append(a.cand('rolagem', [curta, longa], ['BUY', 'SELL'], 10))
        elif sc is None or sl is None:
            out.append(a.cand('calendario', [curta, longa], ['SELL', 'BUY'], 0))
    return out


def _rolagens_de_par(a, escolhidos):
    """Junta dois pares iguais em vencimentos diferentes: rolagem em bloco.

    O financiador que carrega um box não desmonta: recompra o que vence e
    vende o seguinte, mantendo a ação. Aparece como dois pares de mesma
    quantidade, um vencendo e outro adiante. O mesmo vale para travas.
    """
    out, usados = [], set()
    pares = [c for c in escolhidos if c['kind'] in ('mesmo_strike', 'trava')]
    combos = []
    for x, y in combinations(pares, 2):
        if x['kind'] != y['kind'] or x['pernas'][0]['exp'] == y['pernas'][0]['exp']:
            continue
        if x['kind'] == 'trava' and x['pernas'][0]['side'] != y['pernas'][0]['side']:
            continue
        curto, longo = ((x, y) if x['pernas'][0]['exp'] < y['pernas'][0]['exp'] else (y, x))
        if a.dias(curto['pernas'][0]) > DIAS_CURTO:
            continue
        sc, sl = _sinais_oi(curto['pernas']), _sinais_oi(longo['pernas'])
        if 1 in sc or -1 in sl:
            continue
        oi_ok = sc == [-1, -1] and sl == [1, 1]
        qc = min(p['qtd'] for p in curto['pernas'])
        ql = min(p['qtd'] for p in longo['pernas'])
        d = _dif(qc, ql)
        if d <= (0.12 if oi_ok else TOL_JUSTA):
            combos.append((d, curto, longo, oi_ok))
    for d, curto, longo, oi_ok in sorted(combos, key=lambda t: t[0]):
        if id(curto) in usados or id(longo) in usados:
            continue
        usados |= {id(curto), id(longo)}
        inv = {'BUY': 'SELL', 'SELL': 'BUY'}
        box = curto['kind'] == 'mesmo_strike'
        out.append(dict(kind='rolagem_box' if box else 'rolagem_trava',
                        pernas=curto['pernas'] + longo['pernas'],
                        lados=[inv[l] for l in curto['lados']] + longo['lados'],
                        dif=max(d, curto['dif'], longo['dif']),
                        forca=min(curto['forca'], longo['forca']),
                        score=curto['score'] + longo['score'], oi_ok=oi_ok))
    return [c for c in escolhidos if id(c) not in usados] + out


# ── leitura de cada tipo ───────────────────────────────────────────────

def _descreve(a, c):
    """(tipo, categoria, leitura, teto de confiança) da combinação."""
    k, ps = c['kind'], c['pernas']
    call = ps[0]['side'] == 'call'
    lado = 'CALL' if call else 'PUT'
    q = min(p['qtd'] for p in ps)
    cobre = a.acao_cobre(q)

    if k == 'mesmo_strike':
        perto = bool(a.spot) and abs(a.mny(ps[0])) <= 0.03
        if cobre is False:
            if perto:
                return ('Straddle ou sintético', 'volatilidade',
                        'CALL e PUT no mesmo strike, no dinheiro, e a ação negociou menos que a '
                        'perna: não houve box de 3 pontas neste pregão. Sobra straddle, ou um '
                        'sintético feito sobre ação que já estava em carteira.', 1)
            return ('Box / sintético sem ação no dia', 'financiamento',
                    'CALL e PUT no mesmo strike, longe do dinheiro, sem volume à vista que cubra '
                    'a ponta da ação: financiamento com ação já em carteira ou perna de box '
                    'montado em outro dia.', 1)
        txt = ('Ação + PUT comprada + CALL vendida no mesmo strike travam o valor final: é '
               'empréstimo com taxa fixa, não aposta de alta ou baixa. A contraparte está com o '
               'lado inverso (toma dinheiro ou aluga o papel).')
        if perto:
            txt += ' No dinheiro, um straddle teria a mesma cara.'
        return ('Box de 3 pontas (conversão / reversão)', 'financiamento', txt,
                1 if perto or cobre is None else 2)
    if k == 'box4':
        return ('Box de 4 pontas', 'financiamento',
                'Dois pares de mesmo strike travam o recebimento da diferença entre os strikes: '
                'renda fixa feita só com opções.', 2)
    if k == 'rolagem_box':
        return ('Rolagem de box', 'financiamento',
                'O par que está vencendo e o par novo têm a mesma quantidade: financiamento '
                'renovado para o vencimento seguinte, mantendo a ação.', 2)
    if k == 'guts':
        return ('Sintético CALL ITM + PUT ITM', 'financiamento',
                'As duas pernas bem dentro do dinheiro valem pelo menos a diferença entre os '
                'strikes no vencimento: funciona como renda fixa com um ganho extra se o ativo '
                'disparar ou despencar.', 2)
    if k == 'call_itm_put':
        return ('Financiamento: CALL ITM + PUT', 'financiamento',
                'CALL bem dentro do dinheiro vendida contra a ação, com PUT barata limitando a '
                'perda: venda coberta de taxa, com proteção para queda extrema.', 2)
    if k == 'rolagem':
        if call and a.spot and max(a.mny(p) for p in ps) <= -0.07:
            txt = ('CALL bem dentro do dinheiro passada para o vencimento seguinte: típico de '
                   'venda coberta de financiamento sendo renovada.')
        else:
            txt = ('Mesma quantidade sai do vencimento curto e entra no longo: posição antiga '
                   'sendo levada adiante, não aposta nova.')
        return (f'Rolagem de {lado}', 'rolagem', txt, 2)
    if k == 'rolagem_strike':
        return (f'Rolagem de strike ({lado})', 'rolagem',
                'Uma série fecha e a outra abre na mesma quantidade e vencimento: a posição '
                'mudou de strike.', 2)
    if k == 'rolagem_trava':
        return (f'Rolagem de trava com {lado}', 'rolagem',
                'A trava que está vencendo foi refeita no vencimento seguinte.', 2)
    if k == 'calendario':
        ks = ps[0]['strike'], ps[1]['strike']
        mesmo = abs(ks[0] - ks[1]) <= 0.01 * ks[0]
        return ((f'Calendário de {lado}' if mesmo else f'THL / diagonal de {lado}'), 'calendario',
                'Mesma quantidade em dois vencimentos, as duas abrindo: venda da curta contra a '
                'longa, ganhando com a passagem do tempo.' if c.get('oi_ok') else
                'Mesma quantidade em dois vencimentos, sem variação de OI que confirme: pode ser '
                'calendário ou rolagem.', 2 if c.get('oi_ok') else 1)
    if k == 'trava':
        if call:
            return ('Trava com CALL (call spread)', 'direcional',
                    'Compra do strike menor e venda do maior é alta com custo reduzido; invertida, '
                    'é venda de prêmio (trava de baixa).', 2)
        return ('Trava com PUT (put spread)', 'protecao',
                'Compra do strike maior e venda do menor é o hedge parcial mais usado por fundos; '
                'invertida, é venda de prêmio (trava de alta).', 2)
    if k == 'ratio':
        return (f"Ratio / booster 1:{c['n']} com {lado}", 'direcional',
                f"Uma comprada para {c['n']} vendidas mais fora do dinheiro: barateia a entrada e "
                'fica exposta se o ativo passar do strike vendido.', 1)
    if k == 'borboleta':
        return (f'Borboleta com {lado}', 'volatilidade',
                'Proporção 1:2:1: aposta barata de que o ativo fica perto do strike do meio.', 2)
    if k == 'condor':
        return (f'Condor com {lado}', 'volatilidade',
                'Quatro strikes na mesma quantidade: ganha com o ativo parado entre os do meio.', 2)
    if k == 'iron':
        borb = ps[1]['strike'] == ps[2]['strike']
        return ('Iron butterfly' if borb else 'Iron condor', 'volatilidade',
                'Venda de CALL e PUT com as pontas protegidas: ganha com o ativo parado.', 2)
    if k == 'fence':
        return ('Fence (collar com trava de PUT)', 'protecao',
                'Proteção parcial da ação: PUT comprada, financiada pela venda de outra PUT '
                'abaixo e de uma CALL acima.', 2)
    if k == 'seagull':
        return ('Seagull de alta', 'direcional',
                'Trava de alta com CALL paga pela venda de uma PUT: alta sem desembolso, com '
                'risco de ser exercido na queda.', 2)
    if k == 'collar':
        return ('Collar (ação + PUT − CALL)', 'protecao',
                'PUT comprada abaixo e CALL vendida acima protegem a ação em carteira a custo '
                'quase zero. Strangle e reversão de risco usam as mesmas pernas.', 1)
    if k == 'strangle':
        return ('Strangle ou reversão de risco', 'volatilidade',
                'CALL acima e PUT abaixo do preço, sem volume à vista que indique ação na ponta: '
                'ou volatilidade (as duas do mesmo lado) ou direção (uma comprada, outra vendida).',
                1)
    if k == 'combo':
        return ('CALL + PUT com strikes cruzados', 'direcional',
                'Quantidades iguais, mas os strikes não formam uma estrutura clássica: pode ser '
                'posição sintética na ação.', 1)

    # bloco isolado
    m = a.mny(ps[0]) if a.spot else 0.0
    if call:
        txt = ('CALL bem dentro do dinheiro: costuma ser venda coberta de financiamento ou '
               'compra da ação por menos capital.' if m <= -0.07 else
               'Pode ser aposta de alta (compra) ou venda coberta contra carteira.')
    else:
        sai = _sinais_oi(ps)[0] == -1
        txt = ('Pode ser proteção de carteira (compra) ou venda para receber prêmio.'
               if m < 0.07 else
               'PUT bem dentro do dinheiro sendo encerrada: típico de proteção antiga realizada.'
               if sai else
               'PUT bem dentro do dinheiro: costuma ser ponta de um box cuja CALL ficou abaixo '
               'do corte, ou proteção antiga trocando de mãos.')
    return (f'Bloco isolado de {lado}', 'bloco',
            'Nenhuma outra série casa com esta quantidade. ' + txt, 2)


def _monta(a, c, ativo):
    tipo, cat, leitura, teto = _descreve(a, c)
    if c['kind'] == 'mesmo_strike' and cat == 'volatilidade':
        c = dict(c, kind='straddle', lados=['BUY', 'BUY'])    # sem ação na ponta
    ps = c['pernas']
    sinais = _sinais_oi(ps)
    rolagem = c['kind'].startswith('rolagem')

    # Confiança de que as pernas são UMA operação.
    if c['kind'] == 'bloco':
        nivel = 2 if (ps[0].get('trades') or 9) <= 2 else 1
    else:
        pts = 2 if c['dif'] <= 0.01 else 1 if c['dif'] <= TOL_JUSTA else 0
        pts += 2 if c['forca'] >= 1 else 1 if c['forca'] >= 0.4 else 0
        if (c['kind'] in ('mesmo_strike', 'box4', 'rolagem_box')
                and not (c['dif'] > 0.05 and c['forca'] <= 0.4)):
            pts += 1        # strike e vencimento iguais raramente coincidem ao acaso
        if c['kind'] == 'ratio':
            pts -= 1
        if rolagem or c['kind'] == 'calendario':
            pts += 1 if c.get('oi_ok') else 0
        elif None not in sinais:
            if len(set(sinais)) == 1 and sinais[0]:
                pts += 1
            elif 1 in sinais and -1 in sinais:
                pts -= 1
        nivel = 2 if pts >= 4 else 1 if pts >= 2 else 0
    nivel = min(nivel, teto)

    if rolagem:
        abre, mov = None, 'rolagem'
    elif None in sinais:
        abre, mov = None, None
    elif all(s == 1 for s in sinais):
        abre, mov = True, 'abrindo'
    elif all(s == -1 for s in sinais):
        abre, mov = False, 'encerrando'
        if len(ps) > 1:
            leitura += ' Neste pregão ela foi desfeita: os lados mostrados são os da montagem.'
    elif not any(sinais):
        abre, mov = None, 'giro'
    else:
        abre, mov = None, 'misto'

    taxa = None
    if c['kind'] in ('mesmo_strike', 'rolagem_box') and a.spot:
        cl, pt = ps[-2], ps[-1]
        du = a.du(cl)
        taxa = taxa_implicita(a.spot, cl['preco'], pt['preco'], cl['strike'], du)
        desvio = abs(a.spot - (cl['preco'] - pt['preco']) - cl['strike']) / cl['strike']
        if desvio > 0.10 and du < 260:
            leitura += (' Os preços das duas pernas não fecham com a cotação da ação: negócio '
                        'fechado fora do preço de tela ou série com ajuste.')
            nivel = min(nivel, 1)

    q = min(p['qtd'] for p in ps)
    ref = a.spot or ps[0]['strike']
    com_acao = c['kind'] in ('mesmo_strike', 'call_itm_put', 'collar', 'fence')
    return {
        'ativo': ativo, 'exp': max(p['exp'] for p in ps),
        'tipo': tipo, 'cat': cat, 'cat_nome': CATEGORIAS[cat],
        'conf': _CONF[nivel], 'conf_n': nivel,
        'leitura': leitura, 'presumida': True,
        'abre': abre, 'mov': mov,
        'qtd': q, 'dif_pct': round(c['dif'] * 100, 1),
        'nocional': round(q * ref, 2),
        'premio': round(sum(p.get('fin') or 0 for p in ps), 2),
        'taxa': taxa,
        'spot': a.spot, 'com_acao': com_acao,
        'acao_pct': (round(100.0 * q / a.vol_acao, 1)
                     if a.vol_acao and com_acao else None),
        'pernas': [dict({k: p.get(k) for k in ('symbol', 'side', 'strike', 'preco', 'qtd',
                                               'trades', 'var_oi', 'exp')},
                        lado_presumido=l)
                   for p, l in zip(ps, c['lados'])],
    }


def _escolhe(a, blocos=()):
    """Melhor encaixe primeiro; cada série entra numa combinação só.

    blocos: séries que sozinhas já são um bloco grande. Só entram numa
    combinação se a quantidade bater de perto, para um encaixe duvidoso não
    esconder o bloco.
    """
    pares = _cands_mesmo_strike(a)
    cands = pares + _cands_box4(a, pares) + _cands_mesmo_venc(a) + _cands_vencimentos(a)
    cands.sort(key=lambda c: (-c['score'], -min(p['qtd'] for p in c['pernas'])))
    usados, escolhidos = set(), []
    for c in cands:
        syms = [p['symbol'] for p in c['pernas']]
        if any(s in usados for s in syms):
            continue
        if c['dif'] > TOL_JUSTA and any(s in blocos for s in syms):
            continue
        usados.update(syms)
        escolhidos.append(c)
    return escolhidos, usados


def classifica(ativo, series, spot=None, vol_acao=None, data_ref=None,
               qtd_min=400000, min_medio=None, qtd_est=None):
    """Combina e classifica as séries de um ativo negociadas no pregão.

    series: dicts com symbol, side, exp, strike, preco (médio do dia), qtd,
            trades, fin e var_oi (None quando a fonte não informa).
    qtd_min: corte de financiamento (box) e bloco isolado.
    qtd_est: corte das demais estruturas. Trava, collar e rolagem saem em
            lotes bem menores que um box; num corte único, ou elas somem ou
            os blocos viram ruído. None = o mesmo de qtd_min.
    """
    if qtd_est is None:
        qtd_est = qtd_min

    def _lote(corte):
        # Lote médio de bloco: 20 mil no corte padrão de 400 mil, acompanhando
        # o corte quando ele é reduzido para papéis menos líquidos.
        return min_medio or max(2000, min(20000, corte / 20.0))

    spot = spot or spot_por_paridade(series)
    a = _Ativo(series, spot, vol_acao, data_ref, qtd_min, _lote(qtd_min))
    escolhidos, usados = _escolhe(a)
    if qtd_est < qtd_min:
        # Segunda passada só com o que sobrou: as operações grandes já estão
        # formadas e não mudam por causa das séries menores. Os boxes pequenos
        # também são montados aqui (e descartados no fim) para que as pernas
        # deles não apareçam como travas falsas.
        sobra = [s for s in series if s['symbol'] not in usados]
        b = _Ativo(sobra, spot, vol_acao, data_ref, qtd_est, _lote(qtd_est))
        mais, usados_b = _escolhe(b, {s['symbol'] for s in a.fortes
                                      if s['qtd'] >= qtd_min and a.forca[s['symbol']] >= 1})
        escolhidos += mais
        usados |= usados_b
    escolhidos = _rolagens_de_par(a, escolhidos)

    for s in a.fortes:
        if (s['symbol'] not in usados and s['qtd'] >= qtd_min
                and a.forca[s['symbol']] >= 1):
            escolhidos.append(dict(kind='bloco', pernas=[s], lados=[None],
                                   dif=0.0, forca=1.0, score=0))

    ops = [_monta(a, c, ativo) for c in escolhidos]
    # A perna parceira pode ficar até 10% abaixo do corte, como na montagem.
    return [o for o in ops
            if o['qtd'] >= 0.9 * (qtd_min if o['cat'] in ('financiamento', 'bloco')
                                  else qtd_est)]
