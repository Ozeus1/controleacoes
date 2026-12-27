/**
 * PntBoca — modal "enviar para o Pnt": busca a boca (bid/ask) das pernas, calcula a boca de execução imediata,
 * sugere um valor que NÃO cruza o book (o Pnt só aceita ofertas melhores que o book; uma oferta que executaria
 * na hora é recusada) e copia a linha no formato do Pnt:
 *     TICKERS(TAB) C/V(TAB) QUANTIDADES(TAB) BOCA        — boca: + paga (débito) · − recebe (crédito), por unidade da proporção
 *     (MultiLeg 'Dif pond' do Pnt: o coeficiente é o saldo ÷ o MDC das quantidades; 200/300/300/200 → unidade 100, proporção 2:3:3:2.
 *     Dividir pela 1ª perna (200) dava metade do valor de mercado e o Pnt recusava a ordem: 'too aggressive for market Coef.')
 *
 * Uso:  PntBoca.abrir({
 *   titulo, tituloOperacao, tituloInfo, infoHtml(ctx)|string,
 *   pernas: [{ticker, acao:'BUY'|'SELL' (ordem a executar), origem:'BUY'|'SELL'|null, qty, tipo, strike, exp, ref, cols:[...]}],
 *   colunasPerna: [{titulo, tip}],          // colunas extras da tabela (valores em pernas[i].cols)
 *   rotuloRef: 'Pelo atual',                // sugestão calculada com os preços "ref" das pernas
 *   resumoColunas: [{titulo, html:function(c, ctx)}],   // c = boca (coeficiente do Pnt) ou null
 *   notaResumo: 'texto',
 *   quadro: {pago, recebido, rolagens}      // opcional: quadro resumo do que foi pago/recebido para entrar (compras/vendas da
 *                                           // montagem) e para sair (na boca agora e no preço que vai ser enviado)
 *   pagar: true                              // opcional: painel "quanto quero pagar ou receber" → calcula a boca (montagem)
 *   payoff: {S:[...], P:[...], spot, be:[...]}   // opcional: payoff da operação no vencimento (mostra um gráfico simplificado)
 *   alvo: {base, maximo}                    // opcional: permite definir a boca pelo ganho desejado (R$ ou % do ganho máximo);
 *                                           // resultado total na boca c = base + cash(c); maximo = ganho máximo em R$ (ou null)
 *   selecionar: function(pernasSel, todas)  // opcional: mostra uma caixa por perna para executar só parte delas (ex.: reverter
 *                                           // parte da estrutura). Devolve as opções que mudam com a seleção (quadro, alvo,
 *                                           // infoHtml, payoff, resumoColunas…), que são aplicadas por cima das originais.
 * })
 * ctx = {qty1, cash(c), nf, brl, cd, sgn, pct}   cash(c) = fluxo de caixa total da ordem na boca c (+ recebe)
 */
(function (global) {
    'use strict';
    var TAB = String.fromCharCode(9);
    var S = { o: null, base: null, todas: [], sel: [], legs: [], books: null, meta: null, B: null, ativo: null };

    function $(id) { return document.getElementById(id); }
    function nf(v, d) { d = d == null ? 2 : d; return Number(v).toLocaleString('pt-BR', { minimumFractionDigits: d, maximumFractionDigits: d }); }
    function brl(v) { return (v < 0 ? '−' : '') + 'R$ ' + nf(Math.abs(v)); }
    function cd(v) { return brl(Math.abs(v)) + (v >= 0 ? ' (crédito)' : ' (débito)'); }          // v = fluxo de caixa (+ recebe)
    function sgn(v) { return (v > 0 ? '+' : v < 0 ? '−' : '') + 'R$ ' + nf(Math.abs(v)); }
    function pct(v) { return (v >= 0 ? '+' : '−') + nf(Math.abs(v)) + '%'; }
    function coefTxt(c) { return c.toFixed(2).replace('.', ','); }
    function esc(t) { return String(t == null ? '' : t).replace(/[&<>"]/g, function (m) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[m]; }); }
    function pos(v) { v = parseFloat(v); return v > 0 ? v : null; }

    function unidade(qs) {          // MDC das quantidades: a unidade em que o Pnt pondera as pernas
        var m = 0;
        for (var i = 0; i < qs.length; i++) {
            var a = Math.round(qs[i]);
            if (!(a > 0) || Math.abs(a - qs[i]) > 1e-9) return qs[0] || 1;
            var b = m; while (b) { var t = a % b; a = b; b = t; } m = a;
        }
        return m || 1;
    }
    function qty1() { return unidade(S.legs.map(function (l) { return l.qty; })); }
    function rotUnid() {            // '100 → proporção 2:3:3:2' (ou só '200' com quantidades iguais)
        var u = qty1(), p = S.legs.map(function (l) { return Math.round(l.qty / u); });
        return u + (p.some(function (x) { return x !== 1; }) ? ' → proporção ' + p.join(':') : '');
    }
    function cashDe(precos) { return S.legs.reduce(function (a, l, i) { return a + (l.acao === 'SELL' ? 1 : -1) * l.qty * precos[i]; }, 0); }
    function coefDe(precos) { return precos.some(function (p) { return p == null; }) ? null : -cashDe(precos) / qty1(); }   // Pnt: + paga · − recebe
    function bk(l) { return (S.books && S.books[l.ticker]) || {}; }
    function precosBoca() { return S.legs.map(function (l) { var b = bk(l); return l.acao === 'BUY' ? pos(b.ask) : pos(b.bid); }); }
    function precosMid() { return S.legs.map(function (l) { var b = bk(l); return (pos(b.bid) && pos(b.ask)) ? (b.bid + b.ask) / 2 : null; }); }
    function precosRef() { return S.legs.map(function (l) { return l.ref > 0 ? l.ref : null; }); }
    function maiorAbaixo(B) { return (Math.ceil(B * 100 - 1e-9) - 1) / 100; }          // maior múltiplo de R$ 0,01 estritamente menor que B
    // número digitado em pt-BR: "1.234,56" · "87,5" · "87.5" · "-30"
    function numBR(t) {
        t = String(t == null ? '' : t).trim().replace(/[R$\s%]/g, '').replace('−', '-');
        if (!t) return null;
        if (t.indexOf(',') >= 0) t = t.replace(/\./g, '').replace(',', '.');
        var v = parseFloat(t); return isNaN(v) ? null : v;
    }
    function piso2(c) { return Math.floor(c * 100 + 1e-7) / 100; }          // boca no tick de R$ 0,01 que ainda garante o ganho pedido
    function totalNaBoca(c) { return S.o.alvo.base - c * qty1(); }
    function bocaDoTotal(T) { return piso2((S.o.alvo.base - T) / qty1()); }
    function coefDigitado() { var el = $('pb-coef'); var v = parseFloat(String(el ? el.value : '').replace(',', '.')); return isNaN(v) ? null : v; }
    function ctx() { return { qty1: qty1(), cash: function (c) { return -c * qty1(); }, nf: nf, brl: brl, cd: cd, sgn: sgn, pct: pct }; }
    function linhaPnt(c) {
        return S.legs.map(function (l) { return l.ticker; }).concat(S.legs.map(function (l) { return l.acao === 'BUY' ? 'C' : 'V'; }))
            .concat(S.legs.map(function (l) { return l.qty; })).concat([coefTxt(c)]).join(TAB);
    }

    // Payoff simplificado (SVG): curva do resultado no vencimento, lucro (verde) e prejuízo (vermelho), spot e breakevens.
    function svgPayoff(p) {
        var W = 440, H = 180, L = 52, Rr = 14, T = 16, Bt = 30, n = p.S.length, passo = Math.max(1, Math.floor(n / 160)), S = [], P = [];
        var iMx = p.P.indexOf(Math.max.apply(null, p.P)), iMn = p.P.indexOf(Math.min.apply(null, p.P));   // o pico e o fundo sempre entram
        for (var i = 0; i < n; i++) if (i % passo === 0 || i === iMx || i === iMn) { S.push(p.S[i]); P.push(p.P[i]); }
        if (S[S.length - 1] !== p.S[n - 1]) { S.push(p.S[n - 1]); P.push(p.P[n - 1]); }
        var xs = S[0], xe = S[S.length - 1], ymin = Math.min(0, Math.min.apply(null, P)), ymax = Math.max(0, Math.max.apply(null, P));
        if (ymax - ymin < 1e-9) { ymax += 1; ymin -= 1; }
        var folga = (ymax - ymin) * 0.08; ymax += folga; ymin -= folga;
        var X = function (s) { return L + (s - xs) / (xe - xs) * (W - L - Rr); }, Y = function (v) { return T + (ymax - v) / (ymax - ymin) * (H - T - Bt); };
        var pts = S.map(function (s, k) { return X(s).toFixed(1) + ',' + Y(P[k]).toFixed(1); }), y0 = Y(0).toFixed(1);
        var area = 'M' + X(xs).toFixed(1) + ',' + y0 + ' L' + pts.join(' L') + ' L' + X(xe).toFixed(1) + ',' + y0 + ' Z';
        var compacto = function (v) { var a = Math.abs(v); return (v < 0 ? '−' : v > 0 ? '+' : '') + (a >= 1e4 ? nf(a / 1000, 1) + 'k' : nf(a, 0)); };
        var g = '<svg viewBox="0 0 ' + W + ' ' + H + '" style="width:100%;max-width:' + W + 'px;height:auto;display:block;" xmlns="http://www.w3.org/2000/svg">' +
            '<defs><clipPath id="pbc-up"><rect x="0" y="0" width="' + W + '" height="' + y0 + '"/></clipPath><clipPath id="pbc-dn"><rect x="0" y="' + y0 + '" width="' + W + '" height="' + H + '"/></clipPath></defs>' +
            '<path d="' + area + '" fill="rgba(16,185,129,.30)" clip-path="url(#pbc-up)"/><path d="' + area + '" fill="rgba(239,68,68,.30)" clip-path="url(#pbc-dn)"/>' +
            '<line x1="' + L + '" y1="' + y0 + '" x2="' + (W - Rr) + '" y2="' + y0 + '" stroke="#64748b" stroke-width="1"/>' +
            '<polyline points="' + pts.join(' ') + '" fill="none" stroke="#facc15" stroke-width="2" stroke-linejoin="round"/>';
        if (p.spot > xs && p.spot < xe) {
            g += '<line x1="' + X(p.spot).toFixed(1) + '" y1="' + T + '" x2="' + X(p.spot).toFixed(1) + '" y2="' + (H - Bt) + '" stroke="#60a5fa" stroke-width="1.2" stroke-dasharray="4 3"/>' +
                 '<text x="' + X(p.spot).toFixed(1) + '" y="' + (H - Bt + 12) + '" fill="#60a5fa" font-size="10" text-anchor="middle">ativo ' + nf(p.spot) + '</text>';
        }
        (p.be || []).forEach(function (b) {
            if (b > xs && b < xe) g += '<circle cx="' + X(b).toFixed(1) + '" cy="' + y0 + '" r="3.2" fill="#f1f5f9"/><text x="' + X(b).toFixed(1) + '" y="' + (H - 5) + '" fill="#cbd5e1" font-size="10" text-anchor="middle">BE ' + nf(b) + '</text>';
        });
        [ymax - folga, ymin + folga].forEach(function (v) {            // lucro e perda máximos do trecho
            if (Math.abs(v) > 1e-9) g += '<text x="' + (L - 5) + '" y="' + (Y(v) + 3.5).toFixed(1) + '" fill="' + (v > 0 ? '#34d399' : '#f87171') + '" font-size="10" text-anchor="end">' + compacto(v) + '</text>';
        });
        g += '<text x="' + (L - 5) + '" y="' + (Number(y0) + 3.5) + '" fill="#94a3b8" font-size="10" text-anchor="end">0</text>' +
             '<text x="' + L + '" y="' + (H - 5) + '" fill="#64748b" font-size="9.5" text-anchor="start">' + nf(xs) + '</text>' +
             '<text x="' + (W - Rr) + '" y="' + (H - 5) + '" fill="#64748b" font-size="9.5" text-anchor="end">' + nf(xe) + '</text></svg>';
        return g;
    }

    // Quadro resumo: o que foi pago/recebido para entrar e o que se paga/recebe para sair (as linhas dinâmicas são preenchidas em atualiza()).
    function quadroHtml(q, B) {
        var pb = precosBoca(), temBook = !pb.some(function (p) { return p == null; }), pagoB = 0, recB = 0;
        S.legs.forEach(function (l, i) { if (temBook) { if (l.acao === 'BUY') pagoB += l.qty * pb[i]; else recB += l.qty * pb[i]; } });
        var td = 'style="text-align:right;padding:.3rem .5rem;"', th = 'style="text-align:right;padding:.25rem .5rem;font-size:.74rem;font-weight:600;color:var(--text-secondary);"';
        var vazio = '<span style="color:var(--text-secondary);">—</span>';
        var mont = q.modo === 'montagem';       // montagem: preços da tela × boca agora × preço enviado (sem "saída")
        var h = '<div style="flex:1 1 440px;min-width:0;overflow-x:auto;"><div style="margin-bottom:.35rem;font-weight:700;">' +
            (q.titulo ? esc(q.titulo) : mont ? '📊 Quadro resumo — o que pago e o que recebo para montar' : '📊 Quadro resumo — entrada e saída') + '</div>' +
            '<table style="width:100%;min-width:0;border-collapse:collapse;font-size:.82rem;white-space:normal;"><thead><tr><th style="text-align:left;padding:.25rem .5rem;"></th><th ' + th + '>Paguei</th><th ' + th + '>Recebi</th><th ' + th + '>Saldo</th></tr></thead><tbody>' +
            '<tr style="border-top:1px solid var(--border-color);"><td style="padding:.3rem .5rem;">' + (mont ? '<strong>' + esc(q.rotulo || 'Preços informados') + '</strong> <span style="color:var(--text-secondary);font-size:.72rem;">(' + esc(q.rotuloNota || 'tela') + ')</span>' : '<strong>Entrada</strong> <span style="color:var(--text-secondary);font-size:.72rem;">(montagem)</span>') + '</td>' +
            '<td ' + td + '>' + brl(q.pago) + '</td><td ' + td + '>' + brl(q.recebido) + '</td><td ' + td + '><strong>' + cd(q.recebido - q.pago) + '</strong></td></tr>' +
            '<tr style="border-top:1px solid var(--border-color);"><td style="padding:.3rem .5rem;">' + (mont ? 'Na boca agora' : 'Saída na boca agora') + ' <span style="color:var(--text-secondary);font-size:.72rem;">(imediata)</span></td>' +
            '<td ' + td + '>' + (temBook ? brl(pagoB) : vazio) + '</td><td ' + td + '>' + (temBook ? brl(recB) : vazio) + '</td><td ' + td + '>' + (B != null ? cd(-B * qty1()) : vazio) + '</td></tr>' +
            '<tr style="border-top:1px solid var(--border-color);background:rgba(96,165,250,.07);"><td style="padding:.3rem .5rem;"><strong>' + (mont ? 'No preço que vou enviar' : 'Saída no preço que vou enviar') + '</strong></td>' +
            '<td ' + td + ' title="A boca enviada define só o saldo líquido da saída">' + vazio + '</td><td ' + td + ' title="A boca enviada define só o saldo líquido da saída">' + vazio + '</td><td ' + td + ' id="pb-q-saida">—</td></tr>';
        if (q.rolagens) h += '<tr style="border-top:1px solid var(--border-color);"><td style="padding:.3rem .5rem;">Rolagens anteriores</td><td ' + td + '>' + vazio + '</td><td ' + td + '>' + vazio + '</td><td ' + td + '>' + cd(q.rolagens) + '</td></tr>';
        h += '<tr style="border-top:2px solid var(--border-color);"><td style="padding:.35rem .5rem;">' + (mont
            ? '<strong>Diferença p/ os preços informados</strong> <span style="color:var(--text-secondary);font-size:.72rem;">(+ = paga menos / recebe mais)</span>'
            : '<strong>Resultado total</strong> <span style="color:var(--text-secondary);font-size:.72rem;">(entrada + saída' + (q.rolagens ? ' + rolagens' : '') + ')</span>') + '</td>' +
            '<td colspan="3" ' + td + ' id="pb-q-total">—</td></tr></tbody></table></div>';
        return h;
    }
    function atualizaQuadro(c) {
        var q = S.o.quadro, s = $('pb-q-saida'), t = $('pb-q-total'); if (!q || !s) return;
        if (c == null) { s.textContent = '—'; t.textContent = '—'; return; }
        var saida = -c * qty1(), saldoEnt = q.recebido - q.pago;
        s.innerHTML = '<strong>' + cd(saida) + '</strong>';
        if (q.modo === 'montagem') {
            var dif = saida - saldoEnt;
            t.innerHTML = '<span style="font-weight:700;color:' + (dif > 0.004 ? 'var(--success-color,#34d399)' : dif < -0.004 ? 'var(--danger-color,#f87171)' : 'inherit') + ';">' + sgn(dif) + '</span>';
            return;
        }
        var total = saldoEnt + (q.rolagens || 0) + saida, p = saldoEnt !== 0 ? total / Math.abs(saldoEnt) * 100 : null;
        t.innerHTML = '<span style="font-weight:700;color:' + (total >= 0 ? 'var(--success-color,#34d399)' : 'var(--danger-color,#f87171)') + ';">' + sgn(total) + '</span>' + (p != null ? ' (' + pct(p) + ' do saldo da entrada)' : '');
    }

    function montaModal() {
        if ($('pb-modal')) return;
        var d = document.createElement('div');
        d.id = 'pb-modal';
        d.style.cssText = 'display:none;position:fixed;inset:0;z-index:19200;background:rgba(0,0,0,.78);align-items:center;justify-content:center;padding:1rem;';
        d.innerHTML =
            '<div style="background:var(--card-bg,#1e293b);border-radius:10px;width:min(98vw,980px);max-height:94vh;display:flex;flex-direction:column;border:1px solid var(--border-color);">' +
            '<div style="display:flex;justify-content:space-between;align-items:center;padding:.8rem 1.1rem;border-bottom:1px solid var(--border-color);">' +
            '<h3 id="pb-titulo" style="margin:0;font-size:1.02rem;"></h3>' +
            '<button type="button" id="pb-x" style="background:none;border:none;font-size:1.4rem;color:var(--text-secondary);cursor:pointer;line-height:1;">&times;</button></div>' +
            '<div id="pb-body" style="flex:1;overflow-y:auto;padding:.9rem 1.1rem;font-size:.86rem;"></div>' +
            '<div style="display:flex;justify-content:flex-end;gap:.5rem;padding:.7rem 1.1rem;border-top:1px solid var(--border-color);flex-wrap:wrap;">' +
            '<button type="button" class="btn btn-secondary btn-sm" id="pb-fechar">Fechar</button>' +
            '<button type="button" class="btn btn-secondary btn-sm" id="pb-atualiza" title="Busca de novo o book (bid/ask) das pernas">🔄 Atualizar book</button>' +
            '<button type="button" class="btn btn-sm" id="pb-copiar" style="background:#ef4444;border:1px solid #ef4444;color:#fff;font-weight:700;">📋 Copiar para o Pnt</button>' +
            '</div></div>';
        document.body.appendChild(d);
        $('pb-x').addEventListener('click', fechar);
        $('pb-fechar').addEventListener('click', fechar);
        $('pb-atualiza').addEventListener('click', carrega);
        $('pb-copiar').addEventListener('click', copia);
        d.addEventListener('click', function (e) { if (e.target === d) fechar(); });
        document.addEventListener('keydown', function (e) { if (e.key === 'Escape') fechar(); });
    }
    function fechar() { var m = $('pb-modal'); if (m) m.style.display = 'none'; }

    function render() {
        var o = S.o, legs = S.legs;
        var B = coefDe(precosBoca()), M = coefDe(precosMid()), R = coefDe(precosRef());
        var sug = B != null ? maiorAbaixo(B) : null;
        if (M != null && B != null && M >= B) M = null;                  // ponto médio que já cruzaria: não sugere
        var x = ctx(), h = '';
        // 1) operação a executar
        var comSel = typeof S.base.selecionar === 'function' && S.todas.length > 1;
        h += '<div style="margin-bottom:.35rem;font-weight:700;">' + esc(o.tituloOperacao || '1) Operação a executar') +
             (comSel ? ' <span style="font-weight:400;color:var(--text-secondary);font-size:.78rem;">— ' + (legs.length < S.todas.length
                 ? '<span style="color:#fbbf24;font-weight:700;">parcial: ' + legs.length + ' de ' + S.todas.length + ' pernas</span>'
                 : 'todas as ' + S.todas.length + ' pernas') + ' · desmarque as que devem ficar abertas</span>' : '') + '</div>';
        h += '<div style="overflow-x:auto;"><table style="width:100%;border-collapse:collapse;font-size:.82rem;"><thead><tr style="color:var(--text-secondary);text-align:right;">' +
             (comSel ? '<th style="text-align:center;padding:.25rem .3rem;" title="Marque as pernas que entram na ordem">✔</th>' : '') +
             '<th style="text-align:left;padding:.25rem .4rem;">Ordem</th><th>Qtd</th><th style="text-align:left;">Ticker</th><th>Tipo</th><th>Strike</th><th>Venc.</th>';
        (o.colunasPerna || []).forEach(function (c) { h += '<th title="' + esc(c.tip || '') + '">' + esc(c.titulo) + '</th>'; });
        h += '<th>Bid</th><th>Ask</th><th title="Preço de execução imediata: compra no ask, venda no bid">Boca (imediata)</th></tr></thead><tbody>';
        (comSel ? S.todas : legs).forEach(function (l, k) {
            var b = bk(l), imed = l.acao === 'BUY' ? pos(b.ask) : pos(b.bid), on = !comSel || S.sel[k];
            var venc = l.exp ? String(l.exp).slice(8, 10) + '/' + String(l.exp).slice(5, 7) + '/' + String(l.exp).slice(0, 4) : '—';
            h += '<tr style="border-top:1px solid var(--border-color);text-align:right;' + (on ? '' : 'opacity:.45;') + '"' + (on ? '' : ' title="Fica aberta: não entra na ordem"') + '>' +
                 (comSel ? '<td style="text-align:center;padding:.3rem .3rem;"><input type="checkbox" data-pbsel="' + k + '"' + (on ? ' checked' : '') + ' style="width:1.05rem;height:1.05rem;cursor:pointer;"></td>' : '') +
                 '<td style="text-align:left;padding:.3rem .4rem;"><span style="display:inline-block;min-width:1.5rem;text-align:center;padding:.1rem .45rem;border-radius:4px;font-weight:700;background:' +
                 (l.acao === 'SELL' ? 'rgba(239,68,68,.18);color:#f87171' : 'rgba(16,185,129,.18);color:#34d399') + ';">' + (l.acao === 'SELL' ? 'V' : 'C') + '</span>' +
                 (l.origem ? ' <span style="color:var(--text-secondary);font-size:.72rem;">(era ' + (l.origem === 'SELL' ? 'V' : 'C') + ')</span>' : '') + '</td>' +
                 '<td>' + l.qty + '</td><td style="text-align:left;"><span class="ticker-badge">' + esc(l.ticker) + '</span></td><td>' + esc(l.tipo || '') + '</td><td>' + (l.strike ? nf(l.strike) : '—') + '</td><td>' + venc + '</td>';
            (l.cols || []).forEach(function (v) { h += '<td>' + (v != null && v > 0 ? nf(v) : '—') + '</td>'; });
            h += '<td>' + (pos(b.bid) ? nf(b.bid) : '—') + '</td><td>' + (pos(b.ask) ? nf(b.ask) : '—') + '</td>' +
                 '<td style="font-weight:700;">' + (imed ? nf(imed) : '<span style="color:#fbbf24;">sem book</span>') + '</td></tr>';
        });
        h += '</tbody></table></div>';
        var fontes = {};
        legs.forEach(function (l) {
            var b = bk(l); if (!b.fonte) return;
            fontes[b.fonte + (b.atualizado ? ' ' + b.atualizado + (b.idade_min != null ? ' (há ' + (b.idade_min < 60 ? b.idade_min + ' min' : Math.floor(b.idade_min / 60) + ' h') + ')' : '') : ' ao vivo')] = 1;
        });
        var ft = Object.keys(fontes).join(' · ');
        h += '<div style="font-size:.74rem;color:var(--text-secondary);margin:.3rem 0 .8rem;">Book: ' + (ft ? esc(ft) : '<span style="color:#fbbf24;">indisponível</span>') +
             (S.meta && S.meta.market_open === false ? ' · <span style="color:#fbbf24;">pregão fechado — bid/ask podem estar vazios ou antigos</span>' : '') +
             (legs.some(function (l) { return pos(bk(l).ask) == null || pos(bk(l).bid) == null; }) ? ' · <span style="color:#fbbf24;">há perna sem bid/ask: a boca completa não pode ser calculada</span>' : '') + '</div>';

        // quadro resumo (entrada e saída) + payoff simplificado, lado a lado
        if (o.quadro || (o.payoff && o.payoff.S && o.payoff.S.length > 3)) {
            h += '<div style="display:flex;gap:1.2rem;flex-wrap:wrap;align-items:flex-start;margin:.2rem 0 1rem;">';
            if (o.quadro) h += quadroHtml(o.quadro, B);
            if (o.payoff && o.payoff.S && o.payoff.S.length > 3) h += '<div style="flex:1 1 300px;min-width:260px;max-width:440px;"><div style="margin-bottom:.2rem;font-weight:700;">' + esc(o.tituloPayoff || '📈 Payoff no vencimento') + ' <span style="font-weight:400;color:var(--text-secondary);font-size:.74rem;">(simplificado)</span></div>' + svgPayoff(o.payoff) + '</div>';
            h += '</div>';
        }

        // 2) informações da operação (montagem / simulação)
        if (o.infoHtml) {
            h += '<div style="margin-bottom:.35rem;font-weight:700;">' + esc(o.tituloInfo || '2) Operação') + '</div>';
            h += '<div style="margin-bottom:.8rem;">' + (typeof o.infoHtml === 'function' ? o.infoHtml(x) : o.infoHtml) + '</div>';
        }

        // 3) boca e preço a enviar
        h += '<div style="margin-bottom:.35rem;font-weight:700;">3) Boca para enviar ao Pnt <span style="font-weight:400;color:var(--text-secondary);">(+ paga · − recebe, por unidade: ' + rotUnid() + ')</span></div>';
        h += '<div style="display:flex;gap:.9rem;flex-wrap:wrap;align-items:flex-end;margin-bottom:.5rem;">';
        h += '<div><div style="font-size:.74rem;color:var(--text-secondary);">Boca atual (execução imediata)</div><div style="font-size:1.05rem;font-weight:700;">' +
             (B != null ? coefTxt(B) + ' <span style="font-size:.74rem;font-weight:400;">' + (B > 0 ? '(pagaria ' + brl(B * qty1()) + ' agora)' : B < 0 ? '(receberia ' + brl(-B * qty1()) + ' agora)' : '') + '</span>' : '—') + '</div></div>';
        h += '<div><div style="font-size:.74rem;color:var(--text-secondary);">Boca a enviar</div><input id="pb-coef" type="text" inputmode="decimal" style="width:110px;text-align:right;font-size:1rem;font-weight:700;' +
             'background:var(--input-bg,#0f172a);color:var(--text-primary);border:1px solid var(--border-color);border-radius:6px;padding:.3rem .5rem;" value="' + (sug != null ? coefTxt(sug) : (R != null ? coefTxt(R) : '')) + '"></div>';
        h += '<div style="display:flex;gap:.35rem;flex-wrap:wrap;">';
        if (sug != null) h += '<button type="button" class="btn btn-secondary btn-sm" data-sug="' + coefTxt(sug) + '" title="Maior valor que ainda NÃO cruza o book (1 tick melhor que a boca)">Passivo: ' + coefTxt(sug) + '</button>';
        if (M != null) h += '<button type="button" class="btn btn-secondary btn-sm" data-sug="' + coefTxt(Math.round(M * 100) / 100) + '" title="Ponto médio entre bid e ask de cada perna">Médio: ' + coefTxt(Math.round(M * 100) / 100) + '</button>';
        if (R != null) h += '<button type="button" class="btn btn-secondary btn-sm" data-sug="' + coefTxt(R) + '" title="Calculado com os preços da tela (pode cruzar o book)">' + esc(o.rotuloRef || 'Pelo preço da tela') + ': ' + coefTxt(R) + '</button>';
        h += '</div></div>';
        if (o.alvo) {
            var mx = o.alvo.maximo > 0 ? o.alvo.maximo : null, est = 'width:150px;text-align:right;font-size:1.25rem;font-weight:800;background:var(--input-bg,#0f172a);color:var(--text-primary);border:2px solid var(--accent-color,#34d399);border-radius:8px;padding:.4rem .6rem;box-shadow:0 0 0 3px var(--accent-soft,rgba(52,211,153,.12));';
            h += '<div style="margin:.5rem 0 .6rem;padding:.7rem .9rem;border:1px solid var(--accent-color,#34d399);border-radius:10px;background:var(--accent-soft,rgba(52,211,153,.10));">' +
                 '<div style="font-weight:800;margin-bottom:.45rem;color:var(--accent-color,#34d399);">🎯 Defina o ganho que você quer <span style="font-weight:400;color:var(--text-secondary);font-size:.78rem;">— a boca a enviar é calculada sozinha</span></div>' +
                 '<div style="display:flex;gap:1.1rem;flex-wrap:wrap;align-items:flex-end;">' +
                 '<div><div style="font-size:.78rem;font-weight:700;margin-bottom:.15rem;" title="Resultado total da operação (saldo da montagem + encerramento), como na tabela 4">Ganho desejado (R$)</div>' +
                 '<input id="pb-ganho" type="text" inputmode="decimal" placeholder="ex.: 200" style="' + est + '"></div>' +
                 (mx ? '<div style="align-self:center;font-weight:700;color:var(--text-secondary);padding-top:1.1rem;">ou</div><div><div style="font-size:.78rem;font-weight:700;margin-bottom:.15rem;">% do ganho máximo (' + brl(mx) + ')</div>' +
                       '<input id="pb-pct" type="text" inputmode="decimal" placeholder="ex.: 50" style="' + est + '"></div>' : '') +
                 '</div><div id="pb-alvo-info" style="font-size:.84rem;margin-top:.5rem;color:var(--text-secondary);"></div></div>';
        }
        if (o.pagar) {
            var estP = 'width:170px;text-align:right;font-size:1.25rem;font-weight:800;background:var(--input-bg,#0f172a);color:var(--text-primary);border:2px solid var(--accent-color,#34d399);border-radius:8px;padding:.4rem .6rem;box-shadow:0 0 0 3px var(--accent-soft,rgba(52,211,153,.12));';
            h += '<div style="margin:.5rem 0 .6rem;padding:.7rem .9rem;border:1px solid var(--accent-color,#34d399);border-radius:10px;background:var(--accent-soft,rgba(52,211,153,.10));">' +
                 '<div style="font-weight:800;margin-bottom:.45rem;color:var(--accent-color,#34d399);">💰 Defina quanto quer pagar ou receber <span style="font-weight:400;color:var(--text-secondary);font-size:.78rem;">— a boca a enviar é calculada sozinha</span></div>' +
                 '<div style="display:flex;gap:1.1rem;flex-wrap:wrap;align-items:flex-end;">' +
                 '<div><div style="font-size:.78rem;font-weight:700;margin-bottom:.15rem;">Quero</div>' +
                 '<select id="pb-modo" style="font-size:1.05rem;font-weight:700;background:var(--input-bg,#0f172a);color:var(--text-primary);border:2px solid var(--accent-color,#34d399);border-radius:8px;padding:.5rem .6rem;">' +
                 '<option value="pagar">Pagar (débito)</option><option value="receber">Receber (crédito)</option></select></div>' +
                 '<div><div style="font-size:.78rem;font-weight:700;margin-bottom:.15rem;" title="Valor líquido da ordem inteira (todas as pernas juntas)">' + esc(o.rotuloValor || 'Valor total da montagem (R$)') + '</div>' +
                 '<input id="pb-valor" type="text" inputmode="decimal" placeholder="ex.: 16" style="' + estP + '"></div>' +
                 '</div><div id="pb-pagar-info" style="font-size:.84rem;margin-top:.5rem;color:var(--text-secondary);"></div></div>';
        }
        h += '<div id="pb-valida" style="margin-bottom:.8rem;"></div>';

        // 4) resumo financeiro
        var cols = o.resumoColunas || [];
        h += '<div style="margin-bottom:.35rem;font-weight:700;">4) Resumo financeiro</div>';
        h += '<div style="overflow-x:auto;"><table id="pb-resumo" style="width:100%;border-collapse:collapse;font-size:.84rem;"><thead><tr style="color:var(--text-secondary);"><th style="text-align:left;padding:.25rem .4rem;"></th>';
        cols.forEach(function (c) { h += '<th style="text-align:right;padding:.25rem .4rem;white-space:normal;line-height:1.15;font-size:.74rem;">' + esc(c.titulo) + '</th>'; });
        h += '</tr></thead><tbody><tr id="pb-boca-row" style="border-top:1px solid var(--border-color);"><td style="padding:.3rem .4rem;">Na boca agora <span style="color:var(--text-secondary);font-size:.72rem;">(execução imediata)</span></td>';
        cols.forEach(function (c) { h += '<td style="text-align:right;padding:.3rem .4rem;">' + (B == null ? '<span style="color:var(--text-secondary);">—</span>' : c.html(B, x)) + '</td>'; });
        h += '</tr><tr id="pb-env" style="border-top:1px solid var(--border-color);"><td style="padding:.3rem .4rem;"><strong>No preço que vou enviar</strong></td>';
        cols.forEach(function (c, i) { h += '<td style="text-align:right;padding:.3rem .4rem;" data-pbc="' + i + '"></td>'; });
        h += '</tr></tbody></table></div>';
        if (o.notaResumo) h += '<div style="font-size:.72rem;color:var(--text-secondary);margin-top:.35rem;">' + esc(o.notaResumo) + ' O fluxo da ordem é a boca × a unidade (' + qty1() + ', o MDC das quantidades).</div>';

        // 5) linha do Pnt
        h += '<div style="margin:.8rem 0 .35rem;font-weight:700;">5) Linha para o Pnt</div><pre id="pb-linha" style="margin:0;background:var(--bg-color,#0f172a);border:1px solid var(--border-color);border-radius:6px;padding:.55rem .7rem;overflow-x:auto;font-size:.82rem;"></pre>';
        $('pb-body').innerHTML = h;
        $('pb-body').querySelectorAll('[data-pbsel]').forEach(function (cb) {
            cb.addEventListener('change', function () {
                var k = +cb.dataset.pbsel;
                if (!cb.checked && S.sel.filter(Boolean).length <= 1) { cb.checked = true; alert('Deixe ao menos uma perna marcada.'); return; }
                S.sel[k] = cb.checked; aplicaSelecao(); S.ativo = null; render();
            });
        });
        $('pb-body').querySelectorAll('[data-sug]').forEach(function (b) { b.addEventListener('click', function () { $('pb-coef').value = b.dataset.sug; atualiza(); }); });
        $('pb-coef').addEventListener('input', function () { S.ativo = null; atualiza(); });
        if (o.alvo) {
            // digitar o ganho (R$ ou %) calcula a boca; digitar a boca (ou clicar nas sugestões) mostra o ganho correspondente
            var porGanho = function (origem) {
                S.ativo = origem;
                var v = numBR($(origem === 'ganho' ? 'pb-ganho' : 'pb-pct').value), T = null;
                if (v != null) T = origem === 'ganho' ? v : (o.alvo.maximo > 0 ? v / 100 * o.alvo.maximo : null);
                if (T != null) $('pb-coef').value = coefTxt(bocaDoTotal(T));
                atualiza();
            };
            $('pb-ganho').addEventListener('input', function () { porGanho('ganho'); });
            if ($('pb-pct')) $('pb-pct').addEventListener('input', function () { porGanho('pct'); });
            $('pb-ganho').addEventListener('blur', function () { S.ativo = null; atualiza(); });
            if ($('pb-pct')) $('pb-pct').addEventListener('blur', function () { S.ativo = null; atualiza(); });
        }
        if (o.pagar) {
            // digitar o valor a pagar/receber calcula a boca; digitar a boca (ou clicar nas sugestões) mostra o valor correspondente
            var porValor = function () {
                S.ativo = 'valor';
                var v = numBR($('pb-valor').value);
                if (v != null) $('pb-coef').value = coefTxt(piso2((($('pb-modo').value === 'pagar' ? 1 : -1) * Math.abs(v)) / qty1()));
                atualiza();
            };
            $('pb-valor').addEventListener('input', porValor);
            $('pb-modo').addEventListener('change', porValor);
            $('pb-valor').addEventListener('blur', function () { S.ativo = null; atualiza(); });
        }
        $('pb-body').querySelectorAll('[data-sug]').forEach(function (b) { b.addEventListener('click', function () { S.ativo = null; }); });
        S.B = B;
        atualiza();
    }

    function atualiza() {
        var c = coefDigitado(), v = $('pb-valida'), x = ctx(), cols = S.o.resumoColunas || [];
        cols.forEach(function (col, i) { var td = document.querySelector('#pb-env [data-pbc="' + i + '"]'); if (td) td.innerHTML = c == null ? '—' : col.html(c, x); });
        if (c == null) { v.innerHTML = '<span style="color:#fbbf24;">Informe a boca a enviar.</span>'; $('pb-linha').textContent = ''; sincAlvo(null); atualizaQuadro(null); return; }
        var B = S.B;
        if (B == null) v.innerHTML = '<span style="color:#fbbf24;">⚠ Sem bid/ask completo: não consigo conferir se esse valor cruza o book. Confira no Pnt.</span>';
        else if (c >= B - 1e-9) v.innerHTML = '<span style="color:#f87171;font-weight:700;">⛔ Cruza o book: executaria na hora (compra/venda imediata) e o Pnt não aceita. Use no máximo ' + coefTxt(maiorAbaixo(B)) + '.</span>';
        else v.innerHTML = '<span style="color:#34d399;font-weight:700;">✓ Não cruza o book: a ordem fica no livro. ' + coefTxt(B - c) + ' abaixo da boca atual (' + coefTxt(B) + ').</span>';
        $('pb-linha').textContent = linhaPnt(c).split(TAB).join('    ');
        sincAlvo(c);
        sincPagar(c);
        atualizaQuadro(c);
    }

    // Painel "quanto quero pagar ou receber": mostra, para a boca escolhida, quanto se paga/recebe no total e a diferença p/ os preços da tela.
    function sincPagar(c) {
        if (!S.o.pagar || !$('pb-valor')) return;
        var info = $('pb-pagar-info'), q = S.o.quadro, ref = q ? q.recebido - q.pago : null;
        if (c == null) { if (S.ativo !== 'valor') $('pb-valor').value = ''; info.innerHTML = ''; return; }
        var cash = -c * qty1();
        if (S.ativo !== 'valor') { $('pb-valor').value = nf(Math.abs(cash)); $('pb-modo').value = cash < 0 ? 'pagar' : 'receber'; }
        var dif = ref != null ? cash - ref : null;
        info.innerHTML = 'Na boca <strong style="color:var(--text-primary);">' + coefTxt(c) + '</strong>: você <strong style="color:var(--text-primary);">' + (cash < 0 ? 'paga ' : cash > 0 ? 'recebe ' : 'não paga nem recebe ') +
            (cash !== 0 ? brl(Math.abs(cash)) : '') + '</strong> no total (' + qty1() + ' × ' + coefTxt(Math.abs(c)) + ')' +
            (dif != null && Math.abs(dif) > 0.004 ? ' · <strong style="color:' + (dif > 0 ? 'var(--success-color,#34d399)' : 'var(--danger-color,#f87171)') + ';">' + brl(Math.abs(dif)) + (dif > 0 ? ' a favor' : ' contra') + '</strong> em relação aos preços informados — ' + cd(ref) : '') +
            ' <span style="font-size:.72rem;">· a boca é arredondada em R$ 0,01 sem pagar mais (ou receber menos) que o pedido</span>';
    }

    // Mostra, para a boca escolhida, o ganho em R$ e em % do ganho máximo (sem sobrescrever o campo que está sendo digitado).
    function sincAlvo(c) {
        var al = S.o.alvo; if (!al || !$('pb-ganho')) return;
        var info = $('pb-alvo-info'), mx = al.maximo > 0 ? al.maximo : null;
        if (c == null) { if (S.ativo !== 'ganho') $('pb-ganho').value = ''; if ($('pb-pct') && S.ativo !== 'pct') $('pb-pct').value = ''; info.innerHTML = ''; return; }
        var T = totalNaBoca(c), p = mx ? T / mx * 100 : null;
        if (S.ativo !== 'ganho') $('pb-ganho').value = nf(T);
        if ($('pb-pct') && S.ativo !== 'pct') $('pb-pct').value = nf(p, 1);
        info.innerHTML = 'Na boca <strong style="color:var(--text-primary);">' + coefTxt(c) + '</strong>: ganho <strong style="color:' +
            (T >= 0 ? 'var(--success-color,#34d399)' : 'var(--danger-color,#f87171)') + ';">' + sgn(T) + '</strong>' +
            (mx ? ' = <strong style="color:var(--text-primary);">' + nf(p, 1) + '%</strong> do ganho máximo (' + brl(mx) + ')' : '') +
            ' <span style="font-size:.72rem;">· a boca é arredondada em R$ 0,01 sem ficar abaixo do ganho pedido</span>';
    }

    function carrega() {
        var tk = S.todas.map(function (l) { return l.ticker; });
        $('pb-body').innerHTML = '<div style="padding:1rem;color:var(--text-secondary);">⏳ buscando o book das pernas…</div>';
        fetch('/api/payoff-reverter/books', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ tickers: tk }), credentials: 'same-origin' })
            .then(function (r) { return r.json(); })
            .then(function (j) { S.books = j.books || {}; S.meta = j; render(); })
            .catch(function () { S.books = {}; S.meta = {}; render(); });
    }

    function copia() {
        var c = coefDigitado(); if (c == null) { alert('Informe a boca a enviar.'); return; }
        if (S.B != null && c >= S.B - 1e-9 && !confirm('Esse valor cruza o book (execução imediata) e o Pnt não aceita.\n\nCopiar mesmo assim?')) return;
        var linha = linhaPnt(c), btn = $('pb-copiar'), orig = btn.textContent;
        function ok() { btn.textContent = '✓ Copiado!'; setTimeout(function () { btn.textContent = orig; }, 1500); }
        function fail() { prompt('Copie a ordem (Pnt):', linha); }
        if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(linha).then(ok, fail); else fail();
    }

    // Pernas marcadas → S.legs; as opções que dependem da seleção (quadro, alvo, payoff…) vêm de o.selecionar e cobrem as originais.
    function aplicaSelecao() {
        var b = S.base, o = {}, k;
        S.legs = S.todas.filter(function (l, i) { return S.sel[i]; });
        for (k in b) if (Object.prototype.hasOwnProperty.call(b, k)) o[k] = b[k];
        if (typeof b.selecionar === 'function') {
            var extra = b.selecionar(S.legs.slice(), S.todas.slice()) || {};
            for (k in extra) if (Object.prototype.hasOwnProperty.call(extra, k)) o[k] = extra[k];
        }
        S.o = o;
    }

    function abrir(o) {
        S.base = o; S.todas = (o.pernas || []).filter(function (l) { return l.ticker && l.qty > 0; });
        S.sel = S.todas.map(function () { return true; }); S.books = null; S.meta = null; S.B = null; S.ativo = null;
        if (!S.todas.length) { alert('Preencha ao menos uma perna de opção com ticker e quantidade.'); return; }
        aplicaSelecao();
        montaModal();
        if (document.fullscreenElement && document.exitFullscreen) document.exitFullscreen();
        $('pb-titulo').textContent = o.titulo || 'Enviar para o Pnt';
        $('pb-modal').style.display = 'flex';
        carrega();
    }

    // Lê um valor em R$ do texto de um elemento (ex.: "R$ 3.177,51", "−R$ 10,00", "∞"). null se não houver número.
    function lerBRL(id, absoluto) {
        var el = $(id); if (!el) return null;
        var t = el.textContent || '';
        if (t.indexOf('∞') >= 0 || !/\d/.test(t)) return null;
        var v = parseFloat(t.replace(/[^0-9,]/g, '').replace(',', '.'));
        if (isNaN(v)) return null;
        return (!absoluto && /[−-]/.test(t)) ? -v : v;
    }

    // Montagem de uma estrutura (Exportar Pnt): as pernas como estão na tela, com o preço informado em cada uma.
    //   o = {titulo, pernas:[{ticker, side:'BUY'|'SELL', qty, preco, tipo, strike, exp}], lucroMax, perdaMax (abs), txtLucro, txtPerda}
    // lucroMax/perdaMax (R$, opcionais) permitem mostrar como ficam o lucro e a perda máximos na boca escolhida.
    function montagem(o) {
        var pernas = (o.pernas || []).filter(function (l) { return l.ticker && l.qty > 0; }).map(function (l) {
            return { ticker: String(l.ticker).toUpperCase(), acao: l.side, qty: l.qty, tipo: l.tipo, strike: l.strike || 0, exp: l.exp || '', ref: l.preco, cols: [l.preco] };
        });
        if (!pernas.length) { alert('Preencha ao menos uma perna de opção com ticker e quantidade.'); return; }
        var netSim = pernas.reduce(function (a, l) { return a + (l.acao === 'SELL' ? 1 : -1) * l.qty * l.cols[0]; }, 0);   // fluxo pelos preços informados (+ = crédito)
        var temLP = o.lucroMax != null || o.perdaMax != null;
        var cols = [
            { titulo: 'Montagem (crédito/débito)', html: function (c, x) { return x.cd(x.cash(c)); } },
            { titulo: 'Diferença p/ os preços informados', html: function (c, x) {
                var d = x.cash(c) - netSim;
                return '<span style="color:' + (d > 0.004 ? 'var(--success-color,#34d399)' : d < -0.004 ? 'var(--danger-color,#f87171)' : 'inherit') + ';">' + x.sgn(d) + '</span>';
            } }
        ];
        if (o.lucroMax != null) cols.push({ titulo: 'Lucro máx. nessa boca', html: function (c, x) { return x.sgn(o.lucroMax + (x.cash(c) - netSim)); } });
        if (o.perdaMax != null) cols.push({ titulo: 'Perda máx. nessa boca', html: function (c, x) {
            var p = o.perdaMax - (x.cash(c) - netSim);
            return p > 0 ? '<span style="color:var(--danger-color,#f87171);">−R$ ' + x.nf(p) + '</span>' : '<span style="color:var(--success-color,#34d399);">sem perda (+R$ ' + x.nf(-p) + ')</span>';
        } });
        abrir({
            titulo: o.titulo || '📋 Exportar Pnt',
            tituloOperacao: '1) Operação a executar — montagem da estrutura',
            tituloInfo: '2) Montagem pelos preços informados',
            infoHtml: function (x) {
                return 'Saldo pelos preços informados: <strong>' + x.cd(netSim) + '</strong>' +
                    (o.txtLucro ? ' &nbsp;·&nbsp; Lucro máx.: <strong>' + esc(o.txtLucro) + '</strong>' : '') + (o.txtPerda ? ' &nbsp;·&nbsp; Perda máx.: <strong>' + esc(o.txtPerda) + '</strong>' : '');
            },
            pernas: pernas,
            pagar: true,
            quadro: {
                modo: 'montagem',
                pago: pernas.reduce(function (a, l) { return a + (l.acao === 'BUY' ? l.qty * l.cols[0] : 0); }, 0),
                recebido: pernas.reduce(function (a, l) { return a + (l.acao === 'SELL' ? l.qty * l.cols[0] : 0); }, 0)
            },
            colunasPerna: [{ titulo: 'Preço informado', tip: 'Prêmio digitado na tela' }],
            rotuloRef: 'Pelos preços da tela',
            resumoColunas: cols,
            notaResumo: temLP ? 'Receber mais (ou pagar menos) que o saldo informado aumenta o lucro máximo e reduz a perda máxima na mesma medida.' : 'Receber mais (ou pagar menos) que o saldo informado melhora o resultado final na mesma medida.'
        });
    }

    // Rolagem: cada par fecha a opção atual (recompra a vendida / vende a comprada) e abre a substituta no mesmo sentido
    // da posição original — tudo numa linha só do MultiLeg do Pnt.
    //   o = {titulo, pares:[{atual:{ticker, side:'BUY'|'SELL' (da POSIÇÃO), qty, tipo, strike, exp, preco (fechamento)},
    //                        nova:{ticker, qty (opcional: = atual.qty), tipo, strike, exp, preco (abertura)}}]}
    //   Opcionais: nomeRef ('da busca'), rotuloRef ('Pela busca'), alvoRef ('a busca') — de onde vêm os preços.
    function rolagem(o) {
        var pernas = [], rotulos = [];
        var nRef = o.nomeRef || 'da busca';
        (o.pares || []).forEach(function (p) {
            var a = p.atual || {}, n = p.nova || {}, q = a.qty > 0 ? a.qty : 0;
            if (!a.ticker || !n.ticker || !q) return;
            pernas.push({ ticker: String(a.ticker).toUpperCase(), origem: a.side, acao: a.side === 'SELL' ? 'BUY' : 'SELL', qty: q,
                          tipo: a.tipo, strike: a.strike || 0, exp: a.exp || '', ref: a.preco, cols: [a.preco] });
            pernas.push({ ticker: String(n.ticker).toUpperCase(), origem: null, acao: a.side === 'SELL' ? 'SELL' : 'BUY', qty: n.qty > 0 ? n.qty : q,
                          tipo: n.tipo || a.tipo, strike: n.strike || 0, exp: n.exp || '', ref: n.preco, cols: [n.preco] });
            rotulos.push(esc(a.ticker) + ' → ' + esc(n.ticker));
        });
        if (!pernas.length) { alert('Nenhuma rolagem para enviar.'); return; }
        var netSim = pernas.reduce(function (a, l) { return a + (l.acao === 'SELL' ? 1 : -1) * l.qty * (l.cols[0] || 0); }, 0);   // + = crédito
        abrir({
            titulo: o.titulo || '🔁 Rolagem — Pnt',
            tituloOperacao: '1) Rolagem a executar — ' + (rotulos.length > 1 ? rotulos.length + ' rolagens numa ordem só' : 'fecha a atual e abre a substituta'),
            tituloInfo: '2) Rolagem pelos preços ' + nRef,
            infoHtml: function (x) {
                return rotulos.join(' &nbsp;·&nbsp; ') + ' &nbsp;—&nbsp; saldo pelos preços ' + nRef + ': <strong>' + x.cd(netSim) + '</strong>' + (o.detalheHtml || '');
            },
            pernas: pernas,
            pagar: true,
            rotuloValor: 'Valor total da rolagem (R$)',
            quadro: {
                modo: 'montagem', titulo: '📊 Quadro resumo — o que pago e o que recebo na rolagem',
                rotulo: 'Preços ' + nRef, rotuloNota: 'fechamento e abertura',
                pago: pernas.reduce(function (a, l) { return a + (l.acao === 'BUY' ? l.qty * (l.cols[0] || 0) : 0); }, 0),
                recebido: pernas.reduce(function (a, l) { return a + (l.acao === 'SELL' ? l.qty * (l.cols[0] || 0) : 0); }, 0)
            },
            colunasPerna: [{ titulo: 'Preço ' + nRef, tip: 'Fechamento (opção atual) e abertura (substituta) — preços ' + nRef }],
            rotuloRef: o.rotuloRef || 'Pela busca',
            resumoColunas: [
                { titulo: 'Rolagem (crédito/débito)', html: function (c, x) { return x.cd(x.cash(c)); } },
                { titulo: 'Diferença p/ ' + (o.alvoRef || 'a busca'), html: function (c, x) {
                    var d = x.cash(c) - netSim;
                    return '<span style="color:' + (d > 0.004 ? 'var(--success-color,#34d399)' : d < -0.004 ? 'var(--danger-color,#f87171)' : 'inherit') + ';">' + x.sgn(d) + '</span>';
                } }
            ],
            notaResumo: 'Receber mais (ou pagar menos) que o saldo ' + nRef + ' melhora o resultado da rolagem na mesma medida.'
        });
    }

    global.PntBoca = { abrir: abrir, fechar: fechar, montagem: montagem, rolagem: rolagem, lerBRL: lerBRL, unidade: unidade };
})(window);
