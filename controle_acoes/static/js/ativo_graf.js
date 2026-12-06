/* Gráfico do ativo (MyChart) embutido ao final de uma tela de payoff, aberto/fechado sob demanda.
 * Uso:
 *   AtivoGraf.mount(elemento, { ticker: function () { return 'BOVA11'; },
 *                               quote:  function () { return { price: 167.55, change: -0.48 }; } });
 *   // a cada redesenho do payoff da página:
 *   AtivoGraf.update({ bes: [171.57, 208.73], payoff: function (S) { return ...R$...; } });
 * Os checkboxes "Mostrar breakevens" / "Mostrar payoff" ficam salvos no navegador (mesmas chaves
 * das telas Payoff e Simulador). */
(function () {
    var _cfg = null, _el = null, _dados = { bes: [], payoff: null };

    function q(sel) { return _el ? _el.querySelector(sel) : null; }
    function aberto() { var h = q('.ag-host'); return !!(h && h.style.display !== 'none' && h.dataset.ativo); }

    function aplica() {
        if (!aberto() || !window.MyChart) return;
        var be = q('.ag-chk-be'), pf = q('.ag-chk-pf');
        if (MyChart.setLevels)
            MyChart.setLevels(be && be.checked ? (_dados.bes || []).map(function (p) { return { price: p, label: 'BE' }; }) : []);
        if (MyChart.setPayoff)
            MyChart.setPayoff(pf && pf.checked && typeof _dados.payoff === 'function' ? _dados.payoff : null);
    }

    function ticker() {
        var t = _cfg && _cfg.ticker;
        t = typeof t === 'function' ? t() : t;
        return String(t || '').trim().toUpperCase();
    }

    function toggle(auto) {
        var host = q('.ag-host'), seta = q('.ag-seta'), t = ticker();
        q('.ag-tk').textContent = t;
        if (host.style.display !== 'none' && host.dataset.ativo === t) {
            host.style.display = 'none'; seta.textContent = '▸'; return;
        }
        if (!t) { alert('Defina o ativo (ou uma perna de opção) antes de abrir o gráfico.'); return; }
        host.style.display = 'block'; seta.textContent = '▾';
        if (!(window.MyChart && MyChart.embed)) {
            host.innerHTML = '<div style="color:var(--text-secondary);font-size:.85rem;">Gráfico indisponível: recarregue a página.</div>';
            return;
        }
        host.dataset.ativo = t;
        var qt = _cfg.quote ? _cfg.quote() : null;
        MyChart.embed(host, t, false, qt && qt.price > 0 ? qt : null, { compacto: false });
        aplica();
        if (auto !== true) host.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }

    var CHK = 'width:auto;display:inline-block;margin:0 .3rem 0 0;padding:0;vertical-align:middle;';
    var LBL = 'display:inline-flex;align-items:center;width:auto;margin:0 0 0 1rem;font-size:.78rem;color:var(--text-secondary);cursor:pointer;white-space:nowrap;';

    window.AtivoGraf = {
        mount: function (el, cfg) {
            if (!el) return;
            _el = el; _cfg = cfg || {};
            el.innerHTML =
                '<div style="margin-top:.9rem;">' +
                '<button type="button" class="ag-btn" style="background:none;border:none;color:var(--text-secondary);cursor:pointer;padding:.2rem 0;font-size:.82rem;font-weight:700;letter-spacing:.06em;text-transform:uppercase;"' +
                ' title="Abre o gráfico do ativo (candles, médias, volume, zoom e linhas) aqui na página">' +
                '<span class="ag-seta">▸</span> 📈 Gráfico do ativo — <span class="ag-tk"></span></button>' +
                '<label style="' + LBL + '" title="Mostra no gráfico do ativo uma linha horizontal em cada breakeven do payoff">' +
                '<input type="checkbox" class="ag-chk-be" style="' + CHK + '"> Mostrar breakevens</label>' +
                '<label style="' + LBL + '" title="Desenha à direita dos candles o payoff no vencimento, alinhado ao eixo de preço (verde = lucro, vermelho = prejuízo)">' +
                '<input type="checkbox" class="ag-chk-pf" style="' + CHK + '"> Mostrar payoff</label>' +
                '<div class="ag-host" style="display:none;margin-top:.5rem;"></div></div>';
            q('.ag-tk').textContent = ticker();
            q('.ag-btn').addEventListener('click', function () { toggle(); });
            var be = q('.ag-chk-be'), pf = q('.ag-chk-pf');
            be.checked = localStorage.getItem('graf-be') === '1';
            pf.checked = localStorage.getItem('graf-pf') !== '0';
            be.addEventListener('change', function () { localStorage.setItem('graf-be', be.checked ? '1' : '0'); aplica(); });
            pf.addEventListener('change', function () { localStorage.setItem('graf-pf', pf.checked ? '1' : '0'); aplica(); });
        },
        update: function (d) {
            _dados = { bes: (d && d.bes) || [], payoff: d && d.payoff };
            if (_el) {
                var tk = q('.ag-tk'), t = ticker();
                if (tk && !aberto()) tk.textContent = t;
                var host = q('.ag-host');
                // o ativo da tela mudou com o gráfico aberto → recarrega no novo ativo
                if (aberto() && t && host.dataset.ativo !== t) { host.style.display = 'none'; toggle(true); return; }
            }
            aplica();
        }
    };
})();
