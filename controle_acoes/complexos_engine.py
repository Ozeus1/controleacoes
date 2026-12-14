"""Busca › Complexos: combina duas estruturas de opções ao mesmo tempo (travas, compra a seco, ladder,
seagull, borboleta, BWB, backspread, booster, calendário…) e mede o resultado conjunto no vencimento:
custo, lucro e prejuízo máximos, breakevens, POP (lognormal), valor esperado e margem (regra do SimFlex).

Módulo puro (sem Flask): recebe a cadeia já normalizada e devolve as linhas. Convenções:
  * venda pelo bid, compra pelo ask (quem chama já trocou pelo último negócio com o pregão fechado, ou pelo mid);
  * preço da montagem por ação: positivo = débito, negativo = crédito (convenção do FYT);
  * quantidades em unidades da estrutura (1 = 1 opção por "unidade"; a tela multiplica pelo lote).
"""
import math
import time
from statistics import NormalDist

_ND = NormalDist()

# id: (nome, descrição curta)
COMBOS = {
    1:  ('Trava de alta crédito + Trava de baixa débito', 'PUT vendida/comprada (alta, crédito) + PUT comprada/vendida (baixa, débito) — custo perto de zero'),
    2:  ('CALL a seco financiada por trava de baixa crédito', 'compra CALL + vende CALL / compra CALL acima'),
    3:  ('PUT a seco financiada por trava de alta crédito', 'compra PUT + vende PUT / compra PUT abaixo'),
    4:  ('Ladder de CALLs + trava de baixa crédito', '+1 C K1 −1 C K2 −1 C K3 + trava de baixa crédito acima de K2'),
    5:  ('Seagull de baixa + trava de baixa', '+PUT K2 −PUT K1 −CALL K3 + trava de baixa (crédito ou débito)'),
    6:  ('Iron Condor (assimétrico)', 'trava de alta crédito (PUT) abaixo + trava de baixa crédito (CALL) acima'),
    7:  ('Jade Lizard', 'PUT vendida + trava de baixa crédito com CALLs acima'),
    8:  ('Jade Lizard invertido', 'CALL vendida + trava de alta crédito com PUTs abaixo'),
    9:  ('Borboleta financiada', 'borboleta + trava de crédito do lado do viés'),
    10: ('BWB + trava de crédito', 'BWB com a asa quebrada coberta por uma trava de crédito do outro lado'),
    11: ('Backspread de CALL + trava de alta crédito', '−1 C K1 +2 C K2 + trava de alta crédito (PUT) abaixo'),
    12: ('Escada de travas', 'trava débito + trava crédito no mesmo sentido, strikes escalonados'),
    13: ('Seagull de alta + trava de alta crédito', '+CALL K2 −CALL K3 −PUT K1 + trava de alta crédito (PUT)'),
    14: ('Booster (ratio 1×2) + trava de alta crédito', '+1 C K1 −2 C K2 + trava de alta crédito (PUT) abaixo'),
    15: ('Calendário + trava de crédito', 'vende CALL curta / compra CALL longa no mesmo strike + trava de crédito (2 vencimentos)'),
    16: ('Strangle/Straddle vendido + borboleta(s)', '−PUT Kp −CALL Kc (Kp ≤ Kc); o crédito paga uma borboleta de CALLs com o corpo em Kc e/ou de PUTs com o corpo em Kp'),
    17: ('Strangle/Straddle vendido + trava', '−PUT −CALL + trava de alta ou de baixa (crédito ou débito)'),
    18: ('Strangle/Straddle comprado financiado por travas de crédito', '+PUT +CALL + trava de alta crédito (PUTs) abaixo e/ou de baixa crédito (CALLs) acima'),
    19: ('Slide estrutural + trava', 'Slide de CALL (+K1 −K2 −K3) ou de PUT (+K3 −K2 −K1) + trava de alta ou de baixa (crédito ou débito)'),
    20: ('Strap / Strip + trava de crédito', 'Strap (+2 CALL +1 PUT) ou Strip (+1 CALL +2 PUT) no mesmo strike, financiado por trava(s) de crédito'),
    21: ('Strangle de cobertura (ITM longo) + 1 ou 2 travas de crédito', '+CALL ITM +PUT ITM no 2º vencimento (Kc < spot < Kp), pagos por 1× ou 2× trava de crédito no 1º vencimento'),
    22: ('Opção ITM comprada financiada por strangle/straddle vendido', '+CALL ITM (alta) ou +PUT ITM (baixa) + −PUT −CALL'),
    23: ('Slide (CALL ou PUT) + strangle/straddle vendido', 'Slide de CALL (+K1 −K2 −K3) ou de PUT (+K3 −K2 −K1) + −PUT −CALL'),
    24: ('Booster + Slide', 'Booster (+1 −2) de CALL ou de PUT + Slide de CALL ou de PUT'),
    25: ('Booster + strangle/straddle vendido', 'Booster de CALL (+1 C K1 −2 C K2) ou de PUT (+1 P K2 −2 P K1) + −PUT −CALL'),
    26: ('Slide de PUT + Slide de CALL', 'Slide de PUT abaixo (+K3 −K2 −K1) + Slide de CALL acima (+K1 −K2 −K3)'),
    27: ('Straddle vendido (venc. curto) financiando strangle comprado (venc. longo)', '−PUT −CALL no mesmo strike (1º venc.) + PUT abaixo e CALL acima, comprados no 2º vencimento'),
    28: ('CALL ou PUT comprada financiada por trava de crédito', '+CALL + trava de alta crédito (PUTs) · +PUT + trava de baixa crédito (CALLs) — o lado oposto do #2/#3'),
    29: ('CALL ou PUT comprada financiada por straddle ATM vendido', '+CALL ou +PUT (strike livre) + −PUT −CALL no strike mais perto do spot'),
    32: ('Straddle ATM comprado financiado por CALL ou PUT vendida', '+CALL +PUT no strike mais perto do spot, pagos pela venda de uma CALL (1ª busca) ou de uma PUT (2ª busca)'),
    33: ('Strangle comprado financiado por CALL ou PUT vendida', '+PUT Kp +CALL Kc (Kp < Kc), pagos pela venda de uma PUT ou de uma CALL'),
    36: ('Fence + Slide de CALL', 'Fence (+PUT K2 −PUT K1 −CALL K3) + Slide de CALL com crédito (+K1 −K2 −K3)'),
    37: ('Seagull + Slide de PUT', 'Seagull (+CALL K2 −CALL K3 −PUT K1) + Slide de PUT com crédito (+K3 −K2 −K1)'),
    38: ('Fence alavancada + Slide de CALL', 'vende 1 CALL 2× ITM + N travas de baixa débito (PUTs, asa de 2 pontos) + Slide de CALL com crédito'),
    39: ('Seagull alavancada + Slide de PUT', 'vende 1 PUT 2× ITM + N travas de alta débito (CALLs, asa de 2 pontos) + Slide de PUT com crédito'),
}

# trava → (viés, nome)
TRV = {'AC': ('alta', 'trava de alta crédito'), 'AD': ('alta', 'trava de alta débito'),
       'BC': ('baixa', 'trava de baixa crédito'), 'BD': ('baixa', 'trava de baixa débito')}


def ncdf(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def bs(S, K, T, v, call, r):
    if T <= 0 or v <= 0:
        return max(0.0, S - K) if call else max(0.0, K - S)
    sq = v * math.sqrt(T)
    d1 = (math.log(S / K) + (r + v * v / 2) * T) / sq
    d2 = d1 - sq
    if call:
        return S * ncdf(d1) - K * math.exp(-r * T) * ncdf(d2)
    return K * math.exp(-r * T) * ncdf(-d2) - S * ncdf(-d1)


def iv(S, K, T, r, prem, call):
    if not prem or T <= 0 or S <= 0:
        return None
    intr = max(0.0, S - K) if call else max(0.0, K - S)
    if prem <= intr * 1.002:
        return None
    lo, hi = 0.005, 5.0
    for _ in range(60):
        m = (lo + hi) / 2
        if bs(S, K, T, m, call, r) < prem:
            lo = m
        else:
            hi = m
    v = (lo + hi) / 2
    return None if v > 4.9 else v


# ── avaliação de uma combinação ─────────────────────────────────────────────

def _payoff_fn(legs, spot, r, t_front, sig_default):
    """f(S) por ação no vencimento mais curto. Pernas de vencimento mais longo são marcadas por Black-Scholes
    com a VI da própria série (ou a do ativo). Perna de ação (tipo 'ACAO', preço = spot) vale S."""
    parts = []
    for side, o, q in legs:
        sg = 1 if side == 'C' else -1
        px = o['ask'] if side == 'C' else o['bid']
        if o['tipo'] == 'ACAO':
            parts.append((sg * q, 0.0, None, 0.0, None, px))
            continue
        call = o['tipo'] == 'CALL'
        rem = (o['T'] - t_front) if o['T'] > t_front + 1e-9 else 0.0
        v = None
        if rem > 0:
            mid = ((o['bid'] or 0) + (o['ask'] or 0)) / 2 if (o['bid'] and o['ask']) else (o['ask'] or o['bid'])
            v = iv(spot, o['strike'], o['T'], r, mid, call) or sig_default
        parts.append((sg * q, o['strike'], call, rem, v, px))

    def f(S):
        tot = 0.0
        for w, K, call, rem, v, px in parts:
            if call is None:
                val = S
            else:
                val = bs(S, K, rem, v, call, r) if rem > 0 else (max(0.0, S - K) if call else max(0.0, K - S))
            tot += w * (val - px)
        return tot
    return f


def vega_legs(legs, spot, r, sig):
    """Vega líquido da montagem por ação (R$ por 1,00 de volatilidade; ÷100 = por ponto percentual).
    Positivo = compra volatilidade (ganha se a VI subir); negativo = vende volatilidade."""
    tot = 0.0
    for s, o, q in legs:
        if o['tipo'] != 'ACAO':
            tot += (1 if s == 'C' else -1) * q * vega_bs(spot, o['strike'], o['T'], sig, r)
    return tot


def delta_legs(legs, spot, r, sig):
    """Delta líquido da montagem por ação (Black-Scholes com a VI ATM): + ganha se o papel sobe, − se cai. Ação = ±1."""
    tot = 0.0
    for s, o, q in legs:
        sg = (1 if s == 'C' else -1) * q
        if o['tipo'] == 'ACAO':
            tot += sg
            continue
        K, T, call = o['strike'], o['T'], o['tipo'] == 'CALL'
        if T <= 0 or sig <= 0:
            d = (1.0 if spot > K else 0.0) if call else (-1.0 if spot < K else 0.0)
        else:
            d1 = (math.log(spot / K) + (r + sig * sig / 2) * T) / (sig * math.sqrt(T))
            d = ncdf(d1) if call else ncdf(d1) - 1.0
        tot += sg * d
    return tot


def theta_legs(legs, spot, r, sig):
    """Theta líquido da montagem por ação e por dia corrido (Black-Scholes com a VI ATM): quanto a posição ganha (+) ou
    perde (−) com a passagem de um dia, com o papel parado. A perna de ação não tem theta."""
    dt, tot = 1 / 365, 0.0
    for s, o, q in legs:
        if o['tipo'] == 'ACAO':
            continue
        call, K, T = o['tipo'] == 'CALL', o['strike'], o['T']
        hoje = bs(spot, K, T, sig, call, r)
        amanha = bs(spot, K, T - dt, sig, call, r) if T > dt else (max(0.0, spot - K) if call else max(0.0, K - spot))
        tot += (1 if s == 'C' else -1) * q * (amanha - hoje)
    return tot


def vega_bs(S, K, T, v, r):
    if T <= 0 or v <= 0 or S <= 0 or K <= 0:
        return 0.0
    sq = v * math.sqrt(T)
    d1 = (math.log(S / K) + (r + v * v / 2) * T) / sq
    return S * math.exp(-d1 * d1 / 2) / math.sqrt(2 * math.pi) * math.sqrt(T)


def _lognorm_cdf(S, spot, mu, sd):
    if S <= 0:
        return 0.0
    return ncdf((math.log(S / spot) - mu) / sd)


def vies_payoff(f, ks, spot):
    """Viés pelo formato do payoff, comparando as duas pontas da curva (bem abaixo e bem acima do spot):
    a ponta de cima melhor que a de baixo = ALTA (perde se cai); a de baixo melhor que a de cima = BAIXA (perde se sobe);
    pontas parecidas (strangle, condor, borboleta…) = NEUTRO."""
    a = f(min(spot / 1.5, ks[0]))
    b = f(max(spot * 1.5, ks[-1]))
    s = abs(a) + abs(b)
    if s < 1e-9:
        return 'neutro'
    q = (b - a) / s
    return 'alta' if q > 0.4 else ('baixa' if q < -0.4 else 'neutro')


def avalia(legs, spot, r, sig, t_front, ev_pts, calendario=False, f=None):
    """Métricas da combinação. legs = [(lado 'C'|'V', opção, qtd)]."""
    f = f or _payoff_fn(legs, spot, r, t_front, sig)
    ks = sorted({o['strike'] for _, o, _ in legs})
    if calendario:
        lo, hi = spot * 0.35, spot * 2.2
        pts = sorted(set([0.01] + [lo + (hi - lo) * i / 160 for i in range(161)] + ks))
    else:
        pts = [0.01] + ks + [ks[-1] * 1.5 + 1]
    vals = [f(s) for s in pts]
    slope = f(pts[-1] + 1.0) - vals[-1]
    cred = sum((o['bid'] if s == 'V' else -o['ask']) * q for s, o, q in legs if o['tipo'] != 'ACAO')
    ilim_g, ilim_p = slope > 1e-6, slope < -1e-6
    mx, mn = max(vals), min(vals)
    lucro = None if ilim_g else mx
    perda = None if ilim_p else max(0.0, -mn)

    # breakevens e POP (lognormal) pelos segmentos lineares
    T = max(t_front, 1 / 365)
    mu, sd = (r - sig * sig / 2) * T, sig * math.sqrt(T)
    bes, pop = [], 0.0
    segs = list(zip(pts[:-1], pts[1:], vals[:-1], vals[1:]))
    segs.append((pts[-1], None, vals[-1], None))
    for a, b, fa, fb in segs:
        if b is None:                                   # cauda à direita: f(a) + slope·(S − a)
            if fa > 0 and slope >= 0:
                pop += 1 - _lognorm_cdf(a, spot, mu, sd)
            elif fa > 0 and slope < 0:
                z = a + fa / -slope
                bes.append(z)
                pop += _lognorm_cdf(z, spot, mu, sd) - _lognorm_cdf(a, spot, mu, sd)
            elif fa <= 0 and slope > 0:
                z = a + -fa / slope
                bes.append(z)
                pop += 1 - _lognorm_cdf(z, spot, mu, sd)
            continue
        if (fa > 0) != (fb > 0) and abs(fb - fa) > 1e-12:
            z = a + (b - a) * (0 - fa) / (fb - fa)
            bes.append(z)
            if fa > 0:
                pop += _lognorm_cdf(z, spot, mu, sd) - _lognorm_cdf(a, spot, mu, sd)
            else:
                pop += _lognorm_cdf(b, spot, mu, sd) - _lognorm_cdf(z, spot, mu, sd)
        elif fa > 0 and fb > 0:
            pop += _lognorm_cdf(b, spot, mu, sd) - _lognorm_cdf(a, spot, mu, sd)
    # lucro na faixa [0, 0.01] é desprezível
    ev = sum(f(s) for s in ev_pts) / len(ev_pts)

    mC = mP = 0.0
    for s, o, q in legs:
        if s == 'V' and o['tipo'] == 'ACAO':
            mC += q * spot                              # venda de ação a descoberto: garantia ≈ o valor do papel
        elif s == 'V':
            m = q * (0.15 * spot + o['bid'])
            if o['tipo'] == 'CALL':
                mC += m
            else:
                mP += m
    margem = max(mC, mP) if ilim_p else ((perda or 0) + cred if cred > 0 else 0.0)
    if perda is not None and perda <= 1e-6:
        rr = None                                       # sem perda
    elif lucro is None:
        rr = float('inf')
    else:
        rr = lucro / perda if perda else None
    return {'cred': cred, 'lucro': lucro, 'perda': perda, 'bes': [round(x, 2) for x in bes if x > 0.05],
            'pop': max(0.0, min(1.0, pop)), 'ev': ev, 'rr': rr, 'margem': margem,
            'ilim_g': ilim_g, 'ilim_p': ilim_p}


# ── módulos ───────────────────────────────────────────────────────────────

def _mod(legs):
    """Módulo = pernas + saldo (crédito > 0). A perna de ação (tipo 'ACAO') fica fora do saldo: o papel entra pelo spot e o
    saldo da montagem é o das opções."""
    net = sum((o['bid'] if s == 'V' else -o['ask']) * q for s, o, q in legs if o['tipo'] != 'ACAO')
    ks = [o['strike'] for _, o, _ in legs if o['tipo'] != 'ACAO'] or [o['strike'] for _, o, _ in legs]
    return {'legs': legs, 'net': net, 'lo': min(ks), 'hi': max(ks)}


def _perto(mods, spot, cap):
    if len(mods) <= cap:
        return mods
    return sorted(mods, key=lambda m: abs((m['lo'] + m['hi']) / 2 - spot))[:cap]


def _travas(lst, kind, wmax, spot, cap):
    out = []
    for i in range(len(lst)):
        for j in range(i + 1, len(lst)):
            a, b = lst[i], lst[j]
            w = b['strike'] - a['strike']
            if w < 0.01 or w > wmax + 1e-9:
                continue
            if kind == 'AC':      # alta crédito (PUT): vende K alto, compra K baixo
                if b['bid'] and a['ask']:
                    out.append(_mod([('V', b, 1), ('C', a, 1)]))
            elif kind == 'AD':    # alta débito (CALL): compra K baixo, vende K alto
                if a['ask'] and b['bid']:
                    out.append(_mod([('C', a, 1), ('V', b, 1)]))
            elif kind == 'BC':    # baixa crédito (CALL): vende K baixo, compra K alto
                if a['bid'] and b['ask']:
                    out.append(_mod([('V', a, 1), ('C', b, 1)]))
            elif kind == 'BD':    # baixa débito (PUT): compra K alto, vende K baixo
                if b['ask'] and a['bid']:
                    out.append(_mod([('C', b, 1), ('V', a, 1)]))
    # crédito precisa ser crédito; débito precisa ser débito (senão o dado está ruim)
    if kind in ('AC', 'BC'):
        out = [m for m in out if m['net'] > 0.005]
    else:
        out = [m for m in out if m['net'] < -0.005]
    return _perto(out, spot, cap)


def _perto_de(mods, x, cap, key=None):
    key = key or (lambda m: (m['lo'] + m['hi']) / 2)
    return sorted(mods, key=lambda m: abs(key(m) - x))[:cap]


def _escala(m, x):
    """Mesma estrutura com as quantidades multiplicadas (2× a trava)."""
    return m if x == 1 else _mod([(s, o, q * x) for s, o, q in m['legs']])


def _strangles(puts, calls, spot, wmax, vendido, livre, cap):
    """Strangles/straddles (PUT Kp ≤ CALL Kc) em volta do spot; vendido = −PUT −CALL, senão +PUT +CALL."""
    out = []
    lado = 'V' if vendido else 'C'
    for p in puts:
        if not (p['bid'] if vendido else p['ask']):
            continue
        if not livre and p['strike'] > spot * 1.03:
            continue
        for c in calls:
            if c['strike'] < p['strike'] - 1e-9 or c['strike'] - p['strike'] > 2 * wmax + 1e-9:
                continue
            if not (c['bid'] if vendido else c['ask']):
                continue
            if not livre and c['strike'] < spot * 0.97:
                continue
            m = _mod([(lado, p, 1), (lado, c, 1)])
            m['kp'], m['kc'] = p['strike'], c['strike']
            m['nome'] = ('Straddle' if abs(c['strike'] - p['strike']) < 0.011 else 'Strangle') + (' vendido' if vendido else ' comprado')
            out.append(m)
    return _perto(out, spot, cap)


def _borboletas(lst, wmax):
    """Borboletas compradas de asas iguais (+1 −2 +1)."""
    out = []
    n = len(lst)
    for i in range(n):
        for j in range(i + 1, n):
            for k in range(j + 1, n):
                a, b, c = lst[i], lst[j], lst[k]
                w1, w2 = b['strike'] - a['strike'], c['strike'] - b['strike']
                if w2 - w1 > 0.011:
                    break
                if abs(w2 - w1) <= 0.011 and w1 <= wmax + 1e-9 and a['ask'] and c['ask'] and b['bid']:
                    out.append(dict(_mod([('C', a, 1), ('V', b, 2), ('C', c, 1)]), corpo=b['strike']))
    return out


def _slides(lst, tipo, wmax):
    """Slide estrutural: CALL +K1 −K2 −K3 (strikes crescentes); PUT +K3 −K2 −K1 (decrescentes)."""
    out = []
    n = len(lst)
    for i in range(n):
        for j in range(i + 1, n):
            for k in range(j + 1, n):
                a, b, c = lst[i], lst[j], lst[k]
                if c['strike'] - a['strike'] > 2 * wmax + 1e-9:
                    break
                if tipo == 'CALL':
                    if a['ask'] and b['bid'] and c['bid']:
                        out.append(dict(_mod([('C', a, 1), ('V', b, 1), ('V', c, 1)]), nome='Slide de CALL'))
                elif c['ask'] and b['bid'] and a['bid']:
                    out.append(dict(_mod([('C', c, 1), ('V', b, 1), ('V', a, 1)]), nome='Slide de PUT'))
    return out


def assinatura(legs):
    """Formato da estrutura: pernas em ordem de (vencimento, strike, tipo) → [(0 = venc. curto | 1 = longo, tipo, lado, qtd)].
    Duas montagens com a mesma assinatura têm a mesma "forma" de curva; só os pontos de inflexão (strikes) mudam."""
    e0 = min(o['exp'] for _, o, _ in legs)
    ls = sorted(legs, key=lambda x: (x[1]['exp'], x[1]['strike'], x[1]['tipo'], x[0]))
    return [[0 if o['exp'] == e0 else 1, o['tipo'], s, q] for s, o, q in ls]


def _merge(*mods):
    """Junta as pernas; recusa se a mesma série aparecer comprada e vendida (as pernas se anulariam)."""
    acc = {}
    for m in mods:
        for s, o, q in m['legs']:
            k = o['symbol']
            if k in acc:
                if acc[k][0] != s:
                    return None
                acc[k] = (s, o, acc[k][2] + q)
            else:
                acc[k] = (s, o, q)
    return list(acc.values())


class _Parar(Exception):
    pass


def busca(chain_front, spot, r, t_front, params, chain_back=None, t_back=None):
    """Varre as combinações. params['deadline'] (time.monotonic) interrompe a varredura e devolve o que já achou
    (params['_info']['truncado'] = True). params['_info'] recebe também a faixa de breakevens possível no ajuste fino."""
    params['_rows'] = []
    params['_cont'] = {}
    params['_info'] = {}
    try:
        return _busca(chain_front, spot, r, t_front, params, chain_back, t_back)
    except _Parar:
        params['_info']['truncado'] = True
        return params['_rows'], params['_cont']


def _busca(chain_front, spot, r, t_front, params, chain_back=None, t_back=None):
    """chain_front/back = {'CALL': [opt…], 'PUT': [opt…]} já filtradas e ordenadas por strike.
    opt = {symbol, strike, bid, ask, tipo, T, vol_fin} (bid/ask None quando não há preço executável).
    params: combos (set de ids), vies, c_min, c_max, perda_max, pop_min, rr_min, wmax, sig."""
    sig = params['sig']
    wmax = params['wmax']
    combos = params['combos']
    vies_ok = params['vies']
    c_min, c_max = params['c_min'], params['c_max']
    perda_lim, pop_min, rr_min = params['perda_max'], params['pop_min'], params['rr_min']
    vol_f = params.get('vol') or 'qualquer'     # alta = só quem vende vol (vega ≤ faixa neutra); baixa = só quem compra
    ref = params.get('refino')          # ajuste fino: mesma assinatura + limites nos pontos de inflexão/BEs
    livre = bool(ref)                   # no refino, os limites do usuário mandam (sem as travas de distância ao spot)
    calls, puts = chain_front['CALL'], chain_front['PUT']
    BIG = 10 ** 6
    # Ajuste fino: com TODOS os strikes delimitados pelo usuário não há corte por proximidade do spot; com strikes livres
    # (só limites nos breakevens/pontos), os cortes ficam 4× maiores que na busca normal e o prazo (deadline) protege.
    full = bool(ref) and all(ref['ks'])
    mult = 1 if not ref else 4
    cp = lambda n: BIG if full else n * mult
    lim = (lambda l, n: l) if full else (lambda l, n: l[:n * mult])
    _pt = (lambda m, s_, n: m) if full else (lambda m, s_, n: _perto(m, s_, n * mult))
    _pd = (lambda m, x, n, key=None: sorted(m, key=key or (lambda q: (q['lo'] + q['hi']) / 2))) if full else \
          (lambda m, x, n, key=None: _perto_de(m, x, n * mult, key))
    deadline = params.get('deadline')
    info = params['_info']
    T = max(t_front, 1 / 365)
    ev_pts = [spot * math.exp((r - sig * sig / 2) * T + sig * math.sqrt(T) * _ND.inv_cdf((i + 0.5) / 120))
              for i in range(120)]

    CAP = BIG if full else 140 * mult
    AC = _travas(puts, 'AC', wmax, spot, CAP)
    BD = _travas(puts, 'BD', wmax, spot, CAP)
    AD = _travas(calls, 'AD', wmax, spot, CAP)
    BC = _travas(calls, 'BC', wmax, spot, CAP)

    rows, vistos, contagem = params['_rows'], set(), params['_cont']
    vband = 0.10 * vega_bs(spot, spot, t_front, sig, r)      # |vega| abaixo de 10% do vega de 1 opção ATM = neutro

    def tenta(cid, vies, mods, extra=None, calendario=False, sub=None, prop=None):
        if deadline and time.monotonic() > deadline:
            raise _Parar()
        net = sum(m['net'] for m in mods)
        preco = -net
        if c_min is not None and preco < c_min - 1e-9:
            return
        if c_max is not None and preco > c_max + 1e-9:
            return
        legs = _merge(*mods)
        if not legs:
            return
        pmap = {}                                       # série → índice da parte (módulo) a que a perna pertence
        for i, md in enumerate(mods):
            for _s, _o, _q in md['legs']:
                pmap.setdefault(_o['symbol'], i)
        if ref:
            if assinatura(legs) != ref['sig']:
                return
            ks = sorted({o['strike'] for _, o, _ in legs if o['tipo'] != 'ACAO'})
            if len(ks) != len(ref['ks']):
                return
            for k, lim in zip(ks, ref['ks']):
                if lim and not (lim[0] - 1e-9 <= k <= lim[1] + 1e-9):
                    return
            lg = ref.get('larg')
            if lg and not ((lg[0] is None or ks[-1] - ks[0] >= lg[0] - 1e-9) and (lg[1] is None or ks[-1] - ks[0] <= lg[1] + 1e-9)):
                return
        key = tuple(sorted((s, o['symbol'], q) for s, o, q in legs))
        if key in vistos:
            return
        vistos.add(key)
        vg = vega_legs(legs, spot, r, sig)
        if vol_f == 'alta' and vg > vband:
            return
        if vol_f == 'baixa' and vg < -vband:
            return
        f_ = _payoff_fn(legs, spot, r, t_front, sig)
        vies = vies_payoff(f_, sorted({o['strike'] for _, o, _ in legs}), spot)      # o viés vem do formato do payoff, não do nome da combinação
        if vies_ok != 'qualquer' and vies != vies_ok and not ref:
            return
        m = avalia(legs, spot, r, sig, t_front, ev_pts, calendario, f_)
        m['vega'] = vg
        m['vtipo'] = 'vende' if vg < -vband else ('compra' if vg > vband else 'neutro')
        if perda_lim is not None and (m['perda'] is None or m['perda'] > perda_lim + 1e-9):
            return
        if m['pop'] * 100 < pop_min - 1e-9:
            return
        if rr_min and m['rr'] is not None and m['rr'] < rr_min - 1e-9:
            return
        if m['lucro'] is not None and m['lucro'] <= 0.004:
            return                                      # nunca lucra
        if ref:                                         # faixa de breakevens possível com este formato (para avisar quando nada atende)
            seen = info.setdefault('bes_seen', {}).setdefault(len(m['bes']), {'n': 0, 'rng': [[b, b] for b in m['bes']]})
            seen['n'] += 1
            for iq, b in enumerate(m['bes']):
                seen['rng'][iq][0] = min(seen['rng'][iq][0], b)
                seen['rng'][iq][1] = max(seen['rng'][iq][1], b)
        if ref and ref.get('bes'):
            lims = ref['bes']
            if len(m['bes']) != len(lims):
                return
            for b, lim in zip(m['bes'], lims):
                if lim and not (lim[0] - 1e-9 <= b <= lim[1] + 1e-9):
                    return
        contagem[cid] = contagem.get(cid, 0) + 1
        # pernas por parte, SEM juntar séries repetidas: o strangle vendido sempre aparece com a CALL e a PUT, mesmo quando
        # uma delas cai na mesma série de uma perna de outra parte (a conta é a mesma; só a apresentação muda)
        plegs = [(s_, o_, q_, i_) for i_, md in enumerate(mods) for s_, o_, q_ in md['legs']]
        nome_c = COMBOS[cid][0] if cid in COMBOS else (params.get('cruzar') or {}).get('nome', 'Cruzamento')
        rows.append({'cid': cid, 'nome': nome_c + (extra or ''), 'vies': vies, 'legs': legs, 'm': m,
                     'preco': preco, 'sub': sub, 'pmap': pmap, 'plegs': plegs, 'pnomes': [md.get('nome') for md in mods],
                     'cz_prop': prop})

    def quer(cid):
        return cid in combos

    # 1 · alta crédito + baixa débito
    if quer(1):
        for a in AC:
            for b in BD:
                tenta(1, 'neutro', [a, b])
    # 2 · CALL a seco + trava de baixa crédito acima
    if quer(2):
        for o in calls:
            if not o['ask']:
                continue
            mo = _mod([('C', o, 1)])
            for b in BC:
                if b['lo'] > o['strike'] + 1e-9:
                    tenta(2, 'alta', [mo, b])
    # 3 · PUT a seco + trava de alta crédito abaixo
    if quer(3):
        for o in puts:
            if not o['ask']:
                continue
            mo = _mod([('C', o, 1)])
            for a in AC:
                if a['hi'] < o['strike'] - 1e-9:
                    tenta(3, 'baixa', [mo, a])
    # 4 · Ladder de CALLs + trava de baixa crédito
    if quer(4):
        lad = []
        n = len(calls)
        for i in range(n):
            for j in range(i + 1, n):
                for k in range(j + 1, n):
                    a, b, c = calls[i], calls[j], calls[k]
                    if c['strike'] - a['strike'] > 2 * wmax + 1e-9:
                        break
                    if a['ask'] and b['bid'] and c['bid']:
                        lad.append(_mod([('C', a, 1), ('V', b, 1), ('V', c, 1)]))
        for L in _pt(lad, spot, 70):
            k2 = sorted(o['strike'] for _, o, _ in L['legs'])[1]
            for b in BC:
                if b['lo'] >= k2 - 1e-9:
                    tenta(4, 'alta', [L, b])
    # 5 · Seagull de baixa + trava de baixa (crédito ou débito)
    if quer(5):
        sgb = []
        for i in range(len(puts)):
            for j in range(i + 1, len(puts)):
                p1, p2 = puts[i], puts[j]
                if p2['strike'] - p1['strike'] > wmax + 1e-9 or not (p2['ask'] and p1['bid']):
                    continue
                for c in calls:
                    if c['strike'] > p2['strike'] + 1e-9 and c['bid'] and c['strike'] - p2['strike'] <= 2 * wmax + 1e-9:
                        sgb.append(dict(_mod([('C', p2, 1), ('V', p1, 1), ('V', c, 1)]), nome='Seagull de baixa'))
        for S_ in _pt(sgb, spot, 80):
            for b in BC:
                tenta(5, 'baixa', [S_, b], ' (trava crédito)')
            for b in BD:
                tenta(5, 'baixa', [S_, b], ' (trava débito)')
    # 6 · Iron Condor (assimétrico)
    if quer(6):
        for a in AC:
            for b in BC:
                if a['hi'] < b['lo'] - 1e-9:
                    tenta(6, 'neutro', [a, b])
    # 7 · Jade Lizard: PUT vendida + trava de baixa crédito acima
    if quer(7):
        for o in puts:
            if not o['bid'] or (not livre and o['strike'] > spot * 1.02):
                continue
            mo = _mod([('V', o, 1)])
            for b in BC:
                if b['lo'] > o['strike'] + 1e-9:
                    tenta(7, 'alta', [mo, b])
    # 8 · Jade Lizard invertido: CALL vendida + trava de alta crédito abaixo
    if quer(8):
        for o in calls:
            if not o['bid'] or (not livre and o['strike'] < spot * 0.98):
                continue
            mo = _mod([('V', o, 1)])
            for a in AC:
                if a['hi'] < o['strike'] - 1e-9:
                    tenta(8, 'baixa', [mo, a])
    # 9 · Borboleta financiada (CALLs, asas iguais)
    if quer(9):
        bfs = []
        n = len(calls)
        for i in range(n):
            for j in range(i + 1, n):
                for k in range(j + 1, n):
                    a, b, c = calls[i], calls[j], calls[k]
                    w1, w2 = b['strike'] - a['strike'], c['strike'] - b['strike']
                    if w2 - w1 > 0.011:
                        break
                    if abs(w2 - w1) <= 0.011 and w1 <= wmax + 1e-9 and a['ask'] and c['ask'] and b['bid']:
                        bfs.append(_mod([('C', a, 1), ('V', b, 2), ('C', c, 1)]))
        for B in _pt(bfs, spot, 70):
            corpo = sorted(o['strike'] for _, o, _ in B['legs'])[1]
            if corpo >= spot:
                for a in AC:
                    if a['hi'] <= B['lo'] + 1e-9:
                        tenta(9, 'alta', [B, a], ' (corpo acima · trava de alta crédito)')
            else:
                for b in BC:
                    if b['lo'] >= B['hi'] - 1e-9:
                        tenta(9, 'baixa', [B, b], ' (corpo abaixo · trava de baixa crédito)')
    # 10 · BWB + trava de crédito do outro lado
    if quer(10):
        bw_c, bw_p = [], []
        for lst, out, tipo in ((calls, bw_c, 'CALL'), (puts, bw_p, 'PUT')):
            n = len(lst)
            for i in range(n):
                for j in range(i + 1, n):
                    for k in range(j + 1, n):
                        a, b, c = lst[i], lst[j], lst[k]
                        w1, w2 = b['strike'] - a['strike'], c['strike'] - b['strike']
                        if c['strike'] - a['strike'] > 2 * wmax + 1e-9:
                            break
                        quebra = (w2 > w1 + 0.011) if tipo == 'CALL' else (w1 > w2 + 0.011)
                        if quebra and a['ask'] and c['ask'] and b['bid']:
                            out.append(_mod([('C', a, 1), ('V', b, 2), ('C', c, 1)]))
        for B in _pt(bw_c, spot, 60):        # CALL: asa larga acima → risco na alta
            for a in AC:
                if a['hi'] <= B['lo'] + 1e-9:
                    tenta(10, 'alta', [B, a], ' (BWB de CALL + trava de alta crédito)')
        for B in _pt(bw_p, spot, 60):        # PUT: asa larga abaixo → risco na queda
            for b in BC:
                if b['lo'] >= B['hi'] - 1e-9:
                    tenta(10, 'baixa', [B, b], ' (BWB de PUT + trava de baixa crédito)')
    # 11 · Backspread de CALL (−1 K1 +2 K2) + trava de alta crédito
    if quer(11):
        bks = []
        for i in range(len(calls)):
            for j in range(i + 1, len(calls)):
                a, b = calls[i], calls[j]
                if b['strike'] - a['strike'] > wmax + 1e-9:
                    break
                if a['bid'] and b['ask']:
                    bks.append(_mod([('V', a, 1), ('C', b, 2)]))
        for K_ in _pt(bks, spot, 70):
            for a in AC:
                if a['hi'] <= K_['lo'] + 1e-9:
                    tenta(11, 'alta', [K_, a])
    # 12 · Escada de travas (mesmo sentido)
    if quer(12):
        for d in AD:
            for a in AC:
                if a['hi'] <= d['lo'] + 1e-9:
                    tenta(12, 'alta', [d, a], ' de alta')
        for d in BD:
            for b in BC:
                if b['lo'] >= d['hi'] - 1e-9:
                    tenta(12, 'baixa', [d, b], ' de baixa')
    # 13 · Seagull de alta + trava de alta crédito
    if quer(13):
        sga = []
        for i in range(len(calls)):
            for j in range(i + 1, len(calls)):
                c2, c3 = calls[i], calls[j]
                if c3['strike'] - c2['strike'] > wmax + 1e-9 or not (c2['ask'] and c3['bid']):
                    continue
                for p in puts:
                    if p['strike'] < c2['strike'] - 1e-9 and p['bid'] and c2['strike'] - p['strike'] <= 2 * wmax + 1e-9:
                        sga.append(dict(_mod([('C', c2, 1), ('V', c3, 1), ('V', p, 1)]), nome='Seagull de alta'))
        for S_ in _pt(sga, spot, 80):
            k1 = min(o['strike'] for _, o, _ in S_['legs'] if o['tipo'] == 'PUT')
            for a in AC:
                if a['hi'] <= k1 + 1e-9:
                    tenta(13, 'alta', [S_, a])
    # 14 · Booster (ratio 1×2 de CALL) + trava de alta crédito
    if quer(14):
        bos = []
        for i in range(len(calls)):
            for j in range(i + 1, len(calls)):
                a, b = calls[i], calls[j]
                if b['strike'] - a['strike'] > wmax + 1e-9:
                    break
                if a['ask'] and b['bid']:
                    bos.append(_mod([('C', a, 1), ('V', b, 2)]))
        for B in _pt(bos, spot, 70):
            for a in AC:
                if a['hi'] <= B['lo'] + 1e-9:
                    tenta(14, 'alta', [B, a])
    # 15 · Calendário de CALL (2 vencimentos) + trava de crédito
    if quer(15) and chain_back:
        back = {round(o['strike'], 2): o for o in chain_back['CALL'] if o['ask']}
        cals = []
        for o in calls:
            ob = back.get(round(o['strike'], 2))
            if ob and o['bid'] and (livre or abs(o['strike'] / spot - 1) <= 0.06):
                cals.append(dict(_mod([('V', o, 1), ('C', ob, 1)]), nome='Calendário de CALL'))
        for C_ in _pt(cals, spot, 40 if livre else 8):
            k = C_['lo']
            for a in AC:
                if a['hi'] <= k + 1e-9:
                    tenta(15, 'alta', [C_, a], ' (trava de alta crédito)', calendario=True)
            for b in BC:
                if b['lo'] >= k - 1e-9:
                    tenta(15, 'baixa', [C_, b], ' (trava de baixa crédito)', calendario=True)

    # ── combinações com strangle/straddle, slide, strap/strip e strangle de cobertura ──
    cache = {}

    def sv():                                   # strangles/straddles vendidos (compartilhados por 16, 17 e 22)
        if 'sv' not in cache:
            cache['sv'] = _strangles(puts, calls, spot, wmax, True, livre, cp(30))
        return cache['sv']

    def trv(cap):                               # as 4 travas, só as mais perto do spot
        k = 'tr%d' % cap
        if k not in cache:
            cache[k] = [(t, _pt(lst, spot, cap)) for t, lst in (('AC', AC), ('AD', AD), ('BC', BC), ('BD', BD))]
        return cache[k]

    lo_k = lambda m: m['lo']
    hi_k = lambda m: m['hi']
    # 16 · strangle/straddle vendido pagando borboleta(s) na sequência da curva de ganho
    if quer(16):
        # o corpo (strike vendido ×2) de cada borboleta coincide com o strike do strangle: CALL fly em Kc, PUT fly em Kp
        bfc, bfp = _borboletas(calls, wmax), _borboletas(puts, wmax)
        larg = lambda m: m['hi'] - m['lo']
        for S_ in sv():
            up = _pd([b for b in bfc if abs(b['corpo'] - S_['kc']) < 0.011], 0, 12, larg)
            dn = _pd([b for b in bfp if abs(b['corpo'] - S_['kp']) < 0.011], 0, 12, larg)
            for b in up:
                tenta(16, 'alta', [S_, b], ' (borboleta de CALLs no strike da CALL vendida)', sub=S_['nome'] + ' + borboleta de CALLs (corpo na CALL vendida)')
            for b in dn:
                tenta(16, 'baixa', [S_, b], ' (borboleta de PUTs no strike da PUT vendida)', sub=S_['nome'] + ' + borboleta de PUTs (corpo na PUT vendida)')
            for b in lim(up, 8):
                for c in lim(dn, 8):
                    tenta(16, 'neutro', [S_, b, c], ' (duas borboletas)', sub=S_['nome'] + ' + borboletas dos dois lados (corpos nos strikes vendidos)')
    # 17 · strangle/straddle vendido + trava (4 tipos)
    if quer(17):
        for S_ in sv():
            for t, lst in trv(45):
                v, nm = TRV[t]
                for x in lst:
                    tenta(17, v, [S_, x], ' (' + nm + ')', sub=S_['nome'] + ' + ' + nm)
    # 18 · strangle/straddle comprado financiado por travas de crédito
    if quer(18):
        for S_ in _strangles(puts, calls, spot, wmax, False, livre, cp(30)):
            ab = _pd([a for a in AC if a['hi'] <= S_['kp'] + 1e-9], S_['kp'], 15, hi_k)
            ac = _pd([b for b in BC if b['lo'] >= S_['kc'] - 1e-9], S_['kc'], 15, lo_k)
            for a in ab:
                tenta(18, 'alta', [S_, a], ' (trava de alta crédito abaixo)', sub=S_['nome'] + ' + trava de alta crédito abaixo')
            for b in ac:
                tenta(18, 'baixa', [S_, b], ' (trava de baixa crédito acima)', sub=S_['nome'] + ' + trava de baixa crédito acima')
            for a in lim(ab, 10):
                for b in lim(ac, 10):
                    tenta(18, 'neutro', [S_, a, b], ' (duas travas de crédito)', sub=S_['nome'] + ' + travas de crédito dos dois lados')
    # 19 · Slide estrutural (CALL ou PUT) + trava
    if quer(19):
        for tipo, lst, v0 in (('CALL', calls, 'alta'), ('PUT', puts, 'baixa')):
            for S_ in _pt(_slides(lst, tipo, wmax), spot, 30):
                for t, tl in trv(35):
                    nm = TRV[t][1]
                    for x in tl:
                        tenta(19, v0, [S_, x], ' (Slide de ' + tipo + ' + ' + nm + ')', sub='Slide de ' + tipo + ' + ' + nm)
    # 20 · Strap / Strip (mesmo strike) + trava(s) de crédito
    if quer(20):
        pk = {round(o['strike'], 2): o for o in puts if o['ask']}
        sts = []
        for c in calls:
            p = pk.get(round(c['strike'], 2))
            if not (c['ask'] and p) or (not livre and abs(c['strike'] / spot - 1) > 0.05):
                continue
            for qc, qp, nm, v in ((2, 1, 'Strap', 'alta'), (1, 2, 'Strip', 'baixa')):
                m = _mod([('C', c, qc), ('C', p, qp)])
                m['k'], m['nome'], m['vies'] = c['strike'], nm, v
                sts.append(m)
        for S_ in _pt(sts, spot, 16):
            ab = _pd([a for a in AC if a['hi'] <= S_['k'] + 1e-9], S_['k'], 25, hi_k)
            ac = _pd([b for b in BC if b['lo'] >= S_['k'] - 1e-9], S_['k'], 25, lo_k)
            for a in ab:
                tenta(20, S_['vies'], [S_, a], ' (' + S_['nome'] + ' + trava de alta crédito)', sub=S_['nome'] + ' + trava de alta crédito abaixo')
            for b in ac:
                tenta(20, S_['vies'], [S_, b], ' (' + S_['nome'] + ' + trava de baixa crédito)', sub=S_['nome'] + ' + trava de baixa crédito acima')
            for a in lim(ab, 8):
                for b in lim(ac, 8):
                    tenta(20, S_['vies'], [S_, a, b], ' (' + S_['nome'] + ' + duas travas de crédito)', sub=S_['nome'] + ' + travas de crédito dos dois lados')
    # 21 · Strangle de cobertura = strangle COMPRADO bem ITM nas duas pontas (CALL Kc < spot < PUT Kp) no 2º vencimento,
    #      pago por 1× ou 2× trava(s) de crédito no 1º vencimento
    if quer(21) and chain_back:
        bc_ = [o for o in chain_back['CALL'] if o['ask'] and (livre or o['strike'] <= spot * 0.97)]
        bp_ = [o for o in chain_back['PUT'] if o['ask'] and (livre or o['strike'] >= spot * 1.03)]
        bc_ = _pd(bc_, spot * 0.95, 6, lambda o: o['strike'])
        bp_ = _pd(bp_, spot * 1.05, 6, lambda o: o['strike'])
        tcr = dict(trv(30))
        for c in bc_:
            for p in bp_:
                if p['strike'] <= c['strike'] + 1e-9:
                    continue
                S_ = dict(_mod([('C', c, 1), ('C', p, 1)]), nome='Strangle de cobertura (ITM comprado, venc. longo)')
                for t in ('AC', 'BC'):
                    v, nm = TRV[t]
                    for x in tcr[t]:
                        for n in (1, 2):
                            tenta(21, v, [S_, _escala(x, n)], ' (%d× %s)' % (n, nm), calendario=True, sub='Strangle ITM longo + %d× %s' % (n, nm))
                for x in lim(tcr['AC'], 8):
                    for y in lim(tcr['BC'], 8):
                        tenta(21, 'neutro', [S_, x, y], ' (trava de alta crédito + trava de baixa crédito)', calendario=True,
                              sub='Strangle ITM longo + travas de crédito dos dois lados')
    # 22 · CALL/PUT ITM comprada financiada por strangle/straddle vendido
    if quer(22):
        itm = [('CALL', o) for o in calls if o['ask'] and (livre or o['strike'] <= spot * 0.98)] + \
              [('PUT', o) for o in puts if o['ask'] and (livre or o['strike'] >= spot * 1.02)]
        itm_c = sorted([o for t, o in itm if t == 'CALL'], key=lambda o: abs(o['strike'] - spot))[:8]
        itm_p = sorted([o for t, o in itm if t == 'PUT'], key=lambda o: abs(o['strike'] - spot))[:8]
        for tipo, lst, v in (('CALL', itm_c, 'alta'), ('PUT', itm_p, 'baixa')):
            for o in lst:
                mo = dict(_mod([('C', o, 1)]), nome=tipo + ' ITM comprada')
                for S_ in sv():
                    tenta(22, v, [mo, S_], ' (' + tipo + ' ITM)', sub=tipo + ' ITM comprada + ' + S_['nome'])

    # ── 23–27: slides, boosters e strangle/straddle ──
    def slides2():                              # slides de CALL e de PUT mais perto do spot (compartilhados por 23, 24 e 26)
        if 'sl2' not in cache:
            cache['sl2'] = {t: _pt(_slides(lst, t, wmax), spot, 20) for t, lst in (('CALL', calls), ('PUT', puts))}
        return cache['sl2']

    def boosters():                             # Booster = +1 na opção mais perto do dinheiro, −2 na mais longe
        if 'bo' not in cache:
            bc, bp = [], []
            for i in range(len(calls)):
                for j in range(i + 1, len(calls)):
                    a, b = calls[i], calls[j]
                    if b['strike'] - a['strike'] > wmax + 1e-9:
                        break
                    if a['ask'] and b['bid']:
                        bc.append(dict(_mod([('C', a, 1), ('V', b, 2)]), nome='Booster de CALL'))
            for i in range(len(puts)):
                for j in range(i + 1, len(puts)):
                    a, b = puts[i], puts[j]             # a < b: compra a PUT de strike maior (b), vende 2 da menor (a)
                    if b['strike'] - a['strike'] > wmax + 1e-9:
                        break
                    if b['ask'] and a['bid']:
                        bp.append(dict(_mod([('C', b, 1), ('V', a, 2)]), nome='Booster de PUT'))
            cache['bo'] = {'CALL': _pt(bc, spot, 20), 'PUT': _pt(bp, spot, 20)}
        return cache['bo']
    vi = lambda t: 'alta' if t == 'CALL' else 'baixa'
    # 23 · Slide (CALL ou PUT) + strangle/straddle vendido
    # Cada parte tem que ser boa sozinha: o slide é montado com CRÉDITO e com o strike comprado perto do spot (a faixa de lucro começa
    # no dinheiro); o strangle vendido tem a PUT abaixo e a CALL acima do spot, até 10% de distância, com crédito de pelo menos 0,5% do
    # spot (sem strangle "longo" que não paga nada); e as faixas de lucro das duas partes se sobrepõem (os ganhos se somam ali).
    if quer(23):
        sl23 = {}
        for tipo, lst in (('CALL', calls), ('PUT', puts)):
            kc_ = (lambda m: m['lo']) if tipo == 'CALL' else (lambda m: m['hi'])     # strike comprado do slide
            cand = [m for m in _slides(lst, tipo, wmax) if m['net'] > 0.005 and (livre or abs(kc_(m) / spot - 1) <= 0.04)]
            sl23[tipo] = _pd(cand, spot, 25, kc_)
        st23 = [S for S in _strangles(puts, calls, spot, wmax, True, livre, cp(120))
                if livre or (spot * 0.90 <= S['kp'] < spot * 0.997 and spot * 1.003 < S['kc'] <= spot * 1.10 and S['net'] >= 0.005 * spot)]
        st23 = _pt(st23, spot, 30)
        for tipo, sl in sl23.items():
            for S_ in sl:
                for T_ in st23:
                    if not (T_['kp'] < S_['hi'] and T_['kc'] > S_['lo']):
                        continue                                # faixas de lucro sem sobreposição
                    tenta(23, vi(tipo), [S_, T_], ' (' + S_['nome'] + ' + ' + T_['nome'] + ')', sub=S_['nome'] + ' + ' + T_['nome'])
    # 24 · Booster (CALL ou PUT) + Slide (CALL ou PUT)
    if quer(24):
        for bt, bl in boosters().items():
            for st, sl in slides2().items():
                v = vi(bt) if bt == st else 'neutro'
                for B in bl:
                    for S_ in sl:
                        tenta(24, v, [B, S_], ' (' + B['nome'] + ' + ' + S_['nome'] + ')', sub=B['nome'] + ' + ' + S_['nome'])
    # 25 · Booster (CALL ou PUT) + strangle/straddle vendido
    if quer(25):
        for bt, bl in boosters().items():
            for B in bl:
                for T_ in sv():
                    tenta(25, vi(bt), [B, T_], ' (' + B['nome'] + ' + ' + T_['nome'] + ')', sub=B['nome'] + ' + ' + T_['nome'])
    # 26 · Slide de PUT (abaixo) + Slide de CALL (acima)
    if quer(26):
        sp_ = [m for m in _slides(puts, 'PUT', wmax) if livre or m['hi'] <= spot * 1.03]      # slide de PUT na metade de baixo
        sc_ = [m for m in _slides(calls, 'CALL', wmax) if livre or m['lo'] >= spot * 0.97]    # slide de CALL na metade de cima
        sp_ = _pd(sp_, spot, 25, hi_k)
        sc_ = _pd(sc_, spot, 25, lo_k)
        for P_ in sp_:
            for C_ in sc_:
                if P_['hi'] <= C_['lo'] + 1e-9:
                    tenta(26, 'neutro', [P_, C_], '', sub='Slide de PUT + Slide de CALL')
    # 27 · Straddle vendido (1º vencimento) financiando strangle comprado (2º vencimento)
    if quer(27) and chain_back:
        bp_ = [o for o in chain_back['PUT'] if o['ask']]
        bc_ = [o for o in chain_back['CALL'] if o['ask']]
        pk = {round(o['strike'], 2): o for o in puts if o['bid']}
        sds = []
        for c in calls:
            p = pk.get(round(c['strike'], 2))
            if c['bid'] and p and (livre or abs(c['strike'] / spot - 1) <= 0.06):
                sds.append(dict(_mod([('V', p, 1), ('V', c, 1)]), nome='Straddle vendido (venc. curto)'))
        for S_ in _pt(sds, spot, 8):
            k = S_['lo']
            dn = _pd([o for o in bp_ if k - 2 * wmax - 1e-9 <= o['strike'] < k - 1e-9], k, 12, lambda o: o['strike'])
            up = _pd([o for o in bc_ if k + 1e-9 < o['strike'] <= k + 2 * wmax + 1e-9], k, 12, lambda o: o['strike'])
            for pp in dn:
                for cc in up:
                    st = dict(_mod([('C', pp, 1), ('C', cc, 1)]), nome='Strangle comprado (venc. longo)')
                    tenta(27, 'neutro', [S_, st], '', calendario=True, sub='Straddle vendido curto + strangle comprado longo')
    # 28 · CALL comprada + trava de alta crédito (PUTs) · PUT comprada + trava de baixa crédito (CALLs)  (o lado oposto do #2/#3)
    if quer(28):
        for tipo, lst, tt, v in (('CALL', calls, 'AC', 'alta'), ('PUT', puts, 'BC', 'baixa')):
            tl = dict(trv(40))[tt]
            nm = TRV[tt][1]
            for o in _pd([o for o in lst if o['ask']], spot, 24, lambda q: q['strike']):
                mo = dict(_mod([('C', o, 1)]), nome=tipo + ' a seco')
                for x in tl:
                    tenta(28, v, [mo, x], ' (' + tipo + ' + ' + nm + ')', sub=tipo + ' comprada + ' + nm)
    # 29 · CALL ou PUT comprada financiada por straddle ATM vendido
    if quer(29):
        pk = {round(o['strike'], 2): o for o in puts if o['bid']}
        sds = []
        for c in calls:
            p = pk.get(round(c['strike'], 2))
            if c['bid'] and p:
                sds.append(dict(_mod([('V', p, 1), ('V', c, 1)]), nome='Straddle ATM vendido'))
        for S_ in _pt(sds, spot, 3):
            K = S_['lo']
            for tipo, lst, v in (('CALL', calls, 'alta'), ('PUT', puts, 'baixa')):
                cand = [o for o in lst if o['ask'] and abs(o['strike'] - K) > 0.011 and (livre or abs(o['strike'] - K) <= 3 * wmax + 1e-9)]
                sg = 1 if tipo == 'CALL' else -1             # lado OTM da opção em relação ao straddle: CALL acima de K, PUT abaixo de K
                otm = [o for o in cand if (o['strike'] - K) * sg > 0]
                itm = [o for o in cand if (o['strike'] - K) * sg < 0]
                for o in _pd(otm, K, 20, lambda q: q['strike']) + _pd(itm, K, 6, lambda q: q['strike']):
                    mo = dict(_mod([('C', o, 1)]), nome=tipo + ' a seco')
                    tenta(29, v, [mo, S_], ' (' + tipo + ' + straddle ATM vendido)', sub=tipo + ' comprada + straddle ATM vendido')
    # 32/33 · straddle (ATM) ou strangle COMPRADO financiado pela venda de uma CALL (1ª busca) ou de uma PUT (2ª busca)
    def comprado_financiado(cid, so_straddle):
        todos = _strangles(puts, calls, spot, wmax, False, livre, cp(80))
        base_ = [S for S in todos if (S['nome'].startswith('Straddle')) == so_straddle]
        base_ = _pt(base_, spot, 3 if so_straddle else 30)
        for S_ in base_:
            mid = (S_['kp'] + S_['kc']) / 2
            for tipo, lst in (('CALL', calls), ('PUT', puts)):
                cand = [o for o in lst if o['bid'] and (livre or abs(o['strike'] - mid) <= 3 * wmax + 1e-9)]
                for o in _pd(cand, mid, 18, lambda q: q['strike']):
                    mo = dict(_mod([('V', o, 1)]), nome=tipo + ' vendida')
                    tenta(cid, 'neutro', [S_, mo], ' (' + S_['nome'] + ' + ' + tipo + ' vendida)', sub=S_['nome'] + ' + ' + tipo + ' vendida')
    # Seagull (alta) / Fence (baixa) — mesma regra da Busca de Operações: trava de DÉBITO com a opção comprada perto do dinheiro,
    #   financiada (≥ 50% do custo) pela venda de uma opção OTM do outro lado; débito final ≤ 35% da largura da trava
    def gaivota(alta):
        out = []
        corta = (lambda l, n: l) if livre else (lambda l, n: l[:n])      # no ajuste fino, os limites do usuário mandam
        if alta:
            c_lo = [c for c in calls if c['ask'] and c['ask'] >= 0.10 and (livre or 0.97 * spot <= c['strike'] <= 1.06 * spot)]
            p_sell = [p for p in puts if p['bid'] and p['bid'] >= 0.05 and (livre or 0.85 * spot <= p['strike'] <= 0.97 * spot)]
            for c1 in corta(c_lo, 10):
                c_his = [c for c in calls if c['bid'] and c['bid'] >= 0.03 and c['strike'] > c1['strike']
                         and (livre or c['strike'] <= 1.15 * spot)]
                for c2 in corta(c_his, 8):
                    custo, larg = c1['ask'] - c2['bid'], c2['strike'] - c1['strike']
                    for p0 in p_sell:
                        if custo <= 0 or p0['strike'] >= c1['strike'] or p0['bid'] < 0.5 * custo:
                            continue
                        net = custo - p0['bid']
                        if larg - net <= 0 or net > 0.35 * larg:
                            continue
                        out.append(dict(_mod([('C', c1, 1), ('V', c2, 1), ('V', p0, 1)]), nome='Seagull'))
        else:
            p_lo = [p for p in puts if p['ask'] and p['ask'] >= 0.10 and (livre or 0.94 * spot <= p['strike'] <= 1.03 * spot)][::-1]
            c_sell = [c for c in calls if c['bid'] and c['bid'] >= 0.05 and (livre or 1.03 * spot <= c['strike'] <= 1.15 * spot)]
            for p1 in corta(p_lo, 10):
                p_his = [p for p in puts if p['bid'] and p['bid'] >= 0.03 and p['strike'] < p1['strike']
                         and (livre or p['strike'] >= 0.85 * spot)][::-1]
                for p2 in corta(p_his, 8):
                    custo, larg = p1['ask'] - p2['bid'], p1['strike'] - p2['strike']
                    for c0 in c_sell:
                        if custo <= 0 or c0['strike'] <= p1['strike'] or c0['bid'] < 0.5 * custo:
                            continue
                        net = custo - c0['bid']
                        if larg - net <= 0 or net > 0.35 * larg:
                            continue
                        out.append(dict(_mod([('C', p1, 1), ('V', p2, 1), ('V', c0, 1)]), nome='Fence'))
        return _pt(out, spot, 30)

    # Seagull alavancada (alta) / Fence alavancada (baixa) — mesma regra da Busca de Operações:
    #   vende 1 PUT (seagull) ou 1 CALL (fence) no 2º strike ITM e, com o prêmio, monta N travas de DÉBITO de asa fixa de 2 pontos
    #   (CALLs na seagull, PUTs na fence), N = piso(prêmio da vendida ÷ custo da trava)
    def alavancada(alta):
        ASA = 2.0
        if alta:
            sp = [o for o in puts if o['bid'] and o['bid'] >= 0.05 and o['strike'] >= spot]
            bp = [o for o in calls if o['ask'] and o['ask'] >= 0.03 and (livre or 0.98 * spot <= o['strike'] <= 1.05 * spot)]
            wl, tipo = calls, 'CALL'
        else:
            sp = [o for o in reversed(calls) if o['bid'] and o['bid'] >= 0.05 and o['strike'] <= spot]
            bp = [o for o in puts if o['ask'] and o['ask'] >= 0.03 and (livre or 0.95 * spot <= o['strike'] <= 1.02 * spot)]
            wl, tipo = puts, 'PUT'
        sp = sp if livre else sp[1:2]                  # 2º strike ITM, exatamente
        bp = _pd(bp, spot, 8, lambda o: o['strike'])
        mods = []
        for s in sp:
            for b in bp:
                oth = [o for o in wl if o['bid'] and ((o['strike'] > b['strike']) if alta else (o['strike'] < b['strike']))]
                if not oth:
                    continue
                w = min(oth, key=lambda o: abs(o['strike'] - (b['strike'] + (ASA if alta else -ASA))))
                custo = b['ask'] - w['bid']
                if custo <= 0.01:
                    continue
                n = int(s['bid'] // custo)
                if n < 1 or n > 20:
                    continue
                mods.append(dict(_mod([('V', s, 1), ('C', b, n), ('V', w, n)]),
                                 nome=('Seagull alavancada' if alta else 'Fence alavancada') + ' (%d× trava de %s)' % (n, tipo)))
        return mods

    # Slide com crédito e o strike comprado perto do spot (CALL: K1 = menor; PUT: K3 = maior), como no #23
    def slides_cred(tipo):
        k = 'slc' + tipo
        if k not in cache:
            lst = calls if tipo == 'CALL' else puts
            kc_ = (lambda m: m['lo']) if tipo == 'CALL' else (lambda m: m['hi'])
            cand = [m for m in _slides(lst, tipo, wmax) if livre or (m['net'] > 0.005 and abs(kc_(m) / spot - 1) <= 0.06)]
            cache[k] = _pd(cand, spot, 25, kc_)
        return cache[k]

    # 36–39 · Fence / Seagull (normal ou alavancada) + Slide estrutural: Fence com Slide de CALL, Seagull com Slide de PUT
    for cid, alav, alta in ((36, False, False), (37, False, True), (38, True, False), (39, True, True)):
        if not quer(cid):
            continue
        base_ = alavancada(alta) if alav else gaivota(alta)
        tipo = 'PUT' if alta else 'CALL'
        for M in base_:
            for S_ in slides_cred(tipo):
                tenta(cid, 'alta' if alta else 'baixa', [M, S_], ' (' + M['nome'] + ' + Slide de ' + tipo + ')',
                      sub=M['nome'].split(' (')[0] + ' + Slide de ' + tipo)
    if quer(32):
        comprado_financiado(32, True)
    if quer(33):
        comprado_financiado(33, False)

    # 🔀 Cruzar estruturas (cid 0): A × B linha a linha, em cada proporção, só os pares que passam no pré-filtro do encaixe
    cz = params.get('cruzar')
    if cz:
        def perfis(lst, fam):
            out = []
            for M in lst:
                P = _cz_perfil(M, spot, r, t_front, sig)
                P['fam'] = fam
                out.append((M, P))
            return out
        PA, PB = perfis(cz['A'], cz['fam_a']), perfis(cz['B'], cz['fam_b'])
        sd = max(2 * sig * math.sqrt(T), 0.08)
        cz['W'] = (spot * math.exp(-sd), spot * math.exp(sd))
        kk = sorted({o['strike'] for o in calls + puts})
        dif = sorted(b - a for a, b in zip(kk, kk[1:]) if b - a > 0.005)
        cz['passo'] = dif[len(dif) // 2] if dif else 0      # intervalo típico entre strikes
        info['cz_pares'] = info['cz_aprov'] = info['cz_dom'] = 0
        livre_cz = bool(ref)                               # ajuste fino: a forma já está escolhida; os limites do usuário mandam
        gw = [cz['W'][0] + (cz['W'][1] - cz['W'][0]) * i / 60 for i in range(61)]
        mets_p = {}

        def rr_faixa(f):                                 # retorno ÷ risco dentro da faixa provável (as caudas extremas não entram)
            v = [f(s) for s in gw]
            lw, pw = max(0.0, max(v)), max(0.0, -min(v))
            return lw / pw if pw > 1e-6 else 99.0

        def parte_m(M):                                  # POP e retorno/risco da parte sozinha (não mudam com a escala)
            k = id(M)
            if k not in mets_p:
                cal_ = any(o['T'] > t_front + 1e-9 for _, o, _ in M['legs'])
                f = _payoff_fn(M['legs'], spot, r, t_front, sig)
                mets_p[k] = {'pop': avalia(M['legs'], spot, r, sig, t_front, ev_pts, cal_, f)['pop'], 'rrw': rr_faixa(f)}
            return mets_p[k]
        info['cz_auto'] = 0
        gv = {}

        def gregas(M):                                   # vega, theta e delta da parte com quantidade 1 (escalam com a proporção)
            k = id(M)
            if k not in gv:
                gv[k] = (vega_legs(M['legs'], spot, r, sig), theta_legs(M['legs'], spot, r, sig), delta_legs(M['legs'], spot, r, sig))
            return gv[k]
        v_res = cz.get('vega')                           # Neutralizar vega: resíduo máx. (% do vega da maior parte) ou None
        d_res = cz.get('delta')                          # Neutralizar delta: idem para o delta
        auto_v = (v_res is not None or d_res is not None) and not livre_cz
        d_piso = 0.03                                    # delta líquido até 0,03 por unidade (3 ações por lote de 100) já é neutro

        def props_par(Ma, Mb):
            """Proporção automática: a que deixa vega e/ou delta mais perto de zero dentro do resíduo; [] = nenhuma serve."""
            if not auto_v:
                return cz['props']
            (va, ta, da), (vb, tb, db) = gregas(Ma), gregas(Mb)
            if v_res is not None and va * vb >= 0:       # as duas compram (ou vendem) volatilidade: não há como zerar o vega
                return []
            melhor = None
            for qa, qb in CZ_PROPS_VEGA:
                nota = 0.0
                if v_res is not None:
                    rv = abs(qa * va + qb * vb) / max(abs(qa * va), abs(qb * vb))
                    if rv > v_res / 100 + 1e-9 or qa * ta + qb * tb <= 0:
                        continue                         # vega não fecha na tolerância, ou o par perde com o tempo (theta ≤ 0)
                    nota = max(nota, rv / max(v_res / 100, 0.01))
                if d_res is not None:
                    dn = abs(qa * da + qb * db)
                    lim = max(d_res / 100 * max(abs(qa * da), abs(qb * db)), d_piso)
                    if dn > lim + 1e-9:
                        continue
                    nota = max(nota, dn / max(lim, 1e-6))
                if melhor is None or (nota, qa + qb) < melhor[0]:
                    melhor = ((nota, qa + qb), (qa, qb))
            return [melhor[1]] if melhor else []
        for Ma, A_ in PA:
            for Mb, B_ in PB:
                # a mesma montagem dos dois lados (só multiplica) ou a mesma série/ação comprada de um lado e vendida do
                # outro (as pernas se anulam) não é par
                if Ma is Mb or _merge(Ma, Mb) is None:
                    continue
                pp = props_par(Ma, Mb)
                if auto_v and not pp:
                    info['cz_pares'] += 1
                    info['cz_auto'] += 1
                    continue
                for qa, qb in pp:
                    info['cz_pares'] += 1
                    if not livre_cz and not cz_par_ok(A_, B_, qa, qb, cz, spot):
                        continue
                    info['cz_aprov'] += 1
                    ma = dict(_escala(Ma, qa), nome=('%d× ' % qa if qa > 1 else '') + Ma['nome'])
                    mb = dict(_escala(Mb, qb), nome=('%d× ' % qb if qb > 1 else '') + Mb['nome'])
                    n0 = len(rows)
                    tenta(0, 'neutro', [ma, mb], ' (%d:%d)' % (qa, qb), calendario=bool(Ma.get('cal') or Mb.get('cal')),
                          sub='%s + %s (%d:%d)' % (Ma['nome'], Mb['nome'], qa, qb), prop='%d:%d' % (qa, qb))
                    if len(rows) == n0:
                        continue
                    # Coerência: o par precisa ganhar de CADA parte sozinha em POP ou em retorno/risco na faixa provável —
                    # senão é melhor montar só aquela parte (o cruzamento só alavancaria a mesma aposta)
                    x = rows[-1]
                    x['m']['theta'] = theta_legs(x['legs'], spot, r, sig)
                    x['m']['delta'] = delta_legs(x['legs'], spot, r, sig)
                    pa, pb = parte_m(Ma), parte_m(Mb)
                    rrc = rr_faixa(_payoff_fn(x['legs'], spot, r, t_front, sig))
                    x['cz_cmp'] = {'pop': [x['m']['pop'], pa['pop'], pb['pop']], 'rrw': [rrc, pa['rrw'], pb['rrw']]}
                    if cz.get('dom', True) and any(x['m']['pop'] <= P['pop'] + 1e-9 and rrc <= P['rrw'] + 1e-9 for P in (pa, pb)):
                        rows.pop()
                        contagem[0] -= 1
                        info['cz_dom'] += 1

    return rows, contagem


# ══ Cruzar estruturas (aba 🔀 da Busca › Complexos) ═══════════════════════════════════════════════════════════════
# Duas estruturas da Busca de Operações (abas Comuns e Avançadas), cada uma com as próprias regras de montagem, cruzadas
# linha a linha no mesmo vencimento. Antes de calcular o par, um PRÉ-FILTRO pelo "modo de encaixe" (como os dois gráficos
# devem se combinar) e, opcionalmente, um encaixe específico do par; só os pares coerentes chegam à avaliação.

CZ_FAM = {
    'DA': 'Direcional comprada de alta', 'DB': 'Direcional comprada de baixa',
    'CA': 'Crédito de alta', 'CB': 'Crédito de baixa',
    'NV': 'Neutra vendida (platô no meio)', 'NC': 'Neutra comprada (V)',
    'RT': 'Ratio (uma cauda descoberta)',
}

# (op da Busca de Operações, nome, família). Fora: box e sintéticos (sem formato de lucro próprio para cruzar).
CZ_OPS = [
    ('call_seco', 'CALL a seco', 'DA'), ('trava_alta', 'Trava de alta débito', 'DA'), ('seagull', 'Seagull (Gaivota)', 'DA'),
    ('seagull_alta', 'Seagull de alta (Δ)', 'DA'), ('adj_call_seagull', 'Seagull alta ajustada', 'DA'),
    ('seagull_alavancada', 'Seagull alavancada', 'DA'), ('christmas_tree', 'Christmas Tree', 'DA'), ('zebra', 'ZEBRA', 'DA'),
    ('boi_coberto', 'Boi Coberto', 'DA'), ('vaca_revertida', 'Vaca Revertida', 'DA'),
    ('put_seco', 'PUT a seco', 'DB'), ('trava_baixa', 'Trava de baixa débito', 'DB'), ('fence', 'Fence (Cerca)', 'DB'),
    ('seagull_baixa', 'Seagull de baixa (Δ)', 'DB'), ('adj_put_seagull', 'Seagull baixa ajustada', 'DB'),
    ('fence_alavancada', 'Fence alavancada', 'DB'), ('put_backspread', 'Put Backspread', 'DB'), ('boi_put', 'Boi com PUT 1×2', 'DB'),
    ('vaca_put', 'Vaca de Baixa (PUTs)', 'DB'),
    ('venda_put_itm', 'Venda de PUT', 'CA'), ('trava_alta_credito', 'Trava de alta crédito', 'CA'),
    ('jade_lizard', 'Jade Lizard', 'CA'), ('jade_lizard_turbo', 'Jade Lizard turbinada', 'CA'), ('vaca_alta_put', 'Vaca de Alta com PUT', 'CA'),
    ('trava_baixa_credito', 'Trava de baixa crédito', 'CB'), ('vaca_tradicional', 'Vaca Tradicional', 'CB'),
    ('straddle_vendido', 'Straddle vendido', 'NV'), ('strangle_vendido', 'Strangle vendido', 'NV'),
    ('iron_condor', 'Iron Condor', 'NV'), ('iron_butterfly', 'Iron Butterfly', 'NV'), ('condor', 'Condor', 'NV'),
    ('borboleta', 'Borboleta', 'NV'), ('borboleta_otm', 'Borboleta OTM', 'NV'), ('borboleta_delta', 'Borboleta (Δ)', 'NV'),
    ('broken_wing', 'Broken Wing Butterfly', 'NV'), ('vaca_travada', 'Vaca Travada', 'NV'),
    ('guts_short', 'Guts (short)', 'NV'), ('strangle_itm', 'Strangle ITM (vendido)', 'NV'),
    ('straddle_comprado', 'Straddle comprado', 'NC'), ('strangle_comprado', 'Strangle comprado', 'NC'),
    ('guts_long', 'Guts (long)', 'NC'), ('strap', 'Strap', 'NC'), ('strip', 'Strip', 'NC'),
    ('trava_credito', 'Ratio CALL 1×2 / 2×3 (compra mais que vende)', 'DA'), ('ratio_spread', 'Ratio Spread (1×2)', 'RT'), ('stock_repair', 'Reparo (1×2)', 'RT'),
    ('ladder_call', 'Ladder (CALLs)', 'RT'),
    ('slide_estrutural', 'Slide estrutural c/ CALL', 'RT'), ('slide_estrutural_put', 'Slide estrutural c/ PUT', 'RT'),
    ('monster_slide', 'Monster Slide', 'RT'), ('broken_wings_short_put', 'Broken Wings Short Put', 'RT'),
    ('broken_wings_short_call', 'Broken Wings Short Call', 'RT'),
    ('strangle_cobertura', 'Strangle de Cobertura', 'NC'),
]
# Com ação: o papel entra pelo spot e a família sai do formato equivalente em opções (ação + PUT = CALL; ação − CALL = PUT vendida…).
CZ_OPS_ACAO = [
    ('collar', 'Collar (ação + PUT − CALL)', 'DA'), ('protective_put', 'Protective Put (ação + PUT)', 'DA'),
    ('collar_baixa', 'Collar de baixa', 'DB'),
    ('venda_coberta', 'Venda coberta (ação − CALL)', 'CA'),
    ('covered_put', 'Covered Put (−ação − PUT)', 'CB'),
]
# Dois vencimentos (curto → longo): família pelo FORMATO no vencimento curto (pernas longas marcadas por Black-Scholes), não
# pela intenção — calendário de alta/baixa e Booster têm formato de tenda (perdem nas duas pontas) e entram como neutra vendida.
CZ_OPS_CAL = [
    ('calendar_spread', 'Calendário', 'NV'), ('neutral_calendar', 'Calendário neutro', 'NV'),
    ('double_calendar', 'Double Calendar', 'NV'), ('double_diagonal', 'Double Diagonal', 'NV'),
    ('bull_calendar', 'Calendário de alta', 'NV'), ('bear_calendar', 'Calendário de baixa', 'NV'),
    ('booster_leao_call', 'Booster Leão CALL', 'NV'), ('booster_leao_put', 'Booster Leão PUT', 'NV'),
    ('straddle_strangle_swap', 'Straddle × Strangle (swap)', 'NV'), ('straddle_ha_dual', 'Straddle HA duplo', 'NV'),
    ('diagonal_spread', 'Diagonal', 'DA'), ('pmcc', 'PMCC (Poor Man’s Covered Call)', 'DA'),
    ('bull_straddle_ha', 'Straddle HA de alta', 'DA'),
    ('pmcp', 'PMCP (Poor Man’s Covered Put)', 'DB'), ('bear_straddle_ha', 'Straddle HA de baixa', 'DB'),
    ('straddle_long_put', 'Straddle + PUT longa', 'CB'),
]   # fora: Calendário vendido (crédito com formato de V — não forma par com nenhuma família) e Assimetric Wings
CZ_GRUPO = dict([(op, 'acao') for op, _, _ in CZ_OPS_ACAO] + [(op, 'cal') for op, _, _ in CZ_OPS_CAL])
CZ_OPS = CZ_OPS + CZ_OPS_ACAO + CZ_OPS_CAL
CZ_OP = {op: (nome, fam, CZ_GRUPO.get(op) == 'cal') for op, nome, fam in CZ_OPS}

CZ_MODOS = {
    'sobrepor': 'Sobrepor — as zonas de lucro se cruzam e os ganhos se somam na faixa comum',
    'encadear': 'Encadear — a zona de lucro de B começa onde a de A termina (platô mais largo)',
    'financiar': 'Financiar — o crédito de uma paga o custo da outra; o risco de quem paga fica fora da zona de lucro',
    'proteger': 'Proteger — uma estrutura ganha justamente na cauda de perda aberta da outra e cobre parte dessa perda',
}
CZ_ESP = {
    'corpo_vendido': 'Corpo de uma no strike vendido da outra',
    'centro': 'Centros das zonas de lucro alinhados',
    'vendido_dentro': 'Strike(s) vendido(s) dentro da zona de lucro da neutra',
    'vendido_fora': 'Strike vendido além do breakeven da neutra',
    'cal_vendido': 'Calendário no strike vendido (montado no strike vendido da outra estrutura)',
    'degrau': 'Degrau: uma começa logo acima de onde a outra termina (strikes encostados, sem sobrepor)',
    'plato': 'Platô mínimo entre a PUT vendida e a CALL vendida',
}


def _cz_lado(modo, fams):
    if modo == 'financiar':
        return 'abaixo' if 'CA' in fams else ('acima' if 'CB' in fams else 'qualquer')
    if modo == 'proteger':
        return 'acima' if 'DA' in fams else ('abaixo' if 'DB' in fams else 'qualquer')
    return 'qualquer'


CZ_REGRAS = {}


def _rg(a, b, modos=None, esp=(), bloq=None, pdef=None, dica='', edef=''):
    """Regra do par de famílias: modos de encaixe possíveis (o 1º é o padrão), encaixes específicos (edef = o que já vem
    marcado), parâmetros padrão e a dica (para que serve o par e o cuidado) mostrada na tela e no guia."""
    k = tuple(sorted((a, b)))
    if bloq:
        CZ_REGRAS['|'.join(k)] = {'bloq': bloq}
    else:
        CZ_REGRAS['|'.join(k)] = {'modos': list(modos), 'esp': list(esp), 'lado': {m: _cz_lado(m, k) for m in modos},
                                  'pdef': dict(pdef or {}), 'dica': dica, 'edef': edef}


_ESCADA = ('sem degrau é só alavancar a mesma aposta (as perdas se somam na mesma ponta); com degrau — uma começa onde a outra '
           'termina — vira uma escada, com ganho em etapas')
_rg('NV', 'NV', ('sobrepor', 'encadear'), ('corpo_vendido', 'centro', 'cal_vendido'),
    dica='Sobrepor engrossa o lucro no meio (as perdas das pontas se somam); encadear alarga o platô. Fica melhor com uma das '
         'duas de risco definido (borboleta, condor, calendário) — duas vendas a descoberto só dobram o risco.')
_rg('NV', 'CA', ('sobrepor',), ('vendido_dentro', 'vendido_fora', 'cal_vendido'),
    dica='Inclina o platô para cima: mais ganho se o papel não cair. As perdas da queda se somam — limite o prejuízo nos filtros.')
_rg('NV', 'CB', ('sobrepor',), ('vendido_dentro', 'vendido_fora', 'cal_vendido'),
    dica='Inclina o platô para baixo: mais ganho se o papel não subir. As perdas da alta se somam — limite o prejuízo nos filtros.')
_rg('NV', 'DA', ('proteger', 'sobrepor'),
    dica='Proteger: a direcional de alta cobre a ponta de cima da neutra (ex.: a CALL vendida do strangle) — uma trava, com ganho '
         'limitado, não cobre uma ponta ilimitada inteira; a cobertura mínima diz quanto da perda precisa sumir. Sobrepor: soma a '
         'aposta de alta ao platô.')
_rg('NV', 'DB', ('proteger', 'sobrepor'),
    dica='Proteger: a direcional de baixa cobre a ponta de baixo da neutra (ex.: a PUT vendida do strangle). Sobrepor: soma a '
         'aposta de baixa ao platô.')
_rg('NV', 'RT', ('sobrepor',), ('vendido_dentro', 'cal_vendido'),
    dica='O ratio alarga um lado do platô, mas a ponta descoberta dele continua (e soma com a da neutra): use prejuízo máximo nos '
         'filtros ou uma neutra de risco definido.')
_rg('NV', 'NC', bloq='No mesmo vencimento vira Iron Condor ou Iron Butterfly — use essas buscas (aba Comuns/Avançadas).')
_rg('NC', 'CA', ('financiar',),
    dica='O crédito de alta paga o straddle/strangle comprado: ganha com movimento forte, sobretudo para cima; a perda de quem '
         'paga fica na queda.')
_rg('NC', 'CB', ('financiar',),
    dica='O crédito de baixa paga o straddle/strangle comprado: ganha com movimento forte, sobretudo para baixo; a perda de quem '
         'paga fica na alta.')
_rg('NC', 'NC', bloq='Só soma compra de volatilidade: ninguém paga a montagem.')
_rg('NC', 'DA', bloq='Compra de volatilidade e de direção ao mesmo tempo, sem quem pague a montagem — use Strap (aba Avançadas).')
_rg('NC', 'DB', bloq='Compra de volatilidade e de direção ao mesmo tempo, sem quem pague a montagem — use Strip (aba Avançadas).')
_rg('NC', 'RT', bloq='O risco descoberto do ratio pagando compra de volatilidade: o par perde nas duas pontas.')
_rg('DA', 'DA', ('sobrepor',), ('degrau',), edef='degrau', dica='Duas de alta: ' + _ESCADA + '.')
_rg('DB', 'DB', ('sobrepor',), ('degrau',), edef='degrau', dica='Duas de baixa: ' + _ESCADA + '.')
_rg('DA', 'CA', ('financiar',), ('degrau',),
    dica='O crédito de alta (ex.: PUT vendida) paga a compra de alta (CALL, trava): reversão de risco — aposta firme na alta, '
         'com a perda na queda.')
_rg('DB', 'CB', ('financiar',), ('degrau',),
    dica='O crédito de baixa (ex.: CALL vendida) paga a compra de baixa (PUT, trava): aposta firme na queda, com a perda na alta.')
_rg('DA', 'CB', ('financiar',),
    dica='O crédito de baixa (CALL vendida acima) paga a compra de alta e põe teto no ganho: vira uma trava ou um collar sintético.')
_rg('DB', 'CA', ('financiar',),
    dica='O crédito de alta (PUT vendida abaixo) paga a compra de baixa e põe piso no ganho: vira uma trava de baixa sintética.')
_rg('DA', 'DB', bloq='Trava de alta débito + trava de baixa débito vira Condor comprado — use a busca Condor (aba Comuns).')
_rg('CA', 'CA', ('sobrepor',), ('degrau',), edef='degrau', dica='Dois créditos de alta: ' + _ESCADA + '.')
_rg('CB', 'CB', ('sobrepor',), ('degrau',), edef='degrau', dica='Dois créditos de baixa: ' + _ESCADA + '.')
_rg('CA', 'CB', ('sobrepor',), ('plato',), pdef={'sobre': 0}, edef='plato',
    dica='Crédito dos dois lados com platô no meio (um strangle/iron condor montado com duas estruturas); o platô mínimo evita '
         'que as vendidas se cruzem.')
_rg('RT', 'DA', ('proteger',), pdef={'cob': 100},
    dica='A direcional de alta cobre a ponta descoberta de cima do ratio de CALL (com ratio de PUT a ponta é a de baixo: use DB).')
_rg('RT', 'DB', ('proteger',), pdef={'cob': 100},
    dica='A direcional de baixa cobre a ponta descoberta de baixo do ratio de PUT (com ratio de CALL a ponta é a de cima: use DA).')
_rg('RT', 'CA', ('financiar',),
    dica='O crédito de alta ajuda a pagar o ratio; a ponta descoberta do ratio continua — limite o prejuízo nos filtros.')
_rg('RT', 'CB', ('financiar',),
    dica='O crédito de baixa ajuda a pagar o ratio; a ponta descoberta do ratio continua — limite o prejuízo nos filtros.')
_rg('RT', 'RT', bloq='Dobra o risco descoberto.')


# Vencimentos cruzados (A no 1º vencimento, B no 2º): a parte longa é marcada por Black-Scholes no vencimento curto (ainda
# tem valor de tempo), então alguns pares bloqueados no mesmo vencimento passam a fazer sentido. Só as diferenças:
CZ_REGRAS_VX = {}
_base = dict(CZ_REGRAS)
_rg('NV', 'NC', ('proteger',), pdef={'cob': 50, 'dist': 5, 'custo': 60},
    dica='Vende volatilidade no curto e compra no longo (a ideia do double diagonal): a compra longa protege as duas pontas da '
         'venda curta e o vega fica perto de zero. Ganha com o papel no meio até o 1º vencimento; depois a parte longa segue '
         'como opção comprada (zere ou venda outra curta em cima — a rolagem).')
_rg('NC', 'RT', ('proteger',), pdef={'cob': 100, 'dist': 5, 'custo': 60},
    dica='Ratio curto + straddle/strangle comprado longo: a compra longa cobre a ponta descoberta do ratio (e ainda ganha na outra '
         'ponta). Parecido com o “ratio calendar”: o ratio paga parte do tempo da compra longa.')
_rg('RT', 'DA', ('proteger',), pdef={'cob': 100, 'dist': 5, 'custo': 60},
    dica='Ratio de CALL curto + backspread de CALL longo (o “ratio-backratio calendarizado”): a ponta descoberta de cima do ratio '
         'curto é coberta pelas CALLs compradas a mais do backspread longo, que ainda têm tempo no 1º vencimento.')
_rg('RT', 'DB', ('proteger',), pdef={'cob': 100, 'dist': 5, 'custo': 60},
    dica='Ratio de PUT curto + backspread de PUT longo (o “ratio-backratio calendarizado”): a ponta descoberta de baixo do ratio '
         'curto é coberta pelas PUTs compradas a mais do backspread longo, que ainda têm tempo no 1º vencimento.')
for _k, _v in list(CZ_REGRAS.items()):
    if _base.get(_k) is not _v:
        CZ_REGRAS_VX[_k] = _v
        CZ_REGRAS[_k] = _base[_k]
# Nos demais pares com Proteger, a compra longa só passa a ganhar um pouco depois do breakeven (ainda carrega valor de tempo)
# e o custo dela é o que perde até o 1º vencimento: distância e custo padrão mais folgados
for _k, _v in CZ_REGRAS.items():
    if _k not in CZ_REGRAS_VX and not _v.get('bloq') and 'proteger' in _v['modos']:
        CZ_REGRAS_VX[_k] = dict(_v, pdef=dict(_v['pdef'], dist=5, custo=60))
del _base, _k, _v
# Neutralizar vega: proporções testadas (A:B) para fechar o vega do par
# Calendários que o encaixe “calendário no strike vendido” monta direto no strike (não vêm da Busca de Operações)
CZ_CAL_AJUSTE = ('calendar_spread', 'neutral_calendar', 'double_calendar')
CZ_PROPS_VEGA = [(1, 1), (1, 2), (2, 1), (1, 3), (3, 1), (2, 3), (3, 2), (1, 4), (4, 1), (3, 4), (4, 3)]


def cz_regra(fa, fb, vx=False):
    k = '|'.join(sorted((fa, fb)))
    return (CZ_REGRAS_VX.get(k) if vx else None) or CZ_REGRAS.get(k)


_INF = float('inf')


def _cz_perfil(m, spot, r, t, sig):
    """Resumo da estrutura no vencimento: zonas de lucro e de perda, breakevens, strikes vendidos/comprados e o corpo."""
    legs = m['legs']
    f = _payoff_fn(legs, spot, r, t, sig)
    ks = sorted({o['strike'] for _, o, _ in legs})
    pts = [0.01] + ks + [ks[-1] * 1.5 + 1]
    if any(o['T'] > t + 1e-9 for _, o, _ in legs):     # perna de vencimento longo (BS): curva não é linear entre strikes
        lo_, hi_ = spot * 0.35, spot * 2.2
        pts = sorted(set(pts + [lo_ + (hi_ - lo_) * i / 160 for i in range(161)]))
    vals = [f(s) for s in pts]
    slope = f(pts[-1] + 1.0) - vals[-1]
    bes = []
    for a, b, fa, fb in zip(pts[:-1], pts[1:], vals[:-1], vals[1:]):
        if (fa > 1e-9 and fb < -1e-9) or (fa < -1e-9 and fb > 1e-9):
            bes.append(a + (b - a) * (-fa) / (fb - fa))
    if (vals[-1] > 1e-9 and slope < -1e-9) or (vals[-1] < -1e-9 and slope > 1e-9):
        bes.append(pts[-1] - vals[-1] / slope)
    cortes = sorted(set(pts + bes))
    pos, neg = [], []
    for i in range(len(cortes)):
        a = cortes[i]
        b = cortes[i + 1] if i + 1 < len(cortes) else _INF
        v = f((a + b) / 2) if b < _INF else f(a + 1.0)
        alvo = pos if v > 1e-9 else (neg if v < -1e-9 else None)
        if alvo is None:
            continue
        lo = 0.0 if a <= 0.01 + 1e-9 else a
        if alvo and abs(alvo[-1][1] - lo) < 1e-9:
            alvo[-1][1] = b
        else:
            alvo.append([lo, b])
    qv = {}
    for s, o, q in legs:
        if s == 'V' and o['tipo'] != 'ACAO':
            qv[o['strike']] = qv.get(o['strike'], 0) + q
    corpo = max(qv, key=lambda k: (qv[k], -abs(k - spot))) if qv else None
    return {'f': f, 'pos': pos, 'neg': neg, 'bes': sorted(bes), 'net': m['net'], 'cal': any(o['T'] > t + 1e-9 for _, o, _ in legs),
            'lucro': _INF if slope > 1e-9 else max(vals), 'corpo': corpo,
            'vend': sorted(qv), 'comp': sorted({o['strike'] for s, o, _ in legs if s == 'C' and o['tipo'] != 'ACAO'}),
            'vend_put': sorted({o['strike'] for s, o, _ in legs if s == 'V' and o['tipo'] == 'PUT'}),
            'vend_call': sorted({o['strike'] for s, o, _ in legs if s == 'V' and o['tipo'] == 'CALL'})}


def _cz_clip(zs, lo, hi):
    out = []
    for a, b in zs:
        a2, b2 = max(a, lo), min(b, hi)
        if b2 > a2 + 1e-9:
            out.append((a2, b2))
    return out


def _cz_len(zs):
    return sum(b - a for a, b in zs)


def _cz_inter(z1, z2):
    return sum(max(0.0, min(b1, b2) - max(a1, a2)) for a1, b1 in z1 for a2, b2 in z2)


def _cz_dentro(k, zs):
    return any(a - 1e-9 <= k <= b + 1e-9 for a, b in zs)


def cz_par_ok(A, B, qa, qb, cz, spot):
    """Pré-filtro de um par (A, B) com as quantidades qa e qb. A e B = perfis (_cz_perfil) + 'fam'."""
    W = cz.get('W') or (spot * 0.85, spot * 1.15)        # faixa provável no vencimento (±2 desvios)
    modo, lado, p = cz['modo'], cz.get('lado') or 'qualquer', cz.get('p') or {}
    if modo == 'sobrepor':
        za, zb = _cz_clip(A['pos'], *W), _cz_clip(B['pos'], *W)
        la, lb = _cz_len(za), _cz_len(zb)
        it = _cz_inter(za, zb)
        if la <= 0 or lb <= 0 or it <= 1e-9 or it < p.get('sobre', 30) / 100 * min(la, lb) - 1e-9:
            return False
    elif modo == 'encadear':
        tol = p.get('tol', 0.5) / 100 * spot + 0.011
        ok = False
        for a0, a1 in A['pos']:
            for b0, b1 in B['pos']:
                if lado in ('acima', 'qualquer') and a1 < _INF and b0 > 0 and abs(a1 - b0) <= tol and b1 > a1:
                    ok = True
                if lado in ('abaixo', 'qualquer') and a0 > 0 and b1 < _INF and abs(b1 - a0) <= tol and b0 < a0:
                    ok = True
        if not ok:
            return False
    elif modo == 'financiar':
        na, nb = A['net'] * qa, B['net'] * qb
        if na > 0 and nb < 0:
            P, cred, custo = A, na, -nb
        elif nb > 0 and na < 0:
            P, cred, custo = B, nb, -na
        else:
            return False                                # os dois débito ou os dois crédito: ninguém financia ninguém
        if cred < p.get('fin', 80) / 100 * custo - 1e-9:
            return False
        nz = _cz_clip(P['neg'], *W)                     # a perda de quem paga só na ponta escolhida da faixa provável
        if lado == 'abaixo' and not all(a <= W[0] + 1e-6 and b < W[1] - 1e-6 for a, b in nz):
            return False
        if lado == 'acima' and not all(b >= W[1] - 1e-6 and a > W[0] + 1e-6 for a, b in nz):
            return False
    elif modo == 'proteger':
        d = p.get('dist', 1.0) / 100 * spot
        ok = False
        for X, Y, qx, qy in ((A, B, qa, qb), (B, A, qb, qa)):
            # custo da proteção: o prêmio pago; com perna de vencimento longo, o que ela perde até o 1º vencimento com o papel
            # parado (o resto do prêmio continua nela como valor de tempo)
            custo_y = max(0.0, -(Y['f'](spot) if Y.get('cal') else Y['net']) * qy)
            lim = p.get('custo', 30) / 100 * (X['lucro'] * qx if X['lucro'] < _INF else _INF)
            if custo_y > lim + 1e-9:
                continue
            for s in (('acima', 'abaixo') if lado == 'qualquer' else (lado,)):
                longe = spot * (1.45 if s == 'acima' else 0.55)
                if -X['f'](longe) <= max(1.5 * abs(X['net']), 0.01 * spot):
                    continue                            # X não tem risco aberto nessa ponta (perde no máx. o prêmio): não há o que proteger
                bes = [b for b in X['bes'] if (b > spot * 0.9 if s == 'acima' else b < spot * 1.1)]
                if not bes:
                    continue
                be = max(bes) if s == 'acima' else min(bes)
                x = be + d if s == 'acima' else be - d
                # a proteção precisa estar ganhando logo depois do BE e cobrir ao menos `cob`% da perda de X no ponto distante
                if Y['f'](x) > 0 and qy * Y['f'](longe) >= p.get('cob', 50) / 100 * qx * -X['f'](longe) - 1e-9:
                    ok = True
        if not ok:
            return False
    esp = cz.get('esp') or ''
    if not esp:
        return True
    tol_e = max(p.get('tol_esp', 1.0) / 100 * spot, cz.get('passo') or 0) + 0.011     # no mínimo 1 strike
    if esp == 'corpo_vendido':
        return any(X['corpo'] is not None and any(abs(X['corpo'] - k) <= tol_e for k in Y['vend'])
                   for X, Y in ((A, B), (B, A)))
    if esp == 'centro':
        def centro(P):
            zs = _cz_clip(P['pos'], *W)
            if not zs:
                return None
            a, b = max(zs, key=lambda z: z[1] - z[0])
            return (a + b) / 2
        ca, cb = centro(A), centro(B)
        return ca is not None and cb is not None and abs(ca - cb) <= tol_e
    if esp in ('vendido_dentro', 'vendido_fora'):
        pares = [(N, C) for N, C in ((A, B), (B, A)) if N['fam'] == 'NV'] or [(A, B), (B, A)]
        for N, C in pares:
            if not C['vend']:
                continue
            if esp == 'vendido_dentro' and all(_cz_dentro(k, N['pos']) for k in C['vend']):
                return True
            if esp == 'vendido_fora':
                fora = [k for k in C['vend'] if not _cz_dentro(k, N['pos'])]
                if any(lado == 'qualquer' or (k > spot if lado == 'acima' else k < spot) for k in fora):
                    return True
        return False
    if esp == 'cal_vendido':                            # calendário (lado com perna longa) no strike vendido da outra
        for C, X in ((A, B), (B, A)):
            if not C.get('cal') or X.get('cal'):
                continue
            ks = [k for k in X['vend'] if lado == 'qualquer' or (k > spot if lado == 'acima' else k < spot)]
            if any(abs(kc - kx) <= 0.011 for kc in C['vend'] for kx in ks):
                return True
        return False
    if esp == 'degrau':                                 # strikes encostados sem sobrepor (strike igual anularia as pernas)
        ka, kb = A['vend'] + A['comp'], B['vend'] + B['comp']
        return 0.005 < min(kb) - max(ka) <= tol_e or 0.005 < min(ka) - max(kb) <= tol_e
    if esp == 'plato':
        ca_ = A if A['fam'] == 'CA' else B
        cb_ = B if ca_ is A else A
        kp = max(ca_['vend_put'] or ca_['vend'] or [None]) if (ca_['vend_put'] or ca_['vend']) else None
        kc = min(cb_['vend_call'] or cb_['vend'] or [None]) if (cb_['vend_call'] or cb_['vend']) else None
        return kp is not None and kc is not None and kc - kp >= p.get('plato', 3.0) / 100 * spot - 1e-9
    return True


def linha_json(row, spot):
    m = row['m']

    def r2(x):
        return None if x is None else round(x, 2)
    legs = sorted(row['legs'], key=lambda x: (x[1]['T'], x[1]['tipo'], x[1]['strike']))
    if row.get('plegs'):                                # uma linha por perna de cada parte (sem juntar séries repetidas)
        pl = sorted(row['plegs'], key=lambda x: (x[1]['T'], x[1]['tipo'], x[1]['strike'], x[3]))
    else:
        pl = [(s, o, q, (row.get('pmap') or {}).get(o['symbol'], 0)) for s, o, q in legs]
    return {
        'cid': row['cid'], 'nome': row['nome'], 'vies': row['vies'],
        'legs': [{'acao': s, 'tipo': o['tipo'], 'symbol': o['symbol'], 'strike': o['strike'],
                  'preco': round(o['ask'] if s == 'C' else o['bid'], 2), 'qty': q, 'exp': o['exp'],
                  'src': o.get('src', ''), 'parte': i} for s, o, q, i in pl],
        'preco': round(row['preco'], 2), 'is_credit': row['preco'] < 0,
        'lucro': r2(m['lucro']), 'perda': r2(m['perda']), 'ilim_g': m['ilim_g'], 'ilim_p': m['ilim_p'],
        'bes': m['bes'], 'pop': round(m['pop'] * 100, 1), 'ev': round(m['ev'], 3),
        'rr': (None if m['rr'] is None else (999.0 if m['rr'] == float('inf') else round(m['rr'], 2))),
        'margem': round(m['margem'], 2),
        'vega': round(m.get('vega', 0.0) / 100, 4), 'vtipo': m.get('vtipo', 'neutro'), 'sub': row.get('sub'),
        'partes': row.get('pnomes') or [],
        'ultimo': any(o.get('src') == 'ultimo' for _, o, _ in legs),
        'sig': assinatura(row['legs']),
        'ks': sorted({o['strike'] for _, o, _ in row['legs'] if o['tipo'] != 'ACAO'}),
        'cz_prop': row.get('cz_prop'),
        'theta': round(m['theta'], 4) if m.get('theta') is not None else None,
        'delta': round(m['delta'], 4) if m.get('delta') is not None else None,
        'cz_cmp': ({'pop': [round(v * 100, 1) for v in row['cz_cmp']['pop']], 'rrw': [round(v, 2) for v in row['cz_cmp']['rrw']]}
                   if row.get('cz_cmp') else None),
        # sem perda nenhuma = arbitragem aparente (quase sempre preço de último negócio defasado)
        'arbitragem': bool(m['perda'] is not None and m['perda'] <= 0.005),
    }
