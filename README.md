# EduInfection

<img width="670" height="372" alt="image" src="https://github.com/user-attachments/assets/d919fd39-8a5a-4108-88f7-d8967859e143" />

English vocabulary learning bot. Linux + Python + MariaDB + llama-server.

How it works





/start → “Please sign in” → user sends an access key → personal cabinet.

Without a key the bot shows nothing.



User sends an English word → the bot translates it, adds a transcription,

and puts the word in “My list” marked “✍️ Added by you”, immediately sending
 a voice message with the pronunciation. The translation can be changed with
 “✏️ Edit translation”.



The menu follows the UI language from the cabinet: en by default, also ru, zh, vi.

After a language change the bot resends the reply keyboard so Telegram buttons refresh.
 en / Britain is UI-only: there is no separate words_en table; learning content
 for it uses the Russian catalog words.



Word card: pronounce again, open a sentence, create a mini-dialog, edit translation, favorite, delete.



“📝 Open sentence” → a ready-made topic or ✍️ My topic → the AI writes an English sentence,

the translator translates it; voice arrives automatically (re-synthesized every time).



“🎭 Dialog” → 6 topics or a custom topic → the AI creates a mini-dialog of 6 lines.

User lines are spoken with the user’s voice from the cabinet; character lines use a stable
 character voice from the English Neural voices set. Topics are generated once per user,
 word, and language (word_topics); “Refresh topics” forces that cache to rebuild.



“🃏 Play cards”: Course 1 — shared dictionary, Course 2 — “My list”. Words are split

into lessons of 10; after every 4 lessons there is a mini-test (★☆☆). Each lesson has 6 stages:
 Study, Memorize, Review, Listening, Spelling, Reinforce.
 On stages with audio, voice messages arrive automatically. The example sentence for the
 Study stage is generated once and stored in words.example.
