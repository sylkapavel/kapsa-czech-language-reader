# AGENTS.md — Project Guidelines & Constraints

## Core Philosophy (Keep It Simple)
- **Kapsa** — lightweight local web app for reactivating Czech. Choose the simplest working solution; no state managers, unnecessary abstractions or enterprise patterns.
- Modify only files directly related to the task; don't refactor unrelated working code.
- For each agreed stage/feature: finish with a short report (**✅ получилось / ⚠️ отличия / 🔍 что проверить / ➡️ что дальше**) and stop for feedback.

## Dependencies & Tech Stack
- New npm packages (`npm install`, `yarn add`, `pnpm add`) are **strictly forbidden** without explicit user approval. Approved runtime: `react`, `react-dom`, `@radix-ui/react-popover`, `lucide-react`; dev: `vite`, `@vitejs/plugin-react`, `typescript`, `@types/react`, `@types/react-dom`, `tailwindcss`, `@tailwindcss/vite`. Anything else needs fresh approval.
- New pip dependencies only when necessary; PDF/books support requires separate approval.
- TTS/pronunciation: native browser Web Speech API (`cs-CZ`) only.
- UI language: Russian. Code, filenames, tables, API: English.

## Language App Specifics
- Never hardcode large vocabularies, grammar rules or datasets in UI components; seed/mock data belongs in dedicated data files.
- Do not alter `localStorage` keys or user progress data schemas/definitions without warning the user first.

## OpenCode & Terminal Rules
- Never run long-running dev servers (`npm run dev`, `vite`); verify via tests/build. A temporary test server for checks is allowed (user permission 2026-12-22): use `KAPSA_DB_PATH`/`KAPSA_ENV_PATH` temp files and port 8001, don't disturb the user's server on 8000, stop it after checking.
- Never edit `AGENTS.md` without asking (this update authorized 2026-12-22).
- Never read `node_modules`, `package-lock.json`, `dist/`, `.git/`, `.env`; don't touch the user's `kapsa.db` outside normal app/script behavior.
- Never run destructive commands (`rm -rf`, `git reset --hard`, `git push --force`). Commit/tag only when the user asks.
- Git: `C:\Program Files\Git\cmd\git.exe` (added to User PATH; agent shells may need the full path). Repo `sylkapavel/kapsa-czech-language-reader`, branch `main`, latest release tag `v1.1.1`; later fixes may be uncommitted.
- Stop after 2–3 failed attempts to fix a build/type error, explain and ask. Before finishing, ensure no TS/syntax errors and no unused imports; remove dead code only if truly unused.

## Environment & Commands
- Windows + PowerShell. Python 3.12: `%USERPROFILE%\.local\bin\python3.12.exe` (not in PATH); project venv `.venv` with fastapi, uvicorn, httpx, trafilatura, ufal.udpipe. Node v26/npm in `%USERPROFILE%\.local\nodejs` (not in PATH; prepend it in commands).
- Backend: FastAPI + SQLite (`sqlite3`) + httpx + trafilatura + UDPipe 2 (`ufal.udpipe`, model `backend/data/czech-pdt-ud-2.5-191206.udpipe`). Model file is local, not in git.
- Frontend: React + Vite + TypeScript + Tailwind v4; hash routing/`fetch`/small hooks only, no router/state/chart/UI kits. Built to `frontend/dist`, served by FastAPI; only localhost. Dark theme: class `.dark` on `<html>`, custom `dark:` variant in `index.css`, toggle in sidebar/mobile header, saved in `localStorage` key `kapsa_theme`.
- Run: `start.bat` (checks venv/model/node_modules, builds frontend if `dist` missing, starts uvicorn on 8000 and opens browser; optional `start.bat 8001`; `KAPSA_NO_BROWSER=1` skips browser). After frontend edits run `npm run build` (`tsc --noEmit` + vite).
- Docker: `Dockerfile` (Node build stage + Python runtime, model fetched at build via `scripts/fetch_model.py`), `docker-compose.yml` (`name: kapsa`, port `127.0.0.1:8000`, volume `kapsa_kapsa-data` → `/data`), `start-docker.bat`. Container data: `/data/kapsa.db` + `/data/.env`.
- Tests (backend): `.venv\Scripts\python.exe -m unittest discover -s backend\tests` (78 tests, stages 1–8; temp DBs via `KAPSA_DB_PATH`, stage 6–8 isolate env).
- Scripts: `scripts/fetch_model.py`, `scripts/import_freedict.py`, `scripts/seed_texts.py`, `scripts/recompute_comprehension.py` (respect `KAPSA_DB_PATH`).
- LLM: two adapters — Google Gemini and OpenAI-compatible. Providers: `gemini` (`gemini-2.5-flash`), `openai` (OpenRouter, `meta-llama/llama-3.3-70b-instruct:free`, `OPENAI_BASE_URL` override), `deepseek` (`deepseek-chat`, `DEEPSEEK_BASE_URL` override). Keys in root `.env` (`GEMINI_API_KEY`, `OPENROUTER_API_KEY`, `DEEPSEEK_API_KEY`) set via Settings; API returns only key-presence flags. Cache in `lookups`, usage counters from `lookups` (test connection not counted). Without key/network: morphology + offline dictionary work; cards show «недоступно + повторить». Prompts Russian, JSON answers, temperature 0.2.
- TTS: Web Speech API `cs-CZ`, voice chosen in Settings (Edge recommended on Windows). Speaks words, selected phrases (bar + modal), whole text (chunked ~220 chars, stop button).

## Repo Layout
```
AGENTS.md  README.md  start.bat  Dockerfile  docker-compose.yml  .dockerignore  .gitignore
backend/app/    main.py api.py db.py morph.py extract.py dictionary.py llm.py seed.py discover.py feed_config.py progress.py
backend/data/   kapsa.db & UDPipe model (local, ignored), freedict/ces-rus.tei + COPYING, seed_texts.json
backend/tests/  test_smoke.py, test_stage2.py … test_stage8.py
frontend/src/   pages/ components/ lib/ (api, tts, format, router, useHealth); frontend/dist ignored
scripts/        import_freedict.py, seed_texts.py, recompute_comprehension.py
```

## Data & Domain Rules
- All user data lives in SQLite `backend/data/kapsa.db` (`KAPSA_DB_PATH` overrides path). `localStorage` only for UI preferences (`kapsa_theme`; font size later); progress never stored there.
- Tables: `texts` (title, content, url, source, topic, published_at, added_at, status `new`/`reading`/`finished`, finished_at, last_position, comprehension, word_count, unknown_count, analysis_json); `pocket_items` (kind `word`/`phrase`, text, lemma, translation, context, source_text_id, status `learning`/`known`, created_at, known_at, note); `events` (ts, day local `YYYY-MM-DD`, type, lemma, text_id, meta JSON); `lookups` (LLM cache: cache_key, kind, response_json, provider, model, tokens); `feed_cache` (key/value/fetched_at; also `discover:seen`); `settings`; `dictionary` (FreeDict headword/pos/senses_json).
- Events: `word_lookup`, `phrase_translate`, `pocket_add`, `pocket_known`, `pocket_reopen`, `text_opened`, `text_finished`. Study day = at least one of `word_lookup`, `phrase_translate`, `pocket_add`, `pocket_known`, `text_finished` (`text_opened`/`pocket_reopen` don't count).
- «Дочитан» = only explicit action; scroll gives only `last_position` %. On finish compute `comprehension`: **unfamiliar** = tokens whose lemma was looked up in this text (`word_lookup` with this `text_id`) and is not in pocket (any status); all other words are familiar (pocket words + not-looked-up words). Store `comprehension` (0..1) + `unknown_count`. Already finished texts keep stored values; `scripts/recompute_comprehension.py` recalculates them.
- «Знаю»: `pocket_items.status = known`; removing it sets `learning` + logs `pocket_reopen`. It disappears from current «знаю» but stays on the cumulative «когда-либо отмечено „знаю“» curve (`pocket_known` events). UI labels must not confuse current vs ever-known.
- Morphology: UDPipe 2 (`czech-pdt` model) stores Russian-labeled analysis in `texts.analysis_json` and reader tokens; known flaw `výletě`→`výleta`, aspect fallback map for frequent verbs.
- Dictionary: FreeDict ces-rus 2026.12.07 (~13,736 entries) in `backend/data/freedict/` (license `COPYING`), auto-imported when `dictionary` is empty; stress marks stripped, reflexive fallback (`dívat`→`dívat se`). Missing frequent words (`na`, `do`, `v`, `o`, `se`, …) are covered by LLM.
- Starter texts: 3 texts in `backend/data/seed_texts.json`; auto-seeded only when library is empty; `scripts/seed_texts.py` adds missing ones to an existing library.

## Features & Screens (v1.1.1)
Tabs: **Библиотека · Что почитать · Карман · Прогресс · Настройки**. Routes: `#/library`, `#/reader/<id>`, `#/discover`, `#/pocket`, `#/progress`, `#/settings`.
- **Библиотека:** add paste / `.txt` / URL (trafilatura), list with status, `% незнакомых`, progress, delete. **Читалка:** click word → card (lemma, morphology, LLM context translation/other meanings/note, FreeDict, TTS, pocket controls); selection → translate/speak/add phrase; word statuses legend; whole-text TTS; finish button; phrase modal; pocket status sync.
- **Карман:** words/phrases with translation, note, context, source link; search; filter «Все/Учу/Знаю»; status toggle; inline edit; delete confirm.
- **Настройки:** server/DB status; LLM provider/model/key, save, «Проверить связь», delete key, request/token counters; TTS voice.
- **Что почитать:** 6 topics (Новости, Культура, Наука и техника, Спорт, Экономика, Компьютерные игры); 3 fresh articles from distinct sources; card = source, date, title, excerpt, «≈ N слов · M незнакомых» (unknown only by pocket lemmas — separate from finished-text comprehension); «Другие варианты»; choosing saves to library and opens reader. Shown (`feed_cache` `discover:seen`) and saved URLs (canonical `url_key`) are never offered again. Config in `feed_config.py` (not UI); feed cache 45 min, article cache 6 h; failed/paid/short articles skipped silently; RSS/Atom parser handles declared encoding (`windows-1250`). Original candidates (ČT24, iRozhlas, Seznam Zprávy, Novinky, Aktuálně, iDNES, Games/Zing/Hrej/Indian-tv, Google News) are unreachable/unusable from this machine → working alternatives are configured.
- **Прогресс:** `GET /api/progress`. Summary (finished total + last 7 days; pocket words/known; unique looked-up lemmas; current/best streak; study days), 12 calendar-week heatmap (CSS grid), comprehension average over last 10 finished texts with a stored estimate, vocabulary curves (SVG cumulative unique words ever `pocket_add` / ever `pocket_known`), sticky words (`word_lookup` ≥3, never `pocket_add`, not currently in pocket), history of last 20 finished texts. All local.

## Out of Scope / Next Ideas
- v2+ not to start without explicit request: SRS trainer, writing with corrections, grammar reference, phone/Telegram, Anki export, level diagnostics.
- «Книги» (PDF upload + search across legal Czech book sources) was discussed but **not approved/implemented**; needs a separate plan and likely a new PDF pip dependency (PyMuPDF/pypdf).
