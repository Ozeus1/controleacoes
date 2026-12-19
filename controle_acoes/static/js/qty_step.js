/*
 * QtyStep — botão "▼ Qtd ▲" das buscas de estruturas (FYT, Busca de Operações e Estruturas).
 *
 * As estruturas das buscas são montadas numa proporção-base (strangle 1:1, booster 1:2, trava 1:1 ...) e a
 * quantidade real de cada perna é  proporção × lote.  O botão muda esse lote em passos de 100 (mínimo 100):
 * o risco da estrutura cresce em 100 por vez mantendo a proporção entre as pernas — strangle 100/100 → 200/200;
 * booster 100/200 → 200/400.  O valor vai para o campo "Quantidade"/"Lote base" da janela da estrutura, que
 * continua editável para ajustes individuais, e vale para a tela de Simulação aberta ao clicar na linha.
 *
 * Uso: <span class="qtd-step-host" data-target="id-do-campo-de-quantidade"></span>
 */
(function () {
    var PASSO = 100, MIN = 100;

    // Estilo único do controle: campo com as setas ▴/▾ empilhadas à direita, numa só caixa discreta.
    function estilo() {
        if (document.getElementById('qtd-step-css')) return;
        var st = document.createElement('style'); st.id = 'qtd-step-css';
        st.textContent =
            '.qtd-step{display:inline-flex;align-items:center;gap:.35rem;margin-right:.5rem;vertical-align:middle;}' +
            '.qtd-step-rot{font-size:.78rem;color:var(--text-secondary);}' +
            '.qtd-step-caixa{display:inline-flex;align-items:stretch;height:1.9rem;border:1px solid var(--border-color);' +
              'border-radius:6px;overflow:hidden;background:var(--card-bg);transition:border-color .15s;}' +
            '.qtd-step-caixa:hover,.qtd-step-caixa:focus-within{border-color:#7c3aed;}' +
            // seletor mais específico + !important: as páginas têm regras próprias para input (borda, padding, altura)
            '.qtd-step .qtd-step-caixa input{width:62px!important;height:100%!important;min-height:0!important;box-sizing:border-box;' +
              'border:0!important;border-radius:0!important;outline:0;background:transparent!important;color:var(--text-primary);' +
              'text-align:right;font-size:.85rem;padding:0 .45rem!important;margin:0!important;box-shadow:none!important;' +
              '-moz-appearance:textfield;appearance:textfield;}' +
            '.qtd-step-caixa input::-webkit-outer-spin-button,.qtd-step-caixa input::-webkit-inner-spin-button{-webkit-appearance:none;margin:0;}' +
            '.qtd-step-setas{display:flex;flex-direction:column;border-left:1px solid var(--border-color);}' +
            '.qtd-step .qtd-step-setas button{flex:1;width:1.25rem;min-height:0;margin:0;padding:0;border:0;border-radius:0;background:transparent;color:var(--text-secondary);' +
              'font-size:.72rem;line-height:1;cursor:pointer;display:flex;align-items:center;justify-content:center;}' +
            '.qtd-step-setas button+button{border-top:1px solid var(--border-color);}' +
            '.qtd-step-setas button:hover{background:rgba(124,58,237,.22);color:var(--text-primary);}';
        document.head.appendChild(st);
    }

    function monta(host) {
        var alvo = document.getElementById(host.getAttribute('data-target') || '');
        var valor = MIN;
        var wrap = document.createElement('span');
        wrap.className = 'qtd-step';
        wrap.title = 'Lote base da estrutura (mínimo 100, de 100 em 100). Mantém a proporção entre as pernas: ' +
                     'strangle 100/100 → 200/200; booster 100/200 → 200/400. Cada quantidade continua editável na estrutura.';
        var rot = document.createElement('span'); rot.className = 'qtd-step-rot'; rot.textContent = 'Qtd';
        var caixa = document.createElement('span'); caixa.className = 'qtd-step-caixa';
        var inp = document.createElement('input');
        inp.type = 'number'; inp.min = MIN; inp.step = PASSO; inp.value = valor;
        inp.setAttribute('aria-label', 'Quantidade (lote base)');
        var setas = document.createElement('span'); setas.className = 'qtd-step-setas';
        var mais = document.createElement('button'), menos = document.createElement('button');
        mais.type = menos.type = 'button';
        mais.innerHTML = '&#9652;'; menos.innerHTML = '&#9662;';            // ▴ ▾
        mais.setAttribute('aria-label', 'Aumentar quantidade'); menos.setAttribute('aria-label', 'Diminuir quantidade');
        setas.appendChild(mais); setas.appendChild(menos);
        caixa.appendChild(inp); caixa.appendChild(setas);
        wrap.appendChild(rot); wrap.appendChild(caixa);
        host.appendChild(wrap);

        function aplica(v) {
            v = parseInt(v, 10);
            if (!(v >= MIN)) v = MIN;
            v = Math.round(v / PASSO) * PASSO || MIN;
            valor = v; inp.value = v;
            if (alvo) {
                alvo.value = v;
                // Só avisa a janela da estrutura se ela estiver aberta (fechada, o valor é lido quando a linha é clicada).
                if (alvo.offsetParent !== null) alvo.dispatchEvent(new Event('input', { bubbles: true }));
            }
        }
        menos.addEventListener('click', function () { aplica(valor - PASSO); });
        mais.addEventListener('click', function () { aplica(valor + PASSO); });
        inp.addEventListener('change', function () { aplica(inp.value); });
        if (alvo) alvo.value = valor;
    }

    function init() { estilo(); [].forEach.call(document.querySelectorAll('.qtd-step-host'), monta); }
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
    window.QtyStep = { init: init };
})();
