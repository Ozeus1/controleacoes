"""Registro de rolagens: converte as entradas de roll_history (opção, trava,
estruturada, venda de put), os eventos de trades já encerrados e as linhas
digitadas à mão para um formato único. Funções puras, sem banco.

Cada perna: {'s': 'BUY'|'SELL', 't': ticker, 'q': quantidade, 'p': preço}.
Caixa: positivo = crédito (entrou dinheiro), negativo = débito.
"""
from datetime import date, datetime


def data_de(valor):
    """date a partir de date, 'AAAA-MM-DD...' ou 'DD/MM/AAAA...'; None se não der."""
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    s = str(valor or '').strip()
    for fmt, n in (('%Y-%m-%d', 10), ('%d/%m/%Y', 10)):
        try:
            return datetime.strptime(s[:n], fmt).date()
        except ValueError:
            pass
    return None


def _n(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _perna(lado, ticker, qtd, preco):
    return {'s': 'BUY' if lado == 'BUY' else 'SELL', 't': str(ticker or '').upper(),
            'q': int(_n(qtd) or 0), 'p': _n(preco)}


def _resultado(lado, entrada, saida, qtd):
    e, s, q = _n(entrada), _n(saida), _n(qtd)
    if e is None or s is None or not q:
        return None
    return ((e - s) if lado == 'SELL' else (s - e)) * q


def _monta(entry, saiu, entrou, caixa, resultado):
    if not saiu and not entrou:
        return None
    return {
        'data': data_de(entry.get('roll_date') or entry.get('rolled_at')),
        'saiu': saiu, 'entrou': entrou,
        'caixa': None if caixa is None else round(caixa, 2),
        'resultado': None if resultado is None else round(resultado, 2),
        'tipo': entry.get('roll_type') or '',
        'obs': entry.get('notes') or '',
    }


def de_opcao(entry, lado, qtd_posicao=0):
    """Opção avulsa e venda de put (a put não grava quantidade na entrada)."""
    q = entry.get('quantity') or qtd_posicao
    qn = entry.get('new_quantity') or q
    if not entry.get('old_ticker'):
        return None
    saida, novo = _n(entry.get('close_premium')), _n(entry.get('new_premium'))
    caixa = _n(entry.get('net_roll_total'))
    if caixa is None and saida is not None and novo is not None:
        caixa = (novo * qn - saida * q) if lado == 'SELL' else (saida * q - novo * qn)
    return _monta(entry, [_perna(lado, entry['old_ticker'], q, saida)],
                  [_perna(lado, entry.get('new_ticker'), qn, novo)], caixa,
                  _resultado(lado, entry.get('old_premium'), saida, q))


def de_trava(entry, qtd_posicao=0):
    q = entry.get('quantity') or qtd_posicao or 1
    saiu, entrou, res = [], [], []
    for nome, lado in (('long', 'BUY'), ('short', 'SELL')):
        antigo, novo = entry.get(f'old_{nome}_ticker'), entry.get(f'new_{nome}_ticker')
        preco_ant, preco_fech, preco_novo = (entry.get(f'old_{nome}_price'), entry.get(f'close_{nome}_price'),
                                             entry.get(f'new_{nome}_price'))
        mudou = (antigo != novo or _n(preco_ant) != _n(preco_novo)
                 or entry.get(f'old_{nome}_strike') != entry.get(f'new_{nome}_strike'))
        if not antigo or not mudou:
            continue
        saiu.append(_perna(lado, antigo, q, preco_fech))
        entrou.append(_perna(lado, novo, q, preco_novo))
        res.append(_resultado(lado, preco_ant, preco_fech, q))
    res = [r for r in res if r is not None]
    return _monta(entry, saiu, entrou, _n(entry.get('net_roll')), sum(res) if res else None)


def de_estruturada(entry):
    saiu, entrou, res = [], [], []
    for l in entry.get('legs') or []:
        if not isinstance(l, dict):
            continue
        novo_braco, encerrada = bool(l.get('new_leg')), bool(l.get('closed_leg'))
        if l.get('realized_pnl') is None and not novo_braco and not encerrada:
            continue                               # perna que ficou como estava
        if l.get('old_ticker'):
            saiu.append(_perna(l.get('side'), l['old_ticker'], l.get('quantity'), l.get('close_price')))
        if l.get('new_ticker') and not encerrada:
            entrou.append(_perna(l.get('new_side') or l.get('side'), l['new_ticker'],
                                 l.get('new_quantity') or l.get('quantity'), l.get('new_premium')))
        if _n(l.get('realized_pnl')) is not None:
            res.append(_n(l.get('realized_pnl')))
    return _monta(entry, saiu, entrou, _n(entry.get('net_roll')), sum(res) if res else None)


def de_trade_encerrado(details):
    """Rolagens que sobreviveram só no detalhamento de um trade já encerrado.
    Devolve uma lista (uma por data)."""
    d = details if isinstance(details, dict) else {}
    eventos = [e for e in d.get('events') or [] if isinstance(e, dict) and e.get('ticker')]
    if not eventos:                                # opção avulsa: as rolagens viram "pernas"
        pernas = [l for l in d.get('legs') or [] if isinstance(l, dict)]
        for i, l in enumerate(pernas[:-1]):
            if l.get('close_reason') != 'Rolagem':
                continue
            prox = pernas[i + 1]
            eventos.append({'data': l.get('exit_date'), 'ticker': l.get('ticker'), 'side': l.get('side'),
                            'quantity': l.get('qty'), 'entrada': l.get('entry_price'), 'saida': l.get('exit_price'),
                            'novo': prox.get('ticker'), 'novo_premio': prox.get('entry_price'),
                            'nova_qtde': prox.get('qty'), 'pnl': l.get('pnl')})
    por_data = {}
    for e in eventos:
        por_data.setdefault(data_de(e.get('data')), []).append(e)
    out = []
    for dia, evs in por_data.items():
        saiu, entrou, caixa, res = [], [], 0.0, []
        for e in evs:
            lado = e.get('side') or 'SELL'
            q = e.get('quantity') or 0
            saiu.append(_perna(lado, e.get('ticker'), q, e.get('saida')))
            sinal = 1 if lado == 'SELL' else -1
            caixa -= sinal * (_n(e.get('saida')) or 0) * q
            if e.get('novo') and e.get('tipo') != 'Encerrada':
                qn = e.get('nova_qtde') or q
                entrou.append(_perna(lado, e['novo'], qn, e.get('novo_premio')))
                caixa += sinal * (_n(e.get('novo_premio')) or 0) * qn
            if _n(e.get('pnl')) is not None:
                res.append(_n(e.get('pnl')))
        r = _monta({'roll_date': dia}, saiu, entrou, caixa, sum(res) if res else None)
        if r:
            out.append(r)
    return out


def chave(r):
    """Identifica a mesma rolagem vinda de fontes diferentes."""
    pernas = r['saiu'] or r['entrou']
    return '{}|{}|{}'.format(r['data'].isoformat() if r['data'] else '',
                             ','.join(sorted(p['t'] for p in pernas)), sum(p['q'] for p in pernas))[:180]


def _numero(txt):
    t = str(txt).strip().replace('R$', '').replace(' ', '')
    if ',' in t:
        t = t.replace('.', '').replace(',', '.')
    return float(t)


def le_pernas(texto):
    """Uma perna por linha: 'V PETRM549 1300 9,09' (C ou V, código, quantidade, preço)."""
    pernas = []
    for linha in str(texto or '').replace(';', '\n').splitlines():
        partes = linha.split()
        if not partes:
            continue
        erro = f'Perna inválida: "{linha.strip()}". Use: C ou V, código, quantidade, preço.'
        if len(partes) != 4 or partes[0].upper() not in ('C', 'V'):
            raise ValueError(erro)
        try:
            qtd, preco = int(_numero(partes[2])) if ',' in partes[2] else int(partes[2].replace('.', '')), _numero(partes[3])
        except ValueError:
            raise ValueError(erro)
        if qtd <= 0 or preco < 0:
            raise ValueError(erro)
        pernas.append(_perna('BUY' if partes[0].upper() == 'C' else 'SELL', partes[1], qtd, preco))
    return pernas


def texto_pernas(pernas):
    return '\n'.join('{} {} {} {}'.format('C' if p['s'] == 'BUY' else 'V', p['t'], p['q'],
                                          ('%.2f' % (p['p'] or 0)).replace('.', ',')) for p in pernas)


def caixa_das_pernas(saiu, entrou):
    """Desfazer uma vendida custa; abrir uma vendida recebe (e o inverso para comprada)."""
    total = sum((-1 if p['s'] == 'SELL' else 1) * (p['p'] or 0) * p['q'] for p in saiu)
    total += sum((1 if p['s'] == 'SELL' else -1) * (p['p'] or 0) * p['q'] for p in entrou)
    return round(total, 2)


def numero_opcional(txt):
    """'' → None; '-1.234,50' → -1234.5. ValueError se não for número."""
    return None if not str(txt or '').strip() else round(_numero(txt), 2)


def _classe(perna):
    """(lado, CALL/PUT/ATIVO) da perna; na B3 a 5ª letra da opção é A–L (call) ou M–X (put)."""
    letra = perna['t'][4:5]
    especie = 'CALL' if 'A' <= letra <= 'L' else 'PUT' if 'M' <= letra <= 'X' else 'ATIVO'
    return perna['s'], especie


def categoria(saiu, entrou, tipo, origem):
    """'rolagem': cada perna encerrada foi trocada por outra do mesmo lado e tipo.
    'manejo': o resto (só encerrou, só incluiu, mudou de lado ou de CALL/PUT).
    No avulso, o tipo "Manejo" escolhido à mão prevalece."""
    if origem == 'avulso' and tipo == 'MANEJO':
        return 'manejo'
    if not saiu or sorted(map(_classe, saiu)) != sorted(map(_classe, entrou)):
        return 'manejo'
    return 'rolagem'
