"use strict";
const $ = id => document.getElementById(id), au = $("au");
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const S = { me: null, home: null, lists: {}, q: [], qi: -1, shuf: false, rep: 0, liked: new Set(), cat: "All", view: "home", lrc: [], busy: false };
const toast = m => { const t = $("toast"); t.textContent = m; t.classList.add("on"); setTimeout(() => t.classList.remove("on"), 2500) };
async function api(p, method = "GET", body) {
  try {
    const r = await fetch("/api/" + p, { method, headers: body ? { "Content-Type": "application/json" } : {}, body: body && JSON.stringify(body) });
    const j = await r.json().catch(() => ({})); if (!r.ok) throw Object.assign(new Error(j.error || "Error"), { code: r.status }); return j;
  } catch (e) { if (e.code === undefined) toast("Network error"); throw e }
}
const fmt = s => isFinite(s) ? Math.floor(s / 60) + ":" + String(Math.floor(s % 60)).padStart(2, "0") : "0:00";
const fill = el => el.style.setProperty("--v", (el.max ? el.value / el.max * 100 : 0) + "%");
const img = (t, c) => t.cover ? `<img class="${c || ""}" src="${esc(t.cover)}" loading="lazy" alt="">` : `<div class="ph ${c || ""}"></div>`;
function reg(name, arr) { S.lists[name] = arr; return name }
const song = (t, l, i) => `<div class="sc" data-l="${l}" data-i="${i}">${img(t)}<b>${esc(t.title)}</b><small>${esc(t.artist)}${t.src === "itunes" ? " · 30s" : ""}</small></div>`;
const row = (t, l, i) => `<div class="rw ${S.q[S.qi]?.id === t.id ? "cur" : ""}" data-l="${l}" data-i="${i}">${img(t)}<div class="tx"><b>${esc(t.title)}</b><small>${esc(t.artist)}${t.src === "itunes" ? " · 30s preview" : ""}</small></div><span class="pb">${S.q[S.qi]?.id === t.id && !au.paused ? "⏸" : "▶"}</span></div>`;
async function more() {   // infinite scroll: Python /api/feed se agla page
  const F = S.feed; if (!F || F.busy || F.dead >= 4 || S.view !== "home") return; F.busy = true;
  try { const r = await api("feed?cat=" + encodeURIComponent(F.cat) + "&page=" + F.page); F.page = r.next;
    const have = new Set(F.items.map(t => t.id)), add = r.items.filter(t => !have.has(t.id)); F.dead = add.length ? 0 : F.dead + 1;
    const base = F.items.length; F.items.push(...add); const el = $("feed"); if (el && S.feed === F) el.insertAdjacentHTML("beforeend", add.map((t, i) => row(t, "feed", base + i)).join(""));
    if (F.dead >= 4 && $("more")) $("more").textContent = "Abhi itne hi — API keys ya internet check karo"; else if (!add.length) setTimeout(more, 50);
  } catch { F.dead++ } F.busy = false; const m = $("more"); if (m && F.dead < 4) { const b = m.getBoundingClientRect(), v = $("view").getBoundingClientRect(); if (b.top < v.bottom + 500) setTimeout(more, 100) } }
function applyTheme(T) { const r = document.documentElement.style;
  for (const [k, v] of [["--p", T.primary], ["--p2", T.secondary], ["--bg1", T.bg1], ["--bg2", T.bg2], ["--bg3", T.bg3]]) if (v) r.setProperty(k, v);
  if (T.font) document.body.style.fontFamily = T.font + ",system-ui,sans-serif"; document.title = T.app_name || "WSK MUSIC" }
const hello = () => { const h = new Date().getHours(); return h < 12 ? "Good Morning!" : h < 17 ? "Good Afternoon!" : "Good Evening!" };

// ---------- views
const V = {
  async home() {
    if (!S.home) S.home = await api("home"); const H = S.home, T = H.theme; S.me = H.me; S.liked = new Set(H.liked.map(t => t.id)); applyTheme(T);
    const pop = S.cat === "All" ? H.rec : (H.rows[S.cat] || []);
    const L = { pop: reg("pop", pop), fav: reg("fav", H.liked), rec: reg("rec", H.rec), loc: reg("loc", H.local), hist: reg("hist", H.hist) };
    const b = T.banner_img || (H.local[0] || H.rec[0] || {}).cover || "", hs = (l, a) => `<div class="hs">${a.map((t, i) => song(t, l, i)).join("")}</div>`;
    const P = {
      banner: `<div class="ban" style="--bg:url('${esc(b)}')"><b>${esc(T.tagline || "YOUR MUSIC. YOUR WORLD.")}</b><p>${esc(T.banner_text || "Aapke liye naye gaane")}</p><button class="btn" data-play="rec">▶ ${esc(T.banner_btn || "Start Listening")}</button></div>`,
      cats: `<div class="chips">${["All", ...T.cat_names].map(c => `<button class="${c === S.cat ? "on" : ""}" data-cat="${esc(c)}">${esc(c)}</button>`).join("")}</div>`,
      popular: pop.length ? (T.layout === "list" ? pop.map((t, i) => row(t, L.pop, i)).join("") : hs(L.pop, pop)) : '<div class="empty">Gaane load nahi hue — Admin → System check dekho</div>',
      recent: H.hist.length ? hs(L.hist, H.hist) : "", new: H.local.length ? hs(L.loc, H.local) : "",
      quick: (() => { const a = [...H.hist, ...H.rec].filter((t, i, z) => z.findIndex(x => x.id === t.id) === i).slice(0, 6), l = reg("quick", a);
        return a.length ? `<div class="qg">${a.map((t, i) => `<div class="qt" data-l="${l}" data-i="${i}">${img(t)}<b>${esc(t.title)}</b></div>`).join("")}</div>` : "" })(),
      fav: H.liked.map((t, i) => row(t, L.fav, i)).join("") || '<div class="empty">♡ dabao — liked gaane yahan aayenge</div>' };
    S.feed = { cat: S.cat === "All" ? "" : S.cat, page: 0, items: [], busy: false, dead: 0 }; reg("feed", S.feed.items);
    $("view").innerHTML = `<div class="hd"><div class="av">${S.me ? esc(S.me.name[0].toUpperCase()) : "W"}</div><div><small>${hello()}</small><b>${S.me ? esc(S.me.name) : esc(T.app_name || "WSK MUSIC")}</b></div>
    <div class="sp"><button class="gb" data-v="search">🔍</button><button class="gb" data-v="menu">☰</button></div></div>` +
      T.sec.filter(s => s.on && P[s.k]).map(s => (s.k === "banner" || s.k === "cats" ? `<h3>${esc(s.t)}</h3>` : `<h3>${esc(s.t)}</h3>`) + P[s.k]).join("") + `<h3>Discover — unlimited ∞</h3><div id="feed"></div><div id="more" class="empty">Aur gaane load ho rahe hain…</div>`;
    new IntersectionObserver(es => es[0].isIntersecting && more(), { root: $("view"), rootMargin: "500px" }).observe($("more"));
  },
  async search() {
    $("view").innerHTML = `<h3 style="margin-top:4px">Search</h3><div class="sr"><input id="qi" placeholder="Song, artist, Hindi, Punjabi…" value="${esc(S.sq || "")}"></div><div id="sres"></div>`;
    const go = async () => { const q = $("qi").value.trim(); S.sq = q; if (!q) { $("sres").innerHTML = `<div class="chips" style="flex-wrap:wrap">${["Hindi", "Punjabi", "Haryanvi", "English", "Pop", "Hip-Hop", "Romantic", "Party"].map(c => `<button data-q="${c}">${c}</button>`).join("")}</div>`; return }
      $("sres").innerHTML = '<div class="empty">Searching…</div>'; try { const r = await api("search?q=" + encodeURIComponent(q)), all = [...r.local, ...r.res], l = reg("s", all);
        S.off = 0; $("sres").innerHTML = all.map((t, i) => row(t, l, i)).join("") + (all.length ? '<button class="btn" data-more style="margin:14px auto;display:block">Aur dikhao ⬇</button>' : '<div class="empty">Kuch nahi mila</div>') } catch { $("sres").innerHTML = '<div class="empty">Error</div>' } };
    let tm; $("qi").oninput = () => { clearTimeout(tm); tm = setTimeout(go, 400) }; go();
  },
  async lib() {
    if (!S.me) { $("view").innerHTML = '<div class="empty" style="padding-top:80px">Library ke liye login karo<br><br><button class="btn" data-auth>Login</button></div>'; return }
    const H = await api("home"); S.home = H; const l = reg("lk", H.liked), h = reg("lh", H.hist);
    $("view").innerHTML = `<h3 style="margin-top:4px">Liked Songs</h3>${H.liked.map((t, i) => row(t, l, i)).join("") || '<div class="empty">Abhi koi liked gaana nahi</div>'}<h3>Listening History</h3>${H.hist.map((t, i) => row(t, h, i)).join("") || '<div class="empty">Abhi history khali hai</div>'}`;
  },
  menu() {
    $("view").innerHTML = `<h3 style="margin-top:4px">Menu</h3>${S.me ? `<div class="rw"><div class="av">${esc(S.me.name[0].toUpperCase())}</div><div class="tx"><b>${esc(S.me.name)}</b><small>${esc(S.me.email)}</small></div></div>` : ""}
    <a class="mi" href="/admin" style="color:#fff;text-decoration:none">🛡 Admin Panel</a>${S.me ? '<button class="mi" data-out>🚪 Logout</button>' : '<button class="mi" data-auth>👤 Login / Sign up</button>'}<div class="empty">YOUR MUSIC. YOUR WORLD.</div>`;
  }
};
async function show(v) { S.view = v; document.querySelectorAll("#nav button").forEach(b => b.classList.toggle("on", b.dataset.v === v));
  $("view").innerHTML = '<div class="empty" style="padding-top:80px">Loading…</div>'; try { await V[v]() } catch { $("view").innerHTML = '<div class="empty">Kuch gadbad hui. Dobara try karo.</div>' } $("view").scrollTop = 0 }

// ---------- player
let yp = null, errs0 = 0;
const isYT = () => S.q[S.qi]?.src === "youtube";
const cur = () => isYT() && yp && yp.getCurrentTime ? yp.getCurrentTime() : au.currentTime;
const dur = () => isYT() && yp && yp.getDuration ? yp.getDuration() : au.duration;
const seekTo = s => isYT() ? yp && yp.seekTo && yp.seekTo(s, true) : au.currentTime = s;
const paused = () => isYT() ? !(yp && yp.getPlayerState && yp.getPlayerState() === 1) : au.paused;
function ytStop() { if (yp && yp.pauseVideo) yp.pauseVideo(); $("ytbox").hidden = true; $("np").classList.remove("yt") }
function ytLoad(vid) {   // official YouTube IFrame player (visible, as YouTube policy requires)
  au.pause(); $("ytbox").hidden = false; $("np").classList.add("yt"); $("np").hidden = false;
  const go = () => { if (yp && yp.loadVideoById) yp.loadVideoById(vid); else yp = new YT.Player("ytp", { videoId: vid, playerVars: { autoplay: 1, playsinline: 1, rel: 0 },
    events: { onReady: e => { e.target.setVolume($("vo").value * 100); e.target.playVideo() }, onStateChange: e => { if (e.data === 0) next(true); ui() }, onError: () => { toast("Ye video embed nahi ho sakta, agla chala rahe hain"); if (++errs0 < 3) setTimeout(() => next(), 800) } } }) };
  if (window.YT && YT.Player) go(); else { window.onYouTubeIframeAPIReady = go; if (!$("yta")) { const s = document.createElement("script"); s.id = "yta"; s.src = "https://www.youtube.com/iframe_api"; document.head.append(s) } }
}
function setQ(l, i) { S.q = [...S.lists[l]]; S.qi = i; load() }
function load() {
  const t = S.q[S.qi]; if (!t) return;
  if (t.src === "youtube") ytLoad(t.url); else { ytStop(); au.src = t.url; au.play().catch(() => toast("Play nahi ho paya")) } api("play/" + t.id, "POST").catch(() => {});
  $("mini").hidden = false; ui(); S.alt = null;
  if (t.src === "youtube") api("alt?title=" + encodeURIComponent(t.title) + "&artist=" + encodeURIComponent(t.artist || "")).then(r => { if (S.q[S.qi]?.id === t.id) S.alt = r.item }).catch(() => {});
  S.lrc = (t.lyrics || "").split("\n").map(l => { const m = l.match(/^\[(\d+):(\d+(?:\.\d+)?)\](.*)/); return m && { t: +m[1] * 60 + +m[2], x: m[3] } }).filter(Boolean);
  $("ly").innerHTML = S.lrc.length ? S.lrc.map((l, n) => `<div id="l${n}">${esc(l.x)}</div>`).join("") : esc(t.lyrics || "Lyrics available nahi hain");
  if ("mediaSession" in navigator) { navigator.mediaSession.metadata = new MediaMetadata({ title: t.title, artist: t.artist, artwork: t.cover ? [{ src: t.cover, sizes: "300x300" }] : [] });
    for (const [a, f] of [["play", () => paused() && toggle()], ["pause", () => !paused() && toggle()], ["nexttrack", () => next()], ["previoustrack", prev], ["seekbackward", () => seekTo(Math.max(0, cur() - 10))], ["seekforward", () => seekTo(cur() + 10)]]) try { navigator.mediaSession.setActionHandler(a, f) } catch { } }
}
function ui() {
  const t = S.q[S.qi]; if (!t) return;
  for (const [a, b, c] of [["mi", "ni"]]) { $(a).src = $(b).src = t.cover || "" }
  $("mt").textContent = $("nt").textContent = t.title; $("ma").textContent = $("na").textContent = t.artist;
  const l = S.liked.has(t.id); $("nl").textContent = l ? "♥" : "♡"; $("nl").classList.toggle("on", l);
  const pl = !paused(); $("pp").textContent = $("mp").textContent = pl ? "⏸" : "▶"; $("np").classList.toggle("playing", pl); if ("mediaSession" in navigator) navigator.mediaSession.playbackState = pl ? "playing" : "paused";
  $("sh").classList.toggle("on", S.shuf); $("rp").classList.toggle("on", S.rep > 0); $("rp").textContent = S.rep === 2 ? "🔂" : "🔁";
}
async function next(auto) {
  if (!S.q.length) return;
  if (S.rep === 2 && auto) { seekTo(0); return isYT() ? yp.playVideo() : au.play() }
  if (S.shuf && S.q.length > 1) { let n; do n = Math.floor(Math.random() * S.q.length); while (n === S.qi); S.qi = n; return load() }
  if (S.qi + 1 < S.q.length) { S.qi++; return load() }
  if (S.rep === 1) { S.qi = 0; return load() }
  if (S.busy) return; S.busy = true;                       // queue khatam: public data se auto-recommend
  try { const r = await api("related/" + S.q[S.qi].id); if (r.items.length) { S.q.push(...r.items); S.qi++; load() } else ui() } catch { ui() } S.busy = false;
}
function prev() { if (cur() > 3 || S.qi <= 0) { seekTo(0); return } S.qi--; load() }
const toggle = () => isYT() ? yp && (paused() ? yp.playVideo() : yp.pauseVideo()) : (au.paused ? au.play() : au.pause());
async function like() {
  const t = S.q[S.qi]; if (!t) return; if (!S.me) return auth();
  try { const r = await api("like/" + t.id, "POST"); r.liked ? S.liked.add(t.id) : S.liked.delete(t.id); S.home = null; ui(); toast(r.liked ? "Liked ♥" : "Removed") } catch { }
}
au.onplay = au.onpause = () => { ui(); if (S.view === "home" || S.view === "search" || S.view === "lib") document.querySelectorAll(".rw").forEach(r => { const on = S.lists[r.dataset.l]?.[r.dataset.i]?.id === S.q[S.qi]?.id; r.classList.toggle("cur", on); r.querySelector(".pb").textContent = on && !au.paused ? "⏸" : "▶" }) };
au.onended = () => next(true);
let errs = 0; au.onplaying = () => errs = 0;
au.onerror = () => { const t = S.q[S.qi]; if (t?.src === "audius" && (t._r = (t._r || 0) + 1) <= 2) { au.src = t.url; au.play().catch(() => { }); return } toast("Play error (" + (t?.src || "?") + "): " + (au.error?.message || "source nahi chala")); if (++errs < 3) setTimeout(() => next(), 1200) };
au.onloadedmetadata = () => { $("sk").max = au.duration; $("td").textContent = fmt(au.duration) };
const tick = () => { if (isYT()) { $("sk").max = dur() || 0; $("td").textContent = fmt(dur()) } $("sk").value = cur(); fill($("sk")); $("tc").textContent = fmt(cur());
  let n = -1; S.lrc.forEach((l, k) => { if (cur() >= l.t) n = k }); const o = document.querySelector("#ly .on"), e = $("l" + n); if (e !== o) { o && o.classList.remove("on"); if (e) { e.classList.add("on"); e.scrollIntoView({ block: "center", behavior: "smooth" }) } } };
au.ontimeupdate = tick; setInterval(() => isYT() && tick(), 500);
$("sk").oninput = e => { seekTo(+e.target.value); fill(e.target) };
$("vo").oninput = e => { au.volume = e.target.value; yp && yp.setVolume && yp.setVolume(e.target.value * 100); fill(e.target) }; $("vo").max = 1;
$("pp").onclick = $("mp").onclick = e => { e.stopPropagation(); toggle() };
$("nx").onclick = $("mn").onclick = e => { e.stopPropagation(); next() }; $("pv").onclick = prev;
$("b10").onclick = () => seekTo(Math.max(0, cur() - 10)); $("f10").onclick = () => seekTo(Math.min(dur() || 1e9, cur() + 10));
$("sh").onclick = () => { S.shuf = !S.shuf; ui() }; $("rp").onclick = () => { S.rep = (S.rep + 1) % 3; ui() }; $("nl").onclick = like;
$("mini").onclick = () => { $("np").hidden = false; fill($("vo")) }; $("npc").onclick = () => $("np").hidden = true;
$("lyb").onclick = () => { $("ly").hidden = !$("ly").hidden; $("np").classList.toggle("ly", !$("ly").hidden); $("lyb").classList.toggle("on", !$("ly").hidden) };
document.addEventListener("keydown", e => { if (/INPUT|TEXTAREA/.test(e.target.tagName)) return; if (e.code === "Space") { e.preventDefault(); toggle() } else if (e.code === "ArrowRight") next(); else if (e.code === "ArrowLeft") prev() });

// ---------- background play
// YouTube ka embed player browser me screen band / home screen par pause ho jata hai (YouTube policy: background play sirf Premium).
// Isliye: YouTube gaana chal raha ho aur app background me jaye to usi gaane ka non-YouTube full-audio version (agar mile) <audio> par same jagah se chala dete hain.
let wasPlaying = false;
document.addEventListener("visibilitychange", () => {
  const t = S.q[S.qi]; if (!t || !isYT()) return;
  if (document.hidden) {
    wasPlaying = !paused(); if (!wasPlaying || !S.alt) return;
    const pos = cur(); S.q[S.qi] = S.alt; load();
    au.addEventListener("loadedmetadata", () => { try { au.currentTime = Math.min(pos, (au.duration || pos + 1) - 1) } catch { } }, { once: true });
  } else if (wasPlaying && paused() && yp && yp.playVideo) yp.playVideo();
});

// ---------- auth + events
function auth(mode = "login") {
  $("sbox").innerHTML = `<h2>${mode === "login" ? "Log in" : "Sign up"}</h2><input id="ae" type="email" placeholder="Email"><input id="ap" type="password" placeholder="Password (6+)"><button class="pri" id="ago">${mode === "login" ? "Log in" : "Create account"}</button>
  <p style="text-align:center;font-size:13px;color:#b9a9e6" data-sw="${mode === "login" ? "signup" : "login"}">${mode === "login" ? "Naya account banao" : "Account hai? Log in"}</p>`; $("sheet").hidden = false;
  $("ago").onclick = async () => { try { await api("auth", "POST", { mode, email: $("ae").value, password: $("ap").value }); $("sheet").hidden = true; S.home = null; toast("Welcome!"); await show(S.view) } catch (e) { toast(e.message) } };
}
document.addEventListener("click", async e => {
  const t = e.target.closest("[data-l],[data-yt],[data-ytx],[data-play],[data-cat],[data-v],[data-q],[data-auth],[data-out],[data-sw],[data-more],[data-sp]"); if (e.target.id === "sheet") $("sheet").hidden = true; if (!t) return;
  const d = t.dataset;
  if (d.more !== undefined) { S.off = (S.off || 0) + 20; t.textContent = "Loading…"; try { const r = await api("audius?q=" + encodeURIComponent(S.sq || "") + "&offset=" + S.off), l = S.lists.s, have = new Set(l.map(x => x.id)), it = r.items.filter(x => !have.has(x.id)), st = l.length; l.push(...it);
    t.insertAdjacentHTML("beforebegin", it.map((x, i) => row(x, "s", st + i)).join("")); if (!it.length) { t.remove(); toast("Aur gaane nahi mile") } else t.textContent = "Aur dikhao ⬇" } catch { t.textContent = "Aur dikhao ⬇" } return }
  if (d.yt) { const [k, id] = d.yt.split(":"); if (k === "playlist" && S.home?.ytkey) { try { const r = await api("yt/playlist/" + id); if (r.items.length) { S.lists.ytpl = r.items; return setQ("ytpl", 0) } } catch { } } au.pause(); $("ytf").src = k === "playlist" ? `https://www.youtube.com/embed/videoseries?list=${id}&autoplay=1&rel=0&playsinline=1` : `https://www.youtube.com/embed/${id}?autoplay=1&rel=0&playsinline=1`; $("yt").hidden = false; return }
  if (d.sp) { const [k, id] = d.sp.split(":"); au.pause(); if (yp && yp.pauseVideo) yp.pauseVideo(); $("ytf").src = `https://open.spotify.com/embed/${k}/${id}?utm_source=generator&theme=0`; $("yt").querySelector("small").textContent = "Spotify: gaana chalane ke liye andar ▶ dabao. Poore gaane ke liye isi browser me Spotify login rakho."; $("yt").hidden = false; return }
  if (d.ytx !== undefined) { $("ytf").src = ""; $("yt").hidden = true; return }
  if (d.l) setQ(d.l, +d.i); else if (d.play) { if (S.lists[d.play]?.length) setQ(d.play, 0) } else if (d.cat) { S.cat = d.cat; V.home() }
  else if (d.v) show(d.v); else if (d.q) { S.sq = d.q; show("search") } else if (d.auth !== undefined) auth(); else if (d.sw) auth(d.sw);
  else if (d.out !== undefined) { await api("logout", "POST"); S.me = null; S.home = null; S.q = []; S.qi = -1; au.pause(); $("mini").hidden = true; show("home") }
});
show("home");
