/* Scanner de barreiras — posições em aberto do Mapa de Opções (titulares × lançadores por strike).
 * Mesma busca da tela Payoff (payoff_live.html): soma os vencimentos do prazo (por mês ou combinados), filtra por
 * IQ (titulares ÷ lançadores) e descoberto mínimo, ordena pelo descoberto. Cada barreira pode ser mostrada ou
 * ocultada no gráfico (caixa na linha; clicar na linha também alterna).
 *
 * Uso:
 *   var sc = BarreirasScan.criar(elemento, {
 *       ticker:   function () { return 'BOVA11'; },
 *       spot:     function () { return 163.4; },
 *       estado:   estadoAnterior,              // opcional: o que sc.estado() devolveu antes (ex.: ao trocar de aba)
 *       onChange: function (bars, lado) {}     // a lista ou a visibilidade mudou → redesenhar
 *   });
 *   sc.bars()   → [{strike, iq, desc, vis}]   (só as que passaram no filtro)
 *   sc.estado() → objeto para recriar a mesma lista depois
 */
(function () {
    'use strict';
    var PREF = 'barreiras-scan-pref';

    function fmt(v, d) {
        d = d == null ? 2 : d;
        return (v == null || !isFinite(v)) ? '—' : Number(v).toLocaleString('pt-BR', { minimumFractionDigits: d, maximumFractionDigits: d });
    }
    function dBR(iso) { var p = String(iso || '').slice(0, 10).split('-'); return p.length === 3 ? p[2] + '/' + p[1] + '/' + p[0] : iso; }

    function css() {
        if (document.getElementById('bs-css')) return;
        var st = document.createElement('style');
        st.id = 'bs-css';
        st.textContent =
            '.bs-wrap{--bs-line:var(--sf-line,var(--border-color,#334155));--bs-mut:var(--sf-mut,var(--text-secondary,#94a3b8));font-size:.8rem;}'
          + '.bs-row{display:flex;gap:.5rem;align-items:center;flex-wrap:wrap;margin-bottom:.4rem;}'
          + '.bs-wrap label{display:inline-flex;align-items:center;gap:.3rem;margin:0;font-size:.78rem;}'
          + '.bs-wrap input[type=number],.bs-wrap select{background:transparent;color:inherit;border:1px solid var(--bs-line);border-radius:3px;padding:.18rem .35rem;font-size:.78rem;}'
          + '.bs-wrap select option{color:#111;}'
          + '.bs-seg{display:inline-flex;}'
          + '.bs-seg button{background:transparent;border:1px solid var(--bs-line);color:inherit;padding:.2rem .65rem;font-size:.75rem;font-weight:700;cursor:pointer;}'
          + '.bs-seg button:first-child{border-radius:3px 0 0 3px;}.bs-seg button:last-child{border-radius:0 3px 3px 0;border-left:none;}'
          + '.bs-seg button.on{background:#2563eb;border-color:#2563eb;color:#fff;}'
          + '.bs-go{background:#2563eb;color:#fff;border:none;border-radius:3px;padding:.32rem .9rem;font-size:.74rem;font-weight:700;letter-spacing:.04em;cursor:pointer;}'
          + '.bs-go:disabled{opacity:.55;cursor:wait;}'
          + '.bs-info{color:var(--bs-mut);margin-bottom:.25rem;}'
          + '.bs-tab{border-collapse:collapse;width:auto!important;min-width:420px;margin:0!important;}'
          + '.bs-tab td{padding:.2rem .55rem!important;border-bottom:1px solid var(--bs-line);white-space:nowrap;text-align:left!important;width:auto!important;}'
          + '.bs-tab td.n{text-align:right!important;}'
          + '.bs-tab input[type=checkbox]{width:auto!important;height:auto!important;display:inline-block!important;}'
          + '.bs-tab tr.bs-h td{color:var(--bs-mut);cursor:pointer;user-select:none;}'
          + '.bs-tab tr[data-i]{cursor:pointer;}'
          + '.bs-tab tr[data-i]:hover td{background:rgba(148,163,184,.10);}'
          + '.bs-tab input{margin:0 .35rem 0 0;vertical-align:middle;cursor:pointer;}'
          + '.bs-ok{color:#34d399;}.bs-bad{color:#f87171;}.bs-aviso{color:#fbbf24;margin-bottom:.25rem;}';
        document.head.appendChild(st);
    }

    function prefs() {
        var p = { lado: 'call', iq: 0.8, desc: 0.5, agr: 'todos', meses: 4 };
        try { var s = JSON.parse(localStorage.getItem(PREF) || 'null'); if (s) for (var k in s) p[k] = s[k]; } catch (e) {}
        return p;
    }

    function criar(el, opt) {
        if (!el) return null;
        css();
        opt = opt || {};
        var st = opt.estado || null;               // {ticker, lado, html, bars, ...}
        var p = prefs();
        if (st) { p.lado = st.lado || p.lado; }

        el.innerHTML =
            '<div class="bs-wrap">'
          + '<div class="bs-row">'
          +   '<span class="bs-seg"><button type="button" data-v="call">CALL</button><button type="button" data-v="put">PUT</button></span>'
          +   '<label title="IQ mínimo da barreira (titulares ÷ lançadores nesse strike)">IQ ≥ <input class="bs-iq" type="number" step="0.1" style="width:62px;"></label>'
          +   '<label title="Posição descoberta mínima no strike, em milhões de opções">Desc. ≥ <input class="bs-desc" type="number" step="0.1" min="0" style="width:62px;"> M</label>'
          +   '<label title="Por mês: semanais + mensal de cada mês somados (uma barreira por mês). Combinado: todos os vencimentos do prazo somados, como no Mapa de Opções com vários vencimentos.">Agrupar '
          +     '<select class="bs-agr"><option value="mes">por mês</option><option value="todos">combinado</option></select></label>'
          +   '<label>Prazo <select class="bs-meses"><option value="2">2 meses</option><option value="3">3 meses</option><option value="4">4 meses</option><option value="6">6 meses</option></select></label>'
          +   '<button type="button" class="bs-go">BUSCAR</button>'
          + '</div>'
          + '<div class="bs-res"></div>'
          + '</div>';
        function q(s) { return el.querySelector(s); }
        var lado = p.lado, bars = (st && st.bars) || [], ticker0 = (st && st.ticker) || '';
        q('.bs-iq').value = p.iq; q('.bs-desc').value = p.desc; q('.bs-agr').value = p.agr; q('.bs-meses').value = String(p.meses);
        function marcaLado() { [].forEach.call(q('.bs-seg').children, function (b) { b.classList.toggle('on', b.dataset.v === lado); }); }
        marcaLado();
        if (st && st.html) { q('.bs-res').innerHTML = st.html; sincroniza(); }

        function salvaPref() {
            try {
                localStorage.setItem(PREF, JSON.stringify({ lado: lado, iq: parseFloat(q('.bs-iq').value) || 0,
                    desc: parseFloat(q('.bs-desc').value) || 0, agr: q('.bs-agr').value, meses: +q('.bs-meses').value || 4 }));
            } catch (e) {}
        }
        function avisa() { if (opt.onChange) opt.onChange(bars, lado); }

        q('.bs-seg').addEventListener('click', function (ev) {
            var b = ev.target.closest('button'); if (!b) return;
            lado = b.dataset.v; marcaLado(); salvaPref();
        });
        ['.bs-iq', '.bs-desc', '.bs-agr', '.bs-meses'].forEach(function (s) { q(s).addEventListener('change', salvaPref); });

        q('.bs-go').addEventListener('click', function () {
            var t = String((opt.ticker && opt.ticker()) || '').trim().toUpperCase();
            var box = q('.bs-res'), bt = q('.bs-go');
            if (!t) { box.textContent = 'Informe o ativo primeiro.'; return; }
            var iqMin = parseFloat(q('.bs-iq').value) || 0, descMin = (parseFloat(q('.bs-desc').value) || 0) * 1e6;
            var agr = q('.bs-agr').value, meses = +q('.bs-meses').value || 4, ladoBusca = lado;
            var spot = +(opt.spot && opt.spot()) || 0;
            salvaPref();
            box.innerHTML = '⏳ buscando…'; bt.disabled = true;
            fetch('/api/mapa-opcoes/vencimentos/' + encodeURIComponent(t)).then(function (r) { return r.json(); }).then(function (v) {
                var lim = new Date(); lim.setDate(lim.getDate() + 31 * meses);
                var vs = (v.vencimentos || []).filter(function (e) { return new Date(e + 'T00:00:00') <= lim; }).slice(0, 30);
                if (!vs.length) vs = (v.vencimentos || []).slice(0, 3);
                if (!vs.length) { box.textContent = v.error || 'Sem vencimentos.'; bt.disabled = false; return; }
                var rs = [], fila = vs.slice();
                function lote() {
                    var parte = fila.splice(0, 4);
                    if (!parte.length) return Promise.resolve();
                    return Promise.all(parte.map(function (e) {
                        return fetch('/api/mapa-opcoes/' + encodeURIComponent(t) + '?exp=' + e + '&side=' + ladoBusca + '&modo=abs')
                            .then(function (r) { return r.json(); }).then(function (j) { rs.push({ exp: e, j: j }); }).catch(function () {});
                    })).then(function () { box.innerHTML = '⏳ ' + rs.length + ' de ' + vs.length + ' vencimentos…'; return lote(); });
                }
                return lote().then(function () {
                    var mes = {}, ref = '';
                    rs.forEach(function (x) {
                        if (x.j.data_ref) ref = x.j.data_ref;
                        var m = agr === 'todos' ? 'todos' : x.exp.slice(0, 7);
                        (x.j.barras || []).forEach(function (b) {
                            var k = m + '|' + b.strike, a = mes[k] = mes[k] || { exp: m, strike: b.strike, desc: 0, cob: 0, trav: 0, tit: 0, lan: 0, syms: {} };
                            a.desc += b.descoberto || 0; a.cob += b.coberto || 0; a.trav += b.travado || 0; a.tit += b.titular || 0; a.lan += b.lancador || 0;
                        });
                        (x.j.rows || []).forEach(function (r) { var a = mes[m + '|' + r.strike]; if (a && r.symbol) a.syms[r.symbol] = 1; });
                    });
                    var todas = Object.keys(mes).map(function (k) { var a = mes[k]; a.iq = a.lan ? a.tit / a.lan : null; return a; });
                    var out = todas.filter(function (a) { return a.iq != null && a.iq >= iqMin && a.desc >= descMin; });
                    out.sort(function (a, b) { return b.desc - a.desc; });
                    var tot = out.length; out = out.slice(0, 40);
                    function linha(b, falha, idx) {
                        var nS = Object.keys(b.syms).length;
                        var det = Object.keys(b.syms).join(', ') + (nS ? ' · ' : '') + 'strike ' + fmt(b.strike) + ' · IQ ' + fmt(b.iq)
                            + ' · descoberto ' + fmt(b.desc / 1e6, 2) + 'M · coberto ' + fmt(b.cob / 1e6, 2) + 'M · trava ' + fmt(b.trav / 1e6, 2)
                            + 'M · titulares ' + b.tit + ' / lançadores ' + b.lan;
                        var rot = b.exp === 'todos' ? 'comb.' : b.exp.slice(5, 7) + '/' + b.exp.slice(0, 4);
                        var cIq = falha && !(b.iq != null && b.iq >= iqMin) ? 'bs-bad' : 'bs-ok';
                        var cDs = falha && !(b.desc >= descMin) ? 'bs-bad' : '';
                        var cv = idx != null ? '<input type="checkbox" class="bs-vis" data-i="' + idx + '" checked title="Mostrar esta barreira no gráfico">' : '';
                        return '<tr data-k="' + b.strike + '"' + (idx != null ? ' data-i="' + idx + '"' : '') + ' title="' + det
                            + (idx != null ? ' — clique para mostrar/ocultar no gráfico' : '') + '">'
                            + '<td>' + cv + rot + '</td><td class="n"><b>' + fmt(b.strike) + '</b></td><td class="n ' + cIq + '">' + fmt(b.iq) + '</td>'
                            + '<td class="n ' + cDs + '">' + fmt(b.desc / 1e6, 2) + 'M</td>'
                            + '<td class="n">' + (spot > 0 ? fmt((b.strike / spot - 1) * 100, 1) + '%' : '—') + '</td></tr>';
                    }
                    var cab = '<table class="no-datatable bs-tab"><tr class="bs-h" title="Clique no título da coluna para ordenar (crescente / decrescente)">'
                        + '<td><input type="checkbox" class="bs-vis-all" checked title="Mostrar / ocultar todas no gráfico">Venc.</td>'
                        + '<td class="n">Strike</td><td class="n">IQ</td><td class="n">Desc.</td><td class="n">Dist.</td></tr>';
                    var html = '<div class="bs-info">' + tot + ' barreira(s) ' + ladoBusca.toUpperCase() + (tot > out.length ? ' (mostrando ' + out.length + ')' : '')
                        + ' · ' + t + (ref ? ' · ' + dBR(ref) : '') + ' · ' + vs.length + ' vencimento(s)</div>';
                    if (out.length) {
                        html += cab + out.map(function (b, i) { return linha(b, false, i); }).join('') + '</table>';
                    } else if (todas.length) {
                        var maxDesc = Math.max.apply(null, todas.map(function (a) { return a.desc; }));
                        var maxIq = Math.max.apply(null, todas.map(function (a) { return a.iq == null ? 0 : a.iq; }));
                        html += '<div class="bs-aviso">Nenhum strike atende aos dois filtros. Maior descoberto encontrado: <b>' + fmt(maxDesc / 1e6, 2)
                            + 'M</b> · maior IQ: <b>' + fmt(maxIq) + '</b>. Reduza Desc. ou IQ. Mais próximos (vermelho = barrado):</div>';
                        html += cab + todas.slice().sort(function (a, b) { return b.desc - a.desc; }).slice(0, 8).map(function (b) { return linha(b, true); }).join('') + '</table>';
                    } else {
                        html += '<div class="bs-info">Sem posições em aberto para ' + t + ' nesse prazo.</div>';
                    }
                    box.innerHTML = html; bt.disabled = false;
                    ticker0 = t;
                    bars = out.map(function (b) { return { strike: b.strike, iq: b.iq, desc: b.desc, lado: ladoBusca, vis: true }; });
                    avisa();
                });
            }).catch(function (e) { box.textContent = '⚠️ ' + e; bt.disabled = false; });
        });

        // caixas de visibilidade ↔ lista
        function sincroniza() {
            var todas = true, algum = false;
            [].forEach.call(el.querySelectorAll('input.bs-vis'), function (ch) {
                var b = bars[+ch.dataset.i]; if (b) ch.checked = b.vis !== false;
                if (ch.checked) algum = true; else todas = false;
            });
            var m = q('.bs-vis-all'); if (m) m.checked = todas && algum;
        }
        q('.bs-res').addEventListener('change', function (ev) {
            var ch = ev.target; if (!ch.matches('input[type=checkbox]')) return;
            if (ch.classList.contains('bs-vis-all')) bars.forEach(function (b) { b.vis = ch.checked; });
            else if (ch.classList.contains('bs-vis') && bars[+ch.dataset.i]) bars[+ch.dataset.i].vis = ch.checked;
            else return;
            sincroniza(); avisa();
        });
        q('.bs-res').addEventListener('click', function (ev) {
            if (ev.target.closest('input')) return;
            var td = ev.target.closest('td'), tr = ev.target.closest('tr');
            if (!tr) return;
            if (tr.dataset.i !== undefined) {                       // linha → mostra/oculta no gráfico
                var b = bars[+tr.dataset.i]; if (!b) return;
                b.vis = b.vis === false; sincroniza(); avisa(); return;
            }
            var tb = tr.closest('table.bs-tab');                    // título de coluna → ordena
            if (!td || !tb || !tr.classList.contains('bs-h')) return;
            var ci = td.cellIndex, dir = (tb.dataset.sc == ci && tb.dataset.sd === 'asc') ? 'desc' : 'asc';
            tb.dataset.sc = ci; tb.dataset.sd = dir;
            function chave(r) {
                var t = (r.cells[ci] ? r.cells[ci].textContent : '').trim();
                if (ci === 0) { var m = /(\d\d)\/(\d{4})/.exec(t); return m ? m[2] + m[1] : t; }
                var n = parseFloat(t.replace(/[^\d,\-]/g, '').replace(',', '.')); return isNaN(n) ? null : n;
            }
            var linhas = [].slice.call(tb.rows, 1).filter(function (r) { return r.dataset.k !== undefined; });
            linhas.sort(function (a, b) {
                var x = chave(a), y = chave(b); if (x === y) return 0; if (x === null) return 1; if (y === null) return -1;
                return (x < y ? -1 : 1) * (dir === 'asc' ? 1 : -1);
            });
            linhas.forEach(function (r) { tb.tBodies[0].appendChild(r); });
            [].forEach.call(tr.cells, function (h) { var a = h.querySelector('.bs-arr'); if (a) a.remove(); });
            var seta = document.createElement('span'); seta.className = 'bs-arr'; seta.textContent = dir === 'asc' ? ' ▲' : ' ▼'; td.appendChild(seta);
        });

        return {
            bars: function () { return bars; },
            ticker: function () { return ticker0; },
            estado: function () { return { ticker: ticker0, lado: lado, html: q('.bs-res').innerHTML, bars: bars }; }
        };
    }

    window.BarreirasScan = { criar: criar };
})();
