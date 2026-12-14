"""
Unduh - website pengunduh video, foto, dan musik dari link sosial media.

Jalankan lokal:   pip install -r requirements.txt && python app.py
Pasang online:    start command  ->  gunicorn app:app   (Render, Railway, dll.)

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


def url_ok(url: str) -> bool:
    """Hanya http(s) ke alamat publik, supaya server tidak dipakai mengakses jaringan internal."""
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
        has_video=any(f.get("vcodec") not in (None, "none") for f in fm),
        has_audio=any(f.get("acodec") not in (None, "none") for f in fm),
    )


@app.get("/api/download")
def download():
    url = (request.args.get("url") or "").strip()
    kind = request.args.get("kind", "video")
    if not url_ok(url) or kind not in ("video", "audio", "image"):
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
            fmt = "best[ext=mp4]/best" if kind == "video" else "bestaudio[ext=m4a]/bestaudio"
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
<title>Unduh Video, Foto, dan Musik</title>
<style>
:root{
  --bg1:#e6efe7; --bg2:#cfe0d3; --card:rgba(255,255,255,.62); --line:rgba(31,58,47,.18);
  --ink:#1c3228; --muted:#4d6657; --field:#fbf6f4; --btn:#5f8269; --btn-ink:#fff;
  --ok:#1f7a4d; --err:#a63b32;
}
@media (prefers-color-scheme:dark){
  :root{--bg1:#1b3328; --bg2:#0f1f18; --card:rgba(34,58,46,.72); --line:rgba(255,255,255,.14);
  --ink:#f3efe8; --muted:#b9cdbf; --field:#f7eeee; --btn:#6b8a76; --ok:#7fdca8; --err:#ff9d94;}
}
*{box-sizing:border-box}
body{margin:0;min-height:100vh;color:var(--ink);line-height:1.5;
  font-family:"Avenir Next","Segoe UI",system-ui,sans-serif;
  background:radial-gradient(60% 40% at 15% 10%,rgba(255,255,255,.18),transparent 70%),
             linear-gradient(160deg,var(--bg1),var(--bg2));background-color:var(--bg2);
  padding:calc(22px + env(safe-area-inset-top,0px)) 16px calc(40px + env(safe-area-inset-bottom,0px))}
main{max-width:520px;margin:0 auto}
.card{background:var(--card);border:1px solid var(--line);border-radius:28px;padding:28px 20px;text-align:center;
  -webkit-backdrop-filter:blur(10px);backdrop-filter:blur(10px)}
h1{font-size:clamp(1.9rem,8vw,2.4rem);margin:0 0 10px;letter-spacing:-.5px}
.sub{margin:0 auto 20px;color:var(--muted);max-width:34ch}
.field{background:var(--field);border-radius:22px;padding:10px;box-shadow:0 6px 18px rgba(0,0,0,.12)}
input{width:100%;border:0;background:transparent;font:inherit;font-size:1.05rem;color:#2b2b2b;padding:14px 12px;outline:none}
input::placeholder{color:#8a8280}
.btns{display:grid;grid-template-columns:1fr 1fr;gap:10px}
button{font:inherit;font-weight:600;font-size:1.05rem;cursor:pointer;background:var(--btn);color:var(--btn-ink);
  border:0;border-radius:14px;padding:14px 16px;box-shadow:0 3px 8px rgba(0,0,0,.18)}
button:disabled{opacity:.55;cursor:wait}
button:focus-visible,input:focus-visible,.field:focus-within{outline:3px solid var(--ok);outline-offset:2px}
.hint{margin:16px 0 0;color:var(--muted);font-size:.95rem}
#status{margin:14px 0 0;min-height:1.4em;font-weight:600}
#status.ok{color:var(--ok)}#status.err{color:var(--err)}
#hasil{display:none;margin-top:16px;text-align:left;background:var(--field);color:#2b2b2b;border-radius:18px;overflow:hidden}
#hasil.show{display:block}
#thumb{width:100%;max-height:260px;object-fit:cover;display:block;background:#ddd}
.isi{padding:14px}
.isi h2{font-size:1.05rem;margin:0 0 2px}
.isi p{margin:0 0 12px;color:#6d6663;font-size:.92rem}
.aksi{display:grid;gap:10px}
</style>
</head>
<body>
<main>
  <section class="card">
    <h1>Unduh konten</h1>
    <p class="sub">Tempel tautan video atau foto dari sosial media, lalu pilih format unduhan.</p>
    <div class="field">
      <input id="tautan" type="url" inputmode="url" autocomplete="off" placeholder="Tempel tautan..." aria-label="Tautan">
      <div class="btns">
        <button id="tempel" type="button">Tempel</button>
        <button id="periksa" type="button">Periksa</button>
      </div>
    </div>
    <div id="status" role="status" aria-live="polite"></div>

    <div id="hasil">
      <img id="thumb" alt="">
      <div class="isi">
        <h2 id="judul"></h2>
        <p id="oleh"></p>
        <div class="aksi">
          <button class="dl" data-kind="video" type="button">Unduh video</button>
          <button class="dl" data-kind="audio" type="button">Unduh musik</button>
          <button class="dl" data-kind="image" type="button">Unduh foto</button>
        </div>
      </div>
    </div>

    <p class="hint">Gunakan hanya konten yang boleh kamu simpan.</p>
  </section>
</main>

<script>
var $ = function(id){ return document.getElementById(id); };
var sekarang = '';
function pesan(t, c){ $('status').textContent = t; $('status').className = c || ''; }
function durasi(s){ if(!s) return ''; var m = Math.floor(s/60), d = Math.round(s%60); return m + ':' + String(d).padStart(2,'0'); }

async function periksa(){
  var url = $('tautan').value.trim();
  if(!url){ pesan('Tempel tautan dulu.', 'err'); return; }
  $('periksa').disabled = true; $('hasil').classList.remove('show'); pesan('Memeriksa tautan...');
  try{
    var r = await fetch('/api/info?url=' + encodeURIComponent(url));
    var d = await r.json();
    if(!r.ok) throw new Error(d.error || 'Gagal membaca tautan.');
    sekarang = url;
    $('thumb').src = d.thumbnail || '';
    $('thumb').style.display = d.thumbnail ? 'block' : 'none';
    $('judul').textContent = d.title;
    $('oleh').textContent = [d.uploader, durasi(d.duration)].filter(Boolean).join(' - ');
    document.querySelector('[data-kind=video]').style.display = d.has_video ? '' : 'none';
    document.querySelector('[data-kind=audio]').style.display = d.has_audio ? '' : 'none';
    $('hasil').classList.add('show');
    pesan('Tautan valid. Pilih format unduhan.', 'ok');
  }catch(e){ pesan(e.message, 'err'); }
  $('periksa').disabled = false;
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

document.querySelectorAll('.dl').forEach(function(b){
  b.onclick = async function(){
    b.disabled = true; pesan('Menyiapkan file...');
    try{
      var r = await fetch('/api/download?kind=' + b.dataset.kind + '&url=' + encodeURIComponent(sekarang));
      if(!r.ok){ var d = await r.json(); throw new Error(d.error || 'Unduhan gagal.'); }
      var blob = await r.blob();
      var cd = r.headers.get('Content-Disposition') || '';
      var m = cd.match(/filename\*=UTF-8''([^;]+)/i) || cd.match(/filename="?([^";]+)"?/i);
      var nama = m ? decodeURIComponent(m[1]) : 'unduhan';
      var a = document.createElement('a');
      a.href = URL.createObjectURL(blob); a.download = nama;
      document.body.appendChild(a); a.click(); a.remove();
      pesan('Selesai. File tersimpan.', 'ok');
    }catch(e){ pesan(e.message, 'err'); }
    b.disabled = false;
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
