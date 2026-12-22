/* Tema claro: corrige texto ilegível.
 *
 * As telas foram desenhadas no tema escuro e usam, como cor de texto, tons pastel
 * (verde #34d399, vermelho #f87171, âmbar #fbbf24, azul #60a5fa, cinza-claro
 * #e2e8f0...) — legíveis sobre fundo escuro, quase invisíveis sobre branco. São
 * centenas de ocorrências, muitas dentro de JavaScript que monta HTML na hora.
 *
 * Em vez de mexer em cada uma, este script (só com data-theme="light") mede o
 * contraste entre o texto e o fundo efetivo de cada elemento visível e, onde fica
 * abaixo de 3:1, troca a cor por uma versão do MESMO tom com contraste ≥ 4,5:1
 * (o verde continua verde, só que escuro). Acompanha conteúdo novo (preços ao
 * vivo, abas, modais) por MutationObserver. Ao voltar para o tema escuro, as cores
 * originais são restauradas. O tema escuro não é tocado.
 */
(function () {
  'use strict';
  var root = document.documentElement;
  var MARCA = 'data-lt';
  var original = new WeakMap();   // elemento -> {v, p}: a cor inline que havia antes
  var escrito = new WeakMap();    // elemento -> style que este script deixou (ignora a própria mutação)
  var tentativas = new WeakMap(); // elemento -> quantas vezes adiou a medição por estar em transição
  var PULA = /^(SCRIPT|STYLE|NOSCRIPT|SVG|PATH|CANVAS|IFRAME|OPTION|TEMPLATE|HEAD|META|LINK|TITLE)$/;

  function claro() { return root.getAttribute('data-theme') === 'light'; }

  function parse(c) {
    var m = c && c.match(/rgba?\(([^)]+)\)/);
    if (!m) return null;
    var p = m[1].split(/[\s,\/]+/).filter(Boolean).map(parseFloat);
    return {r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1};
  }
  function lin(x) { x /= 255; return x <= 0.03928 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4); }
  function lum(c) { return 0.2126 * lin(c.r) + 0.7152 * lin(c.g) + 0.0722 * lin(c.b); }
  function contraste(a, b) { var x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); }
  function mix(t, b) { var a = t.a; return {r: t.r * a + b.r * (1 - a), g: t.g * a + b.g * (1 - a), b: t.b * a + b.b * (1 - a), a: 1}; }

  // Cor da sombra interna "9999px" que o Bootstrap usa para pintar células (table-striped/hover)
  function sombra(cs) {
    var s = cs.boxShadow;
    if (!s || s === 'none' || s.indexOf('inset') < 0 || s.indexOf('9999px') < 0) return null;
    var m = s.match(/rgba?\([^)]+\)/);
    return m ? parse(m[0]) : null;
  }
  // Fundo efetivo: compõe as camadas semitransparentes até achar uma opaca.
  // Imagem ou gradiente no caminho = não dá para medir (não mexe).
  function fundo(el) {
    var camadas = [];
    for (var e = el; e && e.nodeType === 1; e = e.parentElement) {
      var cs = getComputedStyle(e);
      if (cs.backgroundImage && cs.backgroundImage !== 'none') return null;
      var sh = sombra(cs);
      if (sh && sh.a > 0) camadas.push(sh);
      var c = parse(cs.backgroundColor);
      if (c && c.a > 0) { camadas.push(c); if (c.a >= 0.999) break; }
    }
    var base = {r: 255, g: 255, b: 255, a: 1};
    for (var i = camadas.length - 1; i >= 0; i--) base = mix(camadas[i], base);
    return base;
  }

  function hsl(c) {
    var r = c.r / 255, g = c.g / 255, b = c.b / 255, mx = Math.max(r, g, b), mn = Math.min(r, g, b);
    var h = 0, s = 0, l = (mx + mn) / 2, d = mx - mn;
    if (d) {
      s = l > 0.5 ? d / (2 - mx - mn) : d / (mx + mn);
      h = mx === r ? (g - b) / d + (g < b ? 6 : 0) : mx === g ? (b - r) / d + 2 : (r - g) / d + 4;
      h /= 6;
    }
    return {h: h, s: s, l: l};
  }
  function rgb(h, s, l) {
    function f(p, q, t) { if (t < 0) t += 1; if (t > 1) t -= 1;
      return t < 1 / 6 ? p + (q - p) * 6 * t : t < 1 / 2 ? q : t < 2 / 3 ? p + (q - p) * (2 / 3 - t) * 6 : p; }
    if (!s) return {r: l * 255, g: l * 255, b: l * 255, a: 1};
    var q = l < 0.5 ? l * (1 + s) : l + s - l * s, p = 2 * l - q;
    return {r: f(p, q, h + 1 / 3) * 255, g: f(p, q, h) * 255, b: f(p, q, h - 1 / 3) * 255, a: 1};
  }
  function css(c) { return 'rgb(' + Math.round(c.r) + ',' + Math.round(c.g) + ',' + Math.round(c.b) + ')'; }

  // Nova cor do mesmo tom com contraste >= 4,5 sobre o fundo
  function novaCor(fg, bg) {
    var lb = lum(bg), t = hsl(fg), L, c;
    if (lb > 0.4) {                                   // fundo claro: escurece
      for (L = Math.min(t.l, 0.45); L >= 0.06; L -= 0.03) {
        c = rgb(t.h, Math.min(t.s, 0.9), L);
        if (contraste(c, bg) >= 4.5) return css(c);
      }
      return '#111827';
    }
    if (lb < 0.18) {                                  // fundo escuro: clareia
      for (L = Math.max(t.l, 0.7); L <= 0.98; L += 0.03) {
        c = rgb(t.h, Math.min(t.s, 0.9), L);
        if (contraste(c, bg) >= 4.5) return css(c);
      }
      return '#f8fafc';
    }
    // fundo de cor média (botão/etiqueta colorida): preto ou branco, o que contrastar mais
    var preto = {r: 17, g: 24, b: 39, a: 1}, branco = {r: 255, g: 255, b: 255, a: 1};
    return contraste(preto, bg) >= contraste(branco, bg) ? '#111827' : '#ffffff';
  }

  function temTexto(el) {
    for (var n = el.firstChild; n; n = n.nextSibling)
      if (n.nodeType === 3 && /[0-9A-Za-zÀ-ÿ]/.test(n.nodeValue)) return true;
    return false;
  }

  function restaura(el) {
    if (!el.hasAttribute(MARCA)) return;
    var o = original.get(el);
    el.style.removeProperty('color');
    if (o && o.v) el.style.setProperty('color', o.v, o.p);
    el.removeAttribute(MARCA);
    original.delete(el);
    escrito.set(el, el.getAttribute('style'));
  }

  function verifica(el) {
    if (PULA.test(el.tagName.toUpperCase())) return;
    if (el.hasAttribute(MARCA)) restaura(el);         // reavalia do estado original
    if (!temTexto(el) || !el.getClientRects().length) return;
    // fundo/cor ainda em transição (ex.: botão que acabou de virar "ativo"): mede no fim
    // dela; no máximo 4 tentativas, para não girar em elemento com animação contínua
    if (el.getAnimations && el.getAnimations().length) {
      var n = (tentativas.get(el) || 0) + 1;
      tentativas.set(el, n);
      if (n <= 4) { agendaDepois(el); return; }
    }
    var cs = getComputedStyle(el);
    if (cs.visibility === 'hidden') return;
    var fg = parse(cs.color), bg = fundo(el);
    if (!fg || !bg) return;
    fg = mix(fg, bg);
    if (contraste(fg, bg) >= 3) return;
    var nova = novaCor(fg, bg);
    original.set(el, {v: el.style.getPropertyValue('color'), p: el.style.getPropertyPriority('color')});
    el.style.setProperty('color', nova, 'important');
    el.setAttribute(MARCA, '1');
    escrito.set(el, el.getAttribute('style'));
  }

  function varre(raiz) {
    if (!claro() || !raiz || raiz.nodeType !== 1 || !raiz.isConnected) return;
    if (raiz.closest && raiz.closest('.tv-lightweight-charts')) return;
    verifica(raiz);
    var els = raiz.getElementsByTagName('*');
    for (var i = 0; i < els.length; i++) verifica(els[i]);
  }

  function restauraTudo() {
    var els = document.querySelectorAll('[' + MARCA + ']');
    for (var i = 0; i < els.length; i++) restaura(els[i]);
  }

  // Lote por quadro de animação: várias mutações seguidas viram uma varredura só
  var pendentes = new Set(), agendado = false;
  function agenda(el) {
    if (!el || el.nodeType !== 1) return;
    pendentes.add(el);
    if (agendado) return;
    agendado = true;
    requestAnimationFrame(function () {
      agendado = false;
      var lista = Array.from(pendentes);
      pendentes.clear();
      // descarta quem já está dentro de outro pendente (será varrido junto)
      lista = lista.filter(function (el) {
        for (var p = el.parentElement; p; p = p.parentElement) if (pendentes.has(p) || lista.indexOf(p) >= 0) return false;
        return true;
      });
      lista.forEach(varre);
    });
  }

  // Segunda conferência ~0,5 s depois (botão que vira "ativo" com transition no fundo
  // é medido no meio da animação, ainda com o fundo antigo)
  var depois = new Set(), timerDepois = null;
  function agendaDepois(el) {
    depois.add(el);
    clearTimeout(timerDepois);
    timerDepois = setTimeout(function () {
      var lista = Array.from(depois);
      depois.clear();
      lista.forEach(agenda);
    }, 500);
  }

  var obs = new MutationObserver(function (recs) {
    if (!claro()) return;
    for (var i = 0; i < recs.length; i++) {
      var r = recs[i];
      if (r.type === 'childList') {
        if (r.addedNodes.length) agenda(r.target);
      } else if (r.type === 'attributes') {
        if (r.attributeName === 'style' && r.target.getAttribute('style') === escrito.get(r.target)) continue;
        agenda(r.target);
        agendaDepois(r.target);     // classe nova com transição de fundo: confere de novo no fim da animação
      } else if (r.type === 'characterData' && r.target.parentElement) {
        agenda(r.target.parentElement);
      }
    }
  });

  function inicia() {
    obs.observe(document.body, {childList: true, subtree: true, characterData: true,
                                attributes: true, attributeFilter: ['class', 'style', 'hidden', 'open']});
    if (claro()) agenda(document.body);
    // troca de tema na hora (botão do menu): aplica ou desfaz
    new MutationObserver(function () {
      if (claro()) agenda(document.body); else restauraTudo();
    }).observe(root, {attributes: true, attributeFilter: ['data-theme']});
  }

  if (document.readyState === 'complete') inicia();
  else window.addEventListener('load', inicia, {once: true});
})();
