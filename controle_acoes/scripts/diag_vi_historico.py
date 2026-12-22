"""Por que a VI do gráfico de volatilidade fica abaixo da VI da lista (OpLab)?

O modal "Volatilidade" monta a curva com /market/historical/options: em cada
pregão, a média do campo `volatility` das 4 opções mais ATM do vencimento mais
próximo com 7+ dias. Em 22/12/26 o último ponto dava CMIG4 17,8 / PETR4 26,4 /
BOVA11 14,9, contra 22,7 / 29,7 / 17,3 na lista. Este script mostra, para os
últimos pregões, o que cada critério daria, ao lado do iv_current da OpLab:

  atual   = critério do gráfico hoje (vencimento mais próximo, semanal incluso)
  mensal  = só vencimentos mensais, 2 strikes mais ATM (call e put), campo volatility
  BS      = mesmo recorte do mensal, VI recalculada do prêmio de fechamento por
            Black-Scholes com dias úteis/252 (o critério da lista)

Não imprime o token. Uso (na VPS, na raiz do repositório, onde fica o venv/):
    ./venv/bin/python controle_acoes/scripts/diag_vi_historico.py CMIG4 PETR4 BOVA11 ENEV3
"""
import os
import re
import sys
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as A                              # noqa: E402
from models import Settings, User            # noqa: E402

SELIC = 0.145
SEMANAL = re.compile(r'W\d$')


def _num(v):
    try:
        f = float(v)
        return f if f == f else None
    except (TypeError, ValueError):
        return None


def _campo(r, *nomes):
    for n in nomes:
        if r.get(n) not in (None, ''):
            return r.get(n)
    return None


def _spot(r):
    s = r.get('spot')
    if isinstance(s, dict):
        return _num(s.get('price') or s.get('close'))
    return _num(s) or _num(r.get('spot_price'))


def _media(xs):
    xs = [x for x in xs if x]
    return sum(xs) / len(xs) if xs else None


def _fmt(v):
    return f'{v:6.2f}' if v else f'{"-":>6}'


def diagnostico(tk, token):
    print(f'\n==================== {tk} ====================')
    try:
        d = A._oplab_get_json(f'/market/instruments/{tk}', token, timeout=20)
        d = d[0] if isinstance(d, list) and d else d
        print(f"  OpLab agora: iv_current={d.get('iv_current')} rank={d.get('iv_1y_rank')} "
              f"perc={d.get('iv_1y_percentile')} min={d.get('iv_1y_min')} max={d.get('iv_1y_max')} "
              f"updated_at={d.get('updated_at')}")
    except Exception as e:                    # noqa: BLE001
        print(f'  instruments ERRO: {e}')

    hoje = date.today()
    a, b = (hoje - timedelta(days=12)).isoformat(), hoje.isoformat()
    try:
        raw = A._oplab_get_json(f'/market/historical/options/{tk}/{a}/{b}', token, timeout=60)
    except Exception as e:                    # noqa: BLE001
        print(f'  historical ERRO: {e}')
        return
    raw = [r for r in (raw if isinstance(raw, list) else []) if isinstance(r, dict)]
    print(f'  /market/historical/options/{tk}/{a}/{b}: {len(raw)} linhas')
    if not raw:
        return
    ex = raw[len(raw) // 2]
    print(f'  campos: {sorted(ex.keys())}')
    print('  exemplo: ' + ', '.join(f'{k}={ex[k]!r}' for k in sorted(ex) if not isinstance(ex[k], (dict, list)))[:900])
    for k in sorted(ex):
        if isinstance(ex[k], dict):
            print(f'    {k}: {ex[k]!r}'[:300])

    por_dia = {}
    for r in raw:
        t = str(r.get('time') or r.get('date') or '')[:10]
        if t:
            por_dia.setdefault(t, []).append(r)

    print(f'\n  {"pregão":10} {"atual":>6} {"mensal":>6} {"BS":>6}   detalhes')
    for dia in sorted(por_dia)[-8:]:
        regs = por_dia[dia]
        # --- critério atual do gráfico
        cand = []
        for r in regs:
            vol, k, s, dtm = _num(r.get('volatility')), _num(r.get('strike')), _spot(r), _num(r.get('days_to_maturity'))
            if vol and k and s and dtm is not None and 0 < vol <= 300 and dtm >= 7:
                cand.append((int(dtm), abs(k - s) / s, vol, r))
        atual = None
        det_atual = ''
        if cand:
            venc = min(c[0] for c in cand)
            mesmo = sorted((c for c in cand if c[0] == venc), key=lambda c: c[1])[:4]
            atual = _media([c[2] for c in mesmo])
            det_atual = f"dtm={venc} " + ' '.join(f"{c[3].get('symbol')}:{c[2]:.1f}" for c in mesmo)

        # --- só mensais, 2 strikes mais ATM, call e put
        mens = [c for c in cand if not SEMANAL.search(str(c[3].get('symbol') or '').upper())]
        mensal = bs = None
        det_m = ''
        if mens:
            venc = min(c[0] for c in mens)
            serie = [c for c in mens if c[0] == venc]
            s0 = _spot(serie[0][3])
            strikes = sorted({_num(c[3].get('strike')) for c in serie}, key=lambda k: abs(k - s0))[:2]
            sel = [c for c in serie if _num(c[3].get('strike')) in strikes]
            mensal = _media([c[2] for c in sel])
            vis_bs, partes = [], []
            for c in sel:
                r = c[3]
                tipo = str(_campo(r, 'type', 'category') or '').upper()
                call = tipo.startswith('C')
                premio = _num(_campo(r, 'premium', 'close', 'last'))
                k, s = _num(r.get('strike')), _spot(r)
                vbs = None
                if premio and tipo[:1] in ('C', 'P') and premio > max(0.0, (s - k) if call else (k - s)):
                    vbs = A._implied_vol(s, k, c[0] / 252.0, SELIC, premio, call) * 100
                    vis_bs.append(vbs)
                partes.append(f"{r.get('symbol')} {tipo[:1]} K{k:g} S{s:g} p={premio} vol={_campo(r, 'volume', 'trades')} "
                              f"due={str(_campo(r, 'due_date', 'maturity_date', 'expiration') or '')[:10]} "
                              f"→ api {c[2]:.1f} / bs {vbs and round(vbs, 1)}")
            bs = _media(vis_bs)
            det_m = f"dtm={venc} " + ' | '.join(partes)
        print(f'  {dia:10} {_fmt(atual)} {_fmt(mensal)} {_fmt(bs)}   atual[{det_atual}]')
        print(f'  {"":10} {"":>6} {"":>6} {"":>6}   mensal[{det_m}]')


def main():
    tks = [t.upper() for t in sys.argv[1:]] or ['CMIG4', 'PETR4', 'BOVA11', 'ENEV3']
    with A.app.app_context():
        token = None
        for u in User.query.all():
            token = Settings.get_value('oplab_token', user_id=u.id)
            if token:
                break
        if not token:
            print('Token OpLab não configurado.')
            return
        global SELIC
        try:
            SELIC = float(Settings.get_value('selic_rate', user_id=u.id, default='14.5')) / 100.0
        except (TypeError, ValueError):
            pass
        for tk in tks:
            diagnostico(tk, token)


if __name__ == '__main__':
    main()
