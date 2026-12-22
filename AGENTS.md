# AGENTS.md — Project Guidelines & Constraints

## Core Philosophy (Keep It Simple)
- This is a lightweight language-learning web app. Always choose the simplest working solution.
- NEVER over-engineer: do not introduce complex state managers, unnecessary abstractions, or enterprise patterns.
- Modify only the files directly related to the current task. Do not refactor unrelated working code.

## Dependencies & Tech Stack
- STRICTLY FORBIDDEN to install new npm packages (`npm install`, `yarn add`, `pnpm add`) without explicit user approval. Use existing libraries and native browser APIs first. Approved list is in «Agreed Stack & Dependencies» below — anything outside it needs a fresh approval.
- For audio/pronunciation features, default to native browser `Web Speech API` unless instructed otherwise.

## Language App Specifics
- NEVER hardcode large vocabulary lists, grammar rules, or datasets inside UI components. Keep mock data minimal (max 5–10 items) in a dedicated mock file.
- DO NOT alter `localStorage` keys or user progress data schemas without warning the user first.

## OpenCode & Terminal Rules
- NEVER run long-running dev servers (e.g., `npm run dev`, `vite`) as they block the agent terminal. Use build or typecheck commands instead to verify code.
- For debugging and checks the agent MAY start the app itself and open http://127.0.0.1:8000 (browser / HTTP requests), but ONLY after asking the user's explicit permission before each run (permission granted 2026-12-22). Stop the server after checking.
- NEVER edit or rewrite AGENTS.md without asking the user first: propose the change and wait for approval.
- NEVER read `node_modules`, `package-lock.json`, `dist/`, `.git/`, or `.env` files.
- NEVER run destructive commands (`rm -rf`, `git reset --hard`, `git push --force`).

## Error Handling & Workflow
- STOP immediately if a build, linter, or type error is not resolved after 2–3 attempts. Explain the issue concisely and ask the user for guidance.
- Before finishing a task, ensure there are no TypeScript/syntax errors and no unused imports left behind.

---

# Project Context: Kapsa

## What we are building

- **Kapsa** («карман») — локальное веб-приложение для возвращения чешского языка после долгого перерыва.
- **User:** русскоязычный; учил чешский ~6 лет назад, давно не говорил и не читал. Сейчас читает простые тексты: словарный запас узнаётся, но падежи, вид глагола и беглая речь забылись.
- **Goal:** «всё под рукой» — читать чешские тексты с переводом по клику, собирать слова/фразы в личный карман, получать свежие статьи по выбранной теме, видеть прогресс.
- **UI language:** русский. Код, имена файлов, таблиц и API — английские.

## Agreed Stack & Dependencies

**Environment (проверено 2026-12-22):**
- Windows + PowerShell. `python`, `node`, `git`, `uv` не в PATH; интернет работает (pypi.org, github.com, python.org доступны); есть VS Code; из .NET — только runtime.
- Python 3.12.16: `C:\Users\Pavel\.local\bin\python3.12.exe` (не в PATH). Venv проекта — `.venv` (создан на этапе 1: fastapi 0.168.4, uvicorn 0.58.0, httpx 0.29.0).
- Node установлен на этапе 1 в `C:\Users\Pavel\.local\nodejs` (v26.15.1 LTS, npm 11.21.3), в системный PATH не добавлялся — `start.bat` и команды дописывают его сами.

**Backend:** Python 3.12 + FastAPI + uvicorn + SQLite (stdlib `sqlite3`) + httpx + trafilatura + UDPipe 2 (pip `ufal.udpipe`, а если не встанет на Windows/3.12 — готовый бинарник UDPipe) с чешской моделью `cs_all`. Других pip-зависимостей без необходимости не добавлять.

**Frontend:** React + Vite + TypeScript + Tailwind CSS v4 (`@tailwindcss/vite`). Без react-router (hash-роутинг руками), без TanStack Query, Redux/Zustand и других стейт-менеджеров, без shadcn CLI, без чарт- и UI-китов. Данные — обычный `fetch` + маленькие хуки. Иконки — lucide-react, поповер — @radix-ui/react-popover.

**Approved npm packages (пользователь подтвердил 2026-12-22):**
- runtime: `react`, `react-dom`, `@radix-ui/react-popover`, `lucide-react`
- dev: `vite`, `@vitejs/plugin-react`, `typescript`, `@types/react`, `@types/react-dom`, `tailwindcss`, `@tailwindcss/vite`

**Run:** фронтенд собирается в `frontend/dist`, FastAPI его раздаёт. `start.bat` при необходимости пересобирает фронт, запускает сервер и открывает `http://127.0.0.1:8000`. Только localhost.

**Dev commands (из корня проекта):**
- тесты бэкенда: `.venv\Scripts\python.exe -m unittest discover -s backend\tests`
- сборка/проверка фронта (PowerShell): `$env:PATH="$env:USERPROFILE\.local\nodejs;$env:PATH"; cd frontend; npm run build` (это же делает `tsc --noEmit`)
- `start.bat` пересобирает фронт только если `frontend\dist` отсутствует; после правок фронта пересобирать вручную (`npm run build`).

**TTS / озвучка:** только Web Speech API (`cs-CZ`), выбор голоса в настройках. Никаких аудио-библиотек.

**LLM:** ключа пока нет, план — бесплатный тариф (Google AI Studio / Gemini Flash, запасной — OpenRouter с бесплатными моделями). Два адаптера: OpenAI-совместимый и Google Gemini. Ключ хранится в локальном `.env` (агент его не читает), задаётся на странице «Настройки», там же кнопка «проверить связь». Все ответы кэшируются в SQLite. Без ключа или при недоступности сети работают морфология и офлайн-словарь, в карточке — «перевод недоступен, повторить». Промпты по-русски, ответы в JSON, низкая температура, модели класса mini/flash.

**Repo layout (ориентир, не усложнять):**
```
AGENTS.md, start.bat, README.md
backend/   app/ (FastAPI), data/ (kapsa.db, модели), tests/
frontend/  src/, dist/ (сборка; не читать)
scripts/   bootstrap, загрузка моделей, импорт словаря
```

## Data & Domain Rules

- Все пользовательские данные (тексты, карман, события, кэш переводов, настройки) — в SQLite `backend/data/kapsa.db`. В `localStorage` — только тема/размер шрифта; прогресс туда не пишем.
- **Таблицы (план):**
  - `texts`: id, title, content, url, source, topic, published_at, added_at, status (`new` / `reading` / `finished`), finished_at, last_position, comprehension (доля знакомых слов на момент дочитывания).
  - `pocket_items`: id, kind (`word` / `phrase`), text, lemma, translation, context (предложение-источник), source_text_id, status (`learning` / `known`), created_at, known_at, note.
  - `events`: id, ts, day (YYYY-MM-DD, локальная дата), type, lemma, text_id, meta (JSON). Типы: `word_lookup`, `phrase_translate`, `pocket_add`, `pocket_known`, `pocket_reopen`, `text_opened`, `text_finished`.
  - `lookups` (кэш LLM по слову/фразе + контексту), `feed_cache`, `settings`.
- События пишутся с этапа 2, чтобы статистика этапа 8 сразу наполнилась историей.
- **Определения:** «дочитан» — только по явному действию (кнопка «Дочитал — в статистику» в конце текста или отметка в библиотеке); позиция прокрутки даёт лишь «прочитано на N%». День занятий = есть хотя бы одно учебное событие (`word_lookup`, `phrase_translate`, `pocket_add`, `pocket_known`, `text_finished`). Снятие «знаю» убирает слово из текущего «знаю», но в кривой «когда-либо выучено» оставляет; подписи в UI не должны путать эти две вещи.
- **Морфология:** UDPipe 2 офлайн даёт лемму и UD-признаки (Case, Gender, Number, Aspect, Tense, Person, VerbForm, …) → переводим в русские подписи. Разбор текста сохраняется в БД.
- **Офлайн-словарь:** FreeDict Czech → Russian (~13,7 тыс. слов, версия 2026.12.07) импортируется в SQLite; дополняется личным кэшем LLM. (Есть также Russian → Czech ~13,95 тыс. — пригодится для письма в будущем.)
- **Знакомые слова:** лемма в `pocket_items` со статусом `known` или добавленная в карман считается знакомой (для % незнакомых и «понятности»).

## Features & Screens (v1)

Вкладки: **Библиотека · Что почитать · Карман · Прогресс · Настройки**. Hash-маршруты: `#/library`, `#/reader/<id>`, `#/discover`, `#/pocket`, `#/progress`, `#/settings`.

- **Библиотека:** добавить текст (вставить, `.txt`, ссылка через trafilatura), список текстов, % незнакомых слов, статус/прогресс, удалить.
- **Читалка:** текст по словам. Клик → карточка: лемма, морфология по-русски, перевод по контексту + другие значения, короткая заметка об употреблении, озвучка, «В карман». Выделение → «Перевести фразу/предложение» + «В карман». Статусы слов: незнакомое / смотрел / в кармане / знаю. В конце текста — «Дочитал — в статистику».
- **Карман:** слова и фразы с переводом и контекстом, поиск, статусы «учу / знаю», правка перевода/заметки, удаление.
- **Настройки:** провайдер/ключ/модель LLM, «проверить связь», голос, счётчик запросов/токенов.
- **Что почитать:** чипсы тем → 3 свежие статьи из разных источников; карточка: источник, время, заголовок + анонс, «≈ N слов · M незнакомых» (считается офлайн через UDPipe по леммам из кармана/«знаю»); кнопка «Другие варианты»; выбор → статья сохраняется в библиотеку и открывается в читалке. Уже прочитанные, добавленные и показанные ранее не предлагаются; дедуп по URL.
  - Темы: **Новости, Культура, Наука и техника, Спорт, Экономика, Компьютерные игры**.
  - Кандидаты источников: ČT24, iRozhlas, Seznam Zprávy, Novinky, Aktuálně; для игр — Games.cz, Zing.cz, Indian-tv.cz, Hrej.cz. Точные RSS-адреса проверить на этапе 7.
  - Конфиг «тема → ленты» — отдельный файл бэкенда, не в UI. RSS: `httpx` + stdlib `xml.etree` (без новых зависимостей), кэш 30–60 мин. Текст статьи: trafilatura; платное/не извлеклось — молча заменяем следующим кандидатом. Вежливо: обычный User-Agent, кэш, немного запросов.
  - ⚠️ Доступ к чешским сайтам с этого компьютера медленный/нестабильный (пробы 2026-12-22: ČT24, Seznam Zprávy, Novinky, Aktuálně — таймауты или сброс соединения; iRozhlas за 45 с отдал HTML вместо RSS). Этап 7 начинать с проверки доступности лент; если не работает — подключать альтернативы (другие сайты, Google News RSS по теме и т.п.) и честно писать в отбивке.
- **Прогресс:** сводка (дочитано текстов всего/за неделю, слов в кармане / из них «знаю», уникальных слов переведено, серия дней); тепловая карта активности за 12 недель (CSS grid, без чарт-библиотек); «понятность текстов» — средний % знакомых слов в последних 5–10 дочитанных; рост словаря — накопительная кривая уникальных слов, когда-либо добавленных в карман / «знаю» (SVG); история текстов; «слова-прилипалы» — переводились 3+ раза, но так и не в кармане. Всё локально, без телеметрии.

## Work Plan — этапы 1–8 (строго по одному)

После **каждого** этапа — короткая отбивка: **✅ получилось / ⚠️ не получилось или отличия / 🔍 что проверить (конкретные шаги) / ➡️ что дальше**, затем остановка и ожидание «дальше» или замечаний. Не забегать вперёд.

1. **Каркас.** venv, FastAPI, SQLite со всеми таблицами, React + Vite + TS + Tailwind, `start.bat`. Проверка: запуск → Kapsa, 5 вкладок, сервер на связи, БД создана.
2. **Тексты и читалка.** Добавление текста, UDPipe-разбор, карточка (лемма, морфология, озвучка), выделение фразы, события пишутся. Проверка: `jdeme` → `jít`, 1 л. мн. ч., несов. вид.
3. **Офлайн-словарь.** Импорт FreeDict, перевод из словаря в карточке.
4. **LLM.** Настройки провайдера/ключа, перевод слова по контексту + заметка, перевод фраз, кэш.
5. **Карман.** Сохранение, список, поиск, статусы, правка, удаление; статусы в читалке.
6. **Полировка ядра.** Ошибки/пустые состояния, README, 2–3 стартовых текста отдельным сидом, тесты, надёжный `start.bat`.
7. **«Что почитать».** Начать с проверки доступности лент; темы, 3 карточки, сложность, «другие варианты», выбор → в библиотеку.
8. **«Прогресс».** Сводка, тепловая карта, понятность, рост словаря, история, «слова-прилипалы».

## Out of Scope (v2+)

Тренажёр повторения (SRS по карману), письмо с исправлениями, справочник грамматики, телефон/Telegram, экспорт в Anki, диагностика уровня. Не начинать без явного запроса.
