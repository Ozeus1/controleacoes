/* Delta Estrutural e Delta de Transição, conforme o material de estudo.
 *
 * ESTRUTURAL (pior cenário, ativo além de todos os strikes): soma strike × quantidade.
 *   CALL troca o sinal e mantém o strike (compra −, venda +); PUT mantém o sinal (compra +, venda −).
 *   Positivo = recebe para sair; zero = zero a zero; negativo = paga para sair.
 *   Regras da CALL: compradas = vendidas; a opção mais ITM é a comprada; compradas no mesmo vencimento
 *   das vendidas ou mais longo. Regras da PUT: as duas primeiras, e compradas no mesmo vencimento.
 *   CALLs e PUTs juntas: cada lado é conferido e calculado separado, depois somado; o delta combinado
 *   é o do pior caso (o menor dos lados). Fora da regra não se calcula: o campo avisa o motivo.
 *
 * TRANSIÇÃO (no vencimento): valor da estrutura em cada preço do ativo, só pelo valor intrínseco,
 *   sem mudar sinais (compra recebe, venda paga).
 *
 * Perna: {type: 'CALL'|'PUT'|'STOCK', side: 'BUY'|'SELL', qty, strike, exp: 'AAAA-MM-DD', premium}
 */
(function (global) {
  'use strict';

  function nf(v, casas) {
    return Number(v).toLocaleString('pt-BR', {minimumFractionDigits: casas, maximumFractionDigits: casas});
  }
  function r2(v) { return Math.round(v * 100) / 100 || 0; }
  function brl(v) { return (v < -0.004 ? '−' : '') + 'R$ ' + nf(Math.abs(v), 2); }
  function brlS(v) { return (v > 0.004 ? '+' : '') + brl(v); }
  function cor(v) { return v > 0.004 ? 'dr-pos' : (v < -0.004 ? 'dr-neg' : ''); }
  function num(v) { return '<b class="' + cor(v) + '">' + brlS(v) + '</b>'; }
  function dm(iso) { var p = String(iso || '').split('-'); return p.length === 3 ? p[2] + '/' + p[1] : ''; }
  function sinal(l) { return l.side === 'BUY' ? 1 : -1; }
  function mdc(a, b) { while (b) { var t = a % b; a = b; b = t; } return a; }
  function unicos(lista) { return lista.filter(function (v, i) { return lista.indexOf(v) === i; }); }

  function opcoes(legs) {
    return (legs || []).filter(function (l) { return (l.type === 'CALL' || l.type === 'PUT') && l.qty > 0; });
  }
  function montagem(legs) {            // > 0 = recebeu (crédito)
    return opcoes(legs).reduce(function (a, l) { return a - sinal(l) * l.qty * (l.premium || 0); }, 0);
  }
  function soma(ls, lado) {
    return ls.reduce(function (a, l) { return a + (l.side === lado ? l.qty : 0); }, 0);
  }
  function vencs(ls) { return unicos(ls.map(function (l) { return l.exp; }).filter(Boolean)).sort(); }

  function impedimento(legs, ops) {
    if ((legs || []).some(function (l) { return l.type === 'STOCK' && l.qty > 0; }))
      return 'a estrutura tem ação; o material calcula só com opções';
    if (ops.some(function (l) { return !(l.strike > 0); })) return 'há perna sem strike';
    return null;
  }

  // Um lado (só CALLs ou só PUTs): confere as três regras e soma os strikes.
  function lado(tipo, s) {
    var x = {tipo: tipo, ok: false};
    function falha(m) { x.motivo = m; return x; }
    var c = soma(s, 'BUY'), v = soma(s, 'SELL');
    if (c !== v) return falha('compradas (' + nf(c, 0) + ') ≠ vendidas (' + nf(v, 0) + ')');
    // a mais ITM (CALL: menor strike; PUT: maior) com saldo tem de ser comprada
    var saldo = {};
    s.forEach(function (l) { saldo[l.strike] = (saldo[l.strike] || 0) + sinal(l) * l.qty; });
    var ks = Object.keys(saldo).map(Number).sort(function (a, b) { return tipo === 'CALL' ? a - b : b - a; });
    for (var i = 0; i < ks.length; i++) {
      if (!saldo[ks[i]]) continue;
      if (saldo[ks[i]] < 0) return falha('a mais ITM (strike ' + nf(ks[i], 2) + ') é vendida; a regra exige que seja comprada');
      break;
    }
    var datadas = s.filter(function (l) { return l.exp; }).length;
    if (datadas && datadas < s.length) return falha('há perna sem vencimento');
    if (tipo === 'PUT' && vencs(s).length > 1) return falha('os vencimentos têm de ser iguais');
    var vc = vencs(s.filter(function (l) { return l.side === 'BUY'; }));
    var vv = vencs(s.filter(function (l) { return l.side === 'SELL'; }));
    if (vc.length && vv.length && vc[0] < vv[vv.length - 1]) return falha('há comprada vencendo antes de uma vendida');
    x.ok = true;
    x.strikes = ks.length;
    x.termos = s.map(function (l) { return {sinal: (tipo === 'CALL' ? -1 : 1) * sinal(l), qty: l.qty, strike: l.strike}; });
    x.valor = r2(x.termos.reduce(function (a, t) { return a + t.sinal * t.qty * t.strike; }, 0));
    return x;
  }

  function estrutural(legs) {
    var ops = opcoes(legs);
    if (!ops.length) return null;
    var imp = impedimento(legs, ops);
    if (imp) return {ok: false, motivo: imp, lados: []};
    var lados = [];
    ['CALL', 'PUT'].forEach(function (tipo) {
      var s = ops.filter(function (l) { return l.type === tipo; });
      if (s.length) lados.push(lado(tipo, s));
    });
    var fora = lados.filter(function (l) { return !l.ok; });
    if (fora.length)
      return {ok: false, lados: lados,
              motivo: fora.map(function (l) { return l.tipo + 's: ' + l.motivo; }).join('; ')};
    var valor = Math.min.apply(null, lados.map(function (l) { return l.valor; }));
    var total = r2(lados.reduce(function (a, l) { return a + l.valor; }, 0));
    var unidade = ops.reduce(function (a, l) { return mdc(a, l.qty); }, 0) || 1;
    var avisos = [];
    if (ops.every(function (l) { return !l.exp; }))
      avisos.push('Sem vencimento informado: as pernas foram consideradas no mesmo vencimento.');
    if (valor < -0.004 && montagem(legs) < -0.004)
      avisos.push('Montagem paga com delta negativo: o material recomenda montar no zero a zero ou com crédito.');
    if (lados.some(function (l) { return l.tipo === 'PUT' && l.strikes >= 3 && Math.abs(l.valor) < 0.005; }))
      avisos.push('Borboleta com PUT: há risco de volatilidade ao desmontar.');
    return {ok: true, valor: valor, soma: total, porUnidade: r2(valor / unidade), lados: lados, avisos: avisos};
  }

  function transicao(legs, spot) {
    var ops = opcoes(legs);
    if (!ops.length) return null;
    var imp = impedimento(legs, ops);
    if (imp) return {ok: false, motivo: imp};
    function fluxo(l, S) { return sinal(l) * l.qty * Math.max(0, l.type === 'CALL' ? S - l.strike : l.strike - S); }
    function ponto(rotulo, S, extra) {
      var f = ops.map(function (l) { return r2(fluxo(l, S)); });
      return {rotulo: rotulo, preco: S, fluxos: f, atual: !!extra,
              total: r2(f.reduce(function (a, b) { return a + b; }, 0))};
    }
    var ks = unicos(ops.map(function (l) { return l.strike; })).sort(function (a, b) { return a - b; });
    var k1 = ks[0], kn = ks[ks.length - 1];
    var cen = [ponto('Queda (< ' + nf(k1, 2) + ')', k1 * 0.9)];
    ks.forEach(function (k) { cen.push(ponto('Strike ' + nf(k, 2), k)); });
    cen.push(ponto('Alta (> ' + nf(kn, 2) + ')', kn * 1.1));
    if (spot > 0) cen.push(ponto('Cotação atual', spot, true));
    cen.sort(function (a, b) { return a.preco - b.preco; });
    var nosStrikes = ks.map(function (k) { return ponto('', k); });
    var pico = nosStrikes.reduce(function (a, b) { return b.total > a.total ? b : a; });
    var fundo = nosStrikes.reduce(function (a, b) { return b.total < a.total ? b : a; });
    function saldoQtd(tipo) {
      return ops.reduce(function (a, l) { return a + (l.type === tipo ? sinal(l) * l.qty : 0); }, 0);
    }
    var vs = vencs(ops), avisos = [];
    if (vs.length > 1)
      avisos.push('Vencimentos diferentes: calculado pelo valor intrínseco em ' + dm(vs[0]) +
                  ' (o mais curto). As pernas mais longas ainda terão valor extrínseco nessa data.');
    return {ok: true, ops: ops, cenarios: cen, variosVencs: vs.length > 1, avisos: avisos, montagem: r2(montagem(legs)),
            // abaixo do menor strike só as PUTs se mexem; acima do maior, só as CALLs
            baixo: {valor: nosStrikes[0].total, porReal: saldoQtd('PUT'), strike: k1},
            alto: {valor: nosStrikes[nosStrikes.length - 1].total, porReal: saldoQtd('CALL'), strike: kn},
            pico: pico, fundo: fundo};
  }

  // ── Campos ──────────────────────────────────────────────────────────────
  // Painel próprio, fora da grade de números: .dr-painel > .dr-bloco (título + corpo).
  function estilo() {
    if (document.getElementById('dr-css')) return;
    var st = document.createElement('style'); st.id = 'dr-css';
    st.textContent = [
      '.dr-painel{display:flex;flex-wrap:wrap;gap:.55rem;margin:.55rem 0 0;align-items:stretch;text-align:left}',
      '.dr-bloco{flex:1 1 17rem;min-width:0;display:flex;flex-direction:column;background:var(--hover-bg);' +
        'border:1px solid var(--border-color);border-radius:8px;padding:.6rem .8rem}',
      '.dr-bloco.dr-larga{flex:2 1 28rem}',
      '.dr-tit{font-size:.72rem;font-weight:600;text-transform:uppercase;letter-spacing:.03em;color:var(--text-secondary)}',
      '.dr-pos{color:var(--success-color,#10b981)!important}.dr-neg{color:var(--danger-color,#ef4444)!important}',
      '.dr-al{color:#f59e0b!important}[data-theme="light"] .dr-al{color:#92400e!important}',
      '.dr-topo{display:flex;flex-wrap:wrap;align-items:baseline;gap:.25rem .6rem;margin-top:.3rem}',
      '.dr-valor{font-size:1.35rem;font-weight:700;white-space:nowrap;font-variant-numeric:tabular-nums}',
      '.dr-selo{display:inline-block;font-size:.72rem;font-weight:600;border-radius:999px;padding:1px 9px;' +
        'border:1px solid var(--border-color);color:var(--text-primary)}',
      '.dr-selo.dr-al{border-color:currentColor}',
      '.dr-sub{display:block;font-size:.76rem;line-height:1.45;color:var(--text-secondary);margin-top:.15rem}',
      '.dr-linhas{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:.15rem .8rem;max-width:21rem;' +
        'margin-top:.45rem;padding-top:.4rem;border-top:1px solid var(--border-color);font-size:.8rem}',
      '.dr-linhas span{color:var(--text-secondary)}.dr-linhas b{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}',
      '.dr-cen{display:grid;grid-template-columns:repeat(auto-fit,minmax(8.6rem,1fr));gap:.45rem;margin-top:.4rem}',
      '.dr-cel{border:1px solid var(--border-color);border-radius:6px;padding:.4rem .55rem;background:var(--card-bg)}',
      '.dr-cel span{display:block;font-size:.72rem;color:var(--text-secondary)}',
      '.dr-cel b{display:block;font-size:1.05rem;white-space:nowrap;font-variant-numeric:tabular-nums}',
      '.dr-cel small{display:block;font-size:.7rem;line-height:1.35;color:var(--text-secondary)}',
      '.dr-link{align-self:flex-start;width:auto;margin:auto 0 0;padding:.45rem 0 0;min-height:0;background:none;border:0;' +
        'cursor:pointer;font-size:.76rem;font-weight:500;text-decoration:underline;color:var(--accent-color,#60a5fa)}',
      '@media (pointer:coarse){.dr-link{min-height:44px}}',
      '.dr-corpo{display:flex;flex-direction:column;flex:1}',
      '#dr-modal{margin:auto;width:100%;max-width:min(96vw,820px);max-height:90vh;overflow:auto;padding:1rem 1.1rem;' +
        'border:1px solid var(--border-color);border-radius:10px;background:var(--card-bg,#111827);color:var(--text-primary);' +
        'font-size:.84rem;line-height:1.5;text-align:left}',
      '#dr-modal::backdrop{background:rgba(0,0,0,.6)}#dr-modal h3{font-size:1.05rem;margin:.2rem 0 .4rem}',
      '#dr-modal p{margin:0 0 .5rem}#dr-modal .dr-rola{overflow-x:auto;margin-bottom:.6rem}',
      '#dr-modal table{min-width:0;width:100%;font-size:.8rem}#dr-modal th,#dr-modal td{padding:.3rem .5rem;text-align:right;white-space:nowrap}',
      '#dr-modal th:first-child,#dr-modal td:first-child{text-align:left}#dr-modal tr.dr-atual td{background:rgba(96,165,250,.14)}',
      '#dr-modal form{text-align:right;margin:.4rem 0 0}'
    ].join('');
    document.head.appendChild(st);
  }

  function linkModal(texto, legs, spot, primeiro) {
    var b = document.createElement('button');
    b.type = 'button'; b.className = 'dr-link'; b.textContent = texto;
    b.addEventListener('click', function (ev) { ev.preventDefault(); ev.stopPropagation(); abrirModal(legs, spot, primeiro); });
    return b;
  }

  function limpa(el) {
    el.classList.remove('positive', 'negative');
    el.classList.add('dr-corpo');
    el.textContent = '';
  }

  function rotuloLado(l) { return l.tipo === 'CALL' ? 'CALLs (alta)' : 'PUTs (queda)'; }
  function linha(rotulo, v) { return '<span>' + rotulo + '</span>' + num(v); }

  function htmlEstrutural(r) {
    var linhas = '';
    if (!r.ok) {
      r.lados.forEach(function (l) { if (l.ok) linhas += linha('Só ' + rotuloLado(l), l.valor); });
      return '<div class="dr-topo"><span class="dr-selo dr-al">⚠ Não calculável</span></div>' +
        '<span class="dr-sub">' + r.motivo + '</span>' + (linhas ? '<div class="dr-linhas">' + linhas + '</div>' : '');
    }
    var dois = r.lados.length > 1;
    var h = '<div class="dr-topo"><span class="dr-valor ' + cor(r.valor) + '">' + brlS(r.valor) + '</span>' +
      '<span class="dr-selo">' + (r.valor > 0.004 ? 'recebe para sair' : r.valor < -0.004 ? 'paga para sair' : 'zero a zero') +
      '</span></div><span class="dr-sub">' + (dois ? 'pior caso · ' : '') +
      (r.porUnidade > 0 ? '+' : '') + nf(r.porUnidade, 2) + ' por estrutura</span>';
    if (dois) {
      r.lados.forEach(function (l) { linhas += linha(rotuloLado(l), l.valor); });
      h += '<div class="dr-linhas">' + linhas + linha('Soma dos lados', r.soma) + '</div>';
    }
    r.avisos.forEach(function (a) { h += '<span class="dr-sub dr-al">⚠ ' + a + '</span>'; });
    return h;
  }

  function campoEstrutural(el, r, legs, spot) {
    limpa(el);
    if (!r) { el.textContent = '—'; return; }
    el.innerHTML = htmlEstrutural(r);
    el.appendChild(linkModal('ver cálculo', legs, spot, 'estrutural'));
  }

  function ladoTexto(x, direcao) {
    var t = num(x.valor);
    if (x.porReal)
      t += ' e ' + (x.porReal > 0 ? 'ganha ' : 'perde ') + 'R$ ' + nf(Math.abs(x.porReal), 0) + ' por R$ 1 de ' + direcao;
    return t;
  }

  function celula(rotulo, v, nota) {
    return '<div class="dr-cel"><span>' + rotulo + '</span>' + num(v) + (nota ? '<small>' + nota + '</small>' : '') + '</div>';
  }
  function inclinacao(x, direcao) {
    if (!x.porReal) return 'não muda dali em diante';
    return (x.porReal > 0 ? 'ganha ' : 'perde ') + 'R$ ' + nf(Math.abs(x.porReal), 0) + ' por R$ 1 de ' + direcao;
  }

  function campoTransicao(el, r, legs, spot) {
    limpa(el);
    if (!r) { el.textContent = '—'; return; }
    if (!r.ok) {
      el.innerHTML = '<div class="dr-topo"><span class="dr-selo dr-al">⚠ Não calculável</span></div>' +
        '<span class="dr-sub">' + r.motivo + '</span>';
    } else {
      // na ordem do preço do ativo: queda → strikes (melhor/pior) → alta
      var meio = [{rotulo: 'Melhor em ', p: r.pico}];
      if (r.fundo.total < Math.min(r.baixo.valor, r.alto.valor) - 0.004) meio.push({rotulo: 'Pior em ', p: r.fundo});
      meio.sort(function (a, b) { return a.p.preco - b.p.preco; });
      var h = celula('Queda abaixo de ' + nf(r.baixo.strike, 2), r.baixo.valor, inclinacao(r.baixo, 'queda'));
      meio.forEach(function (m) { h += celula(m.rotulo + nf(m.p.preco, 2), m.p.total); });
      h += celula('Alta acima de ' + nf(r.alto.strike, 2), r.alto.valor, inclinacao(r.alto, 'alta'));
      el.innerHTML = '<div class="dr-cen">' + h + '</div>';
    }
    el.appendChild(linkModal('ver cenários', legs, spot, 'transicao'));
  }

  // ── Modal com os cenários e a explicação ────────────────────────────────
  function secaoTransicao(r) {
    var h = '<h3>Delta de Transição: a estrutura no vencimento</h3>' +
      '<p>É o quanto a estrutura vale no dia do vencimento em cada preço do ativo. Conta só o <b>valor intrínseco</b>: ' +
      'a CALL vale <b>ativo − strike</b> quando o ativo está acima do strike; a PUT vale <b>strike − ativo</b> quando ele está ' +
      'abaixo; fora disso, vira pó. Os sinais não mudam: da opção comprada você <b>recebe</b>, a vendida você <b>paga</b>.</p>';
    if (!r.ok) return h + '<p class="dr-al">⚠ Não calculável: ' + r.motivo + '.</p>';
    h += '<p><b>Com a montagem</b> soma o crédito recebido (ou desconta o débito pago) na entrada, aqui ' + num(r.montagem) +
      ': é o lucro ou prejuízo, sem custos e impostos.</p><div class="dr-rola"><table class="no-datatable"><thead><tr><th>Cenário</th><th>Ativo</th><th>Transição</th><th>Com a montagem</th>';
    r.ops.forEach(function (l) {
      h += '<th>' + (l.side === 'BUY' ? 'C ' : 'V ') + nf(l.qty, 0) + ' ' + l.type + ' ' + nf(l.strike, 2) +
        (r.variosVencs && l.exp ? ' (' + dm(l.exp) + ')' : '') + '</th>';
    });
    h += '</tr></thead><tbody>';
    r.cenarios.forEach(function (c) {
      h += '<tr' + (c.atual ? ' class="dr-atual"' : '') + '><td>' + c.rotulo + '</td><td>' + nf(c.preco, 2) + '</td>' +
        '<td>' + num(c.total) + '</td><td>' + num(r2(c.total + r.montagem)) + '</td>' +
        c.fluxos.map(function (f) { return '<td class="' + cor(f) + '">' + (f ? brlS(f) : 'pó') + '</td>'; }).join('') + '</tr>';
    });
    h += '</tbody></table></div><p>Queda abaixo de ' + nf(r.baixo.strike, 2) + ': ' + ladoTexto(r.baixo, 'queda') +
      '.<br>Alta acima de ' + nf(r.alto.strike, 2) + ': ' + ladoTexto(r.alto, 'alta') + '.</p>';
    r.avisos.forEach(function (a) { h += '<p class="dr-al">⚠ ' + a + '</p>'; });
    return h;
  }

  function secaoEstrutural(r) {
    var h = '<h3>Delta Estrutural: o pior cenário</h3>' +
      '<p>Quanto você recebe (+) ou paga (−) para encerrar a estrutura quando o ativo passa de todos os strikes. ' +
      'Soma strike × quantidade. Na <b>CALL troca o sinal</b> e mantém o strike (compra −, venda +). ' +
      'Na <b>PUT mantém o sinal</b> (compra +, venda −).</p>' +
      '<p><b>CALL:</b> 1) compradas = vendidas; 2) a opção mais ITM é comprada; 3) compradas no mesmo vencimento ' +
      'das vendidas ou mais longo.<br><b>PUT:</b> 1) compradas = vendidas; 2) a opção mais ITM é comprada; ' +
      '3) compradas no mesmo vencimento.</p>' +
      '<p>Com CALLs e PUTs juntas, cada lado é calculado separado e depois somado. O delta estrutural combinado ' +
      'é o do <b>pior caso</b> (o menor dos dois), porque o ativo só pode disparar para um lado.</p>';
    if (!r.lados.length) return h + '<p class="dr-al">⚠ Não calculável: ' + r.motivo + '.</p>';
    r.lados.forEach(function (l) {
      h += '<p><b>' + rotuloLado(l) + ':</b> ' + (l.ok ? l.termos.map(function (x) {
        return (x.sinal > 0 ? '+' : '−') + ' (' + nf(x.qty, 0) + ' × ' + nf(x.strike, 2) + ')';
      }).join(' ') + ' = ' + num(l.valor) : '<span class="dr-al">⚠ ' + l.motivo + '</span>') + '</p>';
    });
    if (!r.ok) return h + '<p class="dr-al">⚠ Delta estrutural não calculável.</p>';
    if (r.lados.length > 1)
      h += '<p><b>Soma dos lados:</b> ' + num(r.soma) + '<br><b>Delta estrutural combinado (pior caso):</b> ' + num(r.valor) + '</p>';
    r.avisos.forEach(function (a) { h += '<p class="dr-al">⚠ ' + a + '</p>'; });
    return h;
  }

  function abrirModal(legs, spot, primeiro) {
    estilo();
    var d = document.getElementById('dr-modal');
    if (!d) {
      d = document.createElement('dialog'); d.id = 'dr-modal';
      d.addEventListener('click', function (ev) { if (ev.target === d) d.close(); });
      document.body.appendChild(d);
    }
    var t = transicao(legs, spot), e = estrutural(legs);
    var partes = [t ? secaoTransicao(t) : '', e ? secaoEstrutural(e) : ''];
    if (primeiro === 'estrutural') partes.reverse();
    d.innerHTML = partes.join('<hr>') + '<form method="dialog"><button class="btn btn-secondary btn-sm" style="width:auto;">Fechar</button></form>';
    if (d.showModal) d.showModal(); else d.setAttribute('open', '');
    d.scrollTop = 0;
  }

  function mostrar(elEstrutural, elTransicao, legs, spot) {
    estilo();
    var copia = (legs || []).map(function (l) {
      return {type: l.type, side: l.side, qty: +l.qty || 0, strike: +l.strike || 0, exp: l.exp || null, premium: +l.premium || 0};
    });
    if (elEstrutural) campoEstrutural(elEstrutural, estrutural(copia), copia, spot);
    if (elTransicao) campoTransicao(elTransicao, transicao(copia, spot), copia, spot);
  }

  if (typeof document !== 'undefined') estilo();      // o painel já nasce estilizado, antes do 1º cálculo
  var api = {estrutural: estrutural, transicao: transicao, mostrar: mostrar};
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  global.DeltaRegras = api;
})(typeof window !== 'undefined' ? window : this);
