"""Diagnóstico: qual fonte traz o strike AJUSTADO por proventos?

Para cada opção, compara o strike da cadeia da OpLab (/market/options/{ativo},
usada pela Busca de Rolagem), o da ficha (/market/instruments/{opção}) e o da
brapi (/api/v2/options/analytics).

Só lê: não grava posição nem preço. Não imprime o token. Uso (na VPS, na raiz
do repositório, onde fica o venv/):
    ./venv/bin/python controle_acoes/scripts/diag_strike.py
    ./venv/bin/python controle_acoes/scripts/diag_strike.py PETRM549 PETRN574
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as A                      # noqa: E402
from models import Settings, User    # noqa: E402

PADRAO = ['PETRM549', 'PETRN574']
CAMPOS = ('strike', 'update', 'time', 'date', 'close', 'spot')


def _dono(chave):
    """(user_id, token) do primeiro usuário com o token configurado."""
    for u in User.query.order_by(User.id).all():
        t = (Settings.get_value(chave, user_id=u.id) or '').strip()
        if t:
            return u.id, t
    return None, ''


def _oplab(path, token):
    try:
        return A._oplab_get_json_base(path, token, timeout=20), None
    except Exception as e:                       # noqa: BLE001 - a mensagem pode levar a URL com o token
        return None, type(e).__name__


def _interessa(d):
    return {k: v for k, v in sorted(d.items())
            if any(c in k.lower() for c in CAMPOS) and not isinstance(v, (dict, list))}


def main():
    opcoes = [a.strip().upper() for a in sys.argv[1:]] or PADRAO
    with A.app.app_context():
        _, token = _dono('oplab_token')
        brapi_uid, _ = _dono('brapi_token')
        if not token:
            print('Nenhum token da OpLab configurado.')
            return
        cadeias = {}
        for sym in opcoes:
            print(f'\n==================== {sym} ====================')
            ficha, err = _oplab(f'/market/instruments/{sym}', token)
            if isinstance(ficha, list):
                ficha = ficha[0] if ficha else {}
            if not isinstance(ficha, dict) or not ficha:
                print(f'OpLab ficha: sem dados ({err or "vazio"})')
                continue
            print(f'OpLab ficha:  {_interessa(ficha)}')
            und = str(ficha.get('parent_symbol') or ficha.get('underlying_symbol') or '').upper()
            venc = str(ficha.get('due_date') or ficha.get('expiration_date') or '')[:10]
            if not und:
                print('A ficha não informa o ativo-objeto.')
                continue
            if und not in cadeias:
                d, err = _oplab(f'/market/options/{und}', token)
                if isinstance(d, dict):
                    d = d.get('options') or (d.get('calls') or []) + (d.get('puts') or [])
                cadeias[und] = d or []
                if err:
                    print(f'OpLab cadeia {und}: {err}')
            linha = next((o for o in cadeias[und] if str(o.get('symbol') or '').upper() == sym), None)
            print(f'OpLab cadeia: {_interessa(linha) if linha else "a opção não está na cadeia"}')

            d, err = A._brapi_opt_get('/analytics', {'underlying': und, 'expirationDate': venc}, brapi_uid)
            item = next((i for i in ((d or {}).get('analytics') or [])
                         if str(i.get('symbol') or '').upper() == sym), None)
            if item:
                print(f'brapi:        {_interessa(item)}')
            else:
                motivo = 'a opção não está na resposta' if not err else 'erro na consulta (token/plano?)'
                print(f'brapi:        {motivo} ({und}, venc {venc})')


if __name__ == '__main__':
    main()
