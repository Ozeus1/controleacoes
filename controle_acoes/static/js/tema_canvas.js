/* Tema claro nos gráficos desenhados em canvas (payoffs, gráfico do ativo, SimFlex).
 *
 * Esses gráficos foram desenhados para o tema escuro: fundo #0f172a, texto cinza-claro, grade quase branca
 * translúcida, curva amarela. No tema claro o canvas fica sobre fundo branco e tudo isso some (fig. do
 * usuário: eixos e rótulos ilegíveis, gráfico do ativo ainda escuro).
 *
 * Em vez de reescrever as cores de cada tela, os canvas marcados com o atributo data-tema-canvas (no próprio
 * canvas ou num ancestral) têm as cores traduzidas na hora em que a tela as define — só com data-theme="light":
 *   - cor escura (fundo, grade, borda feita para o tema escuro) → o equivalente claro, mesmo matiz;
 *   - cinza/branco translúcido (grade, faixas) → sombreado escuro translúcido;
 *   - cor clara ou pastel opaca (texto, eixo, curva) → mesmo matiz mais escuro, até contraste 3:1 com o branco;
 *   - texto (fillText) → contraste 4,5:1 com o fundo onde é escrito; sobre uma etiqueta retangular desenhada
 *     antes (ex.: último preço sobre a caixa verde), o contraste é medido contra a cor da etiqueta.
 * Cores translúcidas coloridas (áreas de lucro/prejuízo) ficam como estão. PayoffStyle.pilula pausa a tradução:
 * as pílulas já têm fundo e texto próprios e continuam legíveis nos dois temas.
 * Ao trocar o tema, a página recebe um 'resize' para as telas redesenharem com as cores novas.
 */
(function () {
  'use strict';
  if (window.TemaCanvas) return;
  var root = document.documentElement;
  var P = CanvasRenderingContext2D.prototype;
  var dF = Object.getOwnPropertyDescriptor(P, 'fillStyle');
  var dS = Object.getOwnPropertyDescriptor(P, 'strokeStyle');
  var dH = Object.getOwnPropertyDescriptor(P, 'shadowColor');
  var nGet = HTMLCanvasElement.prototype.getContext;
  var norm = nGet.call(document.createElement('canvas'), '2d');
  var BRANCO = [255, 255, 255, 1];

  function claro() { return root.getAttribute('data-theme') === 'light'; }

  /* ── cores ─────────────────────────────────────────────────────────────── */
  var cacheRgba = new Map();
  function rgba(c) {
    if (typeof c !== 'string') return null;
    var r = cacheRgba.get(c);
    if (r !== undefined) return r;
    dF.set.call(norm, '#010203');
    dF.set.call(norm, c);
    var s = dF.get.call(norm);
    r = null;
    if (s === '#010203' && c.replace(/\s/g, '').toLowerCase() !== '#010203') r = null;   // cor inválida
    else if (s.charAt(0) === '#') r = [parseInt(s.substr(1, 2), 16), parseInt(s.substr(3, 2), 16), parseInt(s.substr(5, 2), 16), 1];
    else {
      var m = s.match(/[\d.]+/g);
      if (m && m.length >= 3) r = [+m[0], +m[1], +m[2], m.length > 3 ? +m[3] : 1];
    }
    cacheRgba.set(c, r);
    return r;
  }
  function normaliza(c) { dF.set.call(norm, c); return dF.get.call(norm); }
  function canal(v) { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }
  function lum(c) { return 0.2126 * canal(c[0]) + 0.7152 * canal(c[1]) + 0.0722 * canal(c[2]); }
  function contraste(a, b) { var x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); }
  function sobre(c, f) {
    var a = c[3];
    return [c[0] * a + f[0] * (1 - a), c[1] * a + f[1] * (1 - a), c[2] * a + f[2] * (1 - a), 1];
  }
  function paraHsl(c) {
    var r = c[0] / 255, g = c[1] / 255, b = c[2] / 255;
    var mx = Math.max(r, g, b), mn = Math.min(r, g, b), l = (mx + mn) / 2, h = 0, s = 0, d = mx - mn;
    if (d) {
      s = l > 0.5 ? d / (2 - mx - mn) : d / (mx + mn);
      h = mx === r ? (g - b) / d + (g < b ? 6 : 0) : mx === g ? (b - r) / d + 2 : (r - g) / d + 4;
      h /= 6;
    }
    return [h, s, l];
  }
  function deHsl(h, s, l, a) {
    function f(p, q, t) {
      if (t < 0) t += 1; if (t > 1) t -= 1;
      if (t < 1 / 6) return p + (q - p) * 6 * t;
      if (t < 1 / 2) return q;
      if (t < 2 / 3) return p + (q - p) * (2 / 3 - t) * 6;
      return p;
    }
    var r, g, b;
    if (!s) { r = g = b = l; } else {
      var q = l < 0.5 ? l * (1 + s) : l + s - l * s, p = 2 * l - q;
      r = f(p, q, h + 1 / 3); g = f(p, q, h); b = f(p, q, h - 1 / 3);
    }
    return [Math.round(r * 255), Math.round(g * 255), Math.round(b * 255), a];
  }
  function texto(c) {
    var a = Math.round(c[3] * 1000) / 1000;
    return a >= 1 ? 'rgb(' + c[0] + ',' + c[1] + ',' + c[2] + ')'
                  : 'rgba(' + c[0] + ',' + c[1] + ',' + c[2] + ',' + a + ')';
  }

  /** Mesmo matiz, luminosidade deslocada até atingir `alvo` de contraste com `fundo` (composta sobre ele). */
  function legivel(c, fundo, alvo) {
    if (contraste(sobre(c, fundo), fundo) >= alvo) return c;
    var hsl = paraHsl(c), escurece = lum(fundo) > 0.4;
    function tenta(dir, a) {
      for (var l = hsl[2]; l >= -0.001 && l <= 1.001; l += dir * 0.02) {
        var t = deHsl(hsl[0], hsl[1], Math.min(Math.max(l, 0), 1), a);
        if (contraste(sobre(t, fundo), fundo) >= alvo) return t;
      }
      return null;
    }
    return tenta(escurece ? -1 : 1, c[3]) || tenta(escurece ? -1 : 1, 1) || tenta(escurece ? 1 : -1, 1)
        || (escurece ? [0, 0, 0, 1] : [255, 255, 255, 1]);
  }

  /* ── tradução das cores definidas pela tela ────────────────────────────── */
  var cacheMapa = new Map(), inverso = { f: new Map(), s: new Map(), h: new Map() };
  function mapeia(c, tipo) {
    if (typeof c !== 'string') return c;               // gradiente/padrão: como está
    var k = tipo + c, m = cacheMapa.get(k);
    if (m !== undefined) return m;
    var v = rgba(c), out = null;
    if (v && v[3] > 0) {
      var L = lum(v), hsl = paraHsl(v);
      if (L < 0.06) {
        // escuro: fundo/caixa (preenchimento) vira quase branco; linha/grade vira cinza-claro, mesmo matiz
        var l2 = tipo === 'f' ? 1 - hsl[2] * 0.25 : 1 - hsl[2];
        out = deHsl(hsl[0], Math.min(hsl[1], tipo === 'f' ? 0.35 : 0.5), l2, v[3]);
      } else if (v[3] < 0.35) {
        // translúcido cinza/claro (grade, faixas sobre o escuro) → sombreado escuro equivalente
        if (hsl[1] < 0.25 || L > 0.6) out = [15, 23, 42, Math.min(0.35, v[3] * 0.9 + 0.02)];
      } else if (tipo === 'f' && v[3] < 0.6 && hsl[1] >= 0.25 && L <= 0.6) {
        // área colorida translúcida (lucro/prejuízo, volume): fica como está
      } else {
        out = legivel(v, BRANCO, 3);
        if (out === v) out = null;
      }
    }
    m = out ? texto(out) : c;
    cacheMapa.set(k, m);
    if (out) inverso[tipo].set(normaliza(m), c);
    return m;
  }

  /* Cor do texto: 4,5:1 contra o branco; sobre uma etiqueta retangular, 3:1 contra a cor dela. */
  var cacheTexto = new Map();
  function corTexto(orig, fundo) {
    var k = orig + '|' + (fundo ? fundo.join(',') : '');
    var r = cacheTexto.get(k);
    if (r !== undefined) return r;
    var v = rgba(orig);
    if (!v || !v[3]) r = orig;
    else {
      var bg = fundo || BRANCO, alvo = fundo ? 3 : 4.5;
      var t = legivel(v, bg, alvo);
      r = t === v ? orig : texto(t);
    }
    cacheTexto.set(k, r);
    return r;
  }

  /* ── etiquetas (retângulos opacos) já desenhadas no quadro ─────────────── */
  function registra(ctx, x, y, w, h) {
    var s = dF.get.call(ctx), v = rgba(s);
    if (!v || v[3] < 0.6) return;
    var m = ctx.getTransform();
    if (m.b || m.c) return;
    var x0 = m.a * x + m.e, x1 = m.a * (x + w) + m.e, y0 = m.d * y + m.f, y1 = m.d * (y + h) + m.f;
    var cx = Math.min(x0, x1), cy = Math.min(y0, y1), cw = Math.abs(x1 - x0), ch = Math.abs(y1 - y0);
    var cv = ctx.canvas, lista = ctx.__tcCaixas || (ctx.__tcCaixas = []);
    if (cw * ch >= 0.8 * cv.width * cv.height) { lista.length = 0; return; }   // fundo do gráfico
    lista.push({ x0: cx, y0: cy, x1: cx + cw, y1: cy + ch, cor: sobre(v, BRANCO) });
    if (lista.length > 80) lista.shift();
  }
  function fundoEm(ctx, x, y) {
    var lista = ctx.__tcCaixas;
    if (!lista || !lista.length) return null;
    var m = ctx.getTransform(), b = ctx.textBaseline;
    var dy = (b === 'alphabetic' || b === 'bottom' || b === 'ideographic') ? -3 : (b === 'top' || b === 'hanging' ? 3 : 0);
    var px = m.a * x + m.c * y + m.e, py = m.b * x + m.d * (y + dy) + m.f;
    for (var i = lista.length - 1; i >= 0; i--) {
      var c = lista[i];
      if (px >= c.x0 && px <= c.x1 && py >= c.y0 && py <= c.y1) return c.cor;
    }
    return null;
  }

  function ativo(ctx) { return !ctx.__tcPausa && claro(); }

  function prop(ctx, nome, d, tipo) {
    Object.defineProperty(ctx, nome, {
      configurable: true, enumerable: true,
      get: function () {
        var v = d.get.call(this);
        if (claro()) { var o = inverso[tipo].get(v); if (o !== undefined) return o; }
        return v;
      },
      set: function (v) { d.set.call(this, ativo(this) ? mapeia(v, tipo) : v); }
    });
  }

  function instala(ctx) {
    if (ctx.__tc) return;
    ctx.__tc = true;
    prop(ctx, 'fillStyle', dF, 'f');
    prop(ctx, 'strokeStyle', dS, 's');
    prop(ctx, 'shadowColor', dH, 'h');
    var nFillText = ctx.fillText, nFillRect = ctx.fillRect, nClear = ctx.clearRect, nFill = ctx.fill,
        nBegin = ctx.beginPath, nRect = ctx.rect, nRound = ctx.roundRect;
    ctx.fillText = function (t, x, y) {
      if (!ativo(this)) return nFillText.apply(this, arguments);
      var atual = dF.get.call(this), orig = inverso.f.get(atual);
      if (orig === undefined) orig = atual;
      var cor = corTexto(orig, fundoEm(this, x, y));
      if (cor === atual) return nFillText.apply(this, arguments);
      dF.set.call(this, cor);
      try { return nFillText.apply(this, arguments); } finally { dF.set.call(this, atual); }
    };
    ctx.fillRect = function (x, y, w, h) {
      if (ativo(this)) registra(this, x, y, w, h);
      return nFillRect.apply(this, arguments);
    };
    ctx.clearRect = function (x, y, w, h) {
      var m = this.getTransform();
      if (Math.abs(m.a * w * m.d * h) >= 0.8 * this.canvas.width * this.canvas.height && this.__tcCaixas) this.__tcCaixas.length = 0;
      return nClear.apply(this, arguments);
    };
    ctx.beginPath = function () { this.__tcPath = null; return nBegin.apply(this, arguments); };
    ctx.rect = function (x, y, w, h) {
      this.__tcPath = this.__tcPath === null ? [x, y, w, h] : false;
      return nRect.apply(this, arguments);
    };
    if (nRound) ctx.roundRect = function (x, y, w, h) {
      this.__tcPath = this.__tcPath === null ? [x, y, w, h] : false;
      return nRound.apply(this, arguments);
    };
    ctx.fill = function () {
      var b = this.__tcPath;
      if (b && ativo(this)) registra(this, b[0], b[1], b[2], b[3]);
      return nFill.apply(this, arguments);
    };
  }

  function quer(cv) {
    try { return !!(cv && cv.closest && cv.closest('[data-tema-canvas]')); } catch (e) { return false; }
  }
  HTMLCanvasElement.prototype.getContext = function (tipo) {
    var ctx = nGet.apply(this, arguments);
    if (ctx && tipo === '2d' && !ctx.__tc && quer(this)) instala(ctx);
    return ctx;
  };

  // Troca de tema: as telas redesenham no 'resize' (gráfico do ativo, payoffs, SimFlex)
  var temaAnt = root.getAttribute('data-theme');
  new MutationObserver(function () {
    var t = root.getAttribute('data-theme');
    if (t === temaAnt) return;
    temaAnt = t;
    requestAnimationFrame(function () {
      try { window.dispatchEvent(new Event('resize')); } catch (e) {}
      try { window.dispatchEvent(new CustomEvent('temachange', { detail: { tema: t } })); } catch (e) {}
    });
  }).observe(root, { attributes: true, attributeFilter: ['data-theme'] });

  window.TemaCanvas = {
    /** Pausa a tradução enquanto fn desenha (ex.: pílulas com fundo e texto próprios). */
    semTraducao: function (ctx, fn) {
      ctx.__tcPausa = (ctx.__tcPausa || 0) + 1;
      try { return fn(); } finally { ctx.__tcPausa--; }
    },
    legivel: function (cor, alvo) {
      var v = rgba(cor);
      return v ? texto(legivel(v, BRANCO, alvo || 3)) : cor;
    },
    claro: claro
  };
})();
