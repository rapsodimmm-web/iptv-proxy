from flask import Flask, request, Response
import requests as standart_req
import base64
from urllib.parse import urljoin
import time
import urllib3
import re
from curl_cffi import requests as curl_requests

urllib3.disable_warnings()

app = Flask(__name__)

CACHE = {}
CACHE_SURESI = 3600 # 1 Saat

def guncel_sifreyi_cal(hedef_url):
    print(f"[RÖNTGEN-BOT] Hızlı Matematiksel Çözücü Başlatılıyor: '{hedef_url}'")
    try:
        r1 = curl_requests.get(hedef_url, impersonate='chrome116', verify=False, timeout=10)
        
        # 1. Iframe Bul
        ifr_match = re.search(r'<iframe[^>]*data-src=["\']([^"\']+)["\']', r1.text)
        if not ifr_match:
            print("[X] Ana sayfada Iframe (Gömülü Video) bulunamadı!")
            return None
            
        ifr_url = ifr_match.group(1)
        if ifr_url.startswith('//'):
            ifr_url = 'https:' + ifr_url
            
        print(f"[-] Video Kaynağı Çözüldü: {ifr_url}")
        
        # 2. Iframe İçine Gir ve Slug (Video Kimliği) Çıkar
        r2 = curl_requests.get(ifr_url, impersonate='chrome116', headers={'Referer': hedef_url}, verify=False, timeout=10)
        img_match = re.search(r'img/([a-zA-Z0-9_-]+)\.jpg', r2.text)
        
        if not img_match:
            print("[X] Video kaynağında Slug (Afiş Kimliği) bulunamadı!")
            return None
            
        slug = img_match.group(1)
        print(f"[-] Şifre Kombinasyonu Üretildi: {slug}")
        
        # 3. Tüm Sunuculara Sızma Testi (Brute-Force)
        servers = [f"srv{i}.cdnimages74.shop" for i in range(1, 15)] + [f"hls{i}.playmix.uno" for i in range(1, 15)]
        
        # En çok kullanılanlara öncelik verelim
        servers.insert(0, "srv10.cdnimages74.shop")
        servers.insert(0, "srv11.cdnimages74.shop")
        servers.insert(0, "hls8.playmix.uno")
        
        print("[-] Şifre Kombinasyonu Deneniyor. (Bu işlem 3-10 saniye sürebilir)...")
        
        for srv in servers:
            if "playmix" in srv:
                test_url = f"https://{srv}/hls/{slug}.mp4/master.txt"
            else:
                test_url = f"https://{srv}/hls/{slug}.mp4/txt/master.txt"
                
            try:
                # Referer çok önemli! (Yasaklanmamak için Iframe Orijinini vermeliyiz, ana siteyi değil!)
                base_ifr_url = "https://hdfilmcehennemi.mobi/"
                r3 = curl_requests.get(test_url, impersonate='chrome116', headers={'Referer': base_ifr_url}, verify=False, timeout=1.5)
                if r3.status_code == 200:
                    print(f"[!] MÜKEMMEL EŞLEŞME: {test_url}")
                    return test_url
            except:
                continue
                
        print("[X] Hiçbir M3U8 sunucusu yanıt vermedi!")
        return None

    except Exception as e:
        print(f"[KRİTİK HATA] Çözücü motor çöktü: {e}")
        return None

@app.route("/play")
def play():
    """ 
    IPTV Paneliniz buraya bağlanır!
    Kullanımı: http://vds-ip:5000/play?url=https://www.hdfilmcehennemi.nl/war-machine-1/
    """
    hedef_site = request.args.get("url")
    if not hedef_site:
        return "Lütfen 'url=' parametresi ile bir film sitesi girin.", 400
        
    su_an = time.time()
    kimlik_referer = "https://hdfilmcehennemi.mobi/" # İlla Iframe Orijini Olmalı!
    
    if hedef_site in CACHE and (su_an - CACHE[hedef_site]['zaman']) < CACHE_SURESI:
        ana_m3u8 = CACHE[hedef_site]['m3u8_link']
        print("[CACHE] Hafızadaki taze şifre kullanılıyor...")
    else:
        ana_m3u8 = guncel_sifreyi_cal(hedef_site)
        if not ana_m3u8:
            return "Video kaynağı bulunamadı veya site erişimi reddetti.", 404
            
        CACHE[hedef_site] = {
            'm3u8_link': ana_m3u8,
            'zaman': su_an
        }
    
    headers = {"Referer": kimlik_referer, "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    try:
        r = standart_req.get(ana_m3u8, headers=headers, verify=False)
        r.raise_for_status()
    except Exception as e:
        # Eğer standart requests başarısız olursa curl_cffi ile dene
        try:
            r = curl_requests.get(ana_m3u8, impersonate='chrome116', headers=headers, verify=False)
            r.raise_for_status()
        except Exception as e2:
            return f"Ana yayın indirilemedi (Bozuk CDN Sertifikası veya Kırık Link): {e} | {e2}", 500
        
    m3u8_icerik = r.text
    
    # URL REWRITING - TÜNEL
    yeni_satirlar = []
    for satir in m3u8_icerik.splitlines():
        satir = satir.strip()
        if not satir:
            continue
            
        if satir.startswith("#"):
            yeni_satirlar.append(satir)
        else:
            orijinal_ts_url = urljoin(ana_m3u8, satir)
            b64_ts = base64.b64encode(orijinal_ts_url.encode('utf-8')).decode('utf-8')
            b64_referer = base64.b64encode(kimlik_referer.encode('utf-8')).decode('utf-8')
            bizim_araci_url = f"/chunk?b64_url={b64_ts}&b64_ref={b64_referer}"
            yeni_satirlar.append(bizim_araci_url)
            
    islenmis_m3u8 = "\n".join(yeni_satirlar)
    return Response(islenmis_m3u8, mimetype="application/vnd.apple.mpegurl")

@app.route("/chunk")
def chunk():
    """ Tepeleme Proxy Stream """
    b64_url = request.args.get("b64_url")
    b64_ref = request.args.get("b64_ref")
    
    if not b64_url:
        return "Bozuk istek", 400
        
    gercek_url = base64.b64decode(b64_url).decode('utf-8')
    gercek_ref = base64.b64decode(b64_ref).decode('utf-8') if b64_ref else ""
    
    headers = {"Referer": gercek_ref, "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    
    try:
        r = standart_req.get(gercek_url, headers=headers, stream=True, verify=False)
    except:
        r = curl_requests.get(gercek_url, impersonate='chrome116', headers=headers, stream=True, verify=False)
    
    if gercek_url.endswith(".m3u8") or gercek_url.endswith("master.txt") or r.headers.get("Content-Type", "").startswith("application/vnd.apple"):
        m3u8_icerik = r.text
        yeni_satirlar = []
        for satir in m3u8_icerik.splitlines():
            satir = satir.strip()
            if not satir or satir.startswith("#"):
                yeni_satirlar.append(satir)
            else:
                orijinal_ts_url = urljoin(gercek_url, satir)
                b_url = base64.b64encode(orijinal_ts_url.encode('utf-8')).decode('utf-8')
                b_ref = base64.b64encode(gercek_ref.encode('utf-8')).decode('utf-8')
                yeni_satirlar.append(f"/chunk?b64_url={b_url}&b64_ref={b_ref}")
                
        islenmis_m3u8 = "\n".join(yeni_satirlar)
        return Response(islenmis_m3u8, mimetype="application/vnd.apple.mpegurl")
    else:
        return Response(r.iter_content(chunk_size=1024*1024), content_type=r.headers.get('Content-Type'))

if __name__ == "__main__":
    print("==================================================")
    print("  [IPTV KUSURSUZ GÜDÜMLÜ RESTREAMER MODEL V4]")
    print("  Sistem Adresi: http://127.0.0.1:5000")
    print("==================================================")
    app.run(host="0.0.0.0", port=5000, threaded=True)
