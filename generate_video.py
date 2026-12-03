import os
import time
import asyncio
import random
import re
import datetime
import requests
import google.generativeai as genai
import edge_tts
from moviepy import (
    ImageClip, AudioFileClip, TextClip, CompositeVideoClip,
    concatenate_videoclips, ColorClip, vfx
)
from PIL import Image, ImageDraw, ImageFont
import numpy as np

genai.configure(api_key=os.environ["GEMINI_API_KEY"])
PIXABAY_KEY = os.environ["PIXABAY_API_KEY"]
MODEL_NAME = "gemini-3.8-flash"
VOICE = "tr-TR-EmelNeural"
FORMAT = os.environ.get("FORMAT", "short").lower()

if FORMAT == "long":
    W, H = 1920, 1080
else:
    W, H = 1080, 1920

model = genai.GenerativeModel(MODEL_NAME)

FALLBACKS = [
    "Stop etmeden önce arabayı soğutmak gerekir mi?",
    "Kışın lastik basıncını düşürmek doğru mu?",
    "Motor yağının rengi ne zaman tehlikeli olur?",
    "İkinci el alırken km saati nasıl anlaşılır?",
    "Serviste gereksiz parça değişimi nasıl engellenir?",
    "Klimayı kapatmadan motoru stop etmek zararlı mı?",
    "Dizel arabayı kısa yolda kullanmak bozar mı?",
    "Turbo soğumadan stop etmek gerçekten zararlı mı?",
    "Yeni arabada ilk 1000 km özel kullanım gerekir mi?",
    "Fren balatası bitince hangi ses gelir?",
    "Egzozdan beyaz duman ne anlama gelir?",
    "Otomatik vites N'de gitmek yakıt savar mı?",
    "Yağ eklerken marka karıştırmak sorun olur mu?",
    "Cam suyu yerine deterjan kullanmak zararlı mı?",
    "Park halinde uzun süre kalmak arabaya zarar mı?",
]

def pick_fallback(topic=None):
    """Gemini bozulunca: konuyla uyumlu, somut, daha uzun yedek senaryo."""
    import random
    used = []
    if os.path.exists("used_topics.txt"):
        try:
            with open("used_topics.txt", "r", encoding="utf-8") as f:
                used = [x.strip().lower() for x in f if x.strip()]
        except Exception:
            used = []

    # Gelen konu varsa ve kullanılmamışsa onu kullan
    if topic and topic.strip() and topic.lower() not in used and len(topic.strip()) > 10:
        chosen = topic.strip()
    else:
        candidates = [t for t in FALLBACKS if t.lower() not in used]
        if not candidates:
            candidates = list(FALLBACKS)
        chosen = random.choice(candidates)

    script = (
        f"{chosen}\n"
        f"Kısa cevap: Bu işi bilmeden yapmak hem paranı hem arabayı yorar.\n"
        f"Asıl mesele çoğu zaman yanlış zamanlama, yanlış ürün veya gereksiz işlem.\n"
        f"Ne yapmalısın: önce sorunu netleştir, sonra sadece gerekeni yaptır.\n"
        f"Serviste 'şunu da değiştirelim' dediklerinde ikinci bir görüş al.\n"
        f"Arabana özel olmayan genel tavsiyeleri ezberleme; belirtilere bak.\n"
        f"Bu konuyu merak eden birine gönder, o da boşuna para basmasın."
    )
    return chosen, script
def clean_for_speech(text):
    text = re.sub(r'\bkm\b', 'kilometre', text, flags=re.IGNORECASE)
    text = re.sub(r'\bKM\b', 'kilometre', text)
    text = re.sub(r'(\d+)\s*bin\s*km', r'\1 bin kilometre', text, flags=re.IGNORECASE)
    text = text.replace("  ", " ")
    return text

def load_used_topics():
    used_file = "used_topics.txt"
    if os.path.exists(used_file):
        with open(used_file, "r", encoding="utf-8") as f:
            return [x.strip() for x in f.readlines() if x.strip()]
    return []

def save_used_topic(topic):
    used = load_used_topics()
    if topic not in used:
        used.append(topic)
    used = used[-40:]
    with open("used_topics.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(used))

def generate_topic():
    used = load_used_topics()
    used_lower = [u.lower() for u in used]
    used_text = "\n".join(used[-30:]) if used else "Yok"

    try:
        response = model.generate_content(f"""
Türkçe araba YouTube kanalı için YENİ bir konu başlığı yaz.

Kategori çeşitleri (dönüşümlü düşün, hep aynı tür olmasın):
1) Mit bozma (doğru mu / yanlış mı)
2) Almadan / ikinci el kontrol
3) Serviste dikkat / kazıklanma
4) Yakıt ve kullanım gerçeği
5) Kış veya yaz bakım
6) Arabadaki ses / arıza işareti
7) Yağ, fren, lastik, akü gerçekleri
8) Yeni sürücü hataları

Kurallar:
- Sadece araba ile ilgili
- Az bilinen veya yanlış bilinen bir nokta
- Genel laf olmasın
- Soru veya net iddia formatında tek satır
- Aşağıdaki kullanılmış konulara BENZEME:
{used_text}

Sadece tek satır konu yaz. Başka hiçbir şey yazma.
""")
        topic = response.text.strip().split("\n")[0].strip()
        # Daha önce kullanıldıysa veya çok kısaysa reddet
        if len(topic) > 15 and topic.lower() not in used_lower:
            # Benzer konu kontrolü (basit)
            similar = False
            for u in used_lower:
                if topic.lower() in u or u in topic.lower():
                    similar = True
                    break
            if not similar:
                print(f"Yeni konu üretildi: {topic}")
                return topic
    except Exception as e:
        print(f"Konu üretim hatası: {e}")

    backups = [
        "Stop etmeden önce arabayı soğutmak gerekir mi?",
        "Kışın lastik basıncını düşürmek doğru mu?",
        "Motor yağının rengi ne zaman tehlikeli olur?",
        "İkinci el alırken km saati nasıl anlaşılır?",
        "Serviste gereksiz parça değişimi nasıl engellenir?",
        "Klimayı kapatmadan motoru stop etmek zararlı mı?",
        "Dizel arabayı kısa yolda kullanmak bozar mı?",
        "Turbo soğumadan stop etmek gerçekten zararlı mı?",
        "Yeni arabada ilk 1000 km özel kullanım gerekir mi?",
        "Fren balatası bitince hangi ses gelir?",
        "Egzozdan beyaz duman ne anlama gelir?",
        "Otomatik vites N'de gitmek yakıt savar mı?",
        "Yağ eklerken marka karıştırmak sorun olur mu?",
        "Cam suyu yerine deterjan kullanmak zararlı mı?",
        "Park halinde uzun süre kalmak arabaya zarar mı?",
        "El frenini yokuşta bırakmak lastiği bozar mı?",
        "Benzin bitmeden depo doldurmak şart mı?",
        "Akü ömrünü uzatmak için ne yapılmalı?",
    ]
    available = [b for b in backups if b.lower() not in used_lower]
    if available:
        topic = random.choice(available)
        print(f"Yedek konu: {topic}")
        return topic

    # Hepsi kullanıldıysa yine de yeni bir şey üretmeye zorla
    topic = f"Araba mitleri özel konu {len(used)+1}"
    print(f"Zorunlu yeni konu: {topic}")
    return topic

def generate_script(topic):
    try:
        response = model.generate_content(f"""
Sen Türk YouTube kanalı "Arabadan Gerçekler" için samimi, net araba içerik yazarı sın.

Konu: {topic}

AMAÇ:
İzleyiciyi ilk 3 saniyede yakala, yanlış bilineni boz, somut ne yapması gerektiğini söyle.

ÜSLUP:
- Konuşur gibi, samimi, abartısız
- "Sana büyük bir sır vereyim" ZORUNLU DEĞİL — bazen kullan, çoğu zaman kullanma
- Her videoda aynı kalıba düşme
- Genel laf yok (vergi, sigorta, "kaliteli yağ koy" gibi herkesin bildiği boş cümleler)
- Somut, az bilinen ama herkesin anlayacağı bilgi
- "kilometre" yaz, "km" veya "kutu" deme

AKIŞ (esnek):
1) Dikkat çekici açılış (soru veya şaşırtıcı iddia)
2) Gerçek ne / neden böyle
3) Ne yapmalı (kısa, net)
4) Kapanış: konuya uygun gönder çağrısı (her seferinde "babana gönder" deme)

SÜRE:
- Shorts için yaklaşık 45-70 saniye konuşma metni
- Sadece konuşma metni yaz, başlık/etiket/açıklama yazma
""")
        text = response.text.strip()
        if text and len(text) > 180:
            bad = [
                "kaliteli yağ", "düzenli bakım", "iyi bakarsan", "uzun ömürlü",
                "bakım yaparsan", "özetle", "kısaca", "genel olarak", "herkes bilir",
                "vergi", "sigorta", "bakım önemli", "düzenli kontrol"
            ]
            if any(b in text.lower() for b in bad):
                print("Genel bilgi → yedek")
                _chosen, _fb = pick_fallback(topic)
            return clean_for_speech(_fb)
            print("Gemini senaryosu kullanılıyor")
            return clean_for_speech(text)
    except Exception as e:
        print(f"Gemini hatası: {e}")

    print("Yedek senaryo")
    _chosen, _fb = pick_fallback(topic)
            return clean_for_speech(_fb)

async def text_to_speech(text, output_file):
    clean = re.sub(r'\.\s+', ', ', text)
    clean = re.sub(r'\s+', ' ', clean).strip()
    communicate = edge_tts.Communicate(clean, VOICE, rate="+16%", pitch="-3Hz", volume="+25%")
    word_timings = []
    with open(output_file, "wb") as f:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                word_timings.append({
                    "text": chunk["text"],
                    "start": chunk["offset"] / 10_000_000,
                    "duration": max(chunk["duration"] / 10_000_000, 0.08)
                })
    print(f"Ses OK | {len(word_timings)} kelime")
    return word_timings

def is_valid_image(filepath):
    try:
        if not os.path.exists(filepath) or os.path.getsize(filepath) < 5000:
            return False
        with Image.open(filepath) as img:
            img.verify()
        with Image.open(filepath) as img:
            img.load()
            if img.width < 200 or img.height < 200:
                return False
        return True
    except Exception:
        return False

def create_background_music(duration, filename="music.mp3"):
    """Basit, telifsiz arka plan müziği üretir (indirme yok)."""
    try:
        import wave
        import struct
        import math

        sample_rate = 22050
        n_samples = int(duration * sample_rate)

        # Her seferinde biraz farklı notalar
        base_freqs = random.choice([
            [130.81, 164.81, 196.00, 246.94],   # C minör soft
            [146.83, 174.61, 220.00, 261.63],   # D soft
            [110.00, 146.83, 164.81, 220.00],   # A soft
        ])

        samples = []
        for i in range(n_samples):
            t = i / sample_rate
            # Yumuşak pad sesi
            val = 0.0
            for f in base_freqs:
                val += 0.08 * math.sin(2 * math.pi * f * t)
                val += 0.03 * math.sin(2 * math.pi * f * 1.5 * t)
            # Çok hafif fade in/out
            fade = min(1.0, t * 2, max(0.0, (duration - t) * 2))
            val *= fade
            # Klip
            val = max(-0.4, min(0.4, val))
            samples.append(int(val * 32767))

        with wave.open(filename, "w") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sample_rate)
            w.writeframes(struct.pack("<" + "h" * len(samples), *samples))

        print("Arka plan müziği üretildi")
        return filename
    except Exception as e:
        print(f"Müzik üretim hatası: {e}")
        return None

def download_sfx(keyword):
    """Kelimeye göre kısa ses efekti indirmeyi dener."""
    library = {
        "turbo": [
            "https://assets.mixkit.co/active_storage/sfx/2515/2515-preview.mp3",
        ],
        "motor": [
            "https://assets.mixkit.co/active_storage/sfx/2515/2515-preview.mp3",
        ],
        "elektrikli": [
            "https://assets.mixkit.co/active_storage/sfx/2568/2568-preview.mp3",
        ],
        "batarya": [
            "https://assets.mixkit.co/active_storage/sfx/2568/2568-preview.mp3",
        ],
        "kar": [
            "https://assets.mixkit.co/active_storage/sfx/1210/1210-preview.mp3",
        ],
        "kışın": [
            "https://assets.mixkit.co/active_storage/sfx/1210/1210-preview.mp3",
        ],
        "benzin": [
            "https://assets.mixkit.co/active_storage/sfx/2515/2515-preview.mp3",
        ],
    }
    urls = library.get(keyword, [])
    headers = {"User-Agent": "Mozilla/5.0"}
    for url in urls:
        try:
            r = requests.get(url, timeout=12, headers=headers)
            if r.status_code == 200 and len(r.content) > 3000:
                fname = f"sfx_{keyword}.mp3"
                with open(fname, "wb") as f:
                    f.write(r.content)
                print(f"SFX indirildi: {keyword}")
                return fname
        except Exception as e:
            print(f"SFX hatası ({keyword}): {e}")
    return None

def pick_sfx_for_script(script):
    """Script içinden uygun efekt anahtarlarını seç."""
    s = script.lower()
    keys = []
    if "turbo" in s:
        keys.append("turbo")
    if "elektrikli" in s or "batarya" in s:
        keys.append("elektrikli")
    if "kışın" in s or "kar" in s or "ısıt" in s:
        keys.append("kışın")
    if "motor" in s and "turbo" not in keys:
        keys.append("motor")
    if "benzin" in s or "oktan" in s:
        keys.append("benzin")
    return keys[:2]

def download_images(topic, count=16):
    images = []
    t = topic.lower()
    prefer_tag = None
    if "elektrikli" in t or "batarya" in t:
        queries = [
            "electric car exterior", "electric vehicle charging",
            "ev charging station car", "electric sedan side",
            "tesla car exterior", "modern electric car"
        ]
        prefer_tag = "electric"
    elif "dizel" in t or "partikül" in t:
        queries = ["diesel car exterior", "diesel sedan", "car engine bay diesel", "modern diesel car"]
    elif "otomatik" in t or "vites" in t or "şanzıman" in t:
        queries = ["automatic gear shifter car", "car gear lever", "automatic transmission car", "car interior console"]
    elif "turbo" in t:
        queries = ["car turbocharger", "turbo engine car", "turbocharger close up", "car engine turbo"]
    elif "bmw" in t:
        queries = ["BMW sedan exterior", "BMW 3 series", "BMW 5 series", "BMW car side"]
        prefer_tag = "bmw"
    elif "oktan" in t or "benzin" in t:
        queries = ["car at gas station", "fuel pump car", "petrol station car", "car refueling"]
    elif "yeni araba" in t or "sıfır" in t:
        queries = ["new car dealership", "new sedan car", "modern car exterior", "brand new car"]
    elif "kışın" in t or "isıtmadan" in t or "ısıt" in t or "kar" in t:
        queries = ["car in snow", "snow covered car", "car winter road", "sedan in snow"]
    else:
        queries = ["sedan car exterior", "modern car side view", "car on road", "automobile exterior"]

    exclude = [
        "people", "person", "man", "woman", "portrait", "child", "kid", "baby",
        "face", "human", "crowd", "group", "boy", "girl", "worker", "driver",
        "building", "architecture", "house", "skyscraper", "cityscape", "street",
        "cake", "toy", "miniature", "fondant", "dessert",
        "train", "railway", "locomotive", "metro", "subway", "tram",
        "airplane", "aircraft", "plane", "motorcycle", "bike",
        "gondola", "cable car", "ski lift", "cableway",
        "lamborghini", "ferrari", "porsche", "supercar",
        "lamp", "light", "bulb", "lighting", "chandelier", "lantern",
        "furniture", "room", "indoor", "interior design", "sofa", "chair",
        "table", "desk", "office", "kitchen", "bedroom", "living room"
    ]

    preferred = []
    others = []
    for q in queries:
        if len(preferred) + len(others) >= count * 4:
            break
        url = f"https://pixabay.com/api/?key={PIXABAY_KEY}&q={q.replace(' ', '+')}&image_type=photo&per_page=30&safesearch=true"
        try:
            r = requests.get(url, timeout=12)
            hits = r.json().get("hits", [])
            for hit in hits:
                tags = (hit.get("tags") or "").lower()
                if any(x in tags for x in exclude):
                    continue
                # Elektrikli konuda motor/engine fotoğrafı alma
                if prefer_tag == "electric":
                    if not any(x in tags for x in ["car", "auto", "vehicle", "sedan", "electric", "ev", "charging", "tesla"]):
                        continue
                    if any(x in tags for x in ["engine bay", "combustion", "v8", "diesel engine"]):
                        continue
                else:
                    if not any(x in tags for x in ["car", "auto", "vehicle", "sedan", "bmw", "engine", "motor", "wheel"]):
                        continue
                img_url = hit.get("largeImageURL") or hit.get("webformatURL")
                if not img_url:
                    continue
                if prefer_tag and prefer_tag in tags:
                    preferred.append(img_url)
                else:
                    others.append(img_url)
        except Exception as e:
            print(f"Görsel hatası ({q}): {e}")

    urls = preferred + others
    for img_url in urls:
        if len(images) >= count:
            break
        try:
            data = requests.get(img_url, timeout=12).content
            if len(data) < 5000:
                continue
            filename = f"img_{len(images)}.jpg"
            with open(filename, "wb") as f:
                f.write(data)
            if is_valid_image(filename):
                images.append(filename)
                print(f"Görsel {len(images)} OK")
            else:
                try:
                    os.remove(filename)
                except:
                    pass
        except Exception as e:
            print(f"İndirme hatası: {e}")
            continue

    if len(images) < 5:
        fallback_q = "BMW+car" if prefer_tag == "bmw" else ("car+snow" if "kışın" in t or "isıtmadan" in t else "sedan+car")
        url = f"https://pixabay.com/api/?key={PIXABAY_KEY}&q={fallback_q}&image_type=photo&per_page=40&safesearch=true"
        try:
            r = requests.get(url, timeout=12)
            for hit in r.json().get("hits", []):
                if len(images) >= count:
                    break
                tags = (hit.get("tags") or "").lower()
                if any(x in tags for x in exclude):
                    continue
                if not any(x in tags for x in ["car", "auto", "vehicle", "sedan", "bmw"]):
                    continue
                img_url = hit.get("largeImageURL") or hit.get("webformatURL")
                if not img_url:
                    continue
                try:
                    data = requests.get(img_url, timeout=10).content
                    if len(data) < 5000:
                        continue
                    filename = f"img_{len(images)}.jpg"
                    with open(filename, "wb") as f:
                        f.write(data)
                    if is_valid_image(filename):
                        images.append(filename)
                        print(f"Yedek görsel {len(images)} OK")
                    else:
                        try:
                            os.remove(filename)
                        except:
                            pass
                except:
                    continue
        except Exception as e:
            print(f"Yedek arama hatası: {e}")

    print(f"Toplam geçerli görsel: {len(images)}")
    return images

def make_clip(img_path, duration, move_type=0):
    bg = ColorClip(size=(W, H), color=(0, 0, 0)).with_duration(duration)
    clip = ImageClip(img_path)
    if clip.w / clip.h > W / H:
        clip = clip.resized(height=int(H * 1.12))
    else:
        clip = clip.resized(width=int(W * 1.12))
    clip = clip.with_duration(duration)
    if move_type == 0:
        def scale(t): return 1.0 + 0.05 * (t / max(duration, 0.1))
    elif move_type == 1:
        def scale(t): return 1.05 - 0.05 * (t / max(duration, 0.1))
    else:
        def scale(t): return 1.02 + 0.03 * (t / max(duration, 0.1))
    clip = clip.resized(scale)
    clip = clip.cropped(width=W, height=H, x_center=clip.w / 2, y_center=clip.h / 2)
    final = CompositeVideoClip([bg, clip.with_position("center")], size=(W, H))
    return final.with_duration(duration).resized((W, H))

def create_hook(topic, duration=5.5):
    t = topic.lower()
    if "bmw" in t and "200" in t:
        lines = ["BMW 200 BIN KM SONRA", "BOZULUR MU?"]
    elif "otomatik" in t:
        lines = ["OTOMATIK VITES", "BOZULUR MU?"]
    elif "dizel" in t:
        lines = ["DIZEL MOTOR", "DAHA DAYANIKLI MI?"]
    elif "elektrikli" in t or "batarya" in t:
        lines = ["ELEKTRIKLI ARABA", "BATARYASI BITER MI?"]
    elif "turbo" in t:
        lines = ["TURBO MOTOR", "DAHA CABUK BOZULUR MU?"]
    elif "oktan" in t or "benzin" in t:
        lines = ["YUKSEK OKTANLI BENZIN", "MOTORU TEMIZLER MI?"]
    elif "isıtmadan" in t or "kışın" in t:
        lines = ["KISIN ARABAYI", "ISITMADAN SURMEK ZARARLI MI?"]
    elif "yeni araba" in t:
        lines = ["YENI ARABA ALMAK", "DAHA KARLI MI?"]
    else:
        words = topic.split()
        lines = [" ".join(words[:3]).upper(), " ".join(words[3:6]).upper() + "?"]
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 46)
    dummy = Image.new("RGBA", (10, 10))
    d = ImageDraw.Draw(dummy)
    widths, heights = [], []
    for line in lines:
        bbox = d.textbbox((0, 0), line, font=font)
        widths.append(bbox[2] - bbox[0])
        heights.append(bbox[3] - bbox[1])
    tw = max(widths) + 50
    th = sum(heights) + 50
    img = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    y = 10
    for i, line in enumerate(lines):
        x = (tw - widths[i]) // 2
        for dx, dy in [(-3,-3),(-3,3),(3,-3),(3,3),(-3,0),(3,0),(0,-3),(0,3)]:
            draw.text((x+dx, y+dy), line, font=font, fill=(0, 0, 0, 255))
        draw.text((x, y), line, font=font, fill=(255, 255, 255, 255))
        y += heights[i] + 10
    arr = np.array(img)
    if FORMAT == "long":
        pos = ("center", 80)
    else:
        pos = (40, 280)
    return ImageClip(arr).with_duration(duration).with_position(pos)

def create_subtitles(script, total_duration, word_timings):
    sub_y = 820 if FORMAT == "long" else 980
    sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', script) if len(s.strip()) > 2]
    if not sentences:
        sentences = [script]
    clips = []
    if word_timings and len(word_timings) > 3:
        idx = 0
        for i, s in enumerate(sentences):
            n = max(len(s.split()), 1)
            if idx >= len(word_timings):
                start = clips[-1].start + clips[-1].duration if clips else 0
                dur = max(total_duration - start, 1.5)
            else:
                start = word_timings[idx]["start"]
                end_idx = min(idx + n - 1, len(word_timings) - 1)
                end = word_timings[end_idx]["start"] + word_timings[end_idx]["duration"]
                dur = max(end - start, 1.0)
                idx += n
            if i == len(sentences) - 1:
                dur = max(total_duration - start, 1.5)
            words = s.split()
            display = s if len(words) <= 6 else " ".join(words[:len(words)//2]) + "\n" + " ".join(words[len(words)//2:])
            txt = TextClip(
                text=display,
                font_size=26,
                color="white",
                stroke_color="black",
                stroke_width=5,
                method="caption",
                size=(780 if FORMAT != "long" else 1400, None),
                font="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
            )
            clips.append(txt.with_start(start).with_duration(dur).with_position(("center", sub_y)))
        return clips

    total_chars = sum(len(s) for s in sentences) or 1
    current = 0.0
    for i, s in enumerate(sentences):
        dur = max((len(s) / total_chars) * total_duration * 0.95, 1.2)
        if i == len(sentences) - 1:
            dur = max(total_duration - current, 1.5)
        words = s.split()
        display = s if len(words) <= 6 else " ".join(words[:len(words)//2]) + "\n" + " ".join(words[len(words)//2:])
        txt = TextClip(
            text=display,
            font_size=26,
            color="white",
            stroke_color="black",
            stroke_width=5,
            method="caption",
            size=(780 if FORMAT != "long" else 1400, None),
            font="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        )
        clips.append(txt.with_start(current).with_duration(dur).with_position(("center", sub_y)))
        current += dur
    return clips

def create_video(script, audio_file, images, topic, word_timings, output="video.mp4"):
    audio = AudioFileClip(audio_file)
    audio = audio.with_volume_scaled(1.6)
    duration = audio.duration
    print(f"Ses: {duration:.1f}s")
    
            # Arka plan müziği (kod içinde üretiliyor, indirme yok)
    music_path = create_background_music(duration)
    if music_path and os.path.exists(music_path):
        try:
            music = AudioFileClip(music_path).with_volume_scaled(0.16)
            from moviepy import CompositeAudioClip
            audio = CompositeAudioClip([audio, music])
            print("Arka plan müziği eklendi")
        except Exception as e:
            print(f"Müzik karıştırma hatası: {e}")

    valid_images = [img for img in images if is_valid_image(img)]
    if len(valid_images) < 3:
        print("Yeterli geçerli görsel yok!")
        return

    images = valid_images
    print(f"Kullanılacak görsel sayısı: {len(images)}")

    fade = 0.35
    n = max(12, min(len(images) * 2, int(duration / 1.8)))
    unique = list(dict.fromkeys(images))
    images = unique.copy()
    while len(images) < n:
        images.append(random.choice(unique))
    random.shuffle(images)
    images = images[:n]

    clip_dur = duration / n + fade
    img_clips = []
    for i in range(n):
        try:
            c = make_clip(images[i], clip_dur, i % 3)
            c = c.with_effects([vfx.CrossFadeIn(fade), vfx.CrossFadeOut(fade)])
            img_clips.append(c)
        except Exception as e:
            print(f"Clip hatası ({images[i]}): {e}")
            continue

    if not img_clips:
        print("Hiç clip oluşturulamadı!")
        return

    video = concatenate_videoclips(img_clips, method="compose", padding=-fade)
    video = video.with_duration(duration).resized((W, H))
    video = video.with_audio(audio)

    layers = [video, create_hook(topic, 5.5)] + create_subtitles(script, duration, word_timings)
    final = CompositeVideoClip(layers, size=(W, H)).with_duration(duration)
    final.write_videofile(output, fps=24, codec="libx264", audio_codec="aac", logger=None)
    print("Bitti")
    return output

def make_youtube_title(topic, script):
    # Basit, tıklanabilir başlık
    t = topic.strip()
    if not t.endswith("?"):
        t = t.rstrip(".") + "?"
    if len(t) > 90:
        t = t[:87] + "..."
    return t

def create_thumbnail(topic, out_path="thumbnail.jpg"):
    """1280x720 YouTube kapak: koyu zemin + büyük konu yazısı"""
    from PIL import Image, ImageDraw, ImageFont

    W, H = 1280, 720
    img = Image.new("RGB", (W, H), (12, 18, 32))
    draw = ImageDraw.Draw(img)

    # Turuncu şerit
    draw.rectangle([0, 0, W, 18], fill=(255, 120, 0))
    draw.rectangle([0, H - 18, W, H], fill=(255, 120, 0))

    # Font
    font_paths = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    font_big = None
    font_small = None
    for fp in font_paths:
        if os.path.exists(fp):
            try:
                font_big = ImageFont.truetype(fp, 64)
                font_small = ImageFont.truetype(fp, 36)
                break
            except Exception:
                pass
    if font_big is None:
        font_big = ImageFont.load_default()
        font_small = font_big

    # Başlık satırlara böl
    text = topic.strip()
    if len(text) > 70:
        text = text[:67] + "..."
    words = text.split()
    lines = []
    cur = ""
    for w in words:
        test = (cur + " " + w).strip()
        if len(test) <= 28:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    lines = lines[:4]

    # Dikey ortala
    line_h = 78
    total_h = len(lines) * line_h
    y = (H - total_h) // 2 - 20

    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font_big)
        tw = bbox[2] - bbox[0]
        x = (W - tw) // 2
        # gölge
        draw.text((x + 3, y + 3), line, font=font_big, fill=(0, 0, 0))
        draw.text((x, y), line, font=font_big, fill=(255, 255, 255))
        y += line_h

    # Alt marka
    brand = "ARABADAN GERÇEKLER"
    bbox = draw.textbbox((0, 0), brand, font=font_small)
    tw = bbox[2] - bbox[0]
    draw.text(((W - tw) // 2, H - 70), brand, font=font_small, fill=(255, 160, 60))

    img.save(out_path, quality=92)
    print(f"Kapak olusturuldu: {out_path}")
    return out_path

def upload_to_youtube(video_path, topic, script, is_short=True):
    """Videoyu YouTube'a yükler. Başarısız olursa hata basar, sistemi kırmaz."""
    try:
        from google.oauth2.credentials import Credentials
        from google.auth.transport.requests import Request
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload

        client_id = os.environ.get("YOUTUBE_CLIENT_ID")
        client_secret = os.environ.get("YOUTUBE_CLIENT_SECRET")
        refresh_token = os.environ.get("YOUTUBE_REFRESH_TOKEN")

        if not all([client_id, client_secret, refresh_token]):
            print("YouTube secret eksik, yükleme atlandı")
            return

        if not os.path.exists(video_path):
            print("Video dosyası yok, yükleme atlandı")
            return

        creds = Credentials(
            token=None,
            refresh_token=refresh_token,
            token_uri="https://oauth2.googleapis.com/token",
            client_id=client_id,
            client_secret=client_secret,
            scopes=["https://www.googleapis.com/auth/youtube.upload"]
        )
        creds.refresh(Request())

        youtube = build("youtube", "v3", credentials=creds)

        title = make_youtube_title(topic, script)
        description = (
            f"{script[:500]}\n\n"
            f"#araba #otomobil #arabadangercekler"
        )
        tags = ["araba", "otomobil", "araba bilgileri", "arabadan gerçekler"]

        body = {
            "snippet": {
                "title": title,
                "description": description,
                "tags": tags,
                "categoryId": "2"  # Autos & Vehicles
            },
            "status": {
                "privacyStatus": "public",  # istersen "private" veya "unlisted"
                "selfDeclaredMadeForKids": False
            }
        }

        if is_short:
            # Shorts için dikey video; YouTube genelde #Shorts ile tanır
            body["snippet"]["title"] = title[:90]
            if "#Shorts" not in body["snippet"]["description"]:
                body["snippet"]["description"] = "#Shorts\n\n" + body["snippet"]["description"]

        media = MediaFileUpload(video_path, mimetype="video/mp4", resumable=True)
        request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

        print("YouTube'a yükleniyor...")
        response = None
        while response is None:
            status, response = request.next_chunk()
            if status:
                print(f"Yükleme: {int(status.progress() * 100)}%")

        video_id = response.get("id")
        print(f"YouTube yükleme tamam: https://youtu.be/{video_id}")
        try:
            thumb_path = create_thumbnail(topic)
            if os.path.exists(thumb_path):
                youtube.thumbnails().set(
                    videoId=video_id,
                    media_body=MediaFileUpload(thumb_path, mimetype="image/jpeg")
                ).execute()
                print("Kapak yuklendi")
        except Exception as te:
            print(f"Kapak yukleme hatasi: {te}")
        return video_id
    except Exception as e:
        print(f"YouTube yükleme hatası: {e}")
        return None

def main():
    topic = generate_topic()
    print(f"Konu: {topic}")
    print("1. Senaryo...")
    script = generate_script(topic)

        # Yedek senaryo ilk satırda farklı konu yazdıysa başlığı ona çek
        _first = script.strip().split("\n")[0].strip()
        if len(_first) > 15 and _first.lower() != topic.lower():
            print(f"Konu senkron: {topic} -> {_first}")
            topic = _first

        save_used_topic(topic)
    print("2. Ses...")
    word_timings = asyncio.run(text_to_speech(script, "ses.mp3"))
    print("3. Görsel...")
    images = download_images(topic, 16)
    if len(images) < 3:
        print("Görsel yetersiz")
        return
    print("4. Video...")
    create_video(script, "ses.mp3", images, topic, word_timings)
    is_short = FORMAT != "long"
    upload_to_youtube("video.mp4", topic, script, is_short=is_short)

if __name__ == "__main__":
    main()
