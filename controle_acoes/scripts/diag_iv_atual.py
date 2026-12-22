"""De onde vem a "VI atual" de cada papel na OpLab?

O Ranking de Volatilidade mostrava CMIG4 com VI 46,8% / IV Rank 100, enquanto o
site da OpLab mostrava Atual 22,72% / IV Rank 21,40 (mesmo percentil e mesma
mín/máx). Este script mostra, lado a lado, tudo o que a API devolve sobre
volatilidade para o papel, e a VI das opções mais ATM de cada vencimento da
cadeia de hoje, para achar qual número corresponde ao do site.

Não imprime o token. Uso (na VPS, na raiz do repositório, onde fica o venv/):
    ./venv/bin/python controle_acoes/scripts/diag_iv_atual.py CMIG4 PETR4 SLCE3 ENEV3
"""
import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as A                              # noqa: E402
from models import Settings, User            # noqa: E402

PALAVRAS = ('iv', 'ewma', 'vol', 'stdv', 'hv', 'rank', 'percent')
SELIC = 0.145


def _campos_vol(d, prefixo=''):
    """Todos os campos (inclusive dentro de sub-dicionários) que falam de volatilidade."""
    out = []
    if not isinstance(d, dict):
        return out
    for k, v in d.items():
        nome = prefixo + str(k)
        if isinstance(v, dict):
            out.extend(_campos_vol(v, nome + '.'))
        elif any(p in str(k).lower() for p in PALAVRAS):
            out.append((nome, v))
    return out


def _endpoint(path, token):
    try:
        d = A._oplab_get_json(path, token, timeout=25)
    except Exception as e:                    # noqa: BLE001
        return None, str(e)
    if isinstance(d, list):
        d = d[0] if d else {}
    return d, None


def _num(v):
    try:
        f = float(v)
        return f if f == f else None
    except (TypeError, ValueError):
        return None


def diagnostico(tk, token):
    print(f'\n==================== {tk} ====================')
    spot = None
    for path in (f'/market/instruments/{tk}', f'/market/stocks/{tk}'):
        d, err = _endpoint(path, token)
        print(f'\n[{path}]')
        if err:
            print(f'    ERRO: {err}')
            continue
        for k in ('close', 'last', 'price', 'updated_at', 'time'):
            if d.get(k) is not None:
                print(f'    {k:28} = {d.get(k)}')
        spot = spot or _num(d.get('close')) or _num(d.get('last')) or _num(d.get('price'))
        for nome, v in sorted(_campos_vol(d)):
            print(f'    {nome:28} = {v}')

    # cadeia de hoje: VI média das 4 opções mais ATM de cada vencimento
    try:
        cadeia = A._oplab_get_json(f'/market/options/{tk}', token, timeout=30)
    except Exception as e:                    # noqa: BLE001
        print(f'\n[/market/options/{tk}] ERRO: {e}')
        return
    cadeia = cadeia if isinstance(cadeia, list) else (cadeia or {}).get('options') or []
    if not cadeia:
        print(f'\n[/market/options/{tk}] vazia')
        return
    ex = cadeia[0]
    print(f'\n[/market/options/{tk}] {len(cadeia)} séries · campos de uma série: {sorted(ex.keys())}')
    if not spot:
        spot = _num(ex.get('spot_price'))
    print(f'    spot usado = {spot} · juros = {SELIC*100:.2f}% a.a. · VI calculada por Black-Scholes')
    if not spot:
        return
    # A série não traz VI: calcula pelo prêmio (fechamento e meio do book),
    # com T = dias úteis/252 (days_to_maturity) — 2 strikes mais ATM, call e put.
    por_venc = {}
    for o in cadeia:
        k = _num(o.get('strike'))
        venc = str(o.get('due_date') or '')[:10]
        tipo = str(o.get('category') or o.get('type') or '').upper()[:1]
        if k and venc and tipo in ('C', 'P'):
            por_venc.setdefault(venc, []).append(o)
    hoje = date.today()
    print(f'    {"venc.":10} {"d.c.":>4} {"d.u.":>4} {"VI fech.":>8} {"VI meio":>8} {"volume":>9}   '
          f'séries (símbolo tipo strike fech. bid/ask vol → VI fech./meio)')
    for venc in sorted(por_venc)[:10]:
        series = por_venc[venc]
        strikes = sorted({_num(o.get('strike')) for o in series}, key=lambda k: abs(k - spot))[:2]
        regs = [o for o in series if _num(o.get('strike')) in strikes]
        try:
            dc = (date.fromisoformat(venc) - hoje).days
        except ValueError:
            dc = 0
        du = _num(regs[0].get('days_to_maturity')) if regs else None
        T = (du / 252.0) if du else max(dc, 1) / 365.0
        vis_f, vis_m, det, vol_tot = [], [], [], 0.0
        for o in sorted(regs, key=lambda o: (str(o.get('category')), _num(o.get('strike')))):
            k = _num(o.get('strike'))
            call = str(o.get('category') or o.get('type')).upper().startswith('C')
            intr = max(0.0, (spot - k) if call else (k - spot))
            fech, bid, ask = _num(o.get('close')), _num(o.get('bid')), _num(o.get('ask'))
            meio = (bid + ask) / 2 if (bid and ask and ask >= bid) else None
            vf = A._implied_vol(spot, k, T, SELIC, fech, call) * 100 if (fech and fech > intr) else None
            vm = A._implied_vol(spot, k, T, SELIC, meio, call) * 100 if (meio and meio > intr) else None
            if vf:
                vis_f.append(vf)
            if vm:
                vis_m.append(vm)
            vol_tot += _num(o.get('volume')) or 0
            det.append(f"{o.get('symbol')} {'C' if call else 'P'} {k:g} {fech} {bid}/{ask} v{o.get('volume')}"
                       f" → {vf and round(vf, 1)}/{vm and round(vm, 1)}")
        mf = f'{sum(vis_f)/len(vis_f):8.2f}' if vis_f else f'{"-":>8}'
        mm = f'{sum(vis_m)/len(vis_m):8.2f}' if vis_m else f'{"-":>8}'
        print(f'    {venc:10} {dc:>4} {str(int(du)) if du else "?":>4} {mf} {mm} {vol_tot:>9.0f}   '
              + ' | '.join(det))


def main():
    tks = [t.upper() for t in sys.argv[1:]] or ['CMIG4', 'PETR4', 'SLCE3', 'ENEV3']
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
