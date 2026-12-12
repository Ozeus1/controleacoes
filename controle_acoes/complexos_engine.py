"""Busca › Complexos: combina duas estruturas de opções ao mesmo tempo (travas, compra a seco, ladder,
seagull, borboleta, BWB, backspread, booster, calendário…) e mede o resultado conjunto no vencimento:
custo, lucro e prejuízo máximos, breakevens, POP (lognormal), valor esperado e margem (regra do SimFlex).

Módulo puro (sem Flask): recebe a cadeia já normalizada e devolve as linhas. Convenções:
  * venda pelo bid, compra pelo ask (quem chama já trocou pelo último negócio com o pregão fechado, ou pelo mid);
  * preço da montagem por ação: positivo = débito, negativo = crédito (convenção do FYT);
  * quantidades em unidades da estrutura (1 = 1 opção por "unidade"; a tela multiplica pelo lote).
"""
import math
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
}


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
    com a VI da própria série (ou a do ativo)."""
    parts = []
    for side, o, q in legs:
        sg = 1 if side == 'C' else -1
        px = o['ask'] if side == 'C' else o['bid']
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
            val = bs(S, K, rem, v, call, r) if rem > 0 else (max(0.0, S - K) if call else max(0.0, K - S))
            tot += w * (val - px)
        return tot
    return f


def _lognorm_cdf(S, spot, mu, sd):
    if S <= 0:
        return 0.0
    return ncdf((math.log(S / spot) - mu) / sd)


def avalia(legs, spot, r, sig, t_front, ev_pts, calendario=False):
    """Métricas da combinação. legs = [(lado 'C'|'V', opção, qtd)]."""
    f = _payoff_fn(legs, spot, r, t_front, sig)
    ks = sorted({o['strike'] for _, o, _ in legs})
    if calendario:
        lo, hi = spot * 0.35, spot * 2.2
        pts = sorted(set([0.01] + [lo + (hi - lo) * i / 160 for i in range(161)] + ks))
    else:
        pts = [0.01] + ks + [ks[-1] * 1.5 + 1]
    vals = [f(s) for s in pts]
    slope = f(pts[-1] + 1.0) - vals[-1]
    cred = sum((o['bid'] if s == 'V' else -o['ask']) * q for s, o, q in legs)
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
        if s == 'V':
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
    net = sum((o['bid'] if s == 'V' else -o['ask']) * q for s, o, q in legs)
    ks = [o['strike'] for _, o, _ in legs]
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


def busca(chain_front, spot, r, t_front, params, chain_back=None, t_back=None):
    """chain_front/back = {'CALL': [opt…], 'PUT': [opt…]} já filtradas e ordenadas por strike.
    opt = {symbol, strike, bid, ask, tipo, T, vol_fin} (bid/ask None quando não há preço executável).
    params: combos (set de ids), vies, c_min, c_max, perda_max, pop_min, rr_min, wmax, sig."""
    sig = params['sig']
    wmax = params['wmax']
    combos = params['combos']
    vies_ok = params['vies']
    c_min, c_max = params['c_min'], params['c_max']
    perda_lim, pop_min, rr_min = params['perda_max'], params['pop_min'], params['rr_min']
    ref = params.get('refino')          # ajuste fino: mesma assinatura + limites nos pontos de inflexão/BEs
    livre = bool(ref)                   # no refino, os limites do usuário mandam (sem as travas de distância ao spot)
    calls, puts = chain_front['CALL'], chain_front['PUT']
    T = max(t_front, 1 / 365)
    ev_pts = [spot * math.exp((r - sig * sig / 2) * T + sig * math.sqrt(T) * _ND.inv_cdf((i + 0.5) / 120))
              for i in range(120)]

    CAP = 140
    AC = _travas(puts, 'AC', wmax, spot, CAP)
    BD = _travas(puts, 'BD', wmax, spot, CAP)
    AD = _travas(calls, 'AD', wmax, spot, CAP)
    BC = _travas(calls, 'BC', wmax, spot, CAP)

    rows, vistos, contagem = [], set(), {}

    def tenta(cid, vies, mods, extra=None, calendario=False):
        if vies_ok != 'qualquer' and vies != vies_ok:
            return
        net = sum(m['net'] for m in mods)
        preco = -net
        if c_min is not None and preco < c_min - 1e-9:
            return
        if c_max is not None and preco > c_max + 1e-9:
            return
        legs = _merge(*mods)
        if not legs:
            return
        if ref:
            if assinatura(legs) != ref['sig']:
                return
            ks = sorted({o['strike'] for _, o, _ in legs})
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
        m = avalia(legs, spot, r, sig, t_front, ev_pts, calendario)
        if perda_lim is not None and (m['perda'] is None or m['perda'] > perda_lim + 1e-9):
            return
        if m['pop'] * 100 < pop_min - 1e-9:
            return
        if rr_min and m['rr'] is not None and m['rr'] < rr_min - 1e-9:
            return
        if m['lucro'] is not None and m['lucro'] <= 0.004:
            return                                      # nunca lucra
        if ref and ref.get('bes'):
            lims = ref['bes']
            if len(m['bes']) != len(lims):
                return
            for b, lim in zip(m['bes'], lims):
                if lim and not (lim[0] - 1e-9 <= b <= lim[1] + 1e-9):
                    return
        contagem[cid] = contagem.get(cid, 0) + 1
        rows.append({'cid': cid, 'nome': COMBOS[cid][0] + (extra or ''), 'vies': vies, 'legs': legs, 'm': m,
                     'preco': preco})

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
        for L in _perto(lad, spot, 70):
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
                        sgb.append(_mod([('C', p2, 1), ('V', p1, 1), ('V', c, 1)]))
        for S_ in _perto(sgb, spot, 80):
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
        for B in _perto(bfs, spot, 70):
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
        for B in _perto(bw_c, spot, 60):        # CALL: asa larga acima → risco na alta
            for a in AC:
                if a['hi'] <= B['lo'] + 1e-9:
                    tenta(10, 'alta', [B, a], ' (BWB de CALL + trava de alta crédito)')
        for B in _perto(bw_p, spot, 60):        # PUT: asa larga abaixo → risco na queda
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
        for K_ in _perto(bks, spot, 70):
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
                        sga.append(_mod([('C', c2, 1), ('V', c3, 1), ('V', p, 1)]))
        for S_ in _perto(sga, spot, 80):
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
        for B in _perto(bos, spot, 70):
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
                cals.append(_mod([('V', o, 1), ('C', ob, 1)]))
        for C_ in _perto(cals, spot, 40 if livre else 8):
            k = C_['lo']
            for a in AC:
                if a['hi'] <= k + 1e-9:
                    tenta(15, 'alta', [C_, a], ' (trava de alta crédito)', calendario=True)
            for b in BC:
                if b['lo'] >= k - 1e-9:
                    tenta(15, 'baixa', [C_, b], ' (trava de baixa crédito)', calendario=True)

    return rows, contagem


def linha_json(row, spot):
    m = row['m']

    def r2(x):
        return None if x is None else round(x, 2)
    legs = sorted(row['legs'], key=lambda x: (x[1]['T'], x[1]['tipo'], x[1]['strike']))
    return {
        'cid': row['cid'], 'nome': row['nome'], 'vies': row['vies'],
        'legs': [{'acao': s, 'tipo': o['tipo'], 'symbol': o['symbol'], 'strike': o['strike'],
                  'preco': round(o['ask'] if s == 'C' else o['bid'], 2), 'qty': q, 'exp': o['exp'],
                  'src': o.get('src', '')} for s, o, q in legs],
        'preco': round(row['preco'], 2), 'is_credit': row['preco'] < 0,
        'lucro': r2(m['lucro']), 'perda': r2(m['perda']), 'ilim_g': m['ilim_g'], 'ilim_p': m['ilim_p'],
        'bes': m['bes'], 'pop': round(m['pop'] * 100, 1), 'ev': round(m['ev'], 3),
        'rr': (None if m['rr'] is None else (999.0 if m['rr'] == float('inf') else round(m['rr'], 2))),
        'margem': round(m['margem'], 2),
        'ultimo': any(o.get('src') == 'ultimo' for _, o, _ in legs),
        'sig': assinatura(row['legs']),
        'ks': sorted({o['strike'] for _, o, _ in row['legs']}),
        # sem perda nenhuma = arbitragem aparente (quase sempre preço de último negócio defasado)
        'arbitragem': bool(m['perda'] is not None and m['perda'] <= 0.005),
    }
