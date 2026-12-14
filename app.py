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
  --bg:#eef3ee; --card:#fff; --ink:#17291f; --muted:#5b6f63; --line:#dbe5dd; --soft:#e8f0ea;
  --field:#f5f8f5; --acc:#3f7a57; --acc-ink:#fff; --ok:#1d7a4b; --err:#ad362d; --glow:rgba(63,122,87,.16);
}
@media (prefers-color-scheme:dark){
  :root{--bg:#0f1d16; --card:#172a20; --ink:#eef2ec; --muted:#9fb5a6; --line:#25392d; --soft:#1f3528;
  --field:#10211a; --acc:#6fb58a; --acc-ink:#0c1d14; --ok:#7fdca8; --err:#ff9d94; --glow:rgba(111,181,138,.14);}
}
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
html{-webkit-text-size-adjust:100%}
body{
  margin:0;min-height:100vh;color:var(--ink);line-height:1.5;touch-action:manipulation;
  font-family:"Avenir Next","Segoe UI",system-ui,sans-serif;
  background:radial-gradient(120% 60% at 50% -10%,var(--glow),transparent 70%),var(--bg);
  padding:calc(20px + env(safe-area-inset-top,0px)) 16px calc(36px + env(safe-area-inset-bottom,0px));
}
main{max-width:520px;margin:0 auto;display:grid;gap:14px}
.brand{display:flex;align-items:center;gap:10px;font-weight:800;font-size:1.05rem}
.brand i{width:32px;height:32px;border-radius:10px;background:var(--acc);color:var(--acc-ink);display:grid;place-items:center}
.hero{padding:14px 2px 4px}
h1{font-family:Georgia,"Times New Roman",serif;font-size:clamp(2rem,8.6vw,2.7rem);line-height:1.1;margin:0 0 8px;letter-spacing:-.6px}
.lead{margin:0;color:var(--muted);max-width:38ch}
.card{background:var(--card);border:1px solid var(--line);border-radius:22px;padding:14px;box-shadow:0 1px 2px rgba(0,0,0,.05)}
.field{display:flex;align-items:center;gap:6px;background:var(--field);border:1px solid var(--line);border-radius:16px;padding:4px 4px 4px 12px}
.field:focus-within{border-color:var(--acc)}
.field svg{flex:none;color:var(--muted)}
input[type=url]{flex:1;min-width:0;border:0;background:transparent;font:inherit;font-size:1rem;color:var(--ink);padding:12px 4px;outline:none}
input::placeholder{color:var(--muted)}
button{font:inherit;cursor:pointer;border:0}
button:disabled{opacity:.55;cursor:wait}
button:focus-visible,input:focus-visible{outline:3px solid var(--acc);outline-offset:2px}
.paste{flex:none;background:var(--soft);color:var(--ink);font-weight:700;border-radius:12px;padding:10px 14px}
.go{width:100%;margin-top:10px;background:var(--acc);color:var(--acc-ink);font-weight:700;font-size:1.02rem;border-radius:14px;padding:14px}
.go:active,.dl:active,.paste:active{opacity:.85}
.bar{height:4px;border-radius:4px;background:var(--soft);overflow:hidden;margin-top:12px;display:none}
.bar.on{display:block}
.bar span{display:block;height:100%;width:100%;background:var(--acc);transform-origin:left;transform:scaleX(0)}
.bar.ind span{width:40%;transform:none;animation:ind 1s linear infinite}
@keyframes ind{from{transform:translateX(-100%)}to{transform:translateX(250%)}}
@media (prefers-reduced-motion:reduce){.bar.ind span{animation:none;width:100%}}
#status{margin:10px 2px 0;min-height:1.4em;font-weight:600;font-size:.95rem}
#status.ok{color:var(--ok)}#status.err{color:var(--err)}
.sites{margin:6px 2px 0;color:var(--muted);font-size:.86rem}
#hasil{display:none;padding:0;overflow:hidden}
#hasil.show{display:block;animation:in .2s ease-out}
@keyframes in{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}
@media (prefers-reduced-motion:reduce){#hasil.show{animation:none}}
.thumb{position:relative;aspect-ratio:16/10;max-height:260px;width:100%;background:var(--soft)}
.thumb img{width:100%;height:100%;object-fit:cover;display:block}
.dur{position:absolute;right:10px;bottom:10px;background:rgba(0,0,0,.7);color:#fff;font-size:.8rem;font-weight:700;padding:2px 9px;border-radius:99px}
.meta{padding:14px}
.meta h2{font-size:1.04rem;margin:0 0 2px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.meta p{margin:0 0 12px;color:var(--muted);font-size:.9rem}
.q{display:flex;gap:4px;background:var(--soft);padding:3px;border-radius:12px;margin-bottom:10px}
.q button{flex:1;background:transparent;color:var(--muted);font-weight:700;padding:8px;border-radius:9px}
.q button[aria-pressed=true]{background:var(--card);color:var(--ink);box-shadow:0 1px 2px rgba(0,0,0,.15)}
.acts{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.dl{display:flex;align-items:center;justify-content:center;gap:8px;border-radius:14px;padding:13px 8px;font-weight:700;background:var(--soft);color:var(--ink)}
.dl.main{grid-column:1/-1;background:var(--acc);color:var(--acc-ink);padding:14px}
.riwayat h3{margin:0 0 8px;font-size:.98rem;display:flex;justify-content:space-between;align-items:center}
.riwayat h3 button{background:transparent;color:var(--muted);font-size:.86rem;text-decoration:underline}
.riwayat ul{list-style:none;margin:0;padding:0;display:grid;gap:6px}
.riwayat li{display:flex;justify-content:space-between;gap:10px;padding:9px 12px;border-radius:11px;background:var(--soft);font-size:.9rem}
.riwayat li b{font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.riwayat li span{color:var(--muted);flex:none}
.note{color:var(--muted);font-size:.82rem;text-align:center;margin:2px 10px 0}
</style>
</head>
<body>
<main>
  <div class="brand"><i aria-hidden="true"><svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M12 4v11m0 0l-4-4m4 4l4-4M5 20h14"/></svg></i>Unduh</div>

  <div class="hero">
    <h1>Simpan kontennya, tanpa watermark.</h1>
    <p class="lead">Tempel tautan video atau foto dari sosial media, lalu pilih format yang kamu mau.</p>
  </div>

  <section class="card" aria-label="Masukkan tautan">
    <div class="field">
      <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10 14a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-1 1"/><path d="M14 10a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l1-1"/></svg>
      <input id="tautan" type="url" inputmode="url" autocomplete="off" placeholder="Tempel tautan di sini" aria-label="Tautan">
      <button id="tempel" class="paste" type="button">Tempel</button>
    </div>
    <button id="periksa" class="go" type="button">Periksa tautan</button>
    <div class="bar" id="bar" aria-hidden="true"><span id="barIsi"></span></div>
    <div id="status" role="status" aria-live="polite"></div>
    <div class="sites">TikTok, Instagram, YouTube, Facebook, X, dan situs lain</div>
  </section>

  <section id="hasil" class="card" aria-label="Hasil">
    <div class="thumb"><img id="thumb" alt="" decoding="async"><span class="dur" id="dur" hidden></span></div>
    <div class="meta">
      <h2 id="judul"></h2>
      <p id="oleh"></p>
      <div class="q" id="kualitas" role="group" aria-label="Kualitas video">
        <button type="button" data-q="best" aria-pressed="true">Terbaik</button>
        <button type="button" data-q="720" aria-pressed="false">720p</button>
        <button type="button" data-q="480" aria-pressed="false">480p</button>
      </div>
      <div class="acts">
        <button class="dl main" data-kind="video" type="button">
          <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="5" width="14" height="14" rx="3"/><path d="M17 10l4-2v8l-4-2"/></svg>Unduh video</button>
        <button class="dl" data-kind="audio" type="button">
          <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 18V6l10-2v12"/><circle cx="6.5" cy="18" r="2.5"/><circle cx="16.5" cy="16" r="2.5"/></svg>Musik</button>
        <button class="dl" data-kind="image" type="button">
          <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="3"/><circle cx="9" cy="10" r="1.8"/><path d="M21 16l-5-5-8 8"/></svg>Foto</button>
      </div>
    </div>
  </section>

  <section id="riwayat" class="card riwayat" hidden aria-label="Riwayat unduhan">
    <h3>Riwayat <button id="hapus" type="button">Hapus</button></h3>
    <ul id="daftar"></ul>
  </section>

  <p class="note">Gunakan hanya untuk konten milikmu atau yang boleh kamu simpan.</p>
</main>

<script>
var $ = function(id){ return document.getElementById(id); };
var sekarang = '', judulSekarang = '', kualitas = 'best';

function pesan(t, c){ $('status').textContent = t; $('status').className = c || ''; }
function bar(mode, p){
  $('bar').className = 'bar' + (mode ? ' on' : '') + (mode === 'ind' ? ' ind' : '');
  $('barIsi').style.transform = mode === 'pct' ? 'scaleX(' + Math.max(.04, p) + ')' : '';
}
function durasi(s){ if(!s) return ''; var m = Math.floor(s/60), d = Math.round(s%60); return m + ':' + String(d).padStart(2,'0'); }

function muatRiwayat(){ try{ return JSON.parse(localStorage.getItem('riwayat') || '[]'); }catch(e){ return []; } }
function simpanRiwayat(a){ try{ localStorage.setItem('riwayat', JSON.stringify(a)); }catch(e){} }
function gambarRiwayat(){
  var a = muatRiwayat(), ul = $('daftar');
  ul.textContent = '';
  a.forEach(function(x){
    var li = document.createElement('li'), b = document.createElement('b'), s = document.createElement('span');
    b.textContent = x.judul; s.textContent = x.jenis;
    li.appendChild(b); li.appendChild(s); ul.appendChild(li);
  });
  $('riwayat').hidden = a.length === 0;
}
function tambahRiwayat(judul, jenis){
  var a = muatRiwayat(); a.unshift({judul: judul, jenis: jenis});
  simpanRiwayat(a.slice(0, 5)); gambarRiwayat();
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
    var jenis = b.dataset.kind, terakhir = -1;
    document.querySelectorAll('.dl').forEach(function(x){ x.disabled = true; });
    pesan('Menyiapkan file...'); bar('ind');
    try{
      var r = await fetch('/api/download?kind=' + jenis + '&q=' + kualitas + '&url=' + encodeURIComponent(sekarang));
      if(!r.ok){ var d = await r.json(); throw new Error(d.error || 'Unduhan gagal.'); }
      var total = parseInt(r.headers.get('Content-Length') || '0', 10);
      var rd = r.body.getReader(), potongan = [], dapat = 0;
      while(true){
        var s = await rd.read();
        if(s.done) break;
        potongan.push(s.value); dapat += s.value.length;
        if(total){
          var pct = Math.floor(dapat/total*100);
          if(pct !== terakhir){ terakhir = pct; bar('pct', pct/100); pesan('Mengunduh ' + pct + '%'); }
        }
      }
      var cd = r.headers.get('Content-Disposition') || '';
      var m = cd.match(/filename\*=UTF-8''([^;]+)/i) || cd.match(/filename="?([^";]+)"?/i);
      var a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob(potongan)); a.download = m ? decodeURIComponent(m[1]) : 'unduhan';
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
