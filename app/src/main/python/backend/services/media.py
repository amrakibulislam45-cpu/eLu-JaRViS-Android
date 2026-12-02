"""
Camera, Image & Video intelligence.

- Image analysis / object recognition / Q&A / comparison / translation: AI vision model
  (Gemini FREE or Groq FREE vision).
- OCR (text recognition) offline: Tesseract (`pkg install tesseract`), falls back to AI vision.
- Image enhancement: Pillow (auto-contrast, sharpen, denoise, brightness).
- AI image generation: Pollinations.ai (FREE, no key).
- Video: FFmpeg (`pkg install ffmpeg`) extracts key frames + audio; frames go to the
  vision model and audio to Whisper speech-to-text, then the AI writes a summary.
"""
import base64
import json
import mimetypes
import re
import shutil
import subprocess
import tempfile
import time
import urllib.parse
from pathlib import Path

import requests

from .. import config
from . import llm


class MediaError(Exception):
    pass


def _mime(path: Path):
    return mimetypes.guess_type(str(path))[0] or "image/jpeg"


def analyze_image(path: Path, question: str = None, mode: str = "describe") -> str:
    path = Path(path)
    prompts = {
        "describe": "এই ছবিটি বিস্তারিত বিশ্লেষণ করুন: কী কী বস্তু আছে, কোথায় আছে (বাম/ডান/উপর/নিচ/মাঝখানে), "
                    "রং, পরিবেশ, মানুষ থাকলে তারা কী করছে, এবং কোনো লেখা থাকলে তা লিখুন। বাংলায় উত্তর দিন।",
        "objects": "ছবির সব বস্তুর তালিকা দিন। প্রতিটির জন্য: নাম, আনুমানিক অবস্থান (top-left, center, ইত্যাদি), "
                   "এবং আত্মবিশ্বাস (high/medium/low)। শুধু JSON array দিন: "
                   "[{\"name\":\"...\",\"position\":\"...\",\"confidence\":\"...\"}]",
        "ocr": "ছবিতে থাকা সমস্ত লেখা হুবহু লিখুন, লাইন অনুযায়ী। অন্য কিছু লিখবেন না।",
        "document": "এটি একটি ডকুমেন্ট স্ক্যান। সমস্ত লেখা সঠিক ফরম্যাটে বের করুন, তারপর ৩-৫ লাইনে সারসংক্ষেপ দিন।",
        "translate": "ছবিতে থাকা লেখাগুলো বের করুন এবং বাংলায় অনুবাদ করুন (বাংলা হলে ইংরেজিতে)। "
                     "ফরম্যাট: মূল লেখা -> অনুবাদ",
        "report": "এই ছবির একটি পূর্ণাঙ্গ বিশ্লেষণ রিপোর্ট তৈরি করুন (শিরোনাম, মূল বিষয়বস্তু, বস্তুসমূহ ও অবস্থান, "
                  "লেখা, গুণমান/আলো, সম্ভাব্য প্রসঙ্গ, পরামর্শ)। বাংলায় markdown-এ।",
        "edit_tips": "এই ছবিটি আরও সুন্দর করতে কী কী এডিট করা উচিত (brightness, crop, color, ইত্যাদি) "
                     "নির্দিষ্ট মান সহ পরামর্শ দিন। বাংলায়।",
    }
    prompt = question or prompts.get(mode, prompts["describe"])
    return llm.vision(prompt, path.read_bytes(), _mime(path))


def compare_images(path1: Path, path2: Path, question: str = None) -> str:
    imgs = []
    for p in (path1, path2):
        p = Path(p)
        imgs.append((_mime(p), base64.b64encode(p.read_bytes()).decode()))
    prompt = question or "এই দুটি ছবির মধ্যে মিল ও পার্থক্যগুলো বিস্তারিত তুলনা করুন। বাংলায় উত্তর দিন।"
    text, _ = llm.chat([{"role": "user", "content": prompt}], images=imgs, temperature=0.3)
    return text


def ocr(path: Path, lang: str = "eng+ben") -> dict:
    path = Path(path)
    if shutil.which("tesseract"):
        langs = lang
        try:
            avail = subprocess.run(["tesseract", "--list-langs"], capture_output=True, text=True, timeout=20).stdout
            ok = [l for l in lang.split("+") if l in avail.split()]
            langs = "+".join(ok) or "eng"
        except Exception:
            pass
        p = subprocess.run(["tesseract", str(path), "stdout", "-l", langs], capture_output=True, text=True, timeout=120)
        text = p.stdout.strip()
        if text:
            return {"engine": f"tesseract ({langs})", "text": text}
    try:
        return {"engine": "ai-vision", "text": analyze_image(path, mode="ocr")}
    except llm.LLMError as e:
        raise MediaError("এই standalone APK-তে offline Tesseract নেই; AI Vision-এর জন্য Gemini বা compatible vision provider key দিন। " + str(e))


def enhance(path: Path, ops: list) -> Path:
    try:
        from PIL import Image, ImageEnhance, ImageFilter, ImageOps
    except ImportError:
        raise MediaError("এই build-এ Pillow package পাওয়া যায়নি; app package পুনরায় build করুন")
    img = Image.open(path)
    img = ImageOps.exif_transpose(img).convert("RGB")
    for op in ops:
        name, _, val = op.partition(":")
        v = float(val) if val else None
        if name == "autocontrast":
            img = ImageOps.autocontrast(img, cutoff=1)
        elif name == "sharpen":
            img = img.filter(ImageFilter.UnsharpMask(radius=2, percent=int(v or 120)))
        elif name == "denoise":
            img = img.filter(ImageFilter.MedianFilter(3))
        elif name == "brightness":
            img = ImageEnhance.Brightness(img).enhance(v or 1.2)
        elif name == "contrast":
            img = ImageEnhance.Contrast(img).enhance(v or 1.2)
        elif name == "color":
            img = ImageEnhance.Color(img).enhance(v or 1.3)
        elif name == "grayscale":
            img = ImageOps.grayscale(img).convert("RGB")
        elif name == "rotate":
            img = img.rotate(-(v or 90), expand=True)
        elif name == "resize":
            w = int(v or 1080)
            img = img.resize((w, int(img.height * w / img.width)))
        elif name == "document":  # scanner look
            img = ImageOps.autocontrast(ImageOps.grayscale(img), cutoff=2).point(lambda x: 255 if x > 150 else x)
            img = img.convert("RGB")
    out = config.GENERATED_DIR / f"enhanced_{int(time.time())}.jpg"
    img.save(out, quality=92)
    return out


def generate_image(prompt: str, width: int = 768, height: int = 768, seed: int = None, model: str = "flux") -> Path:
    """FREE AI image generation via Pollinations.ai (needs internet)."""
    if not prompt.strip():
        raise MediaError("ছবির বর্ণনা দিন")
    seed = seed if seed is not None else int(time.time()) % 100000
    url = (f"https://image.pollinations.ai/prompt/{urllib.parse.quote(prompt)}"
           f"?width={width}&height={height}&seed={seed}&nologo=true&model={model}")
    try:
        r = requests.get(url, timeout=150)
    except requests.RequestException as e:
        raise MediaError(f"ইমেজ জেনারেশন সার্ভারে সংযোগ হয়নি: {e}")
    if r.status_code != 200 or not r.headers.get("content-type", "").startswith("image"):
        raise MediaError(f"ইমেজ তৈরি হয়নি (HTTP {r.status_code})")
    safe = re.sub(r"[^\w]+", "_", prompt)[:40]
    out = config.GENERATED_DIR / f"img_{safe}_{seed}.jpg"
    out.write_bytes(r.content)
    return out


# ---------------- Video ----------------
def _android_bridge():
    try:
        from java import jclass
        return jclass("com.elu.jarvis.AndroidBridge")
    except Exception as e:
        raise MediaError("Android video engine প্রস্তুত নয়: " + str(e))


def _ffmpeg():
    # Kept as a compatibility guard for optional encode/trim operations.
    if not shutil.which("ffmpeg"):
        raise MediaError("এই standalone সংস্করণে FFmpeg command-line encoder bundled নয়। ভিডিও বিশ্লেষণে Android MediaMetadataRetriever ব্যবহার করা হয়।")


def video_duration(path: Path) -> float:
    try:
        return float(_android_bridge().videoDurationMs(str(Path(path).resolve()))) / 1000.0
    except Exception as e:
        raise MediaError("ভিডিওর duration পড়া যায়নি: " + str(e))


def extract_frames(path: Path, count: int = 6) -> list:
    out_dir = Path(tempfile.mkdtemp(prefix="jarvis_frames_"))
    try:
        raw = str(_android_bridge().extractVideoFrames(str(Path(path).resolve()), max(1, min(12, int(count))), str(out_dir)))
        records = json.loads(raw)
        return [(float(item["time"]), Path(item["path"])) for item in records if Path(item["path"]).exists()]
    except Exception as e:
        raise MediaError("ভিডিও থেকে frame বের করা যায়নি: " + str(e))


def detect_scenes(path: Path, threshold: float = 0.35, limit: int = 12) -> list:
    # Lightweight scene sampling fallback; actual visual scene interpretation happens in AI vision.
    duration = video_duration(path)
    if duration <= 0:
        return []
    return [round(duration * i / max(1, min(limit, 6)), 2) for i in range(1, max(1, min(limit, 6)) + 1)]


def extract_audio(path: Path) -> Path:
    _ffmpeg()
    out = Path(tempfile.mkdtemp(prefix="jarvis_audio_")) / "audio.mp3"
    p = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", "16000",
                        "-b:a", "48k", str(out)], capture_output=True, text=True, timeout=900)
    if not out.exists():
        raise MediaError(p.stderr[:300] or "ভিডিও থেকে অডিও বের করা যায়নি")
    return out


def transcribe_media(path: Path) -> str:
    path = Path(path)
    if path.suffix.lower() in (".mp4", ".mkv", ".mov", ".avi", ".webm", ".3gp"):
        audio = extract_audio(path)
    else:
        audio = path
    data = audio.read_bytes()
    if len(data) > 24 * 1024 * 1024:
        raise MediaError("অডিও ২৪MB-এর বেশি। ছোট ভিডিও ব্যবহার করুন।")
    return llm.transcribe(data, audio.name)

def analyze_video(path: Path, question: str = None, frames: int = 6, with_audio: bool = True) -> dict:
    path = Path(path)
    dur = video_duration(path)
    shots = extract_frames(path, frames)
    if not shots:
        raise MediaError("ভিডিও থেকে ফ্রেম বের করা যায়নি")
    frame_notes = []
    for ts, f in shots:
        try:
            d = llm.vision("এই ভিডিও ফ্রেমে কী দেখা যাচ্ছে তা ১-২ বাক্যে বাংলায় বলুন।", f.read_bytes(), "image/jpeg")
        except llm.LLMError as e:
            d = f"(বিশ্লেষণ ব্যর্থ: {e})"
        frame_notes.append({"time": round(ts, 1), "description": d})
    transcript = ""
    if with_audio:
        try:
            transcript = transcribe_media(path)
        except (MediaError, llm.LLMError) as e:
            transcript = f"(অডিও ট্রান্সক্রিপ্ট পাওয়া যায়নি: {e})"
    timeline = "\n".join(f"[{n['time']}s] {n['description']}" for n in frame_notes)
    prompt = (f"একটি ভিডিওর ({dur:.0f} সেকেন্ড) ফ্রেম-ভিত্তিক বর্ণনা ও অডিও ট্রান্সক্রিপ্ট নিচে দেওয়া হলো।\n\n"
              f"ফ্রেম টাইমলাইন:\n{timeline}\n\nট্রান্সক্রিপ্ট:\n{transcript[:6000]}\n\n"
              + (f"ব্যবহারকারীর প্রশ্ন: {question}\nপ্রশ্নের উত্তর দিন।" if question else
                 "ভিডিওর সারসংক্ষেপ, গুরুত্বপূর্ণ দৃশ্য (সময়সহ) এবং মূল বার্তা বাংলায় লিখুন।"))
    summary = llm.ask(prompt)
    return {"duration": dur, "frames": frame_notes, "transcript": transcript, "summary": summary}


def trim_video(path: Path, start: float, end: float) -> Path:
    _ffmpeg()
    out = config.GENERATED_DIR / f"clip_{int(time.time())}{Path(path).suffix or '.mp4'}"
    p = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(start), "-to", str(end), "-i", str(path),
                        "-c", "copy", str(out)], capture_output=True, text=True, timeout=600)
    if not out.exists():
        raise MediaError(p.stderr[:300] or "trim failed")
    return out


def compress_video(path: Path, crf: int = 28) -> Path:
    _ffmpeg()
    out = config.GENERATED_DIR / f"compressed_{int(time.time())}.mp4"
    p = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(path), "-vcodec", "libx264", "-crf", str(crf),
                        "-preset", "veryfast", "-acodec", "aac", "-b:a", "96k", str(out)],
                       capture_output=True, text=True, timeout=1800)
    if not out.exists():
        raise MediaError(p.stderr[:300] or "compress failed")
    return out
