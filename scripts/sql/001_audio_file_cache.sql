-- Telegram file_id cache for shared assets under assets/audio/
-- Run once on the bot DB (e.g. marsel3w_bot_eng).

CREATE TABLE IF NOT EXISTS `audio_file_cache` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `storage_key` VARCHAR(255) NOT NULL COMMENT 'path relative to assets/audio',
  `telegram_file_id` VARCHAR(255) NOT NULL,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_audio_file_cache_storage_key` (`storage_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
