# Gemini: моделі, доступні ключу (T4.6, 2026-10-08)

Джерело: GET /v1beta/models (запит до API, токени не витрачались). Усього моделей: 62, з generateContent: 45. Ліміти RPM/TPM/RPD цей список НЕ містить (див. limits.md, розділ T4.6).

| name | displayName | supportedMethods | inputTokenLimit | outputTokenLimit | thinking |
|---|---|---|---|---|---|
| antigravity-preview-05-2026 | Antigravity Agent Preview | generateContent,countTokens | 1048576 | 65536 | None |
| antigravity-preview-09-2026 | Antigravity Agent Preview | generateContent,countTokens | 1048576 | 65536 | None |
| antigravity-preview-latest | Antigravity Agent Preview Latest | generateContent,countTokens | 1048576 | 65536 | None |
| deep-research-max-preview-04-2026 | Deep Research Max Preview (Apr-21-2026) | generateContent,countTokens | 131072 | 65536 | True |
| deep-research-preview-04-2026 | Deep Research Preview (Apr-21-2026) | generateContent,countTokens | 131072 | 65536 | True |
| deep-research-pro-preview-12-2025 | Deep Research Pro Preview (Dec-12-2025) | generateContent,countTokens | 131072 | 65536 | True |
| gemini-2.5-computer-use-preview-10-2025 | Gemini 2.5 Computer Use Preview 10-2025 | generateContent,countTokens | 131072 | 65536 | True |
| gemini-2.5-flash | Gemini 2.5 Flash | generateContent,countTokens,createCachedContent,batchGenerateContent | 1048576 | 65536 | True |
| gemini-2.5-flash-image | Nano Banana | generateContent,countTokens,batchGenerateContent | 32768 | 32768 | None |
| gemini-2.5-flash-lite | Gemini 2.5 Flash-Lite | generateContent,countTokens,createCachedContent,batchGenerateContent | 1048576 | 65536 | True |
| gemini-2.5-flash-preview-tts | Gemini 2.5 Flash Preview TTS | countTokens,generateContent | 8192 | 16384 | None |
| gemini-2.5-pro | Gemini 2.5 Pro | generateContent,countTokens,createCachedContent,batchGenerateContent | 1048576 | 65536 | True |
| gemini-2.5-pro-preview-tts | Gemini 2.5 Pro Preview TTS | countTokens,generateContent,batchGenerateContent | 8192 | 16384 | None |
| gemini-3-flash-preview | Gemini 3 Flash Preview | generateContent,countTokens,createCachedContent,batchGenerateContent | 1048576 | 65536 | True |
| gemini-3-pro-image | Nano Banana Pro | generateContent,countTokens,batchGenerateContent | 131072 | 32768 | True |
| gemini-3-pro-image-preview | Nano Banana Pro | generateContent,countTokens,batchGenerateContent | 131072 | 32768 | True |
| gemini-3.1-flash-image | Nano Banana 2 | generateContent,countTokens,batchGenerateContent | 65536 | 65536 | True |
| gemini-3.1-flash-image-preview | Nano Banana 2 | generateContent,countTokens,batchGenerateContent | 65536 | 65536 | True |
| gemini-3.1-flash-lite | Gemini 3.1 Flash Lite | generateContent,countTokens,createCachedContent,batchGenerateContent | 1048576 | 65536 | True |
| gemini-3.1-flash-lite-image | Nano Banana 2 Lite | generateContent,countTokens,batchGenerateContent | 65536 | 65536 | True |
| gemini-3.1-flash-lite-preview | Gemini 3.1 Flash Lite Preview | generateContent,countTokens,createCachedContent,batchGenerateContent | 1048576 | 65536 | True |
| gemini-3.1-flash-tts-preview | Gemini 3.1 Flash TTS Preview | generateContent,countTokens,batchGenerateContent | 8192 | 16384 | None |
| gemini-3.1-pro-preview | Gemini 3.1 Pro Preview | generateContent,countTokens,createCachedContent,batchGenerateContent | 1048576 | 65536 | True |
| gemini-3.1-pro-preview-customtools | Gemini 3.1 Pro Preview Custom Tools | generateContent,countTokens,createCachedContent,batchGenerateContent | 1048576 | 65536 | True |
| gemini-3.5-flash | Gemini 3.5 Flash | generateContent,countTokens,createCachedContent,batchGenerateContent | 1048576 | 65536 | True |
| gemini-3.5-flash-lite | Gemini 3.5 Flash Lite | generateContent,countTokens,createCachedContent,batchGenerateContent | 1048576 | 65536 | True |
| gemini-3.5-transcribe | Gemini 3.5 Transcribe | generateContent,countTokens | 98304 | 32768 | None |
| gemini-3.6-flash | Gemini 3.6 Flash | generateContent,countTokens,createCachedContent,batchGenerateContent | 1048576 | 65536 | True |
| gemini-3.7-flash | Gemini 3.7 Flash | generateContent,countTokens,createCachedContent,batchGenerateContent | 1048576 | 65536 | True |
| gemini-3.8-flash | Gemini 3.8 Flash | generateContent,countTokens,createCachedContent,batchGenerateContent | 1048576 | 65536 | True |
| gemini-3.8-flash-lite-tts | Gemini 3.8 Flash Lite TTS | generateContent,countTokens,batchGenerateContent | 8192 | 16384 | None |
| gemini-3.8-flash-tts | Gemini 3.8 Flash TTS | generateContent,countTokens,batchGenerateContent | 8192 | 16384 | None |
| gemini-flash-latest | Gemini Flash Latest | generateContent,countTokens,createCachedContent,batchGenerateContent | 1048576 | 65536 | True |
| gemini-flash-lite-latest | Gemini Flash-Lite Latest | generateContent,countTokens,createCachedContent,batchGenerateContent | 1048576 | 65536 | True |
| gemini-nano-banana-2.1 | Nano Banana 2.1 | generateContent,countTokens,batchGenerateContent | 65536 | 65536 | True |
| gemini-omni-1.1-flash | Gemini Omni 1.1 Flash | generateContent,countTokens | 131072 | 65536 | True |
| gemini-omni-flash-preview | Gemini Omni Flash Preview | generateContent,countTokens | 131072 | 65536 | True |
| gemini-pro-latest | Gemini Pro Latest | generateContent,countTokens,createCachedContent,batchGenerateContent | 1048576 | 65536 | True |
| gemini-robotics-er-2-preview | Gemini Robotics-ER 2 Preview | generateContent,countTokens,createCachedContent,batchGenerateContent | 131072 | 65536 | True |
| gemma-4-26b-a4b-it | Gemma 4 26B A4B IT | generateContent,countTokens | 262144 | 32768 | True |
| gemma-4-31b-it | Gemma 4 31B IT | generateContent,countTokens | 262144 | 32768 | True |
| lyria-3-clip-preview | Lyria 3 Clip Preview | generateContent,countTokens | 1048576 | 65536 | None |
| lyria-3-pro-preview | Lyria 3 Pro Preview | generateContent,countTokens | 1048576 | 65536 | None |
| lyria-3.5 | Lyria 3.5 | generateContent,countTokens | 1048576 | 65536 | None |
| nano-banana-pro-preview | Nano Banana Pro | generateContent,countTokens,batchGenerateContent | 131072 | 32768 | True |

Без generateContent (не для чату): 17 моделей, напр. gemini-embedding-001, gemini-embedding-2-preview, gemini-embedding-2, aqa, veo-3.1-generate-preview, veo-3.1-fast-generate-preview, veo-3.1-lite-generate-preview, gemini-3.5-transcribe-live, gemini-2.5-flash-native-audio-latest, gemini-2.5-flash-native-audio-preview-09-2025, gemini-2.5-flash-native-audio-preview-12-2025, gemini-3.1-flash-live-preview.

## Які моделі використовуються (ідентифікатори з цього списку, T4.6)

Ліміти нижче - від користувача (AI Studio -> Rate limits, 2026-10-08); RPM 15 (3.5 Flash Lite) і RPM 5 / RPD 20 (3.8 Flash) збіглися з тілом 429.

| Ідентифікатор | Роль | RPM | TPM | RPD | Перевірка ідентифікатора |
|---|---|---|---|---|---|
| gemini-3.5-flash-lite | службові задачі | 15 | 250K | 500 | HTTP 200 (T4.2b, T4.6) |
| gemini-3.1-flash-lite | суддя gpt-oss-відповідей, кандидат-генератор | 15 | 250K | 500 | HTTP 200 (T4.6, 1 запит) |
| gemini-3.8-flash | лише малі задачі | 5 | 250K | 20 | HTTP 200 (T4.2b); квота на добу вичерпана під час проби T4.6 |
| gemini-2.5-flash | недоступна | - | - | - | HTTP 404 "no longer available to new users" (список /models її показує, виклик - ні) |
