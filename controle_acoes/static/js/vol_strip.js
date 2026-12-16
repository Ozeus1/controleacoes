/* Faixa de leitura da volatilidade do ativo (mesmos campos do FYT e do Ranking de Volatilidade):
   Var. %, Últ., Data/Hora, IV Rank, Perc., Vol. Impl./Mín./Máx. Fonte: /api/ativo-vol/<ticker>.
   Uso: VolStrip.mostrar('PETR4', document.getElementById('xx-vol-strip')); */
(function () {
  var seq = {};
  (function () {      // estilo próprio (não depende do CSS do FYT)
    var st = document.createElement('style');
    st.textContent = 'table.vs-tab{width:100%;border-collapse:collapse;font-size:.8rem;}' +
      'table.vs-tab th{padding:.4rem .5rem;text-align:right;white-space:nowrap;background:var(--card-bg);color:var(--text-secondary);font-weight:600;border-bottom:1px solid var(--border-color);text-transform:uppercase;font-size:.7rem;}' +
      'table.vs-tab td{padding:.4rem .5rem;text-align:right;white-space:nowrap;color:var(--text-primary);border-bottom:1px solid rgba(255,255,255,.04);}' +
      'table.vs-tab th:first-child,table.vs-tab td:first-child{text-align:left;}' +
      'table.vs-tab td.vs-pos{color:#34d399;}table.vs-tab td.vs-neg{color:#f87171;}';
    document.head.appendChild(st);
  })();
  function fmt(v, d) { return Number(v).toLocaleString('pt-BR', {minimumFractionDigits: d == null ? 2 : d, maximumFractionDigits: d == null ? 2 : d}); }
  function badge(v) {
    if (v == null) return '—';
    var bg = v < 30 ? '#1e3a5f' : (v > 70 ? '#7f1d1d' : '#1a2e1a');
    return '<span style="display:inline-block;padding:.15rem .5rem;border-radius:4px;font-weight:600;background:' + bg + '">' + fmt(v, 1) + '</span>';
  }
  function n1(v) { return v == null ? '—' : fmt(v, 1); }
  function esc(t) { return String(t == null ? '' : t).replace(/[&<>]/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;'}[c]; }); }

  window.VolStrip = {
    mostrar: function (tk, box) {
      tk = (tk || '').trim().toUpperCase();
      if (!box) return;
      if (!tk || tk === '__OUTRO__') { box.style.display = 'none'; box.innerHTML = ''; return; }
      if (box.dataset.tk === tk && box.dataset.ok === '1') { box.style.display = ''; return; }   // já mostrado
      box.dataset.tk = tk; box.dataset.ok = '0';
      var id = box.id || (box.id = 'vs' + Math.random().toString(36).slice(2));
      var mine = seq[id] = (seq[id] || 0) + 1;
      box.style.cssText = 'display:block;margin:.2rem 0 .9rem;overflow-x:auto;';
      box.innerHTML = '<table class="no-datatable vs-tab" style="min-width:560px;max-width:760px;">' +
        '<thead><tr><th>Var. %</th><th>Últ.</th><th>Data / Hora</th><th title="Posição da vol. implícita atual no intervalo de 52 semanas (0-100)">IV Rank</th>' +
        '<th title="Percentil da vol. implícita atual no último ano">Perc.</th><th>Vol. Impl.</th><th>Vol. Mín.</th><th>Vol. Máx.</th></tr></thead>' +
        '<tbody><tr><td colspan="8" style="color:var(--text-secondary);">' + esc(tk) + ' — buscando…</td></tr></tbody></table>' +
        '<div class="vs-nota" style="font-size:.72rem;color:var(--text-secondary);margin-top:.2rem;"></div>';
      fetch('/api/ativo-vol/' + encodeURIComponent(tk)).then(function (r) { return r.json(); }).then(function (d) {
        if (mine !== seq[id]) return;                                    // o ativo mudou enquanto buscava
        box.dataset.ok = '1';
        box.querySelector('tbody').innerHTML = '<tr>' +
          '<td class="' + (d.var_pct == null ? '' : (d.var_pct >= 0 ? 'vs-pos' : 'vs-neg')) + '">' + (d.var_pct == null ? '—' : (d.var_pct >= 0 ? '+' : '') + fmt(d.var_pct) + '%') + '</td>' +
          '<td>' + (d.last == null ? '—' : fmt(d.last)) + '</td>' +
          '<td style="white-space:nowrap;color:var(--text-secondary);">' + esc(d.quando || '—') + '</td>' +
          '<td>' + badge(d.iv_rank) + '</td><td>' + badge(d.iv_percentil) + '</td>' +
          '<td>' + n1(d.vol_impl) + '</td><td>' + n1(d.vol_min) + '</td><td>' + n1(d.vol_max) + '</td></tr>';
        box.querySelector('.vs-nota').textContent = d.erro
          ? ('⚠️ OpLab indisponível agora (' + d.erro + ')' + (d.fonte !== 'oplab' ? ' — usando os últimos valores do Ranking de Volatilidade.' : ''))
          : (d.fonte === 'oplab+ranking' ? 'Parte dos dados vem do último registro do Ranking de Volatilidade.' : '');
      }).catch(function () {
        if (mine !== seq[id]) return;
        box.dataset.tk = '';
        box.querySelector('tbody').innerHTML = '<tr><td colspan="8" style="color:var(--text-secondary);">Não foi possível carregar os dados do ativo.</td></tr>';
      });
    }
  };
})();
