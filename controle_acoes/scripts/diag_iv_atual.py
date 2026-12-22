"""De onde vem a "VI atual" de cada papel na OpLab?

O Ranking de Volatilidade mostrava CMIG4 com VI 46,8% / IV Rank 100, enquanto o
site da OpLab mostrava Atual 22,72% / IV Rank 21,40 (mesmo percentil e mesma
mín/máx). Este script mostra, lado a lado, tudo o que a API devolve sobre
volatilidade para o papel, e a VI das opções mais ATM de cada vencimento da
cadeia de hoje, para achar qual número corresponde ao do site.

Não imprime o token. Uso (na VPS, do diretório que tem venv/ e app.py):
    ./venv/bin/python scripts/diag_iv_atual.py CMIG4 PETR4 SLCE3 ENEV3
"""
import os
import sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as A                              # noqa: E402
from models import Settings, User            # noqa: E402

PALAVRAS = ('iv', 'ewma', 'vol', 'stdv', 'hv', 'rank', 'percent')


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
    chave_vi = next((k for k in ('volatility', 'iv', 'implied_volatility', 'vol') if k in ex), None)
    if not spot:
        spot = _num(ex.get('spot_price')) or _num((ex.get('spot') or {}).get('price') if isinstance(ex.get('spot'), dict) else None)
    print(f'    spot usado = {spot} · campo de VI das séries = {chave_vi}')
    if not (spot and chave_vi):
        return
    por_venc = {}
    for o in cadeia:
        k, vi = _num(o.get('strike')), _num(o.get(chave_vi))
        venc = str(o.get('due_date') or o.get('expiration') or '')[:10]
        if not (k and vi and venc):
            continue
        por_venc.setdefault(venc, []).append((abs(k - spot) / spot, vi, o))
    hoje = date.today()
    print(f'    {"venc.":10} {"d.c.":>5} {"VI 4 ATM":>9} {"c/ negócio":>10}   séries mais ATM (símbolo tipo strike VI vol bid ask)')
    for venc in sorted(por_venc)[:8]:
        regs = sorted(por_venc[venc], key=lambda r: r[0])[:4]
        try:
            dc = (date.fromisoformat(venc) - hoje).days
        except ValueError:
            dc = '?'
        media = sum(r[1] for r in regs) / len(regs)
        com_neg = sum(1 for r in regs if (_num(r[2].get('volume')) or 0) > 0)
        det = ' | '.join(f"{r[2].get('symbol')} {str(r[2].get('category') or r[2].get('type') or '')[:1]} "
                         f"{r[2].get('strike')} {r[1]:.1f} v{r[2].get('volume')} {r[2].get('bid')}/{r[2].get('ask')}"
                         for r in regs)
        print(f'    {venc:10} {dc:>5} {media:9.2f} {com_neg:>10}   {det}')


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
        for tk in tks:
            diagnostico(tk, token)


if __name__ == '__main__':
    main()
