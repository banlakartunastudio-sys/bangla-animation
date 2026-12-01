"""
বাংলা ২ডি অ্যানিমেশন ভিডিও মেকার (সম্পূর্ণ ফ্রি)

নতুন সুবিধা:
  - দৃশ্য বদল:   [দৃশ্য: নদী]
  - আবেগ:       রহিম (খুশি): কেমন আছো?    (খুশি / দুঃখী / রাগী / অবাক)
  - কথা বলার সময় মুখ, হাত ও শরীর নড়ে
"""
import asyncio
import math
import os
import re
import subprocess
import tempfile
import wave

import edge_tts
import numpy as np
import streamlit as st
from PIL import Image, ImageDraw, ImageFont

W, H, FPS, SR = 960, 540, 24, 16000
GAP_FRAMES = 6   # দুই সংলাপের মাঝের বিরতি
FADE_FRAMES = 8  # দৃশ্য বদলের ফেড

VOICES = {
    "মহিলা (বাংলাদেশ) - Nabanita": "bn-BD-NabanitaNeural",
    "পুরুষ (বাংলাদেশ) - Pradeep": "bn-BD-PradeepNeural",
    "মহিলা (ভারত) - Tanishaa": "bn-IN-TanishaaNeural",
    "পুরুষ (ভারত) - Bashkar": "bn-IN-BashkarNeural",
}
EMOTIONS = ["খুশি", "দুঃখী", "রাগী", "অবাক"]
DEFAULT_NAMES = ["রহিম", "করিম", "সালমা", "নুসরাত"]
COLORS = [(66, 135, 245), (240, 120, 60), (90, 180, 110), (200, 90, 170)]
SCENE_PALETTE = [(191, 227, 245), (255, 224, 178), (200, 230, 201), (209, 196, 233), (255, 205, 210)]

EXAMPLE = """[দৃশ্য: নদী]
রহিম (খুশি): আসসালামু আলাইকুম করিম, কেমন আছো?
করিম: আলহামদুলিল্লাহ ভালো আছি। তুমি কেমন আছো?
রহিম: আমিও ভালো। চলো আজ বাজারে যাই।
[দৃশ্য: বাজার]
করিম (অবাক): ওয়াও! আজ তো অনেক ভিড়!
রহিম (রাগী): এত ভিড় আমার ভালো লাগে না।
করিম (দুঃখী): ঠিক আছে, তাহলে বাড়ি ফিরে যাই।"""


# ---------------- ফন্ট ----------------
def find_font():
    try:
        p = subprocess.run(["fc-match", "-f", "%{file}", ":lang=bn"],
                           capture_output=True, text=True).stdout.strip()
        if p and os.path.exists(p):
            return p
    except Exception:
        pass
    for p in [
        "/usr/share/fonts/truetype/noto/NotoSansBengali-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansBengali[wdth,wght].ttf",
        "C:/Windows/Fonts/Nirmala.ttf",
    ]:
        if os.path.exists(p):
            return p
    return None


FONT_PATH = find_font()


def get_font(size):
    if not FONT_PATH:
        return ImageFont.load_default()
    try:
        return ImageFont.truetype(FONT_PATH, size, layout_engine=ImageFont.Layout.RAQM)
    except Exception:
        return ImageFont.truetype(FONT_PATH, size)


# ---------------- ক্যারেক্টার ছবি ----------------
def default_sprite(color, mouth_open, emotion=None, arm_up=False):
    """ছবি না দিলে ব্যবহারের জন্য সাধারণ কার্টুন ক্যারেক্টার"""
    s = Image.new("RGBA", (300, 420), (0, 0, 0, 0))
    d = ImageDraw.Draw(s)
    skin = (255, 150, 130) if emotion == "রাগী" else (255, 224, 189)
    # শরীর ও হাত
    d.rounded_rectangle((60, 200, 240, 410), radius=40, fill=color)
    d.line((70, 230, 30, 330), fill=color, width=34)  # বাম হাত
    if arm_up:
        d.line((230, 230, 275, 140), fill=color, width=34)
        d.ellipse((258, 112, 292, 146), fill=skin)
    else:
        d.line((230, 230, 270, 330), fill=color, width=34)
    # মাথা
    d.ellipse((50, 20, 250, 220), fill=skin, outline=(60, 40, 30), width=5)
    # চোখ ও ভুরু
    if emotion == "খুশি":
        for ex in (110, 190):
            d.arc((ex - 16, 100, ex + 16, 130), 200, 340, fill=(30, 30, 30), width=5)
    elif emotion == "অবাক":
        for ex in (110, 190):
            d.ellipse((ex - 18, 92, ex + 18, 134), fill="white", outline=(30, 30, 30), width=3)
            d.ellipse((ex - 7, 105, ex + 7, 121), fill=(30, 30, 30))
        for ex in (110, 190):
            d.line((ex - 20, 78, ex + 20, 78), fill=(60, 40, 30), width=5)
    else:
        for ex in (110, 190):
            d.ellipse((ex - 12, 100, ex + 12, 132), fill=(30, 30, 30))
    if emotion == "রাগী":
        d.line((85, 82, 125, 98), fill=(60, 40, 30), width=7)
        d.line((215, 82, 175, 98), fill=(60, 40, 30), width=7)
    elif emotion == "দুঃখী":
        d.line((85, 94, 125, 80), fill=(60, 40, 30), width=6)
        d.line((215, 94, 175, 80), fill=(60, 40, 30), width=6)
        d.ellipse((98, 136, 110, 160), fill=(120, 190, 240))  # চোখের জল
    # মুখ
    if mouth_open:
        d.ellipse((120, 150, 180, 200), fill=(120, 30, 40), outline=(60, 20, 20), width=3)
    elif emotion == "খুশি":
        d.arc((105, 135, 195, 195), 10, 170, fill=(60, 20, 20), width=6)
    elif emotion in ("দুঃখী", "রাগী"):
        d.arc((115, 165, 185, 205), 200, 340, fill=(60, 20, 20), width=6)
    elif emotion == "অবাক":
        d.ellipse((135, 155, 165, 190), fill=(120, 30, 40), outline=(60, 20, 20), width=3)
    else:
        d.arc((115, 140, 185, 185), 20, 160, fill=(60, 20, 20), width=5)
    return s


def fit_sprite(img, target_h):
    img = img.convert("RGBA")
    ratio = target_h / img.height
    return img.resize((max(1, int(img.width * ratio)), target_h), Image.LANCZOS)


def squash(img):
    """মুখ খোলা ছবি না থাকলে কথা বলার সময় একটু টানা ছবি"""
    return img.resize((int(img.width * 0.98), int(img.height * 1.04)), Image.LANCZOS)


def build_sprites(idx, closed_f, open_f, emo_files, target_h):
    """রিটার্ন: {আবেগ(বা None): {"closed": ছবি, "open": ছবি}}"""
    custom = closed_f is not None
    sets = {}
    if custom:
        c = fit_sprite(Image.open(closed_f), target_h)
        o = fit_sprite(Image.open(open_f), target_h) if open_f else squash(c)
    else:
        c = fit_sprite(default_sprite(COLORS[idx], False), target_h)
        o = fit_sprite(default_sprite(COLORS[idx], True, None, True), target_h)
    sets[None] = {"closed": c, "open": o}
    for e in EMOTIONS:
        f = emo_files.get(e)
        if f is not None:
            ec = fit_sprite(Image.open(f), target_h)
            sets[e] = {"closed": ec, "open": squash(ec)}
        elif not custom:
            sets[e] = {
                "closed": fit_sprite(default_sprite(COLORS[idx], False, e), target_h),
                "open": fit_sprite(default_sprite(COLORS[idx], True, e, True), target_h),
            }
        else:
            sets[e] = sets[None]
    return sets


# ---------------- ব্যাকগ্রাউন্ড ----------------
def make_bg(color):
    """আকাশ + মাটি সহ সাধারণ ব্যাকগ্রাউন্ড"""
    img = Image.new("RGBA", (W, H))
    d = ImageDraw.Draw(img)
    top = tuple(color)
    ground_y = int(H * 0.72)
    for y in range(ground_y):
        t = y / ground_y
        d.line((0, y, W, y), fill=tuple(int(c + (255 - c) * 0.5 * t) for c in top) + (255,))
    d.rectangle((0, ground_y, W, H), fill=(120, 170, 100, 255))
    d.rectangle((0, ground_y, W, ground_y + 6), fill=(90, 140, 75, 255))
    return img


def hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def pick_bg(name, backgrounds, counter):
    n = name.strip().lower()
    for key, img in backgrounds.items():
        if n in key.lower() or key.lower() in n:
            return img
    return make_bg(SCENE_PALETTE[counter % len(SCENE_PALETTE)])


# ---------------- সাবটাইটেল ----------------
def wrap(draw, text, font, max_w):
    lines, cur = [], ""
    for word in text.split():
        test = f"{cur} {word}".strip()
        if draw.textlength(test, font=font) <= max_w:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def subtitle_overlay(text):
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    font = get_font(34)
    lines = wrap(d, text, font, W - 100)[:3]
    box_h = 20 + 46 * len(lines)
    d.rectangle((0, H - box_h - 10, W, H), fill=(0, 0, 0, 150))
    y = H - box_h
    for line in lines:
        tw = d.textlength(line, font=font)
        d.text(((W - tw) / 2, y), line, font=font, fill=(255, 255, 255, 255))
        y += 46
    return ov


# ---------------- ভয়েস ----------------
async def _tts(text, voice, path):
    await edge_tts.Communicate(text, voice).save(path)


def synth(text, voice, tmp, i):
    mp3 = os.path.join(tmp, f"{i}.mp3")
    wav = os.path.join(tmp, f"{i}.wav")
    asyncio.run(_tts(text, voice, mp3))
    subprocess.run(["ffmpeg", "-y", "-i", mp3, "-ar", str(SR), "-ac", "1", wav],
                   check=True, capture_output=True)
    with wave.open(wav) as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)


def envelope(data, n):
    vals = []
    for f in range(n):
        seg = data[int(f * SR / FPS): int((f + 1) * SR / FPS)].astype(np.float32)
        vals.append(float(np.sqrt((seg ** 2).mean())) if len(seg) else 0.0)
    vals = np.array(vals)
    ref = np.percentile(vals, 90) if vals.max() > 0 else 1.0
    return np.clip(vals / (ref or 1.0), 0, 1)


# ---------------- স্ক্রিপ্ট পার্স ----------------
SCENE_RE = re.compile(r"^\[\s*(?:দৃশ্য|scene)\s*[:：]\s*(.+?)\s*\]$", re.IGNORECASE)
LINE_RE = re.compile(r"^(.+?)\s*(?:[\(（]\s*(.+?)\s*[\)）])?\s*[:：]\s*(.+)$")


def parse_script(text, chars):
    names = {c["name"].strip().lower(): i for i, c in enumerate(chars)}
    events = []
    for raw in text.splitlines():
        raw = raw.strip()
        if not raw:
            continue
        m = SCENE_RE.match(raw)
        if m:
            events.append({"type": "scene", "name": m.group(1)})
            continue
        m = LINE_RE.match(raw)
        if m and m.group(1).strip().lower() in names:
            emo = m.group(2).strip() if m.group(2) else None
            events.append({"type": "line", "spk": names[m.group(1).strip().lower()],
                           "emo": emo if emo in EMOTIONS else None, "text": m.group(3).strip()})
        else:
            events.append({"type": "line", "spk": None, "emo": None, "text": raw})  # বর্ণনাকারী
    return events


# ---------------- ভিডিও তৈরি ----------------
def generate(chars, events, backgrounds, default_bg, narrator_voice, progress):
    with tempfile.TemporaryDirectory() as tmp:
        segs, audio_parts = [], []
        cur_bg, prev_bg, scene_count, new_scene = default_bg, None, 0, False
        total_lines = max(1, sum(1 for e in events if e["type"] == "line"))
        li = 0
        for ev in events:
            if ev["type"] == "scene":
                prev_bg = cur_bg
                cur_bg = pick_bg(ev["name"], backgrounds, scene_count)
                scene_count += 1
                new_scene = True
                continue
            progress.progress(0.05 + 0.35 * li / total_lines, f"ভয়েস তৈরি হচ্ছে ({li + 1}/{total_lines})")
            li += 1
            voice = chars[ev["spk"]]["voice"] if ev["spk"] is not None else narrator_voice
            data = synth(ev["text"], voice, tmp, li)
            n = int(math.ceil(len(data) / SR * FPS)) + GAP_FRAMES
            padded = np.zeros(int(round(n * SR / FPS)), dtype=np.int16)
            padded[:len(data)] = data
            audio_parts.append(padded)
            segs.append({"spk": ev["spk"], "emo": ev["emo"], "n": n,
                         "env": envelope(data, n), "ov": subtitle_overlay(ev["text"]),
                         "bg": cur_bg, "fade_from": prev_bg if new_scene else None})
            new_scene = False

        wav_path = os.path.join(tmp, "all.wav")
        with wave.open(wav_path, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(np.concatenate(audio_parts).tobytes())

        out_path = os.path.join(tmp, "out.mp4")
        proc = subprocess.Popen(
            ["ffmpeg", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
             "-r", str(FPS), "-i", "-", "-i", wav_path, "-c:v", "libx264",
             "-pix_fmt", "yuv420p", "-preset", "veryfast", "-c:a", "aac", "-shortest", out_path],
            stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)

        k = len(chars)
        centers = [int(W * (i + 1) / (k + 1)) for i in range(k)]
        ybase = H - 110
        total = sum(s["n"] for s in segs)
        done = 0
        for seg in segs:
            for f in range(seg["n"]):
                if seg["fade_from"] is not None and f < FADE_FRAMES:
                    base = Image.blend(seg["fade_from"], seg["bg"], (f + 1) / FADE_FRAMES)
                else:
                    base = seg["bg"]
                frame = base.copy()
                tsec = done / FPS
                for idx, c in enumerate(chars):
                    if seg["spk"] == idx:
                        amp = float(seg["env"][f]) if f < len(seg["env"]) else 0.0
                        sp = c["sprites"].get(seg["emo"]) or c["sprites"][None]
                        spr = sp["open"] if amp > 0.3 else sp["closed"]
                        dy = -int(14 * amp)
                        dx = int(7 * amp * math.sin(tsec * 2 * math.pi * 1.5))
                    else:
                        spr = c["sprites"][None]["closed"]
                        dy = int(3 * math.sin((tsec + idx * 0.4) * 2 * math.pi * 0.8))
                        dx = 0
                    frame.paste(spr, (centers[idx] - spr.width // 2 + dx, ybase - spr.height + dy), spr)
                frame.alpha_composite(seg["ov"])
                proc.stdin.write(frame.convert("RGB").tobytes())
                done += 1
            progress.progress(0.4 + 0.6 * done / total, "ভিডিও রেন্ডার হচ্ছে...")
        proc.stdin.close()
        proc.wait()
        with open(out_path, "rb") as f:
            return f.read()


# ---------------- ওয়েব পেজ ----------------
def main():
    st.set_page_config(page_title="বাংলা ২ডি অ্যানিমেশন মেকার")
    st.title("বাংলা ২ডি অ্যানিমেশন মেকার")
    st.caption("সংলাপ লিখুন, ক্যারেক্টার বাংলা ভয়েসে কথা বলবে। সম্পূর্ণ ফ্রি।")

    n_chars = st.number_input("কয়টি ক্যারেক্টার?", 1, 4, 2)
    cfg = []
    for i in range(int(n_chars)):
        with st.expander(f"ক্যারেক্টার {i + 1}", expanded=(i == 0)):
            name = st.text_input("নাম", value=DEFAULT_NAMES[i], key=f"name{i}")
            vlabel = st.selectbox("ভয়েস", list(VOICES), index=i % len(VOICES), key=f"voice{i}")
            f_closed = st.file_uploader("ছবি: মুখ বন্ধ (PNG, স্বচ্ছ ব্যাকগ্রাউন্ড) - না দিলে ডিফল্ট ছবি",
                                        type=["png"], key=f"closed{i}")
            f_open = st.file_uploader("ছবি: মুখ খোলা (ঐচ্ছিক)", type=["png"], key=f"open{i}")
            emo_files = {}
            if st.checkbox("আবেগের ছবি দেব (ঐচ্ছিক)", key=f"emo_on{i}"):
                for e in EMOTIONS:
                    emo_files[e] = st.file_uploader(f"{e} (PNG)", type=["png"], key=f"emo_{e}{i}")
            cfg.append((name, VOICES[vlabel], f_closed, f_open, emo_files))

    narr_label = st.selectbox("বর্ণনাকারীর ভয়েস (নাম ছাড়া লাইনের জন্য)", list(VOICES))
    bg_files = st.file_uploader("দৃশ্যের ব্যাকগ্রাউন্ড ছবি (একাধিক দেওয়া যাবে)",
                                type=["png", "jpg", "jpeg"], accept_multiple_files=True)
    st.caption("ফাইলের নামই দৃশ্যের নাম। যেমন নদী.jpg দিলে [দৃশ্য: নদী] লিখলে ওই ছবি আসবে। "
               "ছবি না থাকলে নিজে থেকে রঙিন ব্যাকগ্রাউন্ড হবে।")
    bg_color = st.color_picker("শুরুর ব্যাকগ্রাউন্ডের রং", "#BFE3F5")

    st.subheader("কমেন্ট / সংলাপ")
    st.caption("লিখুন: নাম (আবেগ): সংলাপ।  আবেগ: খুশি, দুঃখী, রাগী, অবাক।  দৃশ্য বদলাতে: [দৃশ্য: নদী]")
    script = st.text_area("সংলাপ", value=EXAMPLE, height=260)

    if st.button("ভিডিও বানাও", type="primary"):
        target_h = int(H * 0.62)
        chars = []
        for i, (name, voice, f_closed, f_open, emo_files) in enumerate(cfg):
            chars.append({"name": name, "voice": voice,
                          "sprites": build_sprites(i, f_closed, f_open, emo_files, target_h)})

        backgrounds = {}
        for bf in bg_files or []:
            key = os.path.splitext(bf.name)[0]
            backgrounds[key] = Image.open(bf).convert("RGBA").resize((W, H))
        default_bg = make_bg(hex_to_rgb(bg_color))

        events = parse_script(script, chars)
        if sum(1 for e in events if e["type"] == "line") > 25:
            st.warning("প্রথম ২৫টি সংলাপ নেওয়া হয়েছে।")
            kept, cnt = [], 0
            for e in events:
                if e["type"] == "line":
                    cnt += 1
                    if cnt > 25:
                        break
                kept.append(e)
            events = kept
        if not any(e["type"] == "line" for e in events):
            st.error("কোনো সংলাপ পাওয়া যায়নি।")
            return
        bar = st.progress(0.0, "শুরু হচ্ছে...")
        try:
            video = generate(chars, events, backgrounds, default_bg, VOICES[narr_label], bar)
            bar.progress(1.0, "হয়ে গেছে!")
            st.video(video)
            st.download_button("ভিডিও ডাউনলোড", video, file_name="animation.mp4", mime="video/mp4")
        except Exception as e:
            st.error(f"সমস্যা হয়েছে: {e}")


if __name__ == "__main__":
    main()
