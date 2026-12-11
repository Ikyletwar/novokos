#!/usr/bin/env python3
"""nokos — Receive-SMS.io scraper + UI + realtime API. stdlib only."""
import json, re, sys, time, urllib.request, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE = "https://receive-sms.io"
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/125.0 Safari/537.36")
CACHE = {}
TTL = 3  # short so realtime feels live


def fetch(path, ttl=TTL):
    now = time.time()
    hit = CACHE.get(path)
    if hit and now - hit[0] < ttl:
        return hit[1]
    req = urllib.request.Request(path if path.startswith("http") else BASE + path,
                                 headers={"User-Agent": UA, "Accept": "text/html",
                                          "Cache-Control": "no-cache"})
    html = ""
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            chunks = []
            while True:
                try:
                    b = r.read(65536)
                except Exception:
                    break
                if not b:
                    break
                chunks.append(b)
            html = b"".join(chunks).decode("utf-8", "replace")
    except Exception:
        html = ""
    if html:
        CACHE[path] = (now, html)
    return html


def list_numbers(country="indonesia"):
    html = fetch("/temporary-numbers/%s/" % country)
    seen, out = set(), []
    for num in re.findall(
            r'/temporary-numbers/%s/(\d+)/' % re.escape(country), html):
        if num not in seen:
            seen.add(num)
            out.append("+" + num)
    return out


def _parse_msg(block):
    # drop leading data-time="..."> attribute, then strip tags
    block = re.sub(r'^[^>]*>', '', block, count=1)
    plain = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", block)).strip()
    m = re.match(
        r"([^\s]+)\s+(?:recently|\d+\s*(?:sec|min|hour|day)s?\s+ago)\s+(.+?)"
        r"(?:\s+\d+\s+\d+\s+\d+\s+\d+\s+\d+\s+Next|FAQ How|\s*$)", plain)
    if m and len(m.group(2).strip()) > 3:
        msg = re.sub(r"\s*<div\b.*$", "", m.group(2)).strip()
        return {"sender": m.group(1), "message": msg}
    return None


def list_countries():
    try:
        html = fetch("/", ttl=60)
        names = re.findall(r'/temporary-numbers/([a-z]{3,20})/', html)
        seen, out = set(), []
        for n in names:
            if n in ("all", "index") or n in seen:
                continue
            seen.add(n)
            out.append(n)
        if out:
            return out
    except Exception:
        pass
    return ["usa", "canada", "china", "india", "singapore", "australia",
            "finland", "france", "hongkong", "indonesia", "unitedkingdom",
            "germany", "netherlands", "poland", "romania", "spain", "russia",
            "philippines", "thailand", "vietnam", "malaysia", "brazil",
            "mexico", "italy", "japan", "southkorea", "turkey"]


def inbox(number, country="indonesia"):
    num = re.sub(r"\D", "", number)
    html = fetch("/temporary-numbers/%s/%s/" % (country, num), ttl=TTL)
    msgs, seen = [], set()
    for block in re.split(r'class="sms-item"', html)[1:]:
        d = _parse_msg(block)
        if d and d["message"] not in seen:
            seen.add(d["message"])
            msgs.append(d)
    if not msgs:  # fallback
        for block in re.split(r'class="sms-item"', html)[1:]:
            d = _parse_msg(block)
            if d:
                msgs.append(d)
    return {"number": "+" + num, "count": len(msgs), "messages": msgs}


def codes_of(msgs):
    out = []
    for m in msgs:
        for c in re.findall(r"\b\d{4,8}\b", m["message"]):
            out.append(c)
    return out


class H(BaseHTTPRequestHandler):
    def _headers(self, code, ctype, extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Access-Control-Allow-Origin", "*")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()

    def _send(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False, indent=2).encode()
        self._headers(code, "application/json; charset=utf-8",
                      {"Content-Length": str(len(body))})
        self.wfile.write(body)

    def log_message(self, *a):
        pass

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        try:
            if u.path in ("/", "/index", "/ui"):
                body = UI.encode()
                self._headers(200, "text/html; charset=utf-8",
                              {"Content-Length": str(len(body))})
                self.wfile.write(body)
            elif u.path == "/numbers":
                country = q.get("country", ["indonesia"])[0].lower()
                self._send(200, {"country": country, "numbers": list_numbers(country)})
            elif u.path == "/countries":
                self._send(200, {"countries": list_countries()})
            elif u.path == "/inbox":
                if "number" not in q:
                    return self._send(400, {"error": "?number= required"})
                self._send(200, inbox(q["number"][0],
                                      q.get("country", ["indonesia"])[0].lower()))
            elif u.path == "/stream":
                if "number" not in q:
                    return self._send(400, {"error": "?number= required"})
                self._stream(q["number"][0],
                             q.get("country", ["indonesia"])[0].lower())
            else:
                self._send(404, {"error": "not found"})
        except Exception as e:
            self._send(502, {"error": str(e)})

    def _stream(self, number, country="indonesia"):
        self._headers(200, "text/event-stream",
                      {"Cache-Control": "no-cache", "Connection": "keep-alive"})
        seen = set()
        try:
            for _ in range(1000):  # bounded loop per connection
                data = inbox(number, country)
                new = []
                for m in data["messages"]:
                    key = m["message"]
                    if key not in seen:
                        seen.add(key)
                        new.append(m)
                payload = json.dumps({"number": data["number"],
                                      "count": data["count"],
                                      "messages": data["messages"],
                                      "new": new}, ensure_ascii=False)
                self.wfile.write(("data: " + payload + "\n\n").encode())
                self.wfile.flush()
                time.sleep(2)
        except (BrokenPipeError, ConnectionResetError):
            pass


UI = r"""<!doctype html><html lang="id"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>NOKOS — Realtime SMS</title>
<style>
:root{--bg:#0b0f14;--card:#141a22;--line:#232c37;--txt:#e6edf3;--mut:#8b97a5;
--acc:#22d3ee;--ok:#22c55e;--hot:#f59e0b}
*{box-sizing:border-box}
body{margin:0;font:14px/1.45 system-ui,sans-serif;background:var(--bg);color:var(--txt)}
header{padding:14px 18px;border-bottom:1px solid var(--line);display:flex;
align-items:center;gap:12px;flex-wrap:wrap;background:var(--card)}
h1{font-size:16px;margin:0;font-weight:700}
h1 b{color:var(--acc)}
.dot{width:9px;height:9px;border-radius:50%;background:#555;box-shadow:0 0 8px transparent}
.dot.on{background:var(--ok);box-shadow:0 0 8px var(--ok)}
.dot.err{background:#ef4444;box-shadow:0 0 8px #ef4444}
.dot.wait{background:var(--hot);box-shadow:0 0 8px var(--hot)}
#status{color:var(--mut);font-size:12px;margin-left:auto}
.disabled{color:#5a6675 !important}
.app{display:grid;grid-template-columns:280px 1fr;height:calc(100vh - 59px)}
@media(max-width:760px){.app{grid-template-columns:1fr;grid-template-rows:220px 1fr}}
aside{border-right:1px solid var(--line);overflow:auto;padding:8px}
.nums{display:flex;flex-direction:column;gap:6px}
.num{padding:10px 12px;border:1px solid var(--line);border-radius:10px;
background:#111720;cursor:pointer;display:flex;justify-content:space-between;
align-items:center;transition:.15s}
.num:hover{border-color:var(--acc);background:#0f1a22}
.num.active{border-color:var(--acc);background:rgba(34,211,238,.08)}
.num .n{font-weight:600;font-family:ui-monospace,monospace}
.num .badge{font-size:11px;color:var(--mut)}
main{overflow:auto;padding:14px;display:flex;flex-direction:column;gap:10px}
.toolbar{display:flex;gap:8px;align-items:center}
input,button{font:inherit;border-radius:9px;border:1px solid var(--line);
background:#0f151d;color:var(--txt);padding:9px 12px;outline:none}
button{cursor:pointer;background:var(--acc);color:#06232b;font-weight:700;border:none}
button.ghost{background:#141a22;color:var(--txt);border:1px solid var(--line)}
input:focus{border-color:var(--acc)}
.inbox{display:flex;flex-direction:column;gap:10px}
.card{border:1px solid var(--line);border-radius:12px;background:var(--card);
padding:12px 14px;animation:in .35s ease}
.card.hot{border-color:var(--hot);box-shadow:0 0 0 1px var(--hot) inset,
0 0 18px rgba(245,158,11,.25)}
@keyframes in{from{opacity:0;transform:translateY(-6px)}to{opacity:1;transform:none}}
.sender{font-weight:700;color:var(--acc);font-size:13px}
.msg{margin-top:4px;word-break:break-word;white-space:pre-wrap}
.code{display:inline-block;margin-top:8px;padding:4px 9px;border-radius:7px;
background:rgba(34,197,94,.12);color:var(--ok);font-family:ui-monospace,monospace;
font-weight:700;font-size:15px;cursor:pointer}
.code:hover{background:rgba(34,197,94,.22)}
.empty{color:var(--mut);text-align:center;padding:40px 10px}
.hint{font-size:12px;color:var(--mut)}
.toast{position:fixed;bottom:18px;left:50%;transform:translateX(-50%);
background:#0d2a1a;color:var(--ok);padding:9px 16px;border-radius:10px;
border:1px solid var(--ok);opacity:0;transition:.25s;pointer-events:none}
.toast.show{opacity:1}
</style></head><body>
<header>
  <h1><b>NOKOS</b> · Realtime SMS</h1>
  <select id="country" style="width:160px"><option value="indonesia">Indonesia</option></select>
  <span id="dot" class="dot wait"></span>
  <span id="status" class="disabled">menghubungkan…</span>
</header>
<div class="app">
  <aside><div class="hint" style="margin:4px 6px 10px">Nomor <span id="ccountry">Indonesia</span></div>
    <div id="nums" class="nums"></div></aside>
  <main>
    <div class="toolbar">
      <input id="numinput" placeholder="+62xxxxxxxxxx" style="flex:1">
      <button id="open">Buka</button>
      <button id="refresh" class="ghost">Refresh</button>
    </div>
    <div class="hint" id="cur">Pilih nomor di kiri, atau ketik manual.</div>
    <div id="inbox" class="inbox"><div class="empty">Belum ada nomor dipilih.</div></div>
  </main>
</div>
<div class="toast" id="toast"></div>
<script>
const $=s=>document.querySelector(s);
let current=null, es=null, allMsgs=[], seen=new Set(), curCountry="indonesia";
const numsEl=$("#nums"), inboxEl=$("#inbox"), curEl=$("#cur");
const dot=$("#dot"), statusEl=$("#status"), toast=$("#toast");
const countrySel=$("#country"), ccountry=$("#ccountry");
let toastTimer=null;
function t(msg){toast.textContent=msg;toast.classList.add("show");
  clearTimeout(toastTimer);toastTimer=setTimeout(()=>toast.classList.remove("show"),1800);}
function setDot(cls){dot.className="dot "+cls;}
function fmt(n){return n.startsWith("+")?n:"+"+n;}
function esc(s){return (s||"").replace(/[<>&]/g,c=>({"<":"&lt;",">":"&gt;","&":"&amp;"}[c]));}

async function loadCountries(){
  try{
    const r=await fetch("/countries");
    const d=await r.json();
    const keep=countrySel.value;
    countrySel.innerHTML="";
    (d.countries||[]).forEach(c=>{
      const o=document.createElement("option");
      o.value=c;o.textContent=c.charAt(0).toUpperCase()+c.slice(1);
      countrySel.appendChild(o);
    });
    if([...countrySel.options].some(o=>o.value===keep))countrySel.value=keep;
  }catch(e){}
}

async function loadNumbers(){
  try{
    const r=await fetch("/numbers?country="+encodeURIComponent(curCountry));
    const d=await r.json();
    numsEl.innerHTML="";
    ccountry.textContent=curCountry.charAt(0).toUpperCase()+curCountry.slice(1);
    if(!d.numbers||!d.numbers.length){numsEl.innerHTML='<div class="hint">Tidak ada nomor.</div>';return;}
    d.numbers.forEach((n,i)=>{
      const el=document.createElement("div");
      el.className="num"+(current===n?" active":"");
      el.innerHTML='<span class="n">'+esc(n)+'</span><span class="badge">open</span>';
      el.onclick=()=>openNumber(n);
      numsEl.appendChild(el);
    });
    if(!current && d.numbers[0]) openNumber(d.numbers[0]);
  }catch(e){statusEl.textContent="gagal load nomor";statusEl.classList.remove("disabled");}
}

function render(msgs,newSet){
  inboxEl.innerHTML="";
  if(!msgs.length){inboxEl.innerHTML='<div class="empty">Inbox kosong — tunggu SMS baru…</div>';return;}
  const frag=document.createDocumentFragment();
  msgs.forEach((m,idx)=>{
    const c=document.createElement("div");
    const isNew=newSet&&newSet.has(m.message);
    c.className="card"+(isNew?" hot":"");
    const codes=[...m.message.matchAll(/\b\d{4,8}\b/g)].map(x=>x[0]);
    const codeHtml=codes.length?'<div class="code" data-code="'+codes[0]+'">Kode: '+codes[0]+'</div>':'';
    c.innerHTML='<div class="sender">'+esc(m.sender)+'</div>'+
      '<div class="msg">'+esc(m.message)+'</div>'+codeHtml;
    const codeEl=c.querySelector(".code");
    if(codeEl)codeEl.onclick=()=>{navigator.clipboard.writeText(codeEl.dataset.code)
      .then(()=>t("Kode "+codeEl.dataset.code+" disalin"));};
    frag.appendChild(c);
  });
  inboxEl.appendChild(frag);
}

function openNumber(n){
  n=fmt(n); current=n; seen=new Set();
  curEl.textContent="Nomor aktif: "+n;
  curEl.style.color="#e6edf3";
  document.querySelectorAll(".num").forEach(el=>{
    el.classList.toggle("active", el.querySelector(".n").textContent===n);
  });
  inboxEl.innerHTML='<div class="empty">Memuat inbox…</div>';
  if(es){es.close();es=null;}
  es=new EventSource("/stream?number="+encodeURIComponent(n)+"&country="+encodeURIComponent(curCountry));
  setDot("wait");statusEl.textContent="realtime…";statusEl.classList.remove("disabled");
  es.onmessage=ev=>{
    try{
      const d=JSON.parse(ev.data);
      const newSet=new Set((d.new||[]).map(x=>x.message));
      render(d.messages,newSet);
      (d.new||[]).forEach(m=>{
        const codes=[...m.message.matchAll(/\b\d{4,8}\b/g)];
        if(codes.length){t("SMS baru: "+m.sender+" · kode "+codes[0][0]);}
        else{t("SMS baru dari "+m.sender);}
      });
      setDot("on");statusEl.textContent="live · "+d.count+" pesan";
    }catch(e){setDot("err");statusEl.textContent="parse error";}
  };
  es.onerror=()=>{setDot("err");statusEl.textContent="reconnect…";};
}

$("#open").onclick=()=>{const v=$("#numinput").value.trim();
  if(/^\+?\d{8,}$/.test(v)){openNumber(v.replace(/\D/g,""));$("#numinput").value="";}};
$("#numinput").addEventListener("keydown",e=>{if(e.key==="Enter")$("#open").click();});
$("#refresh").onclick=()=>{loadNumbers();if(current)openNumber(current);};
countrySel.addEventListener("change",()=>{
  curCountry=countrySel.value; current=null; if(es){es.close();es=null;}
  loadNumbers();
});
loadCountries().then(loadNumbers);
setInterval(loadNumbers,30000);
</script></body></html>"""


def main():
    port = 8787
    if "--port" in sys.argv:
        port = int(sys.argv[sys.argv.index("--port") + 1])
    print("nokos UI+API on http://127.0.0.1:%d" % port, flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()


if __name__ == "__main__":
    main()
