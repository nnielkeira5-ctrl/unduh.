"""
Unduh - website pengunduh video, foto, dan musik dari link sosial media.

Jalankan lokal:   pip install -r requirements.txt && python app.py
Pasang online:    start command  ->  gunicorn app:app

Gunakan hanya untuk konten milikmu atau yang kamu punya izin untuk menyimpannya.
"""
import ipaddress
import os
import re
import shutil
import socket
import tempfile
import urllib.request
from urllib.parse import urlparse

import yt_dlp
from flask import Flask, Response, jsonify, request, send_file

app = Flask(__name__)
MAX_BYTES = 200 * 1024 * 1024  # batas 200 MB per file
QUALITIES = {"best": None, "720": 720, "480": 480}


def url_ok(url: str) -> bool:
    try:
        p = urlparse(url)
        if p.scheme not in ("http", "https") or not p.hostname:
            return False
        for info in socket.getaddrinfo(p.hostname, None):
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                return False
        return True
    except Exception:
        return False


def clean_name(text):
    text = re.sub(r"[^\w\- ]+", "", text or "media", flags=re.U).strip()
    return (text[:60] or "media").replace(" ", "_")


def extract(url):
    opts = {"quiet": True, "no_warnings": True, "noplaylist": True, "skip_download": True}
    with yt_dlp.YoutubeDL(opts) as ydl:
        return ydl.extract_info(url, download=False)


@app.get("/")
def index():
    return Response(PAGE, mimetype="text/html")


@app.get("/api/info")
def info():
    url = (request.args.get("url") or "").strip()
    if not url_ok(url):
        return jsonify(error="Tempel link yang valid, diawali https://"), 400
    try:
        d = extract(url)
    except Exception:
        return jsonify(error="Link tidak bisa dibaca. Pastikan postingannya publik."), 422
    fm = d.get("formats") or []
    return jsonify(
        title=d.get("title") or "Tanpa judul",
        uploader=d.get("uploader") or "",
        duration=d.get("duration"),
        thumbnail=d.get("thumbnail"),
        site=d.get("extractor_key") or "",
        has_video=any(f.get("vcodec") not in (None, "none") for f in fm),
        has_audio=any(f.get("acodec") not in (None, "none") for f in fm),
    )


@app.get("/api/download")
def download():
    url = (request.args.get("url") or "").strip()
    kind = request.args.get("kind", "video")
    q = request.args.get("q", "best")
    if not url_ok(url) or kind not in ("video", "audio", "image") or q not in QUALITIES:
        return jsonify(error="Permintaan tidak valid."), 400

    tmp = tempfile.mkdtemp(prefix="unduh_")
    try:
        if kind == "image":
            d = extract(url)
            img = d.get("thumbnail")
            if not img or not url_ok(img):
                return jsonify(error="Foto tidak ditemukan di link ini."), 404
            ext = os.path.splitext(img.split("?")[0])[1] or ".jpg"
            path = os.path.join(tmp, clean_name(d.get("title")) + ext)
            req = urllib.request.Request(img, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as r, open(path, "wb") as f:
                shutil.copyfileobj(r, f)
        else:
            if kind == "video":
                h = QUALITIES[q]
                fmt = "best[ext=mp4]/best" if not h else (
                    f"best[height<={h}][ext=mp4]/best[height<={h}]/best[ext=mp4]/best")
            else:
                fmt = "bestaudio[ext=m4a]/bestaudio"
            opts = {
                "quiet": True, "no_warnings": True, "noplaylist": True,
                "format": fmt, "max_filesize": MAX_BYTES,
                "outtmpl": os.path.join(tmp, "%(title).60s.%(ext)s"),
            }
            with yt_dlp.YoutubeDL(opts) as ydl:
                ydl.download([url])
            files = os.listdir(tmp)
            if not files:
                return jsonify(error="Unduhan gagal atau file terlalu besar."), 500
            path = os.path.join(tmp, files[0])

        resp = send_file(path, as_attachment=True, download_name=os.path.basename(path))
        resp.call_on_close(lambda: shutil.rmtree(tmp, ignore_errors=True))
        return resp
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        return jsonify(error="Unduhan gagal. Coba link lain."), 500


PAGE = r"""<!doctype html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Unduh - Simpan video, foto, dan musik</title>
<style>
:root{
  --bg1:#eaf2eb; --bg2:#cfe1d4; --blob:rgba(95,130,105,.28);
  --card:rgba(255,255,255,.66); --line:rgba(28,50,40,.14);
  --ink:#1b3025; --muted:#52695a; --field:#fffaf7;
  --btn:#4f7a5e; --btn2:#3c6249; --btn-ink:#fff; --soft:rgba(79,122,94,.14);
  --ok:#1d7a4b; --err:#ad362d; --shadow:0 10px 30px rgba(20,45,32,.14);
}
@media (prefers-color-scheme:dark){
  :root{
    --bg1:#14281e; --bg2:#0b1812; --blob:rgba(107,154,122,.20);
    --card:rgba(30,54,42,.70); --line:rgba(255,255,255,.12);
    --ink:#f2eee6; --muted:#aac0b1; --field:#f6efec;
    --btn:#6b9a7a; --btn2:#7fb08f; --btn-ink:#10241a; --soft:rgba(127,176,143,.16);
    --ok:#7fdca8; --err:#ff9d94; --shadow:0 10px 30px rgba(0,0,0,.35);
  }
}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{
  margin:0;min-height:100vh;color:var(--ink);line-height:1.5;
  font-family:"Avenir Next","Segoe UI",system-ui,sans-serif;
  background:linear-gradient(165deg,var(--bg1),var(--bg2));background-color:var(--bg2);
  padding:calc(24px + env(safe-area-inset-top,0px)) 16px calc(40px + env(safe-area-inset-bottom,0px));
  position:relative;overflow-x:hidden;
}
.blob{position:fixed;border-radius:50%;background:var(--blob);filter:blur(60px);z-index:0;pointer-events:none}
.b1{width:300px;height:300px;top:-90px;left:-80px}
.b2{width:340px;height:340px;bottom:-120px;right:-100px}
@media (prefers-reduced-motion:no-preference){
  .b1{animation:g1 16s ease-in-out infinite alternate}
  .b2{animation:g2 20s ease-in-out infinite alternate}
  @keyframes g1{to{transform:translate(60px,80px)}}
  @keyframes g2{to{transform:translate(-70px,-60px)}}
}
main{position:relative;z-index:1;max-width:540px;margin:0 auto;display:grid;gap:16px}
.brand{display:flex;align-items:center;gap:10px;font-weight:800;font-size:1.1rem}
.brand i{width:34px;height:34px;border-radius:11px;background:var(--btn);display:grid;place-items:center;color:var(--btn-ink)}
.hero{padding:18px 2px 6px}
h1{font-family:Georgia,"Times New Roman",serif;font-size:clamp(2.1rem,9vw,2.9rem);line-height:1.08;margin:0 0 10px;letter-spacing:-.8px}
.lead{margin:0;color:var(--muted);max-width:38ch}
.card{background:var(--card);border:1px solid var(--line);border-radius:26px;padding:16px;box-shadow:var(--shadow);
  -webkit-backdrop-filter:blur(12px);backdrop-filter:blur(12px)}
.field{background:var(--field);border-radius:18px;padding:6px 6px 6px 14px;display:flex;align-items:center;gap:6px;box-shadow:inset 0 0 0 1px rgba(0,0,0,.06)}
.field svg{flex:none;opacity:.55;color:#2b2b2b}
input[type=url]{flex:1;min-width:0;border:0;background:transparent;font:inherit;font-size:1.02rem;color:#2b2b2b;padding:13px 4px;outline:none}
input::placeholder{color:#8d8582}
.paste{flex:none;border:0;background:var(--soft);color:#2b4a39;font:inherit;font-weight:700;border-radius:12px;padding:11px 14px;cursor:pointer}
@media (prefers-color-scheme:dark){.paste{color:#244233;background:rgba(95,130,105,.25)}}
.go{width:100%;margin-top:12px;border:0;border-radius:16px;padding:15px;font:inherit;font-weight:700;font-size:1.05rem;
  color:var(--btn-ink);background:linear-gradient(180deg,var(--btn),var(--btn2));cursor:pointer;box-shadow:0 6px 16px rgba(30,70,45,.25)}
.go:active,.dl:active{transform:translateY(1px)}
button:disabled{opacity:.6;cursor:wait}
button:focus-visible,input:focus-visible,a:focus-visible{outline:3px solid var(--ok);outline-offset:2px}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin-top:14px}
.chip{font-size:.86rem;padding:6px 12px;border-radius:999px;background:var(--soft);color:var(--muted);font-weight:600}
.bar{height:5px;border-radius:99px;background:var(--soft);overflow:hidden;margin-top:14px;display:none}
.bar.on{display:block}
.bar span{display:block;height:100%;width:35%;border-radius:99px;background:var(--btn)}
.bar.ind span{animation:ind 1.1s ease-in-out infinite}
@keyframes ind{0%{margin-left:-35%}100%{margin-left:100%}}
@media (prefers-reduced-motion:reduce){.bar.ind span{animation:none;width:100%}}
#status{margin:12px 2px 0;min-height:1.4em;font-weight:600;font-size:.97rem}
#status.ok{color:var(--ok)}#status.err{color:var(--err)}
#hasil{display:none;padding:0;overflow:hidden}
#hasil.show{display:block}
@media (prefers-reduced-motion:no-preference){#hasil.show{animation:naik .25s ease-out}@keyframes naik{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}}
.thumb{position:relative;background:#0003;aspect-ratio:16/10;max-height:280px;width:100%}
.thumb img{width:100%;height:100%;object-fit:cover;display:block}
.dur{position:absolute;right:10px;bottom:10px;background:rgba(0,0,0,.65);color:#fff;font-size:.82rem;font-weight:700;padding:3px 9px;border-radius:99px}
.meta{padding:16px}
.meta h2{font-size:1.06rem;margin:0 0 2px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.meta p{margin:0 0 14px;color:var(--muted);font-size:.92rem}
.q{display:flex;gap:6px;background:var(--soft);padding:4px;border-radius:14px;margin-bottom:12px}
.q button{flex:1;border:0;background:transparent;color:var(--muted);font:inherit;font-weight:700;padding:9px;border-radius:10px;cursor:pointer}
.q button[aria-pressed=true]{background:var(--field);color:#254033;box-shadow:0 1px 4px rgba(0,0,0,.15)}
.acts{display:grid;gap:10px}
.dl{display:flex;align-items:center;justify-content:center;gap:10px;border:0;border-radius:15px;padding:14px;font:inherit;font-weight:700;font-size:1rem;
  cursor:pointer;color:var(--btn-ink);background:linear-gradient(180deg,var(--btn),var(--btn2))}
.dl.alt{background:var(--soft);color:var(--ink);box-shadow:inset 0 0 0 1px var(--line)}
.riwayat h3{margin:0 0 8px;font-size:1rem;display:flex;justify-content:space-between;align-items:center}
.riwayat h3 button{border:0;background:transparent;color:var(--muted);font:inherit;font-size:.88rem;cursor:pointer;text-decoration:underline}
.riwayat ul{list-style:none;margin:0;padding:0;display:grid;gap:8px}
.riwayat li{display:flex;justify-content:space-between;gap:10px;padding:10px 12px;border-radius:12px;background:var(--soft);font-size:.9rem}
.riwayat li b{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.riwayat li span{color:var(--muted);flex:none}
.note{color:var(--muted);font-size:.84rem;text-align:center;padding:6px 14px}
</style>
</head>
<body>
<div class="blob b1"></div><div class="blob b2"></div>
<main>
  <div class="brand"><i aria-hidden="true"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M12 4v11m0 0l-4-4m4 4l4-4M5 20h14"/></svg></i>Unduh</div>

  <div class="hero">
    <h1>Simpan kontennya, tanpa watermark.</h1>
    <p class="lead">Tempel tautan video atau foto dari sosial media, lalu pilih format yang kamu mau.</p>
  </div>

  <section class="card" aria-label="Masukkan tautan">
    <div class="field">
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10 14a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-1 1"/><path d="M14 10a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l1-1"/></svg>
      <input id="tautan" type="url" inputmode="url" autocomplete="off" placeholder="Tempel tautan di sini" aria-label="Tautan">
      <button id="tempel" class="paste" type="button">Tempel</button>
    </div>
    <button id="periksa" class="go" type="button">Periksa tautan</button>
    <div class="bar" id="bar" aria-hidden="true"><span id="barIsi"></span></div>
    <div id="status" role="status" aria-live="polite"></div>
    <div class="chips" aria-label="Situs yang didukung">
      <span class="chip">TikTok</span><span class="chip">Instagram</span><span class="chip">YouTube</span><span class="chip">Facebook</span><span class="chip">X</span>
    </div>
  </section>

  <section id="hasil" class="card" aria-label="Hasil">
    <div class="thumb"><img id="thumb" alt=""><span class="dur" id="dur" hidden></span></div>
    <div class="meta">
      <h2 id="judul"></h2>
      <p id="oleh"></p>
      <div class="q" id="kualitas" role="group" aria-label="Kualitas video">
        <button type="button" data-q="best" aria-pressed="true">Terbaik</button>
        <button type="button" data-q="720" aria-pressed="false">720p</button>
        <button type="button" data-q="480" aria-pressed="false">480p</button>
      </div>
      <div class="acts">
        <button class="dl" data-kind="video" type="button">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="5" width="14" height="14" rx="3"/><path d="M17 10l4-2v8l-4-2"/></svg>Unduh video</button>
        <button class="dl alt" data-kind="audio" type="button">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 18V6l10-2v12"/><circle cx="6.5" cy="18" r="2.5"/><circle cx="16.5" cy="16" r="2.5"/></svg>Unduh musik</button>
        <button class="dl alt" data-kind="image" type="button">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="3"/><circle cx="9" cy="10" r="1.8"/><path d="M21 16l-5-5-8 8"/></svg>Unduh foto</button>
      </div>
    </div>
  </section>

  <section id="riwayat" class="card riwayat" hidden aria-label="Riwayat unduhan">
    <h3>Riwayat <button id="hapus" type="button">Hapus</button></h3>
    <ul id="daftar"></ul>
  </section>

  <p class="note">Gunakan hanya untuk konten milikmu atau yang boleh kamu simpan. Hormati hak cipta kreator.</p>
</main>

<script>
var $ = function(id){ return document.getElementById(id); };
var sekarang = '', judulSekarang = '', kualitas = 'best';

function pesan(t, c){ $('status').textContent = t; $('status').className = c || ''; }
function bar(mode, p){
  var b = $('bar'), s = $('barIsi');
  b.className = 'bar' + (mode ? ' on' : '') + (mode === 'ind' ? ' ind' : '');
  if(mode === 'pct'){ s.style.width = Math.max(4, Math.round(p*100)) + '%'; s.style.marginLeft = '0'; }
  if(mode === 'ind'){ s.style.width = ''; s.style.marginLeft = ''; }
}
function durasi(s){ if(!s) return ''; var m = Math.floor(s/60), d = Math.round(s%60); return m + ':' + String(d).padStart(2,'0'); }

/* riwayat (disimpan di browser, aman jika storage tidak tersedia) */
function muatRiwayat(){ try{ return JSON.parse(localStorage.getItem('riwayat') || '[]'); }catch(e){ return []; } }
function simpanRiwayat(a){ try{ localStorage.setItem('riwayat', JSON.stringify(a)); }catch(e){} }
function gambarRiwayat(){
  var a = muatRiwayat(), ul = $('daftar');
  ul.innerHTML = '';
  a.forEach(function(x){
    var li = document.createElement('li');
    var b = document.createElement('b'); b.textContent = x.judul;
    var s = document.createElement('span'); s.textContent = x.jenis;
    li.appendChild(b); li.appendChild(s); ul.appendChild(li);
  });
  $('riwayat').hidden = a.length === 0;
}
function tambahRiwayat(judul, jenis){
  var a = muatRiwayat();
  a.unshift({judul: judul, jenis: jenis});
  simpanRiwayat(a.slice(0, 5));
  gambarRiwayat();
}
$('hapus').onclick = function(){ simpanRiwayat([]); gambarRiwayat(); };
gambarRiwayat();

async function periksa(){
  var url = $('tautan').value.trim();
  if(!url){ pesan('Tempel tautan dulu.', 'err'); return; }
  $('periksa').disabled = true; $('hasil').classList.remove('show');
  pesan('Memeriksa tautan...'); bar('ind');
  try{
    var r = await fetch('/api/info?url=' + encodeURIComponent(url));
    var d = await r.json();
    if(!r.ok) throw new Error(d.error || 'Gagal membaca tautan.');
    sekarang = url; judulSekarang = d.title;
    $('thumb').src = d.thumbnail || '';
    $('judul').textContent = d.title;
    $('oleh').textContent = [d.uploader, d.site].filter(Boolean).join(' - ');
    var du = durasi(d.duration); $('dur').textContent = du; $('dur').hidden = !du;
    document.querySelector('[data-kind=video]').style.display = d.has_video ? '' : 'none';
    document.querySelector('[data-kind=audio]').style.display = d.has_audio ? '' : 'none';
    $('kualitas').style.display = d.has_video ? '' : 'none';
    $('hasil').classList.add('show');
    pesan('Tautan valid. Pilih format unduhan.', 'ok');
    $('hasil').scrollIntoView({behavior: 'smooth', block: 'start'});
  }catch(e){ pesan(e.message, 'err'); }
  bar(null); $('periksa').disabled = false;
}
$('periksa').onclick = periksa;
$('tautan').addEventListener('keydown', function(e){ if(e.key === 'Enter') periksa(); });

$('tempel').onclick = function(){
  if(!navigator.clipboard || !navigator.clipboard.readText){ pesan('Tahan lama di kolom, lalu pilih Tempel.', 'err'); return; }
  navigator.clipboard.readText().then(function(t){
    $('tautan').value = (t || '').trim();
    if($('tautan').value) periksa(); else pesan('Clipboard kosong.', 'err');
  }).catch(function(){ pesan('Izin clipboard ditolak. Tahan lama di kolom, lalu pilih Tempel.', 'err'); });
};

document.querySelectorAll('#kualitas button').forEach(function(b){
  b.onclick = function(){
    kualitas = b.dataset.q;
    document.querySelectorAll('#kualitas button').forEach(function(x){ x.setAttribute('aria-pressed', x === b ? 'true' : 'false'); });
  };
});

var NAMA = {video: 'Video', audio: 'Musik', image: 'Foto'};
document.querySelectorAll('.dl').forEach(function(b){
  b.onclick = async function(){
    var jenis = b.dataset.kind;
    document.querySelectorAll('.dl').forEach(function(x){ x.disabled = true; });
    pesan('Menyiapkan file di server...'); bar('ind');
    try{
      var r = await fetch('/api/download?kind=' + jenis + '&q=' + kualitas + '&url=' + encodeURIComponent(sekarang));
      if(!r.ok){ var d = await r.json(); throw new Error(d.error || 'Unduhan gagal.'); }
      var total = parseInt(r.headers.get('Content-Length') || '0', 10);
      var rd = r.body.getReader(), potongan = [], dapat = 0;
      while(true){
        var s = await rd.read();
        if(s.done) break;
        potongan.push(s.value); dapat += s.value.length;
        if(total){ bar('pct', dapat/total); pesan('Mengunduh ' + Math.round(dapat/total*100) + '%'); }
      }
      var cd = r.headers.get('Content-Disposition') || '';
      var m = cd.match(/filename\*=UTF-8''([^;]+)/i) || cd.match(/filename="?([^";]+)"?/i);
      var nama = m ? decodeURIComponent(m[1]) : 'unduhan';
      var a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob(potongan)); a.download = nama;
      document.body.appendChild(a); a.click(); a.remove();
      tambahRiwayat(judulSekarang, NAMA[jenis]);
      pesan('Selesai. File tersimpan di folder Download.', 'ok');
    }catch(e){ pesan(e.message, 'err'); }
    bar(null);
    document.querySelectorAll('.dl').forEach(function(x){ x.disabled = false; });
  };
});
</script>
</body>
</html>
"""

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    host = "0.0.0.0" if os.environ.get("PORT") else "127.0.0.1"
    app.run(host=host, port=port)
