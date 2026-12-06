import os, time, sqlite3, random, hmac, requests
from flask import Flask, request, session, redirect, render_template, g, flash, url_for
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import base64, hashlib, json, re
from datetime import datetime, timedelta
try:
    from dotenv import load_dotenv; load_dotenv()
except Exception: pass
try: BASE = os.path.dirname(os.path.abspath(__file__))
except NameError: BASE = os.getcwd()
app = Flask(__name__, template_folder=os.path.join(BASE, "templates"), static_folder=os.path.join(BASE, "static"))
app.secret_key = os.getenv("SECRET_KEY", "dev-only-change-me")
app.config.update(SESSION_COOKIE_SAMESITE="Lax", MAX_CONTENT_LENGTH=600 * 1024 * 1024)
ADMIN_HASH = generate_password_hash(os.getenv("ADMIN_PASSWORD", "wsk@1010"))
class Cipher:  # stdlib-only (HMAC-SHA256 counter mode) so no 'cryptography' package is needed
    def __init__(self, key): self.k = key.encode()
    def _ks(self, n, ln): return b"".join(hmac.new(self.k, n + i.to_bytes(4, "big"), hashlib.sha256).digest() for i in range(ln // 32 + 1))[:ln]
    def encrypt(self, b):
        n = os.urandom(16); return base64.urlsafe_b64encode(n + bytes(x ^ y for x, y in zip(b, self._ks(n, len(b)))))
    def decrypt(self, t):
        r = base64.urlsafe_b64decode(t); n, c = r[:16], r[16:]; return bytes(x ^ y for x, y in zip(c, self._ks(n, len(c))))
F = Cipher(os.getenv("FERNET_KEY") or app.secret_key)
DB = os.path.join(BASE, "wsk.db")
LANGS = {"Hindi": "bollywood hits", "Punjabi": "punjabi songs", "Haryanvi": "haryanvi songs", "Mewati": "mewati songs", "English": "english pop hits"}
now = lambda: int(time.time())

def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB); g.db.row_factory = sqlite3.Row
    return g.db
@app.teardown_appcontext
def close(_):
    d = g.pop("db", None); d and d.close()
def init():
    c = sqlite3.connect(DB); c.executescript("""
    CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, email TEXT UNIQUE, name TEXT, pw TEXT, blocked INT DEFAULT 0, created INT);
    CREATE TABLE IF NOT EXISTS tracks(id TEXT PRIMARY KEY, title, artist, cover, url, genre, language, lyrics, src, plays INT DEFAULT 0, created INT);
    CREATE TABLE IF NOT EXISTS likes(uid INT, tid TEXT, PRIMARY KEY(uid,tid));
    CREATE TABLE IF NOT EXISTS history(uid INT, tid TEXT, ts INT);
    CREATE TABLE IF NOT EXISTS apis(id INTEGER PRIMARY KEY, name, provider, type, url, key_enc, enabled INT DEFAULT 1, lim INT DEFAULT 1000, used INT DEFAULT 0);
    CREATE TABLE IF NOT EXISTS api_logs(api_id INT, status, ms INT, err, ts INT);
    CREATE TABLE IF NOT EXISTS yt(id INTEGER PRIMARY KEY, kind, ytid, title, cover, created INT);
    CREATE TABLE IF NOT EXISTS admin_logs(action, detail, ts INT);
    CREATE TABLE IF NOT EXISTS qcache(k TEXT PRIMARY KEY, ts INT, data TEXT);
    CREATE TABLE IF NOT EXISTS sp(id INTEGER PRIMARY KEY, kind, spid, title, cover, created INT);""")
    for col in ("kind TEXT", "prio INT DEFAULT 50", "cats TEXT", "cfg TEXT", "day TEXT", "cool INT DEFAULT 0"):
        try: c.execute("ALTER TABLE apis ADD COLUMN " + col)
        except Exception: pass
    c.execute("CREATE TABLE IF NOT EXISTS settings(k PRIMARY KEY, v)")
    c.execute("UPDATE tracks SET url='/api/au/'||substr(id,3) WHERE src='audius' AND url LIKE 'http%'")   # purane Audius links host badalne par mar jate the
    c.commit(); c.close()
init()

# ---- public music data: iTunes Search API (free, no key, 30s licensed previews)
CACHE = {}
def itunes(term, limit=20, lang=""):
    k = (term, limit)
    if k in CACHE and now() - CACHE[k][0] < 3600: return CACHE[k][1]
    try:
        r = requests.get("https://itunes.apple.com/search", timeout=8,
                         params={"term": term, "media": "music", "entity": "song", "limit": limit}).json()
    except Exception: return CACHE.get(k, (0, []))[1]
    out = []
    for x in r.get("results", []):
        if not x.get("previewUrl"): continue
        t = dict(id="it%s" % x["trackId"], title=x["trackName"], artist=x["artistName"], url=x["previewUrl"],
                 cover=x.get("artworkUrl100", "").replace("100x100", "300x300"), genre=x.get("primaryGenreName", ""),
                 language=lang, lyrics="", src="itunes", plays=0, created=now())
        db().execute("INSERT OR IGNORE INTO tracks VALUES(:id,:title,:artist,:cover,:url,:genre,:language,:lyrics,:src,:plays,:created)", t)
        out.append(t)
    db().commit(); CACHE[k] = (now(), out); return out


HOST = [0, ""]
SECS = [("banner", "New Collections"), ("cats", "Categories"), ("quick", "Quick Picks"), ("popular", "Popular Songs"), ("recent", "Recently Played"), ("new", "New Releases"), ("sp", "Spotify Playlists"), ("fav", "Favorite Playlist")]
TKEYS = ["app_name", "tagline", "primary", "secondary", "bg1", "bg2", "bg3", "banner_img", "banner_text", "banner_btn", "layout", "font", "cats"]
def setting(k, d=""):
    r = db().execute("SELECT v FROM settings WHERE k=?", (k,)).fetchone(); return r[0] if r and r[0] not in (None, "") else d
def langs():
    out = {}
    for ln in setting("cats", "\n".join(f"{k}={v}" for k, v in LANGS.items())).splitlines():
        k, _, v = ln.partition("=")
        if k.strip(): out[k.strip()] = (v or k).strip()
    if not any("mewati" in k.lower() for k in out): out["Mewati"] = "mewati songs"   # purani saved list me bhi Mewati aaye
    return out or LANGS
def theme():
    t = {k: setting(k) for k in TKEYS}
    try: sec = json.loads(setting("sec", "[]"))
    except Exception: sec = []
    sec = [x for x in sec if x.get("k") in dict(SECS)]   # purani saved yt section hata do
    have = {x["k"] for x in sec}; sec += [{"k": k, "t": n, "on": True} for k, n in SECS if k not in have]
    t["sec"] = sec; t["cat_names"] = list(langs()); return t
def detect(url, key):   # API kiski hai: domain + key ke format se pehchano
    u = (url or "").lower()
    for k, d in (("youtube", "googleapis.com/youtube"), ("youtube", "youtube.com"), ("jamendo", "jamendo.com"), ("audius", "audius.co")):
        if d in u: return k
    return "youtube" if (key or "").startswith("AIza") and not u else "custom"
def src_rows(kind): return db().execute("SELECT * FROM apis WHERE kind=? AND enabled=1 ORDER BY prio", (kind,)).fetchall()

# ---- API key pool: ek provider ki kai keys -> priority order me chalti hain.
# Key ki daily limit poori ho (ya Google "quotaExceeded" de) to app apne aap agli key par switch ho jati hai.
class Quota(Exception):            # limit khatam / rate limit: is key ko `wait` seconds ke liye aaram do
    def __init__(self, wait=3600, why="quota"): super().__init__(why); self.wait, self.why = wait, why
class BadKey(Quota): pass          # key galat / API band: thodi der skip karo
ENV_COOL, ENVKEY = {}, {"youtube": "YOUTUBE_API_KEY", "jamendo": "JAMENDO_CLIENT_ID"}
def _pt():
    try:
        from zoneinfo import ZoneInfo; return datetime.now(ZoneInfo("America/Los_Angeles"))
    except Exception: return datetime.utcnow() - timedelta(hours=8)
def dkey(kind): return _pt().strftime("%Y%m%d") if kind == "youtube" else time.strftime("%Y%m%d")   # YouTube quota Pacific midnight par reset hota hai
def reset_in():
    n = _pt(); return max(300, int(((n + timedelta(days=1)).replace(hour=0, minute=5, second=0, microsecond=0) - n).total_seconds()))
def pool(kind, only=None):
    t, day, out = now(), dkey(kind), []
    rows = [only] if only is not None else src_rows(kind)
    for r in rows:
        if (r["cool"] or 0) > t or (r["lim"] and r["day"] == day and r["used"] >= r["lim"]): continue
        try: key = F.decrypt(r["key_enc"].encode()).decode() if r["key_enc"] else ""
        except Exception: continue
        if key or kind in ("audius", "custom"): out.append((r, key))
    if only is None:
        env = os.getenv(ENVKEY.get(kind, "NO_ENV"), "")
        if env and ENV_COOL.get(kind, 0) <= t and all(k != env for _, k in out): out.append((None, env))
        if kind == "audius" and not rows: out.append((None, ""))
    return out
def active(kind): return bool(pool(kind))
def bump(kind, r, err="", cool=0):
    if r is None:
        if cool: ENV_COOL[kind] = now() + cool
        return
    day = dkey(kind); used = (r["used"] if r["day"] == day else 0) + (0 if err else 1)
    db().execute("UPDATE apis SET used=?, day=?, cool=? WHERE id=?", (used, day, now() + cool if cool else 0, r["id"]))
    if err: db().execute("INSERT INTO api_logs VALUES(?,?,?,?,?)", (r["id"], None, 0, err, now()))
    db().commit()
def use(kind, fn, only=None):      # fn(key): har available key try karo; limit/bad key par agli key
    last = None
    for r, key in pool(kind, only):
        try: out = fn(key); bump(kind, r); return out
        except Quota as e: bump(kind, r, e.why, e.wait); last = e
        except Exception as e: bump(kind, r, type(e).__name__); raise
    if last: raise last
def clear_cache(): CACHE.clear(); db().execute("DELETE FROM qcache"); db().commit()
def cached(kind, k, ttl, fn, only=None):   # memory + DB cache: restart ke baad bhi quota bachta hai
    if k in CACHE and now() - CACHE[k][0] < ttl: return CACHE[k][1]
    ks = repr(k); row = db().execute("SELECT ts,data FROM qcache WHERE k=?", (ks,)).fetchone(); old = None
    if row:
        try: old = json.loads(row[1])
        except Exception: row = None
        if row and now() - row[0] < ttl: CACHE[k] = (row[0], old); return old
    try: out = use(kind, fn, only)
    except Exception: return old if old is not None else CACHE.get(k, (0, []))[1]
    if out is None: return old if old is not None else CACHE.get(k, (0, []))[1]
    db().execute("INSERT OR REPLACE INTO qcache VALUES(?,?,?)", (ks, now(), json.dumps(out))); db().commit(); CACHE[k] = (now(), out); return out
def _rec(id, title, artist, cover, url, genre, lang, src):
    t = dict(id=id, title=title, artist=artist, cover=cover, url=url, genre=genre, language=lang, lyrics="", src=src, plays=0, created=now())
    db().execute("INSERT OR IGNORE INTO tracks VALUES(:id,:title,:artist,:cover,:url,:genre,:language,:lyrics,:src,:plays,:created)", t); return t
AU_H = [0, []]
LANG_TERMS = {"Hindi": ["hindi", "bollywood", "desi"], "Punjabi": ["punjabi", "bhangra", "desi"], "Haryanvi": ["haryanvi", "haryana", "desi"], "Mewati": ["mewati", "mewat", "meo"], "English": ["pop"]}
def au_hosts():
    if not AU_H[1] or now() - AU_H[0] > 3600:
        hs = requests.get("https://api.audius.co", timeout=6).json()["data"]; random.shuffle(hs); AU_H[:] = [now(), hs]
    return AU_H[1]
def au_get(path, **p):   # Audius ke kai hosts me se jo chale usse data lo (ek host down ho to agla)
    last = None
    for _ in range(2):
        for h in au_hosts()[:4]:
            try:
                r = requests.get(h + path, params={"app_name": "WSKMUSIC", **p}, timeout=8); r.raise_for_status(); return h, (r.json().get("data") or [])
            except Exception as e: last = e
        AU_H[0] = 0
    raise last
@app.get("/api/au/<tid>")
def au_stream(tid):   # stable link: host badle to bhi purane liked/history gaane chalte rahenge
    if not re.fullmatch(r"[A-Za-z0-9]+", tid): return "", 404
    try: return redirect(f"{random.choice(au_hosts()[:4])}/v1/tracks/{tid}/stream?app_name=WSKMUSIC")
    except Exception: AU_H[0] = 0; return "", 502
def audius(term, limit=20, lang="", only=None, offset=0):
    def f(key):
        out, seen = [], set()
        def add(d):
            for x in d:
                if x["id"] in seen or x.get("is_streamable") is False or not x.get("title"): continue
                seen.add(x["id"]); out.append(_rec("au" + x["id"], x["title"], x["user"]["name"], (x.get("artwork") or {}).get("480x480", ""), "/api/au/" + x["id"], x.get("genre") or "", lang, "audius"))
        qs = [term] + [x for x in LANG_TERMS.get(lang, []) if x not in term.lower()]
        for q in qs:                                   # 1) tracks search (har term)
            if len(out) >= limit: break
            add(au_get("/v1/tracks/search", query=q, limit=min(50, limit), offset=offset)[1])
        if len(out) < limit and not offset:            # 2) kam mile to playlists ke andar ke gaane bhi
            for q in qs[:2]:
                try:
                    for p in au_get("/v1/playlists/search", query=q, limit=3)[1][:2]: add(au_get(f"/v1/playlists/{p['id']}/tracks")[1])
                except Exception: pass
        if not out and not lang and not offset: add(au_get("/v1/tracks/trending", limit=min(50, limit))[1])   # generic/home
        return out[:max(limit, 1)]
    return cached("audius", ("au", term, limit, lang, offset), 3600, f, only)
@app.get("/api/audius")
def api_audius():   # search me "aur dikhao" (pagination)
    q = request.args.get("q", "").strip(); off = max(0, int(request.args.get("offset", 0) or 0))
    if not q: return {"items": []}
    return {"items": lst(audius(langs().get(q.title(), q), 20, q.title() if q.title() in langs() else "", offset=off))}
JA_SKIP = {"songs", "song", "hits", "hit", "new", "latest", "top", "best", "music", "dj"}
def jamendo(term, limit=20, lang="", only=None, offset=0):
    def f(key):
        def get(**p):   # Jamendo galti HTTP 200 ke andar "headers.status=failed" me deta hai
            r = requests.get("https://api.jamendo.com/v3.0/tracks/", timeout=8, params={"client_id": key, "format": "json", "limit": min(limit, 50), "offset": offset, "audioformat": "mp32", **p}).json()
            h = r.get("headers") or {}
            if h.get("status") == "failed": raise BadKey(3600, "jamendo: " + str(h.get("error_message") or h.get("code")))
            return [_rec("ja" + x["id"], x["name"], x["artist_name"], x.get("image", ""), x["audio"], "", lang, "jamendo") for x in r.get("results", []) if x.get("audio")]
        words = [w for w in re.findall(r"[a-z]+", term.lower()) if w not in JA_SKIP]
        out = get(search=term, order="popularity_total")          # 1) naam/artist search
        if not out and words: out = get(tags=words[0], order="popularity_month")   # 2) tag se (hindi, punjabi, pop...)
        if not out and not lang and not words: out = get(order="popularity_week")  # 3) generic ("top hits") -> trending
        return out
    return cached("jamendo", ("ja", term, limit, lang, offset), 3600, f, only)
def _ytget(key, path, **p):
    r = requests.get("https://www.googleapis.com/youtube/v3/" + path, params={**p, "key": key}, timeout=8)
    if r.ok: return r.json()
    try: e = r.json()["error"]; why = {x.get("reason", "") for x in e.get("errors", [])}; msg = e.get("message", "")
    except Exception: why, msg = set(), ""
    if why & {"quotaExceeded", "dailyLimitExceeded"}: raise Quota(reset_in(), "quotaExceeded")      # daily limit khatam -> agli key
    if r.status_code == 429 or why & {"rateLimitExceeded", "userRateLimitExceeded"}: raise Quota(90, "rateLimit")
    if why & {"keyInvalid", "accessNotConfigured", "ipRefererBlocked", "keyExpired"} or "API key" in msg: raise BadKey(3600, "badKey")
    r.raise_for_status()
YT_EXTRA = {"Haryanvi": ["latest haryanvi song", "haryanvi dj song"], "Punjabi": ["latest punjabi song", "punjabi hit song"], "Mewati": ["latest mewati song", "mewati dj song"], "Hindi": ["latest bollywood songs"]}
def ytsearch(term, limit=15, lang="", only=None):
    def f(key):
        out, seen, regional = [], set(), lang in YT_EXTRA   # regional gaane aksar "Music" category me nahi hote, isliye filter hata dete hain
        for q in [term] + YT_EXTRA.get(lang, []):
            if len(out) >= limit: break
            p = dict(part="snippet", q=q if not regional or "song" in q else q + " song", type="video", videoEmbeddable="true", maxResults=min(max(limit, 10), 25), regionCode="IN")
            if not regional: p["videoCategoryId"] = "10"
            for x in _ytget(key, "search", **p).get("items", []):
                v = x["id"]["videoId"]
                if v in seen: continue
                seen.add(v); out.append(_rec("yt" + v, x["snippet"]["title"], x["snippet"]["channelTitle"], x["snippet"]["thumbnails"]["high"]["url"], v, "", lang, "youtube"))
        return out
    return cached("youtube", ("yt", term, limit, lang), 86400, f, only)
def dig(o, p):
    if not p: return None
    for s in p.split("."):
        if s: o = o[int(s)] if isinstance(o, list) else (o or {}).get(s)
    return o
def custom(r, term, limit=20, lang=""):   # admin ki apni mapping wali API
    c = json.loads(r["cfg"] or "{}")
    def f(key):
        h = {"Authorization": "Bearer " + key} if key else {}
        j = requests.get(c["search_url"].replace("{q}", requests.utils.quote(term)).replace("{limit}", str(limit)), headers=h, timeout=8).json()
        return [_rec("cu" + hashlib.md5(str(dig(x, c["audio"])).encode()).hexdigest()[:14], dig(x, c["title"]), dig(x, c.get("artist")) or "", dig(x, c.get("cover")) or "", dig(x, c["audio"]), "", lang, "custom") for x in ((dig(j, c["items"]) if c.get("items") else j) or [])[:limit] if dig(x, c["audio"]) and dig(x, c["title"])]
    return cached("custom", ("cu", r["id"], term, limit), 3600, f, r)
@app.get("/api/yt/playlist/<pid>")
def yt_playlist(pid):
    if not active("youtube"): return {"items": []}
    def f(key):
        out = []
        for x in _ytget(key, "playlistItems", part="snippet", playlistId=pid, maxResults=50).get("items", []):
            sn = x["snippet"]
            if sn["title"] in ("Private video", "Deleted video") or not sn.get("thumbnails"): continue
            out.append(_rec("yt" + sn["resourceId"]["videoId"], sn["title"], sn.get("videoOwnerChannelTitle", ""), (sn["thumbnails"].get("high") or sn["thumbnails"]["default"])["url"], sn["resourceId"]["videoId"], "", "", "youtube"))
        return out
    try: out = use("youtube", f) or []; db().commit(); return {"items": lst(out)}
    except Exception: return {"items": []}
def music(term, limit=20, lang="", skip=()):   # saari enabled APIs -> priority order -> duplicate hata ke
    jobs = []
    for kind, fn in (("youtube", ytsearch), ("audius", audius), ("jamendo", jamendo)):
        if kind in skip: continue
        rs = src_rows(kind); jobs.append((rs[0]["prio"] if rs else 50, fn, rs[0] if rs else None))
    for r in src_rows("custom"): jobs.append((r["prio"], lambda t, l, g, r=r: custom(r, t, l, g), r))
    full, seen = [], set()
    for _, fn, r in sorted(jobs, key=lambda j: j[0]):
        if r and r["cats"] and lang and lang not in [c.strip() for c in r["cats"].split(",")]: continue
        for t in fn(term, limit, lang):
            k = (t["title"].lower(), t["artist"].lower())
            if k not in seen: seen.add(k); full.append(t)
    prev = [] if "itunes" in skip or os.getenv("ONLY_FULL", "1") == "2" or full else itunes(term, limit, lang)
    return (full + prev)[:max(limit, len(full))]

def recommend(uid, n=12):
    if not uid: return music("top hits", n)
    rows = db().execute("""SELECT t.artist,t.genre,COUNT(*) c FROM (SELECT tid FROM likes WHERE uid=? UNION ALL
        SELECT tid FROM history WHERE uid=?) s JOIN tracks t ON t.id=s.tid GROUP BY t.artist ORDER BY c DESC LIMIT 3""", (uid, uid)).fetchall()
    if not rows: return music("top hits", n)
    seen = {r[0] for r in db().execute("SELECT tid FROM likes WHERE uid=? UNION SELECT tid FROM history WHERE uid=?", (uid, uid))}
    out = []
    for r in rows:
        out += [t for t in music(r["artist"], 15) + music(r["genre"] + " hits", 10) if t["id"] not in seen]
    random.shuffle(out); uniq = list({t["id"]: t for t in out}.values()); return uniq[:n]

@app.before_request
def load_user():
    g.user = None
    if session.get("uid"):
        g.user = db().execute("SELECT * FROM users WHERE id=?", (session["uid"],)).fetchone()
        if not g.user or g.user["blocked"]: session.clear(); g.user = None
def tj(t): return {k: t[k] for k in ("id", "title", "artist", "cover", "url", "lyrics", "language", "src")}
def lst(rows): return [tj(r) for r in rows]
def liked_rows(): return db().execute("SELECT t.* FROM likes l JOIN tracks t ON t.id=l.tid WHERE l.uid=? ORDER BY l.rowid DESC", (g.user["id"],)).fetchall() if g.user else []
def hist_rows(n=12): return db().execute("SELECT DISTINCT t.* FROM history h JOIN tracks t ON t.id=h.tid WHERE h.uid=? ORDER BY h.ts DESC LIMIT ?", (g.user["id"], n)).fetchall() if g.user else []
@app.get("/")
def index(): return render_template("index.html")
@app.get("/api/home")
def api_home():
    local = db().execute("SELECT * FROM tracks WHERE src='local' ORDER BY created DESC LIMIT 12").fetchall()
    return {"me": {"name": g.user["name"], "email": g.user["email"]} if g.user else None,
            "rec": lst(recommend(g.user["id"] if g.user else None, 14)), "local": lst(local), "hist": lst(hist_rows()),
            "liked": lst(liked_rows()), "ytkey": active("youtube"), "theme": theme(), "sp": [dict(r) for r in db().execute("SELECT * FROM sp ORDER BY created DESC").fetchall()], "rows": {l: lst(music(q, 20, l)) for l, q in langs().items()}}
@app.get("/api/search")
def api_search():
    q = request.args.get("q", "").strip()
    if not q: return {"local": [], "res": []}
    like = f"%{q}%"
    loc = db().execute("SELECT * FROM tracks WHERE src='local' AND (title LIKE ? OR artist LIKE ? OR genre LIKE ? OR language LIKE ?)", (like,) * 4).fetchall()
    return {"local": lst(loc), "res": lst(music(langs().get(q.title(), q), 25, q.title() if q.title() in langs() else ""))}
MORE = ["love", "romantic", "party", "sad", "dance", "lofi", "hip hop", "chill", "workout", "devotional", "retro", "remix", "acoustic", "rock", "edm", "pop", "indie", "folk", "trending", "new"]
@app.get("/api/feed")
def api_feed():   # unlimited: har page par naya term + naya offset -> Audius/Jamendo se naye gaane
    cat = request.args.get("cat", ""); pg = max(0, int(request.args.get("page", 0) or 0))
    base = LANG_TERMS.get(cat, []) + MORE; term = base[pg % len(base)]; off = (pg // len(base)) * 20
    items, seen = [], set()
    for fn in (audius, jamendo):
        try:
            for t in fn(term, 20, "", offset=off):
                if t["id"] not in seen: seen.add(t["id"]); items.append(t)
        except Exception: pass
    return {"items": lst(items), "next": pg + 1}
@app.get("/api/related/<tid>")
def related(tid):
    c = db().execute("SELECT * FROM tracks WHERE id=?", (tid,)).fetchone()
    pool = (music(c["artist"], 15) + music((c["genre"] or "top") + " hits", 15)) if c else music("top hits", 15)
    random.shuffle(pool); return {"items": lst([t for t in pool if not c or t["id"] != c["id"]][:15])}
@app.get("/api/alt")
def api_alt():   # YouTube gaane ka background-safe (non-YouTube, full audio) version dhundho
    title, artist = request.args.get("title", "").strip(), request.args.get("artist", "").strip()
    tok = lambda x: set(re.findall(r"\w+", x.lower())) - {"the", "a", "song", "official", "video", "lyrical", "lyrics", "audio", "full", "hd"}
    want = tok(title)
    if not want: return {"item": None}
    loc = db().execute("SELECT * FROM tracks WHERE src='local' AND title LIKE ?", (f"%{title[:30]}%",)).fetchall()
    cand = lst(loc) + lst(music(f"{title} {artist}".strip(), 10, "", skip=("youtube", "itunes")))
    sc = lambda t: len(want & tok(t["title"])) / len(want)
    best = max(cand, key=sc, default=None)
    return {"item": best if best and sc(best) >= 0.6 else None}
@app.post("/api/play/<tid>")
def api_play(tid):
    db().execute("UPDATE tracks SET plays=plays+1 WHERE id=?", (tid,))
    if g.user: db().execute("INSERT INTO history VALUES(?,?,?)", (g.user["id"], tid, now()))
    db().commit(); return {"ok": True}
@app.post("/api/like/<tid>")
def api_like(tid):
    if not g.user: return {"error": "login"}, 401
    d = db(); a = (g.user["id"], tid)
    on = not d.execute("SELECT 1 FROM likes WHERE uid=? AND tid=?", a).fetchone()
    d.execute("INSERT INTO likes VALUES(?,?)" if on else "DELETE FROM likes WHERE uid=? AND tid=?", a); d.commit(); return {"liked": on}
@app.post("/api/auth")
def api_auth():
    j = request.get_json(silent=True) or {}; e, p = str(j.get("email", "")).strip().lower(), str(j.get("password", ""))
    if j.get("mode") == "signup":
        if len(p) < 6 or "@" not in e: return {"error": "Valid email aur 6+ character password do"}, 400
        if db().execute("SELECT 1 FROM users WHERE email=?", (e,)).fetchone(): return {"error": "Email already registered"}, 400
        db().execute("INSERT INTO users(email,name,pw,created) VALUES(?,?,?,?)", (e, e.split("@")[0], generate_password_hash(p), now())); db().commit()
        session["uid"] = db().execute("SELECT id FROM users WHERE email=?", (e,)).fetchone()[0]; return {"ok": True}
    u = db().execute("SELECT * FROM users WHERE email=?", (e,)).fetchone()
    if not u or not check_password_hash(u["pw"], p): return {"error": "Galat email ya password"}, 400
    if u["blocked"]: return {"error": "Account blocked hai"}, 403
    session["uid"] = u["id"]; return {"ok": True}
@app.post("/api/logout")
def api_logout(): session.clear(); return {"ok": True}

# ---- admin
def need_admin():
    if not session.get("admin"): return redirect("/admin/login")
def alog(a, d=""): db().execute("INSERT INTO admin_logs VALUES(?,?,?)", (a, d, now())); db().commit()
FAILS = {}
def admin_hash(): return setting("admin_hash") or ADMIN_HASH   # password badalne par DB wala chalega, warna .env wala
@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        time.sleep(0.5); ip = request.remote_addr; fl = [t for t in FAILS.get(ip, []) if now() - t < 600]
        if len(fl) >= 5: flash("Bahut galat try hue. 10 minute baad dobara try karo."); return render_template("admin_login.html")
        if check_password_hash(admin_hash(), request.form["password"]): FAILS.pop(ip, None); session["admin"] = True; alog("login"); return redirect("/admin")
        FAILS[ip] = fl + [now()]; flash("Galat admin password")
    return render_template("admin_login.html")
@app.post("/admin/password")
def admin_password():
    if need_admin(): return need_admin()
    f = request.form; cur, new = f.get("current", ""), f.get("new", "")
    if not check_password_hash(admin_hash(), cur): flash("Purana password galat hai")
    elif len(new) < 8: flash("Naya password kam se kam 8 akshar ka rakho")
    elif new != f.get("confirm", ""): flash("Naya password dono baar same likho")
    else:
        db().execute("INSERT OR REPLACE INTO settings VALUES('admin_hash',?)", (generate_password_hash(new),)); db().commit(); alog("password_change"); flash("Admin password badal gaya ✅ (ab .env wala password nahi chalega)")
    return redirect("/admin")
@app.get("/admin")
def admin():
    if need_admin(): return need_admin()
    d = db(); q = lambda s: d.execute(s).fetchone()[0]
    stats = dict(users=q("SELECT COUNT(*) FROM users"), active_24h=q(f"SELECT COUNT(DISTINCT uid) FROM history WHERE ts>{now()-86400}"),
                 songs=q("SELECT COUNT(*) FROM tracks WHERE src='local'"), artists=q("SELECT COUNT(DISTINCT artist) FROM tracks WHERE src='local'"),
                 plays=q("SELECT COALESCE(SUM(plays),0) FROM tracks"))
    return render_template("admin.html", S=setting, secs=theme()["sec"], sps=d.execute("SELECT * FROM sp ORDER BY created DESC").fetchall(), stats=stats, songs=d.execute("SELECT * FROM tracks WHERE src='local' ORDER BY created DESC").fetchall(),
        default_pw=check_password_hash(admin_hash(), "wsk@1010"), users=d.execute("SELECT * FROM users ORDER BY created DESC LIMIT 200").fetchall(), apis=d.execute("SELECT * FROM apis ORDER BY kind, prio").fetchall(), ts=now(),
        logs=d.execute("SELECT * FROM admin_logs ORDER BY ts DESC LIMIT 30").fetchall(), alogs=d.execute("SELECT * FROM api_logs ORDER BY ts DESC LIMIT 30").fetchall())
def save(f, kinds):
    if not f or not f.filename: return ""
    if not f.mimetype.startswith(kinds): raise ValueError("Galat file type")
    n = f"{now()}_{secure_filename(f.filename)}"; f.save(os.path.join(app.static_folder, "up", n)); return "/static/up/" + n
@app.post("/admin/song")
def add_song():
    if need_admin(): return need_admin()
    f = request.form
    try: audio = save(request.files.get("audio"), "audio/") or f.get("audio_url", ""); cover = save(request.files.get("cover"), "image/") or f.get("cover_url", "")
    except ValueError as e: flash(str(e)); return redirect("/admin")
    if not f.get("title") or not audio: flash("Title aur audio zaroori hai"); return redirect("/admin")
    db().execute("INSERT INTO tracks VALUES(?,?,?,?,?,?,?,?,?,0,?)", (f"lo{now()}{random.randint(10,99)}", f["title"], f.get("artist", ""), cover, audio, f.get("genre", ""), f.get("language", ""), f.get("lyrics", ""), "local", now()))
    db().commit(); alog("add_song", f["title"]); return redirect("/admin")
@app.post("/admin/bulk")
def bulk():
    if need_admin(): return need_admin()
    n = 0
    for f in request.files.getlist("files"):
        if not f.filename or not f.mimetype.startswith("audio/"): continue
        name = os.path.splitext(f.filename)[0].replace("_", " ").strip(); a, _, t = name.partition(" - ")   # "Artist - Title.mp3"
        artist, title = (a.strip(), t.strip()) if t else (request.form.get("artist", ""), name)
        url = save(f, "audio/")
        db().execute("INSERT INTO tracks VALUES(?,?,?,?,?,?,?,?,?,0,?)", (f"lo{now()}{random.randint(1000,9999)}", title, artist, "", url, request.form.get("genre", ""), request.form.get("language", ""), "", "local", now())); n += 1
    db().commit(); alog("bulk_upload", str(n)); flash(f"{n} songs add ho gaye"); return redirect("/admin")
@app.post("/admin/delete/<tid>")
def del_song(tid):
    if need_admin(): return need_admin()
    db().execute("DELETE FROM tracks WHERE id=? AND src='local'", (tid,)); db().commit(); alog("delete_song", tid); return redirect("/admin")
@app.post("/admin/user/<int:uid>")
def user_act(uid):
    if need_admin(): return need_admin()
    db().execute("UPDATE users SET blocked=1-blocked WHERE id=?", (uid,)); db().commit(); alog("toggle_block", str(uid)); return redirect("/admin")
@app.post("/admin/api")
def add_api():
    if need_admin(): return need_admin()
    f = request.form; url, key = f.get("url", "").strip(), f.get("key", "").strip()
    if not url and not key: flash("API ka link ya key daalo"); return redirect("/admin")
    if url and not url.startswith("https://"): flash("Link https:// se shuru hona chahiye"); return redirect("/admin")
    kind = detect(url, key); cfg = {k: f.get(k, "").strip() for k in ("search_url", "items", "title", "artist", "cover", "audio")}
    if kind == "custom" and not (cfg["search_url"].startswith("https://") and cfg["title"] and cfg["audio"]):
        flash("Ye API pehchani nahi gayi. Neeche Custom mapping bharo: search_url ({q} ke saath), title, audio"); return redirect("/admin")
    db().execute("INSERT INTO apis(name,provider,type,url,key_enc,lim,kind,prio,cats,cfg) VALUES(?,?,?,?,?,?,?,?,?,?)", (f.get("name") or kind.title(), kind, "music", url or cfg["search_url"],
        F.encrypt(key.encode()).decode() if key else None, int(f.get("lim") or 0), kind, int(f.get("prio") or 50), f.get("cats", "").strip(), json.dumps(cfg)))
    db().commit(); clear_cache(); alog("add_api", kind); flash(f"Pehchani gayi: {kind.upper()} API add ho gayi"); return redirect("/admin")
@app.post("/admin/api/<int:i>/<act>")
def api_act(i, act):
    if need_admin(): return need_admin()
    d = db(); a = d.execute("SELECT * FROM apis WHERE id=?", (i,)).fetchone()
    if not a: return redirect("/admin")
    if act == "toggle": d.execute("UPDATE apis SET enabled=1-enabled WHERE id=?", (i,))
    elif act == "delete": d.execute("DELETE FROM apis WHERE id=?", (i,))
    elif act == "set": d.execute("UPDATE apis SET prio=?, cats=?, lim=? WHERE id=?", (int(request.form.get("prio") or 50), request.form.get("cats", "").strip(), int(request.form.get("lim") or 0), i))
    elif act == "test":
        clear_cache(); b = {"youtube": ytsearch, "audius": audius, "jamendo": jamendo}.get(a["kind"]); fn = (lambda t, l, g: custom(a, t, l, g)) if a["kind"] == "custom" else (lambda t, l, g: b(t, l, g, only=a))
        n = len(fn("love", 3, "")) if a["enabled"] else -1; a = d.execute("SELECT * FROM apis WHERE id=?", (i,)).fetchone()
        flash(f"{a['name']} disabled hai" if n < 0 else f"{a['name']} ({a['kind']}): {n} songs mile" + (" — ERROR: " + str((d.execute("SELECT err FROM api_logs WHERE api_id=? ORDER BY ts DESC LIMIT 1", (i,)).fetchone() or ["?"])[0]) + " (key sahi karke Reset dabao)" if (a["cool"] or 0) > now() else ""))
    elif act == "reset": d.execute("UPDATE apis SET used=0, cool=0 WHERE id=?", (i,))
    d.commit(); clear_cache(); return redirect("/admin")
@app.post("/admin/theme")
def save_theme():
    if need_admin(): return need_admin()
    f = request.form; d = db()
    for k in TKEYS: d.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", (k, f.get(k, "").strip()))
    sec = sorted([{"k": k, "t": f.get("t_" + k) or n, "on": ("on_" + k) in f, "o": int(f.get("o_" + k) or 99)} for k, n in SECS], key=lambda x: x["o"])
    d.execute("INSERT OR REPLACE INTO settings VALUES('sec',?)", (json.dumps(sec),)); d.commit(); clear_cache(); alog("theme"); flash("Theme save ho gayi"); return redirect("/admin")
@app.post("/admin/theme/reset")
def reset_theme():
    if need_admin(): return need_admin()
    db().execute("DELETE FROM settings WHERE k IN (%s)" % ",".join("?" * (len(TKEYS) + 1)), TKEYS + ["sec"]); db().commit(); flash("Default theme wapas aa gayi"); return redirect("/admin")
@app.get("/admin/logout")
def admin_logout(): session.pop("admin", None); return redirect("/")

import re
SP_RE = re.compile(r"(?:open\.spotify\.com/(?:intl-\w+/)?|spotify:)(playlist|album|track|artist)[/:]([A-Za-z0-9]{22})")
@app.post("/admin/sp")
def add_sp():
    if need_admin(): return need_admin()
    m = SP_RE.search(request.form.get("link", ""))
    if not m: flash("Sahi Spotify link daalo (playlist / album / track / artist)"); return redirect("/admin")
    kind, sid = m.groups(); title, cover = "Spotify " + kind, ""
    try: o = requests.get("https://open.spotify.com/oembed", params={"url": f"https://open.spotify.com/{kind}/{sid}"}, timeout=8).json(); title, cover = o.get("title", title), o.get("thumbnail_url", "")
    except Exception: pass
    db().execute("INSERT INTO sp(kind,spid,title,cover,created) VALUES(?,?,?,?,?)", (kind, sid, request.form.get("title") or title, cover, now())); db().commit(); alog("add_sp", sid); flash("Spotify " + kind + " add ho gayi"); return redirect("/admin")
@app.post("/admin/sp/delete/<int:i>")
def del_sp(i):
    if need_admin(): return need_admin()
    db().execute("DELETE FROM sp WHERE id=?", (i,)); db().commit(); return redirect("/admin")
@app.post("/admin/check")
def check():
    if need_admin(): return need_admin()
    clear_cache(); r = []
    for n, f in (("YouTube", ytsearch), ("Audius", audius), ("Jamendo", jamendo)):
        r.append(f"{n}: {len(f('love', 3)) if active(n.lower()) else 'off/key nahi'}")
    try: u = (audius("love", 1) or [{"url": ""}])[0]["url"]; u = request.host_url.rstrip("/") + u if u.startswith("/") else u; r.append("Audius stream: " + str(requests.get(u, stream=True, timeout=8).status_code))
    except Exception as e: r.append("Audius stream: FAIL " + type(e).__name__)
    flash(" | ".join(r)); return redirect("/admin")
if __name__ == "__main__": app.run("0.0.0.0", int(os.getenv("PORT", 5000)))
