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

    function monta(host) {
        var alvo = document.getElementById(host.getAttribute('data-target') || '');
        var valor = MIN;
        var wrap = document.createElement('span');
        wrap.title = 'Lote base da estrutura (mínimo 100, de 100 em 100). Mantém a proporção entre as pernas: ' +
                     'strangle 100/100 → 200/200; booster 100/200 → 200/400. Cada quantidade continua editável na estrutura.';
        wrap.style.cssText = 'display:inline-flex;align-items:center;gap:.25rem;margin-right:.5rem;font-size:.82rem;' +
                             'color:var(--text-secondary);vertical-align:middle;';
        var css = 'background:var(--card-bg);color:var(--text-primary);border:1px solid var(--border-color);' +
                  'border-radius:5px;padding:.2rem .45rem;cursor:pointer;font-size:.8rem;line-height:1.1;';
        var menos = document.createElement('button'), mais = document.createElement('button'), inp = document.createElement('input');
        menos.type = mais.type = 'button';
        menos.textContent = '▼'; mais.textContent = '▲';
        menos.style.cssText = mais.style.cssText = css;
        menos.setAttribute('aria-label', 'Diminuir quantidade'); mais.setAttribute('aria-label', 'Aumentar quantidade');
        inp.type = 'number'; inp.min = MIN; inp.step = PASSO; inp.value = valor;
        inp.style.cssText = 'width:78px;text-align:right;' + css.replace('cursor:pointer;', '');
        var rot = document.createElement('span'); rot.textContent = 'Qtd';
        wrap.appendChild(menos); wrap.appendChild(rot); wrap.appendChild(inp); wrap.appendChild(mais);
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

    function init() { [].forEach.call(document.querySelectorAll('.qtd-step-host'), monta); }
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
    window.QtyStep = { init: init };
})();
