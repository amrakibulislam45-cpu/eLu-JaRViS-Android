"""Education & learning: AI tutor modes, quiz generation, grading, progress tracking."""
import json
import re
import time

from .. import database as db
from . import llm

TUTOR = ("You are a patient, friendly teacher inside eLu JaRViS. Explain step by step in simple Bangla "
         "(use English/Arabic terms where needed). For math show every step. Be accurate; if unsure, say so.")

MODES = {
    "explain": "বিষয়টি খুব সহজভাবে উদাহরণ দিয়ে ব্যাখ্যা করুন:",
    "math": "এই গণিত সমস্যাটি ধাপে ধাপে সমাধান করুন এবং শেষে উত্তর স্পষ্ট করে লিখুন:",
    "notes": "এই অধ্যায়/বিষয়ের জন্য পরীক্ষার উপযোগী সংক্ষিপ্ত নোট তৈরি করুন (মূল পয়েন্ট, সংজ্ঞা, সূত্র):",
    "summary": "এই বই/লেখার অধ্যায়ভিত্তিক সারসংক্ষেপ দিন:",
    "grammar": "এই বাক্য/লেখার ব্যাকরণ বিশ্লেষণ করুন, ভুল থাকলে সংশোধন করে কারণ ব্যাখ্যা করুন:",
    "translate": "নিচের লেখাটি অনুবাদ করুন (বাংলা হলে ইংরেজি ও আরবিতে, অন্যথায় বাংলায়) এবং উচ্চারণ বাংলা হরফে দিন:",
    "pronounce": "নিচের শব্দ/বাক্যের সঠিক উচ্চারণ বাংলা হরফে, IPA সহ এবং অর্থ দিন:",
    "check_answer": "নিচের প্রশ্ন ও শিক্ষার্থীর উত্তর পরীক্ষা করুন। ভুল কোথায়, সঠিক উত্তর কী, এবং নম্বর (১০-এর মধ্যে) দিন:",
    "routine": "নিচের তথ্য অনুযায়ী একটি বাস্তবসম্মত সাপ্তাহিক পড়ার রুটিন (সময়সহ টেবিল আকারে) তৈরি করুন:",
    "exercise": "এই বিষয়ে ৫টি অনুশীলনী প্রশ্ন দিন (সহজ থেকে কঠিন), শেষে উত্তরসহ:",
    "exam": "এই বিষয়ে পরীক্ষার প্রস্তুতির পরিকল্পনা, গুরুত্বপূর্ণ প্রশ্ন ও টিপস দিন:",
    "arabic": "আরবি শেখার শিক্ষক হিসেবে উত্তর দিন (আরবি লেখা, বাংলা উচ্চারণ ও অর্থসহ):",
    "english": "ইংরেজি শেখার শিক্ষক হিসেবে উত্তর দিন (উদাহরণ বাক্য ও বাংলা অর্থসহ):",
    "science": "বিজ্ঞানের শিক্ষক হিসেবে ব্যাখ্যা করুন (চিত্রের বর্ণনা, বাস্তব উদাহরণসহ):",
    "history": "ইতিহাসের শিক্ষক হিসেবে তথ্যভিত্তিক উত্তর দিন (সাল, ব্যক্তি, কারণ ও ফলাফলসহ):",
}


def tutor(mode: str, text: str) -> str:
    return llm.ask(f"{MODES.get(mode, MODES['explain'])}\n\n{text}", system=TUTOR, temperature=0.4)


def make_quiz(subject: str, topic: str, count: int = 5, level: str = "medium") -> dict:
    prompt = (f"Create {count} multiple-choice quiz questions in Bangla on subject '{subject}', topic '{topic}', "
              f"difficulty {level}. Reply ONLY with JSON: "
              '{"questions":[{"q":"...","options":["A","B","C","D"],"answer":0,"explain":"..."}]} '
              "where answer is the 0-based index of the correct option.")
    raw = llm.ask(prompt, system=TUTOR, temperature=0.5)
    m = re.search(r"\{.*\}", raw, re.S)
    if not m:
        raise ValueError("কুইজ তৈরি হয়নি, আবার চেষ্টা করুন")
    data = json.loads(m.group(0))
    qs = [q for q in data.get("questions", []) if isinstance(q.get("options"), list) and len(q["options"]) >= 2]
    return {"subject": subject, "topic": topic, "questions": qs}


def record_score(subject, topic, score, total):
    return db.execute("INSERT INTO learning(subject,topic,score,total,created_at) VALUES(?,?,?,?,?)",
                      (subject, topic, int(score), int(total), time.time()))


def progress():
    rows = db.query("SELECT subject, COUNT(*) attempts, SUM(score) s, SUM(total) t, MAX(created_at) last "
                    "FROM learning GROUP BY subject ORDER BY last DESC")
    for r in rows:
        r["percent"] = round((r["s"] or 0) / r["t"] * 100) if r["t"] else 0
    recent = db.query("SELECT * FROM learning ORDER BY id DESC LIMIT 20")
    return {"subjects": rows, "recent": recent}
