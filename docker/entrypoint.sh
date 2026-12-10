#!/usr/bin/env bash
# Запускает llama-server с моделью и HTTP-сервис репетитора на порту 8000.
set -euo pipefail

if [ ! -f "${MODEL_PATH}" ]; then
  if [ -n "${BASE_MODEL_PATH:-}" ] && [ -f "${BASE_MODEL_PATH}" ]; then
    echo "Нет ${MODEL_PATH} — запускаю базовую модель без дообучения (${BASE_MODEL_PATH})" >&2
    MODEL_PATH="${BASE_MODEL_PATH}"
  else
    echo "Нет модели ${MODEL_PATH}: положите GGUF-файл в models/model.gguf (см. README)" >&2
    exit 1
  fi
fi

LLAMA_BIN="${LLAMA_BIN:-/app/llama-server}"
command -v "${LLAMA_BIN}" >/dev/null 2>&1 || LLAMA_BIN="$(command -v llama-server)"

# Необязательно: зрение Qwen3.5-0.8B (проектор mmproj) для распознавания фото задачи в демо-странице.
# Если файла нет (как в официальной сборке жюри), сервер работает только с текстом — как в ТЗ.
MMPROJ_PATH="${MMPROJ_PATH:-/srv/tutor/models/mmproj.gguf}"
MMPROJ_ARGS=()
if [ -f "${MMPROJ_PATH}" ]; then
  echo "Найден ${MMPROJ_PATH}: включаю распознавание фото" >&2
  MMPROJ_ARGS=(--mmproj "${MMPROJ_PATH}" --image-max-tokens 512)
fi

"${LLAMA_BIN}" -m "${MODEL_PATH}" --host 127.0.0.1 --port 8081 \
  -t "${LLAMA_THREADS}" -c 4096 --log-disable "${MMPROJ_ARGS[@]}" &

# ждём, пока модель загрузится (лимит по ТЗ — 60 секунд)
for _ in $(seq 1 60); do
  curl -sf http://127.0.0.1:8081/health >/dev/null && break
  sleep 1
done

exec python3 -m uvicorn app.server:app --host 0.0.0.0 --port 8000
