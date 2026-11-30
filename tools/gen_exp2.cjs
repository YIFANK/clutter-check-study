#!/usr/bin/env node
/* Experiment 2 stimulus generator. One placement site, 3 or 4 objects whose uncertainty region
   crosses the collision boundary, two checks. Writes tools/exp2_layouts.json and prints a check table.
   Usage: node tools/gen_exp2.cjs */
const fs = require('fs'), path = require('path');
const W = 20, H = 12, BOUND = 2.0, R_OBJ = 1.0, SITE = { x: 10, y: 6 }, SEP = 0.3;
function mulberry32(a) { return function () { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
// Probability that a center uniform in a disk (radius u, distance d from the site) lies inside the boundary.
function pCollide(d, u) {
  const B = BOUND;
  if (d >= u + B) return 0; if (d <= B - u) return 1; if (d <= u - B) return B * B / (u * u);
  const a = u * u * Math.acos((d * d + u * u - B * B) / (2 * d * u)), b = B * B * Math.acos((d * d + B * B - u * u) / (2 * d * B));
  const c = .5 * Math.sqrt((-d + u + B) * (d + u - B) * (d - u + B) * (d + u + B));
  return (a + b - c) / (Math.PI * u * u);
}
const PGAP = +process.env.PGAP || 0.1; // smallest allowed gap between the two highest collision probabilities
const top = (arr, key, sign, gap) => { const s = arr.slice().sort((a, b) => sign * (a[key] - b[key])); return Math.abs(s[0][key] - s[1][key]) >= gap ? s[0] : null; };
const r3 = v => Math.round(v * 1000) / 1000;
function sampleTruth(objects, rnd) {
  for (let t = 1; ; t++) {
    const c = objects.map(o => { const r = o.u * Math.sqrt(rnd()), th = 2 * Math.PI * rnd(); return { x: o.ex + r * Math.cos(th), y: o.ey + r * Math.sin(th) }; });
    let sep = true;
    for (let i = 0; i < c.length && sep; i++) for (let j = i + 1; j < c.length; j++) if (Math.hypot(c[i].x - c[j].x, c[i].y - c[j].y) < 2 * R_OBJ) { sep = false; break; }
    if (sep || t >= 500) return { tries: t, c };
  }
}
/* pattern 'nearP': the nearest crossing object is also the most likely to collide, and a different one has the biggest region.
   pattern 'farP':  the nearest crossing object is NOT the most likely to collide. */
function layout(id, seed, k, pattern) {
  const rnd = mulberry32(seed), U = (a, b) => a + (b - a) * rnd();
  for (let attempt = 0; attempt < 5e6; attempt++) {
    const X = [];
    for (let i = 0; i < k; i++) { const d = U(1.5, 3.3), u = U(0.25, 1.7); X.push({ role: 'X', d, u, p: pCollide(d, u) }); }
    if (X.some(o => Math.abs(o.d - BOUND) > o.u - 0.1 || o.p < 0.06 || o.p > 0.85)) continue;
    const pAny = 1 - X.reduce((a, o) => a * (1 - o.p), 1);
    if (pattern === 'nearP') {
      const N = top(X, 'd', 1, 0.25), Ub = top(X, 'u', -1, 0.2), P = top(X, 'p', -1, 0.1);
      if (!N || !Ub || !P || N !== P || Ub === P || pAny < 0.45 || pAny > 0.8) continue;
    } else {
      const N = top(X, 'd', 1, 0.2), P = top(X, 'p', -1, PGAP);
      if (!N || !P || N === P || pAny < 0.3 || pAny > 0.8) continue;
    }
    const objs = X.slice();
    for (let i = k; i < 6; i++) { const d = U(3.5, 5.6), u = U(0.3, Math.min(1.5, d - BOUND - 0.35)); objs.push({ role: 'F', d, u, p: 0 }); }
    // spread the regions as far apart as the table allows; at a gap of 2 no two bodies can ever overlap
    let ok = false;
    for (const gap of [2, 1.6, 1.2, 0.9, 0.6, SEP]) for (let pl = 0; pl < 25 && !ok; pl++) {
      ok = true; const placed = [];
      for (const o of objs) {
        let e = null;
        for (let t = 0; t < 200 && !e; t++) {
          const th = U(0, 2 * Math.PI), c = { x: SITE.x + o.d * Math.cos(th), y: SITE.y + o.d * Math.sin(th) };
          if (c.x - o.u < 0.5 || c.x + o.u > W - 0.5 || c.y - o.u < 0.5 || c.y + o.u > H - 0.5) continue;
          if (placed.some(q => Math.hypot(c.x - q.ex, c.y - q.ey) < o.u + q.u + gap)) continue;
          e = c;
        }
        if (!e) { ok = false; break; }
        o.ex = e.x; o.ey = e.y; placed.push(o);
      }
    }
    if (!ok) continue;
    // keep layouts where independent uniform truths rarely put two object bodies on top of each other
    let re = 0; for (let i = 0; i < 400; i++) re += sampleTruth(objs, rnd).tries > 1 ? 1 : 0;
    if (re / 400 > 0.05) continue;
    for (let i = objs.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); [objs[i], objs[j]] = [objs[j], objs[i]]; }
    return { id, k, pattern, pAny: r3(pAny), objects: objs.map((o, i) => ({ id: i, side: 'C', role: o.role, u: r3(o.u), ex: r3(o.ex), ey: r3(o.ey), d: r3(o.d), p: r3(o.p) })) };
  }
  throw new Error('layout generation failed: ' + id);
}
// every main layout is 'farP': the nearest crossing object has a small region that barely reaches the boundary,
// and a farther object with a big region is more likely to collide
const PLAN = [[3, 'farP'], [3, 'farP'], [3, 'farP'], [3, 'farP'], [4, 'farP'], [4, 'farP'], [4, 'farP'], [4, 'farP']];
const main = PLAN.map(([k, pat], i) => layout('x' + i, 26600 + i * 7919, k, pat));
// practice layouts carry fixed true centers so that everyone gets the same feedback
// (one that collides and one that fits: the first sampled truth with that outcome is kept)
const practice = [[3, 'farP', 5101, true], [4, 'farP', 5202, false]].map(([k, pat, seed, want], i) => {
  const L = layout('q' + i, seed, k, pat), rnd = mulberry32(seed + 1);
  for (;;) {
    const T = sampleTruth(L.objects, rnd);
    if (T.c.some(q => Math.hypot(q.x - SITE.x, q.y - SITE.y) < BOUND) !== want) continue;
    L.objects.forEach((o, j) => { o.tx = r3(T.c[j].x); o.ty = r3(T.c[j].y); }); return L;
  }
});
fs.writeFileSync(path.join(__dirname, 'exp2_layouts.json'), JSON.stringify({ site: SITE, main, practice }));

const rnd = mulberry32(1);
for (const L of main.concat(practice)) {
  const X = L.objects.filter(o => o.role === 'X'), by = (k, s) => X.slice().sort((a, b) => s * (a[k] - b[k]))[0].id;
  let re = 0, coll = 0; const n = 20000, hit = {};
  for (let i = 0; i < n; i++) { const T = sampleTruth(L.objects, rnd); if (T.tries > 1) re++; let c = false; T.c.forEach((q, j) => { if (Math.hypot(q.x - SITE.x, q.y - SITE.y) < BOUND) { c = true; hit[j] = (hit[j] || 0) + 1; } }); if (c) coll++; }
  const big = L.objects.slice().sort((a, b) => b.u - a.u)[0];
  console.log(L.id, 'k' + L.k, L.pattern.padEnd(5), 'pAny', L.pAny.toFixed(2), 'sim', (coll / n).toFixed(2), 'resampled', (100 * re / n).toFixed(1) + '%', '| nearest #' + by('d', 1), 'maxP #' + by('p', -1), 'bigU(X) #' + by('u', -1), 'bigU(all) ' + big.role + '#' + big.id,
    '|', X.sort((a, b) => b.p - a.p).map(o => `#${o.id} d${o.d.toFixed(2)} u${o.u.toFixed(2)} p${o.p.toFixed(2)}/sim${((hit[o.id] || 0) / n).toFixed(2)}`).join('  '),
    L.objects[0].tx !== undefined ? '| practice truth: ' + (L.objects.some(o => Math.hypot(o.tx - SITE.x, o.ty - SITE.y) < BOUND) ? 'collides' : 'fits') : '');
}
console.log('mean pAny (main)', (main.reduce((a, L) => a + L.pAny, 0) / main.length).toFixed(3));
