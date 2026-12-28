/**
 * StudyVideo Instant 60fps HTML5 Canvas Player
 * Replaces slow server-side MP4 rendering ($0.00 render cost, ~3-5s start time, Retina sharp!).
 * Renders: visual_scene (with 50+ animated real-life icons, Darwin flying beak-to-nectar movie,
 *          curved arcs, sequential entrances), optics_reallife (mirror/face, bent straw, water vs diamond),
 *          and question explainers (step cards + checkmark reveal) synced live to audio + karaoke bar!
 */
(() => {
  const W = 1280, H = 720;
  const C = {
    sky: "#0284c7",
    gold: "#d97706",
    orange: "#ea580c",
    mint: "#059669",
    emerald: "#047857",
    coral: "#e11d48",
    lavender: "#0d9488",
    white: "#0f241a",     // Primary ink on crisp white canvas!
    pureWhite: "#ffffff",
    soft: "#476657",
    dim: "#829e90",
    card: "rgba(255, 255, 255, 0.98)",
    cardAlt: "#eef7f2",
    border: "#c4dfd0",
  };

  const clamp = (v, lo = 0, hi = 1) => Math.max(lo, Math.min(hi, v));
  const lerp = (a, b, t) => a + (b - a) * clamp(t);
  const easeOut = (t) => 1 - Math.pow(1 - clamp(t), 3);
  const FONT = (sz, bold = true) => `${bold ? "700" : "400"} ${sz}px "Segoe UI", system-ui, -apple-system, sans-serif`;

  function tint(hex, f = 0.25, a = 0.98) {
    // Light professional pastel tint over white (replaces dark neon tint!)
    const m = /^#?([a-f\d]{2})([a-f\d]{2})([a-f\d]{2})$/i.exec(hex);
    if (!m) return `rgba(230,247,239,${a})`;
    const r = Math.round(255 - (255 - parseInt(m[1], 16)) * 0.14);
    const g = Math.round(255 - (255 - parseInt(m[2], 16)) * 0.14);
    const b = Math.round(255 - (255 - parseInt(m[3], 16)) * 0.14);
    return `rgba(${r},${g},${b},${a})`;
  }
  function hexA(hex, a) {
    const m = /^#?([a-f\d]{2})([a-f\d]{2})([a-f\d]{2})$/i.exec(hex);
    if (!m) return `rgba(56,189,248,${a})`;
    return `rgba(${parseInt(m[1], 16)},${parseInt(m[2], 16)},${parseInt(m[3], 16)},${a})`;
  }

  function pill(ctx, x, y, w, h, r, fill, stroke = null, lw = 2) {
    ctx.beginPath();
    ctx.roundRect(x, y, w, h, r);
    if (fill) { ctx.fillStyle = fill; ctx.fill(); }
    if (stroke && lw > 0) { ctx.strokeStyle = stroke; ctx.lineWidth = lw; ctx.stroke(); }
  }

  function txt(ctx, str, x, y, font, fill, align = "center", baseline = "middle") {
    ctx.font = font; ctx.fillStyle = fill; ctx.textAlign = align; ctx.textBaseline = baseline;
    ctx.fillText(String(str ?? ""), x, y);
  }

  function wrapLines(ctx, text, font, maxW) {
    ctx.font = font;
    const words = String(text || "").split(/\s+/).filter(Boolean);
    const lines = [];
    let cur = "";
    for (const w of words) {
      const cand = cur ? `${cur} ${w}` : w;
      if (ctx.measureText(cand).width <= maxW) cur = cand;
      else { if (cur) lines.push(cur); cur = w; }
    }
    if (cur) lines.push(cur);
    return lines;
  }

  function glowLine(ctx, x0, y0, x1, y1, col, w = 4, alpha = 1) {
    ctx.save();
    ctx.globalAlpha = alpha;
    ctx.lineCap = "round";
    ctx.shadowColor = col; ctx.shadowBlur = 14;
    ctx.strokeStyle = col; ctx.lineWidth = w;
    ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x1, y1); ctx.stroke();
    ctx.shadowBlur = 0;
    ctx.strokeStyle = "rgba(255,255,255,0.85)"; ctx.lineWidth = Math.max(1, w - 2.2);
    ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x1, y1); ctx.stroke();
    ctx.restore();
  }

  function arrowHead(ctx, tx, ty, dx, dy, col, sz = 12) {
    const m = Math.hypot(dx, dy) || 1;
    const ux = dx / m, uy = dy / m, nx = -uy, ny = ux;
    const bx = tx - ux * sz, by = ty - uy * sz;
    ctx.fillStyle = col;
    ctx.beginPath();
    ctx.moveTo(tx, ty);
    ctx.lineTo(bx + nx * sz * 0.56, by + ny * sz * 0.56);
    ctx.lineTo(bx - nx * sz * 0.56, by - ny * sz * 0.56);
    ctx.closePath(); ctx.fill();
  }

  function drawPhotons(ctx, x0, y0, x1, y1, t, speed, gap, col, frac = 1) {
    if (frac <= 0.04) return;
    const dx = x1 - x0, dy = y1 - y0, L = Math.hypot(dx, dy);
    if (L < 12) return;
    const ux = dx / L, uy = dy / L;
    ctx.save();
    for (let d = (t * speed) % gap; d < L * frac; d += gap) {
      const px = x0 + ux * d, py = y0 + uy * d;
      ctx.shadowColor = col; ctx.shadowBlur = 8;
      ctx.fillStyle = col;
      ctx.beginPath(); ctx.arc(px, py, 4.4, 0, Math.PI * 2); ctx.fill();
      ctx.shadowBlur = 0; ctx.fillStyle = "#fff";
      ctx.beginPath(); ctx.arc(px, py, 2.0, 0, Math.PI * 2); ctx.fill();
    }
    ctx.restore();
  }

  function drawCheck(ctx, cx, cy, r, col, w = 4) {
    ctx.save(); ctx.strokeStyle = col; ctx.lineWidth = w; ctx.lineCap = "round"; ctx.lineJoin = "round";
    ctx.beginPath(); ctx.moveTo(cx - r * 0.5, cy + r * 0.05); ctx.lineTo(cx - r * 0.12, cy + r * 0.45); ctx.lineTo(cx + r * 0.55, cy - r * 0.4); ctx.stroke();
    ctx.restore();
  }
  function drawCross(ctx, cx, cy, r, col, w = 4) {
    ctx.save(); ctx.strokeStyle = col; ctx.lineWidth = w; ctx.lineCap = "round";
    ctx.beginPath(); ctx.moveTo(cx - r * 0.42, cy - r * 0.42); ctx.lineTo(cx + r * 0.42, cy + r * 0.42);
    ctx.moveTo(cx + r * 0.42, cy - r * 0.42); ctx.lineTo(cx - r * 0.42, cy + r * 0.42); ctx.stroke();
    ctx.restore();
  }

  const SYNONYMS = {
    smartphone: "phone", mobile: "phone", cell: "phone", device: "phone", iphone: "phone",
    computer: "laptop", pc: "laptop", screen: "laptop", monitor: "laptop", tv: "laptop", video: "laptop",
    wifi: "router", modem: "router", hotspot: "router", gateway: "router",
    antenna: "tower", mast: "tower", signal: "tower", radio: "tower", "5g": "tower", "4g": "tower",
    database: "server", website: "server", datacenter: "server", host: "server", service: "server",
    internet: "earth", world: "earth", globe: "earth", web: "earth", network: "earth", planet: "earth",
    fiber: "cable", wire: "cable", cord: "cable", pipe: "cable", tube: "cable",
    rain: "cloud", steam: "cloud", gas: "cloud", mist: "cloud", co2: "cloud", air: "cloud", weather: "cloud",
    solar: "sun", light: "sun", heat: "sun", day: "sun", lamp: "bulb", led: "bulb",
    ocean: "water", sea: "water", pond: "water", lake: "water", river: "water", pool: "water", liquid: "water", glass: "water",
    raindrop: "drop", droplet: "drop", acid: "drop", blood: "drop", oxygen: "drop",
    flame: "fire", stove: "fire", burn: "fire", hot: "fire", boil: "fire",
    cold: "ice", cool: "ice", freeze: "ice", snow: "ice", fridge: "ice", ac: "ice",
    plant: "leaf", chlorophyll: "leaf", food: "leaf", sugar: "leaf",
    forest: "tree", wood: "tree", nature: "tree",
    user: "person", student: "person", human: "person", man: "person", woman: "person", you: "person", kid: "person", friend: "person",
    hear: "ear", listen: "ear", see: "eye", vision: "eye", look: "eye",
    sound: "speaker", music: "speaker", voice: "speaker", bell: "speaker",
    brick: "wall", barrier: "wall", obstacle: "wall", room: "house", home: "house", building: "house",
    energy: "battery", power: "battery", voltage: "battery", charge: "battery",
    electron: "atom", proton: "atom", particle: "atom", molecule: "atom",
    vehicle: "car", bike: "car", bus: "car", truck: "car", train: "car",
    iron: "magnet", compass: "magnet", dish: "satellite", space: "satellite", gps: "satellite",
    gem: "diamond", crystal: "diamond", sparkle: "diamond", prism: "diamond",
    temp: "thermometer", fever: "thermometer", time: "clock", timer: "clock",
    money: "coin", price: "coin", pump: "heart", pulse: "heart", wind: "fan", breeze: "fan",
    safe: "shield", protect: "shield", cpu: "chip", processor: "chip", brain: "chip",
    bottle: "flask", beaker: "flask", chemical: "flask", reaction: "flask", key: "lock", password: "lock",
    finch: "bird", sparrow: "bird", eagle: "bird", crow: "bird", parrot: "bird", flock: "bird",
    chick: "egg", chicks: "egg", nest: "egg", hatch: "egg",
    petal: "flower", blossom: "flower", nectar: "flower", rose: "flower", bloom: "flower",
    sprout: "seed", seeds: "seed", grain: "seed", bean: "seed",
    insect: "bee", bug: "bee", butterfly: "bee", pollen: "bee",
    shark: "fish", whale: "fish", dolphin: "fish", gene: "dna", genes: "dna", helix: "dna", trait: "dna", traits: "dna",
    bacteria: "cell", virus: "cell", microbe: "cell", ship: "boat", jet: "plane", flight: "plane", airplane: "plane",
    machine: "gear", engine: "gear", motor: "gear", wheel: "gear", dog: "animal", cat: "animal", lion: "animal", mammal: "animal",
  };
  const KNOWN_ICONS = new Set(["phone","laptop","router","tower","server","earth","cloud","sun","moon","water","drop","fire","ice","leaf","tree","person","eye","ear","speaker","wall","house","battery","bulb","atom","car","ball","magnet","satellite","diamond","mirror","thermometer","clock","coin","heart","fan","shield","chip","flask","lock","cable","rocket","mountain","bird","flower","egg","seed","bee","fish","dna","cell","boat","plane","gear","animal","block","arrow","vector"]);

  function normIcon(name) {
    const k = String(name || "").toLowerCase().replace(/[^a-z0-9]/g, "");
    if (!k) return "ball";
    if (KNOWN_ICONS.has(k)) return k;
    if (Object.prototype.hasOwnProperty.call(SYNONYMS, k)) return SYNONYMS[k];
    // Safe forward match only (NEVER reverse `syn.includes(k)` which turned "arrow" into "sparrow" -> "bird"!)
    for (const [syn, tgt] of Object.entries(SYNONYMS)) {
      if (syn.length >= 4 && k.includes(syn)) return tgt;
    }
    return "ball";
  }

  function drawFace(ctx, cx, cy, s = 1, flipX = false, alpha = 1) {
    ctx.save(); ctx.globalAlpha = alpha;
    const d = flipX ? -1 : 1;
    // Shirt
    ctx.fillStyle = flipX ? "#78c8f5" : "#38a0e0";
    ctx.beginPath(); ctx.arc(cx, cy + 56 * s, 30 * s, Math.PI, 0); ctx.fill();
    // Neck
    ctx.fillStyle = "#ffd6a5"; ctx.fillRect(cx - 8 * s, cy + 18 * s, 16 * s, 18 * s);
    // Head
    ctx.beginPath(); ctx.arc(cx, cy - 1 * s, 26 * s, 0, Math.PI * 2); ctx.fill();
    ctx.strokeStyle = "#e0ae7a"; ctx.lineWidth = Math.max(1, 2 * s); ctx.stroke();
    // Hair
    ctx.fillStyle = "#402e24";
    ctx.beginPath(); ctx.arc(cx, cy - 4 * s, 27 * s, Math.PI * 0.98, Math.PI * 2.02); ctx.fill();
    // Eye
    ctx.fillStyle = "#181e2c";
    ctx.beginPath(); ctx.arc(cx + 10 * s * d, cy - 2 * s, 3.5 * s, 0, Math.PI * 2); ctx.fill();
    // Smile
    ctx.strokeStyle = "#8c4430"; ctx.lineWidth = Math.max(1.5, 2 * s); ctx.beginPath();
    ctx.arc(cx + 8 * s * d, cy + 6 * s, 8 * s, flipX ? Math.PI * 0.15 : Math.PI * 0.1, flipX ? Math.PI * 0.85 : Math.PI * 0.85);
    ctx.stroke();
    ctx.restore();
  }

  function drawSingleBird(ctx, bx, by, s, longBeak = false, bodyCol = C.sky, flipX = false, flap = 0) {
    const d = flipX ? -1 : 1;
    ctx.save();
    // Tail
    ctx.fillStyle = bodyCol; ctx.globalAlpha = 0.8;
    ctx.beginPath(); ctx.moveTo(bx - 22 * s * d, by + 2 * s); ctx.lineTo(bx - 42 * s * d, by - 10 * s); ctx.lineTo(bx - 38 * s * d, by + 10 * s); ctx.closePath(); ctx.fill();
    ctx.globalAlpha = 1;
    // Legs
    ctx.strokeStyle = C.gold; ctx.lineWidth = Math.max(2, 3 * s);
    ctx.beginPath();
    ctx.moveTo(bx - 6 * s * d, by + 20 * s); ctx.lineTo(bx - 8 * s * d, by + 34 * s);
    ctx.moveTo(bx + 6 * s * d, by + 20 * s); ctx.lineTo(bx + 4 * s * d, by + 34 * s);
    ctx.moveTo(bx - 13 * s * d, by + 34 * s); ctx.lineTo(bx - 2 * s * d, by + 34 * s);
    ctx.moveTo(bx - 1 * s * d, by + 34 * s); ctx.lineTo(bx + 10 * s * d, by + 34 * s); ctx.stroke();
    // Body
    ctx.fillStyle = bodyCol; ctx.strokeStyle = C.white; ctx.lineWidth = Math.max(1.5, 2 * s);
    ctx.beginPath(); ctx.ellipse(bx - 3 * s * d, by + 4 * s, 23 * s, 20 * s, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    // Wing with flap
    ctx.save(); ctx.translate(bx - 4 * s * d, by + 4 * s); ctx.rotate(d * (-0.15 + flap * 0.35));
    ctx.fillStyle = "rgba(255,255,255,0.22)";
    ctx.beginPath(); ctx.ellipse(0, 2 * s, 14 * s, 8 * s, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    ctx.restore();
    // Head
    ctx.fillStyle = bodyCol;
    ctx.beginPath(); ctx.arc(bx + 17 * s * d, by - 15 * s, 13 * s, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    // Beak (returns exact tip!)
    const bLen = longBeak ? 74 : 41;
    const tipX = bx + bLen * s * d, tipY = by - 13 * s;
    ctx.fillStyle = longBeak ? C.gold : C.orange;
    ctx.beginPath(); ctx.moveTo(bx + 26 * s * d, by - 20 * s); ctx.lineTo(tipX, tipY); ctx.lineTo(bx + 26 * s * d, by - 8 * s); ctx.closePath(); ctx.fill(); ctx.stroke();
    // Eye
    const ex = bx + 20 * s * d;
    ctx.fillStyle = "#0c121e"; ctx.beginPath(); ctx.arc(ex, by - 17 * s, 3 * s, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = "#fff"; ctx.beginPath(); ctx.arc(ex + 1 * s * d, by - 18 * s, 1.1 * s, 0, Math.PI * 2); ctx.fill();
    ctx.restore();
    return [tipX, tipY];
  }

  function drawDeepFlower(ctx, fx, fy, s, glowAmt = 1) {
    ctx.save();
    ctx.strokeStyle = "#30b266"; ctx.lineWidth = Math.max(4, 7 * s);
    ctx.beginPath(); ctx.moveTo(fx - 12 * s, fy + 16 * s); ctx.lineTo(fx - 12 * s, fy + 66 * s); ctx.stroke();
    ctx.fillStyle = "#34c072"; ctx.strokeStyle = C.mint; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.ellipse(fx - 28 * s, fy + 35 * s, 16 * s, 9 * s, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    ctx.beginPath(); ctx.ellipse(fx + 4 * s, fy + 42 * s, 16 * s, 8 * s, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    // Trumpet tube opening rightward
    ctx.fillStyle = "#e44c88"; ctx.strokeStyle = C.white; ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.moveTo(fx - 46 * s, fy - 18 * s); ctx.lineTo(fx + 38 * s, fy - 42 * s);
    ctx.lineTo(fx + 38 * s, fy + 20 * s); ctx.lineTo(fx - 46 * s, fy + 2 * s); ctx.closePath(); ctx.fill(); ctx.stroke();
    ctx.fillStyle = "#8e2052";
    ctx.beginPath();
    ctx.moveTo(fx - 40 * s, fy - 12 * s); ctx.lineTo(fx + 34 * s, fy - 32 * s);
    ctx.lineTo(fx + 34 * s, fy + 10 * s); ctx.lineTo(fx - 40 * s, fy - 2 * s); ctx.closePath(); ctx.fill();
    ctx.strokeStyle = "#ffbedc"; ctx.lineWidth = 3;
    ctx.beginPath(); ctx.ellipse(fx + 37 * s, fy - 11 * s, 14 * s, 33 * s, 0, 0, Math.PI * 2); ctx.stroke();
    const nx = fx - 26 * s, ny = fy - 6 * s;
    ctx.shadowColor = C.gold; ctx.shadowBlur = 18 * glowAmt;
    ctx.fillStyle = C.gold;
    ctx.beginPath(); ctx.arc(nx, ny, 9 * s, 0, Math.PI * 2); ctx.fill();
    ctx.shadowBlur = 0; ctx.strokeStyle = "#fff"; ctx.lineWidth = 2; ctx.stroke();
    ctx.restore();
    return [nx, ny];
  }

  function drawIcon(ctx, rawIcon, cx, cy, s, t, col = C.sky, label = "") {
    const k = normIcon(rawIcon);
    const lbl = String(label || "").toLowerCase();
    ctx.save();
    if (k === "phone") {
      pill(ctx, cx - 24 * s, cy - 42 * s, 48 * s, 84 * s, 8 * s, "#1a263e", C.white, 3);
      pill(ctx, cx - 19 * s, cy - 31 * s, 38 * s, 58 * s, 4 * s, "#125c98");
      ctx.fillStyle = C.gold;
      ctx.beginPath(); ctx.moveTo(cx - 5 * s, cy - 10 * s); ctx.lineTo(cx - 5 * s, cy + 8 * s); ctx.lineTo(cx + 9 * s, cy - 1 * s); ctx.closePath(); ctx.fill();
      pill(ctx, cx - 14 * s, cy + 16 * s, (10 + 18 * (0.5 + 0.5 * Math.sin(t * 3))) * s, 4 * s, 2, C.mint);
      ctx.fillStyle = C.soft; ctx.beginPath(); ctx.arc(cx, cy + 34.5 * s, 3.5 * s, 0, Math.PI * 2); ctx.fill();
    } else if (k === "laptop") {
      pill(ctx, cx - 36 * s, cy - 28 * s, 72 * s, 46 * s, 6 * s, "#1a263e", C.white, 3);
      ctx.fillStyle = "#14609c"; ctx.fillRect(cx - 30 * s, cy - 22 * s, 60 * s, 34 * s);
      ctx.fillStyle = C.gold; ctx.beginPath(); ctx.moveTo(cx - 6 * s, cy - 12 * s); ctx.lineTo(cx - 6 * s, cy + 4 * s); ctx.lineTo(cx + 10 * s, cy - 4 * s); ctx.closePath(); ctx.fill();
      ctx.fillStyle = "#8298b6"; ctx.strokeStyle = C.white; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.moveTo(cx - 46 * s, cy + 20 * s); ctx.lineTo(cx + 46 * s, cy + 20 * s); ctx.lineTo(cx + 38 * s, cy + 32 * s); ctx.lineTo(cx - 38 * s, cy + 32 * s); ctx.closePath(); ctx.fill(); ctx.stroke();
    } else if (k === "router") {
      ctx.strokeStyle = C.white; ctx.lineWidth = Math.max(2, 4 * s);
      ctx.beginPath(); ctx.moveTo(cx - 22 * s, cy + 2 * s); ctx.lineTo(cx - 32 * s, cy - 36 * s); ctx.moveTo(cx + 22 * s, cy + 2 * s); ctx.lineTo(cx + 32 * s, cy - 36 * s); ctx.stroke();
      for (let i = 0; i < 2; i++) {
        const rr = (14 + i * 12 + ((t * 14) % 10)) * s;
        ctx.strokeStyle = hexA(C.mint, Math.max(0.2, 0.85 - ((t * 14) % 10) / 14)); ctx.lineWidth = 2;
        ctx.beginPath(); ctx.arc(cx, cy - 36 * s, rr, Math.PI * 1.22, Math.PI * 1.78); ctx.stroke();
      }
      pill(ctx, cx - 38 * s, cy + 2 * s, 76 * s, 28 * s, 7 * s, "#24344e", C.mint, 3);
      for (let i = 0; i < 3; i++) {
        const on = Math.floor(t * 4 + i) % 2 === 0;
        ctx.fillStyle = on ? C.mint : "#345c52"; ctx.shadowColor = C.mint; ctx.shadowBlur = on ? 8 : 0;
        ctx.beginPath(); ctx.arc(cx - 14 * s + i * 14 * s, cy + 16 * s, 3.8 * s, 0, Math.PI * 2); ctx.fill();
      }
    } else if (k === "tower") {
      ctx.strokeStyle = C.sky; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.moveTo(cx, cy - 38 * s); ctx.lineTo(cx - 24 * s, cy + 38 * s); ctx.lineTo(cx + 24 * s, cy + 38 * s); ctx.closePath();
      ctx.moveTo(cx - 16 * s, cy + 14 * s); ctx.lineTo(cx + 16 * s, cy + 14 * s);
      ctx.moveTo(cx - 9 * s, cy - 10 * s); ctx.lineTo(cx + 9 * s, cy - 10 * s); ctx.stroke();
      ctx.shadowColor = C.coral; ctx.shadowBlur = 12; ctx.fillStyle = C.coral;
      ctx.beginPath(); ctx.arc(cx, cy - 38 * s, 6 * s, 0, Math.PI * 2); ctx.fill(); ctx.shadowBlur = 0;
      for (let i = 0; i < 2; i++) {
        const rr = (18 + i * 14 + ((t * 16) % 12)) * s;
        ctx.strokeStyle = C.sky; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.arc(cx, cy - 38 * s, rr, -0.7, 0.7); ctx.stroke();
        ctx.beginPath(); ctx.arc(cx, cy - 38 * s, rr, Math.PI - 0.7, Math.PI + 0.7); ctx.stroke();
      }
    } else if (k === "server") {
      pill(ctx, cx - 32 * s, cy - 40 * s, 64 * s, 80 * s, 7 * s, "#1a2842", C.lavender, 3);
      for (let i = 0; i < 3; i++) {
        const ry = cy - 26 * s + i * 24 * s;
        pill(ctx, cx - 24 * s, ry, 48 * s, 16 * s, 3, "#2a3a5c", C.soft, 1);
        ctx.fillStyle = Math.floor(t * 5 + i) % 2 === 0 ? C.mint : C.gold;
        ctx.beginPath(); ctx.arc(cx - 15 * s, ry + 8 * s, 3 * s, 0, Math.PI * 2); ctx.fill();
        ctx.strokeStyle = C.sky; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.moveTo(cx - 4 * s, ry + 8 * s); ctx.lineTo(cx + 16 * s, ry + 8 * s); ctx.stroke();
      }
    } else if (k === "earth") {
      ctx.fillStyle = "#1876c2"; ctx.strokeStyle = C.sky; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.arc(cx, cy, 42 * s, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      ctx.fillStyle = "#34b876";
      ctx.beginPath(); ctx.ellipse(cx - 15 * s, cy - 3 * s, 18 * s, 15 * s, 0.3, 0, Math.PI * 2); ctx.fill();
      ctx.beginPath(); ctx.ellipse(cx + 18 * s, cy + 5 * s, 14 * s, 16 * s, -0.2, 0, Math.PI * 2); ctx.fill();
      ctx.strokeStyle = "rgba(185,232,255,0.45)"; ctx.lineWidth = 1.5;
      ctx.beginPath(); ctx.ellipse(cx, cy, 16 * s, 42 * s, 0, 0, Math.PI * 2); ctx.moveTo(cx - 42 * s, cy); ctx.lineTo(cx + 42 * s, cy); ctx.stroke();
    } else if (k === "cloud") {
      ctx.fillStyle = "#e2f0fb"; ctx.strokeStyle = "#7ba3c2"; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(cx - 22 * s, cy + 10 * s, 18 * s, 0, Math.PI * 2); ctx.arc(cx, cy - 4 * s, 23 * s, 0, Math.PI * 2); ctx.arc(cx + 22 * s, cy + 10 * s, 18 * s, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      ctx.fillRect(cx - 22 * s, cy + 8 * s, 44 * s, 20 * s);
    } else if (k === "sun") {
      ctx.shadowColor = C.gold; ctx.shadowBlur = 22;
      for (let i = 0; i < 10; i++) {
        const a = (i * Math.PI) / 5 + t * 0.5;
        ctx.strokeStyle = C.gold; ctx.lineWidth = Math.max(2, 3 * s);
        ctx.beginPath(); ctx.moveTo(cx + Math.cos(a) * 32 * s, cy + Math.sin(a) * 32 * s); ctx.lineTo(cx + Math.cos(a) * 46 * s, cy + Math.sin(a) * 46 * s); ctx.stroke();
      }
      ctx.fillStyle = C.gold; ctx.strokeStyle = "#fff"; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(cx, cy, 25 * s, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    } else if (k === "water") {
      pill(ctx, cx - 42 * s, cy - 24 * s, 84 * s, 58 * s, 8 * s, "#1272b0", C.sky, 3);
      ctx.strokeStyle = "#a5f2ff"; ctx.lineWidth = 3; ctx.beginPath();
      for (let i = 0; i <= 12; i++) {
        const px = cx - 38 * s + i * 6.3 * s, py = cy - 8 * s + Math.sin(i * 0.8 + t * 3.5) * 4 * s;
        i === 0 ? ctx.moveTo(px, py) : ctx.lineTo(px, py);
      } ctx.stroke();
    } else if (k === "drop") {
      ctx.fillStyle = C.sky; ctx.strokeStyle = C.white; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.moveTo(cx, cy - 38 * s); ctx.quadraticCurveTo(cx + 30 * s, cy + 4 * s, cx, cy + 34 * s); ctx.quadraticCurveTo(cx - 30 * s, cy + 4 * s, cx, cy - 38 * s); ctx.fill(); ctx.stroke();
    } else if (k === "fire") {
      ctx.shadowColor = C.orange; ctx.shadowBlur = 18; ctx.fillStyle = C.coral;
      ctx.beginPath(); ctx.moveTo(cx, cy - 42 * s); ctx.quadraticCurveTo(cx + 36 * s, cy + 16 * s, cx, cy + 36 * s); ctx.quadraticCurveTo(cx - 36 * s, cy + 16 * s, cx, cy - 42 * s); ctx.fill();
      ctx.fillStyle = C.gold; ctx.beginPath(); ctx.moveTo(cx, cy - 16 * s); ctx.quadraticCurveTo(cx + 16 * s, cy + 14 * s, cx, cy + 28 * s); ctx.quadraticCurveTo(cx - 16 * s, cy + 14 * s, cx, cy - 16 * s); ctx.fill();
    } else if (k === "ice") {
      ctx.strokeStyle = "#b4eeff"; ctx.lineWidth = Math.max(2, 4 * s);
      for (let i = 0; i < 3; i++) { const a = (i * Math.PI) / 3; ctx.beginPath(); ctx.moveTo(cx - Math.cos(a) * 34 * s, cy - Math.sin(a) * 34 * s); ctx.lineTo(cx + Math.cos(a) * 34 * s, cy + Math.sin(a) * 34 * s); ctx.stroke(); }
      ctx.fillStyle = "#fff"; ctx.beginPath(); ctx.arc(cx, cy, 9 * s, 0, Math.PI * 2); ctx.fill();
    } else if (k === "leaf") {
      ctx.fillStyle = "#2eba72"; ctx.strokeStyle = C.mint; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.moveTo(cx - 34 * s, cy + 24 * s); ctx.quadraticCurveTo(cx - 26 * s, cy - 28 * s, cx + 34 * s, cy - 30 * s); ctx.quadraticCurveTo(cx + 26 * s, cy + 22 * s, cx - 34 * s, cy + 24 * s); ctx.fill(); ctx.stroke();
      ctx.strokeStyle = "#d0fce0"; ctx.beginPath(); ctx.moveTo(cx - 30 * s, cy + 20 * s); ctx.lineTo(cx + 26 * s, cy - 22 * s); ctx.stroke();
    } else if (k === "tree") {
      ctx.fillStyle = "#8a5c36"; ctx.fillRect(cx - 9 * s, cy + 4 * s, 18 * s, 34 * s);
      ctx.fillStyle = "#2cae6c"; ctx.strokeStyle = C.mint; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.ellipse(cx, cy - 8 * s, 34 * s, 26 * s, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    } else if (k === "person") {
      drawFace(ctx, cx, cy - 6 * s, 1.05 * s, false, 1);
    } else if (k === "speaker") {
      ctx.fillStyle = "#405880"; ctx.strokeStyle = C.white; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.moveTo(cx - 30 * s, cy - 12 * s); ctx.lineTo(cx - 10 * s, cy - 12 * s); ctx.lineTo(cx + 12 * s, cy - 32 * s); ctx.lineTo(cx + 12 * s, cy + 32 * s); ctx.lineTo(cx - 10 * s, cy + 12 * s); ctx.lineTo(cx - 30 * s, cy + 12 * s); ctx.closePath(); ctx.fill(); ctx.stroke();
      for (let i = 0; i < 3; i++) {
        ctx.strokeStyle = C.gold; ctx.lineWidth = 2.5;
        ctx.beginPath(); ctx.arc(cx + 8 * s, cy, (18 + i * 10 + ((t * 14) % 8)) * s, -0.75, 0.75); ctx.stroke();
      }
    } else if (k === "wall") {
      ctx.fillStyle = "#9c4a3a"; ctx.strokeStyle = "#e4a692"; ctx.lineWidth = 2;
      ctx.fillRect(cx - 22 * s, cy - 42 * s, 44 * s, 84 * s); ctx.strokeRect(cx - 22 * s, cy - 42 * s, 44 * s, 84 * s);
      ctx.strokeStyle = "#5c2a22"; for (let r = -24; r <= 24; r += 18) { ctx.beginPath(); ctx.moveTo(cx - 22 * s, cy + r * s); ctx.lineTo(cx + 22 * s, cy + r * s); ctx.stroke(); }
    } else if (k === "cable") {
      pill(ctx, cx - 38 * s, cy - 14 * s, 76 * s, 28 * s, 12 * s, "#165c90", C.sky, 3);
      drawPhotons(ctx, cx - 30 * s, cy, cx + 30 * s, cy, t, 95, 26, C.mint, 1);
    } else if (k === "clock") {
      ctx.fillStyle = "#1a2842"; ctx.strokeStyle = C.gold; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.arc(cx, cy, 32 * s, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      const a = t * 1.6;
      ctx.strokeStyle = C.white; ctx.lineWidth = 3; ctx.beginPath(); ctx.moveTo(cx, cy); ctx.lineTo(cx + Math.sin(a) * 20 * s, cy - Math.cos(a) * 20 * s); ctx.stroke();
      ctx.strokeStyle = C.gold; ctx.beginPath(); ctx.moveTo(cx, cy); ctx.lineTo(cx + 14 * s, cy); ctx.stroke();
    } else if (k === "bird") {
      if (lbl.includes("flock")) {
        const later = lbl.includes("later") || lbl.includes("more") || lbl.includes("long");
        drawSingleBird(ctx, cx - 22 * s, cy - 14 * s, s * 0.56, later, later ? C.mint : C.sky, false, Math.sin(t * 7));
        drawSingleBird(ctx, cx + 16 * s, cy - 4 * s, s * 0.58, later, later ? C.mint : C.sky, false, Math.sin(t * 7 + 1));
        drawSingleBird(ctx, cx - 6 * s, cy + 20 * s, s * 0.54, true, later ? C.mint : C.gold, false, Math.sin(t * 7 + 2));
      } else {
        const longB = lbl.includes("long");
        const bc = longB ? C.mint : lbl.includes("short") ? C.orange : C.sky;
        drawSingleBird(ctx, cx - (longB ? 8 : 2) * s, cy + 2 * s * Math.sin(t * 4), s * 1.02, longB, bc, false, Math.sin(t * 8));
      }
    } else if (k === "flower") {
      drawDeepFlower(ctx, cx, cy - 4 * s, s * 0.72, 1);
    } else if (k === "egg") {
      ctx.fillStyle = "#8e5c34"; ctx.strokeStyle = C.gold; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(cx, cy + 6 * s, 32 * s, 0, Math.PI); ctx.fill(); ctx.stroke();
      ctx.fillStyle = C.gold; ctx.strokeStyle = C.white;
      ctx.beginPath(); ctx.arc(cx, cy - 10 * s, 16 * s, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      ctx.fillStyle = "#101622"; ctx.beginPath(); ctx.arc(cx - 5 * s, cy - 12 * s, 2.5 * s, 0, Math.PI * 2); ctx.arc(cx + 5 * s, cy - 12 * s, 2.5 * s, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = C.orange; ctx.beginPath(); ctx.moveTo(cx - 4 * s, cy - 8 * s); ctx.lineTo(cx + 4 * s, cy - 8 * s); ctx.lineTo(cx, cy - 1 * s); ctx.closePath(); ctx.fill();
      ctx.fillStyle = "#f6f2e8"; ctx.beginPath();
      ctx.moveTo(cx - 22 * s, cy + 4 * s); ctx.lineTo(cx - 12 * s, cy - 4 * s); ctx.lineTo(cx - 4 * s, cy + 5 * s);
      ctx.lineTo(cx + 4 * s, cy - 4 * s); ctx.lineTo(cx + 12 * s, cy + 5 * s); ctx.lineTo(cx + 22 * s, cy - 3 * s);
      ctx.lineTo(cx + 20 * s, cy + 19 * s); ctx.lineTo(cx - 20 * s, cy + 19 * s); ctx.closePath(); ctx.fill();
    } else if (k === "battery") {
      pill(ctx, cx - 38 * s, cy - 22 * s, 68 * s, 44 * s, 6 * s, "#1a283e", C.white, 3);
      ctx.fillStyle = C.white; ctx.fillRect(cx + 30 * s, cy - 9 * s, 9 * s, 18 * s);
      for (let i = 0; i < 3; i++) { ctx.fillStyle = i < 2 ? C.mint : C.gold; ctx.fillRect(cx - 30 * s + i * 19 * s, cy - 14 * s, 15 * s, 28 * s); }
    } else if (k === "bulb") {
      ctx.shadowColor = C.gold; ctx.shadowBlur = 20; ctx.fillStyle = C.gold; ctx.strokeStyle = C.white; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(cx, cy - 8 * s, 24 * s, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      ctx.shadowBlur = 0; ctx.fillStyle = "#a0aec0"; ctx.fillRect(cx - 12 * s, cy + 14 * s, 24 * s, 18 * s);
    } else if (k === "car") {
      pill(ctx, cx - 38 * s, cy - 6 * s, 76 * s, 26 * s, 8 * s, C.coral, C.white, 2);
      ctx.fillStyle = C.sky; ctx.beginPath(); ctx.moveTo(cx - 22 * s, cy - 6 * s); ctx.lineTo(cx - 12 * s, cy - 26 * s); ctx.lineTo(cx + 16 * s, cy - 26 * s); ctx.lineTo(cx + 26 * s, cy - 6 * s); ctx.closePath(); ctx.fill(); ctx.stroke();
      ctx.fillStyle = "#1a1e26"; ctx.strokeStyle = C.soft; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.arc(cx - 18 * s, cy + 20 * s, 10 * s, 0, Math.PI * 2); ctx.arc(cx + 18 * s, cy + 20 * s, 10 * s, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    } else if (k === "heart") {
      ctx.fillStyle = C.coral;
      ctx.beginPath(); ctx.arc(cx - 14 * s, cy - 6 * s, 16 * s, 0, Math.PI * 2); ctx.arc(cx + 14 * s, cy - 6 * s, 16 * s, 0, Math.PI * 2); ctx.fill();
      ctx.beginPath(); ctx.moveTo(cx - 28 * s, cy - 1 * s); ctx.lineTo(cx + 28 * s, cy - 1 * s); ctx.lineTo(cx, cy + 34 * s); ctx.closePath(); ctx.fill();
    } else if (k === "diamond") {
      ctx.fillStyle = "rgba(135,224,255,0.75)"; ctx.strokeStyle = C.white; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.moveTo(cx - 20 * s, cy - 22 * s); ctx.lineTo(cx + 20 * s, cy - 22 * s); ctx.lineTo(cx + 34 * s, cy - 6 * s); ctx.lineTo(cx, cy + 34 * s); ctx.lineTo(cx - 34 * s, cy - 6 * s); ctx.closePath(); ctx.fill(); ctx.stroke();
    } else if (k === "dna") {
      for (let i = 0; i < 16; i++) {
        const y1 = cy - 34 * s + i * 4.5 * s, xa = cx + Math.sin(i * 0.55 + t * 2) * 18 * s, xb = cx - Math.sin(i * 0.55 + t * 2) * 18 * s;
        if (i % 3 === 0) { ctx.strokeStyle = C.gold; ctx.lineWidth = 2; ctx.beginPath(); ctx.moveTo(xa, y1); ctx.lineTo(xb, y1); ctx.stroke(); }
        ctx.fillStyle = C.sky; ctx.beginPath(); ctx.arc(xa, y1, 3 * s, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = C.mint; ctx.beginPath(); ctx.arc(xb, y1, 3 * s, 0, Math.PI * 2); ctx.fill();
      }
    } else if (k === "atom") {
      for (const ang of [0, 60, 120]) {
        ctx.save(); ctx.translate(cx, cy); ctx.rotate((ang * Math.PI) / 180);
        ctx.strokeStyle = C.sky; ctx.lineWidth = 2; ctx.beginPath(); ctx.ellipse(0, 0, 38 * s, 14 * s, 0, 0, Math.PI * 2); ctx.stroke(); ctx.restore();
      }
      ctx.shadowColor = C.coral; ctx.shadowBlur = 14; ctx.fillStyle = C.gold;
      ctx.beginPath(); ctx.arc(cx, cy, 8 * s, 0, Math.PI * 2); ctx.fill();
    } else if (k === "magnet") {
      ctx.strokeStyle = C.coral; ctx.lineWidth = Math.max(6, 13 * s);
      ctx.beginPath(); ctx.arc(cx, cy + 4 * s, 21 * s, 0, Math.PI); ctx.stroke();
      ctx.fillStyle = C.coral; ctx.fillRect(cx - 28 * s, cy - 26 * s, 14 * s, 30 * s);
      ctx.fillStyle = C.sky; ctx.fillRect(cx + 14 * s, cy - 26 * s, 14 * s, 30 * s);
      txt(ctx, "N", cx - 21 * s, cy - 11 * s, FONT(Math.round(13 * s)), "#fff");
      txt(ctx, "S", cx + 21 * s, cy - 11 * s, FONT(Math.round(13 * s)), "#fff");
    } else if (k === "flask") {
      ctx.fillStyle = "#163048"; ctx.strokeStyle = C.white; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.moveTo(cx - 10 * s, cy - 34 * s); ctx.lineTo(cx + 10 * s, cy - 34 * s); ctx.lineTo(cx + 10 * s, cy - 8 * s);
      ctx.lineTo(cx + 32 * s, cy + 34 * s); ctx.lineTo(cx - 32 * s, cy + 34 * s); ctx.lineTo(cx - 10 * s, cy - 8 * s); ctx.closePath(); ctx.fill(); ctx.stroke();
      ctx.fillStyle = C.mint; ctx.beginPath(); ctx.moveTo(cx - 20 * s, cy + 10 * s); ctx.lineTo(cx + 20 * s, cy + 10 * s); ctx.lineTo(cx + 28 * s, cy + 30 * s); ctx.lineTo(cx - 28 * s, cy + 30 * s); ctx.closePath(); ctx.fill();
    } else if (k === "house") {
      ctx.fillStyle = C.coral; ctx.strokeStyle = C.white; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.moveTo(cx, cy - 40 * s); ctx.lineTo(cx - 40 * s, cy - 6 * s); ctx.lineTo(cx + 40 * s, cy - 6 * s); ctx.closePath(); ctx.fill(); ctx.stroke();
      ctx.fillStyle = "#e0d4c0"; ctx.fillRect(cx - 30 * s, cy - 6 * s, 60 * s, 42 * s); ctx.strokeRect(cx - 30 * s, cy - 6 * s, 60 * s, 42 * s);
      ctx.fillStyle = "#603e28"; ctx.fillRect(cx - 8 * s, cy + 8 * s, 16 * s, 28 * s);
    } else if (k === "arrow" || k === "vector") {
      ctx.strokeStyle = col; ctx.fillStyle = col; ctx.lineWidth = Math.max(4, 6 * s); ctx.lineCap = "round";
      const ax0 = cx - 28 * s, ax1 = cx + 22 * s;
      ctx.beginPath(); ctx.moveTo(ax0, cy); ctx.lineTo(ax1, cy); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(cx + 34 * s, cy); ctx.lineTo(cx + 12 * s, cy - 15 * s); ctx.lineTo(cx + 12 * s, cy + 15 * s); ctx.closePath(); ctx.fill();
    } else if (k === "block") {
      pill(ctx, cx - 34 * s, cy - 26 * s, 68 * s, 52 * s, 9 * s, "#e6f7ef", C.emerald, 3);
      txt(ctx, "MASS", cx, cy - 5 * s, FONT(Math.round(12 * s)), C.emerald);
      txt(ctx, "m", cx, cy + 12 * s, FONT(Math.round(15 * s)), C.white);
    } else {
      ctx.shadowColor = col; ctx.shadowBlur = 18; ctx.fillStyle = col; ctx.strokeStyle = C.white; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.arc(cx, cy, 24 * s, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    }
    ctx.restore();
  }

  function drawLink(ctx, p0, p1, style, label, dir, col, t, arcOver = false, skipBarrier = false) {
    const dx = p1[0] - p0[0], dy = p1[1] - p0[1], L = Math.hypot(dx, dy);
    if (L < 24) return;
    const ux = dx / L, uy = dy / L, pad = Math.min(56, L * 0.25);
    const ax = p0[0] + ux * pad, ay = p0[1] + uy * pad;
    const bx = p1[0] - ux * pad, by = p1[1] - uy * pad;
    const mx = (ax + bx) * 0.5, my = (ay + by) * 0.5;

    if (arcOver) {
      const sa = [p0[0] + ux * 22, p0[1] - 58], sb = [p1[0] - ux * 22, p1[1] - 58];
      const peakY = Math.min(sa[1], sb[1]) - 64;
      const arcCol = style === "block" ? C.coral : col;
      ctx.save(); ctx.strokeStyle = arcCol; ctx.lineWidth = 3;
      if (style === "block") ctx.setLineDash([10, 8]);
      else { ctx.shadowColor = arcCol; ctx.shadowBlur = 10; }
      ctx.beginPath(); ctx.moveTo(sa[0], sa[1]); ctx.quadraticCurveTo(mx, peakY, sb[0], sb[1]); ctx.stroke();
      ctx.restore();
      arrowHead(ctx, sb[0], sb[1], sb[0] - mx, sb[1] - peakY, arcCol, 11);
      if (label) {
        ctx.font = FONT(13);
        const hw = Math.max(44, ctx.measureText(label.slice(0, 22)).width / 2 + 13);
        const ly = (sa[1] + 2 * peakY + sb[1]) * 0.25 - 18;
        pill(ctx, mx - hw, ly - 13, hw * 2, 26, 8, "#ffffff", arcCol, 2);
        txt(ctx, label.slice(0, 22), mx, ly, FONT(13), C.white);
      }
      return;
    }
    if (style === "wave") {
      const nx = -uy, ny = ux;
      ctx.save(); ctx.strokeStyle = col; ctx.lineWidth = 3; ctx.shadowColor = col; ctx.shadowBlur = 10;
      ctx.beginPath();
      for (let i = 0; i <= 36; i++) {
        const f = i / 36, amp = Math.sin(f * Math.PI) * 14 * Math.sin(f * 18 - t * 8);
        const px = lerp(ax, bx, f) + nx * amp, py = lerp(ay, by, f) + ny * amp;
        i === 0 ? ctx.moveTo(px, py) : ctx.lineTo(px, py);
      } ctx.stroke(); ctx.restore();
    } else if (style === "block") {
      const mdx = lerp(ax, bx, 0.52), mdy = lerp(ay, by, 0.52);
      glowLine(ctx, ax, ay, mdx, mdy, C.gold, 4);
      drawPhotons(ctx, ax, ay, mdx, mdy, t, 120, 46, C.gold, 1);
      if (!skipBarrier) pill(ctx, mdx - 8, mdy - 34, 16, 68, 3, C.coral, C.white, 2);
      ctx.strokeStyle = hexA(C.coral, 0.55); ctx.lineWidth = 2; ctx.beginPath(); ctx.moveTo(mdx, mdy); ctx.lineTo(bx, by); ctx.stroke();
    } else {
      glowLine(ctx, ax, ay, bx, by, col, style === "cable" ? 5 : 4);
      if (dir === "fwd" || dir === "both") { drawPhotons(ctx, ax, ay, bx, by, t, 130, 54, col, 1); arrowHead(ctx, bx, by, dx, dy, col, 12); }
      if (dir === "back" || dir === "both") { drawPhotons(ctx, bx, by, ax, ay, t + 0.5, 130, 54, C.gold, 1); arrowHead(ctx, ax, ay, -dx, -dy, C.gold, 12); }
    }
    if (label) {
      ctx.font = FONT(13);
      const s = label.slice(0, 22), hw = Math.max(44, ctx.measureText(s).width / 2 + 13);
      pill(ctx, mx - hw, my - 39, hw * 2, 26, 8, "#ffffff", col, 2);
      txt(ctx, s, mx, my - 26, FONT(13), C.white);
    }
  }

  function drawBg(ctx) {
    const g = ctx.createLinearGradient(0, 0, 0, H);
    g.addColorStop(0, "#f5fbf7"); g.addColorStop(1, "#eaf4ee");
    ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
    const rg = ctx.createRadialGradient(W * 0.5, H * 0.42, 60, W * 0.5, H * 0.42, W * 0.58);
    rg.addColorStop(0, "rgba(16,185,129,0.06)"); rg.addColorStop(1, "rgba(255,255,255,0)");
    ctx.fillStyle = rg; ctx.fillRect(0, 0, W, H);
  }

  function drawHeaderAndProgress(ctx, spec, sc, now, totalDur, u, accent, sIdx = 0, nSc = 1) {
    txt(ctx, String(spec.topic || "VISUAL EXPLAINER").toUpperCase(), 48, 26, FONT(12.5), C.mint, "left");
    const title = sc.heading || spec.title || "";
    txt(ctx, title.slice(0, 48), 48, 56, FONT(title.length <= 34 ? 28 : 22), C.white, "left");
    if (nSc > 1) {
      pill(ctx, 1022, 30, 110, 28, 14, "#e6f7ef", C.mint, 1.5);
      txt(ctx, `SCENE ${sIdx + 1} / ${nSc}`, 1077, 44, FONT(11.5), C.emerald);
    }
    txt(ctx, `${String(Math.floor(now)).padStart(2, "0")}s / ${String(Math.round(totalDur)).padStart(2, "0")}s`, 1232, 44, FONT(16.5), C.soft, "right");
    // Chapter progress track with crisp divider pips
    pill(ctx, 46, 691, 1188, 12, 6, "#d2e8dc");
    const pw = 1188 * clamp(u);
    if (pw > 10) {
      const pg = ctx.createLinearGradient(46, 0, 46 + pw, 0);
      pg.addColorStop(0, "#10b981"); pg.addColorStop(1, "#047857");
      pill(ctx, 46, 691, pw, 12, 6, pg);
    }
    if (nSc > 1) {
      for (let i = 1; i < nSc; i++) {
        const dx = 46 + (i / nSc) * 1188;
        ctx.fillStyle = "rgba(255,255,255,0.85)";
        ctx.fillRect(dx - 1, 691, 2, 12);
      }
    }
  }

  function drawTeacherBar(ctx, text, p, t, isPlaying) {
    pill(ctx, 46, 588, 1188, 88, 16, "#ffffff", "#b8dac8", 2);
    const ax = 92, ay = 632;
    ctx.fillStyle = "#e6f7ef"; ctx.strokeStyle = C.mint; ctx.lineWidth = 2.5;
    ctx.beginPath(); ctx.arc(ax, ay, 24, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    ctx.fillStyle = C.emerald; ctx.beginPath(); ctx.arc(ax, ay - 6, 7, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = C.mint; ctx.beginPath(); ctx.arc(ax, ay + 14, 13, Math.PI, 0); ctx.fill();
    for (let i = 0; i < 4; i++) {
      const amp = isPlaying ? 5 + 10 * Math.abs(Math.sin(t * (7.2 + i * 1.8) + i * 0.85)) : 4;
      pill(ctx, 130 + i * 7, ay - amp, 4, amp * 2, 2, i % 2 === 0 ? C.mint : "#10b981");
    }
    const words = String(text || "").split(/\s+/).filter(Boolean);
    if (!words.length) return;
    const active = Math.min(words.length - 1, Math.floor(clamp(p / 0.94) * words.length));
    const f = FONT(20); ctx.font = f;
    const sw = ctx.measureText(" ").width * 1.28;
    const lines = []; let cur = [], curW = 0;
    words.forEach((w, idx) => {
      const ww = ctx.measureText(w).width, need = cur.length ? curW + sw + ww : ww;
      if (need <= 1030) { cur.push([idx, w, ww]); curW = need; }
      else { lines.push([cur, curW]); cur = [[idx, w, ww]]; curW = ww; }
    });
    if (cur.length) lines.push([cur, curW]);
    const shown = lines.slice(0, 2);
    let y = 632 - (shown.length - 1) * 16;
    for (const [ln, lw] of shown) {
      let x = 696 - lw / 2;
      for (const [idx, w, ww] of ln) {
        if (idx === active) {
          pill(ctx, x - 4, y - 14, ww + 8, 30, 8, C.mint, C.emerald, 1);
          txt(ctx, w, x, y, f, "#ffffff", "left");
        } else {
          txt(ctx, w, x, y, f, idx < active ? C.white : "#7a9889", "left");
        }
        x += ww + sw;
      }
      y += 33;
    }
  }

  function renderBeakReach(ctx, lp, t) {
    const fly = easeOut(clamp(lp / 0.38)), reach = clamp((lp - 0.36) / 0.18), s = 1.48;
    const stages = [
      [46, 98, 576, 416, true, C.mint, "LONG BEAK  —  CAN REACH NECTAR"],
      [658, 98, 576, 416, false, C.coral, "SHORT BEAK  —  CAN'T REACH"],
    ];
    for (const [x, y, w, h, isLong, col, hdr] of stages) {
      const cx = x + w * 0.5;
      pill(ctx, x, y, w, h, 20, C.card, hexA(col, 0.72), 2);
      pill(ctx, x + 20, y + 18, w - 40, 40, 12, tint(col, 0.24), col, 2);
      txt(ctx, hdr, cx, y + 38, FONT(18), col);
      const fx = x + 150, fy = 312;
      const [nx, ny] = drawDeepFlower(ctx, fx, fy, s, 1 + (isLong && reach > 0.2 ? 0.3 * Math.sin(t * 7) : 0));
      txt(ctx, "NECTAR", fx - 38, fy - 58, FONT(13), C.gold);
      ctx.strokeStyle = C.gold; ctx.lineWidth = 2; ctx.beginPath(); ctx.moveTo(fx - 38, fy - 48); ctx.lineTo(nx, ny - 14); ctx.stroke();
      const bx = lerp(x + w - 92, isLong ? nx + 74 * s : fx + 102 * s, fly);
      const bob = 4 * Math.sin(t * 6) * (1 - 0.65 * fly) + (!isLong && reach > 0.2 ? 3 * Math.sin(t * 8) : 0);
      const by = ny + 13 * s + bob;
      const [tipX, tipY] = drawSingleBird(ctx, bx, by, s, isLong, isLong ? C.mint : C.orange, true, fly < 0.96 ? Math.sin(t * 14) : 0.25 * Math.sin(t * 6));
      if (reach > 0.05) {
        if (isLong) {
          drawPhotons(ctx, nx, ny, bx - 28, tipY, t, 120, 32, C.gold, 1);
          pill(ctx, x + 36, y + h - 68, w - 72, 46, 12, tint(C.mint, 0.28), C.mint, 2);
          txt(ctx, "REACHES NECTAR  •  GETS FOOD!", cx, y + h - 45, FONT(18), C.mint);
        } else {
          const gx0 = nx + 14, gx1 = tipX - 6;
          if (gx1 > gx0 + 10) {
            ctx.strokeStyle = C.coral; ctx.lineWidth = 4; ctx.beginPath(); ctx.moveTo(gx0, ny); ctx.lineTo(gx1, ny); ctx.stroke();
            arrowHead(ctx, gx0, ny, -1, 0, C.coral, 10); arrowHead(ctx, gx1, ny, 1, 0, C.coral, 10);
            pill(ctx, (gx0 + gx1) * 0.5 - 38, ny - 44, 76, 24, 8, "#ffe4e8", C.coral, 2);
            txt(ctx, "GAP!", (gx0 + gx1) * 0.5, ny - 32, FONT(13), C.coral);
          }
          pill(ctx, x + 36, y + h - 68, w - 72, 46, 12, tint(C.coral, 0.28), C.coral, 2);
          txt(ctx, "TOO SHORT  •  MISSES NECTAR!", cx, y + h - 45, FONT(18), C.coral);
        }
      } else {
        pill(ctx, x + 56, y + h - 66, w - 112, 42, 12, C.cardAlt, C.border, 2);
        txt(ctx, "Flying in to reach nectar...", cx, y + h - 45, FONT(16), C.soft);
      }
    }
    pill(ctx, 46, 530, 1188, 44, 12, "#e6f7ef", C.mint, 2);
    txt(ctx, "Longer beak reaches nectar inside the deep flower  •  Shorter beak stops short!", 640, 552, FONT(18), C.white);
  }

  function renderOpticsRealLife(ctx, sIdx, lp, t) {
    if (sIdx <= 1) {
      // Reflection: Mirror shows your face + ball bouncing off wall
      pill(ctx, 46, 98, 644, 416, 18, C.card, hexA(C.gold, 0.7), 2);
      txt(ctx, "REAL LIFE:  A Mirror Shows Your Face", 368, 134, FONT(22), C.gold);
      ctx.fillStyle = "rgba(168,222,255,0.85)"; ctx.fillRect(456, 184, 18, 272);
      ctx.strokeStyle = C.sky; ctx.lineWidth = 2.5; ctx.strokeRect(456, 184, 18, 272);
      drawFace(ctx, 232, 326, 1.5, false, 1); drawFace(ctx, 586, 326, 1.4, true, 0.8);
      glowLine(ctx, 258, 340, 456, 326, C.gold, 4); drawPhotons(ctx, 258, 340, 456, 326, t, 150, 56, C.gold, 1);
      glowLine(ctx, 456, 326, 250, 322, C.orange, 4); drawPhotons(ctx, 456, 326, 250, 322, t, 150, 56, C.orange, 1);
      txt(ctx, "YOU", 232, 476, FONT(14), C.white); txt(ctx, "MIRROR", 465, 476, FONT(14), C.sky); txt(ctx, "YOUR FACE", 586, 476, FONT(14), C.gold);
      pill(ctx, 716, 98, 518, 416, 18, C.card, hexA(C.orange, 0.7), 2);
      txt(ctx, "THINK OF A BALL OFF A WALL", 975, 134, FONT(22), C.orange);
      const cx = 975, wy = 418, ang = sIdx === 1 ? 40 : 40 + 10 * Math.sin(t * 1.4), th = (ang * Math.PI) / 180;
      ctx.fillStyle = "rgba(125,190,240,0.75)"; ctx.fillRect(766, wy, 418, 18);
      ctx.save(); ctx.setLineDash([8, 8]); ctx.strokeStyle = "rgba(195,215,240,0.65)"; ctx.beginPath(); ctx.moveTo(cx, 204); ctx.lineTo(cx, wy); ctx.stroke(); ctx.restore();
      const ps = [cx - Math.sin(th) * 165, wy - Math.cos(th) * 165], pe = [cx + Math.sin(th) * 165, wy - Math.cos(th) * 165];
      glowLine(ctx, ps[0], ps[1], cx, wy, C.gold, 4); glowLine(ctx, cx, wy, pe[0], pe[1], C.orange, 4);
      const cyc = (t * 0.75) % 1;
      const bx = cyc < 0.5 ? lerp(ps[0], cx, cyc * 2) : lerp(cx, pe[0], (cyc - 0.5) * 2);
      const by = cyc < 0.5 ? lerp(ps[1], wy - 10, cyc * 2) : lerp(wy - 10, pe[1], (cyc - 0.5) * 2);
      ctx.fillStyle = C.gold; ctx.strokeStyle = C.white; ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(bx, by, 10, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      pill(ctx, cx - 134, 314, 110, 32, 9, "#fef3c7", C.gold, 2); txt(ctx, `IN: ${Math.round(ang)}°`, cx - 79, 330, FONT(14), C.gold);
      pill(ctx, cx + 24, 314, 110, 32, 9, "#ffedd5", C.orange, 2); txt(ctx, `OUT: ${Math.round(ang)}°`, cx + 79, 330, FONT(14), C.orange);
      pill(ctx, 46, 530, 1188, 44, 12, "#e6f7ef", C.mint, 2);
      txt(ctx, "Everyday Reflection:   Mirror   •   Calm Pond (shows your face)   •   Shiny Spoon", 640, 552, FONT(18), C.white);
    } else if (sIdx <= 3) {
      // Refraction: Bent straw + slowing light
      pill(ctx, 46, 98, 608, 416, 18, C.card, hexA(C.mint, 0.7), 2);
      txt(ctx, "REAL LIFE:  Why a Straw Looks Bent", 350, 134, FONT(22), C.mint);
      ctx.fillStyle = "rgba(26,126,184,0.6)"; ctx.fillRect(232, 316, 256, 152);
      ctx.strokeStyle = C.coral; ctx.lineWidth = 14; ctx.beginPath(); ctx.moveTo(292, 188); ctx.lineTo(352, 316); ctx.lineTo(412, 460); ctx.stroke();
      ctx.strokeStyle = C.sky; ctx.lineWidth = 3; ctx.beginPath(); ctx.moveTo(228, 224); ctx.lineTo(228, 470); ctx.lineTo(492, 470); ctx.lineTo(492, 224); ctx.stroke();
      glowLine(ctx, 398, 440, 446, 316, C.mint, 4); drawPhotons(ctx, 398, 440, 446, 316, t, 90, 48, C.mint, 1);
      glowLine(ctx, 446, 316, 576, 268, C.sky, 4); drawPhotons(ctx, 446, 316, 576, 268, t, 175, 58, C.sky, 1);
      ctx.fillStyle = C.white; ctx.beginPath(); ctx.ellipse(594, 266, 20, 12, 0, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = "#24629e"; ctx.beginPath(); ctx.arc(590, 266, 7, 0, Math.PI * 2); ctx.fill();
      txt(ctx, "YOUR EYE", 594, 294, FONT(13), C.soft);
      pill(ctx, 680, 98, 554, 416, 18, C.card, hexA(C.sky, 0.7), 2);
      txt(ctx, "WHY?  Light Slows Down in Water!", 957, 134, FONT(22), C.sky);
      ctx.fillStyle = "rgba(18,92,146,0.6)"; ctx.fillRect(716, 296, 482, 168);
      const cx = 957, th1 = (40 * Math.PI) / 180, th2 = (28.9 * Math.PI) / 180;
      glowLine(ctx, cx - Math.sin(th1) * 140, 296 - Math.cos(th1) * 140, cx, 296, C.sky, 4);
      drawPhotons(ctx, cx - Math.sin(th1) * 140, 296 - Math.cos(th1) * 140, cx, 296, t, 185, 62, C.sky, 1);
      glowLine(ctx, cx, 296, cx + Math.sin(th2) * 160, 446, C.mint, 4);
      drawPhotons(ctx, cx, 296, cx + Math.sin(th2) * 160, 446, t, 96, 42, C.mint, 1);
      pill(ctx, cx - 122, 224, 104, 32, 9, "#e0f2fe", C.sky, 2); txt(ctx, "40° in air", cx - 70, 240, FONT(13), C.sky);
      pill(ctx, cx + 18, 360, 126, 32, 9, "#e6f7ef", C.mint, 2); txt(ctx, "29° in water", cx + 81, 376, FONT(13), C.mint);
      pill(ctx, 46, 530, 1188, 44, 12, "#e6f7ef", C.mint, 2);
      txt(ctx, "Everyday Refraction:   Bent Straw in Water   •   Shallow Pool Illusion   •   Eyeglasses", 640, 552, FONT(18), C.white);
    } else if (sIdx === 4) {
      const cols = [
        ["REFLECTION  (Bounce)", C.gold, 66, 550, [["Does light go inside?", "NO — bounces off top", false], ["Does speed change?", "NO — stays in air", false], ["Does direction change?", "YES — flips back", true]]],
        ["REFRACTION  (Bend Inside)", C.mint, 664, 550, [["Does light go inside?", "YES — enters water/glass", true], ["Does speed change?", "YES — slows down", true], ["Does direction change?", "YES — bends path", true]]],
      ];
      for (const [hdr, col, x, w, rows] of cols) {
        pill(ctx, x, 116, w, 354, 18, C.card, col, 2);
        pill(ctx, x + 20, 136, w - 40, 46, 12, tint(col, 0.24), col, 2);
        txt(ctx, hdr, x + w * 0.5, 159, FONT(22), col);
        rows.forEach(([q, a, yes], i) => {
          const yy = 212 + i * 78;
          pill(ctx, x + 20, yy, w - 40, 58, 11, C.cardAlt, C.border, 1);
          txt(ctx, q, x + 36, yy + 29, FONT(17), C.soft, "left");
          const bc = yes ? C.mint : C.coral, bx = x + w - 46;
          ctx.fillStyle = tint(bc, 0.26); ctx.strokeStyle = bc; ctx.lineWidth = 2;
          ctx.beginPath(); ctx.arc(bx, yy + 29, 13, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
          yes ? drawCheck(ctx, bx, yy + 29, 11, bc, 3) : drawCross(ctx, bx, yy + 29, 10, bc, 3);
          txt(ctx, a, bx - 22, yy + 29, FONT(17), C.white, "right");
        });
      }
      pill(ctx, 118, 492, 1044, 72, 16, "#e6f7ef", C.mint, 2);
      txt(ctx, "Did light BOUNCE back (Reflection)  OR  GO inside & BEND (Refraction)?", 640, 528, FONT(22), C.emerald);
    } else {
      // Calm water vs cut diamond (live rays, no quiz!)
      pill(ctx, 46, 104, 576, 408, 18, C.card, C.gold, 2);
      txt(ctx, "CALM WATER  (Shows Your Face)", 334, 138, FONT(22), C.gold);
      ctx.fillStyle = "rgba(22,108,164,0.68)"; ctx.fillRect(86, 326, 496, 94);
      drawFace(ctx, 200, 244, 1.05, false, 1); drawFace(ctx, 386, 364, 0.66, true, 0.85);
      glowLine(ctx, 226, 260, 316, 326, C.gold, 4); glowLine(ctx, 316, 326, 420, 224, C.orange, 4);
      drawPhotons(ctx, 226, 260, 316, 326, t, 140, 50, C.gold, 1); drawPhotons(ctx, 316, 326, 420, 224, t, 140, 50, C.orange, 1);
      pill(ctx, 98, 444, 472, 46, 12, "#fef3c7", C.gold, 2); txt(ctx, "Light BOUNCES off top  →  REFLECTION!", 334, 467, FONT(18), C.gold);

      pill(ctx, 658, 104, 576, 408, 18, C.card, C.sky, 2);
      txt(ctx, "CUT DIAMOND  (Shines & Sparkles!)", 946, 138, FONT(22), C.sky);
      const cx = 946, cy = 304, r = 98;
      ctx.fillStyle = "rgba(135,224,255,0.34)"; ctx.strokeStyle = C.sky; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.moveTo(cx - r * 0.56, cy - r * 0.42); ctx.lineTo(cx + r * 0.56, cy - r * 0.42); ctx.lineTo(cx + r * 0.88, cy - r * 0.08); ctx.lineTo(cx, cy + r * 0.9); ctx.lineTo(cx - r * 0.88, cy - r * 0.08); ctx.closePath(); ctx.fill(); ctx.stroke();
      glowLine(ctx, cx - 93, cy - 90, cx - 24, cy - 33, C.sky, 3);
      glowLine(ctx, cx - 24, cy - 33, cx - 33, cy + 41, C.mint, 3);
      glowLine(ctx, cx - 33, cy + 41, cx + 35, cy + 37, C.gold, 3);
      glowLine(ctx, cx + 35, cy + 37, cx + 70, cy - 92, C.white, 3);
      drawPhotons(ctx, cx - 24, cy - 33, cx - 33, cy + 41, t, 90, 42, C.mint, 1);
      drawPhotons(ctx, cx - 33, cy + 41, cx + 35, cy + 37, t, 90, 42, C.gold, 1);
      pill(ctx, 686, 444, 520, 46, 12, "#e6f7ef", C.mint, 2); txt(ctx, "Enters (REFRACTION) + bounces inside = BOTH!", 946, 467, FONT(17), C.emerald);
      pill(ctx, 46, 530, 1188, 44, 12, "#e6f7ef", C.mint, 2);
      txt(ctx, "Water shows your face = BOUNCE  •  Diamond sparkles = BEND + TRAP INSIDE!", 640, 552, FONT(18), C.white);
    }
  }

  const STORY_SCENES = new Set([
    "hooke_spring", "archimedes_ship", "pascal_lift", "boyle_bag",
    "bernoulli_wing", "coulomb_spark", "ohm_desk", "faraday_coil",
    "snell_straw", "kepler_orbit", "newton_rocket", "gravity_apple",
    "thermo_pot", "maxwell_tower", "fusion_sun", "energy_coaster",
  ]);

  function drawIllustratedLaw(ctx, box, rawScene, sc, lp, t) {
    const id = String(rawScene || "").toLowerCase();
    if (!STORY_SCENES.has(id)) return false;
    const [bx, by, bw, bh] = box;
    const s = Math.min(bw / 620, bh / 340);
    const cx = bx + bw * 0.5, cy = by + bh * 0.5;
    const p = clamp(lp);

    const pillS = (x, y, w, h, r, fill, stroke = null, lw = 2.2) => {
      ctx.beginPath(); ctx.roundRect(x, y, w, h, r);
      if (fill) { ctx.fillStyle = fill; ctx.fill(); }
      if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = lw; ctx.stroke(); }
    };
    const tagS = (x, y, label, col = C.emerald, bg = "#ffffff") => {
      ctx.font = FONT(13);
      const str = String(label || "").slice(0, 42);
      const tw = Math.max(88, ctx.measureText(str).width + 24);
      pillS(x - tw * 0.5, y - 14, tw, 28, 9, bg, col, 2);
      txt(ctx, str, x, y, FONT(13), col);
    };

    ctx.save();
    ctx.beginPath(); ctx.roundRect(bx + 2, by + 2, bw - 4, bh - 4, 16); ctx.clip();
    ctx.translate(cx, cy);
    ctx.scale(s, s);

    // Scenic backdrop tailored per law (just like OMK_9AnQG2g panels!)
    const isSpace = id === "kepler_orbit" || id === "fusion_sun";
    const isWater = id === "archimedes_ship";
    const bgGrad = ctx.createLinearGradient(0, -170, 0, 170);
    if (isSpace) { bgGrad.addColorStop(0, "#0b132b"); bgGrad.addColorStop(1, "#1c2541"); }
    else if (isWater) { bgGrad.addColorStop(0, "#cfe9ff"); bgGrad.addColorStop(0.54, "#e6f4ff"); bgGrad.addColorStop(0.55, "#1976b8"); bgGrad.addColorStop(1, "#0f548c"); }
    else if (id === "gravity_apple") { bgGrad.addColorStop(0, "#243b55"); bgGrad.addColorStop(0.68, "#486581"); bgGrad.addColorStop(0.69, "#4d9e58"); bgGrad.addColorStop(1, "#357a3f"); }
    else { bgGrad.addColorStop(0, "#f2faf5"); bgGrad.addColorStop(1, "#e1f0e8"); }
    ctx.fillStyle = bgGrad; ctx.fillRect(-340, -185, 680, 370);

    if (id === "hooke_spring") {
      // Act 1 (0..0.35): Stretch 1 cm -> 5 N | Act 2 (0.35..0.72): Stretch 2 cm -> 10 N (2x!) | Act 3: Compare both!
      pillS(-260, -120, 42, 220, 6, "#b8c7be", "#334e40", 3);
      for (let i = -100; i <= 80; i += 28) { ctx.strokeStyle = "#7c9487"; ctx.lineWidth = 2; ctx.beginPath(); ctx.moveTo(-258, i); ctx.lineTo(-220, i - 14); ctx.stroke(); }
      const p1 = easeOut(clamp(p / 0.34)), p2 = easeOut(clamp((p - 0.36) / 0.34));
      const stretchFrac = 0.45 * p1 + 0.55 * p2;
      const endX = lerp(-60, 120, stretchFrac);
      ctx.strokeStyle = p > 0.40 ? C.coral : "#1f2937"; ctx.lineWidth = 4.5; ctx.lineJoin = "round"; ctx.beginPath();
      ctx.moveTo(-218, -20); ctx.lineTo(-195, -20);
      const coils = 10, span = endX - (-195);
      for (let i = 1; i <= coils; i++) ctx.lineTo(-195 + span * ((i - 0.5) / coils), i % 2 ? -50 : 10);
      ctx.lineTo(endX + 18, -20); ctx.stroke();
      pillS(endX + 18, -56, 78, 72, 10, "#374151", "#111827", 3);
      txt(ctx, p < 0.36 ? "1× Pull" : "2× Pull", endX + 57, -26, FONT(14), "#ffffff");
      txt(ctx, p < 0.36 ? "5 N" : "10 N", endX + 57, -2, FONT(16), C.gold);
      drawVectorArrow(ctx, endX + 104, -20, endX + (p < 0.36 ? 156 : 196), -20, C.coral, p < 0.36 ? "Pull = 5 N" : "2× Pull = 10 N!");
      ctx.strokeStyle = C.mint; ctx.lineWidth = 3; ctx.beginPath(); ctx.moveTo(-60, 74); ctx.lineTo(endX, 74); ctx.stroke();
      arrowHead(ctx, endX, 74, 1, 0, C.mint, 10);
      tagS((-60 + endX) * 0.5, 106, p < 0.36 ? "1 cm stretch" : "2 cm stretch (Double!)", C.emerald);
      if (p >= 0.72) tagS(0, -138, "1 cm → 5 N   |   2 cm → 10 N (Always Proportional)", C.emerald);
    } else if (id === "archimedes_ship") {
      // Act 1: Iron Nail Sinks to Bottom | Act 2: Hollow Steel Boat Displaces Water | Act 3: Floats Up!
      const pSink = easeOut(clamp(p / 0.34));
      const nailY = lerp(-85, 118, pSink);
      ctx.fillStyle = "#475569"; ctx.strokeStyle = "#0f172a"; ctx.lineWidth = 2.5;
      ctx.beginPath(); ctx.roundRect(-245, nailY - 14, 14, 42, 4); ctx.fill(); ctx.stroke();
      if (p < 0.42) tagS(-200, nailY - 36, "Iron Nail → Sinks ↓", C.coral);

      if (p >= 0.34) {
        const pBoat = easeOut(clamp((p - 0.34) / 0.32));
        const boatY = lerp(-40, 12, pBoat) - (p > 0.70 ? easeOut((p - 0.70) / 0.28) * 14 : 0);
        ctx.save(); ctx.translate(65, boatY);
        ctx.fillStyle = "#4b5563"; ctx.strokeStyle = "#111827"; ctx.lineWidth = 3;
        ctx.beginPath(); ctx.moveTo(-105, -20); ctx.lineTo(105, -20); ctx.lineTo(80, 26); ctx.lineTo(-85, 26); ctx.closePath(); ctx.fill(); ctx.stroke();
        ctx.fillStyle = "#e11d48"; ctx.fillRect(-90, 8, 174, 14);
        pillS(-45, -60, 82, 40, 4, "#ffffff", "#111827", 2.5);
        pillS(5, -86, 22, 26, 3, "#f59e0b", "#111827", 2.5);
        ctx.restore();
        if (p >= 0.68) {
          drawVectorArrow(ctx, 65, 125 + boatY, 65, 48 + boatY, C.mint, "Water Pushes Up ↑");
          tagS(-40, -134, "Solid Nail Sinks ↓  |  Air-Filled Boat Floats ↑!", C.emerald);
        } else {
          tagS(65, -108, "Wide Boat Pushes Lots of Water Aside!", C.sky);
        }
      }
    } else if (id === "pascal_lift") {
      // Act 1: Small Finger Press | Act 2: Blue Pressure Travels Pipe | Act 3: Heavy Truck Lifted Up!
      const press = easeOut(clamp(p / 0.36));
      const lift = p >= 0.34 ? easeOut(clamp((p - 0.34) / 0.44)) : 0;
      const yL = lerp(-40, 18, press), yR = lerp(42, -26, lift);
      ctx.fillStyle = "#38bdf8"; ctx.strokeStyle = "#0369a1"; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.roundRect(-210, 62, 420, 44, 12); ctx.fill(); ctx.stroke();
      ctx.fillRect(-190, yL, 48, 84 - yL); ctx.strokeRect(-190, yL, 48, 84 - yL);
      ctx.fillRect(65, yR + 18, 120, 64 - yR); ctx.strokeRect(65, yR + 18, 120, 64 - yR);
      if (p >= 0.25 && p <= 0.72) {
        const px = lerp(-166, 125, clamp((p - 0.25) / 0.42));
        ctx.fillStyle = "#fde047"; ctx.beginPath(); ctx.arc(px, 84, 10, 0, Math.PI * 2); ctx.fill();
      }
      pillS(-194, yL - 14, 56, 16, 4, "#334155", "#0f172a", 2);
      drawVectorArrow(ctx, -166, yL - 78, -166, yL - 22, C.coral, "1. Small Push");
      pillS(36, yR + 4, 178, 16, 5, "#334155", "#0f172a", 2);
      ctx.save(); ctx.translate(125, yR + 4);
      pillS(-68, -42, 136, 40, 10, "#dc2626", "#111827", 2.5);
      pillS(-24, -68, 66, 30, 8, "#fca5a5", "#111827", 2);
      ctx.fillStyle = "#111827"; ctx.beginPath(); ctx.arc(-40, 0, 14, 0, Math.PI * 2); ctx.arc(40, 0, 14, 0, Math.PI * 2); ctx.fill();
      ctx.restore();
      tagS(45, 132, p < 0.35 ? "Push small side down..." : (p < 0.70 ? "Fluid carries same pressure across..." : "Wide side pushes Truck UP ↑!"), C.emerald);
    } else if (id === "boyle_bag") {
      // Act 1: Ground High Squeeze (Normal Bag) | Act 2: High Altitude Low Squeeze | Act 3: Bag Swells Big!
      pillS(-280, -145, 560, 290, 20, "#cbd5e1", "#475569", 3);
      const skyDark = clamp((p - 0.3) / 0.4);
      pillS(115, -108, 118, 152, 54, skyDark > 0.5 ? "#7dd3fc" : "#bae6fd", "#334155", 5);
      ctx.fillStyle = "#ffffff"; ctx.beginPath(); ctx.arc(165, -44 + skyDark * 34, 24, 0, Math.PI * 2); ctx.arc(190, -36 + skyDark * 34, 18, 0, Math.PI * 2); ctx.fill();
      const puff = lerp(0.82, 1.22, easeOut(clamp((p - 0.34) / 0.48)));
      ctx.save(); ctx.translate(-75, 0); ctx.scale(puff, puff);
      pillS(-64, -76, 128, 152, 18, "#60a5fa", "#1e3a8a", 3);
      pillS(-44, -32, 88, 64, 10, "#fef3c7", "#d97706", 2);
      txt(ctx, "CHIPS", 0, 0, FONT(16), "#b45309");
      ctx.restore();
      tagS(-60, 126, p < 0.34 ? "Ground: heavy air squeezes bag tight" : (p < 0.72 ? "High sky: less air squeeze outside..." : "Bag puffs BIG! Less squeeze = more space!"), C.sky);
    } else if (id === "bernoulli_wing") {
      // Act 1: Air arrives & splits | Act 2: Fast Top (Low Pressure) vs Slow Bottom (High Pressure) | Act 3: Wing Rises Up!
      const rise = p >= 0.65 ? easeOut(clamp((p - 0.65) / 0.30)) * 34 : 0;
      const flowX = lerp(-260, 260, clamp(p / 0.85));
      for (let i = -2; i <= 2; i++) {
        const yy = i * 42;
        const col = i <= 0 ? C.sky : C.mint;
        ctx.strokeStyle = col; ctx.lineWidth = 3; ctx.beginPath(); ctx.moveTo(-280, yy);
        if (i <= 0 && i >= -1) ctx.quadraticCurveTo(0, yy - 46 - rise * 0.5, 280, yy);
        else ctx.lineTo(280, yy);
        ctx.stroke();
        const ax = clamp(flowX + (i <= 0 ? 50 : -20), -250, 250);
        const ay = (i <= 0 && i >= -1) ? yy - 26 * (1 - Math.pow(ax / 220, 2)) : yy;
        arrowHead(ctx, ax, ay, 1, 0, col, 9);
      }
      ctx.save(); ctx.translate(0, -rise);
      ctx.fillStyle = "#e2e8f0"; ctx.strokeStyle = "#0f172a"; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.moveTo(-140, 12); ctx.quadraticCurveTo(-40, -56, 150, 10); ctx.quadraticCurveTo(0, 24, -140, 12); ctx.closePath(); ctx.fill(); ctx.stroke();
      if (p >= 0.34) drawVectorArrow(ctx, 0, 74, 0, -84, C.mint, p >= 0.68 ? "WING RISES ↑" : "Bottom Pushes ↑");
      ctx.restore();
      tagS(0, 134, p < 0.34 ? "1. Air splits around wing" : (p < 0.68 ? "2. Fast top air pushes down LESS!" : "3. Stronger bottom pressure lifts wing ↑"), C.emerald);
    } else if (id === "coulomb_spark") {
      pillS(20, -145, 250, 290, 10, "#92400e", "#451a03", 3);
      ctx.fillStyle = "#fbbf24"; ctx.strokeStyle = "#111827"; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.arc(104, 0, 32, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      const approach = easeOut(clamp(p / 0.55));
      const gap = lerp(110, 24, approach);
      ctx.fillStyle = "#fdba74"; ctx.strokeStyle = "#7c2d12"; ctx.lineWidth = 2.5;
      pillS(-290, -24, 210 - gap, 48, 22, "#fdba74", "#7c2d12", 2.5);
      pillS(-110 - gap, -14, 96, 24, 12, "#fdba74", "#7c2d12", 2.5);
      if (p >= 0.48) {
        const sx0 = -14 - gap, sx1 = 72;
        ctx.strokeStyle = C.sky; ctx.lineWidth = 4.5; ctx.beginPath();
        ctx.moveTo(sx0, -2); ctx.lineTo((sx0 + sx1) * 0.5, -16); ctx.lineTo(sx1, 0); ctx.stroke();
      }
      tagS(0, 118, p < 0.45 ? "Hand moves closer to knob..." : "Opposite + and − charges jump & spark!", C.sky);
    } else if (id === "ohm_desk") {
      // Act 1: 1 Battery = Dim Bulb | Act 2: 2x Voltage = Bright Bulb + Fast Current!
      pillS(-280, 74, 560, 76, 8, "#d97706", "#78350f", 3);
      ctx.strokeStyle = "#334155"; ctx.lineWidth = 4.5;
      ctx.beginPath(); ctx.roundRect(-160, -28, 320, 102, 16); ctx.stroke();
      const highV = p >= 0.42;
      drawPhotons(ctx, -160, -28, 160, -28, p * 4, highV ? 220 : 90, 56, C.gold, 1);
      pillS(-205, 22, 108, 46, 8, highV ? "#059669" : "#64748b", "#111827", 2.5);
      txt(ctx, highV ? "2× V  + −" : "1× V  + −", -151, 45, FONT(14), "#ffffff");
      ctx.fillStyle = `rgba(250, 204, 21, ${highV ? 0.55 : 0.18})`; ctx.beginPath(); ctx.arc(135, -36, highV ? 66 : 36, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = highV ? "#fde047" : "#fef08a"; ctx.strokeStyle = "#111827"; ctx.lineWidth = 2.5;
      ctx.beginPath(); ctx.arc(135, -36, 26, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      pillS(119, -12, 32, 22, 4, "#94a3b8", "#111827", 2);
      tagS(0, -122, highV ? "More Voltage Push (2× V) → Brighter Bulb (2× I)!" : "Low Voltage Push (1× V) → Slow Current & Dim Bulb", C.gold);
    } else if (id === "faraday_coil") {
      // Act 1 (0..0.32): STILL = 0 V! | Act 2 (0.32..0.68): SLIDE IN -> +V! | Act 3 (0.68..1.0): PULL OUT -> -V!
      let mx = -185, nang = 0, status = "STILL = 0 Volts!", moving = false;
      if (p >= 0.32 && p < 0.68) {
        const sub = easeOut((p - 0.32) / 0.34);
        mx = lerp(-185, -30, sub); nang = 0.68 * (1 - Math.abs(sub - 0.5) * 0.4); moving = true; status = "Push IN → +Current";
      } else if (p >= 0.68) {
        const sub = easeOut((p - 0.68) / 0.30);
        mx = lerp(-30, -185, sub); nang = -0.68 * (1 - Math.abs(sub - 0.5) * 0.4); moving = true; status = "Pull OUT → Opposite Current!";
      }
      for (let i = 0; i < 7; i++) { ctx.strokeStyle = "#b45309"; ctx.lineWidth = 5; ctx.beginPath(); ctx.ellipse(-10 + i * 18, 0, 14, 52, 0, 0, Math.PI * 2); ctx.stroke(); }
      pillS(mx - 70, -24, 140, 48, 8, "#dc2626", "#111827", 3);
      pillS(mx, -24, 70, 48, 6, "#cbd5e1", "#111827", 3);
      txt(ctx, "N", mx - 35, 0, FONT(18), "#ffffff"); txt(ctx, "S", mx + 35, 0, FONT(18), "#111827");
      ctx.strokeStyle = "#111827"; ctx.lineWidth = 3; ctx.beginPath(); ctx.moveTo(114, 24); ctx.lineTo(175, 24); ctx.stroke();
      pillS(168, -46, 98, 92, 14, "#ffffff", moving ? C.mint : C.coral, 3);
      ctx.strokeStyle = moving ? C.mint : C.coral; ctx.lineWidth = 3.5; ctx.beginPath(); ctx.moveTo(217, 24); ctx.lineTo(217 + Math.sin(nang) * 44, 24 - Math.cos(nang) * 44); ctx.stroke();
      tagS(200, -74, status, moving ? C.mint : C.coral);
      tagS(-30, 114, "Only a MOVING magnet pushes electrons in wire!", C.emerald);
    } else if (id === "snell_straw") {
      // Act 1: Empty Cup = Straight Straw | Act 2: Pour Water In | Act 3: Straw Looks Bent!
      const waterRise = easeOut(clamp((p - 0.30) / 0.38));
      const wTop = lerp(120, -10, waterRise);
      if (waterRise > 0.02) { ctx.fillStyle = "rgba(56, 189, 248, 0.48)"; ctx.fillRect(-100, wTop, 200, 120 - wTop); }
      ctx.strokeStyle = "#0284c7"; ctx.lineWidth = 4;
      ctx.beginPath(); ctx.moveTo(-106, -98); ctx.lineTo(-100, 120); ctx.lineTo(100, 120); ctx.lineTo(106, -98); ctx.stroke();
      const shift = waterRise * 16;
      ctx.strokeStyle = "#e11d48"; ctx.lineWidth = 14; ctx.lineCap = "round";
      ctx.beginPath(); ctx.moveTo(-58, -130); ctx.lineTo(-2, -10); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(-2 + shift, -10); ctx.lineTo(52 + shift, 104); ctx.stroke();
      tagS(0, -148, waterRise < 0.2 ? "Air only → Straw looks completely straight!" : "Water added → Light slows & straw looks bent!", waterRise < 0.2 ? C.emerald : C.coral);
    } else if (id === "kepler_orbit") {
      for (let i = 0; i < 22; i++) { ctx.fillStyle = "#ffffff"; ctx.globalAlpha = 0.65; ctx.fillRect(((i * 97) % 580) - 290, ((i * 61) % 300) - 150, 2.5, 2.5); } ctx.globalAlpha = 1;
      ctx.strokeStyle = "rgba(255,255,255,0.45)"; ctx.lineWidth = 2.5; ctx.setLineDash([7, 7]);
      ctx.beginPath(); ctx.ellipse(0, 0, 220, 106, 0, 0, Math.PI * 2); ctx.stroke(); ctx.setLineDash([]);
      ctx.fillStyle = "#facc15"; ctx.beginPath(); ctx.arc(-68, 0, 34, 0, Math.PI * 2); ctx.fill();
      // Progress smoothly around ellipse from far-slow side (angle=0) to near-fast side (angle=PI)!
      const a = lerp(0, Math.PI * 1.4, p);
      const px = Math.cos(a) * 220, py = Math.sin(a) * 106;
      ctx.fillStyle = "#ef4444"; ctx.strokeStyle = "#ffffff"; ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(px, py, 16, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      tagS(0, 136, px > 40 ? "Far from Sun → Planet orbits SLOWER" : "Near Sun → Stronger pull makes it SPEED UP!", C.gold, "#1e293b");
    } else if (id === "newton_rocket") {
      // Act 1: Sitting on pad | Act 2: Gas pushes DOWN | Act 3: Rocket blasts HIGH UP!
      const fire = clamp((p - 0.25) / 0.25);
      const soar = easeOut(clamp((p - 0.52) / 0.44)) * 96;
      ctx.fillStyle = "#ffffff";
      [-140, -60, 0, 70, 150].forEach((cx0, i) => { ctx.beginPath(); ctx.arc(cx0, 128, 42 + (i % 2) * 14, 0, Math.PI * 2); ctx.fill(); });
      ctx.save(); ctx.translate(0, 22 - soar);
      if (fire > 0.05) {
        ctx.fillStyle = "#f97316"; ctx.beginPath(); ctx.moveTo(-24, 54); ctx.lineTo(0, 54 + 78 * fire); ctx.lineTo(24, 54); ctx.closePath(); ctx.fill();
        ctx.fillStyle = "#fde047"; ctx.beginPath(); ctx.moveTo(-12, 54); ctx.lineTo(0, 54 + 50 * fire); ctx.lineTo(12, 54); ctx.closePath(); ctx.fill();
      }
      ctx.fillStyle = "#dc2626";
      ctx.beginPath(); ctx.moveTo(-26, 20); ctx.lineTo(-52, 62); ctx.lineTo(-22, 54); ctx.closePath(); ctx.fill();
      ctx.beginPath(); ctx.moveTo(26, 20); ctx.lineTo(52, 62); ctx.lineTo(22, 54); ctx.closePath(); ctx.fill();
      pillS(-28, -82, 56, 136, 24, "#ffffff", "#0f172a", 3);
      ctx.fillStyle = "#38bdf8"; ctx.strokeStyle = "#0f172a"; ctx.lineWidth = 2.5; ctx.beginPath(); ctx.arc(0, -30, 14, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      ctx.restore();
      if (p >= 0.25) drawVectorArrow(ctx, 148, -28, 148, 72, C.coral, "1. Gas Pushed DOWN ↓", true);
      if (p >= 0.52) drawVectorArrow(ctx, -148, 42, -148, -68, C.mint, "2. Equal Push UP ↑");
    } else if (id === "gravity_apple") {
      // Act 1: Apple hangs on tree | Act 2: Apple falls straight down ONCE | Act 3: Dashed Earth->Moon link!
      ctx.fillStyle = "#e2e8f0"; ctx.beginPath(); ctx.arc(-165, -72, 36, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = "#cbd5e1"; ctx.beginPath(); ctx.arc(-175, -80, 9, 0, Math.PI * 2); ctx.arc(-150, -60, 7, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = "#78350f"; ctx.fillRect(156, -42, 34, 128);
      ctx.fillStyle = "#16a34a"; ctx.strokeStyle = "#14532d"; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.arc(170, -68, 70, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      const fallP = clamp((p - 0.30) / 0.38);
      const fallY = lerp(-24, 70, Math.pow(fallP, 2));
      ctx.fillStyle = "#dc2626"; ctx.strokeStyle = "#7f1d1d"; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(118, fallY, 14, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      if (p >= 0.30) drawVectorArrow(ctx, 52, fallY - 12, 52, fallY + 34, C.coral, "Gravity ↓");
      if (p >= 0.68) {
        ctx.save(); ctx.setLineDash([7, 7]); ctx.strokeStyle = "#fde047"; ctx.lineWidth = 3;
        ctx.beginPath(); ctx.moveTo(-132, -55); ctx.lineTo(100, 70); ctx.stroke(); ctx.restore();
      }
      tagS(0, 124, p < 0.30 ? "Apple rests on tree..." : (p < 0.68 ? "Branch lets go → Gravity pulls apple ↓" : "Same pull holds Moon in sky orbit!"), C.emerald);
    } else if (id === "thermo_pot") {
      // Act 1: Cold Pot -> Calm | Act 2: Burner ON -> Fast Steam | Act 3: Energy Spread!
      const heat = clamp((p - 0.28) / 0.45);
      pillS(-240, 82, 480, 44, 8, "#475569", "#1e293b", 3);
      ctx.fillStyle = heat > 0.2 ? "#ef4444" : "#94a3b8"; ctx.fillRect(-100, 74, 200, 10);
      pillS(-115, -24, 230, 96, 12, "#cbd5e1", "#1e293b", 3);
      ctx.fillStyle = "#f97316"; ctx.fillRect(-105, -22, 210, 16);
      if (heat > 0.15) {
        for (let i = -2; i <= 2; i++) {
          const sx = i * 42, riseH = 85 * heat;
          ctx.strokeStyle = "rgba(100,116,139,0.6)"; ctx.lineWidth = 3.5; ctx.beginPath();
          ctx.moveTo(sx, -36); ctx.quadraticCurveTo(sx + 10, -36 - riseH * 0.5, sx - 6, -36 - riseH); ctx.stroke();
        }
      }
      tagS(0, -138, heat < 0.2 ? "1. Cold water: tiny slow motion" : "2. Heat added → Faster bouncing & rising steam!", C.coral);
    } else if (id === "maxwell_tower") {
      ctx.fillStyle = "#22c55e"; ctx.beginPath(); ctx.ellipse(0, 185, 360, 86, 0, 0, Math.PI * 2); ctx.fill();
      ctx.strokeStyle = "#dc2626"; ctx.lineWidth = 5;
      ctx.beginPath(); ctx.moveTo(-42, 120); ctx.lineTo(0, -90); ctx.lineTo(42, 120); ctx.moveTo(-26, 48); ctx.lineTo(26, 48); ctx.stroke();
      const waveSpan = easeOut(clamp(p / 0.85)) * 210;
      for (let r = 0; r < 4; r++) {
        const rr = waveSpan * ((r + 1) / 4);
        if (rr < 10) continue;
        ctx.strokeStyle = C.sky; ctx.globalAlpha = Math.max(0.18, 1 - rr / 220); ctx.lineWidth = 3;
        ctx.beginPath(); ctx.arc(0, -90, rr, 0, Math.PI * 2); ctx.stroke();
      } ctx.globalAlpha = 1;
      tagS(0, 134, "Moving electric wave creates magnetic wave & shoots out!", C.sky);
    } else if (id === "fusion_sun") {
      // Act 1: Two nuclei approach -> Act 2: Fuse flash -> Act 3: Huge Light Rays E=mc²!
      const smash = easeOut(clamp(p / 0.45));
      if (p < 0.48) {
        ctx.fillStyle = "#38bdf8"; ctx.beginPath(); ctx.arc(lerp(-140, -12, smash), 0, 24, 0, Math.PI * 2); ctx.arc(lerp(140, 12, smash), 0, 24, 0, Math.PI * 2); ctx.fill();
      } else {
        const burst = easeOut(clamp((p - 0.48) / 0.45));
        for (let a = 0; a < 12; a++) {
          const ang = (a * Math.PI) / 6;
          ctx.strokeStyle = "rgba(250,204,21,0.65)"; ctx.lineWidth = 5;
          ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(Math.cos(ang) * 155 * burst, Math.sin(ang) * 155 * burst); ctx.stroke();
        }
        ctx.fillStyle = "#f97316"; ctx.beginPath(); ctx.arc(0, 0, 68, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = "#fde047"; ctx.beginPath(); ctx.arc(0, 0, 48, 0, Math.PI * 2); ctx.fill();
      }
      tagS(0, 130, p < 0.48 ? "Two atoms rush together..." : "Fused! Tiny lost mass turns into giant Energy E=mc²!", C.gold, "#1e293b");
    } else if (id === "energy_coaster") {
      // Smooth continuous single-pass trip aligned to lp: Peak -> Fast Valley -> Next Climb!
      ctx.fillStyle = "#4ade80";
      ctx.beginPath(); ctx.moveTo(-340, 185); ctx.lineTo(-340, 80);
      ctx.bezierCurveTo(-180, -140, -120, -140, 0, 70);
      ctx.bezierCurveTo(110, 140, 180, -60, 340, -20);
      ctx.lineTo(340, 185); ctx.closePath(); ctx.fill();
      const trackY = (x) => -74 * Math.exp(-Math.pow((x + 165) / 85, 2)) + 74 * Math.exp(-Math.pow((x - 10) / 90, 2)) - 42 * Math.exp(-Math.pow((x - 185) / 95, 2));
      ctx.strokeStyle = "#1e293b"; ctx.lineWidth = 5; ctx.beginPath();
      for (let x = -280; x <= 280; x += 8) x === -280 ? ctx.moveTo(x, trackY(x)) : ctx.lineTo(x, trackY(x));
      ctx.stroke();
      const cx0 = lerp(-190, 195, easeOut(p)), cy0 = trackY(cx0);
      pillS(cx0 - 24, cy0 - 24, 48, 22, 6, "#facc15", "#111827", 2.5);
      // Dynamic PE / KE bars!
      const normPE = clamp((-cy0 + 80) / 160);
      const normKE = 1 - normPE;
      pillS(185, -140, 110, 62, 8, "rgba(255,255,255,0.92)", C.border, 1.5);
      txt(ctx, "PE", 205, -120, FONT(11), C.coral, "left"); pillS(228, -126, Math.max(8, 56 * normPE), 11, 4, C.coral);
      txt(ctx, "KE", 205, -96, FONT(11), C.mint, "left"); pillS(228, -102, Math.max(8, 56 * normKE), 11, 4, C.mint);
      tagS(-165, -120, "Top = High Height Energy (PE)", C.coral);
      tagS(15, 118, cx0 < -60 ? "Starts dropping..." : (cx0 < 90 ? "Bottom = Fastest Speed (KE)!" : "Climbs again: Energy is conserved!"), C.emerald);
    }

    ctx.restore();
    return true;
  }

  function questionVisualDecision(spec, sIdx) {
    const scenes = spec.scenes || [];
    const visCounts = scenes.reduce((acc, s) => {
      const sim = s && s.vis ? String(s.vis.sim || s.vis.scene || "").toLowerCase() : "";
      if (sim && sim !== "none") acc.vis += 1;
      else if (sim === "none") acc.none += 1;
      return acc;
    }, { vis: 0, none: 0 });

    // Never flip split<->full mid-question: keep ONE consistent single-page layout across all scenes!
    if (visCounts.vis > 0 && visCounts.vis >= visCounts.none) {
      const curVis = scenes[sIdx] && scenes[sIdx].vis;
      if (curVis && String(curVis.sim || curVis.scene || "").toLowerCase() !== "none") return curVis;
      const firstVis = scenes.find((s) => s && s.vis && String(s.vis.sim || s.vis.scene || "").toLowerCase() !== "none");
      return (firstVis && firstVis.vis) || { sim: "none" };
    }
    if (visCounts.none > 0 || scenes.some((s) => s && s.vis)) {
      return { sim: "none" };
    }

    // Legacy fallback ONLY when physical contact/ray/circuit geometry is strictly needed
    const fullBlob = `${spec.title || ""} ${spec.topic || ""} ${(spec.question && spec.question.short_prompt) || ""} ${scenes.map((s) => s.heading || "").join(" ")}`.toLowerCase();
    if (/belt|conveyor|friction.*slip|sliding friction|stopping distance/.test(fullBlob)) return { sim: "motion_belt" };
    if (/incline|wedge|pulley|atwood|ramp/.test(fullBlob)) return { sim: "incline" };
    if (/mirror|lens|prism|snell|total internal|ray diagram/.test(fullBlob)) return { sim: "optics" };
    if (/circuit|wheatstone|kirchhoff|potentiometer/.test(fullBlob)) return { sim: "circuit" };
    return { sim: "none" };
  }

  function formatMathEq(str) {
    return String(str || "")
      .replace(/->/g, " → ")
      .replace(/<=/g, "≤")
      .replace(/>=/g, "≥")
      .replace(/!=/g, "≠")
      .replace(/\+-/g, "±")
      .replace(/sqrt\(/gi, "√(")
      .replace(/\^(-?\d+)/g, (_, d) => d.split("").map((ch) => ({ "-": "⁻", "0": "⁰", "1": "¹", "2": "²", "3": "³", "4": "⁴", "5": "⁵", "6": "⁶", "7": "⁷", "8": "⁸", "9": "⁹" }[ch] || ch)).join(""))
      .replace(/\balpha\b/gi, "α")
      .replace(/\bbeta\b/gi, "β")
      .replace(/\btheta\b/gi, "θ")
      .replace(/\bomega\b/gi, "ω")
      .replace(/\bdelta\b/gi, "Δ")
      .replace(/\bpi\b/gi, "π")
      .replace(/\s*\*\s*/g, " × ")
      .replace(/\s{2,}/g, " ")
      .trim();
  }

  function buildCumulativePageRows(spec) {
    const q = spec.question || {};
    const scenes = spec.scenes || [];
    const nSc = scenes.length;
    const ans = formatMathEq(q.correct_answer || "");
    const rows = [];

    scenes.forEach((sc, idx) => {
      const isLast = idx === nSc - 1 || sc.kind === "answer_reveal";
      let eq = "";
      let why = "";

      if (Array.isArray(sc.eqs) && sc.eqs.length) {
        const cleanItems = sc.eqs.filter((it) => it && (typeof it === "string" || it.eq || it.step));
        eq = cleanItems
          .slice(0, 2)
          .map((it) => formatMathEq(typeof it === "string" ? it : (it.eq || it.step || "")))
          .filter(Boolean)
          .join("   →   ");
        why = cleanItems
          .map((it) => String(typeof it === "object" ? (it.why || it.note || "") : "").trim())
          .filter(Boolean)
          .join(" • ");
      } else if (Array.isArray(sc.steps) && sc.steps.length) {
        const form = formatMathEq(sc.formula || "");
        const stepJoined = sc.steps.map((s) => formatMathEq(s)).filter(Boolean);
        eq = form || stepJoined[0] || formatMathEq(sc.heading || "");
        why = stepJoined.filter((s) => s !== eq).join(" • ") || String(sc.heading || "");
      } else {
        eq = formatMathEq(sc.formula || sc.heading || `Step ${idx + 1}`);
        why = String(sc.narration || sc.heading || "").slice(0, 110);
      }

      if (sc.formula) {
        const ff = formatMathEq(sc.formula);
        if (ff && !eq.toLowerCase().includes(ff.toLowerCase()) && eq.length < 28) {
          eq = `${eq}   |   ${ff}`;
        }
      }
      if (isLast && ans && !eq.toLowerCase().includes(ans.toLowerCase())) {
        eq = eq.length <= 30 ? `${eq}   →   Ans: ${ans}` : `Ans: ${ans}   (${eq.slice(0, 28)})`;
      }
      rows.push({
        sceneIdx: idx,
        eq: eq || formatMathEq(sc.heading || `Step ${idx + 1}`),
        why: why || (isLast ? String(q.concept_rule || "Final verified result") : "Follow step carefully"),
        isAnswer: isLast,
        highlight: isLast || Boolean(sc.formula),
      });
    });
    return rows;
  }

  function drawWritingPen(ctx, tipX, tipY, t, inkCol = C.mint) {
    const wobX = Math.sin(t * 28) * 1.6;
    const wobY = Math.cos(t * 34) * 2.0;
    const px = tipX + wobX, py = tipY + wobY;
    ctx.save();
    // Soft ink nib glow right on the paper
    ctx.fillStyle = hexA(inkCol, 0.28);
    ctx.beginPath(); ctx.arc(px, py, 7.5, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = inkCol;
    ctx.beginPath(); ctx.arc(px, py, 2.8, 0, Math.PI * 2); ctx.fill();
    // Tilted fountain/stylus pen body pointing down-left to the active writing tip
    ctx.translate(px, py);
    ctx.rotate(-0.62);
    ctx.fillStyle = "#111827";
    ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(7, -11); ctx.lineTo(2, -14); ctx.closePath(); ctx.fill();
    ctx.fillStyle = inkCol;
    ctx.strokeStyle = "#ffffff";
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    ctx.roundRect(1, -46, 9, 34, 3);
    ctx.fill(); ctx.stroke();
    ctx.fillStyle = C.gold;
    ctx.fillRect(1, -48, 9, 5);
    ctx.restore();
  }

  function drawSweptLines(ctx, lines, x, startY, lineH, font, color, prog, t, drawPen, penCol = C.mint, align = "left") {
    if (!lines.length || prog <= 0.005) return null;
    ctx.font = font;
    const n = lines.length;
    const p = clamp(prog);
    let penPos = null;
    for (let li = 0; li < n; li++) {
      const lp = clamp(p * n - li);
      if (lp <= 0.005) break;
      const s = lines[li];
      const ly = startY + li * lineH;
      const w = Math.max(12, ctx.measureText(s).width);
      const revW = w * easeOut(lp);
      ctx.save();
      ctx.beginPath();
      const clipX = align === "center" ? x - w * 0.5 - 6 : x - 6;
      const clipW = lp >= 0.99 ? w + 16 : revW + 6;
      ctx.rect(clipX, ly - lineH * 0.65, clipW, lineH * 1.35);
      ctx.clip();
      txt(ctx, s, x, ly, font, color, align, "middle");
      ctx.restore();
      if (lp > 0.02 && lp < 0.995) {
        penPos = [align === "center" ? x - w * 0.5 + revW : x + revW, ly + 4];
      }
    }
    if (drawPen && penPos) {
      drawWritingPen(ctx, penPos[0], penPos[1], t, penCol);
    }
    return penPos;
  }

  function getFormulaAndTerms(spec, sc, sIdx) {
    const q = spec.question || {};
    const scenes = spec.scenes || [];
    let fbox = formatMathEq(q.formula_box || "");
    if (!fbox) {
      const cand = scenes.map((s) => formatMathEq(s.formula || "")).find((f) => f && /[=∝+\-*/²√]/.test(f));
      fbox = cand || formatMathEq(sc.formula || q.concept_rule || "Step Formula");
    }

    const rawTerms = Array.isArray(q.given_terms) && q.given_terms.length ? q.given_terms : q.terms;
    let terms = Array.isArray(rawTerms) ? rawTerms.map((t) => formatMathEq(t)).filter(Boolean) : [];
    if (!terms.length) {
      // Fallback extraction from short_prompt / scenes for older saved specs
      const blob = `${q.short_prompt || ""} ${(scenes[0] && scenes[0].eqs && scenes[0].eqs[0] && scenes[0].eqs[0].eq) || ""}`;
      const pairs = blob.match(/\b[A-Za-z][A-Za-z0-9_αβθμ]{0,4}\s*=\s*[^,;\n]+/g) || [];
      terms = [...new Set(pairs.map((p) => formatMathEq(p.trim())))].slice(0, 5);
      if (!terms.length && q.concept_rule) terms = [String(q.concept_rule).slice(0, 42)];
    }
    return { formula: fbox, terms: terms.slice(0, 6) };
  }

  function drawFormulaTermsBox(ctx, bx, topY, bw, spec, sc, sIdx, lp, splitMode, isConcept = false) {
    const { formula, terms } = getFormulaAndTerms(spec, sc, sIdx);
    if (!formula && !terms.length) return 0;

    const boxH = 64;
    const innerX = bx + 14;
    const innerW = bw - 28;
    const tw = splitMode ? Math.round(innerW * 0.64) : Math.round(innerW * 0.69);
    const fw = innerW - tw - 10;
    const highlightTerms = sIdx === 0 || sIdx === 3;
    const highlightFormula = sIdx === 1 || sIdx === 2;
    const termReveal = sIdx === 0 ? easeOut(clamp(lp / 0.55)) : 1.0;

    ctx.save();

    // 1. GIVEN & TARGET TERMS FROM QUESTION ON LEFT (Extracted first in Step 1!)
    pill(ctx, innerX, topY, tw, boxH, 10, "#f5fbf8", highlightTerms ? C.mint : "#9ad3b6", highlightTerms ? 2.2 : 1.5);
    txt(ctx, isConcept ? "EXAMPLE & GIVEN VALUES:" : "GIVEN TERMS FROM QUESTION:", innerX + 12, topY + 12, FONT(10), C.emerald, "left");

    const shownTerms = terms.length ? terms : ["Extract values from question"];
    const chipFont = FONT(shownTerms.length >= 5 ? (splitMode ? 9.8 : 10.8) : (splitMode ? 10.5 : 11.5));
    ctx.font = chipFont;
    let cx = innerX + 10;
    let cy = topY + 29;
    let rowIdx = 0;
    const chipH = 20;
    const cols = [C.mint, C.sky, C.gold, C.lavender, C.coral];
    const maxCount = Math.max(1, Math.ceil(shownTerms.length * termReveal));
    const trimChip = (str, maxChars) => {
      const s = String(str || "");
      if (s.length <= maxChars) return s;
      const cut = s.slice(0, maxChars - 1);
      const sp = cut.lastIndexOf(" ");
      return (sp > 10 ? cut.slice(0, sp) : cut) + "…";
    };
    for (let i = 0; i < Math.min(shownTerms.length, maxCount); i++) {
      const label = trimChip(shownTerms[i], splitMode ? 28 : 42);
      const isFind = /^find\b|:\s*\?|\(\s*\?\s*\)/i.test(label);
      const cw = Math.min(tw - 20, Math.max(54, ctx.measureText(label).width + 18));
      if (cx + cw > innerX + tw - 8) {
        rowIdx += 1;
        if (rowIdx > 1) break;
        cx = innerX + 10;
        cy = topY + 51;
      }
      const col = isFind ? C.gold : cols[i % cols.length];
      pill(ctx, cx, cy - chipH * 0.5, cw, chipH, 6, isFind ? "#fffbeb" : "#ffffff", hexA(col, 0.78), 1.3);
      ctx.fillStyle = col;
      ctx.beginPath(); ctx.arc(cx + 8, cy, 2.8, 0, Math.PI * 2); ctx.fill();
      txt(ctx, label, cx + 15, cy, chipFont, isFind ? "#92400e" : C.white, "left");
      cx += cw + 6;
    }

    // 2. FORMULA CONNECTING THEM ON RIGHT (Activates cleanly once Given Terms connect!)
    const fx = innerX + tw + 10;
    const fReady = sIdx >= 1 || lp > 0.72;
    ctx.globalAlpha = fReady ? 1.0 : 0.62;
    pill(ctx, fx, topY, fw, boxH, 10, "#fffbeb", highlightFormula ? C.orange : C.gold, highlightFormula ? 2.4 : 1.7);
    const fTitle = isConcept ? (fReady ? "MAIN CONCEPT FORMULA" : "FORMULA (NEXT)") : (fReady ? "FORMULA CONNECTING THEM" : "FORMULA (STEP 2)");
    txt(ctx, fTitle, fx + fw * 0.5, topY + 12, FONT(10), "#b45309");
    let fFont = FONT(splitMode ? 13 : 15);
    ctx.font = fFont;
    if (ctx.measureText(formula).width > fw - 18) fFont = FONT(splitMode ? 11.5 : 13);
    const fLines = wrapLines(ctx, formula, fFont, fw - 16).slice(0, 2);
    if (fLines.length === 1) {
      txt(ctx, fLines[0], fx + fw * 0.5, topY + 39, fFont, C.white);
    } else if (fLines.length >= 2) {
      txt(ctx, fLines[0], fx + fw * 0.5, topY + 31, fFont, C.white);
      txt(ctx, fLines[1], fx + fw * 0.5, topY + 49, fFont, C.white);
    }

    ctx.restore();
    return boxH;
  }

  function drawSinglePageBoard(ctx, box, spec, sc, sIdx, nSc, lp, t, splitMode, isConcept = false) {
    const [bx, by, bw, bh] = box;
    const q = spec.question || {};
    const isLast = sIdx === nSc - 1 || sc.kind === "answer_reveal";
    const rows = buildCumulativePageRows(spec);

    // Continuous Single-Page Ruled Notebook
    pill(ctx, bx, by, bw, bh, 18, "#ffffff", isLast ? C.mint : "#b6dac7", 2.2);
    ctx.save();
    ctx.beginPath(); ctx.roundRect(bx + 2, by + 2, bw - 4, bh - 4, 16); ctx.clip();
    ctx.strokeStyle = "#eef7f2"; ctx.lineWidth = 1.1;
    for (let gy = by + 124; gy < by + bh - 8; gy += 28) {
      ctx.beginPath(); ctx.moveTo(bx + 10, gy); ctx.lineTo(bx + bw - 10, gy); ctx.stroke();
    }
    const marginX = bx + 48;
    ctx.strokeStyle = "rgba(225, 29, 72, 0.20)"; ctx.lineWidth = 1.8;
    ctx.beginPath(); ctx.moveTo(marginX, by + 104); ctx.lineTo(marginX, by + bh - 8); ctx.stroke();
    ctx.restore();

    // Header bar on Single Page
    const badgeW = splitMode ? 196 : 254;
    pill(ctx, bx + 14, by + 8, badgeW, 26, 8, isLast ? "#e6f7ef" : "#ecfdf5", C.mint, 1.5);
    const hdrLabel = isConcept
      ? (isLast ? "CONCEPT + EXAMPLE COMPLETE" : "CONCEPT + SOLVED EXAMPLE")
      : (isLast ? "COMPLETE SOLUTION PAGE" : "ALL STEPS ON ONE PAGE");
    txt(ctx, hdrLabel, bx + 14 + badgeW * 0.5, by + 21, FONT(11), C.emerald);

    const promptChip = String(q.short_prompt || sc.heading || "").trim();
    if (promptChip) {
      const px0 = bx + 22 + badgeW;
      const pw = bw - (px0 - bx) - 14;
      if (pw > 120) {
        pill(ctx, px0, by + 8, pw, 26, 8, C.cardAlt, C.border, 1);
        const shownP = wrapLines(ctx, promptChip, FONT(12, false), pw - 18)[0] || "";
        txt(ctx, shownP, px0 + 10, by + 21, FONT(12, false), C.soft, "left");
      }
    }

    // Highlighted FORMULA BOX + TERM EXPLANATIONS right below header!
    const ftH = drawFormulaTermsBox(ctx, bx, by + 40, bw, spec, sc, sIdx, lp, splitMode, isConcept);
    const afterBoxY = by + 40 + (ftH ? ftH + 6 : 6);

    const bodyTop = afterBoxY + (splitMode ? 4 : 18);
    const bodyH = (by + bh) - bodyTop - 8;
    const totalSlots = Math.max(4, rows.length);
    const slotH = Math.floor(bodyH / totalSlots);

    if (!splitMode) {
      const divX = bx + Math.round(bw * 0.48);
      ctx.save(); ctx.setLineDash([5, 5]); ctx.strokeStyle = "#cde5d8"; ctx.lineWidth = 1.4;
      ctx.beginPath(); ctx.moveTo(divX, afterBoxY); ctx.lineTo(divX, by + bh - 10); ctx.stroke();
      ctx.restore();
      txt(ctx, isConcept ? "CONCEPT RULE & EXAMPLE WORK" : "STEP & FORMULA / MATH", bx + 64, afterBoxY + 7, FONT(10.5), C.soft, "left");
      txt(ctx, "SIMPLE EXPLANATION (EASY TO UNDERSTAND)", divX + 16, afterBoxY + 7, FONT(10.5), C.mint, "left");
    }

    // Draw EVERY completed scene step (0..sIdx-1) permanently + animate active scene step (sIdx) with pen!
    rows.forEach((r, idx) => {
      if (idx > sIdx) return; // Future step not written yet
      const isActive = idx === sIdx;
      const rp = isActive ? clamp((lp - 0.02) / 0.86) : 1.0;
      if (rp <= 0.01) return;

      const ry = bodyTop + idx * slotH;
      const stepColor = r.isAnswer ? C.mint : (isActive ? C.gold : C.emerald);
      const badgeCy = ry + slotH * 0.46;

      // Active row highlight backdrop + faint hairline divider
      if (idx > 0) {
        ctx.strokeStyle = "#eaf5ef"; ctx.lineWidth = 1;
        ctx.beginPath(); ctx.moveTo(marginX + 6, ry); ctx.lineTo(bx + bw - 14, ry); ctx.stroke();
      }
      if (isActive) {
        pill(ctx, marginX + 6, ry + 2, bw - (marginX - bx) - 20, slotH - 4, 8, "rgba(5, 150, 105, 0.065)", hexA(r.isAnswer ? C.mint : C.gold, 0.45), 1.4);
      } else if (r.isAnswer) {
        pill(ctx, marginX + 6, ry + 2, bw - (marginX - bx) - 20, slotH - 4, 8, "rgba(5, 150, 105, 0.09)", C.mint, 1.8);
      }

      // Margin badge
      const bScale = isActive ? easeOut(clamp(rp / 0.16)) : 1.0;
      ctx.save();
      ctx.fillStyle = r.isAnswer ? C.mint : (isActive ? "#fef3c7" : "#e6f7ef");
      ctx.strokeStyle = stepColor; ctx.lineWidth = 1.8;
      ctx.beginPath(); ctx.arc(bx + 25, badgeCy, 11.5 * bScale, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      if (bScale > 0.4) txt(ctx, r.isAnswer ? "✓" : String(idx + 1), bx + 25, badgeCy, FONT(12), r.isAnswer ? "#ffffff" : stepColor);
      ctx.restore();

      const eqProg = isActive ? clamp(rp / 0.56) : 1.0;
      const whyProg = isActive ? clamp((rp - 0.30) / 0.68) : 1.0;
      const compact = totalSlots >= 7 || slotH < 52;

      if (splitMode) {
        const eqX = marginX + 12;
        const maxW = bx + bw - eqX - 18;
        const eqFont = FONT(compact ? 14 : 15.5);
        const whyFont = FONT(compact ? 11 : 12, false);
        const eqLines = wrapLines(ctx, r.eq, eqFont, maxW).slice(0, 1);
        const whyLines = wrapLines(ctx, `Why: ${r.why}`, whyFont, maxW).slice(0, 2);
        drawSweptLines(ctx, eqLines, eqX, ry + (compact ? 12 : 15), 17, eqFont, r.isAnswer ? C.emerald : C.white, eqProg, t, isActive && eqProg > 0.02 && eqProg < 0.99, stepColor, "left");
        drawSweptLines(ctx, whyLines, eqX, ry + (compact ? 27 : 31), 14, whyFont, isActive ? C.white : C.soft, whyProg, t, isActive && eqProg >= 0.99 && whyProg > 0.02 && whyProg < 0.99, C.mint, "left");
      } else {
        const divX = bx + Math.round(bw * 0.48);
        const eqX = marginX + 14;
        const maxEqW = divX - eqX - 14;
        const whyX = divX + 16;
        const maxWhyW = bx + bw - whyX - 16;
        const eqFont = FONT(compact ? 14.5 : (r.eq.length > 38 ? 15 : 16.5));
        const eqLines = wrapLines(ctx, r.eq, eqFont, maxEqW).slice(0, 2);
        const eqLineH = compact ? 17 : 19;
        const eqStartY = eqLines.length > 1 ? ry + (compact ? 12 : 15) : ry + slotH * 0.48;

        let whyFont = FONT(compact ? 12 : 13, false);
        let whyLines = wrapLines(ctx, r.why, whyFont, maxWhyW);
        if (whyLines.length > 3) {
          whyFont = FONT(11.5, false);
          whyLines = wrapLines(ctx, r.why, whyFont, maxWhyW).slice(0, 3);
        }
        const whyLineH = whyLines.length >= 3 ? 14.5 : (compact ? 15 : 17);
        const whyStartY = whyLines.length >= 3 ? ry + 10 : (whyLines.length === 2 ? ry + (compact ? 14 : 16) : ry + slotH * 0.48);

        drawSweptLines(ctx, eqLines, eqX, eqStartY, eqLineH, eqFont, r.isAnswer ? C.emerald : C.white, eqProg, t, isActive && eqProg > 0.02 && eqProg < 0.99, stepColor, "left");
        drawSweptLines(ctx, whyLines, whyX, whyStartY, whyLineH, whyFont, isActive ? C.white : C.soft, whyProg, t, isActive && eqProg >= 0.99 && whyProg > 0.02 && whyProg < 0.99, C.mint, "left");
      }
    });
  }

  function drawVectorArrow(ctx, x0, y0, x1, y1, col, label = "", labelBelow = false) {
    glowLine(ctx, x0, y0, x1, y1, col, 4);
    arrowHead(ctx, x1, y1, x1 - x0, y1 - y0, col, 13);
    if (label) {
      const mx = (x0 + x1) * 0.5, my = labelBelow ? Math.max(y0, y1) + 22 : Math.min(y0, y1) - 22;
      ctx.font = FONT(13);
      const hw = Math.max(42, ctx.measureText(label.slice(0, 20)).width / 2 + 10);
      pill(ctx, mx - hw, my - 12, hw * 2, 24, 8, "#ffffff", col, 2);
      txt(ctx, label.slice(0, 20), mx, my, FONT(13), col);
    }
  }

  function drawQuestionSim(ctx, box, vis, spec, sc, sIdx, nSc, lp, t) {
    const [x0, y0, sw, sh] = box;
    const sim = String(vis.sim || vis.scene || "").toLowerCase();
    if (window.RealTimeSims && window.RealTimeSims.hasLab(sim)) {
      return window.RealTimeSims.drawLab(ctx, [x0 + 8, y0 + 10, sw - 16, sh - 18], sim, vis, sc, lp, t);
    }
    if (drawIllustratedLaw(ctx, box, sim, sc, lp, t)) return true;
    const cx = x0 + sw * 0.5, cy = y0 + sh * 0.48;
    const g = spec.question || {};
    const givenTxt = (g.short_prompt || "").slice(0, 58);

    if (sim === "motion_belt") {
      const by = y0 + 250, bx0 = x0 + 42, bw = sw - 84;
      pill(ctx, bx0, by, bw, 34, 17, "#d4eadd", C.emerald, 3);
      for (let i = 0; i < 8; i++) {
        const rx = bx0 + 30 + ((i * (bw - 60) / 7 + t * 55) % (bw - 60));
        ctx.strokeStyle = C.mint; ctx.lineWidth = 2.5;
        ctx.beginPath(); ctx.moveTo(rx, by + 6); ctx.lineTo(rx + 10, by + 17); ctx.lineTo(rx, by + 28); ctx.stroke();
      }
      ctx.fillStyle = C.emerald;
      ctx.beginPath(); ctx.arc(bx0 + 17, by + 17, 11, 0, Math.PI * 2); ctx.arc(bx0 + bw - 17, by + 17, 11, 0, Math.PI * 2); ctx.fill();
      txt(ctx, "MOVING BELT / SURFACE", cx, by + 52, FONT(12), C.soft);

      const uSlide = clamp(lp / 0.88);
      const easeStop = 1 - Math.pow(1 - uSlide, 2);
      const startX = bx0 + Math.min(115, bw * 0.24), endX = bx0 + bw - Math.min(130, bw * 0.26);
      const blockX = lerp(startX, endX, easeStop), blockY = by - 72;
      if (blockX > startX + 16) {
        ctx.strokeStyle = C.sky; ctx.lineWidth = 3;
        ctx.beginPath(); ctx.moveTo(startX, by + 74); ctx.lineTo(blockX, by + 74); ctx.stroke();
        arrowHead(ctx, blockX, by + 74, 1, 0, C.sky, 10);
        pill(ctx, (startX + blockX) * 0.5 - 56, by + 61, 112, 26, 8, "#ffffff", C.sky, 2);
        txt(ctx, sIdx >= 3 ? (sc.formula || "s = v² / 2a").slice(0, 14) : "Distance s", (startX + blockX) * 0.5, by + 74, FONT(12), C.sky);
      }
      pill(ctx, blockX - 46, blockY, 92, 70, 11, "#ffffff", C.emerald, 3);
      txt(ctx, "MASS m", blockX, blockY + 26, FONT(12), C.soft);
      txt(ctx, (g.given_items && g.given_items[0]) ? g.given_items[0].slice(0, 12) : "Block", blockX, blockY + 48, FONT(15), C.white);
      drawVectorArrow(ctx, blockX, blockY - 4, blockX, blockY - 54, C.sky, "N = mg");
      drawVectorArrow(ctx, blockX - 48, by - 16, Math.max(bx0 + 8, blockX - 135), by - 16, C.coral, "f = μmg");
      const vLen = Math.max(22, Math.min(100, bw * 0.22) * (1 - easeStop * 0.72));
      drawVectorArrow(ctx, blockX + 48, blockY + 35, Math.min(bx0 + bw - 8, blockX + 48 + vLen), blockY + 35, C.gold, easeStop > 0.85 ? "v=0" : "Motion v");
      return true;
    }

    if (sim === "projectile") {
      const gx = x0 + 54, gy = y0 + 278, rw = sw - 92, H_px = 148;
      // Ground track
      ctx.strokeStyle = C.emerald; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.moveTo(x0 + 20, gy); ctx.lineTo(x0 + sw - 20, gy); ctx.stroke();

      // Athlete / Thrower on left launching shotput / ball
      const tx = gx - 16, handX = gx + 10, handY = gy - 44;
      ctx.fillStyle = C.emerald; ctx.strokeStyle = C.emerald; ctx.lineWidth = 3.5; ctx.lineCap = "round";
      ctx.beginPath(); ctx.arc(tx, gy - 54, 8, 0, Math.PI * 2); ctx.fill(); // head
      ctx.beginPath();
      ctx.moveTo(tx, gy - 46); ctx.lineTo(tx - 2, gy - 20); // torso
      ctx.moveTo(tx - 2, gy - 20); ctx.lineTo(tx - 11, gy);  // back leg
      ctx.moveTo(tx - 2, gy - 20); ctx.lineTo(tx + 9, gy);   // front leg
      ctx.moveTo(tx - 1, gy - 40); ctx.lineTo(handX, handY); // throwing arm angled up!
      ctx.stroke();

      // Full dashed parabolic arc from thrower hand to landing point
      const endX = gx + rw;
      ctx.save(); ctx.setLineDash([6, 6]); ctx.strokeStyle = C.border; ctx.lineWidth = 2.5;
      ctx.beginPath();
      for (let i = 0; i <= 40; i++) {
        const f = i / 40;
        const px = lerp(handX, endX, f);
        const py = lerp(handY, gy - 8, f) - 4 * H_px * f * (1 - f);
        i === 0 ? ctx.moveTo(px, py) : ctx.lineTo(px, py);
      } ctx.stroke(); ctx.restore();

      // Animated motion tied to spoken phase progress lp across scene (zero arbitrary looping!)
      const prog = clamp(lp / 0.88);
      ctx.strokeStyle = C.mint; ctx.lineWidth = 4; ctx.beginPath();
      for (let i = 0; i <= 40; i++) {
        const f = (i / 40) * prog;
        const px = lerp(handX, endX, f);
        const py = lerp(handY, gy - 8, f) - 4 * H_px * f * (1 - f);
        i === 0 ? ctx.moveTo(px, py) : ctx.lineTo(px, py);
      } ctx.stroke();

      const bx = lerp(handX, endX, prog);
      const by = lerp(handY, gy - 8, prog) - 4 * H_px * prog * (1 - prog);

      // Peak height dashed marker when shotput passes or nears apex
      const apexX = (handX + endX) * 0.5, apexY = (handY + gy - 8) * 0.5 - H_px;
      if (prog > 0.38) {
        ctx.save(); ctx.setLineDash([4, 4]); ctx.strokeStyle = hexA(C.sky, 0.7); ctx.lineWidth = 2;
        ctx.beginPath(); ctx.moveTo(apexX, gy); ctx.lineTo(apexX, apexY); ctx.stroke(); ctx.restore();
        pill(ctx, apexX - 66, apexY - 30, 132, 24, 7, "#fff", C.sky, 1.8);
        txt(ctx, "Peak: stops rising (vᵧ=0)", apexX, apexY - 18, FONT(10.5), C.sky);
      }

      // Shotput / ball
      ctx.fillStyle = C.gold; ctx.strokeStyle = C.white; ctx.lineWidth = 2.5;
      ctx.beginPath(); ctx.arc(bx, by, 11, 0, Math.PI * 2); ctx.fill(); ctx.stroke();

      // Continuous Gravity Pull ↓ vector right on the moving shotput + Forward speed uₓ
      const gravY = Math.min(gy - 6, by + 54);
      if (gravY > by + 22) {
        glowLine(ctx, bx, by + 11, bx, gravY, C.coral, 3.5);
        arrowHead(ctx, bx, gravY, 0, 1, C.coral, 11);
        const gxLbl = clamp(bx + 6, x0 + 60, x0 + sw - 120);
        pill(ctx, gxLbl - 48, gravY - 14, 108, 22, 6, "#fff", C.coral, 1.8);
        txt(ctx, "Gravity pulls ↓", gxLbl + 6, gravY - 3, FONT(10.5), C.coral);
      }
      const fwdX = Math.min(x0 + sw - 26, bx + 42);
      if (fwdX > bx + 18) {
        glowLine(ctx, bx + 11, by, fwdX, by, C.sky, 3);
        arrowHead(ctx, fwdX, by, 1, 0, C.sky, 9);
      }

      // Live moment phase pill at bottom of sky area
      const phaseTxt = prog < 0.38
        ? "Going UP, gravity slows it ↓"
        : prog <= 0.62
        ? "Highest point! Turning downward"
        : "Gravity pulls it FASTER down ↓";
      pill(ctx, cx - 122, gy + 8, 244, 24, 7, "#e6f7ef", C.mint, 1.5);
      txt(ctx, phaseTxt, cx, gy + 20, FONT(11.5), C.emerald);
      return true;
    }

    if (sim === "incline") {
      const iw = Math.min(360, sw - 140), ih = 170;
      const ix0 = cx - iw * 0.48, iy0 = y0 + 286;
      ctx.fillStyle = "#e6f7ef"; ctx.strokeStyle = C.emerald; ctx.lineWidth = 3;
      ctx.beginPath(); ctx.moveTo(ix0, iy0); ctx.lineTo(ix0 + iw, iy0); ctx.lineTo(ix0 + iw, iy0 - ih); ctx.closePath(); ctx.fill(); ctx.stroke();
      txt(ctx, "θ", ix0 + 68, iy0 - 16, FONT(16), C.emerald);
      const slide = lerp(0.72, 0.34, easeOut(clamp(lp / 0.85)));
      const bx = ix0 + iw * slide, by = iy0 - ih * slide;
      ctx.save(); ctx.translate(bx, by); ctx.rotate(-Math.atan2(ih, iw));
      pill(ctx, -38, -46, 76, 46, 8, "#fff", C.emerald, 3); txt(ctx, "m", 0, -23, FONT(17), C.white);
      drawVectorArrow(ctx, 0, -50, 0, -104, C.sky, "N = mg cosθ");
      drawVectorArrow(ctx, 40, -23, 114, -23, C.gold, "Force / T");
      ctx.restore();
      drawVectorArrow(ctx, bx, by - 8, bx, by + 64, C.coral, "mg ↓", true);
      return true;
    }

    if (sim === "optics") {
      const cyLine = y0 + 205, rayDx = Math.min(140, sw * 0.26);
      ctx.fillStyle = "rgba(180,226,255,0.45)"; ctx.fillRect(x0 + 44, cyLine, sw - 88, 118);
      ctx.strokeStyle = C.sky; ctx.lineWidth = 3; ctx.beginPath(); ctx.moveTo(x0 + 44, cyLine); ctx.lineTo(x0 + sw - 44, cyLine); ctx.stroke();
      ctx.save(); ctx.setLineDash([7, 7]); ctx.strokeStyle = C.soft; ctx.beginPath(); ctx.moveTo(cx, y0 + 64); ctx.lineTo(cx, cyLine + 114); ctx.stroke(); ctx.restore();
      glowLine(ctx, cx - rayDx, y0 + 78, cx, cyLine, C.gold, 4); drawPhotons(ctx, cx - rayDx, y0 + 78, cx, cyLine, t, 175, 58, C.gold, 1);
      glowLine(ctx, cx, cyLine, cx + rayDx * 0.72, cyLine + 110, C.mint, 4); drawPhotons(ctx, cx, cyLine, cx + rayDx * 0.72, cyLine + 110, t, 110, 44, C.mint, 1);
      glowLine(ctx, cx, cyLine, cx + rayDx, y0 + 78, C.orange, 3, 0.75);
      pill(ctx, cx - rayDx + 4, y0 + 118, 92, 26, 8, "#fff", C.gold, 2); txt(ctx, "Incident i", cx - rayDx + 50, y0 + 131, FONT(12), C.gold);
      pill(ctx, cx + 38, cyLine + 48, 108, 26, 8, "#fff", C.mint, 2); txt(ctx, "Refracted r", cx + 92, cyLine + 61, FONT(12), C.mint);
      return true;
    }

    if (sim === "circuit") {
      const lx = x0 + Math.max(82, sw * 0.18), rx = x0 + sw - Math.max(82, sw * 0.18), ty = y0 + 102, by = y0 + 278;
      ctx.strokeStyle = C.emerald; ctx.lineWidth = 4; ctx.strokeRect(lx, ty, rx - lx, by - ty);
      drawPhotons(ctx, lx, ty, rx, ty, t, 130, 56, C.mint, 1);
      drawPhotons(ctx, rx, ty, rx, by, t, 130, 56, C.mint, 1);
      drawPhotons(ctx, rx, by, lx, by, t, 130, 56, C.mint, 1);
      drawPhotons(ctx, lx, by, lx, ty, t, 130, 56, C.mint, 1);
      pill(ctx, cx - 72, ty - 22, 144, 44, 10, "#fff", C.gold, 3); txt(ctx, "R / C Component", cx, ty, FONT(13), C.gold);
      pill(ctx, cx - 64, by - 20, 128, 40, 10, "#fff", C.sky, 3); txt(ctx, "Battery V / E", cx, by, FONT(13), C.sky);
      pill(ctx, cx - 96, (ty + by) * 0.5 - 16, 192, 32, 10, "#e6f7ef", C.mint, 2); txt(ctx, (sc.formula || "Current I in loop").slice(0, 22), cx, (ty + by) * 0.5, FONT(14), C.emerald);
      return true;
    }

    if (sim === "pendulum") {
      const px = cx, py = y0 + 66, L = 180, ang = 0.42 * Math.sin(t * 2.7);
      const bx = px + Math.sin(ang) * L, by = py + Math.cos(ang) * L;
      ctx.fillStyle = C.soft; ctx.fillRect(px - 64, py - 8, 128, 10);
      ctx.save(); ctx.setLineDash([6, 6]); ctx.strokeStyle = C.border; ctx.beginPath(); ctx.moveTo(px, py); ctx.lineTo(px, py + L + 22); ctx.stroke(); ctx.restore();
      ctx.strokeStyle = C.emerald; ctx.lineWidth = 4; ctx.beginPath(); ctx.moveTo(px, py); ctx.lineTo(bx, by); ctx.stroke();
      ctx.fillStyle = C.gold; ctx.strokeStyle = C.emerald; ctx.lineWidth = 3; ctx.beginPath(); ctx.arc(bx, by, 20, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      pill(ctx, cx - 108, y0 + 284, 216, 32, 10, "#fff", C.mint, 2); txt(ctx, (sc.formula || "T = 2π √(L / g)").slice(0, 24), cx, y0 + 300, FONT(15), C.emerald);
      return true;
    }

    if (sim === "orbit") {
      const orx = Math.min(190, sw * 0.35), ory = 108;
      ctx.strokeStyle = C.border; ctx.lineWidth = 2.5; ctx.setLineDash([7, 7]);
      ctx.beginPath(); ctx.ellipse(cx, cy - 8, orx, ory, 0, 0, Math.PI * 2); ctx.stroke(); ctx.setLineDash([]);
      drawIcon(ctx, "earth", cx, cy - 8, 1.08, t, C.sky);
      const a = t * 1.4, sx = cx + Math.cos(a) * orx, sy = cy - 8 + Math.sin(a) * ory;
      ctx.fillStyle = C.gold; ctx.strokeStyle = C.emerald; ctx.lineWidth = 2.5; ctx.beginPath(); ctx.arc(sx, sy, 13, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      drawVectorArrow(ctx, sx, sy, lerp(sx, cx, 0.42), lerp(sy, cy - 8, 0.42), C.coral, "F_g");
      return true;
    }

    // Universal Actors & Links animation inside Question Stage
    const actors = (vis.actors && vis.actors.length) ? vis.actors : [];
    if (!actors.length) return false;
    ctx.strokeStyle = "rgba(48,72,108,0.28)"; ctx.lineWidth = 2; ctx.beginPath(); ctx.moveTo(x0 + 26, y0 + sh - 78); ctx.lineTo(x0 + sw - 26, y0 + sh - 78); ctx.stroke();
    const coords = actors.slice(0, 4).map((a, i) => [
      x0 + clamp(Number(a.x ?? (i + 1) / (actors.length + 1)), 0.18, 0.82) * sw,
      y0 + clamp(Number(a.y ?? 0.48), 0.30, 0.60) * sh,
    ]);
    const links = vis.links || [];
    links.forEach((lk, idx) => {
      const fi = Number(lk.from ?? 0), ti = Number(lk.to ?? 1);
      if (fi < 0 || ti < 0 || fi >= coords.length || ti >= coords.length) return;
      const rev = easeOut(clamp((lp - (0.08 + idx * 0.2)) / 0.24));
      if (rev <= 0.04) return;
      const p0 = coords[fi], p1 = coords[ti];
      const curP1 = Math.abs(fi - ti) === 1 ? [lerp(p0[0], p1[0], rev), lerp(p0[1], p1[1], rev)] : p1;
      const lcol = lk.style === "force" ? C.coral : lk.style === "cable" ? C.mint : C.sky;
      drawLink(ctx, p0, curP1, lk.style || "flow", rev > 0.45 ? (lk.label || "") : "", lk.dir || "fwd", lcol, t, Math.abs(fi - ti) > 1, false);
    });
    const focus = vis.focus;
    actors.slice(0, 4).forEach((a, i) => {
      const ent = easeOut(clamp((lp - i * 0.14) / 0.22));
      if (ent <= 0.02) return;
      const ax = coords[i][0], ay = coords[i][1] + (1 - ent) * 18, bob = 3 * Math.sin(t * 2.6 + i * 1.4);
      const isF = focus === i;
      if (isF) {
        ctx.fillStyle = hexA(C.mint, 0.15); ctx.beginPath(); ctx.arc(ax, ay + bob, 56 + 5 * Math.sin(t * 5), 0, Math.PI * 2); ctx.fill();
        ctx.strokeStyle = hexA(C.mint, 0.85); ctx.lineWidth = 2.5; ctx.beginPath(); ctx.arc(ax, ay + bob, 52, 0, Math.PI * 2); ctx.stroke();
      }
      drawIcon(ctx, a.icon, ax, ay + bob, (isF ? 1.16 : 1.0) * (0.82 + 0.18 * ent), t, C.sky, a.label);
      if (a.label) {
        pill(ctx, ax - 64, ay + 54, 128, 26, 8, isF ? "#e6f7ef" : C.cardAlt, isF ? C.mint : C.border, 2);
        txt(ctx, String(a.label).slice(0, 16), ax, ay + 67, FONT(12), C.white);
      }
    });
    if (givenTxt && sIdx === 0) {
      pill(ctx, x0 + 22, y0 + 14, sw - 44, 34, 9, "#ffffff", C.border, 1.5);
      txt(ctx, givenTxt, cx, y0 + 31, FONT(13), C.soft);
    }
    return true;
  }

  function renderQuestionScene(ctx, spec, sc, sIdx, nSc, lp) {
    const q = spec.question || {};
    const scenes = spec.scenes || [];
    const isLast = sIdx === nSc - 1 || sc.kind === "answer_reveal" || sc.kind === "answer";
    const bx = 46, by = 86, bw = 1188, bh = 434;

    // Main crisp white textbook solution sheet (NO visuals/cartoons — detailed formulas & steps!)
    ctx.save();
    ctx.shadowColor = "rgba(15,36,26,0.08)"; ctx.shadowBlur = 16; ctx.shadowOffsetY = 5;
    pill(ctx, bx, by, bw, bh, 18, "#ffffff", isLast ? C.mint : "#b8dac8", 2);
    ctx.restore();

    // Top Strip: Given Values Pills (left, auto-wraps up to 2 rows cleanly so "Find:" always shows!) + Main Formula Box (right)
    const topY = by + 12, topH = 62;
    const fBox = formatMathEq(q.formula_box || sc.formula || "");
    const rightW = fBox ? 390 : 0;
    const leftW = rightW ? (bw - 28 - rightW - 12) : (bw - 28);

    pill(ctx, bx + 14, topY, leftW, topH, 12, "#f4fbf7", "#a7d7be", 1.5);
    txt(ctx, "GIVEN VALUES & WHAT TO FIND", bx + 26, topY + 12, FONT(9.5), C.emerald, "left");
    const rawGiven = Array.isArray(q.given_terms) && q.given_terms.length
      ? q.given_terms
      : (q.short_prompt ? [q.short_prompt] : [spec.title || "Read question carefully"]);
    const shortChip = (str) => {
      const s = formatMathEq(String(str || "")).replace(/\(mass;\s*not needed[^)]*\)/i, "(mass)").replace(/;\s*take upward[^)]*/i, "");
      if (s.length <= 32) return s;
      const cut = s.slice(0, 31);
      const sp = cut.lastIndexOf(" ");
      return (sp > 16 ? cut.slice(0, sp) : cut) + "…";
    };
    const orderedGiven = [...rawGiven].sort((a, b) => (/^find\b|\?/i.test(String(a)) ? 1 : 0) - (/^find\b|\?/i.test(String(b)) ? 1 : 0));
    let gx = bx + 24, rowIdx = 0;
    orderedGiven.slice(0, 5).forEach((item) => {
      const lbl = shortChip(item);
      if (!lbl) return;
      ctx.font = FONT(10.8);
      const cw = Math.min(leftW - 24, ctx.measureText(lbl).width + 16);
      if (gx + cw > bx + 14 + leftW - 10) {
        if (rowIdx === 0) { rowIdx = 1; gx = bx + 24; } else return;
      }
      const gy = topY + (rowIdx === 0 ? 31 : 50);
      const isFind = /^find\b|\?/i.test(lbl);
      pill(ctx, gx, gy - 9.5, cw, 19, 6, isFind ? "#fef3c7" : "#ffffff", isFind ? C.gold : C.mint, 1.2);
      txt(ctx, lbl, gx + cw * 0.5, gy, FONT(10.8), isFind ? "#b45309" : C.emerald);
      gx += cw + 6;
    });

    if (rightW) {
      const fx = bx + 14 + leftW + 12;
      pill(ctx, fx, topY, rightW, topH, 12, "#fffbeb", C.gold, 1.7);
      txt(ctx, "MAIN FORMULA USED", fx + rightW * 0.5, topY + 14, FONT(9.8), "#b45309");
      let fSz = 15.5;
      ctx.font = FONT(fSz);
      while (fSz > 11 && ctx.measureText(fBox).width > rightW - 24) { fSz -= 0.5; ctx.font = FONT(fSz); }
      const fLines = wrapLines(ctx, fBox, FONT(fSz), rightW - 20).slice(0, 2);
      if (fLines.length === 1) txt(ctx, fLines[0], fx + rightW * 0.5, topY + 38, FONT(fSz), C.white);
      else {
        txt(ctx, fLines[0], fx + rightW * 0.5, topY + 30, FONT(Math.min(fSz, 13)), C.white);
        txt(ctx, fLines[1], fx + rightW * 0.5, topY + 46, FONT(Math.min(fSz, 13)), C.white);
      }
    }

    // Two-column Detailed Solution Layout: Left Steps Outline + Right Large Worked Step
    const bodyY = topY + topH + 12;
    const bodyH = (by + bh) - bodyY - 12;
    const railX = bx + 14, railW = 278;
    const mainX = railX + railW + 16, mainW = (bx + bw - 14) - mainX;

    // LEFT RAIL: Step-by-Step Outline
    pill(ctx, railX, bodyY, railW, bodyH, 14, "#f7fcfa", "#cde5d8", 1.5);
    txt(ctx, "SOLUTION STEPS", railX + 16, bodyY + 19, FONT(10.8), C.emerald, "left");
    const listTop = bodyY + 34;
    const slotH = Math.min(48, Math.floor((bodyH - 42) / Math.max(1, scenes.length)));
    scenes.forEach((item, idx) => {
      const iy = listTop + idx * slotH;
      const done = idx < sIdx;
      const active = idx === sIdx;
      const lastStep = idx === nSc - 1;
      if (active) pill(ctx, railX + 10, iy + 2, railW - 20, slotH - 5, 10, lastStep ? "#e6f7ef" : "#fef3c7", lastStep ? C.mint : C.gold, 1.7);
      ctx.fillStyle = done ? C.mint : (active ? (lastStep ? C.mint : C.gold) : "#e2ece7");
      ctx.beginPath(); ctx.arc(railX + 28, iy + slotH * 0.48, 10.5, 0, Math.PI * 2); ctx.fill();
      txt(ctx, done ? "✓" : String(idx + 1), railX + 28, iy + slotH * 0.48, FONT(11), (done || active) ? "#ffffff" : C.soft);
      const hd = String(item.heading || `Step ${idx + 1}`);
      txt(ctx, wrapLines(ctx, hd, FONT(12.5, active), railW - 62)[0] || hd, railX + 47, iy + slotH * 0.48, FONT(12.5, active), active ? (lastStep ? C.emerald : "#b45309") : (done ? C.white : C.soft), "left");
    });

    // RIGHT PANEL: Large Crystal-Clear Worked Equations + Reasons
    pill(ctx, mainX, bodyY, mainW, bodyH, 14, "#ffffff", hexA(isLast ? C.mint : C.gold, 0.55), 1.8);
    const padX = mainX + 24;
    const contentW = mainW - 48;

    // Header line inside active step card
    pill(ctx, padX, bodyY + 14, 114, 24, 7, isLast ? C.mint : "#e6f7ef", C.mint, 1.3);
    txt(ctx, isLast ? "FINAL STEP" : `STEP ${sIdx + 1} OF ${nSc}`, padX + 57, bodyY + 26, FONT(10.2), isLast ? "#ffffff" : C.emerald);
    txt(ctx, String(sc.heading || `Step ${sIdx + 1}`).slice(0, 40), padX + 126, bodyY + 26, FONT(20), C.white, "left");

    // Step-level Formula Tag on top-right of panel
    const scFormula = formatMathEq(sc.formula || "");
    if (scFormula) {
      ctx.font = FONT(12.5);
      const fw = Math.min(340, ctx.measureText(`Formula: ${scFormula}`).width + 24);
      pill(ctx, mainX + mainW - 24 - fw, bodyY + 12, fw, 28, 8, "#fffbeb", C.gold, 1.5);
      txt(ctx, wrapLines(ctx, `Formula: ${scFormula}`, FONT(12.5), fw - 16)[0] || scFormula, mainX + mainW - 24 - fw * 0.5, bodyY + 26, FONT(12.5), "#b45309");
    }

    ctx.strokeStyle = "#e4f2eb"; ctx.lineWidth = 1.5;
    ctx.beginPath(); ctx.moveTo(padX, bodyY + 48); ctx.lineTo(mainX + mainW - 24, bodyY + 48); ctx.stroke();

    // Optional Formula Terms Legend strip (great on Step 1-2 or when formula_terms exist — auto-shrinks cleanly!)
    let curY = bodyY + 58;
    const fTerms = Array.isArray(q.formula_terms) ? q.formula_terms.filter(Boolean) : [];
    if (fTerms.length && (sIdx === 0 || sIdx === 1)) {
      const fullSym = `Symbols:  ${fTerms.map((t) => formatMathEq(t)).join("  •  ")}`;
      let sSz = 11.2;
      ctx.font = FONT(sSz, false);
      while (sSz > 9.0 && ctx.measureText(fullSym).width > contentW - 20) { sSz -= 0.4; ctx.font = FONT(sSz, false); }
      const tLine = wrapLines(ctx, fullSym, FONT(sSz, false), contentW - 20)[0] || "";
      pill(ctx, padX, curY, contentW, 24, 7, "#f0f9ff", "#bae6fd", 1.2);
      txt(ctx, tLine, padX + 10, curY + 12, FONT(sSz, false), C.sky, "left");
      curY += 32;
    }

    // Reserve space at bottom for Step Result / Final Verified Answer card
    const resText = isLast
      ? formatMathEq(q.correct_answer || sc.result || "")
      : formatMathEq(sc.result || "");
    const resBoxH = resText ? 46 : 0;
    const eqAreaBottom = bodyY + bodyH - 14 - (resBoxH ? resBoxH + 10 : 0);
    const eqAreaH = Math.max(120, eqAreaBottom - curY);

    // Build clean worked lines array from sc.eqs (fallback to sc.steps / sc.narration)
    const rawEqs = Array.isArray(sc.eqs) && sc.eqs.length
      ? sc.eqs.map((it) => ({
          eq: formatMathEq(typeof it === "string" ? it : (it.eq || it.step || "")),
          why: String(typeof it === "object" ? (it.why || it.note || "") : "").trim(),
        }))
      : Array.isArray(sc.steps) && sc.steps.length
      ? sc.steps.map((st) => ({ eq: formatMathEq(st), why: "" }))
      : [{ eq: scFormula || String(sc.heading || ""), why: String(sc.narration || "") }];

    const shownEqs = rawEqs.slice(0, 3);
    const rowH = Math.floor(eqAreaH / Math.max(1, shownEqs.length));

    shownEqs.forEach((item, ri) => {
      const reveal = clamp((lp - (ri * 0.24)) / 0.18);
      const ry = curY + ri * rowH;
      const boxH = Math.max(48, rowH - 8);
      ctx.save();
      ctx.globalAlpha = Math.max(0.24, reveal);
      pill(ctx, padX, ry, contentW, boxH, 10, ri === shownEqs.length - 1 && isLast ? "#f0fdf4" : "#f8fcfa", ri === shownEqs.length - 1 && isLast ? C.mint : "#d7ebe0", 1.4);
      // Colored left accent stripe
      ctx.fillStyle = isLast ? C.mint : C.sky;
      ctx.beginPath(); ctx.roundRect(padX, ry, 5, boxH, [10, 0, 0, 10]); ctx.fill();

      // Big clear equation line
      let eqSz = boxH >= 66 ? 18 : 16;
      const eqStr = item.eq || scFormula || "";
      ctx.font = FONT(eqSz);
      while (eqSz > 12.5 && ctx.measureText(eqStr).width > contentW - 36) { eqSz -= 0.5; ctx.font = FONT(eqSz); }
      const eqY = item.why ? ry + Math.round(boxH * 0.36) : ry + boxH * 0.5;
      txt(ctx, wrapLines(ctx, eqStr, FONT(eqSz), contentW - 32)[0] || eqStr, padX + 18, eqY, FONT(eqSz), isLast ? C.emerald : C.white, "left");

      // Plain-English "Why:" explanation right below equation (NO truncation!)
      if (item.why) {
        let wSz = boxH >= 74 ? 13.8 : 12.5;
        let wLines = wrapLines(ctx, `Why: ${item.why}`, FONT(wSz, false), contentW - 32);
        if (wLines.length > 2) {
          wSz = 11.8;
          wLines = wrapLines(ctx, `Why: ${item.why}`, FONT(wSz, false), contentW - 32).slice(0, 2);
        }
        const wyBase = wLines.length === 1 ? ry + Math.round(boxH * 0.72) : ry + Math.round(boxH * 0.62);
        wLines.forEach((wl, li) => {
          txt(ctx, wl, padX + 18, wyBase + li * 15, FONT(wSz, false), C.soft, "left");
        });
      }
      ctx.restore();
    });

    // Bottom Result / Final Verified Answer card inside Right Panel
    if (resText) {
      const rby = bodyY + bodyH - 14 - resBoxH;
      pill(ctx, padX, rby, contentW, resBoxH, 10, isLast ? "#e6f7ef" : "#f0f9ff", isLast ? C.mint : C.sky, 1.8);
      pill(ctx, padX + 12, rby + 11, isLast ? 116 : 96, 24, 7, isLast ? C.mint : C.sky, null, 0);
      txt(ctx, isLast ? "FINAL ANSWER" : "STEP RESULT", padX + (isLast ? 70 : 60), rby + 23, FONT(10), "#ffffff");
      let rSz = 16;
      ctx.font = FONT(rSz);
      const rMaxW = contentW - (isLast ? 152 : 132);
      while (rSz > 12 && ctx.measureText(resText).width > rMaxW) { rSz -= 0.5; ctx.font = FONT(rSz); }
      txt(ctx, wrapLines(ctx, resText, FONT(rSz), rMaxW)[0] || resText, padX + (isLast ? 140 : 120), rby + 23, FONT(rSz), isLast ? C.emerald : C.white, "left");
    }

    // BOTTOM SIMPLE TAKEAWAY BAR (y=530..574, auto-fit font so nothing clips!)
    pill(ctx, 46, 530, 1188, 44, 12, "#e6f7ef", C.mint, 2);
    const ans = formatMathEq(q.correct_answer || "");
    const rule = String(q.concept_rule || sc.formula || spec.title || "");
    const bottomTxt = (isLast && ans)
      ? `Final Answer: ${ans}   •   Key Rule: ${rule}`
      : `Simple Rule:  ${formatMathEq(rule)}`;
    let bSz = 16;
    ctx.font = FONT(bSz);
    while (bSz > 11.5 && ctx.measureText(bottomTxt).width > 1144) { bSz -= 0.5; ctx.font = FONT(bSz); }
    txt(ctx, wrapLines(ctx, bottomTxt, FONT(bSz), 1144)[0] || bottomTxt, 640, 552, FONT(bSz), C.emerald);
  }

  function renderTextConceptExplainer(ctx, spec, sc, sIdx, nSc, lp) {
    const cObj = spec.concept || {};
    const scenes = spec.scenes || [];
    const bx = 46, by = 86, bw = 1188, bh = 434;

    // Main crisp white study-note sheet (NO drawings, NO animations — pure readable text!)
    ctx.save();
    ctx.shadowColor = "rgba(15,36,26,0.08)"; ctx.shadowBlur = 16; ctx.shadowOffsetY = 5;
    pill(ctx, bx, by, bw, bh, 18, "#ffffff", "#b8dac8", 2);
    ctx.restore();

    // Top Core Idea + Key Formula/Rule Strip
    const topY = by + 14, topH = 54;
    const fBox = String(cObj.formula_box || sc.formula || "").trim();
    const coreText = String(cObj.summary || cObj.analogy || cObj.name || spec.title || "");
    const hasF = Boolean(fBox);
    const leftW = hasF ? 768 : bw - 28;
    pill(ctx, bx + 14, topY, leftW, topH, 12, "#f4fbf7", "#a7d7be", 1.5);
    pill(ctx, bx + 26, topY + 15, 92, 24, 7, C.mint, null, 0);
    txt(ctx, "CORE IDEA", bx + 72, topY + 27, FONT(10.5), "#ffffff");
    const coreMaxW = leftW - 122;
    let coreSz = 14.5;
    const coreLines = wrapLines(ctx, coreText, FONT(coreSz, false), coreMaxW).slice(0, 2);
    if (coreLines.length === 1) {
      txt(ctx, coreLines[0], bx + 130, topY + 27, FONT(coreSz, false), C.white, "left");
    } else if (coreLines.length >= 2) {
      txt(ctx, coreLines[0], bx + 130, topY + 19, FONT(13, false), C.white, "left");
      txt(ctx, coreLines[1], bx + 130, topY + 37, FONT(13, false), C.soft, "left");
    }

    if (hasF) {
      const fx = bx + 14 + leftW + 12, fw = bw - 28 - leftW - 12;
      pill(ctx, fx, topY, fw, topH, 12, "#fffbeb", C.gold, 1.6);
      txt(ctx, "KEY FORMULA / RULE", fx + fw * 0.5, topY + 14, FONT(10), "#b45309");
      let fSz = 15;
      ctx.font = FONT(fSz);
      while (fSz > 11 && ctx.measureText(fBox).width > fw - 24) { fSz -= 0.5; ctx.font = FONT(fSz); }
      txt(ctx, wrapLines(ctx, fBox, FONT(fSz), fw - 20)[0] || fBox, fx + fw * 0.5, topY + 36, FONT(fSz), C.white);
    }

    // Two-column reading layout: Left Lesson Outline + Right Large Plain-English Explanation
    const bodyY = topY + topH + 14;
    const bodyH = (by + bh) - bodyY - 14;
    const railX = bx + 14, railW = 282;
    const mainX = railX + railW + 16, mainW = (bx + bw - 14) - mainX;

    // LEFT RAIL: Lesson Outline (shows every step heading at a glance)
    pill(ctx, railX, bodyY, railW, bodyH, 14, "#f7fcfa", "#cde5d8", 1.5);
    txt(ctx, "LESSON OUTLINE", railX + 16, bodyY + 20, FONT(11), C.emerald, "left");
    const listTop = bodyY + 36;
    const slotH = Math.min(52, Math.floor((bodyH - 44) / Math.max(1, scenes.length)));
    scenes.forEach((item, idx) => {
      const iy = listTop + idx * slotH;
      const done = idx < sIdx;
      const active = idx === sIdx;
      if (active) pill(ctx, railX + 10, iy + 2, railW - 20, slotH - 6, 10, "#e6f7ef", C.mint, 1.8);
      ctx.fillStyle = done ? C.mint : (active ? C.gold : "#e2ece7");
      ctx.beginPath(); ctx.arc(railX + 28, iy + slotH * 0.48, 11, 0, Math.PI * 2); ctx.fill();
      txt(ctx, done ? "✓" : String(idx + 1), railX + 28, iy + slotH * 0.48, FONT(11.5), (done || active) ? "#ffffff" : C.soft);
      const hd = String(item.heading || `Part ${idx + 1}`);
      const shortHd = wrapLines(ctx, hd, FONT(13, active), railW - 64)[0] || hd;
      txt(ctx, shortHd, railX + 48, iy + slotH * 0.48, FONT(13, active), active ? C.emerald : (done ? C.white : C.soft), "left");
    });

    // RIGHT PANEL: Large, Clear Text-Only Explanation for Active Step
    pill(ctx, mainX, bodyY, mainW, bodyH, 14, "#ffffff", hexA(C.mint, 0.55), 1.8);
    const padX = mainX + 26;
    const contentW = mainW - 52;
    pill(ctx, padX, bodyY + 16, 118, 24, 7, "#e6f7ef", C.mint, 1.4);
    txt(ctx, `PART ${sIdx + 1} OF ${nSc}`, padX + 59, bodyY + 28, FONT(10.5), C.emerald);
    txt(ctx, String(sc.heading || spec.title || "").slice(0, 50), padX + 132, bodyY + 28, FONT(21), C.white, "left");
    ctx.strokeStyle = "#e4f2eb"; ctx.lineWidth = 1.5;
    ctx.beginPath(); ctx.moveTo(padX, bodyY + 52); ctx.lineTo(mainX + mainW - 26, bodyY + 52); ctx.stroke();

    // Paragraph text with calm progressive word highlight (synced to lp; auto-shrinks if longer)
    const expText = String(sc.explanation || sc.narration || "").trim();
    let expSz = 18.5;
    let expLines = wrapLines(ctx, expText, FONT(expSz, false), contentW);
    if (expLines.length > 3) {
      expSz = 16;
      expLines = wrapLines(ctx, expText, FONT(expSz, false), contentW).slice(0, 4);
    }
    const lineH = expSz >= 18 ? 28 : 23;
    const totalWords = expLines.join(" ").split(/\s+/).filter(Boolean).length;
    const readWords = Math.max(1, Math.ceil(clamp(lp / 0.85) * totalWords));
    let seen = 0;
    let curY = bodyY + 76;
    ctx.font = FONT(expSz, false);
    const spaceW = ctx.measureText(" ").width * 1.18;
    expLines.forEach((ln) => {
      const ws = ln.split(/\s+/).filter(Boolean);
      let wx = padX;
      ws.forEach((w) => {
        const isLit = seen < readWords;
        const isActiveWord = isLit && seen >= readWords - 1;
        const wFont = FONT(expSz, isActiveWord);
        ctx.font = wFont;
        const ww = ctx.measureText(w).width;
        txt(ctx, w, wx, curY, wFont, isLit ? (isActiveWord ? C.emerald : C.white) : "#8aa397", "left");
        wx += ww + spaceW;
        seen += 1;
      });
      curY += lineH;
    });

    // Key Points / Study Bullets (reveal smoothly with lp)
    const rawPts = Array.isArray(sc.points) && sc.points.length
      ? sc.points
      : Array.isArray(sc.details) && sc.details.length
      ? sc.details
      : [];
    const ptsY = Math.max(curY + 14, bodyY + 162);
    if (rawPts.length) {
      txt(ctx, "KEY POINTS TO REMEMBER", padX, ptsY, FONT(10.5), C.emerald, "left");
      rawPts.slice(0, 3).forEach((pt, pi) => {
        const alpha = clamp((lp - (0.08 + pi * 0.18)) / 0.18);
        const py = ptsY + 24 + pi * 26;
        if (py > bodyY + bodyH - 76) return;
        ctx.save();
        ctx.globalAlpha = Math.max(0.28, alpha);
        ctx.fillStyle = C.mint;
        ctx.beginPath(); ctx.arc(padX + 6, py, 4.2, 0, Math.PI * 2); ctx.fill();
        const pLine = wrapLines(ctx, String(pt), FONT(15, false), contentW - 22)[0] || String(pt);
        txt(ctx, pLine, padX + 19, py, FONT(15, false), C.white, "left");
        ctx.restore();
      });
    }

    // Bottom Example / Formula Callout inside the Reading Panel
    const exText = String(sc.example || "").trim();
    const scFormula = String(sc.formula || "").trim();
    const boxY = bodyY + bodyH - 64;
    if (exText || scFormula) {
      const showBoth = Boolean(exText && scFormula && exText !== scFormula);
      if (showBoth) {
        const exW = Math.round(contentW * 0.62);
        const fmW = contentW - exW - 12;
        pill(ctx, padX, boxY, exW, 48, 10, "#f0fdf4", "#86efac", 1.5);
        txt(ctx, "EXAMPLE", padX + 14, boxY + 14, FONT(9.5), C.emerald, "left");
        txt(ctx, wrapLines(ctx, exText, FONT(13.5), exW - 28)[0] || exText, padX + 14, boxY + 32, FONT(13.5, false), C.white, "left");

        pill(ctx, padX + exW + 12, boxY, fmW, 48, 10, "#fffbeb", C.gold, 1.5);
        txt(ctx, "FORMULA / RULE", padX + exW + 26, boxY + 14, FONT(9.5), "#b45309", "left");
        txt(ctx, wrapLines(ctx, scFormula, FONT(13.5), fmW - 28)[0] || scFormula, padX + exW + 26, boxY + 32, FONT(13.5), C.white, "left");
      } else {
        const label = exText ? "EXAMPLE" : "FORMULA / RULE";
        const body = exText || scFormula;
        pill(ctx, padX, boxY, contentW, 48, 10, exText ? "#f0fdf4" : "#fffbeb", exText ? "#86efac" : C.gold, 1.5);
        txt(ctx, label, padX + 14, boxY + 14, FONT(9.5), exText ? C.emerald : "#b45309", "left");
        txt(ctx, wrapLines(ctx, body, FONT(14), contentW - 28)[0] || body, padX + 14, boxY + 32, FONT(14, !exText), C.white, "left");
      }
    }

    // Bottom Golden Rule Bar
    const golden = String(cObj.golden_rule || sc.summary || spec.title || "");
    pill(ctx, 46, 530, 1188, 44, 12, "#e6f7ef", C.mint, 2);
    txt(ctx, wrapLines(ctx, `Remember:  ${golden}`, FONT(16.5), 1136)[0] || golden, 640, 552, FONT(16.5), C.emerald);
  }

  function renderVisualStage(ctx, spec, sc, sIdx, nSc, lp, t) {
    // Concept videos now render strictly as clean text-only explanations (no visuals/animations).
    return renderTextConceptExplainer(ctx, spec, sc, sIdx, nSc, lp);
  }

  window.StudyVideoPlayer = class StudyVideoPlayer {
    constructor(opts) {
      this.canvas = opts.canvas;
      this.ctx = this.canvas.getContext("2d");
      this.audio = opts.audio;
      this.scrub = opts.scrub;
      this.timeLabel = opts.timeLabel;
      this.playBtn = opts.playBtn;
      this.speedSel = opts.speedSel;
      this.downloadBtn = opts.downloadBtn;
      this.spec = null;
      this.totalDur = 60;
      this.playing = false;
      this.curTime = 0;
      this.lastTs = 0;
      this.rafId = null;
      this.hasAudio = false;
      this.recording = false;

      const dpr = Math.min(2, window.devicePixelRatio || 1);
      this.canvas.width = W * dpr; this.canvas.height = H * dpr;
      this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

      this.playBtn.addEventListener("click", () => this.toggle());
      this.scrub.addEventListener("input", () => this.seek((Number(this.scrub.value) / 1000) * this.totalDur));
      this.speedSel.addEventListener("change", () => { if (this.audio) this.audio.playbackRate = Number(this.speedSel.value) || 1; });
      if (this.downloadBtn) this.downloadBtn.addEventListener("click", () => this.exportWebm());
      this.audio.addEventListener("ended", () => { this.playing = false; this.curTime = this.totalDur; this.playBtn.textContent = "↻ Replay"; this.drawFrame(this.curTime); });
      this._loop = this._loop.bind(this);
    }

    load(spec, audioUrl = null, autoplay = true) {
      this.spec = spec;
      const scenes = spec.scenes || [];
      if (!scenes.length) return;
      if (!scenes[0].end_sec) {
        const dur = Number(spec.target_duration_sec || 60) / scenes.length;
        scenes.forEach((s, i) => { s.start_sec = i * dur; s.end_sec = (i + 1) * dur; });
        spec.duration_seconds = dur * scenes.length;
      }
      this.totalDur = Number(spec.duration_seconds || scenes[scenes.length - 1].end_sec || 60);
      this.curTime = 0;
      this.hasAudio = Boolean(audioUrl);
      if (audioUrl) {
        this.audio.src = `${audioUrl}?t=${Date.now()}`;
        this.audio.playbackRate = Number(this.speedSel.value) || 1;
        this.audio.load();
      } else {
        this.audio.removeAttribute("src");
      }
      this.drawFrame(0);
      if (autoplay) this.play();
    }

    play() {
      if (!this.spec) return;
      if (this.curTime >= this.totalDur - 0.1) this.curTime = 0;
      this.playing = true; this.lastTs = performance.now();
      this.playBtn.textContent = "Pause";
      if (this.hasAudio) {
        this.audio.currentTime = this.curTime;
        this.audio.play().catch(() => {});
      }
      if (!this.rafId) this.rafId = requestAnimationFrame(this._loop);
    }
    pause() {
      this.playing = false; this.playBtn.textContent = "Play";
      if (this.hasAudio) this.audio.pause();
    }
    toggle() { this.playing ? this.pause() : this.play(); }
    seek(sec) {
      this.curTime = clamp(sec, 0, this.totalDur);
      if (this.hasAudio) this.audio.currentTime = this.curTime;
      this.drawFrame(this.curTime);
    }
    _loop(ts) {
      if (this.playing) {
        if (this.hasAudio && !this.audio.paused && !isNaN(this.audio.currentTime)) {
          this.curTime = this.audio.currentTime;
        } else {
          const dt = Math.min(0.1, (ts - this.lastTs) / 1000) * (Number(this.speedSel.value) || 1);
          this.curTime += dt;
        }
        if (this.curTime >= this.totalDur) {
          this.curTime = this.totalDur; this.playing = false; this.playBtn.textContent = "↻ Replay";
          if (this.hasAudio) this.audio.pause();
        }
        this.drawFrame(this.curTime);
      }
      this.lastTs = ts;
      this.rafId = this.playing ? requestAnimationFrame(this._loop) : null;
    }

    drawFrame(now) {
      if (!this.spec) return;
      const ctx = this.ctx, scenes = this.spec.scenes || [];
      let sIdx = scenes.length - 1, sc = scenes[sIdx];
      for (let i = 0; i < scenes.length; i++) {
        if (now >= Number(scenes[i].start_sec) && now < Number(scenes[i].end_sec)) { sIdx = i; sc = scenes[i]; break; }
      }
      const st = Number(sc.start_sec || 0), en = Number(sc.end_sec || this.totalDur);
      const lp = clamp((now - st) / Math.max(0.001, en - st)), u = clamp(now / Math.max(0.001, this.totalDur));
      const accent = [C.gold, C.mint, C.lavender][sIdx < scenes.length / 3 ? 0 : sIdx < (2 * scenes.length) / 3 ? 1 : 2];

      drawBg(ctx);
      drawHeaderAndProgress(ctx, this.spec, sc, now, this.totalDur, u, accent, sIdx, scenes.length);
      ctx.save();
      if (sIdx > 0 && lp < 0.05) {
        const fIn = easeOut(lp / 0.05);
        ctx.globalAlpha = 0.25 + 0.75 * fIn;
      }
      if (this.spec.mode === "question") renderQuestionScene(ctx, this.spec, sc, sIdx, scenes.length, lp, now);
      else renderTextConceptExplainer(ctx, this.spec, sc, sIdx, scenes.length, lp);
      ctx.restore();
      drawTeacherBar(ctx, sc.narration || "", lp, now, this.playing);

      this.scrub.value = String(Math.round(u * 1000));
      const fmt = (v) => `${Math.floor(v / 60)}:${String(Math.floor(v % 60)).padStart(2, "0")}`;
      this.timeLabel.textContent = `${fmt(now)} / ${fmt(this.totalDur)}`;
    }

    async exportWebm() {
      if (!this.spec || this.recording) return;
      const origText = this.downloadBtn.textContent;
      this.recording = true; this.downloadBtn.disabled = true; this.downloadBtn.textContent = "Recording...";
      try {
        const stream = this.canvas.captureStream(30);
        if (this.hasAudio && this.audio.captureStream) {
          this.audio.captureStream().getAudioTracks().forEach((tr) => stream.addTrack(tr));
        }
        const chunks = [];
        const mr = new MediaRecorder(stream, { mimeType: MediaRecorder.isTypeSupported("video/webm;codecs=vp9") ? "video/webm;codecs=vp9" : "video/webm" });
        mr.ondataavailable = (e) => { if (e.data.size) chunks.push(e.data); };
        const done = new Promise((res) => (mr.onstop = res));
        this.seek(0); this.speedSel.value = "1"; this.audio.playbackRate = 1;
        mr.start(); this.play();
        const watcher = setInterval(() => {
          if (!this.playing || this.curTime >= this.totalDur - 0.05) { clearInterval(watcher); mr.stop(); }
        }, 200);
        await done;
        const blob = new Blob(chunks, { type: "video/webm" });
        const a = document.createElement("a"); a.href = URL.createObjectURL(blob);
        a.download = `${(this.spec.title || "video").replace(/[^a-z0-9]+/gi, "_")}.webm`;
        a.click();
      } catch (e) {
        alert(`Browser export not supported here: ${e.message}`);
      } finally {
        this.recording = false; this.downloadBtn.disabled = false; this.downloadBtn.textContent = origText;
      }
    }
  };
})();
