# Доступи (перевірено 2026-10-07 17:34 UTC, `scripts/check_access.py`)

## Ключі в .env (лише наявність)

- GROQ_API_KEY: є
- GEMINI_API_KEY: є
- HF_TOKEN: є
- CEREBRAS_API_KEY: немає

## Сервіси

| Сервіс | HTTP | OK | Затримка, с | Нотатка |
|---|---|---|---|---|
| rule-book.org API | 200 | так | 0.57 | 12 results for 'catan' |
| cdn.1j1ju.com (PDF) | 206 | так | 0.33 | PDF header ok |
| HuggingFace (bge-m3) | 200 | так | 0.26 |  |
| HuggingFace token / Gemma licence | 200 | так | 0.27 | licence accepted |
| Groq /models | 200 | так | 0.26 | 11 models |
| Gemini /models | 200 | так | 0.19 | 45 generateContent models |

## Моделі groq (11)

`allam-2-7b`, `canopylabs/orpheus-arabic-saudi`, `canopylabs/orpheus-v1-english`, `meta-llama/llama-prompt-guard-2-22m`, `meta-llama/llama-prompt-guard-2-86m`, `openai/gpt-oss-120b`, `openai/gpt-oss-20b`, `openai/gpt-oss-safeguard-20b`, `qwen/qwen3.8-27b`, `whisper-large-v3`, `whisper-large-v3-turbo`

## Моделі gemini (45)

`antigravity-preview-05-2026`, `antigravity-preview-09-2026`, `antigravity-preview-latest`, `deep-research-max-preview-04-2026`, `deep-research-preview-04-2026`, `deep-research-pro-preview-12-2025`, `gemini-2.5-computer-use-preview-10-2025`, `gemini-2.5-flash`, `gemini-2.5-flash-image`, `gemini-2.5-flash-lite`, `gemini-2.5-flash-preview-tts`, `gemini-2.5-pro`, `gemini-2.5-pro-preview-tts`, `gemini-3-flash-preview`, `gemini-3-pro-image`, `gemini-3-pro-image-preview`, `gemini-3.1-flash-image`, `gemini-3.1-flash-image-preview`, `gemini-3.1-flash-lite`, `gemini-3.1-flash-lite-image`, `gemini-3.1-flash-lite-preview`, `gemini-3.1-flash-tts-preview`, `gemini-3.1-pro-preview`, `gemini-3.1-pro-preview-customtools`, `gemini-3.5-flash`, `gemini-3.5-flash-lite`, `gemini-3.5-transcribe`, `gemini-3.6-flash`, `gemini-3.7-flash`, `gemini-3.8-flash`, `gemini-3.8-flash-lite-tts`, `gemini-3.8-flash-tts`, `gemini-flash-latest`, `gemini-flash-lite-latest`, `gemini-nano-banana-2.1`, `gemini-omni-1.1-flash`, `gemini-omni-flash-preview`, `gemini-pro-latest`, `gemini-robotics-er-2-preview`, `gemma-4-26b-a4b-it`, `gemma-4-31b-it`, `lyria-3-clip-preview`, `lyria-3-pro-preview`, `lyria-3.5`, `nano-banana-pro-preview`
