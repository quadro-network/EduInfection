# EduInfection Telegram Bot (Linux)

English vocabulary learning bot. Linux + MariaDB + llama-server.

## How it works

1. `/start` → “Please sign in” → user sends an access key → personal cabinet.
   Without a key the bot shows nothing.
2. User sends an English word → the bot translates it, adds a transcription,
   and puts the word in “My list” marked “✍️ Added by you”, immediately sending
   a voice message with the pronunciation. The translation can be changed with
   “✏️ Edit translation”.
3. The menu follows the UI language from the cabinet: `en` by default, also `ru`, `zh`, `vi`.
   After a language change the bot resends the reply keyboard so Telegram buttons refresh.
   `en` / Britain is UI-only: there is no separate `words_en` table; learning content
   for it uses the Russian catalog `words`.
4. Word card: pronounce again, open a sentence, create a mini-dialog, edit translation, favorite, delete.
5. “📝 Open sentence” → a ready-made topic or **✍️ My topic** → the AI writes an English sentence,
   the translator translates it; voice arrives automatically (re-synthesized every time).
6. “🎭 Dialog” → 6 topics or a custom topic → the AI creates a mini-dialog of 6 lines.
   User lines are spoken with the user’s voice from the cabinet; character lines use a stable
   character voice from the English Neural voices set. Topics are generated once per user,
   word, and language (`word_topics`); “Refresh topics” forces that cache to rebuild.
7. “🃏 Play cards”: Course 1 — shared dictionary, Course 2 — “My list”. Words are split
   into lessons of 10; after every 4 lessons there is a mini-test (★☆☆). Each lesson has 6 stages:
   Study, Memorize, Review, Listening, Spelling, Reinforce.
   On stages with audio, voice messages arrive automatically. The example sentence for the
   Study stage is generated once and stored in `words.example`.

Word pronunciation is cached in `AUDIO_CACHE_DIR` (default `audio_cache/` next to the bot)
and is not synthesized again.

Where data comes from:

| What | Source | If unavailable |
|------|--------|----------------|
| Word gloss (ru / zh / vi) | DeepL | MyMemory, then the user types it (other languages are filled on first view) |
| Sentence / dialog line / topic translation | DeepL (whole dialog as context) | MyMemory, then “translation unavailable” |
| User topic / meaning → English for prompts | DeepL | MyMemory, then a neutral English topic |
| Transcription | dictionaryapi.dev | LLM, then no transcription |
| Sentence, dialog lines, topics (English) | LLM | template / curated topic pool |
| Voice | edge-tts | error message |

### Translation vs. generation

- The LLM writes **English only** and is prompted **in English only**. It never translates.
- `bot/services/translator.py` does every translation: EN → ru / zh / vi by the user's language,
  and user text → EN before it goes into a prompt.
- Every translation is validated before it is shown or stored: the target script must be present,
  no foreign script mixed in (Cyrillic in Chinese, Chinese in Russian, …), no English words left
  inside (names and acronyms are allowed), not an echo of the source. A result that fails is retried
  with the fallback; if both fail, nothing is stored instead of a wrong translation.
- Set `DEEPL_API_KEY` in `.env` (a free key ending with `:fx` works). Without it only MyMemory is used.

## Access keys

Keys are created only in the database:

```sql
INSERT INTO access_keys (key_code, is_active, note) VALUES ('EDU-TEST-002', 1, 'for second user');
```

- One key binds to one Telegram account on first use.
- If the user row was deleted, the key can be reused: the bot clears the orphaned
  `redeemed_by_user_id` binding on the next key entry.
- Disable a user: `UPDATE access_keys SET is_active = 0 WHERE key_code = '...';`
- Who signed in with which key:

```sql
SELECT k.key_code, k.is_active, u.telegram_id, u.username, k.redeemed_at
FROM access_keys k LEFT JOIN users u ON u.id = k.redeemed_by_user_id;
```

- `users.user_type = 'admin'` signs in without a key.
- The admin cabinet has a **🛡 Admin panel**: recent users and keys,
  buttons to free a key (`redeemed_by_user_id = NULL`), disable a key (`is_active = 0`),
  and delete a user with confirmation. Deleting a user also explicitly frees their keys.
- The key must live in the same database as `MYSQL_DATABASE`.

## Database

One SQL file has the full schema and the audited data (all three catalogs filled):

```bash
sudo mysql -e "CREATE DATABASE IF NOT EXISTS eduinfection_bot CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
sudo mysql eduinfection_bot < dumpeduinfection_bot.sql
```

After importing, or after adding catalog words by hand, fill missing glosses and example
translations in every catalog (needs `DEEPL_API_KEY`; `--dry-run` only reports):

```bash
.venv/bin/python scripts/sync_catalogs.py --dry-run
.venv/bin/python scripts/sync_catalogs.py
```

Use the same name in `MYSQL_DATABASE`.

Catalog resolution by `users.ui_lang`:

- `ru` → `words`
- `zh` → `words_cn`
- `vi` → `words_vi`
- `en` → UI-only fallback to `words`; `words_en` intentionally does not exist

`words` is the master table. `words_cn` and `words_vi` hold one row per `words.id`
(`FOREIGN KEY (id) REFERENCES words(id) ON DELETE CASCADE`) with the same English term and
their own gloss and example translation, so `user_words`, card progress, sentences, and dialogs
keep referencing `words.id`. A new word is written to all three tables at once; a gloss equal to
the English term is a placeholder that is translated the first time the word is opened.
`user_words.translation` is the user's own gloss; `user_words.translation_lang` keeps it
from leaking into another language's catalog.
`word_topics` caches short dialog topics.

LLM prompts stay in English. The user shell and dynamic dialog topics
are shown in the selected language; learning sentences and dialog lines stay in English
for practice and English TTS.

Personal data is tied to `users.id`, assigned after the user enters a key:
`user_words`, `card_progress`, `word_status`, `generated_sentences`, and saved `dialogs`
must not be shown to another user with a different key. The shared `words` catalog stays shared,
while words with `words.added_by_user_id` are available only to their owner.

## Install

```bash
cd ~/developer/telegram_bot
cp .env.example .env && nano .env
# optional: shared non-secret settings
cp .env.shared.example .env.shared

python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m bot.main      # smoke check, Ctrl+C
```

Settings are read from several files in order; later files override earlier ones:

1. `../.env.shared` — shared across projects (`/home/super/developer/.env.shared`)
2. `.env.shared` — bot shared settings
3. `.env` — secrets
4. `.env.local` — local overrides

Missing files are skipped. Process environment variables (systemd `Environment=` / `EnvironmentFile=`) win over all files, so do not load `.env.shared` via `EnvironmentFile=`: it would override `.env`.

## systemd

`deploy/eduinfection-bot.service` — adjust `User`, `WorkingDirectory`, and paths.

```bash
sudo cp deploy/eduinfection-bot.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now eduinfection-bot
journalctl -u eduinfection-bot -f
```

## llama-server

The bot calls `LLM_BASE_URL/chat/completions` (default `http://127.0.0.1:8081/v1`).
On a 16 GB CPU machine, `qwen2.5-1.5b-instruct-q4_k_m.gguf` works well:

```bash
./build/bin/llama-server -m ./models/qwen2.5-1.5b-instruct-q4_k_m.gguf \
  --host 127.0.0.1 --port 8081 -c 1024 -ngl 0 -t 0
```

## AI models by user level

Each level gets a model profile in `.env`:

| Level | `users.user_type` | Variable |
|-------|-------------------|----------|
| admin | `admin` | `LLM_ADMIN_PROFILE` |
| vip | `vip` | `LLM_VIP_PROFILE` |
| user | `user`, `verified` | `LLM_USER_PROFILE` |

The `local` profile is llama-server from `LLM_BASE_URL`. Cloud profiles are described by
`LLM_PROFILE_<NAME>_KIND / BASE_URL / MODEL / API_KEY / TIMEOUT_SEC / EXTRA` (examples in `.env.example`).
`KIND=gemini` — Gemini via an OpenAI-compatible endpoint (penalty params are omitted, thinking disabled),
`KIND=openai` — any OpenAI-compatible API. If the primary profile fails, the request is retried
through `LLM_FALLBACK_PROFILE`. The current layout is logged at startup (`llm=admin=gemini, ...`).

Assign VIP (access key still required):

```bash
sudo mysql eduinfection_bot -e "UPDATE users SET user_type='vip' WHERE telegram_id=123456789;"
```

## Network

If logs often show `TelegramNetworkError` / `Request timeout`, set `TELEGRAM_PROXY`
(for socks5 also `pip install aiohttp-socks`).
