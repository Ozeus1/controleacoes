"""Diagnóstico: a brapi serve de fonte (ou reserva) para a VI diária da aba Calls × Puts?

Para cada papel e dia, busca na brapi (/api/v2/options/analytics?date=...) as
séries do 1º vencimento mensal com 7+ pregões, calcula a VI de calls e puts pelo
MESMO critério da VolDiaria (2 strikes mais próximos do spot, Black-Scholes no
prêmio, dias úteis/252, Selic) e compara com o que está gravado da OpLab.
Mostra também a VI pronta da brapi, de que dia veio o dado, quantas séries não
negociaram no dia e, para o 1º papel, até quantos dias para trás o `date` volta.

Só lê: não grava nada no banco. Não imprime o token. Uso (na VPS, na raiz do
repositório, onde fica o venv/):
    ./venv/bin/python controle_acoes/scripts/diag_brapi_vol.py
    ./venv/bin/python controle_acoes/scripts/diag_brapi_vol.py CMIG4 BRAV3 --dias=2026-12-21,2026-12-22
    ./venv/bin/python controle_acoes/scripts/diag_brapi_vol.py --sem-sondagem
"""
import collections
import os
import statistics
import sys
from datetime import date, datetime, timedelta

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as A                                  # noqa: E402
from models import Settings, User, VolDiaria     # noqa: E402

BASE = 'https://brapi.dev/api/v2/options'
PADRAO_TK = ['BOVA11', 'PETR4', 'CMIG4', 'ABEV3', 'VALE3']
PADRAO_DIAS = ['2026-12-21', '2026-12-22', '2026-12-23', '2026-12-15', '2026-12-14']
CHAMADAS = [0]


def _token():
    for u in User.query.order_by(User.id).all():
        t = (Settings.get_value('brapi_token', user_id=u.id) or '').strip()
        if t:
            return t
    return A._brapi_opt_token(None)


def _get(token, path, params):
    """GET na brapi. Erros sem a URL (ela leva o token)."""
    CHAMADAS[0] += 1
    try:
        r = requests.get(BASE + path, params=dict(params, token=token), timeout=40,
                         headers={'User-Agent': 'MyInvest/1.0'})
    except Exception as e:                       # noqa: BLE001
        return None, f'falha de rede ({type(e).__name__})'
    if r.status_code != 200:
        try:
            msg = (r.json() or {}).get('message') or ''
        except ValueError:
            msg = ''
        return None, f'HTTP {r.status_code} {msg[:160]}'
    try:
        return r.json(), None
    except ValueError:
        return None, 'resposta não é JSON'


def _f(v):
    try:
        x = float(v)
        return x if x == x else None
    except (TypeError, ValueError):
        return None


def _terceira_sexta(y, m):
    d = date(y, m, 1)
    d += timedelta(days=(4 - d.weekday()) % 7)
    return d + timedelta(days=14)


def _vencs_mensais(token, tk, dia, cache):
    """Vencimentos mensais depois de `dia` com 7+ pregões (lista da brapi, senão 3ª sexta calculada)."""
    if tk not in cache:
        d, err = _get(token, '/expirations', {'underlying': tk})
        lst = []
        for e in ((d or {}).get('expirations') or []):
            s = str(e.get('date') if isinstance(e, dict) else e)[:10]
            try:
                date.fromisoformat(s)
                lst.append(s)
            except ValueError:
                pass
        cache[tk] = sorted(set(lst))
        if err:
            print(f'  /expirations: {err}')
    # 3ª sexta de cada mês a partir do dia; a data real (feriado) vem da lista da
    # brapi quando ela tem (só traz os vencimentos ainda abertos), senão fica a
    # calculada e a consulta tenta ±1/±2 dias.
    mensais = [v for v in cache[tk] if A._is_monthly_exp(v)]
    out = []
    y, m = dia.year, dia.month
    for _ in range(5):
        tf = _terceira_sexta(y, m)
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
        real = [v for v in mensais if abs((date.fromisoformat(v) - tf).days) <= 2]
        venc, calc = (real[0], False) if real else (tf.isoformat(), True)
        if venc > dia.isoformat() and A._b3_du(dia, date.fromisoformat(venc)) >= 7:
            out.append((venc, calc))
    return out[:2]


def _analytics(token, tk, venc, dia, calc):
    tentativas = [venc]
    if calc:                                     # 3ª sexta calculada: tolera feriado
        v0 = date.fromisoformat(venc)
        tentativas += [(v0 + timedelta(days=k)).isoformat() for k in (-1, 1, -2, 2)]
    ultimo_err = None
    for v in tentativas:
        d, err = _get(token, '/analytics', {'underlying': tk, 'expirationDate': v, 'date': dia.isoformat()})
        itens = (d or {}).get('analytics') or []
        if itens:
            return v, itens, None
        ultimo_err = err or 'vazio'
    return venc, [], ultimo_err


def _negociou(it):
    vals = [_f(it.get(k)) for k in ('trades', 'volume', 'financialVolume') if k in it]
    if not vals:
        return None                              # a brapi não informou
    return any(v and v > 0 for v in vals)


def _calcula(itens, dia, venc, r_ano):
    """VI de calls e puts pelo critério da VolDiaria. Devolve dict ou None."""
    regs = []
    for it in itens:
        k, s, p = _f(it.get('strike')), _f(it.get('underlyingPrice')), _f(it.get('optionPrice'))
        lado = str(it.get('side') or it.get('type') or '').lower()[:1]
        if k and s and p and k > 0 and s > 0 and p > 0 and lado in ('c', 'p'):
            regs.append((lado == 'c', k, s, p, it))
    if not regs:
        return None
    spot = statistics.median(x[2] for x in regs)
    strikes = sorted({x[1] for x in regs}, key=lambda kk: abs(kk - spot))[:2]
    du = A._b3_du(dia, date.fromisoformat(venc))
    T = du / 252.0
    out = {'spot': spot, 'du': du, 'strikes': strikes, 'c': [], 'p': [], 'c_neg': [], 'p_neg': [],
           'sem_neg': 0, 'pronta_c': [], 'pronta_p': [], 'fora': 0}
    for call, k, s, p, it in regs:
        if k not in strikes:
            continue
        pr = _f(it.get('impliedVolatility'))
        if pr:
            (out['pronta_c'] if call else out['pronta_p']).append(pr * 100 if pr <= 3 else pr)
        if p <= max(0.0, (s - k) if call else (k - s)) + 0.005:
            out['fora'] += 1
            continue
        iv = A._implied_vol(s, k, T, r_ano, p, call) * 100
        if not 3 < iv < 300:
            out['fora'] += 1
            continue
        neg = _negociou(it)
        out['c' if call else 'p'].append(iv)
        if neg is False:
            out['sem_neg'] += 1
        else:
            out['c_neg' if call else 'p_neg'].append(iv)
    if not (out['c'] or out['p']):
        return None
    return out


def _m(lst):
    return f'{sum(lst) / len(lst):5.1f}' if lst else '    -'


def _r_ano(selic, dia):
    r = selic.get(dia.strftime('%Y-%m'))
    if r is None:
        ant = [mm for mm in sorted(selic) if mm <= dia.strftime('%Y-%m')]
        r = selic[ant[-1]] if ant else 0.145
    return r


def analisa(token, tk, dia, selic, cache, mostrou_campos):
    vencs = _vencs_mensais(token, tk, dia, cache)
    if not vencs:
        print(f'  {dia}  sem vencimento mensal com 7+ pregões')
        return False
    res, itens_ok, venc_ok, erro = None, [], None, None
    for venc, calc in vencs:
        v_real, itens, err = _analytics(token, tk, venc, dia, calc)
        if itens and not mostrou_campos[0]:
            mostrou_campos[0] = True
            print(f'  (campos de cada série na brapi: {", ".join(sorted(itens[0].keys()))})')
        if not itens:
            erro = err
            continue
        res = _calcula(itens, dia, v_real, _r_ano(selic, dia))
        if res:
            itens_ok, venc_ok = itens, v_real
            break
    linha = f'  {dia}  '
    if not res:
        print(linha + f'brapi: sem dado ({erro or "nenhuma série válida no dinheiro"})')
        return False
    dias_dado = collections.Counter(str(it.get('date') or '')[:10] for it in itens_ok)
    fontes = collections.Counter(str(it.get('priceSource') or '?') for it in itens_ok)
    aviso = ''
    if dias_dado and dia.isoformat() not in dias_dado:
        aviso = f'   ⚠ a brapi devolveu o dia {", ".join(sorted(dias_dado))}'
    print(linha + f'venc {venc_ok} ({res["du"]} pr.)  spot {res["spot"]:.2f}  strikes {res["strikes"]}{aviso}')
    print(f'      brapi (nosso cálculo): calls {_m(res["c"])}  puts {_m(res["p"])}'
          f'   só com negócio no dia: calls {_m(res["c_neg"])}  puts {_m(res["p_neg"])}'
          f'   séries sem negócio: {res["sem_neg"]}   fora (abaixo do intrínseco/VI absurda): {res["fora"]}')
    print(f'      brapi (VI pronta):     calls {_m(res["pronta_c"])}  puts {_m(res["pronta_p"])}'
          f'   priceSource: {dict(fontes)}')
    op = VolDiaria.query.filter_by(ticker=tk, dia=dia.isoformat()).first()
    if op:
        dc = (sum(res['c']) / len(res['c']) - op.iv_call) if (res['c'] and op.iv_call) else None
        dp = (sum(res['p']) / len(res['p']) - op.iv_put) if (res['p'] and op.iv_put) else None
        dif = '   dif. brapi−OpLab: calls ' + (f'{dc:+.1f}' if dc is not None else '-') \
              + '  puts ' + (f'{dp:+.1f}' if dp is not None else '-')
        print(f'      OpLab (gravado):       calls {_m([op.iv_call] if op.iv_call else [])}'
              f'  puts {_m([op.iv_put] if op.iv_put else [])}   venc {op.venc}  spot {op.spot or 0:.2f}{dif}')
    else:
        print('      OpLab (gravado):       sem registro neste dia')
    return True


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    opt = dict(a[2:].split('=', 1) if '=' in a else (a[2:], '1') for a in sys.argv[1:] if a.startswith('--'))
    tks = [t.upper() for t in args] or PADRAO_TK
    dias = [date.fromisoformat(d.strip()) for d in (opt.get('dias') or ','.join(PADRAO_DIAS)).split(',') if d.strip()]
    with A.app.app_context():
        token = _token()
        if not token:
            print('Nenhum token da brapi configurado (Configuração do usuário ou BRAPI_API_KEY).')
            return
        selic = A._selic_anual_por_mes()
        cache, mostrou = {}, [False]
        print(f'Papéis: {" ".join(tks)}   dias: {", ".join(d.isoformat() for d in dias)}   (agora {datetime.now():%d/%m %H:%M} no relógio do servidor)')
        for tk in tks:
            print(f'\n==================== {tk} ====================')
            for dia in dias:
                analisa(token, tk, dia, selic, cache, mostrou)
        if 'sem-sondagem' not in opt:
            tk = tks[0]
            hoje = A.now_brt().date()
            print(f'\n==== Até onde o parâmetro date volta ({tk}) ====')
            for n in (30, 90, 180, 365, 730):
                dia = A._b3_pregao_anterior(hoje - timedelta(days=n - 1))
                print(f'  -- {n} dias atrás:')
                analisa(token, tk, dia, selic, cache, mostrou)
        print(f'\n{CHAMADAS[0]} chamadas à brapi.')


if __name__ == '__main__':
    main()
