  // CAN SLIM Trades tab: start (installed by canslim desk_package; edit it there, not here)
  var csView = "top";
  var CS_STATE = {BUY: "s-good", SHORT: "s-good", WAIT: "s-warn", NO: "s-mute"};
  function csPx(x){ return isNum(x) ? "$" + Number(x).toLocaleString("en-US", {minimumFractionDigits: 2, maximumFractionDigits: 2}) : "—"; }
  function csFact(k, v){ return '<div><span>' + esc(k) + '</span><b>' + v + '</b></div>'; }
  function csPast(h){
    if (!h || !isNum(h.avg)) return '<span class="note">No past trades to compare with.</span>';
    return '<b class="' + cls(h.avg) + '">' + pp(h.avg) + ' a trade</b> on average over ' + esc(h.n) + ' past trades (' + esc(h.like || h.name) + '). ' + esc(h.win) + '% made money.';
  }
  function csCard(x){
    var pass = x.state !== "NO", h = x.history || {}, short = x.side === "short", ts = x.top_setup;
    var facts = short
      ? csFact("Short between", csPx(x.entry_low) + " – " + csPx(x.entry_high)) + csFact("Stop above", csPx(x.stop)) + csFact("Take profit", csPx(x.target1) + " – " + csPx(x.target2)) + csFact("Relative strength", esc(x.rs))
      : csFact(pass ? "Buy above" : "Buy point", csPx(x.trigger)) + csFact("Volume needed", isNum(x.volume_needed) ? (x.volume_needed / 1e6).toFixed(1) + "M shares" : "—") +
        (pass ? csFact("Stop", csPx(x.stop)) + csFact("Take profit", csPx(x.target1) + " – " + csPx(x.target2)) + csFact("Position size", isNum(x.size_pct) ? esc(x.size_pct) + "% of account" : "—")
              : csFact("From buy point", pp(x.pct_from_pivot)) + csFact("Relative strength", esc(x.rs)));
    return '<article class="panel pick"><div class="row pick-h"><h3>' + (x.rank ? esc(x.rank) + '. ' : '') + tk(x.ticker) + (x.name ? ' <span class="note">' + esc(x.name) + '</span>' : '') + '</h3><span class="num">' + csPx(x.close) + '</span></div>' +
      '<div class="row">' + pill(x.state_text, CS_STATE[x.state]) + pill(short ? "Short" : "Long", "s-mute") + pill("Score " + Math.round(x.score) + " of 100", pass ? "s-info" : "s-mute") + (ts ? pill("Fits a top setup", "s-good") : "") + '</div>' +
      '<p>' + esc(x.why) + '</p><div class="facts">' + facts + '</div>' +
      '<dl class="kv why"><dt>Setup today</dt><dd>' + esc(x.signals) + ' of 10 signals line up. ' + esc(String(x.pattern || "").replace(/^./, function(c){ return c.toUpperCase(); })) + (x.sector ? ", " + esc(x.sector) : "") + '.</dd>' +
      '<dt>Backtest</dt><dd>' + csPast(h) + '</dd>' + (ts ? '<dt>Top setup</dt><dd>' + esc([ts.sector, ts.pattern, ts.when].filter(function(q){ return q && !/^Any /.test(q); }).join(", ")) + ': <b class="' + cls(ts.avg) + '">' + pp(ts.avg) + '</b> over ' + esc(ts.n) + ' trades</dd>' : '') +
      (pass ? '<dt>Wrong if</dt><dd>' + esc(x.wrong_if) + '</dd>' : '') + '</dl>' +
      '<details><summary>Every signal and both test periods</summary>' +
      ((x.marks || []).length ? '<div class="tbl"><table><tbody>' + x.marks.map(function(m){ return '<tr><td>' + pill(m.ok === true ? "Yes" : m.ok === false ? "No" : "Pending", m.ok === true ? "s-good" : m.ok === false ? "s-bad" : "s-mute") + '</td><td>' + esc(m.what) + '</td></tr>'; }).join("") + '</tbody></table></div>' : '') +
      (isNum(h.avg1) ? '<div class="note">2018 to 2022: ' + pp(h.avg1) + ' over ' + esc(h.n1) + ' trades. Since 2023: ' + pp(h.avg2) + ' over ' + esc(h.n2) + '. The true average is likely between ' + pp(h.ci_lo) + ' and ' + pp(h.ci_hi) + '.' + (isNum(h.market_avg) ? ' ' + esc(h.market_name) + ': ' + pp(h.market_avg) + ' over ' + esc(h.market_n) + ' trades.' : '') + '</div>' : '') +
      '<div class="note">Score: half setup today (' + Math.round(x.setup_score) + '), half backtest (' + Math.round(x.history_score) + ').' + (x.next_earnings ? ' Next report about ' + day(x.next_earnings) + '.' : '') + (x.group ? ' Group: ' + esc(x.group) + '.' : '') + '</div></details></article>';
  }
  function csSetups(rows){
    return '<div class="tbl"><table><thead><tr><th>Setup</th><th>When</th><th class="n">Average trade</th><th class="n">Trades</th><th class="n">2018–22</th><th class="n">Since 2023</th></tr></thead><tbody>' + rows.map(function(s){
      return '<tr><td><b>' + esc([s.sector, s.pattern].filter(function(q){ return q && !/^Any /.test(q); }).join(", ")) + '</b></td><td>' + esc(s.when) + '</td><td class="n ' + cls(s.avg) + '">' + pp(s.avg) + '</td><td class="n">' + esc(s.n) + '</td><td class="n">' + pp(s.avg1) + '</td><td class="n">' + pp(s.avg2) + '</td></tr>'; }).join("") + '</tbody></table></div>';
  }
  // Age is worked out when the page opens, and weekends do not count: a Friday scan is still current on Monday morning.
  function csHealth(h){
    var a = Date.parse(h && h.asOf), now = Date.now(), off = 0;
    if (isNaN(a) || (h.failed || []).length) return;
    for (var t = a; t < now; t += 36e5) { var w = new Date(t).getUTCDay(); if (w === 0 || w === 6) off++; }
    h.ageH = (now - a) / 36e5; h.state = h.ageH - off > h.ttlH ? "STALE" : "OK";
  }
  function renderCanslim(){
    var el = document.getElementById("canslim"), d = data.canslim;
    if (!el) return;
    if (!d || !d.market) { el.innerHTML = panel("CAN SLIM Trades", waiting("CAN SLIM scan")); return; }
    csHealth(d.tabHealth);
    var m = d.market, open = Array.prototype.map.call(el.querySelectorAll("details[data-keep][open]"), function(x){ return x.getAttribute("data-keep"); }), out = "";
    var pass = d.trades.filter(function(x){ return x.state !== "NO"; }), shorts = d.trades.filter(function(x){ return x.side === "short"; }).concat(d.short_list || []);
    var list = csView === "top" ? d.trades : csView === "pass" ? pass : csView === "long" ? d.trades.filter(function(x){ return x.side === "long"; }) : shorts;
    out += '<div class="panel"><h2>CAN SLIM Trades · ' + day(d.date) + ' close</h2><p class="lede">' + esc(d.headline) + '</p>' +
      '<div class="row">' + pill("Market: " + m.regime, m.long_allowed ? "s-good" : m.short_allowed ? "s-bad" : "s-warn") + pill(m.long_allowed ? "Longs allowed" : "No new longs", m.long_allowed ? "s-good" : "s-bad") + pill(m.short_allowed ? "Shorts allowed" : "Shorts blocked", m.short_allowed ? "s-good" : "s-mute") + (m.type_name ? pill("S&P 500: " + m.type_name.toLowerCase(), "s-info") : "") + '</div>' +
      '<div class="tbl"><table><thead><tr><th>Index</th><th class="n">Close</th><th class="n">Day</th><th class="n">50-day</th><th class="n">200-day</th><th class="n">Heavy selling days</th></tr></thead><tbody>' + (m.indexes || []).map(function(i){ return '<tr><td>' + esc(i.index) + '</td><td class="n">' + Number(i.close).toLocaleString() + '</td><td class="n ' + cls(i.change_pct) + '">' + pp(i.change_pct, 2) + '</td><td class="n ' + (i.above_50 ? "z-pos" : "z-neg") + '">' + (i.above_50 ? "above" : "below") + '</td><td class="n ' + (i.above_200 ? "z-pos" : "z-neg") + '">' + (i.above_200 ? "above" : "below") + '</td><td class="n">' + esc(i.distribution_days) + '</td></tr>'; }).join("") + '</tbody></table></div>' +
      '<div class="sub" role="group" aria-label="Show">' + [["top","Top 5"],["pass","Passes the rules"],["long","Longs"],["short","Shorts"]].map(function(v){ return '<button type="button" data-csview="' + v[0] + '" aria-pressed="' + (csView === v[0]) + '">' + v[1] + '</button>'; }).join("") + '</div></div>';
    if (csView === "short" && !m.short_allowed && shorts.length) out += '<div class="flag"><b>Watch only.</b> O\'Neil shorts only in a confirmed downtrend, and the market call is ' + esc(String(m.regime).toLowerCase()) + '.</div>';
    out += list.length ? list.map(csCard).join("") : panel("", '<div class="empty">' + (csView === "pass" ? "Nothing passes every rule today. Cash is a position." : "None today.") + '</div>');
    var S = (d.short_test || []).filter(function(r){ return r.n; }), sa = S.filter(function(r){ return r.id === "all"; })[0];
    if (csView === "short" && sa) out += '<details class="panel" data-keep="shorttest" open><summary>How shorts did in our test</summary><p>On average they lost money: <b class="' + cls(sa.avg) + '">' + pp(sa.avg) + ' a trade</b> over ' + Number(sa.n).toLocaleString() + ' setups, even in weak markets. Treat a short as a hedge or a watch name, not a favorite.</p><div class="tbl"><table><thead><tr><th>Shorts taken when</th><th class="n">Average trade</th><th class="n">Trades</th><th class="n">Made money</th></tr></thead><tbody>' + S.map(function(r){ return '<tr><td>' + esc(r.name) + '</td><td class="n ' + cls(r.avg) + '">' + pp(r.avg) + '</td><td class="n">' + Number(r.n).toLocaleString() + '</td><td class="n">' + esc(r.win) + '%</td></tr>'; }).join("") + '</tbody></table></div><div class="note">Sold at the next open, after costs, without borrowing fees. Delisted companies are missing, so real shorts may have done somewhat better.</div></details>';
    if ((d.next || []).length && csView !== "short") out += '<details class="panel" data-keep="next"><summary>Next in line (' + d.next.length + ')</summary><div class="tbl"><table><thead><tr><th>Name</th><th class="n">Score</th><th class="n">Buy point</th><th>Where it stands</th></tr></thead><tbody>' + d.next.map(function(x){ return '<tr><td>' + tk(x.ticker) + '</td><td class="n">' + Math.round(x.score) + '</td><td class="n">' + csPx(x.trigger) + '</td><td>' + esc(x.why) + '</td></tr>'; }).join("") + '</tbody></table></div></details>';
    if ((d.setups_now || []).length) out += '<div class="panel"><h2>What has worked in a market like this</h2>' + csSetups(d.setups_now) + '<div class="note">Best of many setups tried, so expect less than these averages.</div></div>';
    var I = d.ibd || {}, C = I.coverage || {}, miss = C.not_reviewed || [], ag = (I.agreement || [])[1] || {};
    out += '<div class="panel"><h2>IBD check</h2>' +
      (miss.length ? '<div class="flag"><b>' + miss.length + ' show' + (miss.length > 1 ? 's' : '') + ' not reviewed yet:</b> ' + miss.map(function(e){ return day(e.date) + ' ' + esc(e.title); }).join("; ") + '</div>' : '<div class="flag ' + (C.checked ? 'good' : 'info') + '">' + (C.checked ? 'Every recent IBD show is reviewed. Last one: ' + day(I.last_show) + '.' : 'Show list not checked this run. Last show reviewed: ' + day(I.last_show) + '.') + '</div>') +
      '<div class="note">IBD website last checked: ' + (C.site_last ? day(C.site_last) : "never") + '. Extra YouTube videos last checked: ' + (C.youtube_last ? day(C.youtube_last) : "never") + '.</div>' +
      ((I.calls || []).length ? '<div class="tbl"><table><thead><tr><th>Show</th><th>Stock</th><th>IBD said</th><th>Our rules say</th></tr></thead><tbody>' + I.calls.map(function(c){ return '<tr><td>' + day(c.date) + '</td><td>' + tk(c.ticker) + '</td><td>' + esc(c.ibd) + '</td><td>' + esc(c.ours) + '</td></tr>'; }).join("") + '</tbody></table></div>' : '') +
      (isNum(ag.rate_pct) ? '<div class="note">Buy or no-buy agreement with IBD so far: ' + esc(ag.agree) + ' of ' + esc(ag.compared) + ' (' + Math.round(ag.rate_pct) + '%).</div>' : '') + '</div>';
    var K = d.order_check || [], b = d.backtest || {};
    out += '<details class="panel" data-keep="order"><summary>Does the ranking work?</summary>' + (K.length ? '<p>We ranked past breakouts using only what was known at the time. Each month, the top fifth is compared with the bottom fifth.</p><div class="tbl"><table><thead><tr><th>Ranked by</th><th class="n">Top fifth</th><th class="n">Bottom fifth</th><th>Result</th></tr></thead><tbody>' + K.map(function(k){ return '<tr><td>' + esc(k.order) + '</td><td class="n ' + cls(k.top) + '">' + pp(k.top) + '</td><td class="n ' + cls(k.bottom) + '">' + pp(k.bottom) + '</td><td>' + (k.verdict === "helped" ? "Helped" : k.verdict === "hurt" ? "Hurt" : k.gap >= 1 ? "Leaned the right way, not proven" : "No clear difference") + '</td></tr>'; }).join("") + '</tbody></table></div>' : '') +
      '<div class="note">Average trade after costs. Backtest: ' + Number(b.trades || 0).toLocaleString() + ' breakouts, ' + esc(b.from) + ' to ' + esc(b.to) + '; buying every one of them averaged ' + pp(b.avg) + '.</div></details>' +
      '<div class="note">Research and paper trading only. <a href="' + esc(d.dashboard) + '" target="_blank" rel="noopener noreferrer">Open the full CAN SLIM dashboard</a></div>' + src(d.sources);
    el.innerHTML = out;
    open.forEach(function(k){ var x = el.querySelector('details[data-keep="' + k + '"]'); if (x) x.open = true; });
  }
  document.addEventListener("click", function(e){
    var b = e.target.closest("[data-csview]"); if (!b) return;
    csView = b.getAttribute("data-csview"); renderCanslim(); try { healthStrip("canslim"); } catch(x){}
    var n = document.querySelector('[data-csview="' + csView + '"]'); if (n) n.focus({preventScroll: true});
  });
  // CAN SLIM Trades tab: end
