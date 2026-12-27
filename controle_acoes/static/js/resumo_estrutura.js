/* Resumo da estrutura: crédito/débito líquido, risco e retorno máximos, ROI e relações risco x retorno.
   Mede o resultado em toda a faixa de preços (de 0 ao infinito), não só na janela do gráfico. */
(function () {
    'use strict';

    function num(v, d) {
        d = d == null ? 2 : d;
        return Number(v || 0).toLocaleString('pt-BR', { minimumFractionDigits: d, maximumFractionDigits: d });
    }
    function brl(v) { return (v < -0.005 ? '-' : '') + 'R$ ' + num(Math.abs(v)); }

    /* legs: pernas; premio: saldo da montagem (+ crédito); resultado(S): payoff no vencimento mais curto */
    function calcular(legs, premio, resultado, spot, multiExp, faixa) {
        var strikes = [];
        legs.forEach(function (l) {
            if (l.type !== 'STOCK' && l.strike > 0 && strikes.indexOf(l.strike) < 0) strikes.push(l.strike);
        });
        strikes.sort(function (a, b) { return a - b; });

        // inclinação do resultado quando o preço sobe sem limite (calls e ativo)
        var inclinacao = legs.reduce(function (acc, l) {
            if (l.type === 'PUT') return acc;
            return acc + (l.side === 'BUY' ? 1 : -1) * l.qty;
        }, 0);

        var topo = Math.max(spot || 0, strikes.length ? strikes[strikes.length - 1] : 0) || 100;
        var xs = [0.000001].concat(strikes);
        var N = 3000;
        for (var i = 1; i <= N; i++) xs.push(topo * 3 * i / N);
        xs.push(topo * 6);
        xs.sort(function (a, b) { return a - b; });
        var ys = xs.map(resultado);

        var melhor = 0, pior = 0;
        ys.forEach(function (y, k) {
            if (y > ys[melhor] + 0.005) melhor = k;
            if (y < ys[pior] - 0.005) pior = k;
        });
        // entre preços com o mesmo resultado, mostra o strike
        function ancora(k) {
            for (var j = 0; j < strikes.length; j++) {
                if (Math.abs(resultado(strikes[j]) - ys[k]) <= 0.005) return strikes[j];
            }
            return xs[k];
        }

        var bes = [];
        for (var p = 1; p < xs.length; p++) {
            var a = ys[p - 1], b = ys[p];
            if (Math.abs(a) < 0.005) a = 0;
            if (Math.abs(b) < 0.005) b = 0;
            if (a * b < 0 || (b === 0 && a !== 0)) {
                var x = xs[p - 1] + (xs[p] - xs[p - 1]) * (0 - a) / (b - a);
                if (!bes.length || Math.abs(x - bes[bes.length - 1]) > 0.01) bes.push(x);
            }
        }

        // pior e melhor resultado com o ativo dentro da faixa provável
        var prov = null;
        if (faixa && faixa.lo > 0 && faixa.hi > faixa.lo) {
            var pts = [faixa.lo, faixa.hi].concat(strikes.filter(function (k) { return k > faixa.lo && k < faixa.hi; }));
            for (var q = 1; q < 600; q++) pts.push(faixa.lo + (faixa.hi - faixa.lo) * q / 600);
            var v = pts.map(resultado);
            prov = { lo: faixa.lo, hi: faixa.hi, min: Math.min.apply(null, v), max: Math.max.apply(null, v) };
        }

        return {
            faixa: prov,
            legs: legs, premio: premio, strikes: strikes, resultado: resultado, multiExp: !!multiExp,
            ganhoIlimitado: inclinacao > 1e-9,
            perdaIlimitada: inclinacao < -1e-9,
            ganhoMax: ys[melhor], sGanho: ancora(melhor),
            perdaMax: ys[pior], sPerda: ancora(pior),
            bes: bes
        };
    }

    /* Se o valor das pernas é "diferença entre exercícios × quantidade", devolve essa conta */
    function difExercicios(valor, strikes) {
        var alvo = Math.abs(valor);
        for (var i = 0; i < strikes.length; i++) {
            for (var j = i + 1; j < strikes.length; j++) {
                var dif = strikes[j] - strikes[i];
                var q = alvo / dif;
                if (q >= 1 && Math.abs(q - Math.round(q)) < 1e-6 && Math.round(q) % 100 === 0) {
                    return '(' + num(strikes[j]) + ' − ' + num(strikes[i]) + ') × ' + num(q, 0);
                }
            }
        }
        return null;
    }

    /* Linha de risco ou retorno: resultado = valor das pernas no preço S ± prêmio líquido */
    function extremo(r, S, total, ehRisco) {
        var magnitude = Math.abs(total);
        var valor = total - r.premio;                      // quanto as pernas valem (ou custam) em S
        var credito = r.premio >= 0;
        var nomePremio = credito ? 'crédito líquido recebido' : 'débito líquido pago';
        var emS = 'com o ativo em R$ ' + num(S < 0.01 ? 0 : S);
        if (Math.abs(valor) < 0.005) {
            return { desc: (credito ? 'Crédito líquido recebido' : 'Débito líquido pago') + ' (pernas sem valor ' + emS + ')',
                     conta: brl(Math.abs(r.premio)), res: brl(magnitude) };
        }
        var temAtivo = r.legs.some(function (l) { return l.type === 'STOCK'; });
        var dif = (temAtivo || r.multiExp) ? null : difExercicios(valor, r.strikes);
        var rotulo = dif ? 'Dif. de exercícios'
            : (r.multiExp ? 'Valor estimado das pernas (B&S)' : 'Valor das pernas no vencimento');
        var parte = dif || brl(Math.abs(valor));
        var p = brl(Math.abs(r.premio));
        // risco: P = valor + prêmio < 0 · retorno: P = valor + prêmio > 0
        var desc, conta;
        if (ehRisco) {
            if (credito) { desc = rotulo + ' − ' + nomePremio; conta = parte + ' − ' + p; }
            else if (valor > 0) { desc = nomePremio + ' − ' + rotulo.toLowerCase(); conta = p + ' − ' + parte; }
            else { desc = rotulo + ' + ' + nomePremio; conta = parte + ' + ' + p; }
        } else {
            if (!credito) { desc = rotulo + ' − ' + nomePremio; conta = parte + ' − ' + p; }
            else if (valor < 0) { desc = nomePremio + ' − ' + rotulo.toLowerCase(); conta = p + ' − ' + parte; }
            else { desc = rotulo + ' + ' + nomePremio; conta = parte + ' + ' + p; }
        }
        desc = desc.charAt(0).toUpperCase() + desc.slice(1);
        return { desc: desc + ' (' + emS + ')', conta: conta, res: brl(magnitude) };
    }

    function pontoEquilibrio(r, x) {
        if (r.multiExp) return { desc: 'Preço em que o resultado zera, estimado por Black-Scholes', conta: 'estimativa numérica' };
        var antes = null, depois = null;
        r.strikes.forEach(function (k) {
            if (k <= x + 1e-9) antes = k;
            else if (depois === null) depois = k;
        });
        // como no livro: parte do exercício em que as pernas não têm valor (resultado = débito/crédito)
        function semValor(k) { return k !== null && Math.abs(r.resultado(k) - r.premio) <= 0.005; }
        var K = semValor(antes) ? antes : semValor(depois) ? depois : antes !== null ? antes : depois;
        if (K === null) return { desc: 'Preço em que o resultado zera', conta: 'preço de compra ajustado pelo saldo' };
        var dx = x - K;
        if (Math.abs(dx) < 0.005) return { desc: 'Exercício em que o resultado zera', conta: num(K) };
        var incl = Math.abs((r.resultado(x) - r.resultado(K)) / dx);      // quantidade líquida no trecho
        var sinal = dx > 0 ? ' + ' : ' − ';
        var oque = semValor(K) ? (r.premio >= 0 ? 'crédito líquido' : 'débito líquido') : 'resultado no exercício';
        return {
            desc: 'Exercício ' + num(K) + sinal + oque + ' ÷ quantidade',
            conta: num(K) + sinal + '(' + num(Math.abs(r.resultado(K))) + ' ÷ ' + num(incl, 0) + ')'
        };
    }

    function renderizar(el, r) {
        if (!el) return;
        if (!r) { el.innerHTML = ''; return; }
        var linhas = [];
        function linha(nome, desc, conta, res, cls) {
            linhas.push('<tr><th scope="row">' + nome + '</th><td data-rot="Como se calcula">' + desc +
                '</td><td data-rot="Conta" class="re-conta">' + conta +
                '</td><td data-rot="Resultado" class="re-res ' + (cls || '') + '">' + res + '</td></tr>');
        }

        r.bes.forEach(function (x, i) {
            var nome = r.bes.length === 1 ? 'Ponto de equilíbrio (PE)'
                : r.bes.length === 2 ? (i ? 'PE para cima' : 'PE para baixo') : 'PE ' + (i + 1);
            var pe = pontoEquilibrio(r, x);
            linha(nome, pe.desc, pe.conta, 'R$ ' + num(x));
        });

        var opcoes = r.legs.filter(function (l) { return l.type !== 'STOCK'; });
        var credito = r.premio >= 0;
        var vendas = opcoes.filter(function (l) { return l.side === 'SELL'; });
        var compras = opcoes.filter(function (l) { return l.side === 'BUY'; });
        function soma(lista) {
            return lista.map(function (l) { return '(' + num(l.premium) + ' × ' + num(l.qty, 0) + ')'; }).join(' + ') || '0,00';
        }
        function grupo(lista) { return lista.length > 1 ? '[' + soma(lista) + ']' : soma(lista); }
        linha(credito ? 'Crédito líquido recebido' : 'Débito líquido pago',
            credito ? 'Prêmios das vendas − prêmios das compras' : 'Prêmios das compras − prêmios das vendas',
            credito ? grupo(vendas) + ' − ' + grupo(compras) : grupo(compras) + ' − ' + grupo(vendas),
            brl(Math.abs(r.premio)), credito ? 'positive' : 'negative');

        var risco = null, retorno = null;
        if (r.perdaIlimitada) {
            linha('Risco máximo', 'A perda cresce sem limite com a alta do ativo', '—', 'Ilimitado', 'negative');
        } else if (r.perdaMax >= -0.005) {
            risco = 0;
            linha('Risco máximo', 'Não há preço com prejuízo (confira os prêmios)', '—', 'R$ 0,00');
        } else {
            risco = -r.perdaMax;
            var a = extremo(r, r.sPerda, r.perdaMax, true);
            linha('Risco máximo', a.desc, a.conta, a.res, 'negative');
        }
        if (r.ganhoIlimitado) {
            linha('Retorno máximo', 'O ganho cresce sem limite com a alta do ativo', '—', 'Ilimitado', 'positive');
        } else if (r.ganhoMax <= 0.005) {
            retorno = 0;
            linha('Retorno máximo', 'Não há preço com lucro', '—', 'R$ 0,00');
        } else {
            retorno = r.ganhoMax;
            var b = extremo(r, r.sGanho, r.ganhoMax, false);
            linha('Retorno máximo', b.desc, b.conta, b.res, 'positive');
        }

        var tem = risco > 0 && retorno > 0;
        var motivo = r.perdaIlimitada ? 'risco ilimitado' : r.ganhoIlimitado ? 'retorno ilimitado' : 'sem risco ou sem retorno';
        function razao(nome, desc, conta, res) {
            linha(nome, desc, tem ? conta() : motivo, tem ? res() : '—');
        }
        razao('ROI máximo', '(Retorno máximo ÷ Risco máximo) × 100',
            function () { return '(' + num(retorno) + ' ÷ ' + num(risco) + ') × 100'; },
            function () { return num(retorno / risco * 100) + '%'; });
        razao('Reward Risk Ratio', '[Retorno máximo ÷ Risco máximo] : 1',
            function () { return '[' + num(retorno) + ' ÷ ' + num(risco) + '] : 1'; },
            function () { return num(retorno / risco) + ' : 1'; });
        razao('Risk Reward Ratio', '[Risco máximo ÷ Retorno máximo] : 1',
            function () { return '[' + num(risco) + ' ÷ ' + num(retorno) + '] : 1'; },
            function () { return num(risco / retorno) + ' : 1'; });

        if (r.faixa) {
            linha('Faixa provável (2 desvios)', 'Pior e melhor resultado com o ativo entre os dois desvios do gráfico',
                'R$ ' + num(r.faixa.lo) + ' a R$ ' + num(r.faixa.hi),
                'pior ' + brl(r.faixa.min) + '<br>melhor ' + brl(r.faixa.max));
        }

        var notas = [];
        if (r.multiExp) notas.push('Vencimentos diferentes: os valores são estimados no vencimento mais curto (Black-Scholes).');
        if (r.legs.some(function (l) { return l.type === 'STOCK'; }))
            notas.push('O crédito/débito considera só as opções; risco e retorno incluem o resultado do ativo.');
        notas.push('Sem custos operacionais e impostos.');

        el.innerHTML = '<h6 class="re-titulo">Cálculo da estrutura</h6><table class="re-tab">' +
            '<thead><tr><th>Item</th><th>Como se calcula</th><th>Conta (R$)</th><th>Resultado</th></tr></thead>' +
            '<tbody>' + linhas.join('') + '</tbody></table><p class="re-nota">' + notas.join(' ') + '</p>';
    }

    /* Faixa de 2σ igual à do gráfico (PayoffStyle) */
    function faixa2s(legs, spot, selicPct, venc) {
        if (!(spot > 0) || !venc || !window.PayoffStyle || !PayoffStyle.volEstrutura) return null;
        var sd = PayoffStyle.volEstrutura(legs, spot, selicPct) * Math.sqrt(Math.max(PayoffStyle.diasUteisAte(venc), 1) / 252);
        return { lo: spot * Math.exp(-2 * sd), hi: spot * Math.exp(2 * sd) };
    }

    /* Probabilidade de resultado positivo (log-normal), em % */
    function pop(resultado, mu, sd) {
        var N = 4000, dz = 12 / N, soma = 0, total = 0;
        for (var i = 0; i < N; i++) {
            var z = -6 + (i + 0.5) * dz, peso = Math.exp(-z * z / 2);
            total += peso;
            if (resultado(Math.exp(mu + sd * z)) > 0) soma += peso;
        }
        return soma / total * 100;
    }

    window.ResumoEstrutura = { calcular: calcular, renderizar: renderizar, faixa2s: faixa2s, pop: pop };
})();
