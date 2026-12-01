"use strict";
const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const S = {docs: [], recs: [], doc: null, lastLeak: null, res: null, mutations: 0, stats: null, slotsActive: 0, unread: 0};
const G = (t, tip) => `<span class="g" tabindex="0" data-tip="${esc(tip)}">${t}</span>`;
const store = {get: k => { try { return localStorage.getItem(k); } catch (e) { return null; } }, set: (k, v) => { try { localStorage.setItem(k, v); } catch (e) {} }};
const sleep = ms => new Promise(r => setTimeout(r, ms));
function h53(str, seed = 0) { let h1 = 0xdeadbeef ^ seed, h2 = 0x41c6ce57 ^ seed;
  for (let i = 0; i < str.length; i++) { const c = str.charCodeAt(i); h1 = Math.imul(h1 ^ c, 2654435761); h2 = Math.imul(h2 ^ c, 1597334677); }
  h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507) ^ Math.imul(h2 ^ (h2 >>> 13), 3266489909);
  h2 = Math.imul(h2 ^ (h2 >>> 16), 2246822507) ^ Math.imul(h1 ^ (h1 >>> 13), 3266489909);
  return [h1 >>> 0, h2 >>> 0]; }
const hex8 = n => n.toString(16).padStart(8, "0");

async function api(path, opt = {}) {
  if (opt.json !== undefined) { opt.method = opt.method || "POST"; opt.headers = {"content-type": "application/json"}; opt.body = JSON.stringify(opt.json); }
  const r = await fetch(path, opt);
  if (r.status === 401) { location.href = "/login"; throw new Error("login required"); }
  const j = await r.json().catch(() => ({}));
  if (!r.ok) { toast(j.error || ("Request failed (" + r.status + ")"), true); throw new Error(j.error || r.status); }
  return j;
}
function toast(msg, alert) {
  const t = document.createElement("div"); t.className = "toast" + (alert ? " alert" : ""); t.textContent = msg;
  $("toasts").append(t); setTimeout(() => t.remove(), alert ? 7000 : 3800);
}
const busy = async (btn, fn) => { const old = btn.innerHTML; btn.disabled = true; try { return await fn(); } finally { btn.disabled = false; btn.innerHTML = old; } };
function countUp(el, to) { const from = +el.dataset.v || 0; el.dataset.v = to; if (from === to) { el.textContent = to; return; }
  const t0 = performance.now(); const step = t => { const k = Math.min(1, (t - t0) / 700); el.textContent = Math.round(from + (to - from) * (1 - Math.pow(1 - k, 3))); if (k < 1) requestAnimationFrame(step); }; requestAnimationFrame(step); }

/* ================= navigation ================= */
const VIEWS = {overview: "Dashboard", protect: "1 · Protect Document", copies: "2 · Copies & Honeytokens", trace: "3 · Investigate Leak", incidents: "4 · Self-Mutation", tech: "Technology & Evidence", audit: "Audit Chain", study: "Human Study"};
$("mnav").innerHTML = Object.entries(VIEWS).map(([k, v]) => `<button data-v="${k}">${esc(v)}</button>`).join("");
function show(v) {
  if (!VIEWS[v]) v = "overview";
  document.querySelectorAll(".view").forEach(s => s.hidden = s.dataset.v !== v);
  document.querySelectorAll("[data-v].nav-item,#mnav button").forEach(b => b.classList.toggle("on", b.dataset.v === v));
  $("crumb").textContent = VIEWS[v]; history.replaceState(null, "", "#" + v); window.scrollTo({top: 0});
  ({copies: loadCopies, incidents: loadIncidents, study: loadStudy, audit: loadAudit, tech: loadTech}[v] || (() => {}))();
}
document.querySelectorAll("[data-v].nav-item,#mnav button").forEach(b => b.onclick = () => show(b.dataset.v));
$("logout").onclick = async () => { await fetch("/logout", {method: "POST"}); location.href = "/login"; };
$("explain").checked = store.get("htn_explain") !== "0"; document.body.classList.toggle("explain-off", !$("explain").checked);
$("explain").onchange = e => { document.body.classList.toggle("explain-off", !e.target.checked); store.set("htn_explain", e.target.checked ? "1" : "0"); };
$("feedBtn").onclick = () => { $("feed").classList.toggle("open"); S.unread = 0; $("feedN").textContent = 0; };
$("feedX").onclick = () => $("feed").classList.remove("open");

/* ================= overview ================= */
const CD = {t: ["Our ", ["primary", "main"], " goal is to ", ["begin", "start"], " hiring and ", ["use", "utilize"], " the new budget ", ["quickly", "rapidly"], "."],
  who: [["Asha", [0, 0, 0, 0]], ["Bilal", [1, 0, 1, 0]], ["Chen", [0, 1, 1, 1]], ["Dev", [1, 1, 0, 1]]]};
let cdI = 0, cdTimer = null;
function cdRender(i, flash) {
  cdI = i; const bits = CD.who[i][1]; let k = 0;
  $("cdText").innerHTML = CD.t.map(p => typeof p === "string" ? esc(p) : `<span class="sw ${flash ? "flash" : ""}">${p[bits[k++]]}</span>`).join("");
  $("cdCode").textContent = "code · " + bits.map(b => b ? "B" : "A").join(" ");
  document.querySelectorAll("#cdChips .chip").forEach((c, j) => c.classList.toggle("on", j === i));
  if (flash) setTimeout(() => document.querySelectorAll("#cdText .sw").forEach(x => x.classList.remove("flash")), 450);
}
$("cdChips").innerHTML = CD.who.map((w, i) => `<button class="chip" data-i="${i}">${w[0]}</button>`).join("");
$("cdChips").onclick = e => { const b = e.target.closest(".chip"); if (!b) return; clearInterval(cdTimer); cdRender(+b.dataset.i, true); };
cdRender(0); cdTimer = setInterval(() => cdRender((cdI + 1) % CD.who.length, true), 3200);

async function loadStats() {
  const s = await api("/api/stats"); S.stats = s;
  const cell = (k, l, hot) => `<div class="kpi ${hot ? "hot" : ""} ${hot && !s[k] ? "zero" : ""}"><b data-v="0" data-k="${k}">0</b><span>${l}</span></div>`;
  if (!$("stats").children.length) $("stats").innerHTML = cell("documents", "documents") + cell("recipients", "recipients") + cell("copies", "unique copies issued") + cell("leaks", "leaks traced") + cell("suspects", "suspects flagged", 1) + cell("canary_hits", "canary links opened", 1);
  $("stats").querySelectorAll("b").forEach(b => { countUp(b, s[b.dataset.k]); b.parentElement.classList.toggle("zero", b.parentElement.classList.contains("hot") && !s[b.dataset.k]); });
  const ok = s.audit.valid; $("chain").textContent = ok ? `✓ audit log intact · ${s.audit_events} event${s.audit_events === 1 ? "" : "s"}` : "✗ audit log TAMPERED";
  $("chain").className = "pill " + (ok ? "good" : "badp"); renderJourney();
}
function renderJourney() {
  const s = S.stats || {}; const done = [s.documents > 0, s.copies > 0, s.leaks > 0, S.mutations > 0, S.mutations > 0 && s.audit && s.audit.valid];
  const now = done.indexOf(false);
  const L = [["Add a document", "Find fingerprint slots", "protect"], ["Issue unique copies", "One per recipient", "copies"], ["A leak is traced", "Who leaked it?", "trace"], ["Document self-mutates", "Re-key exposed slots", "incidents"], ["Evidence is sealed", "Hash-chained log", "audit"]];
  $("journey").innerHTML = L.map((l, i) => `<button class="jstep ${done[i] ? "done" : i === now ? "now" : ""}" data-go="${l[2]}"><span class="dot">${done[i] ? "✓" : i + 1}</span><b>${l[0]}</b><small>${l[1]}</small></button>`).join("");
  $("journey").querySelectorAll("[data-go]").forEach(b => b.onclick = () => show(b.dataset.go));
}
$("seed").onclick = e => busy(e.target, async () => {
  const r = await api("/api/demo/seed", {json: {}}); toast(`Demo case ready: ${r.slots} slots, ${r.recipients.length} copies issued`);
  S.doc = r.doc_id; await refreshAll(); show("copies"); });

/* pipeline explorer */
const PIPE = [
  {t: "Find slots", s: "Spot swappable wordings", one: "The system reads your document and finds places where two wordings mean the same thing — “use” / “utilize”, “begin” / “start”.", tech: "A language model (or offline lexicon) proposes at most 3-word alternatives; a similarity + fluency gate rejects anything unnatural. Slots are spaced ≥ 2 words apart and keep context anchors.", claims: [1, 4, 5], viz: vizSlots},
  {t: "Keyed codes", s: "Secret key decides each choice", one: "A secret key — not a table — decides which wording each person gets. Change the key and every choice changes. Nothing stored can be stolen to reverse it.", tech: "option = [ HMAC(K, doc‖slot‖epoch‖recipient) / 2²⁵⁶ < p_slot ], with p_slot from an arcsine distribution (Tardos). No recipient→option table exists.", claims: [1, 2, 3], viz: vizKey},
  {t: "Issue copies", s: "Unique copy + honeytokens", one: "Each recipient receives their own copy, plus fake-but-believable facts and a private canary link that only exists in their version.", tech: "Per-recipient honeytokens: fabricated name, perturbed figure, codename, canary e-mail and URL. A canary hit attributes the leak independently of wording.", claims: [8], viz: vizIssue},
  {t: "Trace a leak", s: "Statistics, not guesswork", one: "Given any leaked excerpt, the system lines it up with the slots and scores every recipient. More text read = stronger evidence.", tech: "Excerpt is normalised (case, punctuation, zero-width chars), aligned via context anchors, then scored per recipient: z-score, Bonferroni p-value, posterior. Tampered slots are detected.", claims: [1, 6, 7], viz: vizTrace},
  {t: "Self-mutate", s: "Document rewrites itself", one: "After a leak, the exposed slots get new keys, slots attackers keep normalising are retired, and a new revision goes to everyone else.", tech: "Epoch advance on exposed slots; retire slots with tamper count ≥ threshold; draw replacements from a reserve; exclude suspects; old revisions remain traceable.", claims: [9, 10], viz: vizMutate}];
let pipeI = 0;
function renderPipe() {
  $("pipe").innerHTML = PIPE.map((p, i) => `<button class="pipe ${i === pipeI ? "on" : ""}" data-i="${i}"><span class="no">0${i + 1}</span><b>${p.t}</b><small>${p.s}</small></button>`).join("");
  const p = PIPE[pipeI];
  $("pipeDetail").innerHTML = `<div class="pipe-detail"><div><div class="eyebrow">Stage ${pipeI + 1} of 5</div><h3>${p.t}</h3><p>${p.one}</p><div class="tech"><b>Technically:</b> ${esc(p.tech)}</div>${p.claims.map(c => `<span class="claimtag">claim ${c}</span>`).join("")}</div><div class="viz" id="viz"></div></div>`;
  p.viz($("viz"));
  $("pipe").onclick = e => { const b = e.target.closest(".pipe"); if (b) { pipeI = +b.dataset.i; renderPipe(); } };
}
function vizSlots(el) {
  const s = [["Our ", 0], ["primary", ["primary", "main", "chief"]], [" goal is to ", 0], ["begin", ["begin", "start"]], [" hiring and ", 0], ["use", ["use", "utilize"]], [" the new budget.", 0]];
  el.innerHTML = `<div class="sentence" style="min-height:0">${s.map(x => x[1] ? `<span class="sw" style="cursor:pointer" data-a="${esc(x[1].join(" / "))}">${x[0]}</span>` : esc(x[0])).join("")}</div><div class="slotinfo" id="vzs"><span class="mut">Hover or tap a violet word →</span></div>`;
  el.querySelectorAll(".sw").forEach(w => { const f = () => $("vzs").innerHTML = w.dataset.a.split(" / ").map(a => `<span class="alt">${esc(a)}</span>`).join(" <span class='mut'>or</span> ") + " <span class='mut'>— all mean the same</span>"; w.onmouseenter = w.onclick = f; });
}
function vizKey(el) {
  el.innerHTML = `<label class="f" style="margin:0">Secret key (try changing it)<input id="vk" value="correct-horse-battery"></label><div id="vkr"></div><small class="mut">Illustration of the idea: same key + same recipient always gives the same code; a different key gives a totally different one. Nothing is stored.</small>`;
  const draw = () => { const k = $("vk").value; $("vkr").innerHTML = ["Asha", "Bilal", "Chen"].map(n => { const [a, b] = h53(k + "|" + n); const bits = Array.from({length: 8}, (_, i) => (a >>> i) & 1);
    return `<div class="row" style="gap:12px;margin:4px 0"><b style="width:52px">${n}</b><span class="mono" style="width:78px">${hex8(a)}</span><span>→</span><span class="mono" style="color:var(--accent2);letter-spacing:3px">${bits.map(x => x ? "B" : "A").join("")}</span></div>`; }).join(""); };
  $("vk").oninput = draw; draw();
}
function vizIssue(el) {
  const rows = [["Asha", "Project Falcon", "$4.2M"], ["Bilal", "Project Heron", "$4.3M"], ["Chen", "Project Osprey", "$4.1M"]];
  el.innerHTML = rows.map(r => `<div class="row" style="gap:10px;margin:3px 0"><b style="width:52px">${r[0]}</b><span class="alt">${r[1]}</span><span class="alt" style="background:rgba(240,195,90,.16);color:#ffe7ab">${r[2]}</span><span class="mono" style="color:var(--dim)">/c/${hex8(h53(r[0])[0]).slice(0, 6)}</span></div>`).join("") + `<small class="mut">Codename, figure and canary link differ for every recipient. If a fake fact or link surfaces, we know whose copy it came from.</small>`;
}
function vizTrace(el) {
  el.innerHTML = `<label class="f" style="margin:0">Leaked excerpt: <output id="vtn">8</output> sentences<input type="range" id="vt" min="1" max="30" value="8"></label><div id="vtr"></div><small class="mut">Illustration: evidence for the real leaker (Bilal) grows with every sentence; innocents stay near zero. The line is the accusation threshold.</small>`;
  const draw = () => { const n = +$("vt").value; $("vtn").textContent = n; const names = ["Bilal", "Asha", "Chen", "Dev"];
    const z = [Math.min(7, 0.95 * Math.sqrt(n * 2.1)), 0.4 + (h53("a" + n)[0] % 90) / 100, -0.2 + (h53("c" + n)[0] % 100) / 100, (h53("d" + n)[0] % 80) / 100];
    $("vtr").innerHTML = names.map((nm, i) => `<div class="row" style="gap:10px;margin:3px 0"><b style="width:46px">${nm}</b><div style="flex:1;position:relative;height:12px;background:var(--panel3);border-radius:9px"><i style="display:block;height:100%;border-radius:9px;width:${Math.max(2, z[i] / 7 * 100)}%;background:${z[i] > 3.6 ? "linear-gradient(90deg,var(--accent),var(--red))" : "var(--accent2)"};transition:width .3s"></i><u style="position:absolute;left:${3.6 / 7 * 100}%;top:-4px;bottom:-4px;width:2px;background:#fff"></u></div><small class="mono" style="width:44px">z ${z[i].toFixed(1)}</small></div>`).join(""); };
  $("vt").oninput = draw; draw();
}
function vizMutate(el) {
  el.innerHTML = `<div class="tiles" id="vmt" style="grid-template-columns:repeat(12,1fr)">${Array.from({length: 24}, (_, i) => `<div class="tile">${i + 1}</div>`).join("")}</div><div class="row"><button class="btn small" id="vmb">A leak exposes some slots</button><button class="btn ghost small" id="vmr">Reset</button></div><small class="mut">Amber = re-keyed after the leak; red = retired; teal = swapped in from reserve.</small>`;
  $("vmb").onclick = () => { const t = [...el.querySelectorAll(".tile")]; t.forEach((x, i) => { const k = h53("m" + i)[0] % 10; setTimeout(() => { x.className = "tile " + (i < 14 && i > 4 ? "rk" : k === 0 ? "rt" : k === 1 ? "ad" : ""); }, i * 35); }); };
  $("vmr").onclick = () => el.querySelectorAll(".tile").forEach(x => x.className = "tile");
}
renderPipe();

/* ================= data refresh ================= */
async function refreshAll() {
  [S.docs, S.recs] = await Promise.all([api("/api/documents"), api("/api/recipients")]);
  if ((!S.doc || !S.docs.find(d => d.id === S.doc)) && S.docs.length) S.doc = S.docs[S.docs.length - 1].id;
  $("docSel").innerHTML = S.docs.map(d => `<option value="${d.id}" ${d.id === S.doc ? "selected" : ""}>${esc(d.name)} (rev ${d.latest_rev})</option>`).join("") || "<option>No documents yet</option>";
  const ropts = S.recs.map(r => `<option value="${r.id}">${esc(r.name)}${r.status !== "active" ? " (" + r.status + ")" : ""}</option>`).join("");
  ["simWho", "cmpA", "cmpB"].forEach(id => { const keep = $(id).value; $(id).innerHTML = ropts; if (keep) $(id).value = keep; });
  if (S.recs.length > 1 && $("cmpA").value === $("cmpB").value) $("cmpB").selectedIndex = 1;
  $("rcount").innerHTML = S.recs.length ? `<div class="row">${S.recs.map(r => `<span class="chip">${esc(r.name)} <span class="tag ${r.status}" style="margin-left:4px">${esc(r.status)}</span></span>`).join("")}</div><p class="mut" style="margin:10px 0 0">${S.recs.length} recipient${S.recs.length > 1 ? "s" : ""}. Press <b>Issue unique copies</b> to give each their own wording.</p>` : "No recipients yet. Add one above, or load the demo case from the Dashboard.";
  await loadStats(); if (S.doc) loadSlotMap(); await countMutations();
}
async function countMutations() { try { const ev = await api("/api/events?limit=200"); S.mutations = ev.filter(e => e.event === "mutated").length; renderJourney(); } catch (e) {} }
$("docSel").onchange = e => { S.doc = +e.target.value; loadSlotMap(); };

/* ================= protect ================= */
$("dfile").onchange = async e => { const f = e.target.files[0]; if (!f) return; $("dname").value = f.name;
  if (/\.(txt|md)$/i.test(f.name)) $("dtext").value = await f.text(); else { $("dtext").value = ""; $("dtext").placeholder = "File selected: " + f.name; } };
async function afterAddDoc(r) {
  $("dinfo").textContent = `✓ ${r.slots} slots in ${r.sentences} sentences`; S.doc = r.doc_id; await refreshAll();
  toast(`Found ${r.slots} slots. About ${r.min_slots_for_50_recipients} readable slots identify one of 50 recipients.`); $("slotView").scrollIntoView({behavior: "smooth", block: "center"}); }
$("addDoc").onclick = e => busy(e.target, async () => {
  const f = $("dfile").files[0]; let r;
  if (f && !/\.(txt|md)$/i.test(f.name)) { const fd = new FormData(); fd.append("file", f); fd.append("name", $("dname").value); r = await api("/api/documents", {method: "POST", body: fd}); }
  else { if (!$("dtext").value.trim()) return toast("Paste some text or choose a file first.", true); r = await api("/api/documents", {json: {name: $("dname").value || "Untitled", text: $("dtext").value}}); }
  await afterAddDoc(r); });
$("useSample").onclick = e => busy(e.target, async () => { const r = await api("/api/demo/seed", {json: {}}); S.doc = r.doc_id; await refreshAll(); toast("Sample business plan, 6 recipients and their copies are ready."); });
async function loadSlotMap() {
  if (!S.doc) { $("slotView").innerHTML = '<span class="mut">No document yet.</span>'; S.slotsActive = 0; return; }
  const p = await api(`/api/documents/${S.doc}/preview`); let out = "", pos = 0; const t = p.base_text, act = p.slots.filter(s => s.active);
  S.slotsActive = act.length; S.sentences = p.stats.sentences;
  for (const s of act) { out += esc(t.slice(pos, s.start)) + `<span class="slot" data-id="${s.id}" data-pool="${esc(s.pool.join("|"))}" data-ep="${s.epoch}">${esc(t.slice(s.start, s.end))}</span>`; pos = s.end; }
  out += esc(t.slice(pos)); $("slotView").innerHTML = out.replace(/\[\[HT:[^\]]+\]\]/g, m => `<mark>${m}</mark>`);
  $("slotInfo").textContent = `${act.length} active slots in ${p.stats.sentences} sentences (revision ${p.rev}, ${p.stats.spares} spares in reserve). Click a violet word. Yellow marks are honeytoken placeholders.`;
  $("slotView").onclick = e => { const s = e.target.closest(".slot"); if (!s) return; $("slotView").querySelectorAll(".sel").forEach(x => x.classList.remove("sel")); s.classList.add("sel");
    $("slotPick").innerHTML = `<b>Slot #${s.dataset.id}</b> <span class="mut">(key epoch ${s.dataset.ep})</span> — each recipient gets one of: ` + s.dataset.pool.split("|").map(a => `<span class="alt">${esc(a)}</span>`).join(" ") + ` <span class="mut">· chosen by the secret key, never stored</span>`; };
}
$("addRec").onclick = async () => { if (!$("rname").value.trim()) return toast("Enter a name first", true);
  await api("/api/recipients", {json: {name: $("rname").value, email: $("remail").value}}); $("rname").value = $("remail").value = ""; refreshAll(); };
$("distribute").onclick = e => busy(e.target, async () => { if (!S.doc) return toast("Add a document first", true); if (!S.recs.length) return toast("Add at least one recipient first", true);
  const r = await api(`/api/documents/${S.doc}/distribute`, {json: {}}); toast(`Revision ${r.rev} issued to ${r.recipients.length} recipients`); await refreshAll(); show("copies"); });

/* ================= copies ================= */
function fpGlyph(text) { const [a, b] = h53(text), [c, d] = h53(text, 7); const bits = []; [a, b, c, d].forEach(n => { for (let i = 0; i < 16; i++) bits.push((n >>> (i * 2)) & 3); });
  const col = ["#2d2822", "#e8934a", "#a592ff", "#4fb3a9"]; return bits.slice(0, 64).map(x => `<i style="background:${col[x]}"></i>`).join(""); }
async function loadCopies() {
  await refreshAll();
  if (!S.doc || !S.recs.length) { $("rgrid").innerHTML = '<div class="empty" style="grid-column:1/-1">No copies yet. Add recipients and issue copies in <b>Protect Document</b>, or load the demo case.</div>'; }
  else {
    const vs = await Promise.all(S.recs.map(r => fetch(`/api/documents/${S.doc}/versions/${r.id}`).then(x => x.ok ? x.json() : null).catch(() => null)));
    $("copiesSub").textContent = `${vs.filter(Boolean).length} unique copies of “${(S.docs.find(d => d.id === S.doc) || {}).name || "document"}”. Each fingerprint below is computed from that recipient's actual text.`;
    $("rgrid").innerHTML = S.recs.map((r, i) => `<div class="rcard ${r.status === "suspect" ? "sus" : ""}" style="animation-delay:${i * 60}ms"><h4>${esc(r.name)}</h4><small>${esc(r.email || "no email")}</small>
      <div class="fp">${vs[i] ? fpGlyph(vs[i].text) : ""}</div><div class="fplabel">${vs[i] ? "FP-" + hex8(h53(vs[i].text)[0]).toUpperCase() : "NOT ISSUED"}</div>
      <div class="acts"><span class="tag ${r.status}">${esc(r.status)}</span>${vs[i] ? `<a href="/api/documents/${S.doc}/download/${r.id}">download</a><a href="#" data-cmp="${r.id}">compare</a>` : ""}</div></div>`).join("");
    $("rgrid").querySelectorAll("[data-cmp]").forEach(a => a.onclick = ev => { ev.preventDefault(); $("cmpA").value = a.dataset.cmp; if ($("cmpB").value === a.dataset.cmp) $("cmpB").selectedIndex = ($("cmpA").selectedIndex + 1) % S.recs.length; $("cmpGo").click(); $("cmpAv").scrollIntoView({behavior: "smooth", block: "center"}); });
  }
  loadHoneytokens();
}
async function compare() {
  if (!S.doc || $("cmpA").value === $("cmpB").value) return toast("Pick two different recipients", true);
  const r = await api(`/api/documents/${S.doc}/compare?a=${$("cmpA").value}&b=${$("cmpB").value}`);
  const html = a => a.map(x => x.d ? `<mark class="d">${esc(x.t)}</mark>` : esc(x.t)).join(" ");
  $("cmpAv").innerHTML = html(r.a); $("cmpBv").innerHTML = html(r.b);
  $("cmpAh").textContent = $("cmpA").selectedOptions[0].text; $("cmpBh").textContent = $("cmpB").selectedOptions[0].text;
  $("cmpInfo").innerHTML = `<b>${r.differences}</b> passages differ between these two copies. Both read naturally; only the highlighted wording is different.`;
}
$("cmpGo").onclick = compare;
async function loadHoneytokens() {
  const h = await api("/api/honeytokens");
  $("httable").innerHTML = "<tr><th>Recipient</th><th>Kind</th><th>Planted value</th><th>Trap</th></tr>" + (h.slice(0, 30).map(x =>
    `<tr><td>${esc(x.name)}</td><td><span class="tag">${esc(x.kind)}</span></td><td>${esc(x.value)}</td><td>${/url|email/.test(x.kind) ? `<button class="btn secondary small" data-tag="${esc(x.tag)}" data-n="${esc(x.name)}">⚑ Trigger canary</button>` : '<span class="mut">content marker</span>'}</td></tr>`).join("")
    || `<tr><td colspan=4 class="empty">None yet. Use a document containing [[HT:…]] markers (the sample plan has them) and issue copies.</td></tr>`);
  $("httable").querySelectorAll("[data-tag]").forEach(b => b.onclick = async () => { await fetch("/c/" + b.dataset.tag); toast(`🚨 Canary opened — this link only exists in ${b.dataset.n}'s copy`, true); loadStats(); });
}

/* ================= trace ================= */
const fmtOdds = p => !p || p <= 0 ? "essentially impossible" : p >= 0.5 ? "likely by chance" : "1 in " + Math.round(1 / p).toLocaleString();
function renderResult(r, saved) {
  S.res = r; const top = r.ranking[0], thr = r.threshold_z || 3, max = Math.max(thr * 1.4, ...r.ranking.map(x => x.z), 1);
  $("readable").textContent = `${r.n_observed} readable slots (≈${r.slots_needed_noise_free} needed for a firm call)`;
  if (!r.ranking.length) { $("result").innerHTML = '<div class="panel"><div class="empty">No issued copies to compare against yet.</div></div>'; return; }
  const acc = new Set(r.accused.map(a => a.recipient_id)), lk = new Set((r.likely || []).map(a => a.recipient_id));
  const v = r.verdict, who = (r.accused[0] || r.likely[0] || top), pct = v === "inconclusive" ? Math.min(60, Math.round((r.n_observed / Math.max(1, r.slots_needed_noise_free)) * 60)) : Math.round(Math.min(.999, who.posterior) * 1000) / 10;
  const head = v === "accused" ? [`Source identified: ${esc(who.name)}`, `This excerpt matches ${esc(who.name)}'s copy on <b>${who.matches} of ${who.matches + who.mismatches}</b> readable slots. The chance an innocent recipient would score this well is <b>${fmtOdds(who.p_value_bonferroni)}</b>.`]
    : v === "likely" ? [`Likely source: ${esc(who.name)}`, `Strong lead, but not yet at the strict threshold. Treat as an investigative lead and look for more text or a canary hit.`]
    : ["Not enough evidence yet", `Only ${r.n_observed} readable slots found; roughly ${r.slots_needed_noise_free} are needed to name one person. Paste a longer excerpt, or check the honeytoken trail.`];
  const C = 2 * Math.PI * 52, off = C * (1 - pct / 100);
  const beads = who ? Array.from({length: who.matches}, (_, i) => `<i class="m" style="animation-delay:${i * 25}ms"></i>`).join("") + Array.from({length: who.mismatches}, (_, i) => `<i class="x" style="animation-delay:${(who.matches + i) * 25}ms"></i>`).join("") : "";
  $("result").innerHTML = `
  <div class="verdict ${v}"><div class="gauge"><svg width="128" height="128" viewBox="0 0 128 128"><circle class="bg" cx="64" cy="64" r="52"/><circle class="fg" cx="64" cy="64" r="52" stroke-dasharray="${C}" stroke-dashoffset="${C}" id="gfg"/></svg><div class="v"><div>${pct}%<small>${v === "inconclusive" ? "EVIDENCE" : "CONFIDENCE"}</small></div></div></div>
    <div><div class="eyebrow" style="margin:0">${saved ? "Incident #" + r.leak_id + " recorded" : "Live preview · not saved"}</div><h2>${head[0]}</h2><p>${head[1]}</p>
      ${(r.honeytoken_hits || []).length ? `<div class="ht">🍯 <b>Honeytoken match:</b> ` + r.honeytoken_hits.map(h => `the ${esc(h.kind)} planted in <b>${esc(h.name)}</b>'s copy appears in the leak`).join("; ") + `</div>` : ""}</div>
    <div class="row" style="flex-direction:column;align-items:stretch">${saved ? `<a class="btn secondary small" href="/api/leaks/${r.leak_id}/report" target="_blank" rel="noopener">📄 Evidence report</a><button class="btn small" id="mutNow">↻ Self-mutate document</button>` : `<button class="btn small" id="recNow">Record as incident</button>`}</div></div>
  <div class="grid2 wl"><div class="panel"><div class="panel-h"><div><h2>Suspect line-up</h2><p>Bar length = ${G("z-score", "How many standard deviations above chance this recipient's match is. Higher = stronger evidence.")}. A bar must cross the white line to be named.</p></div></div>
    ${r.ranking.slice(0, 8).map((x, i) => { const cls = acc.has(x.recipient_id) ? "accused" : lk.has(x.recipient_id) ? "likely" : ""; return `<div class="lineup-row ${cls} ${i === 0 ? "top" : ""}"><b>${esc(x.name)}</b><div class="bar"><i data-w="${Math.max(1.5, x.z / max * 100)}"></i><u style="left:${thr / max * 100}%"></u></div><small>z ${x.z} · ${x.matches}/${x.matches + x.mismatches} slots · ${G("p", "Chance of scoring this well by luck, corrected for the number of recipients. Smaller = stronger.")} ${x.p_value_bonferroni < 0.001 ? "&lt;0.001" : x.p_value_bonferroni.toFixed(3)}</small></div>`; }).join("")}</div>
  <div class="panel"><h2>Slot-by-slot evidence</h2><p class="mut" style="margin:2px 0">${who ? esc(who.name) : ""}'s copy vs the leak. <span style="color:var(--green)">●</span> same wording <span style="color:var(--red)">●</span> different.</p><div class="beads">${beads}</div>
    <div style="margin-top:12px"><small class="mut">Readable slots ${r.n_observed} / ≈${r.slots_needed_noise_free} needed</small><div class="progress"><i style="width:${Math.min(100, r.n_observed / Math.max(1, r.slots_needed_noise_free) * 100)}%"></i></div></div>
    ${r.n_tampered ? `<p class="mut" style="font-size:12px">⚠ ${r.n_tampered} slots looked deliberately altered — they're flagged for retirement when you self-mutate.</p>` : ""}</div></div>`;
  requestAnimationFrame(() => requestAnimationFrame(() => { $("result").querySelectorAll(".bar i").forEach(i => i.style.width = i.dataset.w + "%"); const g = $("gfg"); if (g) g.style.strokeDashoffset = off; }));
  if ($("mutNow")) $("mutNow").onclick = e => busy(e.target, () => doMutation(r.doc_id, r.leak_id));
  if ($("recNow")) $("recNow").onclick = e => busy(e.target, recordLeak);
}
let tmr; $("leak").oninput = () => { clearTimeout(tmr); tmr = setTimeout(async () => { const text = $("leak").value; if (text.trim().length < 20) return;
  try { renderResult(await api("/api/trace", {json: {text, doc_id: S.doc, persist: false}}), false); } catch (e) {} }, 500); };
async function recordLeak() { const r = await api("/api/trace", {json: {text: $("leak").value, doc_id: S.doc}}); S.lastLeak = r.leak_id; renderResult(r, true); toast(`Incident #${r.leak_id} recorded`); loadStats(); return r; }
$("record").onclick = e => busy(e.target, async () => { if ($("leak").value.trim().length < 20) return toast("Paste at least a couple of sentences first.", true); await recordLeak(); });
$("simN").oninput = e => $("simNo").textContent = e.target.value + " sentences";
async function simulate(who, n, mode) {
  const r = await api("/api/simulate/leak", {json: {doc_id: S.doc, recipient_id: who, sentences: n, mode}});
  $("leak").value = r.simulated.leak_text; S.lastLeak = r.leak_id; renderResult(r, true); loadStats(); return r; }
$("simGo").onclick = e => busy(e.target, async () => {
  if (!S.recs.length || !S.doc) return toast("Load the demo case first (Dashboard).", true);
  const r = await simulate(+$("simWho").value, +$("simN").value, $("simMode").value);
  const who = $("simWho").selectedOptions[0].text.replace(/ \(.*/, ""), hit = r.accused[0] && r.accused[0].name;
  toast(hit ? (hit === who ? `✓ Caught ${hit}.` : `Wrong person: ${hit}`) : "Not enough evidence in this excerpt — try a longer one.", !hit || hit !== who);
  $("result").scrollIntoView({behavior: "smooth", block: "start"}); });

/* ================= incidents / mutation ================= */
async function loadIncidents() {
  await refreshAll(); const l = await api("/api/leaks");
  $("itable").innerHTML = "<tr><th>#</th><th>Time</th><th>Verdict</th><th>Accused</th><th></th></tr>" + (l.map(x =>
    `<tr><td>${x.id}</td><td class="mono">${esc(x.ts.replace("T", " ").slice(0, 19))}</td><td><span class="tag ${x.verdict}">${esc(x.verdict)}</span></td><td>${esc(x.accused.join(", ") || "—")}</td>
     <td style="white-space:nowrap"><a href="/api/leaks/${x.id}/report" target="_blank" rel="noopener">Evidence report</a> &nbsp; <button class="btn small" data-mut="${x.id}" data-doc="${x.doc_id}">↻ Self-mutate</button></td></tr>`).join("")
    || `<tr><td colspan=5 class="empty">No incidents yet. Trace a leak first (step 3).</td></tr>`);
  $("itable").querySelectorAll("[data-mut]").forEach(b => b.onclick = () => busy(b, () => doMutation(+b.dataset.doc, +b.dataset.mut)));
}
async function doMutation(docId, leakId) {
  const before = await api(`/api/documents/${docId}/preview`); const r = await api(`/api/documents/${docId}/mutate`, {json: {leak_id: leakId}});
  const after = await api(`/api/documents/${docId}/preview`); S.doc = docId; await refreshAll(); S.mutations++; renderJourney();
  show("incidents"); $("mutPanel").hidden = false;
  const rk = new Set(r.changes.rekeyed), rt = new Set(r.changes.retired), ad = new Set(r.changes.added);
  const ids = [...new Set([...before.slots.map(s => s.id), ...after.slots.map(s => s.id)])].sort((a, b) => a - b);
  // Detailed per-slot grid is intentionally hidden in the presentation build; keep the mutation counts below.
  const nm = id => (S.recs.find(x => x.id === id) || {}).name || id;
  $("mutTimeline").innerHTML = `<div class="rev"><b>Rev ${r.new_rev - 1}</b><small>leaked · stays traceable</small></div><span class="arrow">→</span><div class="rev new"><b>Rev ${r.new_rev}</b><small>issued to ${r.reissued_to.length} recipients</small></div>`;
  $("mutOut").innerHTML = `<div class="steps4"><div class="s4"><em>RE-KEYED</em><b>${r.changes.rekeyed.length} slots</b></div>
    <div class="s4"><em>RETIRED</em><b>${r.changes.retired.length} slots</b></div>
    <div class="s4"><em>ADDED</em><b>${r.changes.added.length} from reserve</b></div>
    <div class="s4"><em>SUSPECTS</em><b>${esc(r.suspects_flagged.map(nm).join(", ") || "none")}</b></div></div>`;
  toast(`Document mutated → revision ${r.new_rev}`); $("mutPanel").scrollIntoView({behavior: "smooth", block: "start"}); return r;
}

/* ================= audit ================= */
const EVI = {document_added: ["📄", "Document added"], recipient_added: ["👤", "Recipient added"], distributed: ["📨", "Copies issued", "good"], leak_traced: ["🔎", "Leak traced"], canary_hit: ["🚨", "Canary opened", "alert"], mutated: ["↻", "Document mutated", "good"], login: ["🔓", "Signed in"], login_failed: ["⛔", "Failed sign-in", "alert"], account_created: ["✨", "Account created"]};
async function loadAudit() {
  const ev = await api("/api/events?limit=40"); const v = await api("/api/audit/verify");
  $("chainTitle").textContent = v.valid ? "✓ Chain intact — nothing has been altered" : "✗ Chain broken at block " + v.broken_at;
  $("chainSub").innerHTML = v.valid ? `Head fingerprint <span class="mono">${esc(v.head.slice(0, 24))}…</span>` : "Records were changed after being written.";
  $("chainView").innerHTML = ev.slice().reverse().map(e => { const [ic, lab, cls] = EVI[e.event] || ["•", e.event]; const det = e.event === "leak_traced" ? (e.payload.names || []).join(", ") || e.payload.verdict : e.event === "distributed" ? `${(e.payload.recipients || []).length} recipients · rev ${e.payload.rev}` : e.event === "mutated" ? `rev ${e.payload.from_rev} → ${e.payload.to_rev}` : e.payload.name || "";
    return `<div class="block ${cls || ""}"><div class="n">${ic}</div><div><b>${lab}</b> <span class="mut">${esc(det)}</span><div class="h">sha256 ${esc(e.hash.slice(0, 40))}…</div></div><time>${esc((e.ts || "").slice(11, 19))}</time></div>`; }).join("") || '<div class="empty">No events yet.</div>';
}
$("verify").onclick = async e => { e.target.disabled = true; $("chainTitle").textContent = "Verifying every block…"; await sleep(500); await loadAudit(); e.target.disabled = false; loadStats(); };

/* ================= technology ================= */
const NOVEL = [["🔑", "Table-free keyed codes", "Each recipient's wording is derived from an HMAC of a secret key — no recipient-to-version table exists to leak.", "claims 1 · 3", "protect"],
  ["⚖", "Collusion-resistant score + p-values", "Tardos-style arcsine bias means colluders who mix copies can still be accused with a stated statistical confidence.", "claims 2 · 7", "trace"],
  ["↻", "Self-mutation after a leak", "Exposed slots are re-keyed, tampered slots retired, reserves swapped in — and old revisions stay traceable. The most distinctive part.", "claims 6 · 9 · 10", "incidents"],
  ["🍯", "Honeytokens + canary links", "A second, independent trail: fake facts and links unique per recipient that phone home when opened.", "claim 8", "copies"],
  ["📝", "Survives copy-paste & retyping", "The fingerprint lives in the words, not the file, so it persists through copy-paste and retyping.", "claim 5", "trace"],
  ["⛓", "Hash-chained evidence", "Every event is chained; the evidence report carries scores, p-values and the chain head.", "claim 12", "audit"]];
const CLAIMS = [[1, "Slots + keyed option index + alignment + per-recipient score", "Protect → Trace"], [2, "Arcsine-biased keyed variate → collusion-resistant score", "Trace (score and p-value)"], [3, "No recipient→option table stored", "Technology (novelty cards)"],
  [4, "LLM alternatives gated by similarity + fluency", "Protect (slot map)"], [5, "Slot spacing + context anchors, 2-sided → 1-sided fallback", "Protect · Trace"], [6, "Tampered-slot detection and counting", "Trace ('altered' note) → Self-mutation"],
  [7, "Bonferroni p-value, threshold from false-accusation rate, minimum slots", "Trace (verdict and p-value)"], [8, "Honeytokens + canary identifiers", "Copies & Honeytokens"], [9, "Re-key exposed, retire tampered, reserve replacements, exclude suspects", "Self-Mutation"],
  [10, "Evaluate leak against every issued revision", "Trace (automatic)"], [11, "Normalisation (case, punctuation, hidden characters)", "Trace (automatic)"], [12, "Hash-chained log + evidence report", "Audit Chain · Evidence report"]];
const PRIOR = ["<b>Synonym-swap e-mail tagging</b> (e.g. US 2009/0187629) stores a copy→recipient record and has no statistics. Ours derives codes from a key with <b>no table</b> (claim 3) and outputs p-values (claims 2, 7).",
  "<b>Tardos tracing</b> exists for media content. Ours applies a keyed, arcsine-biased variant to <b>natural-language word choices</b> with context-anchor alignment.",
  "<b>Nothing found</b> covering post-leak <b>self-mutation</b> with tamper-driven slot replacement (claims 6, 9, 10) — the strongest differentiator, but absence in a quick search is not proof."];
const LIMITS = ["Short excerpts carry few bits: 2–4 sentences are not enough; about 16 sentences name one of 50 recipients strictly.", "If an attacker rewrites every swappable word to one form (or runs the text through an LLM paraphraser) the wording fingerprint is erased — the system then accuses nobody and relies on honeytokens.",
  "Collusion by 3+ people needs the full document for a strong accusation.", "Model-based quality gates and LLM generators are implemented but were not run against a live service in the build sandbox.", "Output is probabilistic technical evidence, not proof of guilt."];
let RES = null, chartKey = "E1";
const CH = {E1: {title: "Excerpt length", x: "sentences leaked", match: r => /^E1/.test(r.experiment), xv: r => parseFloat(r.param), note: "Top-1 is right most of the time after ~8 sentences; a strict accusation needs about 16 — and the false-accusation rate stays at 0%."},
  E4: {title: "Attacker edits words", x: "% of slots the attacker changed", match: r => /^E4/.test(r.experiment), xv: r => parseFloat(r.param), note: "Even with half the slots edited the leaker is still named; at 75% edits the system gets cautious instead of guessing."},
  E5: {title: "Collusion", x: "number of colluders mixing copies", match: r => /^E5 collusion \(random/.test(r.experiment), xv: r => parseFloat(r.param), note: "Two colluders are caught in most cases; with more colluders the system still avoids falsely accusing the innocent."}};
async function loadTech() {
  $("novel").innerHTML = NOVEL.map(n => `<div class="novel"><div class="ic">${n[0]}</div><h3>${n[1]}</h3><p>${n[2]}</p><span class="claimtag">${n[3]}</span><button class="btn secondary small" data-go="${n[4]}">See it live →</button></div>`).join("");
  $("novel").querySelectorAll("[data-go]").forEach(b => b.onclick = () => show(b.dataset.go));
  $("claims").innerHTML = "<tr><th>Claim</th><th>What it covers</th><th>Where to see it</th></tr>" + CLAIMS.map(c => `<tr><td><span class="claimtag" style="margin:0">${c[0]}</span></td><td>${esc(c[1])}</td><td class="mut">${esc(c[2])}</td></tr>`).join("");
  $("prior").innerHTML = PRIOR.map(p => `<li>${p}</li>`).join(""); $("limits").innerHTML = LIMITS.map(p => `<li>${esc(p)}</li>`).join("");
  $("chartTabs").innerHTML = Object.entries(CH).map(([k, v]) => `<button class="chip ${k === chartKey ? "on" : ""}" data-k="${k}">${v.title}</button>`).join("");
  $("chartTabs").onclick = e => { const b = e.target.closest(".chip"); if (b) { chartKey = b.dataset.k; loadTech(); } };
  if (!RES) { try { RES = await api("/api/results"); } catch (e) { RES = []; } }
  drawChart();
}
function drawChart() {
  const c = CH[chartKey], rows = RES.filter(c.match).map(r => ({x: c.xv(r), top1: +r.top1, acc: +r.accused_correct, lk: +r.likely_correct, fa: +r.false_accusation})).sort((a, b) => a.x - b.x);
  if (!rows.length) { $("chart").innerHTML = '<text x="20" y="40">Results file not found.</text>'; return; }
  const W = 520, H = 250, L = 40, R = 12, T = 34, B = 44, xs = rows.map(r => r.x), x0 = Math.min(...xs), x1 = Math.max(...xs);
  const X = v => L + (x1 === x0 ? .5 : (v - x0) / (x1 - x0)) * (W - L - R), Y = v => T + (1 - v) * (H - T - B);
  const line = (k, col) => `<path d="${rows.map((r, i) => (i ? "L" : "M") + X(r.x).toFixed(1) + " " + Y(r[k]).toFixed(1)).join("")}" style="stroke:${col};fill:none;stroke-width:2.4"/>` + rows.map(r => `<circle cx="${X(r.x)}" cy="${Y(r[k])}" r="3.5" style="fill:${col}"><title>${c.x}: ${r.x} → ${(r[k] * 100).toFixed(0)}%</title></circle>`).join("");
  $("chart").innerHTML = [0, .25, .5, .75, 1].map(g => `<line class="gl" x1="${L}" x2="${W - R}" y1="${Y(g)}" y2="${Y(g)}"/><text x="${L - 6}" y="${Y(g) + 3}" text-anchor="end">${g * 100}%</text>`).join("") +
    rows.map(r => `<text x="${X(r.x)}" y="${H - B + 16}" text-anchor="middle">${r.x}</text>`).join("") + `<text x="${(L + W) / 2}" y="${H - 8}" text-anchor="middle">${c.x}</text>` +
    line("top1", "var(--accent2)") + line("lk", "var(--gold)") + line("acc", "var(--accent)") + line("fa", "var(--red)") +
    `<g transform="translate(${L + 8},12)" style="font-size:10px"><circle cx="0" cy="0" r="4" style="fill:var(--accent2)"/><text x="8" y="3">best guess right</text><circle cx="100" cy="0" r="4" style="fill:var(--gold)"/><text x="108" y="3">named or likely</text><circle cx="200" cy="0" r="4" style="fill:var(--accent)"/><text x="208" y="3">strict accusation</text><circle cx="298" cy="0" r="4" style="fill:var(--red)"/><text x="306" y="3">innocent accused</text></g>`;
  $("chartNote").textContent = c.note;
}

/* ================= human study ================= */
async function loadStudy() {
  $("studyUrl").textContent = location.origin + "/study"; const r = await api("/api/study/results");
  if (!r.responses) { $("studyOut").className = "empty"; $("studyOut").textContent = "No responses yet."; return; }
  const verdict = r.binomial_p_two_sided === null ? "all answers were 'no difference'" : r.binomial_p_two_sided < 0.05 ? "people favour one copy: the variants may read unevenly" : "no copy is preferred, as hoped";
  $("studyOut").className = "";
  $("studyOut").innerHTML = `<div class="kpis" style="grid-template-columns:repeat(2,1fr)"><div class="kpi"><b>${r.responses}</b><span>answers from ${r.participants} people</span></div><div class="kpi"><b>${r.no_difference}</b><span>saw no difference</span></div>
    <div class="kpi"><b>${r.chose_copy_a} / ${r.chose_copy_b}</b><span>chose copy A / B</span></div><div class="kpi ${r.meaning_differs ? "hot" : ""}"><b>${r.meaning_differs_pct}%</b><span>said meaning differs (target &lt;5%)</span></div></div>
    <p>Reading: ${esc(verdict)}.</p>${r.odd_words.length ? "<p><b>Words flagged as odd:</b> " + r.odd_words.map(esc).join("; ") + "</p>" : ""}`;
}
$("studyRefresh").onclick = loadStudy;

/* ================= live feed ================= */
const nameOf = id => (S.recs.find(r => r.id === id) || {}).name || ("recipient " + id);
function describe(e) { const p = e.payload || {};
  switch (e.event) {
    case "document_added": return [`📄 Document added: ${esc(p.name)} (${p.slots} slots)`];
    case "recipient_added": return [`👤 Recipient added: ${esc(p.name)}`];
    case "distributed": return [`📨 Copies issued: ${(p.recipients || []).length} recipients, revision ${p.rev}`, "good"];
    case "leak_traced": return p.accused && p.accused.length ? [`🔎 <b>Leak traced to ${esc((p.names || []).join(", "))}</b>`, "alert"] : [`🔎 Leak traced: ${esc(p.verdict)}`];
    case "canary_hit": return [`🚨 <b>Canary opened</b>${p.recipient_id ? " · copy belongs to " + esc(nameOf(p.recipient_id)) : " · unknown tag"}`, "alert"];
    case "mutated": return [`↻ Document mutated: revision ${p.from_rev} → ${p.to_rev}`, "good"];
    case "login_failed": return [`⛔ Failed sign-in attempt`, "alert"]; case "login": return [`🔓 Signed in`]; case "account_created": return [`✨ Account created`];
    default: return [esc(e.event)]; } }
function addFeed(e, quiet) { const [html, cls] = describe(e); const li = document.createElement("li"); li.className = cls || "";
  li.innerHTML = `${html}<time>${esc((e.ts || "").replace("T", " ").slice(11, 19))}</time>`; $("feedList").prepend(li);
  while ($("feedList").children.length > 60) $("feedList").lastChild.remove();
  if (!quiet) { if (!$("feed").classList.contains("open")) { S.unread++; $("feedN").textContent = S.unread; } if (cls === "alert") toast(li.textContent.replace(/\d\d:\d\d:\d\d$/, ""), true); } }
function connect() { const es = new EventSource("/api/stream");
  es.onopen = () => { $("dot").className = "status-dot"; $("dotT").textContent = "System online · live"; };
  es.onerror = () => { $("dot").className = "status-dot off"; $("dotT").textContent = "Reconnecting…"; };
  es.onmessage = m => { const e = JSON.parse(m.data); addFeed(e); loadStats();
    if (["recipient_added", "document_added", "distributed"].includes(e.event)) refreshAll();
    if (e.event === "mutated") S.mutations = Math.max(S.mutations, 1); }; }

/* ================= boot ================= */
(async () => {
  api("/api/me").then(r => { $("me").textContent = r.user; $("av").textContent = (r.user || "A")[0].toUpperCase(); });
  await refreshAll(); (await api("/api/events?limit=25")).forEach(e => addFeed(e, true));
  show(location.hash.slice(1) || "overview"); connect();
})();
