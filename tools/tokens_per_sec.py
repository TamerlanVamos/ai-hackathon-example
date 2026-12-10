"""Скорость генерации в токенах в секунду — так, как её меряет жюри (ТЗ, «Оптимизация модели»):
токены ответа (токенизатор той же модели) / время ответа, итог — медиана по записям.

Запускать внутри работающего контейнера (там доступны и сервис :8000, и llama-server :8081):
    docker cp data/check.csv <id>:/tmp/check.csv
    docker cp tools/tokens_per_sec.py <id>:/tmp/tps.py
    docker exec <id> python3 /tmp/tps.py /tmp/check.csv [limit]
"""
import csv
import json
import statistics
import sys
import time

import requests

SERVICE = "http://127.0.0.1:8000/tutor"
TOKENIZE = "http://127.0.0.1:8081/tokenize"
FIELDS = ("id", "subject", "language", "task", "correct_answer", "student_answer")


def main() -> None:
    path = sys.argv[1] if len(sys.argv) > 1 else "/tmp/check.csv"
    limit = int(sys.argv[2]) if len(sys.argv) > 2 else None
    with open(path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))[:limit]

    speeds, tokens_all, times = [], [], []
    for i, row in enumerate(rows, 1):
        start = time.perf_counter()
        resp = requests.post(SERVICE, json={k: row[k] for k in FIELDS}, timeout=60)
        elapsed = time.perf_counter() - start
        raw = json.dumps(resp.json(), ensure_ascii=False)
        n_tok = len(requests.post(TOKENIZE, json={"content": raw}, timeout=30).json()["tokens"])
        speeds.append(n_tok / elapsed)
        tokens_all.append(n_tok)
        times.append(elapsed)
        if i % 10 == 0 or i == len(rows):
            print(f"  ...{i}/{len(rows)}", flush=True)

    print()
    print(f"records:              {len(rows)}")
    print(f"tokens per answer:    {statistics.mean(tokens_all):.0f} (avg)")
    print(f"time per answer:      {statistics.mean(times):.2f} s (avg)")
    print(f"TOKENS/S (median):    {statistics.median(speeds):.1f}")
    print(f"tokens/s (avg):       {statistics.mean(speeds):.1f}")


if __name__ == "__main__":
    main()
