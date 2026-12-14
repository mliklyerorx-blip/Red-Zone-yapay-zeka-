import json
import os
import re
import select
import shutil
import subprocess
import sys
import tempfile
import termios
import tty
import urllib.parse
import urllib.request
from gtts import gTTS
import wikipedia

sys.stdout.write("\033[40;37m")
sys.stdout.flush()

BEYIN_URL = os.environ.get("BEYIN_URL", "").strip().rstrip("/")
YEREL_DOSYA = os.path.expanduser("~/ortak_hafiza.json")
BUF = []


def parcalara_bol(t, limit=240):
    t = re.sub(r"\s+", " ", t).strip()
    out, i, n = [], 0, len(t)
    while i < n:
        if n - i <= limit:
            out.append(t[i:].strip())
            break
        j = t.rfind(" ", i, i + limit)
        if j <= i:
            j = i + limit
        out.append(t[i:j].strip())
        i = j
        while i < n and t[i] == " ":
            i += 1
    return [p for p in out if p]


def tam_siyah_ekran(metin):
    cols, rows = shutil.get_terminal_size((80, 24))
    sys.stdout.write("\033[40;37m\033[2J\033[H")
    for _ in range(rows):
        sys.stdout.write(" " * cols + "\n")
    sys.stdout.write("\033[H\n\n" + metin + "\033[40;37m")
    sys.stdout.flush()


def susarak_bekle(proc):
    global BUF
    if not sys.stdin.isatty():
        proc.wait()
        return False
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setcbreak(fd)
        while proc.poll() is None:
            if select.select([fd], [], [], 0.05)[0]:
                ch = os.read(fd, 32).decode("utf-8", "ignore").replace("\r", "").replace("\n", "")
                if ch:
                    BUF.append(ch)
                    proc.terminate()
                    return True
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)
    return False


def konus(t, dil="tr", beyin_modu=False):
    parcalar = parcalara_bol(t)
    if not beyin_modu:
        print("\nAI:", t, flush=True)
    for idx, parca in enumerate(parcalar, 1):
        if beyin_modu:
            tam_siyah_ekran(f"{idx}/{len(parcalar)}\n\n{parca}")
        mp3 = tempfile.mktemp(suffix=".mp3")
        try:
            gTTS(text=parca, lang=dil).save(mp3)
            p = subprocess.Popen(
                ["mpv", "--no-video", "--really-quiet", mp3],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            if susarak_bekle(p):
                if beyin_modu:
                    sys.stdout.write("\033[40;37m\033[2J\033[H")
                    sys.stdout.flush()
                return
        except Exception:
            pass
        finally:
            if os.path.exists(mp3):
                os.remove(mp3)
    if beyin_modu:
        sys.stdout.write("\033[40;37m\033[2J\033[H")
        sys.stdout.flush()


def girdi_al():
    global BUF
    sys.stdout.write("\nSen: ")
    sys.stdout.flush()
    if BUF:
        s = "".join(BUF)
        BUF = []
        sys.stdout.write(s)
        sys.stdout.flush()
        rest = input()
        return (s + rest).strip()
    return input().strip()


def yerel_yukle():
    if os.path.exists(YEREL_DOSYA):
        try:
            return json.load(open(YEREL_DOSYA, encoding="utf-8"))
        except Exception:
            pass
    return {}


def yerel_kaydet(d):
    json.dump(d, open(YEREL_DOSYA, "w", encoding="utf-8"), ensure_ascii=False, indent=2)


def bulut_hedef(anahtar):
    if not BEYIN_URL:
        return None
    if "firebaseio.com" in BEYIN_URL or "firebasedatabase.app" in BEYIN_URL:
        return f"{BEYIN_URL}/hafiza/{urllib.parse.quote(anahtar, safe='')}.json"
    return f"{BEYIN_URL}/hafiza/{urllib.parse.quote(anahtar, safe='')}"


def kafasina_ekle(soru, cevap):
    k = soru.strip().lower()
    v = cevap.strip()
    if not k or not v:
        return False
    d = yerel_yukle()
    d[k] = v
    yerel_kaydet(d)
    hedef = bulut_hedef(k)
    if hedef:
        try:
            req = urllib.request.Request(
                hedef,
                data=json.dumps(v).encode("utf-8"),
                method="PUT",
                headers={"Content-Type": "application/json"},
            )
            urllib.request.urlopen(req, timeout=6)
        except Exception:
            pass
    return True


def hafizadan_bul(soru):
    k = soru.strip().lower()
    hedef = bulut_hedef(k)
    if hedef:
        try:
            raw = urllib.request.urlopen(hedef, timeout=5).read().decode("utf-8").strip()
            if raw and raw != "null":
                val = json.loads(raw)
                if isinstance(val, str) and val:
                    d = yerel_yukle()
                    d[k] = val
                    yerel_kaydet(d)
                    return val
        except Exception:
            pass
    d = yerel_yukle()
    return d.get(k)


def ekleme_ayristir(metin):
    m = re.match(r"^kafas[ıi]na\s+ekle[:\s]+(.+?)\s*(?:->|=|\|)\s*(.+)$", metin, flags=re.IGNORECASE)
    if m:
        return m.group(1).strip(), m.group(2).strip()
    return None


def tam_metin_getir(konu, dil):
    wikipedia.set_lang(dil)
    try:
        return wikipedia.page(konu, auto_suggest=False).content
    except Exception:
        try:
            return wikipedia.summary(konu)
        except Exception:
            return None


konus("Ortak hafıza hazır kanka.", "tr", beyin_modu=False)
while True:
    try:
        g = girdi_al()
        if not g:
            continue
        if g.lower() in ["çıkış", "cikis", "q"]:
            break
        ek = ekleme_ayristir(g)
        if ek:
            s_kisa, c_kisa = ek
            kafasina_ekle(s_kisa, c_kisa)
            konus(f"Tamam kanka, {s_kisa} için cevabı kaydettim.", "tr", beyin_modu=False)
            continue
        dil = "ar" if re.search(r"[\u0600-\u06FF]", g) else "tr"
        kayitli = hafizadan_bul(g)
        if kayitli:
            konus(kayitli, dil, beyin_modu=False)
            continue
        icerik = tam_metin_getir(g, dil)
        if not icerik:
            konus("Bulamadım kanka." if dil == "tr" else "لم أجد شيئا.", dil, beyin_modu=False)
        else:
            konus(icerik, dil, beyin_modu=True)
    except (KeyboardInterrupt, EOFError):
        break
  
