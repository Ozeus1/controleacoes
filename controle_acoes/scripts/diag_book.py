"""O que a OpLab e a BRAPI devolvem sobre o LIVRO DE OFERTAS de uma opção?

A Busca de Rolagem mostra só a 1ª linha do book (melhor compra/venda e as
quantidades), que é o que /market/instruments/{opção} da OpLab traz. Este
script lista TODOS os campos que cada API devolve para a opção e destaca os
que falam de book (bid/ask/oferta/profundidade/nível), para saber se dá para
mostrar mais linhas. Na OpLab (testado em 23/12/2026) só há a 1ª linha: bid, ask,
bid_volume e ask_volume, também em /market/quote e /market/options/details; os
caminhos /market/book, /market/instruments/{t}/book e /market/realtime/book não
existem. Na BRAPI consulta a cadeia (/api/v2/options/chain) e o analytics do
vencimento da série.

Não imprime os tokens (qualquer texto que contenha um token é mascarado).
Uso (na VPS, na raiz do repositório, onde fica o venv/), com o pregão ABERTO:
    ./venv/bin/python controle_acoes/scripts/diag_book.py ASAIA105 ASAIB107
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import requests                              # noqa: E402
import app as A                              # noqa: E402
from models import Settings, User            # noqa: E402

PALAVRAS = ('bid', 'ask', 'book', 'offer', 'oferta', 'depth', 'level', 'nivel', 'buy', 'sell', 'volume', 'qty', 'quant')
SEGREDOS = []


def _limpa(texto):
    s = str(texto)
    for t in SEGREDOS:
        if t:
            s = s.replace(t, '***')
    return s


def _campos(d, prefixo='', prof=0):
    """(nome, valor) de todos os campos, inclusive dentro de dicionários e da 1ª posição de listas."""
    out = []
    if prof > 4:
        return out
    if isinstance(d, dict):
        for k, v in d.items():
            nome = prefixo + str(k)
            if isinstance(v, (dict, list)):
                out.append((nome, f'<{type(v).__name__} com {len(v)} item(ns)>'))
                out.extend(_campos(v, nome + '.', prof + 1))
            else:
                out.append((nome, v))
    elif isinstance(d, list) and d:
        out.extend(_campos(d[0], prefixo + '[0].', prof + 1))
    return out


def _mostra(titulo, d):
    print(f'\n[{titulo}]')
    campos = _campos(d)
    if not campos:
        print('    (vazio)')
        return
    book = [(n, v) for n, v in campos if any(p in n.lower() for p in PALAVRAS)]
    print(f'    {len(campos)} campo(s). Os que falam de book:')
    for n, v in book or [('(nenhum)', '')]:
        print(f'      * {n:40} = {_limpa(v)[:120]}')
    print('    Todos os campos: ' + _limpa(', '.join(n for n, _ in campos))[:3000])


def _oplab(path, token):
    try:
        d = A._oplab_get_json_base(path, token, timeout=15, retries=0)
        return d, None
    except Exception as e:                    # noqa: BLE001
        return None, _limpa(e)[:200]


def _brapi(url, params, token):
    p = dict(params or {})
    if token:
        p['token'] = token
    try:
        r = requests.get(url, params=p, timeout=20, headers={'User-Agent': 'MyInvest/1.0'})
    except requests.exceptions.RequestException as e:
        return None, _limpa(e)[:200]
    if r.status_code != 200:
        return None, f'HTTP {r.status_code}: ' + _limpa(r.text)[:600]
    try:
        return r.json(), None
    except ValueError:
        return None, 'resposta não é JSON'


def diagnostico(tk, oplab, brapi):
    print(f'\n==================== {tk} ====================')
    und = venc = ''
    if oplab:
        d, err = _oplab(f'/market/instruments/{tk}', oplab)
        if err:
            print(f'\n[OpLab /market/instruments/{tk}] ERRO: {err}')
        else:
            d = d[0] if isinstance(d, list) and d else d
            und = str((d or {}).get('parent_symbol') or (d or {}).get('underlying') or '')
            venc = str((d or {}).get('due_date') or '')[:10]
            _mostra(f'OpLab /market/instruments/{tk}', d)
    else:
        print('Token OpLab não configurado.')

    if brapi is not None:
        d, err = _brapi(f'https://brapi.dev/api/quote/{tk}', {}, brapi)
        if err:
            print(f'\n[BRAPI /api/quote/{tk}] {err}')
        else:
            _mostra(f'BRAPI /api/quote/{tk}', (d or {}).get('results') or d)
        if und and venc:
            # módulo de opções da BRAPI: cadeia e analytics do vencimento da série (a resposta traz uma linha por série)
            for path in ('/chain', '/analytics'):
                d, err = _brapi('https://brapi.dev/api/v2/options' + path, {'underlying': und, 'expirationDate': venc}, brapi)
                rot = f'BRAPI /api/v2/options{path}?underlying={und}&expirationDate={venc}'
                if err:
                    print(f'\n[{rot}] {err}')
                    continue
                serie = _acha(d, tk)
                _mostra(rot + (f' — série {tk}' if serie else f' — série {tk} NÃO encontrada; resposta inteira'), serie or d)
        elif brapi is not None:
            print('\n[BRAPI opções] sem ativo/vencimento da série (a OpLab não respondeu) — pulado')


def _acha(d, tk, prof=0):
    """A série `tk` em qualquer lista da resposta (procura um dicionário cujo símbolo seja o ticker)."""
    if prof > 5:
        return None
    if isinstance(d, dict):
        for k in ('symbol', 'ticker', 'code', 'option', 'optionSymbol'):
            if str(d.get(k) or '').upper() == tk:
                return d
        for v in d.values():
            r = _acha(v, tk, prof + 1)
            if r:
                return r
    elif isinstance(d, list):
        for v in d:
            r = _acha(v, tk, prof + 1)
            if r:
                return r
    return None


def main():
    tks = [t.upper() for t in sys.argv[1:]]
    if not tks:
        print('Informe ao menos um ticker de opção. Ex.: diag_book.py ASAIA105 ASAIB107')
        return
    with A.app.app_context():
        oplab = brapi = None
        for u in User.query.all():
            oplab = oplab or Settings.get_value('oplab_token', user_id=u.id)
            brapi = brapi or Settings.get_value('brapi_token', user_id=u.id)
        SEGREDOS.extend([oplab or '', brapi or ''])
        n = A.now_brt()
        print(f'Horário: {n:%d/%m/%Y %H:%M} · pregão {"aberto" if A._b3_pregao_aberto() else "FECHADO (o book pode vir vazio)"}'
              f' · OpLab {"ok" if oplab else "sem token"} · BRAPI {"ok" if brapi else "sem token"}')
        for tk in tks:
            diagnostico(tk, oplab, brapi or '')


if __name__ == '__main__':
    main()
