"""HTTP-сервис репетитора: POST /tutor.

Запуск: uvicorn app.server:app --host 0.0.0.0 --port 8000
"""

import json
import os
import re
from pathlib import Path

import requests
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from app.tutor import Tutor

app = FastAPI(title="AI Tutor")
tutor = Tutor()
DEMO_PAGE = Path(__file__).resolve().parent / "static" / "index.html"
LLAMA_URL = os.getenv("LLAMA_URL", "http://127.0.0.1:8081")


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def demo_page():
    """Простая веб-страница для живого демо: форма → POST /tutor → ответ репетитора."""
    return DEMO_PAGE.read_text(encoding="utf-8")


class TutorRequest(BaseModel):
    id: str | int | None = None
    subject: str
    language: str
    task: str
    correct_answer: str
    student_answer: str


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/tutor")
def answer(req: TutorRequest):
    parsed, _ = tutor.answer(req.model_dump())
    if parsed is None:
        # формат сломан: возвращаем пустой ответ, проверка засчитает 0
        return {"diagnosis": "", "hint_steps": [], "check_question": ""}
    return parsed.to_dict()


# ---------------------------------------------------------------- демо: фото задачи

class OcrRequest(BaseModel):
    image: str               # data:image/jpeg;base64,...
    language: str = "ru"


OCR_PROMPT = {
    "ru": "Перепиши условие задачи с этого изображения дословно. Выведи только текст условия, без решения и без пояснений.",
    "kk": "Осы суреттегі есептің шартын сөзбе-сөз көшіріп жаз. Тек шарттың мәтінін шығар, шешімсіз және түсіндірмесіз.",
}


@app.post("/ocr", include_in_schema=False)
def ocr(req: OcrRequest):
    """Демо-функция: распознаёт условие задачи с фото тем же Qwen3.5-0.8B (его встроенным зрением).
    Работает, только если в образе есть models/mmproj.gguf; в API жюри не участвует."""
    if not req.image.startswith("data:image/"):
        raise HTTPException(400, "Ожидается изображение")
    prompt = OCR_PROMPT.get(req.language, OCR_PROMPT["ru"])
    try:
        resp = requests.post(LLAMA_URL + "/v1/chat/completions", timeout=120, json={
            "messages": [{"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": req.image}},
                {"type": "text", "text": prompt},
            ]}],
            "temperature": 0, "max_tokens": 600,
            "chat_template_kwargs": {"enable_thinking": False},
        })
    except requests.RequestException as e:
        raise HTTPException(503, "Модель недоступна, попробуйте ещё раз")
    if resp.status_code != 200:
        raise HTTPException(503, "Распознавание фото не включено: положите models/mmproj.gguf и пересоберите образ")
    msg = resp.json()["choices"][0]["message"]
    text = msg.get("content") or ""
    # Qwen3.5 иногда отвечает пустым блоком размышлений <think></think> — вырезаем его
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    text = text.replace("<think>", "").replace("</think>", "").strip()
    if not text:
        text = (msg.get("reasoning_content") or "").strip()
    text = re.sub(r"^```\w*\s*|\s*```$", "", text).strip()
    if len(text) < 5:
        raise HTTPException(422, "Не удалось прочитать условие. Сфотографируй одну задачу крупно, при хорошем свете")
    # дообученная модель может по привычке ответить JSON-ом репетитора — это не распознавание
    if text.startswith("{"):
        try:
            json.loads(text)
            raise HTTPException(422, "Не удалось распознать текст задачи, попробуйте сфотографировать крупнее")
        except json.JSONDecodeError:
            pass
    return {"text": text}
