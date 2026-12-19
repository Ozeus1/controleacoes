/* Painel de orientação por estrutura (telas de Busca de Operações — Comuns e Avançadas).
   Usa os dados de window.GuiaOps (guia_operacoes.js) e acrescenta, por operação:
   riscos específicos, perfil das gregas (calculado), limites de ganho/perda (calculados),
   regras de montagem da busca, explicação das colunas do resultado e manejo.
   Referências gerais: L. McMillan, "Options as a Strategic Investment"; S. Natenberg,
   "Option Volatility & Pricing"; G. Cohen, "The Bible of Options Strategies"; guias técnicos Vol. 2 e 4. */
(function () {
  'use strict';
  var G = window.GuiaOps;
  if (!G) return;
  var esc = G.esc;

  // Operações das telas de busca que usam o card de outra (mesma estrutura, outro nome)
  var ALIAS = { borboleta_delta: 'borboleta', seagull: 'seagull_alta', boi_put: 'put_backspread' };

  // Duas estruturas da busca avançada que não tinham card próprio na Ajuda
  var EXTRA = {
    calendar_spread: {
      cat: 'cat-cal', nome: 'Calendar Spread (mensal → mensal, ATM)', cen: 'lateral', tipo: 'debito', vi: 'baixa',
      cal: true, dcS: 30, dcL: 60, iv: 0.30,
      legs: [{ t: 'C', q: -1, K: 100, p: 3.4 }, { t: 'C', q: 1, K: 100, p: 5.2, long: true }],
      mont: 'Venda de 1 opção ATM do vencimento CURTO + compra de 1 opção do MESMO strike no vencimento LONGO (mesmo tipo). Débito.',
      cenario: 'Ativo andando de lado perto do strike até o vencimento curto. A curta perde valor mais rápido (Theta maior) e a longa preserva valor; ganha também se a VI do vencimento longo subir (Vega positivo).',
      payoff: 'Lucro máximo com o ativo exatamente no strike no vencimento curto; perde (no máximo o débito) se o ativo se afastar muito para qualquer lado.',
      sel: ['Curta: vencimento de 20–45 dias; longa: 1 a 2 meses depois', 'Strike ATM (Δ ≈ 0,50) nos dois vencimentos', 'VI do vencimento longo igual ou abaixo da curta (evitar pagar VI cara na longa)', 'Débito ≤ 25–35% do valor da longa para preservar a relação risco/retorno'],
      man: ['Realizar com 25–50% de lucro sobre o débito', 'Preço sai da barraca (±1 desvio): rolar a curta para o novo strike ATM ou encerrar', 'Encerrar antes do vencimento curto — não deixar a curta ser exercida com a longa ainda viva', 'Queda forte de VI derruba a longa: avaliar saída antecipada']
    },
    diagonal_spread: {
      cat: 'cat-cal', nome: 'Diagonal Spread (CALL)', cen: 'alta', tipo: 'debito', vi: 'baixa',
      cal: true, dcS: 30, dcL: 75, iv: 0.30,
      legs: [{ t: 'C', q: -1, K: 106, p: 1.6 }, { t: 'C', q: 1, K: 100, p: 6.4, long: true }],
      mont: 'Venda de 1 CALL OTM do vencimento CURTO (Δ 0,20–0,35) + compra de 1 CALL ATM/ITM do vencimento LONGO (Δ 0,40–0,55). Débito.',
      cenario: 'Alta moderada e gradual até o strike vendido: a curta derrete e a longa se valoriza. É uma calendar com viés direcional (parente da PMCC).',
      payoff: 'Lucro máximo com o ativo no strike vendido no vencimento curto; perda limitada ao débito se o ativo despencar; ganho limitado se disparar muito acima da curta.',
      sel: ['Curta: 20–45 dias, Δ 0,20–0,35', 'Longa: 2 a 3 meses, Δ 0,40–0,55 (ou ITM, Δ 0,70+, para comportar-se como ação)', 'Débito menor que a diferença entre os strikes + valor extrínseco da curta', 'VI do vencimento longo ≤ VI do curto'],
      man: ['Curta virou pó (≥ 80% do prêmio capturado): recomprar e vender nova curta', 'Ativo acima da curta: rolar a curta para cima/para frente com crédito', 'Ativo caiu abaixo do strike da longa: reavaliar — a longa sustenta a posição, mas o débito pode ser perdido', 'Encerrar tudo antes do vencimento da curta se ela estiver ITM']
    }
  };
  Object.keys(EXTRA).forEach(function (k) { EXTRA[k]._code = k; });

  // ── Riscos específicos de cada estrutura ──────────────────────────────────
  var RISCO = {
    call_seco: 'Perda máxima = 100% do prêmio pago, que acontece com frequência: basta o ativo não passar do strike até o vencimento. Theta negativo crescente nas últimas 3–4 semanas e queda de VI (ex.: após resultado) corroem o prêmio mesmo com o ativo subindo pouco. Alavancagem alta: pequena variação do ativo = grande variação percentual da opção.',
    put_seco: 'Perda máxima = prêmio pago (comum: o ativo não cai abaixo do strike). PUTs costumam ter VI maior (skew), então se compra volatilidade cara; uma alta ou lateralização somada à queda de VI após o evento zera a posição rapidamente. Theta acelera nas semanas finais.',
    trava_alta: 'Perda máxima = débito pago, se o ativo fechar abaixo do strike comprado no vencimento. Ganho limitado à largura − débito. Risco de exercício antecipado da CALL vendida em data-com de dividendos quando ITM. Perto do vencimento com o ativo entre os strikes, o resultado oscila muito (Gamma).',
    trava_alta_credito: 'Perda máxima = largura da trava − crédito recebido, se o ativo fechar abaixo do strike comprado. A relação risco/retorno é desfavorável (arrisca mais do que ganha) e compensada pela probabilidade. Exercício antecipado da PUT vendida ITM pode acontecer; gaps de baixa levam direto à perda máxima.',
    trava_baixa: 'Perda máxima = débito pago se o ativo fechar acima do strike comprado. Ganho limitado à largura − débito. A PUT vendida ITM pode ser exercida antes do vencimento (europeias na B3 não, americanas sim — confira o estilo da série).',
    trava_baixa_credito: 'Perda máxima = largura − crédito, se o ativo subir acima da CALL comprada. Arrisca mais do que ganha (depende da alta probabilidade). Atenção a eventos de alta (resultado, OPA) e ao exercício antecipado da CALL vendida antes de dividendos.',
    trava_credito: 'Ratio de CALLs comprador (vende 1 perto do dinheiro e compra 2 — ou 3 — OTM): o lucro é ILIMITADO na alta forte, mas o pior ponto é o ativo terminar exatamente no strike das CALLs compradas (o "vale"), onde a vendida perde a largura entre os strikes e as compradas ainda valem zero. Na queda, perde só o débito (ou mantém o crédito). Theta negativo se o ativo ficar parado.',
    put_backspread: 'Mais PUTs compradas que vendidas: lucro cresce na queda forte. O pior ponto é o ativo terminar exatamente no strike das PUTs compradas (vale da curva), onde perde a largura entre os strikes ± o débito/crédito. Na alta, perde só o débito (ou mantém o crédito). Theta negativo enquanto o ativo fica parado.',
    seagull_alta: 'A PUT vendida deixa a queda ABERTA: abaixo do strike dela a posição perde como ação comprada (até o ativo ir a zero), menos o crédito. A alta é limitada no strike da CALL vendida. Exige margem pela PUT descoberta.',
    seagull_baixa: 'A CALL vendida deixa a alta ABERTA: acima do strike dela a perda é ilimitada (como venda de ação a descoberto), menos o crédito. O ganho na queda é limitado no strike da PUT vendida. Exige margem e atenção a gaps de alta.',
    adj_call_seagull: 'Quatro pernas: a trava de PUT limita a queda (perda máxima ≈ largura da trava de PUT ± custo) e a trava de CALL limita a alta. Risco principal: custo de execução (4 pernas, spreads bid/ask) e o ativo ficar parado entre as travas, onde o resultado depende só do custo líquido.',
    adj_put_seagull: 'Espelho da Adjusted Call Seagull: perdas e ganhos limitados pelas duas travas. O risco está na execução de 4 pernas e no ativo terminar na região intermediária. Confira a liquidez de cada série antes de enviar.',
    christmas_tree: 'Venda de 1 CALL ITM financiando 3 CALLs OTM escalonadas: se o ativo cair, perde o débito (ou mantém o crédito); a pior região é o ativo subir até perto do primeiro strike comprado, onde a CALL vendida já perde e as compradas ainda não compensam. Lucro crescente só em alta forte. Muitas pernas → custo de execução alto.',
    ladder_call: 'Compra 1 e vende 2 CALLs em strikes crescentes: acima do último strike vendido há UMA CALL descoberta — risco ILIMITADO na alta forte. Na queda perde o débito. Exige margem pela CALL a descoberto.',
    venda_coberta: 'O risco é o da ação: na queda, perde tudo o que a ação cair, amortecido só pelo prêmio recebido. Na alta, o ganho fica travado no strike vendido (custo de oportunidade) e a ação pode ser exercida. Exercício antecipado antes de dividendos se a CALL estiver ITM.',
    venda_put_itm: 'Perda grande se o ativo despencar: abaixo do strike a posição perde como ação comprada (até o strike − prêmio se o ativo for a zero). Exige garantia (dinheiro ou ativos) para a eventual compra no exercício. Ganho limitado ao prêmio.',
    collar: 'Risco limitado nos dois lados: a PUT comprada protege abaixo do strike dela e a CALL vendida limita a alta. Em "risco zero", o strike da PUT + custo ≤ preço da ação garante resultado ≥ 0. Riscos práticos: exercício antecipado da CALL (dividendos), custo de rolagem e o capital empatado na ação.',
    collar_baixa: 'Montado com PUT ITM e CALL ATM: o resultado no vencimento fica travado na faixa entre os strikes. A perda máxima é pequena e conhecida, mas o ganho também. Risco de exercício antecipado da CALL vendida e custo de oportunidade de capital imobilizado.',
    protective_put: 'Perda máxima = (preço da ação − strike da PUT) + prêmio pago. O seguro tem custo: se o ativo não cair, o prêmio é perdido todo mês e reduz a rentabilidade. Theta negativo na PUT.',
    covered_put: 'Venda da ação (a descoberto/aluguel) + venda de PUT: na ALTA a perda é ILIMITADA (ação vendida), amortecida só pelo prêmio. Na queda o ganho para no strike da PUT. Custo do aluguel, risco de recall do aluguel e de dividendos a pagar.',
    strangle_vendido: 'Risco ILIMITADO na alta (CALL descoberta) e muito grande na queda (PUT descoberta, até o strike − crédito). Exige margem alta e cresce com o movimento. Gaps de abertura (resultado, notícias) são o maior perigo. Gamma negativo acelera as perdas perto do vencimento.',
    straddle_vendido: 'Risco ILIMITADO na alta e grande na queda, com zona de lucro estreita (strike ± crédito). Gamma negativo máximo no ATM: qualquer movimento forte perto do vencimento causa perda rápida. Margem elevada.',
    iron_condor: 'Perda máxima = largura da maior trava − crédito recebido, se o ativo sair além de uma das asas. Arrisca mais do que ganha (estratégia de probabilidade). Pin risk perto dos strikes vendidos no vencimento e custo de execução de 4 pernas.',
    iron_butterfly: 'Perda máxima = largura da asa − crédito, se o ativo terminar além de uma das proteções. A zona de lucro é estreita (miolo ± crédito); o lucro máximo só acontece com o ativo exatamente no strike central. 4 pernas: atenção à liquidez.',
    jade_lizard: 'Pela regra de montagem (crédito ≥ largura da trava de CALL), não há risco na alta. O risco está na QUEDA: abaixo do strike da PUT vendida a posição perde como ação comprada, até o ativo ir a zero (menos o crédito). Exige margem pela PUT.',
    jade_lizard_turbo: 'Com 2 travas de CALL por PUT, o crédito é maior, mas a alta só fica sem risco se o crédito ≥ 2× a largura da trava (conferido na busca). A queda continua aberta abaixo da PUT vendida (perda como ação comprada). Risco de execução: 5 pernas.',
    slide_estrutural: '+1 CALL comprada −2 CALLs vendidas: acima do último strike vendido há uma CALL descoberta → risco ILIMITADO na alta forte. Abaixo da comprada perde o débito (ou mantém o crédito). Exige margem e stop em caso de disparada.',
    slide_estrutural_put: '+1 PUT comprada −2 PUTs vendidas: abaixo do último strike vendido há uma PUT descoberta → perda grande na queda forte (até o ativo ir a zero). Na alta perde só o débito (ou mantém o crédito). Exige margem.',
    stock_repair: 'Sobre a ação já comprada: compra 1 CALL e vende 2 CALLs a custo ~zero. Não aumenta o risco de queda (continua o da ação), mas limita a recuperação no strike vendido — acima dele, o ganho fica travado. Se a ação não for mantida, a 2ª CALL vendida fica descoberta (risco ilimitado).',
    straddle_comprado: 'Perda máxima = prêmio total pago, se o ativo terminar exatamente no strike. Precisa de movimento grande (maior que o prêmio) para lucrar. Theta negativo alto e queda de VI depois de eventos (IV crush) são os grandes inimigos.',
    strangle_comprado: 'Mais barato que o straddle, mas precisa de movimento ainda maior: a perda máxima (todo o prêmio) acontece em qualquer preço entre os dois strikes. Theta e queda de VI corroem rapidamente as duas pontas.',
    borboleta: 'Perda máxima = débito pago, se o ativo terminar fora das asas. O lucro máximo só acontece com o ativo no miolo exatamente no vencimento — probabilidade baixa; na prática se realiza parcialmente antes. 3 strikes / 4 contratos: atenção ao spread de execução.',
    borboleta_otm: 'Perda máxima = débito pago (baixo). Lucro alto só se o ativo for até o miolo OTM no vencimento — aposta de alvo, com probabilidade pequena. Se o ativo não se mover, perde quase todo o débito.',
    condor: 'Perda máxima = débito pago, se o ativo sair da faixa entre as asas. O lucro máximo é atingido em toda a faixa entre os strikes centrais. 4 strikes: custo de execução e liquidez nas pontas.',
    broken_wing: 'Sem risco do lado da asa normal (ou só o débito). Do lado da asa QUEBRADA a perda é limitada, mas concentrada: além do strike externo dela o resultado fica no risco máximo (diferença entre as asas ± o preço). Confira a assunção (ponto em que o resultado volta a zero).',
    vaca_travada: '+1 / −2 / +1 CALLs (borboleta com o centro no dinheiro ou acima): perda máxima = débito pago, se o ativo terminar fora das asas. O lucro máximo só acontece com o ativo no strike médio no vencimento; na prática realiza-se parte antes. Atenção ao spread de execução das 4 opções.',
    vaca_tradicional: '+1 / −3 / +2 CALLs (montada no crédito): na queda o crédito fica como lucro. O número de CALLs compradas e vendidas se iguala acima do strike alto, então a perda é LIMITADA, mas a região entre o strike médio e o alto concentra o pior resultado (as 3 vendidas pesam antes das 2 de proteção entrarem). Confira o valor travado acima da asa: pode ser negativo.',
    vaca_revertida: '+1 / −5 / +5 CALLs (crédito): o lucro é ILIMITADO na alta forte, pois sobra 1 CALL comprada líquida. O pior ponto é o ativo terminar no strike das CALLs altas, onde as 5 vendidas perdem e as 5 compradas ainda não valem nada — a perda ali pode ser várias vezes o crédito. Na queda, fica com o crédito.',
    boi_coberto: 'Venda de 1 CALL ITM + compra de 2 ATM + venda de 1 OTM: número igual de CALLs compradas e vendidas, então o risco é LIMITADO nos dois lados. Na queda, perde só o débito (ou fica com o crédito); na alta, o ganho trava acima da CALL OTM vendida. O pior trecho é entre a CALL ITM vendida e as ATM compradas.',
    vaca_put: '+1 / −2 / +1 PUTs (borboleta de baixa): perda máxima = débito pago, se o ativo terminar fora das asas. O lucro máximo exige o ativo no strike médio no vencimento; bom para queda moderada até um alvo. Custo de execução de 4 opções.',
    vaca_alta_put: 'Vende mais PUTs do que compra para financiar a trava: na queda forte abaixo do strike vendido, a PUT descoberta perde como ação comprada (até o ativo ir a zero). Na alta a posição perde só o débito (ou mantém o crédito).',
    strap: '2 CALLs + 1 PUT ATM: custo maior que o straddle, perda máxima = prêmio total se o ativo parar no strike. Lucra mais na alta que na queda. Theta e queda de VI são o principal risco.',
    strip: '1 CALL + 2 PUTs ATM: perda máxima = prêmio total se o ativo parar no strike. Lucra mais na queda. PUTs costumam ter VI maior (custo alto); Theta e IV crush corroem a posição.',
    guts_long: 'Compra CALL e PUT ITM: caro, porque a maior parte do prêmio é intrínseco (que não se perde). Perda máxima = prêmio pago − (K_PUT − K_CALL), se o ativo terminar entre os strikes. Exige capital alto e tem liquidez pior nas ITM.',
    guts_short: 'Venda de CALL e PUT ITM: risco ILIMITADO na alta e grande na queda, como o strangle vendido, mas com exercício quase certo de uma das pontas. Lucro = crédito − (K_PUT − K_CALL). Margem alta; exercício antecipado é provável.',
    strangle_itm: 'Venda de CALL e PUT ITM: o lucro máximo é só a "gordura" (crédito − corredor entre os strikes). Risco ILIMITADO na alta e grande na queda fora do corredor. Exercício de uma das pontas é praticamente certo — exige manejo ativo e margem.',
    box_spread: 'Resultado travado na largura entre os strikes (renda fixa sintética). Riscos: execução de 4 pernas a preço ruim (o ganho é pequeno e some com o spread), exercício antecipado de alguma ponta (séries americanas) e custos de corretagem/emolumentos que comem o retorno.',
    box3: 'Ação + PUT comprada + CALL vendida no mesmo strike: resultado travado (renda fixa sintética). Riscos: exercício antecipado da CALL antes de dividendos, custo de carregar a ação e execução das 3 pontas.',
    box4: 'Arbitragem de juros com 4 pontas: o retorno é pequeno e depende de execução quase perfeita. Exercício antecipado em séries americanas, custos e liquidez das pontas podem transformar o ganho em perda.',
    ratio_spread: 'Compra 1 e vende 2 CALLs: acima do strike vendido sobra 1 CALL descoberta → risco ILIMITADO na alta forte. Lucro máximo no strike vendido. Exige margem e stop.',
    acao_sintetica: 'Compra de CALL + venda de PUT no mesmo strike: comporta-se como ação comprada (perda na queda até o strike − custo se o ativo for a zero; ganho ilimitado na alta). Exige margem pela PUT; não recebe dividendos.',
    short_sintetico: 'Venda de CALL + compra de PUT no mesmo strike: comporta-se como ação vendida — risco ILIMITADO na alta. Exige margem pela CALL descoberta.',
    risk_reversal: 'Compra CALL OTM financiada pela venda de PUT OTM: abaixo do strike da PUT a perda é como ação comprada (até o ativo ir a zero). Entre os strikes o resultado é ~zero; acima da CALL, ganho ilimitado. Margem pela PUT vendida.',
    synthetic_straddle: 'Ação + 2 PUTs ATM: perfil de straddle comprado. Perda máxima ≈ prêmio das PUTs se o ativo parar no strike. Capital alto (ação) e Theta negativo das PUTs.',
    zebra: '2 CALLs ITM compradas + 1 CALL ATM vendida (sem extrínseco): comporta-se como ação comprada com custo menor. Perda máxima = débito (abaixo do strike comprado). Risco de liquidez nas ITM e de exercício antecipado da vendida.',
    synth_strangle: 'Ação + 2 CALLs vendidas: abaixo, risco da ação (amortecido pelos prêmios); acima do segundo strike vendido, uma CALL fica descoberta → risco ILIMITADO na alta forte.',
    fence: 'Trava de baixa com PUTs financiada pela venda de 1 CALL OTM (sem ação): acima do strike da CALL vendida a perda é ILIMITADA (CALL descoberta). Abaixo da PUT vendida, o ganho da trava para de crescer. Exige margem pela CALL. Se você tem a ação em carteira, a CALL fica coberta e o risco vira o da ação.',
    fence_alavancada: 'Vende 1 CALL 2× ITM para pagar N travas de débito com PUT: acima do strike da CALL vendida a perda é ILIMITADA se não houver a ação (ou entrega o papel, se houver). Abaixo do piso da asa das travas o ganho para de crescer. Exige margem pela CALL; o ganho na queda é alavancado pelo número de travas.',
    seagull_alavancada: 'Vende 1 PUT 2× ITM para pagar N travas de débito com CALL: abaixo do strike da PUT vendida a posição perde como ação comprada (até o ativo ir a zero) ou é exercida e compra o papel. Acima do topo da asa das travas o ganho para de crescer. Exige margem pela PUT.',
    broken_wings_short_put: 'BWB de CALL + PUT vendida no strike da asa externa: a PUT vendida deixa a QUEDA aberta (perda como ação comprada abaixo do strike dela, até o ativo ir a zero). Na alta o risco é limitado pela asa externa. Exige margem.',
    broken_wings_short_call: 'BWB de PUT + CALL vendida no strike da asa externa: a CALL vendida deixa a ALTA aberta (risco ilimitado acima do strike dela). Na queda o risco é limitado pela asa externa. Exige margem.',
    monster_slide: 'CALL ITM vendida financiando várias travas de alta: na alta forte as travas compensam a CALL vendida até o limite delas; além disso o resultado depende do número de travas vs. a CALL vendida. Na queda, a CALL vendida vira pó (lucro) e as travas perdem o débito. Muitas pernas: execução e liquidez são o principal risco.',
    strangle_cobertura: 'Compra de CALL e PUT ITM (asa larga): o grosso do prêmio é intrínseco, mas o extrínseco pago é perdido se o ativo ficar entre os strikes. Capital alto empatado e liquidez menor nas ITM.',
    assimetric_wings: 'Vende 3 PUTs ATM em dois vencimentos e compra 1 PUT ITM longa: na queda forte, as PUTs vendidas a mais ficam descobertas → perda grande até o ativo ir a zero. Exige margem alta e manejo dos vencimentos.',
    booster_leao_call: 'Trava de alta mensal + venda de CALL semanal mais OTM: acima do strike da semanal, essa CALL fica descoberta até o vencimento dela → risco na alta forte de curto prazo. Na queda, perde o débito da trava. Manejo semanal obrigatório.',
    booster_leao_put: 'Trava de baixa mensal + venda de PUT semanal OTM: abaixo do strike da semanal, a PUT fica descoberta até o vencimento → perda na queda forte de curto prazo. Na alta, perde o débito da trava.',
    neutral_calendar: 'Perda máxima ≈ débito pago, se o ativo se afastar muito do strike. Gamma da semanal explode nos 2 últimos dias. Queda da VI do vencimento longo reduz o valor da comprada. Não deixe a curta ser exercida com a longa ainda viva.',
    double_calendar: 'Duas calendars (CALL acima e PUT abaixo): perda máxima ≈ débito total se o ativo sair muito da faixa. Mais pernas = mais custo de execução. Sensível à queda de VI do vencimento longo.',
    pmcc: 'CALL longa ITM no lugar da ação + CALL curta OTM vendida: perda máxima ≈ débito se o ativo despencar. Se o ativo disparar acima da curta, o ganho fica limitado e há risco de exercício da curta antes da longa vencer (mitigado pela longa). VI da longa cai → perda.',
    bull_calendar: 'Calendar OTM com viés de alta: perda máxima ≈ débito se o ativo não chegar perto do strike ou passar muito dele. Depende de timing (o ativo precisa chegar ao strike perto do vencimento curto).',
    pmcp: 'PUT longa ITM + PUT curta OTM vendida: perda máxima ≈ débito se o ativo disparar. Na queda forte além da curta o ganho fica limitado. Queda da VI da longa reduz o valor.',
    bear_calendar: 'Calendar OTM de PUT com viés de baixa: perda máxima ≈ débito se o ativo não chegar ao strike ou passar muito dele. Timing é decisivo.',
    double_diagonal: 'Quatro pernas em dois vencimentos: perda máxima ≈ débito (ou risco das asas) se o ativo romper a faixa. Manejo ativo das curtas; queda de VI no longo prazo prejudica.',
    short_call_calendar: 'Calendar VENDIDA (vende a longa, compra a curta): ganha se o ativo se mover muito. Depois que a curta vence, a longa vendida fica DESCOBERTA → risco ilimitado na alta. Encerrar ou recomprar a longa no vencimento curto.',
    straddle_strangle_swap: 'Troca entre straddle e strangle em vencimentos diferentes: o risco é o descasamento — se o ativo se mover forte antes da hora, a perna vendida pode perder mais do que a comprada ganha. Muitos ajustes; execução e VI de cada vencimento importam.',
    bull_straddle_ha: 'Combina straddle e opções de vencimentos diferentes com viés de alta: risco de a perna curta vendida ficar descoberta em movimento forte de curto prazo; Theta e VI do vencimento longo afetam o resultado. Exige manejo no vencimento curto.',
    bear_straddle_ha: 'Espelho do Bull Straddle HA (viés de baixa): risco nas pernas vendidas de curto prazo em movimento forte contrário e sensibilidade à VI do vencimento longo.',
    straddle_ha_dual: 'Dois lados (alta e baixa) em vencimentos diferentes: maior custo de montagem e manejo. Risco de movimento forte de curto prazo contra as pernas vendidas e de queda de VI das compradas.',
    strangle_cobertura_cal: 'Straddle ATM vendido no curto pagando uma PUT ATM longa: a PUT longa limita a perda na queda, mas a CALL vendida fica descoberta na alta (risco ilimitado); a estrutura nunca é montada a débito.',
    straddle_long_put: 'Straddle com PUT longa: proteção na queda pelo vencimento longo; risco nas pernas curtas vendidas em movimento forte e na perda do extrínseco se o ativo ficar parado.',
    calendar_spread: 'Perda máxima ≈ débito pago, se o ativo se afastar muito do strike até o vencimento curto (as duas opções ficam ambas sem valor ou ambas ITM). Queda de VI do vencimento longo reduz o valor da comprada. Não deixe a curta ser exercida com a longa ainda viva.',
    diagonal_spread: 'Perda máxima ≈ débito se o ativo cair muito (a longa perde valor). Se o ativo disparar acima da curta, o ganho fica limitado e a curta pode ser exercida — a longa cobre, mas o resultado cai. Queda de VI do vencimento longo prejudica.'
  };

  // Regras de montagem do motor da busca avançada (rule em _ADV_SPECS)
  var REGRA_TXT = {
    credit: 'só aceita combinações montadas a CRÉDITO (recebe para montar)',
    zero_cost: 'só aceita combinações de custo ~ZERO (pequeno débito ou crédito)',
    low_cost: 'só aceita débito baixo ou crédito',
    jade: 'exige crédito total ≥ largura da trava de CALL (sem risco na alta)',
    box: 'trava de CALL e de PUT nos MESMOS strikes (caixa fechada)',
    bwb: 'asa externa maior que a interna (asa quebrada)',
    synth_strangle: 'a 2ª CALL vendida acima da 1ª, sobre a ação'
  };

  // Glossário das colunas dos resultados (o title da coluna, quando houver, tem prioridade)
  var COLS = {
    'pernas (qtd × série)': 'Cada perna: quantidade com sinal (+ compra, − venda) × ticker da série.',
    'strikes': 'Preço de exercício de cada perna, na ordem das pernas.',
    'deltas': 'Delta de cada perna no momento da busca (sensibilidade ao preço do ativo).',
    'montagem': 'Valor líquido para montar 1 lote: positivo = débito (paga), negativo = crédito (recebe).',
    'lucro máx.': 'Maior resultado possível no vencimento (por ação). "Ilimitado" quando cresce sem teto.',
    'perda máx.': 'Pior resultado possível no vencimento (por ação). "Ilimitada" quando há opção descoberta.',
    'relação': 'Lucro máximo ÷ perda máxima: quanto se ganha para cada R$ 1 arriscado.',
    'breakevens': 'Preços do ativo em que o resultado no vencimento é zero.',
    'último': 'Custo de montagem pelo último negócio de cada perna.',
    'boca': 'Custo de montagem pelo book: compra no ask, venda no bid (preço executável agora).',
    'tickers': 'Séries que compõem a operação.',
    'pop': 'Probabilidade de terminar com lucro no vencimento (log-normal, VI da opção).',
    'ev': 'Valor esperado do resultado (média ponderada pela probabilidade).',
    'vencimento': 'Data de vencimento das opções usadas.',
    'crédito': 'Prêmio líquido recebido na montagem.',
    'débito': 'Prêmio líquido pago na montagem.',
    'custo': 'Valor líquido para montar (débito positivo, crédito negativo).',
    'retorno': 'Lucro máximo sobre o capital empatado no período.',
    'ganho potencial': 'Resultado travado no vencimento sobre o capital empatado.'
  };

  function resolve(op) {
    if (EXTRA[op]) return EXTRA[op];
    var code = ALIAS[op] || op, i, o;
    for (i = 0; i < G.OPS.length; i++) { o = G.OPS[i]; if (G.opCode(o.busca) === code) return o; }
    for (i = 0; i < G.OPS.length; i++) {
      o = G.OPS[i];
      if ((o.alias || []).some(function (a) { return a === code || a === op; })) return o;
    }
    return null;
  }

  // ── Cálculos automáticos (spot normalizado em 100) ─────────────────────────
  // Os desenhos usam spot ≈ 100, mas alguns cards usam strikes reais (ex.: 185): centraliza no meio dos strikes
  function centro(card) {
    var ks = card.legs.filter(function (l) { return l.K; }).map(function (l) { return l.K; });
    if (!ks.length) return 100;
    var mn = Math.min.apply(null, ks), mx = Math.max.apply(null, ks);
    return (mn >= 60 && mx <= 140) ? 100 : (mn + mx) / 2;
  }
  function valor(card, S, sig, dias) {   // valor da carteira hoje, com "dias" já passados
    var v = 0, r = 0.10;
    card.legs.forEach(function (l) {
      if (l.t === 'S') { v += l.q * S; return; }
      var dc = card.cal ? (l.long ? card.dcL : card.dcS) : 30;
      var T = Math.max(dc - dias, 0) / 365;
      v += l.q * G.bsJ(S, l.K, T, r, sig, l.t === 'C');
    });
    return v;
  }
  function gregas(card) {
    var sig = card.iv || 0.30, c = centro(card), u = c / 100;   // u = escala (1 ponto = 1% do spot)
    var d = (valor(card, c + u, sig, 0) - valor(card, c - u, sig, 0)) / 2 / u;
    var g = (valor(card, c + u, sig, 0) - 2 * valor(card, c, sig, 0) + valor(card, c - u, sig, 0)) / u;
    var t = (valor(card, c, sig, 1) - valor(card, c, sig, 0)) / u;
    var v = (valor(card, c, sig + 0.01, 0) - valor(card, c, sig, 0)) / u;
    return { delta: d, gamma: g, theta: t, vega: v };
  }
  function limites(card) {
    var f0 = G.payFn(card), u = centro(card) / 100;
    var f = function (x) { return f0(x * u) / u; };   // mesma escala para qualquer card
    var alto = f(400) - f(300), baixo = f(0.01), base = 0, i, s;
    for (i = 40; i <= 200; i++) { s = f(i); base = Math.max(base, Math.abs(s)); }
    base = base || 1;
    var minV = Infinity, maxV = -Infinity;
    for (i = 1; i <= 300; i++) { s = f(i); minV = Math.min(minV, s); maxV = Math.max(maxV, s); }
    return {
      ganhoIlim: alto > base * 0.02 + 0.01,
      perdaIlim: alto < -(base * 0.02 + 0.01),
      perdaZero: baixo < f(20) - (base * 0.05 + 0.01),   // resultado segue piorando até o ativo ir a zero
      ganhoZero: baixo > f(20) + (base * 0.05 + 0.01),   // resultado segue melhorando até o ativo ir a zero
      minV: minV, maxV: maxV
    };
  }

  function sinal(x, lim) { return x > lim ? 1 : (x < -lim ? -1 : 0); }
  function linhaGrega(nome, s, pos, neg, neu) {
    var cor = s > 0 ? '#34d399' : (s < 0 ? '#f87171' : '#94a3b8');
    var sim = s > 0 ? '+' : (s < 0 ? '−' : '≈ 0');
    return '<li><strong>' + nome + ' <span style="color:' + cor + ';">' + sim + '</span></strong> — ' +
      (s > 0 ? pos : (s < 0 ? neg : neu)) + '</li>';
  }

  // ── Renderização ─────────────────────────────────────────────────────────
  var CFG = null, host = null, abaAtual = 'conceito', opAtual = null;

  function css() {
    if (document.getElementById('guia-painel-css')) return;
    var st = document.createElement('style');
    st.id = 'guia-painel-css';
    st.textContent =
      '.gp-card{margin-top:1rem;background:var(--hover-bg,#1e293b);border:1px solid var(--border-color);border-top:3px solid #6366f1;border-radius:10px;padding:.9rem 1.2rem 1.1rem;}' +
      '.gp-top{display:flex;align-items:flex-end;justify-content:space-between;gap:1rem;flex-wrap:wrap;border-bottom:1px solid var(--border-color);margin-bottom:.8rem;}' +
      '.gp-top h4{margin:0 0 .5rem;font-size:1rem;display:flex;gap:.4rem;align-items:center;flex-wrap:wrap;}' +
      '.gp-tabs{display:flex;gap:1.1rem;flex-wrap:wrap;}' +
      '.gp-tab{padding:.35rem 0;font-size:.85rem;color:var(--text-secondary);cursor:pointer;border-bottom:2px solid transparent;}' +
      '.gp-tab.on{color:#818cf8;border-bottom-color:#818cf8;font-weight:600;}' +
      '.gp-pane{font-size:.86rem;line-height:1.55;color:var(--text-primary);}' +
      '.gp-pane h5{margin:.2rem 0 .5rem;font-size:.95rem;}' +
      '.gp-pane ul{padding-left:1.1rem;margin:.3rem 0 .8rem;}' +
      '.gp-pane li{margin-bottom:.35rem;}' +
      '.gp-pane table{border-collapse:collapse;font-size:.82rem;margin:.3rem 0 .8rem;}' +
      '.gp-pane td,.gp-pane th{border:1px solid var(--border-color);padding:.25rem .55rem;text-align:left;}' +
      '.gp-risco{background:rgba(248,113,113,.08);border:1px solid rgba(248,113,113,.35);border-radius:8px;padding:.6rem .8rem;margin:.3rem 0 .8rem;}' +
      '.gp-grid{display:grid;grid-template-columns:minmax(0,420px) 1fr;gap:1rem;align-items:start;}' +
      '@media (max-width:820px){.gp-grid{grid-template-columns:1fr;}}' +
      '.gp-cv{background:rgba(0,0,0,.15);border:1px solid var(--border-color);border-radius:8px;padding:.3rem;}' +
      '.gp-cv canvas{width:100%;height:auto;display:block;}' +
      '.gp-sub{color:var(--text-secondary);font-size:.78rem;}';
    document.head.appendChild(st);
  }

  function tabs(lista) {
    return '<div class="gp-tabs">' + lista.map(function (t) {
      return '<span class="gp-tab' + (t[0] === abaAtual ? ' on' : '') + '" data-p="' + t[0] + '">' + t[1] + '</span>';
    }).join('') + '</div>';
  }

  function paneConceito(card) {
    return '<div class="gp-grid"><div>' +
      '<div class="gp-cv"><canvas id="gp-cv" width="420" height="150"></canvas></div>' +
      '<div class="gp-sub" style="margin-top:.3rem;">Payoff ilustrativo no vencimento' + (card.cal ? ' curto (perna longa por Black-Scholes)' : '') +
      ' · eixo horizontal = preço do ativo (spot = 100) · linhas amarelas = strikes.</div></div><div>' +
      (card.origem ? '<p class="gp-sub" style="font-style:italic;">' + esc(card.origem) + '</p>' : '') +
      '<h5>🧩 Montagem</h5><p>' + esc(card.mont) + '</p>' +
      (card.payoff ? '<h5>📊 Payoff</h5><p>' + esc(card.payoff) + '</p>' : '') +
      '<h5>💡 Cenário ideal</h5><p>' + esc(card.cenario) + '</p>' +
      (card.regra ? '<h5>📐 Regra crítica</h5><p>' + esc(card.regra) + '</p>' : '') +
      '</div></div>';
  }

  function paneSelecao(card, op) {
    var h = '<h5>🎯 Como escolher as séries (seleção algorítmica)</h5>' + G.ul(card.sel || []);
    var spec = CFG.specs && CFG.specs[op];
    if (spec && spec.legs) {
      h += '<h5>🧮 Pernas que esta busca procura</h5><table><tr><th>Perna</th><th>Operação</th><th>Delta alvo</th></tr>';
      spec.legs.forEach(function (l, i) {
        var tp = l[0] === 'C' ? 'CALL' : (l[0] === 'P' ? 'PUT' : 'Ação');
        var q = l[1], lado = q > 0 ? 'Compra' : 'Venda';
        var dl = l[2] ? (fmt(l[2][0]) + ' a ' + fmt(l[2][1])) : '—';
        h += '<tr><td>' + (i + 1) + '</td><td>' + lado + ' ' + Math.abs(q) + '× ' + tp + '</td><td>' + dl + '</td></tr>';
      });
      h += '</table><ul>';
      if (spec.same) spec.same.forEach(function (p) { h += '<li>Pernas ' + (p[0] + 1) + ' e ' + (p[1] + 1) + ' no <strong>mesmo strike</strong>.</li>'; });
      if (spec.asc) h += '<li>Strikes crescentes nas pernas ' + spec.asc.map(function (i) { return i + 1; }).join(' → ') + '.</li>';
      if (spec.rule && REGRA_TXT[spec.rule]) h += '<li>Regra de montagem: ' + REGRA_TXT[spec.rule] + '.</li>';
      h += '</ul>';
    }
    var vi = card.vi || 'neutra';
    h += '<h5>🌡️ Volatilidade implícita para montar</h5><p>' +
      (vi === 'alta' ? '🔥 <strong>VI alta</strong>: a operação vende prêmio — prefira montar com IV Rank/Percentil elevado (acima de ~50%), quando as opções estão caras.'
        : vi === 'baixa' ? '❄️ <strong>VI baixa</strong>: a operação compra prêmio (vega positivo) — prefira IV Rank/Percentil baixo (abaixo de ~30%) ou VI em ascensão.'
          : '➖ <strong>Indiferente</strong>: estrutura aproximadamente neutra em vega; o regime de VI pesa pouco na escolha.') + '</p>';
    return h;
  }
  function fmt(x) { return String(x).replace('.', ','); }

  function colunas() {
    var res = CFG.resultsSel ? document.querySelector(CFG.resultsSel) : null;
    var ths = res ? res.querySelectorAll('thead th') : [];
    if (!ths.length) {
      return '<p class="gp-sub">Faça uma busca para ver aqui a explicação de cada coluna do resultado desta operação.</p>';
    }
    var vistos = {}, h = '<ul>';
    Array.prototype.forEach.call(ths, function (th) {
      var nome = (th.textContent || '').trim();
      if (!nome || vistos[nome]) return;
      vistos[nome] = 1;
      var expl = th.getAttribute('title') || COLS[nome.toLowerCase()] || '';
      h += '<li><strong>' + esc(nome) + ':</strong> ' + (expl ? esc(expl) : '<span class="gp-sub">(ver o valor ao clicar na linha)</span>') + '</li>';
    });
    return h + '</ul>';
  }

  function paneBusca(card, op) {
    var tit = CFG.titles && CFG.titles[op];
    return '<h5>🔎 O que esta tela procura</h5>' +
      (tit ? '<p>' + esc(tit) + '</p>' : '<p>' + esc(card.mont) + '</p>') +
      '<h5>🎛️ Filtros</h5><ul>' +
      '<li><strong>Ativo:</strong> o subjacente cuja cadeia de opções é varrida (só na hora do clique em Buscar).</li>' +
      '<li><strong>Nº de vencimentos mensais:</strong> quantos vencimentos mensais à frente entram na varredura; cada vencimento gera suas próprias combinações.</li>' +
      '<li><strong>Incluir vencimentos semanais:</strong> acrescenta as séries semanais (W) — mais opções de prazo curto, porém com liquidez menor.</li>' +
      '<li><strong>Usar BRAPI:</strong> usa a cadeia da BRAPI em vez da OpLab (útil se a OpLab estiver fora; preços podem estar defasados).</li>' +
      '<li><strong>Preços executáveis:</strong> compra pelo <em>ask</em>, venda pelo <em>bid</em>; com o pregão fechado, vale o último negócio.</li>' +
      '</ul><h5>📊 Colunas do resultado</h5>' + colunas() +
      '<p class="gp-sub">Clique em qualquer linha para ver o resumo do payoff e abrir em Cálculos de Opções ou na Cadeia de Opções.</p>';
  }

  function paneRisco(card, op) {
    var lim = limites(card), gr = gregas(card);
    var escala = Math.max(Math.abs(gr.delta), 0.05);
    var h = '<h5>⚠️ Riscos desta estrutura</h5><div class="gp-risco">' +
      esc(RISCO[op] || RISCO[ALIAS[op]] || RISCO[G.opCode(card.busca)] || 'Avalie no payoff a região de perda máxima antes de montar.') + '</div>';
    h += '<h5>📏 Limites (calculados do payoff no vencimento)</h5><ul>' +
      '<li><strong>Ganho:</strong> ' + (lim.ganhoIlim ? 'ILIMITADO na alta.' : (lim.ganhoZero ? 'grande na queda (cresce até o ativo ir a zero), limitado na alta.' : 'limitado.')) + '</li>' +
      '<li><strong>Perda:</strong> ' + (lim.perdaIlim ? '<span style="color:#f87171;font-weight:700;">ILIMITADA na alta</span> (há opção vendida sem cobertura acima).'
        : (lim.perdaZero ? '<span style="color:#f87171;font-weight:700;">grande na queda</span> (cresce até o ativo ir a zero).' : 'limitada e conhecida na montagem.')) + '</li>' +
      '<li><strong>Margem:</strong> ' + (lim.perdaIlim || lim.perdaZero ? 'exige garantia na B3 (opção vendida a descoberto ou ação vendida). Simule no CORE antes de montar.'
        : 'a perda limitada reduz a margem exigida; operações a crédito ainda bloqueiam garantia ≈ perda máxima.') + '</li></ul>';
    h += '<h5>🧭 Perfil das gregas (no dinheiro, ilustrativo)</h5><ul>' +
      linhaGrega('Delta', sinal(gr.delta, 0.10), 'ganha com a ALTA do ativo.', 'ganha com a QUEDA do ativo.', 'neutra à direção no ponto de montagem.') +
      linhaGrega('Gamma', sinal(gr.gamma, escala * 0.004), 'movimentos fortes ajudam (o delta cresce a favor).', 'movimentos fortes prejudicam — o risco acelera perto do vencimento.', 'pouco sensível a movimentos bruscos.') +
      linhaGrega('Theta', sinal(gr.theta, 0.004), 'o tempo trabalha A FAVOR (ganha com o passar dos dias).', 'o tempo trabalha CONTRA (perde valor a cada dia).', 'pouco afetada pelo passar do tempo.') +
      linhaGrega('Vega', sinal(gr.vega, 0.01), 'ganha com a ALTA da volatilidade implícita.', 'ganha com a QUEDA da volatilidade implícita (perde se a VI subir).', 'pouco sensível à VI.') +
      '</ul><p class="gp-sub">Sinais calculados por Black-Scholes no exemplo do desenho (spot 100, VI 30%, ~30 dias). Na sua montagem real, confira as gregas no Simulador.</p>';
    h += '<h5>🛑 Riscos operacionais comuns</h5><ul>' +
      '<li><strong>Liquidez:</strong> use ordens limitadas e confira a boca de cada perna; spreads largos destroem o resultado teórico.</li>' +
      '<li><strong>Exercício antecipado:</strong> séries americanas vendidas ITM podem ser exercidas antes do vencimento, principalmente às vésperas de dividendos.</li>' +
      '<li><strong>Pin risk:</strong> com menos de 5 dias e o preço colado num strike vendido, encerre ou role.</li>' +
      '<li><strong>Eventos:</strong> resultados e notícias geram gaps e queda brusca de VI após o evento.</li></ul>';
    return h;
  }

  function paneManejo(card) {
    return '<h5>🔧 Manejo da posição</h5>' + G.ul(card.man || []) +
      '<h5>📋 Checklist antes de enviar</h5><ul>' +
      '<li>Conferir o vencimento e o strike de cada perna (ticker certo, série certa).</li>' +
      '<li>Definir de antemão o alvo de lucro e o ponto de stop/ajuste.</li>' +
      '<li>Executar primeiro a perna mais ilíquida (ou montar como estratégia única, se a corretora permitir).</li>' +
      '<li>Registrar a operação no sistema para acompanhar o resultado e as rolagens.</li></ul>';
  }

  function paneMais(card, op) {
    var code = G.opCode(card.busca) || ALIAS[op] || op;
    return '<ul>' +
      '<li>Card completo, com payoff e regras: <a href="/ajuda-operacoes?op=' + encodeURIComponent(code) + '" style="color:#818cf8;" target="_blank">Ajuda de Operações</a>.</li>' +
      '<li>Monte e teste a estrutura com as séries reais no <a href="/simulacao_opcoes" style="color:#818cf8;" target="_blank">Simulador de Opções</a> (gregas, POP e margem aproximada).</li>' +
      '</ul><h5>📚 Referências</h5><ul>' +
      '<li>L. McMillan — <em>Options as a Strategic Investment</em> (estratégias, ajustes e riscos de cada spread).</li>' +
      '<li>S. Natenberg — <em>Option Volatility &amp; Pricing</em> (gregas, volatilidade e spreads de volatilidade).</li>' +
      '<li>G. Cohen — <em>The Bible of Options Strategies</em> (montagem, cenário e saída de cada estrutura).</li>' +
      '<li>Guias técnicos Vol. 2 e Vol. 4 (deltas de seleção usados nas buscas desta tela).</li></ul>';
  }

  function render() {
    if (!host || !opAtual) return;
    var card = resolve(opAtual);
    if (!card) { host.innerHTML = ''; return; }
    var lista = [['conceito', 'Conceito'], ['selecao', 'Montagem e Seleção'], ['busca', 'Busca e Colunas'],
      ['risco', 'Risco e Gregas'], ['manejo', 'Manejo'], ['mais', 'Saiba Mais']];
    var corpo = abaAtual === 'selecao' ? paneSelecao(card, opAtual)
      : abaAtual === 'busca' ? paneBusca(card, opAtual)
        : abaAtual === 'risco' ? paneRisco(card, opAtual)
          : abaAtual === 'manejo' ? paneManejo(card)
            : abaAtual === 'mais' ? paneMais(card, opAtual)
              : paneConceito(card);
    host.innerHTML = '<div class="gp-card"><div class="gp-top"><h4>📘 ' + esc(card.nome) + ' ' +
      G.badgeCen(card.cen) + ' ' + G.badgeTipo(card.tipo) + ' ' + G.badgeVI(card.vi || 'neutra') + '</h4>' +
      tabs(lista) + '</div><div class="gp-pane">' + corpo + '</div></div>';
    var cv = document.getElementById('gp-cv');
    if (cv) G.draw(cv, card);
  }

  window.GuiaPainel = {
    init: function (cfg) {
      CFG = cfg || {};
      host = document.getElementById(CFG.host);
      if (!host) return;
      css();
      host.addEventListener('click', function (ev) {
        var t = ev.target.closest('.gp-tab');
        if (!t) return;
        abaAtual = t.dataset.p;
        render();
      });
      document.querySelectorAll(CFG.btnSel).forEach(function (b) {
        b.addEventListener('click', function () { opAtual = b.dataset.op; render(); });
      });
      var ativo = document.querySelector(CFG.btnSel + '.active') || document.querySelector(CFG.btnSel);
      opAtual = ativo ? ativo.dataset.op : null;
      // Atualiza a explicação das colunas quando chegam novos resultados
      var res = CFG.resultsSel ? document.querySelector(CFG.resultsSel) : null;
      if (res && window.MutationObserver) {
        new MutationObserver(function () { if (abaAtual === 'busca') render(); })
          .observe(res, { childList: true, subtree: false });
      }
      render();
    },
    resolve: resolve, RISCO: RISCO
  };
})();
