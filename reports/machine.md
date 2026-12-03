# Комп'ютер (заміряно 2026-10-07, T0.1)

| Параметр | Значення |
|---|---|
| CPU | AMD Ryzen 5 7500F, 6 ядер / 12 потоків |
| ОЗП | 31.6 ГБ |
| GPU | NVIDIA GeForce RTX 4070, 12 ГБ VRAM, драйвер 591.86 (CUDA доступна) |
| Диск C: | вільно ~87 ГБ |
| ОС | Windows 11 Home Single Language, build 26200 |
| Git | 2.48.1 (Git Bash є) |
| Conda | `~\anaconda3` |
| Ollama | встановлена |

Висновок: є GPU з 12 ГБ — ембединги, reranker-и, Docling і MinerU можна запускати на GPU; PyTorch ставимо зі збіркою CUDA.
Примітка: проєкт лежить у OneDrive — великі кеші моделей тримати поза ним (типова тека HuggingFace у профілі користувача).

## Середовище системи, 10.10.2026

| Перевірка | Результат |
|---|---|
| Node.js | v24.18.0 (вимога ≥ 20 виконана) |
| npm | 11.16.0 |
| Docker Desktop | Docker version 28.3.3 |
| Docker Compose | v2.39.2-desktop.1 |
| Демон Docker (`docker info`) | працює, Server 28.3.3 |
| Conda env `rag` | Python 3.12.15 |
| Playwright (npm доступний) | `@playwright/test` 1.64.0 (npm view); сам Chromium не встановлювався |
| Вільне місце на D: | 549 ГБ вільно з 1.4 ТБ (61% використано) |
| Розташування проєкту | `.`, НЕ всередині OneDrive |

Примітка: попередній запис вище каже, що проєкт у OneDrive; станом на 10.10.2026 шлях `.` поза OneDrive.
