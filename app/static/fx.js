/* fx.js: "Signal Network" visual layer for Integration Builder.
   Pure enhancement: the app works without it. Uses GSAP + ScrollTrigger + Lenis (vendored).
   Respects prefers-reduced-motion and drops to a lighter mode automatically if the frame rate falls. */
(() => {
  const root = document.documentElement;
  const RM = matchMedia("(prefers-reduced-motion: reduce)");
  const FINE = matchMedia("(hover: hover) and (pointer: fine)");
  const reduced = () => RM.matches;
  const G = window.gsap;
  const ST = window.ScrollTrigger;
  if (G && ST) G.registerPlugin(ST);
  const css = (name) => getComputedStyle(root).getPropertyValue(name).trim();
  const state = { mx: 0, my: 0, tmx: 0, tmy: 0, lite: false, lenis: null };

  /* ================================================================ theme */
  function applyTheme(t) {
    root.dataset.theme = t;
    try { localStorage.setItem("ib_theme", t); } catch (e) { /* storage may be unavailable */ }
    Net.refreshColors();
    document.querySelectorAll("[data-theme-label]").forEach((el) => (el.textContent = t === "dark" ? "Light mode" : "Dark mode"));
    document.querySelectorAll("[data-theme-icon]").forEach((el) => (el.innerHTML = (window.ICONS || {})[t === "dark" ? "sun" : "moon"] || ""));
  }
  function toggleTheme(ev) {
    const next = root.dataset.theme === "dark" ? "light" : "dark";
    if (!document.startViewTransition || reduced()) return applyTheme(next);
    const x = ev?.clientX ?? innerWidth / 2, y = ev?.clientY ?? 0;
    const r = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
    const vt = document.startViewTransition(() => applyTheme(next));
    vt.ready.then(() => root.animate({ clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${r}px at ${x}px ${y}px)`] },
      { duration: 650, easing: "cubic-bezier(.16,1,.3,1)", pseudoElement: "::view-transition-new(root)" }));
  }

  /* ================================================================ background: signal network */
  const Net = {
    canvas: null, ctx: null, w: 0, h: 0, dpr: 1, nodes: [], packets: [], rings: [], sprites: {}, running: false,
    last: 0, sweep: 0, frames: 0, fpsT: 0, aurora: null,
    init() {
      this.canvas = document.getElementById("net");
      this.aurora = document.querySelector(".aurora");
      if (!this.canvas) return;
      this.ctx = this.canvas.getContext("2d", { alpha: true });
      this.refreshColors();
      this.resize();
      addEventListener("resize", debounce(() => { this.resize(); if (!this.running) this.draw(0); }, 150));
      document.addEventListener("visibilitychange", () => (document.hidden ? this.stop() : this.start()));
      RM.addEventListener?.("change", () => (reduced() ? this.stop() : this.start()));
      this.start();
    },
    refreshColors() {
      this.col = { a: css("--net-a") || "129,140,248", b: css("--net-b") || "34,211,238", c: css("--net-c") || "192,132,252", bad: "251,113,133" };
      this.sprites = {};
      for (const k of Object.keys(this.col)) this.sprites[k] = sprite(this.col[k]);
      if (this.ctx && this.hub && !this.running) this.draw(0);
    },
    resize() {
      const c = this.canvas;
      this.dpr = Math.min(devicePixelRatio || 1, state.lite ? 1 : 1.5);
      this.w = innerWidth; this.h = innerHeight;
      c.width = Math.round(this.w * this.dpr); c.height = Math.round(this.h * this.dpr);
      this.ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
      const mobile = this.w < 860;
      this.hub = { x: this.w * (mobile ? 0.82 : 0.64), y: this.h * (mobile ? 0.1 : 0.46) };
      this.hubScale = mobile ? 0.55 : 1;
      const n = Math.round(Math.min(34, Math.max(14, (this.w * this.h) / 42000)) * (state.lite ? 0.6 : 1));
      const rng = mulberry(7);
      this.nodes = Array.from({ length: n }, (_, i) => {
        const a = (i / n) * Math.PI * 2 + rng() * 0.5;
        const rad = 0.28 + rng() * 0.62;
        const z = 0.35 + rng() * 0.65;
        const bx = this.hub.x + Math.cos(a) * rad * this.w * 0.55;
        const by = this.hub.y + Math.sin(a) * rad * this.h * 0.6;
        return { bx, by, z, bend: (rng() - 0.5) * 0.6, r: 1.6 + z * 2.2, ph: rng() * 6.28, kind: rng() < 0.5 ? "a" : rng() < 0.6 ? "b" : "c" };
      });
      this.sandboxR = Math.min(this.w, this.h) * 0.09 + 34;
      this.maxPackets = state.lite ? 26 : 60;
    },
    start() {
      if (!this.ctx) return;
      if (reduced()) { this.draw(0); return; }
      if (this.running) return;
      this.running = true; this.last = performance.now();
      const loop = (t) => {
        if (!this.running) return;
        const dt = Math.min(0.05, (t - this.last) / 1000); this.last = t;
        this.monitor(dt);
        this.draw(dt);
        requestAnimationFrame(loop);
      };
      requestAnimationFrame(loop);
    },
    stop() { this.running = false; },
    monitor(dt) {
      // adaptive quality: if the page can't hold ~45fps, switch to lite mode (no backdrop blur, fewer particles)
      this.frames++; this.fpsT += dt;
      if (this.fpsT >= 3) {
        const fps = this.frames / this.fpsT; this.frames = 0; this.fpsT = 0;
        if (fps < 45 && !state.lite) { state.lite = true; root.classList.add("fx-lite"); this.resize(); }
      }
    },
    pos(n) {
      const sy = scrollY * 0.1 * n.z;
      return { x: n.bx + state.mx * 26 * n.z, y: n.by + state.my * 18 * n.z - sy };
    },
    draw(dt) {
      const ctx = this.ctx, col = this.col, hub = { x: this.hub.x + state.mx * 8, y: this.hub.y + state.my * 6 - scrollY * 0.05 };
      state.mx += (state.tmx - state.mx) * 0.05; state.my += (state.tmy - state.my) * 0.05;
      ctx.clearRect(0, 0, this.w, this.h);
      const pts = this.nodes.map((n) => {
        const p = this.pos(n);
        const mx = (p.x + hub.x) / 2, my = (p.y + hub.y) / 2;
        const dx = hub.x - p.x, dy = hub.y - p.y;
        return { n, p, cx: mx - dy * n.bend, cy: my + dx * n.bend };
      });
      // edges
      ctx.lineWidth = 1;
      for (const e of pts) {
        ctx.strokeStyle = `rgba(${col[e.n.kind]},${0.05 + e.n.z * 0.09})`;
        ctx.beginPath(); ctx.moveTo(e.p.x, e.p.y); ctx.quadraticCurveTo(e.cx, e.cy, hub.x, hub.y); ctx.stroke();
      }
      // sandbox ring + radar sweep (the "test everything before it reaches the hub" idea)
      const R = this.sandboxR;
      this.sweep += dt * 0.9;
      ctx.save();
      ctx.setLineDash([3, 7]); ctx.lineDashOffset = -this.sweep * 20;
      ctx.strokeStyle = `rgba(${col.b},0.28)`; ctx.beginPath(); ctx.arc(hub.x, hub.y, R, 0, Math.PI * 2); ctx.stroke();
      ctx.setLineDash([]);
      for (let i = 0; i < 14; i++) {
        ctx.strokeStyle = `rgba(${col.b},${0.22 * (1 - i / 14)})`; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.arc(hub.x, hub.y, R, this.sweep - i * 0.045, this.sweep - (i - 1) * 0.045); ctx.stroke();
      }
      ctx.restore();
      ctx.globalCompositeOperation = "lighter";
      // packets
      if (dt > 0 && this.packets.length < this.maxPackets && Math.random() < dt * 9) {
        const idx = (Math.random() * pts.length) | 0, n = this.nodes[idx];
        this.packets.push({ i: idx, t: 0, v: 0.12 + Math.random() * 0.22, kind: Math.random() < 0.12 ? "bad" : n.kind });
      }
      if (reduced() && dt === 0 && !this.packets.length) {
        for (let i = 0; i < 24; i++) this.packets.push({ i: (Math.random() * pts.length) | 0, t: Math.random() * 0.8, v: 0, kind: "a" });
      }
      const keep = [];
      for (const pk of this.packets) {
        const e = pts[pk.i]; if (!e) continue;
        pk.t += pk.v * dt;
        const stopAt = pk.kind === "bad" ? 1 - R / Math.hypot(hub.x - e.p.x, hub.y - e.p.y) : 1;
        if (pk.t >= stopAt) {
          if (dt > 0) this.rings.push({ x: pk.kind === "bad" ? bez(e, hub, stopAt).x : hub.x, y: pk.kind === "bad" ? bez(e, hub, stopAt).y : hub.y, r: pk.kind === "bad" ? 2 : 6, a: pk.kind === "bad" ? 0.9 : 0.5, bad: pk.kind === "bad" });
          continue;
        }
        keep.push(pk);
        const spr = this.sprites[pk.kind];
        for (let k = 3; k >= 0; k--) {
          const q = bez(e, hub, Math.max(0, pk.t - k * 0.012));
          const s = (k === 0 ? 16 : 11 - k * 2) * (0.6 + e.n.z * 0.5);
          ctx.globalAlpha = k === 0 ? 1 : 0.35 - k * 0.08;
          ctx.drawImage(spr, q.x - s / 2, q.y - s / 2, s, s);
        }
      }
      ctx.globalAlpha = 1;
      this.packets = keep;
      // arrival / rejection rings
      this.rings = this.rings.filter((r) => {
        r.r += dt * (r.bad ? 30 : 60); r.a -= dt * (r.bad ? 1.6 : 0.9);
        if (r.a <= 0) return false;
        ctx.strokeStyle = `rgba(${r.bad ? col.bad : col.b},${r.a})`; ctx.lineWidth = 1.2;
        ctx.beginPath(); ctx.arc(r.x, r.y, r.r, 0, Math.PI * 2); ctx.stroke();
        return true;
      });
      // nodes
      const tnow = performance.now() / 1000;
      for (const e of pts) {
        const n = e.n, tw = reduced() ? 1 : 0.75 + 0.25 * Math.sin(tnow * 1.5 + n.ph), s = n.r * 7 * tw;
        ctx.drawImage(this.sprites[n.kind], e.p.x - s / 2, e.p.y - s / 2, s, s);
      }
      // hub
      const hs = (120 + (reduced() ? 0 : Math.sin(tnow * 2) * 8)) * (this.hubScale || 1);
      ctx.drawImage(this.sprites.a, hub.x - hs / 2, hub.y - hs / 2, hs, hs);
      ctx.drawImage(this.sprites.b, hub.x - hs / 4, hub.y - hs / 4, hs / 2, hs / 2);
      ctx.globalCompositeOperation = "source-over";
    },
  };
  function bez(e, hub, t) {
    const u = 1 - t;
    return { x: u * u * e.p.x + 2 * u * t * e.cx + t * t * hub.x, y: u * u * e.p.y + 2 * u * t * e.cy + t * t * hub.y };
  }
  function sprite(rgb) {
    const c = document.createElement("canvas"); c.width = c.height = 64;
    const g = c.getContext("2d"), grd = g.createRadialGradient(32, 32, 0, 32, 32, 32);
    grd.addColorStop(0, `rgba(255,255,255,1)`); grd.addColorStop(0.12, `rgba(${rgb},1)`); grd.addColorStop(0.4, `rgba(${rgb},0.35)`); grd.addColorStop(1, `rgba(${rgb},0)`);
    g.fillStyle = grd; g.fillRect(0, 0, 64, 64); return c;
  }
  function mulberry(a) { return () => { a |= 0; a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }
  function debounce(fn, ms) { let h; return (...a) => { clearTimeout(h); h = setTimeout(() => fn(...a), ms); }; }

  /* ================================================================ pointer: cursor, spotlight, tilt, magnetic, ripple */
  function initPointer() {
    let px = innerWidth / 2, py = innerHeight / 2, spotEl = null, raf = 0;
    addEventListener("pointermove", (e) => {
      px = e.clientX; py = e.clientY;
      state.tmx = (px / innerWidth) * 2 - 1; state.tmy = (py / innerHeight) * 2 - 1;
      spotEl = e.target.closest?.(".card, .kpi, .glass");
      if (!raf) raf = requestAnimationFrame(() => {
        raf = 0;
        if (spotEl) { const r = spotEl.getBoundingClientRect(); spotEl.style.setProperty("--mx", `${px - r.left}px`); spotEl.style.setProperty("--my", `${py - r.top}px`); }
      });
    }, { passive: true });

    if (G && FINE.matches && !reduced()) {
      // 3D tilt
      document.addEventListener("pointermove", (e) => {
        const el = e.target.closest?.("[data-tilt]"); if (!el) return;
        const r = el.getBoundingClientRect(), x = (e.clientX - r.left) / r.width - 0.5, y = (e.clientY - r.top) / r.height - 0.5;
        G.to(el, { rotateY: x * 10, rotateX: -y * 8, transformPerspective: 900, duration: 0.5, ease: "power3.out", overwrite: "auto" });
      }, { passive: true });
      document.addEventListener("pointerout", (e) => {
        const el = e.target.closest?.("[data-tilt]");
        if (el && !el.contains(e.relatedTarget)) G.to(el, { rotateX: 0, rotateY: 0, duration: 0.8, ease: "elastic.out(1,0.5)" });
      });
      // magnetic buttons
      const MAG = "button.primary, .btn.primary, .magnetic";
      document.addEventListener("pointermove", (e) => {
        const el = e.target.closest?.(MAG); if (!el || el.disabled) return;
        const r = el.getBoundingClientRect();
        G.to(el, { x: (e.clientX - r.left - r.width / 2) * 0.22, y: (e.clientY - r.top - r.height / 2) * 0.3, duration: 0.4, ease: "power3.out", overwrite: "auto" });
      }, { passive: true });
      document.addEventListener("pointerout", (e) => {
        const el = e.target.closest?.(MAG);
        if (el && !el.contains(e.relatedTarget)) G.to(el, { x: 0, y: 0, duration: 0.7, ease: "elastic.out(1,0.4)" });
      });
    }
    // ripple
    document.addEventListener("pointerdown", (e) => {
      if (reduced()) return;
      const b = e.target.closest?.("button:not(.link), .btn"); if (!b || b.disabled) return;
      const r = b.getBoundingClientRect(), s = Math.max(r.width, r.height);
      const sp = document.createElement("span"); sp.className = "ripple";
      Object.assign(sp.style, { width: s + "px", height: s + "px", left: e.clientX - r.left - s / 2 + "px", top: e.clientY - r.top - s / 2 + "px" });
      b.appendChild(sp); setTimeout(() => sp.remove(), 650);
    });
  }

  /* ================================================================ smooth scrolling */
  function initLenis() {
    if (!window.Lenis || reduced() || !G) return;
    const lenis = new window.Lenis({ lerp: 0.11, smoothWheel: true, wheelMultiplier: 1 });
    state.lenis = lenis;
    if (ST) lenis.on("scroll", ST.update);
    G.ticker.add((t) => lenis.raf(t * 1000));
    G.ticker.lagSmoothing(0);
  }

  /* ================================================================ enhance new content */
  const REVEAL = ".card, .kpi, .attempt, .how-step, .eyebrow, .stepper, .alert, .check, table tr, .timeline li";
  function enhance(scope = document) {
    if (ST) ST.getAll().forEach((t) => t.trigger && !document.contains(t.trigger) && t.kill());
    // inner scroll areas must not be hijacked by Lenis
    scope.querySelectorAll(".code, .logs, textarea, .tabs, table, [style*='overflow']").forEach((el) => el.setAttribute("data-lenis-prevent", ""));
    // icons
    scope.querySelectorAll("[data-icon]:not([data-fx-i])").forEach((el) => { el.dataset.fxI = 1; el.insertAdjacentHTML("afterbegin", (window.ICONS || {})[el.dataset.icon] || ""); });
    tabsInk(scope);
    splitHeadings(scope);
    typewriters(scope);
    const anim = G && ST && !reduced();
    // reveals
    let items = [...scope.querySelectorAll(REVEAL)].filter((el) => !el.dataset.fxR);
    let rows = 0;
    items = items.filter((el) => { el.dataset.fxR = 1; if (el.tagName === "TR") return ++rows <= 40; return true; });
    if (anim && items.length) {
      G.set(items, { opacity: 0, y: 18 });
      ST.batch(items, {
        start: "top 94%", once: true,
        onEnter: (batch) => G.to(batch, { opacity: 1, y: 0, duration: 0.75, ease: "expo.out", stagger: 0.045, overwrite: true, clearProps: "transform,opacity",
          onStart() { batch.forEach((el) => el.classList.contains("attempt") && scanOnce(el)); } }),
      });
      ST.refresh();
    }
    // bars + rings + counters
    scope.querySelectorAll(".conf i, .bar i, .step-progress i").forEach((el) => {
      if (el.dataset.fxB) return; el.dataset.fxB = 1;
      if (!anim) return;
      const target = el.style.width || getComputedStyle(el).width;
      G.fromTo(el, { width: 0 }, { width: target, duration: 1.3, ease: "expo.out", scrollTrigger: { trigger: el, start: "top 96%", once: true } });
    });
    scope.querySelectorAll(".gauge-ring .val").forEach((el) => {
      if (el.dataset.fxB) return; el.dataset.fxB = 1;
      const len = +el.getAttribute("data-len"), off = +el.getAttribute("stroke-dashoffset");
      if (anim) G.fromTo(el, { attr: { "stroke-dashoffset": len } }, { attr: { "stroke-dashoffset": off }, duration: 1.6, ease: "expo.out", scrollTrigger: { trigger: el, start: "top 96%", once: true } });
    });
    scope.querySelectorAll(".kpi b, [data-count]").forEach((el) => {
      if (el.dataset.fxC) return; el.dataset.fxC = 1;
      const m = el.textContent.trim().match(/^([^\d-]*)(-?[\d,]*\.?\d+)(.*)$/);
      if (!m || !anim) return;
      const [, pre, num, post] = m, val = parseFloat(num.replace(/,/g, "")), dec = (num.split(".")[1] || "").length, commas = num.includes(",") || val >= 1000;
      const o = { v: 0 };
      const fmt = (v) => pre + (commas ? v.toLocaleString(undefined, { minimumFractionDigits: dec, maximumFractionDigits: dec }) : v.toFixed(dec)) + post;
      el.textContent = fmt(0);
      G.to(o, { v: val, duration: 1.6, ease: "expo.out", onUpdate: () => (el.textContent = fmt(o.v)), scrollTrigger: { trigger: el, start: "top 96%", once: true } });
    });
  }
  function scanOnce(el) { if (reduced()) return; el.style.setProperty("--scan-h", el.offsetHeight + 120 + "px"); el.classList.remove("scan"); void el.offsetWidth; el.classList.add("scan"); }

  function splitHeadings(scope) {
    scope.querySelectorAll("h1:not([data-fx-s])").forEach((h) => {
      h.dataset.fxS = 1;
      const frag = document.createDocumentFragment(), words = [];
      [...h.childNodes].forEach((node) => {
        if (node.nodeType === 3) {
          node.textContent.split(/(\s+)/).forEach((part) => {
            if (!part) return;
            if (/^\s+$/.test(part)) { frag.append(document.createTextNode(" ")); return; }
            const w = document.createElement("span"); w.className = "split-word";
            const i = document.createElement("span"); i.textContent = part; w.append(i); frag.append(w); words.push(i);
          });
        } else {
          const w = document.createElement("span"); w.className = "split-word";
          const i = document.createElement("span"); i.append(node); w.append(i); frag.append(w); words.push(i);
        }
      });
      h.textContent = ""; h.append(frag);
      // one continuous gradient across all words
      if (h.classList.contains("grad-text")) {
        h.classList.remove("grad-text");
        requestAnimationFrame(() => {
          const W = h.offsetWidth;
          words.forEach((i) => {
            if (i.querySelector(".grad-anim")) return;
            Object.assign(i.style, { backgroundImage: "linear-gradient(100deg, var(--ink) 15%, var(--accent) 55%, var(--accent-2) 90%)", backgroundSize: `${W}px 100%`,
              backgroundPosition: `${-i.parentNode.offsetLeft}px 0`, webkitBackgroundClip: "text", backgroundClip: "text", color: "transparent" });
          });
        });
      }
      if (G && !reduced()) G.from(words, { yPercent: 110, opacity: 0, duration: 0.9, ease: "expo.out", stagger: 0.045, delay: 0.05 });
    });
  }

  function typewriters(scope) {
    scope.querySelectorAll("[data-typewriter]:not([data-fx-t])").forEach((el) => {
      el.dataset.fxT = 1;
      let phrases; try { phrases = JSON.parse(el.dataset.typewriter); } catch (e) { return; }
      if (reduced()) { el.textContent = phrases[0]; return; }
      el.classList.add("typewriter");
      let pi = 0, ci = 0, del = false;
      const step = () => {
        if (!el.isConnected) return;
        const p = phrases[pi];
        ci += del ? -1 : 1; el.textContent = p.slice(0, ci);
        let wait = del ? 28 : 55;
        if (!del && ci === p.length) { del = true; wait = 1800; }
        else if (del && ci === 0) { del = false; pi = (pi + 1) % phrases.length; wait = 350; }
        setTimeout(step, wait);
      };
      step();
    });
  }

  function tabsInk(scope) {
    scope.querySelectorAll(".tabs").forEach((tabs) => {
      let ink = tabs.querySelector(".tab-ink");
      if (!ink) { ink = document.createElement("i"); ink.className = "tab-ink"; tabs.append(ink); }
      const on = tabs.querySelector("button.on");
      if (on) { ink.style.left = on.offsetLeft + "px"; ink.style.width = on.offsetWidth + "px"; }
    });
  }
  document.addEventListener("click", (e) => { const t = e.target.closest?.(".tabs"); if (t) requestAnimationFrame(() => tabsInk(t.parentNode)); });

  /* ================================================================ page transitions + skeletons */
  function leave(main) {
    if (!G || reduced()) return Promise.resolve();
    return new Promise((res) => G.to(main, { opacity: 0, y: 8, duration: 0.16, ease: "power2.in", onComplete: res }));
  }
  function enter(main) {
    state.lenis ? state.lenis.scrollTo(0, { immediate: true }) : scrollTo(0, 0);
    if (!G || reduced()) { main.style.opacity = 1; return; }
    G.fromTo(main, { opacity: 0, y: 14 }, { opacity: 1, y: 0, duration: 0.5, ease: "expo.out", clearProps: "transform" });
  }
  const sk = (h, cls = "") => `<div class="skel ${cls}" style="height:${h}px"></div>`;
  function skeleton(kind) {
    const head = `<div style="max-width:420px">${sk(34)}</div><div style="max-width:620px;margin:12px 0 26px">${sk(14)}</div>`;
    if (kind === "connectors" || kind === "insights")
      return head + `<div class="bento" style="margin-bottom:16px">${Array(5).fill(0).map((_, i) => `<div class="${i === 0 ? "span-2" : ""}">${sk(110)}</div>`).join("")}</div>${sk(320)}`;
    if (kind === "build") return head + `${sk(46)}<div style="height:18px"></div><div class="grid g3">${sk(220)}${sk(220)}${sk(220)}</div><div style="height:16px"></div>${sk(260)}`;
    return head + `${sk(300)}`;
  }

  /* ================================================================ boot */
  function init() {
    applyTheme(root.dataset.theme || "dark");
    document.querySelectorAll("[data-theme-toggle]").forEach((b) => b.addEventListener("click", toggleTheme));
    Net.init();
    initPointer();
    initLenis();
    const main = document.getElementById("main");
    let pending = false;
    new MutationObserver((records) => {
      // only react when elements were added (ignore text updates from counters/typewriter)
      if (!records.some((r) => [...r.addedNodes].some((n) => n.nodeType === 1))) return;
      if (pending) return; pending = true;
      requestAnimationFrame(() => { pending = false; enhance(main); });
    }).observe(main, { childList: true, subtree: true });
    enhance(document);
  }
  window.FX = { init, enhance, leave, enter, skeleton, toggleTheme, applyTheme, get lite() { return state.lite; }, _net: Net };
})();
