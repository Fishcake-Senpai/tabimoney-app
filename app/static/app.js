/* Gráficos SVG sem dependências + interações leves (ordenar, filtrar, upload).
   Os dados chegam em <script type="application/json" id="data-*">, compatível com a CSP local. */
(function () {
  "use strict";

  const NS = "http://www.w3.org/2000/svg";
  const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const COLORS = () => [css("--s1"), css("--s2"), css("--s3"), css("--s4"), css("--s5")];
  const MONTHS = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];

  // ---------------------------------------------------------------- formatação
  const _nfCache = {};
  const nf = (digits) => _nfCache[digits] || (_nfCache[digits] = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: digits, maximumFractionDigits: digits }));
  const money = (cents) => "R$ " + nf(2).format(cents / 100);
  const moneyShort = (cents) => {
    const v = Math.abs(cents / 100), sign = cents < 0 ? "−" : "";
    if (v >= 1e9) return sign + "R$ " + nf(1).format(v / 1e9) + " bi";
    if (v >= 1e6) return sign + "R$ " + nf(1).format(v / 1e6) + " mi";
    if (v >= 1e3) return sign + "R$ " + nf(v >= 1e5 ? 0 : 1).format(v / 1e3) + " mil";
    return sign + "R$ " + nf(0).format(v);
  };
  const pct = (x, d = 2) => (x > 0.000001 ? "+" : x < -0.000001 ? "−" : "") + nf(d).format(Math.abs(x * 100)) + "%";
  const pctAxis = (x) => (x > 0 ? "+" : x < 0 ? "−" : "") + nf(Math.abs(x) < 0.1 ? 1 : 0).format(Math.abs(x * 100)) + "%";
  const dayLabel = (iso) => iso.slice(8, 10) + "/" + iso.slice(5, 7) + "/" + iso.slice(2, 4);
  const monthLabel = (iso) => MONTHS[+iso.slice(5, 7) - 1] + "/" + iso.slice(2, 4);
  const toTime = (iso) => Date.parse(iso + "T12:00:00");

  const readData = (id) => {
    const node = document.getElementById(id);
    if (!node) return null;
    try { return JSON.parse(node.textContent); } catch (e) { return null; }
  };

  const el = (tag, attrs, parent) => {
    const node = document.createElementNS(NS, tag);
    for (const k in attrs) node.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(node);
    return node;
  };

  // ---------------------------------------------------------------- escalas
  function niceTicks(min, max, count) {
    if (min === max) { min -= 1; max += 1; }
    const span = max - min;
    const step0 = Math.pow(10, Math.floor(Math.log10(span / count)));
    const err = (count / span) * step0;
    const step = step0 * (err <= 0.15 ? 10 : err <= 0.35 ? 5 : err <= 0.75 ? 2 : 1);
    const lo = Math.floor(min / step) * step, hi = Math.ceil(max / step) * step;
    const ticks = [];
    for (let v = lo; v <= hi + step / 2; v += step) ticks.push(+v.toFixed(10));
    return ticks;
  }

  function timeTicks(t0, t1, width) {
    const n = Math.max(2, Math.min(6, Math.floor(width / 110)));
    const out = [];
    for (let i = 0; i < n; i++) out.push(t0 + ((t1 - t0) * i) / (n - 1));
    return out;
  }

  // ---------------------------------------------------------------- tooltip
  let tip;
  function tooltip() {
    if (!tip) {
      tip = document.createElement("div");
      tip.className = "chart-tip";
      tip.setAttribute("role", "status");
      document.body.appendChild(tip);
    }
    return tip;
  }
  const discreet = () => document.documentElement.hasAttribute("data-discreto");
  const mask = (text) => (discreet() && /R\$/.test(text) ? text.replace(/R\$\s?[−-]?[\d.,]+(\s?(mil|mi|bi))?/g, "R$ •••") : text);
  function showTip(evt, title, rows) {
    const t = tooltip();
    t.replaceChildren();
    const head = document.createElement("div");
    head.className = "chart-tip-title";
    head.textContent = title;
    t.appendChild(head);
    rows.forEach((r) => {
      const line = document.createElement("div");
      line.className = "chart-tip-row";
      const key = document.createElement("span");
      if (r.color) {
        const sw = document.createElement("i");
        sw.style.background = r.color;
        key.appendChild(sw);
      }
      key.appendChild(document.createTextNode(r.label));
      const val = document.createElement("b");
      val.textContent = mask(r.value);
      line.append(key, val);
      t.appendChild(line);
    });
    t.classList.add("on");
    const pad = 14, w = t.offsetWidth, h = t.offsetHeight;
    let x = evt.clientX + pad, y = evt.clientY + pad;
    if (x + w > window.innerWidth - 8) x = evt.clientX - w - pad;
    if (y + h > window.innerHeight - 8) y = evt.clientY - h - pad;
    t.style.left = x + "px";
    t.style.top = y + "px";
  }
  const hideTip = () => tip && tip.classList.remove("on");

  // ---------------------------------------------------------------- legenda
  /* Legenda: com mais de uma série, cada item é um botão que liga/desliga a série (fica guardado no container). */
  function legend(container, items) {
    let box = container.parentElement.querySelector(".legend");
    if (!box) {
      box = document.createElement("div");
      box.className = "legend";
      container.parentElement.insertBefore(box, container);
    }
    box.replaceChildren();
    if (items.length < 2) return;
    const hidden = container._hidden || (container._hidden = new Set());
    items.forEach((it) => {
      const item = document.createElement(container._redraw ? "button" : "span");
      const sw = document.createElement("i");
      sw.style.background = it.color;
      if (it.line) sw.className = "line";
      item.append(sw, document.createTextNode(it.label));
      if (container._redraw) {
        item.type = "button";
        item.setAttribute("aria-pressed", hidden.has(it.label) ? "false" : "true");
        item.addEventListener("click", () => {
          if (hidden.has(it.label)) hidden.delete(it.label);
          else if (items.length - hidden.size > 1) hidden.add(it.label);
          container._redraw();
        });
      }
      box.appendChild(item);
    });
  }
  const visible = (container, series) => series.filter((s) => !(container._hidden && container._hidden.has(s.label)));

  // gradiente vertical da cor da série para transparente (área do gráfico herói)
  let gradientSeq = 0;
  function gradient(svg, color) {
    const id = "g" + ++gradientSeq;
    const defs = svg.querySelector("defs") || el("defs", {}, svg);
    const g = el("linearGradient", { id, x1: 0, y1: 0, x2: 0, y2: 1 }, defs);
    el("stop", { offset: "0%", "stop-color": color, "stop-opacity": 0.28 }, g);
    el("stop", { offset: "100%", "stop-color": color, "stop-opacity": 0 }, g);
    return `url(#${id})`;
  }

  function emptyState(container, text) {
    container.replaceChildren();
    const p = document.createElement("div");
    p.className = "chart-empty";
    p.textContent = text;
    container.appendChild(p);
  }

  // ---------------------------------------------------------------- linha / área
  /* series: [{label, color, values:[number|null], area?, stack?}], dates: [iso] */
  function lineChart(container, cfg) {
    const { dates, yFormat, tipFormat, refLine } = cfg;
    legend(container, cfg.series.map((s) => ({ label: s.label, color: s.color, line: !s.area })));
    const series = visible(container, cfg.series);
    if (!dates.length) return emptyState(container, cfg.empty || "Sem dados no período.");
    const W = container.clientWidth || 600, H = cfg.height || 260;
    const m = cfg.limpo ? { t: 12, r: 36, b: 8, l: 2 } : { t: 12, r: cfg.marca ? 36 : 16, b: 26, l: 64 };
    const iw = W - m.l - m.r, ih = H - m.t - m.b;
    // empilhamento
    const stacked = series.some((s) => s.stack);
    const tops = series.map(() => []);
    const bases = series.map(() => []);
    dates.forEach((_, i) => {
      let acc = 0;
      series.forEach((s, k) => {
        const v = s.values[i];
        if (s.stack) { bases[k][i] = acc; acc += v || 0; tops[k][i] = acc; }
        else { bases[k][i] = 0; tops[k][i] = v; }
      });
    });
    let lo = Infinity, hi = -Infinity;
    tops.forEach((arr, k) => arr.forEach((v, i) => {
      if (v == null) return;
      lo = Math.min(lo, v, series[k].area || stacked ? bases[k][i] : v);
      hi = Math.max(hi, v);
    }));
    if (refLine != null) { lo = Math.min(lo, refLine.value); hi = Math.max(hi, refLine.value); }
    if (cfg.zeroBased) lo = Math.min(0, lo);
    if (!isFinite(lo)) return emptyState(container, "Sem dados no período.");
    const pad = (hi - lo) * 0.06 || Math.abs(hi) * 0.05 || 1;
    // série só positiva nunca desenha eixo negativo; sem eixo (limpo), a linha usa a altura toda
    const ticks = cfg.limpo ? [lo - pad, hi + pad] : niceTicks(cfg.zeroBased && lo >= 0 ? 0 : lo >= 0 ? Math.max(0, lo - pad) : lo - pad, hi + pad, 4);
    const y0 = ticks[0], y1 = ticks[ticks.length - 1];
    const times = dates.map(toTime);
    const t0 = times[0], t1 = times[times.length - 1] || t0 + 1;
    const x = (i) => m.l + (t1 === t0 ? iw / 2 : ((times[i] - t0) / (t1 - t0)) * iw);
    const y = (v) => m.t + ih - ((v - y0) / (y1 - y0)) * ih;

    container.replaceChildren();
    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, width: W, height: H, class: "chart-svg", role: "img", "aria-label": cfg.aria || "Gráfico" }, container);
    const grid = el("g", { class: "grid" }, svg);
    (cfg.limpo ? [] : ticks).forEach((v) => {
      el("line", { x1: m.l, x2: W - m.r, y1: y(v), y2: y(v), class: v === 0 && y0 < 0 ? "zero" : "" }, grid);
      el("text", { x: m.l - 10, y: y(v) + 4, "text-anchor": "end", class: "tick" }, grid).textContent = yFormat(v);
    });
    const span = (t1 - t0) / 864e5;
    if (!cfg.limpo) timeTicks(t0, t1, iw).forEach((t) => {
      const iso = new Date(t).toISOString().slice(0, 10);
      const px = m.l + (t1 === t0 ? iw / 2 : ((t - t0) / (t1 - t0)) * iw);
      el("text", { x: px, y: H - 6, "text-anchor": "middle", class: "tick" }, grid).textContent =
        cfg.xFormat ? cfg.xFormat(iso) : span > 120 ? monthLabel(iso) : dayLabel(iso).slice(0, 5);
    });

    const draw = el("g", {}, svg);
    series.forEach((s, k) => {
      let d = "", area = "", started = false, firstI = -1, lastI = -1;
      tops[k].forEach((v, i) => {
        if (v == null) { started = false; return; }
        d += started && cfg.step ? "H" + x(i).toFixed(1) + "V" + y(v).toFixed(1) : (started ? "L" : "M") + x(i).toFixed(1) + "," + y(v).toFixed(1);
        if (firstI < 0) firstI = i;
        lastI = i;
        started = true;
      });
      if (s.area && firstI >= 0) {
        area = d;
        for (let i = lastI; i >= firstI; i--) area += "L" + x(i).toFixed(1) + "," + y(stacked ? bases[k][i] : Math.max(y0, 0)).toFixed(1);
        const fill = stacked ? { fill: s.color, "fill-opacity": 0.2 } : { fill: gradient(svg, s.color) };
        el("path", { d: area + "Z", ...fill, stroke: "none" }, draw);
      }
      el("path", { d, fill: "none", stroke: s.color, "stroke-width": cfg.limpo ? 3 : 2, "stroke-linejoin": "round", "stroke-linecap": "round" }, draw);
      if (lastI >= 0 && dates.length > 1 && cfg.marca) {
        // o boi da marca anda na ponta da linha (o desenho tem 64 de lado e aparece com 24)
        const px = x(lastI) + 6, py = Math.max(0, y(tops[k][lastI]) - 13);
        el("use", { href: "/static/brand/simbolo.svg#simbolo", transform: `translate(${px.toFixed(1)} ${py.toFixed(1)}) scale(0.375)`, class: "ponta-marca" }, draw);
      } else if (lastI >= 0 && dates.length > 1) {
        el("circle", { cx: x(lastI), cy: y(tops[k][lastI]), r: 4, fill: s.color, class: "end-dot" }, draw);
      }
    });
    if (refLine != null) {
      el("line", { x1: m.l, x2: W - m.r, y1: y(refLine.value), y2: y(refLine.value), class: "ref-line" }, draw);
      const label = el("text", { x: W - m.r - 4, y: y(refLine.value) - 6, "text-anchor": "end", class: "ref-label" }, draw);
      label.textContent = refLine.label;
    }

    // dia marcado (linha vertical) e ponto com rótulo
    if (cfg.dayLine && cfg.dayLine.i > 0) {
      const px = x(cfg.dayLine.i);
      el("line", { x1: px, x2: px, y1: m.t, y2: m.t + ih, class: "ref-line" }, draw);
      el("text", { x: px + 6, y: m.t + 8, class: "ref-label" }, draw).textContent = cfg.dayLine.label;
    }
    if (cfg.point && series.length) {
      const i = cfg.point.i, px = x(i), py = y(tops[0][i]);
      el("circle", { cx: px, cy: py, r: 5, fill: cfg.point.color, class: "end-dot" }, draw);
      const side = px > m.l + iw * 0.6 ? "end" : px < m.l + iw * 0.2 ? "start" : "middle";
      const up = py + 44 > m.t + ih;  // embaixo a linha não passa: é o menor valor
      el("text", { x: px, y: up ? py - 28 : py + 24, "text-anchor": side, class: "point-value" }, draw).textContent = mask(cfg.point.value);
      el("text", { x: px, y: up ? py - 13 : py + 39, "text-anchor": side, class: "point-label" }, draw).textContent = cfg.point.label;
    }

    // camada de hover: cruz + pontos + tooltip
    const hover = el("g", { class: "hover", visibility: "hidden" }, svg);
    const cross = el("line", { y1: m.t, y2: m.t + ih, class: "crosshair" }, hover);
    const dots = series.map((s) => el("circle", { r: 4, fill: s.color, class: "end-dot" }, hover));
    const hit = el("rect", { x: m.l, y: m.t, width: iw, height: ih, fill: "transparent" }, svg);
    const move = (evt) => {
      const box = svg.getBoundingClientRect();
      const px = ((evt.clientX - box.left) / box.width) * W;
      const t = t0 + ((px - m.l) / iw) * (t1 - t0);
      let i = 0, best = Infinity;
      for (let j = 0; j < times.length; j++) { const dist = Math.abs(times[j] - t); if (dist < best) { best = dist; i = j; } }
      hover.setAttribute("visibility", "visible");
      cross.setAttribute("x1", x(i)); cross.setAttribute("x2", x(i));
      series.forEach((s, k) => {
        const v = tops[k][i];
        dots[k].setAttribute("visibility", v == null ? "hidden" : "visible");
        if (v != null) { dots[k].setAttribute("cx", x(i)); dots[k].setAttribute("cy", y(v)); }
      });
      const rows = series.map((s) => ({ label: s.label, color: s.color, value: s.values[i] == null ? "—" : (tipFormat || yFormat)(s.values[i]) }));
      if (cfg.tipExtra) rows.push(...cfg.tipExtra(i));
      showTip(evt, cfg.titleFormat ? cfg.titleFormat(dates[i], i) : dayLabel(dates[i]), rows);
    };
    hit.addEventListener("pointermove", move);
    hit.addEventListener("pointerleave", () => { hover.setAttribute("visibility", "hidden"); hideTip(); });
  }

  // ---------------------------------------------------------------- colunas agrupadas (aceita negativos)
  function columnChart(container, cfg) {
    const { labels, yFormat } = cfg;
    legend(container, cfg.series);
    const series = visible(container, cfg.series);
    if (!labels.length) return emptyState(container, cfg.empty || "Sem dados no período.");
    const W = container.clientWidth || 600, H = cfg.height || 240;
    const m = { t: 12, r: 12, b: 26, l: 64 };
    const iw = W - m.l - m.r, ih = H - m.t - m.b;
    let lo = 0, hi = 0;
    series.forEach((s) => s.values.forEach((v) => { if (v != null) { lo = Math.min(lo, v); hi = Math.max(hi, v); } }));
    if (cfg.refLine) { lo = Math.min(lo, cfg.refLine.value); hi = Math.max(hi, cfg.refLine.value); }
    const ticks = niceTicks(lo, hi || 1, 4);
    const y0 = ticks[0], y1 = ticks[ticks.length - 1];
    const y = (v) => m.t + ih - ((v - y0) / (y1 - y0)) * ih;
    const band = iw / labels.length;
    const barW = Math.min(24, (band * 0.7) / series.length);
    const gap = 2;

    container.replaceChildren();
    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, width: W, height: H, class: "chart-svg", role: "img", "aria-label": cfg.aria || "Gráfico" }, container);
    const grid = el("g", { class: "grid" }, svg);
    (cfg.limpo ? [] : ticks).forEach((v) => {
      el("line", { x1: m.l, x2: W - m.r, y1: y(v), y2: y(v), class: v === 0 ? "zero" : "" }, grid);
      el("text", { x: m.l - 10, y: y(v) + 4, "text-anchor": "end", class: "tick" }, grid).textContent = yFormat(v);
    });
    const every = Math.ceil(labels.length / Math.max(2, Math.floor(iw / 56)));
    labels.forEach((lab, i) => {
      if (i % every) return;
      el("text", { x: m.l + band * i + band / 2, y: H - 6, "text-anchor": "middle", class: "tick" }, grid).textContent = cfg.labelFormat ? cfg.labelFormat(lab) : lab;
    });
    const groupW = barW * series.length + gap * (series.length - 1);
    labels.forEach((lab, i) => {
      const gx = m.l + band * i + (band - groupW) / 2;
      const hitRect = el("rect", { x: m.l + band * i, y: m.t, width: band, height: ih, fill: "transparent", class: "col-hit" }, svg);
      series.forEach((s, k) => {
        const v = s.values[i];
        if (v == null || v === 0) return;
        const top = y(Math.max(v, 0)), bottom = y(Math.min(v, 0));
        const h = Math.max(1, bottom - top), bx = gx + k * (barW + gap);
        const r = Math.min(4, h / 2, barW / 2);
        const color = s.colorFor ? s.colorFor(v, i) : s.color;
        // canto arredondado só na ponta do dado; base reta no eixo
        const path = v >= 0
          ? `M${bx},${bottom}V${top + r}Q${bx},${top} ${bx + r},${top}H${bx + barW - r}Q${bx + barW},${top} ${bx + barW},${top + r}V${bottom}Z`
          : `M${bx},${top}V${bottom - r}Q${bx},${bottom} ${bx + r},${bottom}H${bx + barW - r}Q${bx + barW},${bottom} ${bx + barW},${bottom - r}V${top}Z`;
        el("path", { d: path, fill: color, class: "bar" }, svg);
      });
      hitRect.addEventListener("pointermove", (evt) => {
        showTip(evt, cfg.labelFormat ? cfg.labelFormat(lab) : lab, series.map((s) => ({
          label: s.label, color: s.colorFor ? null : s.color, value: s.values[i] == null ? "—" : (cfg.tipFormat || yFormat)(s.values[i]),
        })).concat(cfg.tipExtra ? cfg.tipExtra(i) : []));
      });
      hitRect.addEventListener("pointerleave", hideTip);
      svg.appendChild(hitRect);
    });
    if (cfg.refLine) {
      const ry = y(cfg.refLine.value);
      el("line", { x1: m.l, x2: W - m.r, y1: ry, y2: ry, class: "ref-line", "pointer-events": "none" }, svg);
      el("text", { x: W - m.r - 4, y: ry - 6, "text-anchor": "end", class: "ref-label", "pointer-events": "none" }, svg).textContent = cfg.refLine.label;
    }
  }

  // ---------------------------------------------------------------- seleção de período
  function rangeStart(lastIso, key, firstIso) {
    if (key === "YTD") return lastIso.slice(0, 4) + "-01-01";
    const months = { "1M": 1, "3M": 3, "6M": 6, "12M": 12, "24M": 24, "36M": 36 }[key];
    if (!months) return firstIso;
    // UTC e dia limitado ao fim do mês: 31/out - 1 mês = 30/set, em qualquer fuso.
    const d = new Date(lastIso + "T00:00:00Z"), day = d.getUTCDate();
    d.setUTCDate(1);
    d.setUTCMonth(d.getUTCMonth() - months);
    const lastDay = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 0)).getUTCDate();
    d.setUTCDate(Math.min(day, lastDay));
    return d.toISOString().slice(0, 10);
  }

  function monthlyRange(data, key) {
    if (!data.length || key === "ALL") return data;
    const last = data[data.length - 1].m;
    if (key === "YTD") return data.filter((p) => p.m >= last.slice(0, 4) + "-01");
    const months = { "1M": 1, "3M": 3, "6M": 6, "12M": 12, "24M": 24, "36M": 36 }[key];
    if (!months) return data;
    // Inclui o mês corrente: 12M são 12 meses, mesmo quando há meses sem movimento.
    const start = new Date(last + "-01T00:00:00Z");
    start.setUTCMonth(start.getUTCMonth() - months + 1);
    return data.filter((p) => p.m >= start.toISOString().slice(0, 7));
  }

  /* Período (.seg com data-range) e visão (.seg[data-view], ex.: Total / Por classe) do card do gráfico. */
  function withRange(chartEl, render) {
    const card = chartEl.closest(".card, .chart-block") || chartEl.parentElement;
    const control = card && card.querySelector(".seg:not([data-view])");
    const viewControl = card && card.querySelector(".seg[data-view]");
    let current = control ? (control.querySelector("[aria-pressed=true]") || {}).dataset?.range || "12M" : "ALL";
    let view = viewControl ? (viewControl.querySelector("[aria-pressed=true]") || {}).dataset?.value : null;
    const redraw = () => { render(current, view); if (discreet()) markMoney(chartEl); };
    chartEl._redraw = redraw;
    if (control) {
      control.addEventListener("click", (evt) => {
        const btn = evt.target.closest("button[data-range]");
        if (!btn) return;
        current = btn.dataset.range;
        control.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", b === btn ? "true" : "false"));
        redraw();
      });
    }
    if (viewControl) {
      viewControl.addEventListener("click", (evt) => {
        const btn = evt.target.closest("button[data-value]");
        if (!btn) return;
        view = btn.dataset.value;
        viewControl.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", b === btn ? "true" : "false"));
        chartEl._hidden = new Set();
        redraw();
      });
    }
    let width = chartEl.clientWidth;
    new ResizeObserver(() => { if (Math.abs(chartEl.clientWidth - width) > 4) { width = chartEl.clientWidth; redraw(); } }).observe(chartEl);
    redraw();
  }

  // ---------------------------------------------------------------- gráficos da aplicação
  const charts = {
    "net-worth"(node) {
      const data = readData("data-net-worth") || [];
      const [c1, c2, c3] = COLORS();
      withRange(node, (range, view) => {
        const first = data.length ? data[0].d : "";
        const start = data.length ? rangeStart(data[data.length - 1].d, range, first) : "";
        const rows = data.filter((p) => p.d >= start);
        const byClass = view === "classes" || node.dataset.view === "classes";
        const foot = node.parentElement.querySelector("[data-chart-foot]");
        if (foot && rows.length) {
          const diff = rows[rows.length - 1].nw - rows[0].nw;
          const start = document.createElement("span"), end = document.createElement("span"), gain = document.createElement("b");
          start.append(dayLabel(rows[0].d) + ": " + money(rows[0].nw));
          gain.className = diff > 0 ? "up" : diff < 0 ? "down" : "";
          gain.textContent = (diff > 0 ? "+" : diff < 0 ? "−" : "") + money(Math.abs(diff));
          end.append(gain, " no período");
          foot.replaceChildren(start, end);
          if (discreet()) markMoney(foot);
        }
        lineChart(node, {
          dates: rows.map((p) => p.d), yFormat: moneyShort, tipFormat: money, aria: "Evolução do patrimônio", zeroBased: byClass, marca: !byClass, limpo: !byClass,
          empty: "Importe extratos ou posições para ver a evolução.", height: +node.dataset.height || 260,
          series: !byClass ? [{ label: "Patrimônio", color: c1, values: rows.map((p) => p.nw) }] : [
            { label: "Renda variável", color: c1, values: rows.map((p) => p.eq), area: true, stack: true },
            { label: "Renda fixa", color: c2, values: rows.map((p) => p.fi), area: true, stack: true },
            ...(rows.some((p) => p.pv) ? [{ label: "Previdência", color: COLORS()[3], values: rows.map((p) => p.pv || 0), area: true, stack: true }] : []),
            { label: "Caixa", color: c3, values: rows.map((p) => p.cash), area: true, stack: true },
          ],
          tipExtra: (i) => (byClass ? [
            ...(rows[i].debt ? [{ label: "Cartão (dívida)", value: money(rows[i].debt) }] : []),
            { label: "Total", value: money(rows[i].nw) },
          ] : [
            { label: "Investido", value: money((rows[i].eq || 0) + (rows[i].fi || 0) + (rows[i].pv || 0)) },
            { label: "Caixa", value: money(rows[i].cash || 0) },
          ]),
        });
      });
    },

    upcoming(node) {
      const { days, salary, lowest } = readData("data-upcoming") || { days: [] };
      if (!days.length) return;
      const at = Math.max(0, days.findIndex((p) => p.d === lowest));
      const salaryAt = days.findIndex((p) => p.d === salary);
      withRange(node, () => lineChart(node, {
        dates: days.map((p) => p.d), yFormat: moneyShort, tipFormat: money, aria: "Saldo previsto dia a dia", zeroBased: true, step: true,
        height: +node.dataset.height || 230, series: [{ label: "Saldo previsto", color: css("--s1"), values: days.map((p) => p.v) }],
        xFormat: (iso) => dayLabel(iso).slice(0, 5),
        dayLine: salaryAt > 0 ? { i: salaryAt, label: "Salário" } : null,
        point: { i: at, color: css(days[at].v < 0 ? "--down" : "--s1"), value: money(days[at].v), label: "menor saldo" },
      }));
    },

    "cash-flow"(node) {
      const all = readData("data-cash-flow") || [];
      const data = node.dataset.months ? all.slice(-+node.dataset.months) : all;
      const [c1, c2] = [css("--up"), css("--s5")];
      withRange(node, (range) => {
        const rows = monthlyRange(data, range);
        columnChart(node, {
          height: +node.dataset.height || 240,
          labels: rows.map((r) => r.m), labelFormat: (m) => monthLabel(m + "-01"),
          yFormat: moneyShort, tipFormat: money, aria: "Receitas e despesas por mês",
          empty: "Importe o extrato da conta ou a fatura para ver o fluxo.",
          series: [
            { label: "Receitas", color: c1, values: rows.map((r) => r.in) },
            { label: "Despesas", color: c2, values: rows.map((r) => r.out) },
          ],
          tipExtra: (i) => [{ label: "Saldo", value: money(rows[i].net) }],
        });
      });
    },

    returns(node) {
      const data = readData("data-returns") || { series: [], cdi: [], ibov: [] };
      const [c1, c2, c3] = COLORS();
      const cdi = new Map(data.cdi), ibovDates = data.ibov.map((r) => r[0]), ibovVals = data.ibov.map((r) => r[1]);
      const ibovAt = (d) => { let lo = 0, hi = ibovDates.length - 1, ans = null; while (lo <= hi) { const mid = (lo + hi) >> 1; if (ibovDates[mid] <= d) { ans = ibovVals[mid]; lo = mid + 1; } else hi = mid - 1; } return ans; };
      const cdiDates = data.cdi.map((r) => r[0]);
      withRange(node, (range) => {
        const s = data.series;
        if (!s.length) return lineChart(node, { dates: [], series: [], yFormat: pctAxis, empty: "Sem histórico de cotações ainda. Atualize o mercado." });
        // Período maior que o histórico (ex.: 24M com 1 ano de carteira): carteira e CDI partem do zero no mesmo dia.
        const start = [rangeStart(s[s.length - 1].d, range, s[0].d), s[0].d].sort()[1];
        const rows = s.filter((p) => p.d >= start);
        let acc = 1, cdiAcc = 1, ci = cdiDates.findIndex((d) => d > start);
        if (ci < 0) ci = cdiDates.length;
        const ibov0 = ibovAt(start) || ibovAt(rows.length ? rows[0].d : start);
        const port = [], bench = [], ib = [];
        rows.forEach((p) => {
          if (p.d > start) acc *= 1 + p.r;
          while (ci < cdiDates.length && cdiDates[ci] <= p.d) { cdiAcc *= 1 + cdi.get(cdiDates[ci]) / 100; ci++; }
          port.push(acc - 1);
          bench.push(cdiDates.length ? cdiAcc - 1 : null);
          const iv = ibovAt(p.d);
          ib.push(ibov0 && iv ? iv / ibov0 - 1 : null);
        });
        const series = [{ label: "Carteira", color: c1, values: port }];
        if (bench.some((v) => v != null)) series.push({ label: "CDI", color: c2, values: bench });
        if (ib.some((v) => v != null)) series.push({ label: "Ibovespa", color: c3, values: ib });
        lineChart(node, { dates: rows.map((p) => p.d), series, yFormat: pctAxis, tipFormat: (v) => pct(v), aria: "Rentabilidade acumulada" });
      });
    },

    "invested-total"(node) {
      const data = readData("data-invested-total") || [];
      const [c1, c2, , c4] = COLORS();
      withRange(node, (range) => {
        const start = data.length ? rangeStart(data[data.length - 1].d, range, data[0].d) : "";
        const rows = data.filter((p) => p.d >= start);
        lineChart(node, {
          dates: rows.map((p) => p.d), yFormat: moneyShort, tipFormat: money, aria: "Evolução dos investimentos",
          empty: "Sem histórico de investimentos ainda.",
          series: [{ label: "Investido", color: c1, values: rows.map((p) => p.eq + p.fi + p.pv), area: true }],
          tipExtra: (i) => [
            { label: "Ações e FIIs", color: c1, value: money(rows[i].eq) },
            { label: "Renda fixa", color: c2, value: money(rows[i].fi) },
            ...(rows[i].pv ? [{ label: "Previdência", color: c4, value: money(rows[i].pv) }] : []),
          ],
        });
      });
    },

    "invested"(node) {
      const data = readData("data-invested") || [];
      const [c1, c2] = COLORS();
      withRange(node, (range) => {
        const start = data.length ? rangeStart(data[data.length - 1].d, range, data[0].d) : "";
        const rows = data.filter((p) => p.d >= start);
        lineChart(node, {
          dates: rows.map((p) => p.d), yFormat: moneyShort, tipFormat: money, zeroBased: true, aria: "Valor de mercado e capital aplicado",
          series: [
            { label: "Valor de mercado", color: c1, values: rows.map((p) => p.eq), area: true },
            { label: "Capital aplicado", color: c2, values: rows.map((p) => p.cap) },
          ],
          tipExtra: (i) => [{ label: "Resultado", value: money(rows[i].eq - rows[i].cap) }],
        });
      });
    },

    quarters(node) {
      const data = readData("data-quarters") || [];
      const [c1, c2] = COLORS();
      withRange(node, () => columnChart(node, {
        labels: data.map((r) => r.m), yFormat: moneyShort, tipFormat: money, aria: "Receita e lucro por trimestre",
        empty: "Sem demonstrações da CVM para esta empresa.",
        series: [
          ...(data.some((r) => r.revenue != null) ? [{ label: "Receita", color: c1, values: data.map((r) => r.revenue) }] : []),
          { label: "Lucro líquido", color: c2, values: data.map((r) => r.net_income) },
        ],
      }));
    },

    income(node) {
      const data = readData("data-income") || [];
      const [c1, c2] = COLORS();
      withRange(node, (range) => {
        const rows = monthlyRange(data, range);
        columnChart(node, {
          labels: rows.map((r) => r.m), labelFormat: (m) => monthLabel(m + "-01"),
          yFormat: moneyShort, tipFormat: money, aria: "Proventos e rendimento do CDI por mês",
          empty: "Sem proventos ou saldo rendendo no período.",
          series: [
            { label: "Proventos", color: c1, values: rows.map((r) => r.prov) },
            { label: "Rendimento CDI", color: c2, values: rows.map((r) => r.cdi) },
          ],
          tipExtra: (i) => [{ label: "Total", value: money(rows[i].prov + rows[i].cdi) }],
        });
      });
    },

    pension(node) {
      const data = readData("data-pension") || [];
      const [c1, c2] = COLORS();
      withRange(node, (range) => {
        const start = data.length ? rangeStart(data[data.length - 1].d, range, data[0].d) : "";
        const rows = data.filter((p) => p.d >= start);
        const series = [{ label: "Saldo", color: c1, values: rows.map((p) => p.eq), area: true }];
        if (rows.some((p) => p.cap != null)) series.push({ label: "Contribuído", color: c2, values: rows.map((p) => p.cap) });
        lineChart(node, {
          dates: rows.map((p) => p.d), yFormat: moneyShort, tipFormat: money, zeroBased: true, aria: "Saldo da previdência",
          empty: "Lance dois ou mais extratos para ver a evolução.", series,
          tipExtra: (i) => (rows[i].cap != null ? [{ label: "Rendimento", value: money(rows[i].eq - rows[i].cap) }] : []),
        });
      });
    },

    monthly(node) {
      const data = readData("data-monthly") || [];
      const [c1, c2] = COLORS();
      withRange(node, (range) => {
        const rows = monthlyRange(data, range);
        const series = [{ label: "Carteira", color: c1, values: rows.map((r) => r.r) }];
        if (rows.some((r) => r.cdi != null)) series.push({ label: "CDI", color: c2, values: rows.map((r) => r.cdi) });
        columnChart(node, {
          labels: rows.map((r) => r.m), labelFormat: (m) => monthLabel(m + "-01"), yFormat: pctAxis, tipFormat: (v) => pct(v),
          series, aria: "Rentabilidade mensal", empty: "Sem meses completos ainda.",
        });
      });
    },

    "category-monthly"(node) {
      const data = readData("data-category");
      if (!data) return;
      const [c1, c2] = COLORS();
      withRange(node, (range) => {
        const rows = monthlyRange(data.months, range);
        columnChart(node, {
          labels: rows.map((r) => r.m), labelFormat: (m) => monthLabel(m + "-01"),
          yFormat: moneyShort, tipFormat: money, aria: "Gasto da categoria por mês", height: 320,
          series: [{ label: "Gasto", color: c2, values: rows.map((r) => r.v), colorFor: (v, i) => (rows[i].m === data.current ? c1 : c2) }],
          refLine: data.avg > 0 ? { value: data.avg, label: "Média 12M " + moneyShort(data.avg) } : null,
          tipExtra: (i) => [
            ...(rows[i].m === data.current ? [{ label: "Mês corrente", value: "incompleto" }] : []),
            ...(data.avg > 0 ? [{ label: "vs média 12M", value: pct(rows[i].v / data.avg - 1, 0) }] : []),
          ],
        });
      });
    },

    "category-pace"(node) {
      const data = readData("data-category");
      if (!data) return;
      const p = data.pace, [c1, c2, , , c5] = COLORS();
      const dates = Array.from({ length: p.days }, (_, i) => p.month + "-" + String(i + 1).padStart(2, "0"));
      const series = [{ label: "Este mês", color: c1, values: p.current, area: true }];
      if (p.previous.length) series.push({ label: "Mês passado", color: c2, values: p.previous });
      if (p.average.length) series.push({ label: "Média 3 meses", color: c5, values: p.average });
      withRange(node, () => lineChart(node, {
        dates, series, yFormat: moneyShort, tipFormat: money, zeroBased: true, aria: "Gasto acumulado no mês",
        xFormat: (iso) => "dia " + +iso.slice(8, 10), titleFormat: (iso) => "Dia " + +iso.slice(8, 10),
      }));
    },

    "category-weekday"(node) {
      const data = readData("data-category");
      if (!data) return;
      const w = data.weekday, [, , c3] = COLORS();
      withRange(node, () => columnChart(node, {
        labels: w.labels, yFormat: moneyShort, tipFormat: money, aria: "Gasto por dia da semana",
        series: [{ label: "Gasto", color: c3, values: w.values }],
        tipExtra: (i) => [
          { label: "Compras", value: String(w.counts[i]) },
          { label: "Ticket médio", value: w.counts[i] ? money(Math.round(w.values[i] / w.counts[i])) : "—" },
        ],
      }));
    },

    price(node) {
      const data = readData("data-price") || { prices: [] };
      const [c1] = COLORS();
      withRange(node, (range) => {
        const p = data.prices;
        const start = p.length ? rangeStart(p[p.length - 1].d, range, p[0].d) : "";
        const rows = p.filter((r) => r.d >= start);
        lineChart(node, {
          dates: rows.map((r) => r.d), yFormat: (v) => "R$ " + nf(v >= 10000 ? 0 : 2).format(v / 100), tipFormat: money, aria: "Preço de fechamento",
          series: [{ label: "Fechamento", color: c1, values: rows.map((r) => r.v), area: true }],
          refLine: data.avg ? { value: data.avg, label: "Preço médio " + money(data.avg) } : null,
          empty: "Sem cotações. Use “Atualizar mercado”.",
        });
      });
    },
  };

  // ---------------------------------------------------------------- barras horizontais (larguras via CSSOM)
  function bars() {
    document.querySelectorAll("[data-left]").forEach((node) => {
      node.style.left = Math.max(0, Math.min(100, parseFloat(node.dataset.left) || 0)) + "%";
    });
    document.querySelectorAll("[data-w]").forEach((node) => {
      node.style.width = Math.max(0.5, Math.min(100, parseFloat(node.dataset.w) || 0)) + "%";
    });
  }

  // ---------------------------------------------------------------- tabelas: ordenar e filtrar
  function sortable() {
    document.querySelectorAll("table[data-sortable]").forEach((table) => {
      const heads = table.querySelectorAll("th[data-sort]");
      heads.forEach((th, index) => {
        th.tabIndex = 0;
        const run = () => {
          const col = Array.from(th.parentElement.children).indexOf(th);
          const numeric = th.dataset.sort === "num";
          const dir = th.getAttribute("aria-sort") === "descending" ? 1 : -1;
          heads.forEach((h) => h.removeAttribute("aria-sort"));
          th.setAttribute("aria-sort", dir === 1 ? "ascending" : "descending");
          const body = table.tBodies[0];
          Array.from(body.rows)
            .sort((a, b) => {
              const va = a.cells[col].dataset.v ?? a.cells[col].textContent.trim();
              const vb = b.cells[col].dataset.v ?? b.cells[col].textContent.trim();
              if (numeric) {
                const na = va === "" ? -Infinity : parseFloat(va), nb = vb === "" ? -Infinity : parseFloat(vb);
                return (na - nb) * dir;
              }
              return va.localeCompare(vb, "pt-BR") * dir;
            })
            .forEach((row) => body.appendChild(row));
        };
        th.addEventListener("click", run);
        th.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); run(); } });
        void index;
      });
    });
    /* Busca e filtro sem recarregar: numa tabela, filtra as linhas; numa lista (data-rows), filtra os [data-row] e
       esconde o cabeçalho de dia que ficou sem nenhum. */
    document.querySelectorAll("input[data-filter]").forEach((input) => {
      const target = document.getElementById(input.dataset.filter);
      const select = document.querySelector(`select[data-filter-for="${input.dataset.filter}"]`);
      if (!target) return;
      const items = () => (target.tBodies ? Array.from(target.tBodies[0].rows) : Array.from(target.querySelectorAll("[data-row]")));
      const apply = () => {
        const q = input.value.trim().toLowerCase();
        const cat = select ? select.value : "";
        let shown = 0;
        items().forEach((row) => {
          const ok = (!q || row.textContent.toLowerCase().includes(q)) && (!cat || row.dataset.cat === cat);
          row.hidden = !ok;
          if (ok) shown++;
        });
        target.querySelectorAll("[data-day]").forEach((head) => {
          (head.closest(".day-group") || head).hidden = !target.querySelector(`[data-row][data-in="${head.dataset.day}"]:not([hidden])`);
        });
        const counter = document.querySelector(`[data-count-for="${input.dataset.filter}"]`);
        if (counter) counter.textContent = shown === 1 ? "1 lançamento" : shown + " lançamentos";
      };
      input.addEventListener("input", apply);
      if (select) select.addEventListener("change", apply);
    });
  }

  // ---------------------------------------------------------------- upload
  function dropzone() {
    document.querySelectorAll(".dropzone").forEach((zone) => {
      const input = zone.querySelector("input[type=file]");
      const list = zone.querySelector(".dropzone-files");
      const submit = zone.closest("form").querySelector("button[type=submit]");
      const render = () => {
        list.replaceChildren();
        Array.from(input.files).forEach((f) => {
          const li = document.createElement("li");
          li.textContent = f.name;
          list.appendChild(li);
        });
        zone.classList.toggle("has-files", input.files.length > 0);
        if (submit) submit.disabled = input.files.length === 0;
      };
      ["dragenter", "dragover"].forEach((t) => zone.addEventListener(t, (e) => { e.preventDefault(); zone.classList.add("drag"); }));
      ["dragleave", "drop"].forEach((t) => zone.addEventListener(t, (e) => { e.preventDefault(); zone.classList.remove("drag"); }));
      zone.addEventListener("drop", (e) => { input.files = e.dataTransfer.files; render(); });
      input.addEventListener("change", render);
      render();
    });
  }

  // ---------------------------------------------------------------- copiar (Configurações › Conectar à IA)
  function copyButtons() {
    document.querySelectorAll("button[data-copy]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const source = document.getElementById(btn.dataset.copy);
        if (!source) return;
        const text = source.value !== undefined ? source.value : source.textContent;
        try {
          await navigator.clipboard.writeText(text);
        } catch (e) {
          // sem permissão da área de transferência: copia por um campo temporário (o valor pode estar num <b>)
          const temp = document.createElement("textarea");
          temp.value = text;
          temp.setAttribute("readonly", "");
          temp.className = "copy-temp";
          document.body.appendChild(temp);
          temp.select();
          document.execCommand("copy");
          temp.remove();
        }
        const label = btn.dataset.label || btn.textContent;
        btn.dataset.label = label;
        btn.textContent = "Copiado";
        setTimeout(() => { btn.textContent = label; }, 1500);
      });
    });
  }

  // ---------------------------------------------------------------- Configurações: seções, modais, ajuda
  function settingsSections() {
    const root = document.querySelector("[data-settings]");
    if (!root) return;
    const sections = Array.from(root.querySelectorAll(".set-section"));
    const links = Array.from(root.querySelectorAll(".set-nav a"));
    const show = () => {
      const wanted = decodeURIComponent(location.hash.slice(1));
      const target = sections.find((s) => s.id === wanted) || sections[0];
      sections.forEach((s) => { s.hidden = s !== target; });
      links.forEach((a) => {
        if (a.hash === "#" + target.id) a.setAttribute("aria-current", "page");
        else a.removeAttribute("aria-current");
      });
    };
    root.classList.add("js");
    show();
    window.addEventListener("hashchange", show);
  }

  function dialogs() {
    document.addEventListener("click", (evt) => {
      const opener = evt.target.closest("[data-dialog]");
      if (opener) {
        const dialog = document.getElementById(opener.dataset.dialog);
        if (dialog && !dialog.open) { evt.preventDefault(); dialog.showModal(); }
        return;
      }
      const closer = evt.target.closest("[data-close]");
      if (closer) { closer.closest("dialog").close(); return; }
      // clique no fundo escuro fecha
      if (evt.target.tagName === "DIALOG" && (evt.target.classList.contains("modal") || evt.target.classList.contains("drawer"))) evt.target.close();
    });
    // o menu Adicionar leva a um #dlg-... : se a tela já é a aberta, abre o formulário sem recarregar
    document.addEventListener("click", (evt) => {
      const link = evt.target.closest('a[href*="#dlg-"]');
      if (!link || link.pathname !== location.pathname) return;
      const dialog = document.getElementById(link.hash.slice(1));
      if (!dialog || dialog.tagName !== "DIALOG") return;
      evt.preventDefault();
      const pop = link.closest("[popover]");
      if (pop) pop.hidePopover();
      if (!dialog.open) dialog.showModal();
    });
    // abrir um painel pelo endereço (#dlg-...): links de outras telas levam direto ao detalhe
    const fromHash = location.hash && document.getElementById(location.hash.slice(1));
    if (fromHash && fromHash.tagName === "DIALOG" && !fromHash.open) fromHash.showModal();
  }

  /* O popover nativo abre centralizado; aqui ele vai para perto do botão que o abriu, sem sair da tela.
     data-align="end" alinha pela direita do botão (menu Adicionar e "Mais"). */
  function hints() {
    document.querySelectorAll("[popover]").forEach((pop) => {
      pop.addEventListener("toggle", (evt) => {
        const trigger = document.querySelector(`[popovertarget="${pop.id}"]`);
        if (trigger) trigger.setAttribute("aria-expanded", evt.newState === "open" ? "true" : "false");
        if (evt.newState !== "open" || !trigger) return;
        const r = trigger.getBoundingClientRect();
        const w = pop.offsetWidth, h = pop.offsetHeight, gap = 8;
        const wanted = pop.dataset.align === "end" ? r.right - w : r.left + r.width / 2 - w / 2;
        const left = Math.min(Math.max(12, wanted), window.innerWidth - w - 12);
        let top = r.bottom + gap;
        if (top + h > window.innerHeight - 12) top = Math.max(12, r.top - h - gap);
        pop.style.left = left + "px";
        pop.style.top = top + "px";
      });
    });
  }

  // ---------------------------------------------------------------- preferências de interface (ver boot.js)
  const store = (key, value, session) => {
    try { (session ? sessionStorage : localStorage).setItem("tabimoney." + key, value); } catch (e) { /* sem storage */ }
  };
  function discreetToggle() {
    const root = document.documentElement;
    const label = (on) => document.querySelectorAll("[data-discreet-toggle]").forEach((b) => {
      b.setAttribute("aria-pressed", on ? "true" : "false");
      b.setAttribute("aria-label", on ? "Mostrar valores" : "Esconder valores");
      b.title = on ? "Mostrar valores" : "Esconder valores";
    });
    label(discreet());
    document.querySelectorAll("[data-discreet-toggle]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const on = !discreet();
        if (on) markMoney();
        root.toggleAttribute("data-discreto", on);
        store("discreto", on ? "1" : "0");
        store("discreto", on ? "1" : "0", true);
        label(on);
      });
    });
  }
  function navToggle() {
    const root = document.documentElement;
    document.querySelectorAll("[data-nav-toggle]").forEach((btn) => {
      const sync = () => btn.setAttribute("aria-label", root.dataset.nav === "mini" ? "Abrir o menu" : "Recolher o menu");
      sync();
      btn.addEventListener("click", () => {
        const mini = root.dataset.nav !== "mini";
        if (mini) root.dataset.nav = "mini"; else root.removeAttribute("data-nav");
        store("menu", mini ? "mini" : "full");
        sync();
        window.dispatchEvent(new Event("resize"));
      });
    });
  }

  /* Modo discreto: todo valor em reais ganha a classe .money (borrada pelo CSS). Os templates marcam os números
     principais; aqui o resto é achado pelo texto "R$", inclusive nos rótulos dos gráficos. */
  const MONEY = /[−+-]?R\$\s?[−-]?[\d.,]+(?:\s?(?:mil|mi|bi))?/g;
  function markMoney(root) {
    const scope = root || document.getElementById("conteudo") || document.body;
    const walker = document.createTreeWalker(scope, NodeFilter.SHOW_TEXT, {
      acceptNode: (node) => (node.nodeValue.includes("R$") && !node.parentElement.closest(".money, script, style, textarea, option, title")
        ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT),
    });
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    nodes.forEach((node) => {
      const parent = node.parentElement;
      if (parent.namespaceURI === NS) { parent.classList.add("money"); return; }
      if (parent.childNodes.length === 1 && node.nodeValue.trim().replace(MONEY, "").trim().length <= 1) { parent.classList.add("money"); return; }
      const frag = document.createDocumentFragment();
      let last = 0;
      node.nodeValue.replace(MONEY, (match, offset) => {
        if (offset > last) frag.appendChild(document.createTextNode(node.nodeValue.slice(last, offset)));
        const span = document.createElement("span");
        span.className = "money";
        span.textContent = match;
        frag.appendChild(span);
        last = offset + match.length;
        return match;
      });
      if (last < node.nodeValue.length) frag.appendChild(document.createTextNode(node.nodeValue.slice(last)));
      parent.replaceChild(frag, node);
    });
    document.querySelectorAll("input[inputmode=decimal]").forEach((input) => input.classList.add("money"));
  }

  // ---------------------------------------------------------------- avisos: somem sozinhos (erro fica até clicar)
  function toasts() {
    document.querySelectorAll(".flash-stack .flash").forEach((flash, i) => {
      const leave = () => { flash.classList.add("is-leaving"); setTimeout(() => flash.remove(), 320); };
      flash.addEventListener("click", leave);
      if (!flash.classList.contains("flash-error")) setTimeout(leave, 6000 + i * 800);
    });
  }

  // ---------------------------------------------------------------- Lançamentos: um painel só, preenchido pela linha
  function txDrawer() {
    const dialog = document.getElementById("dlg-tx");
    if (!dialog) return;
    const $ = (sel) => dialog.querySelector(sel);
    const csrf = dialog.querySelector('input[name="csrf_token"]')?.value || "";
    const back = dialog.querySelector('input[name="back"]')?.value || "/contas/lancamentos";
    const renderAttachments = (txId, raw) => {
      const list = $("[data-tx-att-list]");
      const form = $("[data-tx-att-form]");
      if (!list || !form) return;
      form.action = "/contas/lancamentos/" + txId + "/comprovantes";
      list.replaceChildren();
      let items = [];
      try { items = JSON.parse(raw || "[]"); } catch (e) { items = []; }
      if (!items.length) {
        const empty = document.createElement("p");
        empty.className = "muted";
        empty.textContent = "Nenhum comprovante anexado.";
        list.appendChild(empty);
        return;
      }
      items.forEach((att) => {
        const row = document.createElement("div");
        row.className = "att-item";
        const link = document.createElement("a");
        link.href = "/comprovantes/" + att.id;
        link.target = "_blank";
        link.rel = "noreferrer";
        link.className = "link";
        link.textContent = att.filename;
        const delForm = document.createElement("form");
        delForm.method = "post";
        delForm.action = "/comprovantes/" + att.id + "/excluir";
        const iCsrf = document.createElement("input");
        iCsrf.type = "hidden"; iCsrf.name = "csrf_token"; iCsrf.value = csrf;
        const iBack = document.createElement("input");
        iBack.type = "hidden"; iBack.name = "back"; iBack.value = back;
        const btn = document.createElement("button");
        btn.type = "submit"; btn.className = "btn btn-ghost btn-sm"; btn.textContent = "Remover";
        delForm.append(iCsrf, iBack, btn);
        row.append(link, delForm);
        list.appendChild(row);
      });
    };
    const open = (row) => {
      const d = row.dataset;
      $("[data-tx-icon] use").setAttribute("href", "/static/icons.svg#i-" + (d.icon || "circle-dashed"));
      const amount = $("[data-tx-amount]");
      amount.textContent = d.amount;
      amount.classList.toggle("up", d.positive === "1");
      $("[data-tx-title]").textContent = d.title + (d.pending === "1" ? " · fatura aberta" : "");
      $("[data-tx-account]").textContent = d.account;
      $("[data-tx-source]").textContent = (d.category || "Sem categoria") + " · " + d.source;
      $("[data-tx-orig]").textContent = d.orig;
      $("[data-tx-orig-row]").hidden = !d.orig;
      $("[data-tx-transfer]").textContent = d.transfer;
      $("[data-tx-transfer-row]").hidden = !d.transfer;
      $("[data-tx-id]").value = d.tx;
      const descInput = $("[data-tx-desc-input]");
      if (descInput) descInput.value = d.desc;
      const dateInput = $("[data-tx-date-input]");
      if (dateInput) dateInput.value = d.iso || "";
      const amtInput = $("[data-tx-amount-input]");
      if (amtInput) amtInput.value = d.absAmount || "";
      const kindInput = $("[data-tx-kind-input]");
      if (kindInput) kindInput.value = d.positive === "1" ? "in" : "out";
      const noteInput = $("[data-tx-note-input]");
      if (noteInput) noteInput.value = d.note || "";
      const ignInput = $("[data-tx-ignored]");
      if (ignInput) ignInput.checked = d.ignored === "1";
      const pnlInput = $("[data-tx-exclude-pnl]");
      if (pnlInput) pnlInput.checked = d.excludePnl === "1";
      $("[data-tx-rule]").textContent = "“" + d.desc.split("|")[0].trim() + "”";
      const select = $("[data-tx-select]");
      $("[data-auto-option]").textContent = "Automática: " + (d.auto || "—");
      select.value = d.manual === "1" ? d.category : "";
      $("[data-tx-category-link]").href = "/contas/gastos/" + encodeURIComponent(d.category || "Outros");
      $("[data-tx-category-link]").hidden = !d.category;
      const delForm = $("[data-tx-delete-form]");
      if (delForm) {
        delForm.hidden = d.isManual !== "1";
        $("[data-tx-delete-id]").value = d.tx;
      }
      const refund = $("[data-tx-refund-section]");
      if (refund) {
        refund.hidden = !d.refund;
        const linked = Boolean(d.refundText);
        $("[data-tx-refund-text]").textContent = d.refundText || (d.refund === "in"
          ? "Alguém devolveu parte de uma compra? Ligue a entrada à compra, e ela deixa de contar como receita."
          : "Recebeu parte deste valor de volta? Ligue a entrada, e só a sua parte conta como gasto.");
        $("[data-tx-refund-label]").textContent = linked ? "Ver ou mudar" : d.refund === "in" ? "Ligar a uma compra" : "Ligar um reembolso";
        $("[data-tx-refund-link]").href = "/contas/lancamentos/" + d.tx + "/reembolso?voltar=" + encodeURIComponent(refund.dataset.back);
      }
      renderAttachments(d.tx, d.attachments);
      dialog.showModal();
      history.replaceState(null, "", "#tx-" + d.tx);
    };
    document.addEventListener("click", (evt) => {
      const row = evt.target.closest("button[data-tx]");
      if (row) open(row);
    });
    dialog.addEventListener("close", () => { if (location.hash.startsWith("#tx-")) history.replaceState(null, "", location.pathname + location.search); });
    // link de outra tela (Início › Últimos lançamentos): #tx-123 abre direto
    const wanted = location.hash.match(/^#tx-(\d+)$/);
    if (wanted) {
      const row = document.querySelector(`button[data-tx="${wanted[1]}"]`);
      if (row) { row.scrollIntoView({ block: "center" }); open(row); }
    }
  }

  /* Lançamentos: a busca roda no servidor, sobre o histórico inteiro (a política de segurança da página não deixa o
     script fazer pedidos). Texto e valor vão com Enter ou Buscar; escolher categoria, conta ou data já filtra. */
  function txFilters() {
    const form = document.getElementById("tx-filters");
    if (!form) return;
    form.addEventListener("submit", () => {
      form.querySelectorAll("[name]").forEach((field) => { field.disabled = !field.value.trim(); }); // endereço limpo
    });
    // voltar no navegador pode trazer a tela como ela ficou ao enviar
    window.addEventListener("pageshow", () => form.querySelectorAll("[name]").forEach((field) => { field.disabled = false; }));
    form.querySelectorAll("select").forEach((field) => field.addEventListener("change", () => form.requestSubmit()));
    // a data dispara change a cada parte digitada: só filtra ao sair do campo
    form.querySelectorAll("input[type=date]").forEach((field) => {
      const before = field.value;
      field.addEventListener("blur", () => { if (field.value !== before && !field.validity.badInput) form.requestSubmit(); });
    });
  }

  /* No celular as abas rolam de lado: a aba atual precisa nascer à vista */
  function tabsInView() {
    document.querySelectorAll(".tabs, .seg").forEach((bar) => {
      const on = bar.querySelector('[aria-current="page"], .is-active');
      if (on && bar.scrollWidth > bar.clientWidth) bar.scrollLeft = on.offsetLeft - bar.offsetLeft - (bar.clientWidth - on.offsetWidth) / 2;
    });
  }

  /* Busca geral: a lupa e o Ctrl+K abrem a janela. Aqui só se filtram as telas; lançamentos, ativos e o resto vêm de
     /buscar no Enter, porque a CSP do app não deixa o JavaScript fazer requisições. */
  function globalSearch() {
    const dialog = document.getElementById("dlg-busca");
    if (!dialog) return;
    const input = dialog.querySelector("[data-search-input]");
    const all = dialog.querySelector("[data-search-all]");
    const screens = Array.from(dialog.querySelectorAll("[data-search-screens] a"));
    const title = dialog.querySelector(".pop-title");
    const plain = (text) => text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
    let picked = -1;
    const shown = () => screens.filter((a) => !a.hidden);
    const pick = (i) => {
      const list = shown();
      picked = list.length ? Math.max(-1, Math.min(i, list.length - 1)) : -1;
      list.forEach((a, k) => a.classList.toggle("is-picked", k === picked));
      if (picked >= 0) list[picked].scrollIntoView({ block: "nearest" });
    };
    const filter = () => {
      const q = plain(input.value);
      screens.forEach((a, i) => {
        const words = " " + plain(a.textContent) + " " + a.dataset.words;
        a.hidden = q ? !words.includes(" " + q) : i >= 8;
      });
      title.hidden = !shown().length;
      all.hidden = q.length < 2;
      dialog.querySelector("[data-search-term]").textContent = input.value.trim();
      pick(-1);
    };
    input.addEventListener("input", filter);
    input.addEventListener("keydown", (evt) => {
      if (evt.key === "ArrowDown" || evt.key === "ArrowUp") { evt.preventDefault(); pick(picked + (evt.key === "ArrowDown" ? 1 : -1)); }
      else if (evt.key === "Enter" && picked >= 0) { evt.preventDefault(); shown()[picked].click(); }
    });
    dialog.querySelector("form").addEventListener("submit", (evt) => { if (plain(input.value).length < 2) evt.preventDefault(); });
    // link para a própria tela (#seção) não recarrega: a janela precisa fechar
    dialog.addEventListener("click", (evt) => { if (evt.target.closest("[data-search-screens] a")) dialog.close(); });
    document.addEventListener("keydown", (evt) => {
      if (!(evt.ctrlKey || evt.metaKey) || evt.altKey || evt.shiftKey || evt.key.toLowerCase() !== "k") return;
      if (document.querySelector("dialog[open]:not(#dlg-busca)")) return;
      evt.preventDefault();
      if (!dialog.open) dialog.showModal();
      input.select();
    });
  }

  function txBatchSelection() {
    const form = document.getElementById("tx-batch-form");
    const bar = document.getElementById("tx-batch-bar");
    if (!form || !bar) return;
    const countNode = bar.querySelector("[data-batch-count]");
    const selectAll = document.querySelector("[data-tx-select-all]");
    const checks = () => Array.from(form.querySelectorAll("input[data-tx-check]"));
    const mode = document.querySelector("[data-tx-pick]");
    const all = document.querySelector("[data-tx-all]");
    if (mode) {
      mode.addEventListener("click", () => {
        const on = form.classList.toggle("is-selecting");
        mode.setAttribute("aria-pressed", on ? "true" : "false");
        mode.querySelector("span").textContent = on ? "Cancelar" : "Selecionar";
        if (all) all.hidden = !on;
        if (!on) { checks().forEach((c) => { c.checked = false; }); if (selectAll) selectAll.checked = false; }
        sync();
      });
    }
    const sync = () => {
      const selected = checks().filter((c) => c.checked).length;
      bar.hidden = selected === 0;
      if (countNode) countNode.textContent = selected + (selected === 1 ? " selecionado" : " selecionados");
    };
    form.addEventListener("change", (evt) => {
      if (evt.target && evt.target.matches("input[data-tx-check]")) sync();
    });
    if (selectAll) {
      selectAll.addEventListener("change", () => {
        checks().forEach((c) => {
          const wrap = c.closest("[data-row]");
          if (!wrap || !wrap.hidden) c.checked = selectAll.checked;
        });
        sync();
      });
    }
    sync();
  }

  // ---------------------------------------------------------------- tabela: mostrar todas as colunas
  function columnToggles() {
    document.querySelectorAll("[data-toggle-cols]").forEach((btn) => {
      const table = document.getElementById(btn.dataset.toggleCols);
      if (!table) return;
      const key = "colunas." + btn.dataset.toggleCols;
      let saved = null;
      try { saved = localStorage.getItem("tabimoney." + key); } catch (e) { saved = null; }
      const apply = (on) => { table.classList.toggle("show-all", on); btn.setAttribute("aria-pressed", on ? "true" : "false"); };
      apply(saved === "1");
      btn.addEventListener("click", () => { const on = !table.classList.contains("show-all"); apply(on); store(key, on ? "1" : "0"); });
    });
  }

  function autosubmit() {
    document.querySelectorAll("input[data-autosubmit]").forEach((input) => {
      input.addEventListener("change", () => input.form.requestSubmit());
    });
  }

  function busyForms() {
    document.querySelectorAll("form[data-busy]").forEach((form) => {
      form.addEventListener("submit", () => {
        const btn = form.querySelector("button[type=submit]");
        if (!btn) return;
        // o envio precisa sair antes de desabilitar, senão o botão não vai no formulário
        setTimeout(() => { btn.disabled = true; }, 0);
        const label = btn.querySelector("[data-busy-label]") || (btn.children.length ? null : btn);
        if (label) { btn.dataset.label = label.textContent; label.textContent = form.dataset.busy; }
      });
    });
  }

  // ---------------------------------------------------------------- manter a rolagem depois de salvar
  /* Todo formulário POST volta para a mesma página por redirecionamento, que abriria no topo (ou na âncora).
     Guarda a posição ao enviar e restaura ao voltar para o mesmo caminho; o aviso vira um toast fixo. */
  const SCROLL_KEY = "tabimoney:scroll";
  function keepScroll() {
    // pede confirmação antes de ações destrutivas; registrado antes para cancelar e não gravar a rolagem
    document.addEventListener("submit", (evt) => {
      const message = evt.target && evt.target.dataset ? evt.target.dataset.confirm : null;
      if (message && !window.confirm(message)) evt.preventDefault();
    });
    document.addEventListener("submit", (evt) => {
      const form = evt.target;
      if (!form || (form.getAttribute("method") || "").toLowerCase() !== "post" || evt.defaultPrevented) return;
      try { sessionStorage.setItem(SCROLL_KEY, JSON.stringify({ path: location.pathname, y: window.scrollY, t: Date.now() })); } catch (e) { /* sem storage */ }
    });
    let saved = null;
    try { saved = JSON.parse(sessionStorage.getItem(SCROLL_KEY) || "null"); sessionStorage.removeItem(SCROLL_KEY); } catch (e) { saved = null; }
    if (!saved || saved.path !== location.pathname || Date.now() - saved.t > 120000) return;
    const restore = () => window.scrollTo({ top: saved.y, behavior: "instant" });
    restore();
    requestAnimationFrame(restore);
    // a âncora do redirecionamento (#orcamento) rola a página no load; restaura depois dela
    window.addEventListener("load", () => { restore(); setTimeout(restore, 30); }, { once: true });
  }

  // ---------------------------------------------------------------- atualização com um clique
  /* /atualizacao: consulta o estado a cada segundo. No meio, o servidor reinicia e a consulta falha por alguns
     segundos ("Reiniciando…"); quem responde depois é a versão nova, ou a antiga se a atualização foi desfeita. */
  function updateProgress() {
    const root = document.querySelector("[data-update-progress]");
    if (!root || !root.dataset.estado || ["concluida", "revertida", "falhou"].includes(root.dataset.estado)) return;
    const STEPS = ["baixando", "conferindo", "preparando", "reiniciando"];
    const STEP_OF = { trocando: "reiniciando" };
    const title = root.querySelector("[data-update-title]");
    const sub = root.querySelector("[data-update-sub]");
    const bar = root.querySelector("[data-update-bar]");
    const bytes = root.querySelector("[data-update-bytes]");
    const mb = (n) => nf(1).format(n / 1e6) + " MB";
    const started = Date.now();
    const mark = (estado) => {
      const at = STEPS.indexOf(STEP_OF[estado] || estado);
      root.querySelectorAll("[data-step]").forEach((li) => {
        const i = STEPS.indexOf(li.dataset.step);
        li.classList.toggle("is-done", i < at);
        li.classList.toggle("is-current", i === at);
      });
    };
    const finish = (head, text) => {
      title.textContent = head;
      sub.textContent = text;
      root.querySelector(".update-steps").hidden = true;
      root.querySelector("[data-update-links]").hidden = false;
    };
    async function tick() {
      let s = null;
      try {
        const response = await fetch("/atualizacao/estado", { cache: "no-store" });
        s = await response.json();
      } catch (e) {
        mark("reiniciando");
        sub.textContent = "Reiniciando… a página volta sozinha.";
        if (Date.now() - started > 240000) {
          finish("O Tabimoney não voltou", "Abra o Tabimoney de novo pelo atalho. Seus dados ficam.");
          return;
        }
        setTimeout(tick, 1000);
        return;
      }
      if (s.estado === "concluida" && s.versao_em_uso === s.para) { location.href = "/"; return; }
      if (s.estado === "revertida" && s.versao_em_uso === s.de) { location.href = "/"; return; }
      if (s.estado === "falhou") { finish("Não deu para atualizar", s.motivo || ""); return; }
      if (!s.estado) { finish("Nenhuma atualização em andamento", "Você está na versão " + s.versao_em_uso + "."); return; }
      mark(s.estado);
      if (s.estado === "baixando" && s.total) {
        bar.style.width = Math.round((s.progresso || 0) * 100) + "%";
        bytes.textContent = mb(s.baixado || 0) + " de " + mb(s.total);
      } else if (s.estado !== "baixando") {
        bar.style.width = "100%";
      }
      setTimeout(tick, 1000);
    }
    tick();
  }

  document.addEventListener("DOMContentLoaded", () => {
    updateProgress();
    keepScroll();
    bars();
    sortable();
    dropzone();
    busyForms();
    copyButtons();
    settingsSections();
    dialogs();
    hints();
    autosubmit();
    discreetToggle();
    navToggle();
    toasts();
    columnToggles();
    txDrawer();
    txFilters();
    txBatchSelection();
    tabsInView();
    globalSearch();
    document.querySelectorAll("[data-chart]").forEach((node) => {
      const fn = charts[node.dataset.chart];
      if (fn) fn(node);
    });
    if (discreet()) markMoney();
    // trocar a categoria de um lançamento envia o formulário da linha
    document.querySelectorAll("select[data-autosubmit]").forEach((select) => {
      select.addEventListener("change", () => select.form && select.form.requestSubmit());
    });
    document.querySelectorAll("select[data-navigate]").forEach((select) => {
      select.addEventListener("change", () => { if (select.value.startsWith("/")) location.href = select.value; });
    });
  });
})();
