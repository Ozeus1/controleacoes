"""Carga manual da VolDiaria (VI diária com calls e puts separadas, estilo Opções.Net).

A rotina noturna faz isto sozinha todo dia a partir das 06h30. Este script serve
para a primeira carga e para conferir os números contra o Opções.Net:
para cada papel, grava/atualiza a série e mostra os últimos pregões e o
IV Rank / Percentil de calls, puts e ATM.

Não imprime o token. Uso (na VPS, na raiz do repositório, onde fica o venv/):
    ./venv/bin/python controle_acoes/scripts/vol_diaria_carga.py                 # lista "Com liquidez" + teste
    ./venv/bin/python controle_acoes/scripts/vol_diaria_carga.py CMIG4 BRAV3     # só estes
    ./venv/bin/python controle_acoes/scripts/vol_diaria_carga.py --refazer       # recarrega 1 ano
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as A                              # noqa: E402
from models import VolDiaria                 # noqa: E402


def _f(v, w=6):
    return f'{v:{w}.1f}' if isinstance(v, (int, float)) else f'{"-":>{w}}'


def _lado(nome, st):
    if not st:
        return f'    {nome:5} (menos de 20 pregões)'
    return (f"    {nome:5} VI {_f(st['iv_atual'])}   IV Rank {_f(st['iv_rank'])}   Perc. {_f(st['percentil'])}"
            f"   mín {_f(st['iv_min'])}  méd {_f(st['iv_media'])}  máx {_f(st['iv_max'])}   ({st['dias']} pregões)")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    refazer = '--refazer' in sys.argv
    with A.app.app_context():
        A.db.create_all()                    # garante as tabelas novas
        tks = [t.upper() for t in args] or A._vol_diaria_tickers()
        print(f'{len(tks)} papéis: {" ".join(tks)}')
        token = A._vol_diaria_token()
        if not token:
            print('Nenhum usuário com token OpLab.')
            return
        for tk in tks:
            print(f'\n==================== {tk} ====================')
            try:
                r = A._vol_diaria_atualiza(tk, token, forcar=refazer)
            except Exception as e:           # noqa: BLE001
                A.db.session.rollback()
                print(f'  ERRO: {e}')
                continue
            print(f"  carga desde {r['de']}: {r['linhas']} linhas do histórico -> {r['pregoes']} pregões "
                  f"({r['novos']} novos), último {r['ultimo']}, {r['segundos']} s")
            try:
                A._vol_diaria_ficha(tk, token)
            except Exception as e:           # noqa: BLE001
                A.db.session.rollback()
                print(f'  ficha: ERRO {e}')
            try:
                print(f'  preços/EWMA (Yahoo): {A._vol_diaria_precos(tk)} pregões')
                if A._VOL_DIARIA_COMPLETADOS.get(tk):
                    print(f'  pregões que faltavam no Yahoo (preenchidos): {A._VOL_DIARIA_COMPLETADOS[tk]}')
            except Exception as e:           # noqa: BLE001
                A.db.session.rollback()
                print(f'  preços/EWMA: ERRO {e}')
            rows = (VolDiaria.query.filter_by(ticker=tk).order_by(VolDiaria.dia.desc()).limit(6).all())[::-1]
            print(f"  {'pregão':10} {'spot':>8} {'venc.':10} {'pr.':>3} {'calls':>6} {'puts':>6} {'ATM':>6} {'dif':>5}")
            for x in rows:
                dif = abs(x.iv_call - x.iv_put) if (x.iv_call and x.iv_put) else None
                print(f"  {x.dia:10} {x.spot or 0:8.2f} {x.venc or '-':10} {x.du or 0:>3} "
                      f"{_f(x.iv_call)} {_f(x.iv_put)} {_f(x.iv_atm)} {_f(dif, 5)}   (séries {x.n_call}c/{x.n_put}p)")
            res = A._vol_diaria_resumo(tk)
            print(f"  Estatísticas sobre {res['pregoes']} pregões (picos isolados fora):")
            print(_lado('CALLs', res['call']))
            print(_lado('PUTs', res['put']))
            print(_lado('ATM', res['atm']))
            print(f"    dif. calls x puts: {_f(res['diff'], 4)}")


if __name__ == '__main__':
    main()
