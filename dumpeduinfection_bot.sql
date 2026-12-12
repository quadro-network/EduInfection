-- MariaDB dump 10.19-11.7.2-MariaDB, for Win64 (AMD64)
--
-- Host: 192.168.0.246    Database: eduinfection_bot
-- ------------------------------------------------------
-- Server version	10.11.18-MariaDB-ubu2204
--
-- Audited for import: broken LLM translations fixed, junk dialogs/sentences removed,
-- words_cn / words_vi filled for every words.id and bound to it by a foreign key,
-- user_words.translation_lang added. Missing glosses: python scripts/sync_catalogs.py

/*!40101 SET @OLD_CHARACTER_SET_CLIENT=@@CHARACTER_SET_CLIENT */;
/*!40101 SET @OLD_CHARACTER_SET_RESULTS=@@CHARACTER_SET_RESULTS */;
/*!40101 SET @OLD_COLLATION_CONNECTION=@@COLLATION_CONNECTION */;
/*!40101 SET NAMES utf8mb4 */;
/*!40103 SET @OLD_TIME_ZONE=@@TIME_ZONE */;
/*!40103 SET TIME_ZONE='+00:00' */;
/*!40014 SET @OLD_UNIQUE_CHECKS=@@UNIQUE_CHECKS, UNIQUE_CHECKS=0 */;
/*!40014 SET @OLD_FOREIGN_KEY_CHECKS=@@FOREIGN_KEY_CHECKS, FOREIGN_KEY_CHECKS=0 */;
/*!40101 SET @OLD_SQL_MODE=@@SQL_MODE, SQL_MODE='NO_AUTO_VALUE_ON_ZERO' */;
/*M!100616 SET @OLD_NOTE_VERBOSITY=@@NOTE_VERBOSITY, NOTE_VERBOSITY=0 */;

--
-- Table structure for table `access_keys`
--

DROP TABLE IF EXISTS `access_keys`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8mb4 */;
CREATE TABLE `access_keys` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `key_code` varchar(64) NOT NULL,
  `created_by_user_id` int(11) DEFAULT NULL,
  `redeemed_by_user_id` int(11) DEFAULT NULL,
  `is_active` tinyint(1) NOT NULL DEFAULT 1,
  `note` varchar(255) DEFAULT NULL,
  `created_at` datetime DEFAULT current_timestamp(),
  `redeemed_at` datetime DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_access_keys_code` (`key_code`),
  KEY `idx_access_keys_redeemed` (`redeemed_by_user_id`),
  KEY `access_keys_ibfk_creator` (`created_by_user_id`),
  CONSTRAINT `access_keys_ibfk_creator` FOREIGN KEY (`created_by_user_id`) REFERENCES `users` (`id`) ON DELETE SET NULL,
  CONSTRAINT `access_keys_ibfk_redeemer` FOREIGN KEY (`redeemed_by_user_id`) REFERENCES `users` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB AUTO_INCREMENT=10 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `access_keys`
--

LOCK TABLES `access_keys` WRITE;
/*!40000 ALTER TABLE `access_keys` DISABLE KEYS */;
INSERT INTO `access_keys` VALUES
(2,'EDU-TEST-002',NULL,2,1,'for second user','2026-12-11 21:59:14','2026-12-11 22:45:15'),
(3,'DEMO-KEY',NULL,NULL,1,'third','2026-12-11 22:51:38',NULL),
(5,'EDU-USER-005',NULL,NULL,1,'user5','2026-12-11 23:03:19',NULL),
(6,'EDU-USER-004',NULL,10,1,'user4','2026-12-11 23:03:38','2026-12-12 08:52:37'),
(7,'EDU-USER-003',NULL,NULL,1,'user3','2026-12-11 23:03:41',NULL),
(8,'EDU-USER-002',NULL,NULL,0,'user2','2026-12-11 23:03:45',NULL),
(9,'EDU-USER-001',NULL,NULL,0,'user1','2026-12-11 23:03:48',NULL);
/*!40000 ALTER TABLE `access_keys` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `ai_tips`
--

DROP TABLE IF EXISTS `ai_tips`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8mb4 */;
CREATE TABLE `ai_tips` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `word_set_id` int(11) NOT NULL,
  `tip_text` mediumtext NOT NULL,
  `created_at` datetime DEFAULT current_timestamp(),
  PRIMARY KEY (`id`),
  KEY `word_set_id` (`word_set_id`),
  CONSTRAINT `ai_tips_ibfk_1` FOREIGN KEY (`word_set_id`) REFERENCES `word_sets` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `ai_tips`
--

LOCK TABLES `ai_tips` WRITE;
/*!40000 ALTER TABLE `ai_tips` DISABLE KEYS */;
/*!40000 ALTER TABLE `ai_tips` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `card_progress`
--

DROP TABLE IF EXISTS `card_progress`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8mb4 */;
CREATE TABLE `card_progress` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `user_id` int(11) NOT NULL,
  `course` varchar(8) NOT NULL,
  `lesson` int(11) NOT NULL,
  `stage` int(11) NOT NULL,
  `score` int(11) NOT NULL DEFAULT 0,
  `total` int(11) NOT NULL DEFAULT 0,
  `completed` tinyint(1) NOT NULL DEFAULT 0,
  `updated_at` datetime DEFAULT current_timestamp(),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_card_progress` (`user_id`,`course`,`lesson`,`stage`),
  CONSTRAINT `card_progress_ibfk_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB AUTO_INCREMENT=2 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `card_progress`
--

LOCK TABLES `card_progress` WRITE;
/*!40000 ALTER TABLE `card_progress` DISABLE KEYS */;
INSERT INTO `card_progress` VALUES
(1,10,'main',1,1,2,10,0,'2026-12-12 08:51:29');
/*!40000 ALTER TABLE `card_progress` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `dialog_lines`
--

DROP TABLE IF EXISTS `dialog_lines`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8mb4 */;
CREATE TABLE `dialog_lines` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `dialog_id` int(11) NOT NULL,
  `line_no` int(11) NOT NULL,
  `speaker` varchar(96) NOT NULL,
  `text` mediumtext NOT NULL,
  `translation` text DEFAULT NULL,
  `voice` varchar(128) DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_dialog_line` (`dialog_id`,`line_no`),
  CONSTRAINT `dialog_lines_ibfk_dialog` FOREIGN KEY (`dialog_id`) REFERENCES `dialogs` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB AUTO_INCREMENT=87 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `dialog_lines`
--

LOCK TABLES `dialog_lines` WRITE;
/*!40000 ALTER TABLE `dialog_lines` DISABLE KEYS */;
INSERT INTO `dialog_lines` VALUES
(55,12,1,'Neocortex ( ͡ ෴ ͡)','I urgently need access to the microscope right now.','Мне срочно нужен доступ к микроскопу прямо сейчас.','en-US-GuyNeural'),
(56,12,2,'Friendly Robot','Microscopes have feelings too and this titanium cage makes it feel very safe.','У микроскопов тоже есть чувства, и в этом титановом футляре ему очень спокойно.','en-IE-EmilyNeural'),
(57,12,3,'Neocortex ( ͡ ෴ ͡)','Can we at least schedule a therapy session for the glass lens?','Может, хотя бы запишем стеклянную линзу на сеанс психотерапии?','en-US-GuyNeural'),
(58,12,4,'Friendly Robot','You can schedule that after you access my secure booking app on my chest screen.','Записаться можно после того, как войдёте в моё защищённое приложение для бронирования на экране у меня на груди.','en-IE-EmilyNeural'),
(59,12,5,'Neocortex ( ͡ ෴ ͡)','That screen is too bright and I forgot my reading glasses.','Этот экран слишком яркий, и я забыл свои очки для чтения.','en-US-GuyNeural'),
(60,12,6,'Friendly Robot','Sunglasses might grant you easy access to my screen.','Солнцезащитные очки могут облегчить вам доступ к моему экрану.','en-IE-EmilyNeural'),
(61,13,1,'Neocortex ( ͡ ෴ ͡)','My outdoor conference got ruined because grounding is impossible on these metal tables.','Моя конференция на открытом воздухе сорвалась: на этих металлических столах невозможно сделать заземление.','en-US-GuyNeural'),
(62,13,2,'Cheerful Dolphin','Let us swim outside and debate science in the rain instead!','Давай лучше поплаваем на улице и поспорим о науке под дождём!','en-IE-EmilyNeural'),
(63,13,3,'Neocortex ( ͡ ෴ ͡)','Should we bring waterproof notebooks for our debate?','Стоит ли нам брать с собой водонепроницаемые блокноты для дебатов?','en-US-GuyNeural'),
(64,13,4,'Cheerful Dolphin','Electrical storms make the best grounding for our wild brainstorming ideas!','Грозы — лучшее заземление для наших безумных идей на мозговом штурме!','en-IE-EmilyNeural'),
(65,13,5,'Neocortex ( ͡ ෴ ͡)','Sounds like a plan to me!','По-моему, отличный план!','en-US-GuyNeural'),
(66,13,6,'Cheerful Dolphin','Grounding makes us stronger, no matter what nature throws at us!','Заземление делает нас крепче, независимо от того, что нам преподнесет природа!','en-IE-EmilyNeural'),
(67,14,1,'Neocortex ( ͡ ෴ ͡)','This checkout system is way too slow for five identical cans of soup.','Эта касса работает слишком медленно для пяти одинаковых банок супа.','en-US-GuyNeural'),
(68,14,2,'Programmer','My soup ingestion protocol demands a single bar code for all five units.','Мой протокол потребления супа требует одного штрих-кода для всех пяти единиц.','en-CA-ClaraNeural'),
(69,14,3,'Neocortex ( ͡ ෴ ͡)','Does your fancy system also open them with a laser?','Твоя навороченная система случайно не открывает их с помощью лазера?','en-US-GuyNeural'),
(70,14,4,'Programmer','Only if the laser is integrated into the system and calibrated for maximum efficiency.','Только если лазер встроен в систему и откалиброван для максимальной эффективности.','en-CA-ClaraNeural'),
(71,15,1,'Neocortex ( ͡ ෴ ͡)','The test is at nine tomorrow morning, so just delete that old conflict warning right now!','Завтра в девять утра экзамен, так что просто удали это старое предупреждение о конфликте прямо сейчас!','en-US-GuyNeural'),
(72,15,2,'Programmer','We can\'t delete anything, because our system only works when every ancient rule stays sacred.','Мы ничего не можем удалить, потому что наша система работает только тогда, когда каждое древнее правило остается незыблемым.','en-CA-ClaraNeural'),
(73,15,3,'Neocortex ( ͡ ෴ ͡)','Now it blocked five hundred valid users, and we only have twelve hours left before morning!','Теперь она заблокировала пятьсот нормальных пользователей, а до утра осталось всего двенадцать часов!','en-US-GuyNeural'),
(74,15,4,'Programmer','Fine, I wired the login button to a coin flip system so it chooses randomly now.','Ладно, я подключил кнопку входа к системе подбрасывания монетки, так что теперь она выбирает случайно.','en-CA-ClaraNeural'),
(75,16,1,'Neocortex ( ͡ ෴ ͡)','Thirty minutes till showtime, buddy! Grab those chips and let us dash inside now.','До начала шоу полчаса, дружище! Хватай чипсы, и бежим внутрь.','en-US-GuyNeural'),
(76,16,2,'Loyal Dog','My feet planted right here block the calories, buddy.','Мои лапы, твёрдо стоящие здесь, не пускают калории, дружище.','en-IE-EmilyNeural'),
(77,16,3,'Neocortex ( ͡ ෴ ͡)','The ticket line is shrinking, and those teenagers laughing behind us just smelled my fear!','Очередь за билетами уменьшается, а те подростки, которые смеются позади нас, похоже, учуяли мой страх!','en-US-GuyNeural'),
(78,16,4,'Loyal Dog','Catch this peanut bag, my friend! Whoops, now the door is wide open.','Лови пакет с арахисом, друг мой! Опачки, теперь дверь распахнута настежь.','en-IE-EmilyNeural'),
(79,17,1,'Neocortex ( ͡ ෴ ͡)','Dinner starts in ten minutes, so clear that stuck word right now and shut the laptop!','Ужин начинается через десять минут, так что убирай это зависшее слово прямо сейчас и закрывай ноутбук!','en-US-JennyNeural'),
(80,17,2,'Curious Cat','Hold on, I want to see if this example can spell twenty different words first.','Подожди, я хочу сначала проверить, может ли этот пример составить двадцать разных слов.','en-GB-RyanNeural'),
(81,17,3,'Neocortex ( ͡ ෴ ͡)','Now it flashes red and spins at us because you typed another example into it!','Теперь он мигает красным и вертится, потому что ты ввёл в него ещё один пример!','en-US-JennyNeural'),
(82,17,4,'Curious Cat','Watch this, typing the word example backwards just cleared the screen.','Смотри, если ввести слово «пример» задом наперед, экран сразу очистится.','en-GB-RyanNeural'),
(83,18,1,'Neocortex ( ͡ ෴ ͡)','The big meeting starts in two minutes, so smash that red button right now!','Большое совещание начинается через две минуты, так что давай жми на эту красную кнопку прямо сейчас!','en-US-JennyNeural'),
(84,18,2,'Curious Cat','That button is a terrible example. Let\'s peel off these fifty sticky notes instead.','Эта кнопка — ужасный пример. Давай лучше отлепим эти пятьдесят стикеров.','en-GB-RyanNeural'),
(85,18,3,'Neocortex ( ͡ ෴ ͡)','Now it’s counting backward in Spanish and we have thirty seconds left!','Теперь он ведет обратный отсчет по-испански, и у нас осталось тридцать секунд!','en-US-JennyNeural'),
(86,18,4,'Curious Cat','Look, this old manual has a funny cat example on the cover.','Смотри, на обложке этого старого руководства есть забавный пример с котом.','en-GB-RyanNeural');
/*!40000 ALTER TABLE `dialog_lines` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `dialogs`
--

DROP TABLE IF EXISTS `dialogs`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8mb4 */;
CREATE TABLE `dialogs` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `user_id` int(11) NOT NULL,
  `word_id` int(11) NOT NULL,
  `topic` varchar(128) NOT NULL,
  `character_name` varchar(64) NOT NULL,
  `created_at` datetime DEFAULT current_timestamp(),
  PRIMARY KEY (`id`),
  KEY `idx_dialogs_user` (`user_id`),
  KEY `idx_dialogs_word` (`word_id`),
  CONSTRAINT `dialogs_ibfk_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  CONSTRAINT `dialogs_ibfk_word` FOREIGN KEY (`word_id`) REFERENCES `words` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB AUTO_INCREMENT=19 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `dialogs`
--

LOCK TABLES `dialogs` WRITE;
/*!40000 ALTER TABLE `dialogs` DISABLE KEYS */;
INSERT INTO `dialogs` VALUES
(12,1,175,'Laboratory equipment booking','Friendly Robot','2026-12-12 02:46:08'),
(13,1,248,'Bad weather cancellation','Cheerful Dolphin','2026-12-12 02:50:37'),
(14,1,250,'Grocery shopping','Programmer','2026-12-12 03:02:55'),
(15,1,250,'program rules','Programmer','2026-12-12 03:12:49'),
(16,1,24,'buddy grill','Loyal Dog','2026-12-12 03:19:51'),
(17,1,252,'Describe yourself.','Curious Cat','2026-12-12 08:57:38'),
(18,1,252,'Describe yourself.','Curious Cat','2026-12-12 08:58:28');
/*!40000 ALTER TABLE `dialogs` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `exercise_access`
--

DROP TABLE IF EXISTS `exercise_access`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8mb4 */;
CREATE TABLE `exercise_access` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `user_id` int(11) NOT NULL,
  `exercise_id` int(11) NOT NULL,
  `approved` tinyint(1) DEFAULT 0,
  `always_open` tinyint(1) DEFAULT 0,
  PRIMARY KEY (`id`),
  KEY `user_id` (`user_id`),
  KEY `exercise_id` (`exercise_id`),
  CONSTRAINT `exercise_access_ibfk_1` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  CONSTRAINT `exercise_access_ibfk_2` FOREIGN KEY (`exercise_id`) REFERENCES `exercises` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `exercise_access`
--

LOCK TABLES `exercise_access` WRITE;
/*!40000 ALTER TABLE `exercise_access` DISABLE KEYS */;
/*!40000 ALTER TABLE `exercise_access` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `exercises`
--

DROP TABLE IF EXISTS `exercises`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8mb4 */;
CREATE TABLE `exercises` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `word_set_id` int(11) NOT NULL,
  `exercise_type` enum('know_button','choice_4','reverse_translate','fill_blank','audio_input','text_input') DEFAULT NULL,
  `content` longtext NOT NULL CHECK (json_valid(`content`)),
  PRIMARY KEY (`id`),
  KEY `word_set_id` (`word_set_id`),
  CONSTRAINT `exercises_ibfk_1` FOREIGN KEY (`word_set_id`) REFERENCES `word_sets` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `exercises`
--

LOCK TABLES `exercises` WRITE;
/*!40000 ALTER TABLE `exercises` DISABLE KEYS */;
/*!40000 ALTER TABLE `exercises` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `generated_sentences`
--

DROP TABLE IF EXISTS `generated_sentences`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8mb4 */;
CREATE TABLE `generated_sentences` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `user_id` int(11) NOT NULL,
  `word_id` int(11) NOT NULL,
  `topic` varchar(128) NOT NULL,
  `sentence` mediumtext NOT NULL,
  `translation` mediumtext DEFAULT NULL,
  `created_at` datetime DEFAULT current_timestamp(),
  PRIMARY KEY (`id`),
  KEY `idx_gen_sent_user` (`user_id`),
  KEY `idx_gen_sent_word` (`word_id`),
  CONSTRAINT `generated_sentences_ibfk_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  CONSTRAINT `generated_sentences_ibfk_word` FOREIGN KEY (`word_id`) REFERENCES `words` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB AUTO_INCREMENT=10 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `generated_sentences`
--

LOCK TABLES `generated_sentences` WRITE;
/*!40000 ALTER TABLE `generated_sentences` DISABLE KEYS */;
INSERT INTO `generated_sentences` VALUES
(2,1,248,'tech','In technology, grounding plays an important role.','В технике заземление играет важную роль.','2026-12-11 22:08:44'),
(6,1,252,'study','The teacher wrote a clear example on the board to help the students.','Учитель написал на доске понятный пример, чтобы помочь ученикам.','2026-12-12 08:56:16'),
(7,1,252,'news','The local mayor set a good example by recycling all her plastic waste.','Местный мэр подала хороший пример, переработав все свои пластиковые отходы.','2026-12-12 08:59:42'),
(8,1,252,'news','The local mayor set a good example by recycling all of his household waste.','Местный мэр подал хороший пример, переработав все свои бытовые отходы.','2026-12-12 08:59:55'),
(9,1,252,'travel','The tour guide showed us a good example of how to pack light for our trip.','Экскурсовод показал нам хороший пример того, как собрать вещи в поездку налегке.','2026-12-12 09:00:06');
/*!40000 ALTER TABLE `generated_sentences` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `user_progress`
--

DROP TABLE IF EXISTS `user_progress`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8mb4 */;
CREATE TABLE `user_progress` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `user_id` int(11) NOT NULL,
  `word_set_id` int(11) NOT NULL,
  `completed` tinyint(1) DEFAULT 0,
  `score` int(11) DEFAULT 0,
  `last_updated` datetime DEFAULT current_timestamp(),
  PRIMARY KEY (`id`),
  KEY `user_id` (`user_id`),
  KEY `word_set_id` (`word_set_id`),
  CONSTRAINT `user_progress_ibfk_1` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  CONSTRAINT `user_progress_ibfk_2` FOREIGN KEY (`word_set_id`) REFERENCES `word_sets` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `user_progress`
--

LOCK TABLES `user_progress` WRITE;
/*!40000 ALTER TABLE `user_progress` DISABLE KEYS */;
/*!40000 ALTER TABLE `user_progress` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `user_words`
--

DROP TABLE IF EXISTS `user_words`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8mb4 */;
CREATE TABLE `user_words` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `user_id` int(11) NOT NULL,
  `word_id` int(11) NOT NULL,
  `translation` varchar(255) DEFAULT NULL,
  `translation_lang` varchar(8) DEFAULT NULL,
  `source` varchar(16) NOT NULL DEFAULT 'catalog',
  `is_favorite` tinyint(1) NOT NULL DEFAULT 0,
  `created_at` datetime DEFAULT current_timestamp(),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_user_word` (`user_id`,`word_id`),
  KEY `idx_user_words_user` (`user_id`),
  KEY `idx_user_words_word` (`word_id`),
  CONSTRAINT `user_words_ibfk_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  CONSTRAINT `user_words_ibfk_word` FOREIGN KEY (`word_id`) REFERENCES `words` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB AUTO_INCREMENT=10 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `user_words`
--

LOCK TABLES `user_words` WRITE;
/*!40000 ALTER TABLE `user_words` DISABLE KEYS */;
INSERT INTO `user_words` VALUES
(2,1,248,NULL,NULL,'own',0,'2026-12-11 22:08:21'),
(5,1,250,'система','ru','own',0,'2026-12-12 00:40:17'),
(6,2,251,NULL,NULL,'own',0,'2026-12-12 00:56:29'),
(7,10,1,NULL,NULL,'catalog',0,'2026-12-12 08:47:04'),
(8,10,2,NULL,NULL,'catalog',0,'2026-12-12 08:47:57'),
(9,1,252,NULL,NULL,'own',0,'2026-12-12 08:56:03');
/*!40000 ALTER TABLE `user_words` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `users`
--

DROP TABLE IF EXISTS `users`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8mb4 */;
CREATE TABLE `users` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `telegram_id` bigint(20) DEFAULT NULL,
  `username` varchar(100) DEFAULT NULL,
  `user_type` enum('user','verified','vip','admin') DEFAULT 'user',
  `created_at` datetime DEFAULT current_timestamp(),
  `voice_gender` varchar(8) NOT NULL DEFAULT 'female',
  `ui_lang` varchar(8) NOT NULL DEFAULT 'en',
  PRIMARY KEY (`id`),
  UNIQUE KEY `telegram_id` (`telegram_id`)
) ENGINE=InnoDB AUTO_INCREMENT=11 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `users`
--

LOCK TABLES `users` WRITE;
/*!40000 ALTER TABLE `users` DISABLE KEYS */;
INSERT INTO `users` VALUES
(1,1808835150,'username_neusername','admin','2025-04-21 02:50:11','female','ru'),
(2,658133197,'address_for_tg','verified','2025-04-21 03:44:41','male','ru'),
(10,7880859313,'mytgaddress','verified','2026-12-12 08:43:56','female','ru');
/*!40000 ALTER TABLE `users` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `word_sets`
--

DROP TABLE IF EXISTS `word_sets`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8mb4 */;
CREATE TABLE `word_sets` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `step_number` int(11) NOT NULL,
  `word_ids` mediumtext NOT NULL,
  `ai_text` mediumtext DEFAULT NULL,
  `created_at` datetime DEFAULT current_timestamp(),
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `word_sets`
--

LOCK TABLES `word_sets` WRITE;
/*!40000 ALTER TABLE `word_sets` DISABLE KEYS */;
/*!40000 ALTER TABLE `word_sets` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `word_status`
--

DROP TABLE IF EXISTS `word_status`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8mb4 */;
CREATE TABLE `word_status` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `user_id` int(11) NOT NULL,
  `word_id` int(11) NOT NULL,
  `status` varchar(16) NOT NULL,
  `updated_at` datetime DEFAULT current_timestamp(),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_word_status` (`user_id`,`word_id`),
  KEY `idx_word_status_word` (`word_id`),
  CONSTRAINT `word_status_ibfk_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  CONSTRAINT `word_status_ibfk_word` FOREIGN KEY (`word_id`) REFERENCES `words` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `word_status`
--

LOCK TABLES `word_status` WRITE;
/*!40000 ALTER TABLE `word_status` DISABLE KEYS */;
/*!40000 ALTER TABLE `word_status` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `word_topics`
--

DROP TABLE IF EXISTS `word_topics`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8mb4 */;
CREATE TABLE `word_topics` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `user_id` int(11) NOT NULL,
  `word_id` int(11) NOT NULL,
  `lang` varchar(8) NOT NULL,
  `topics_json` mediumtext NOT NULL,
  `updated_at` datetime DEFAULT current_timestamp(),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_word_topic` (`user_id`,`word_id`,`lang`),
  KEY `idx_word_topics_user` (`user_id`),
  KEY `idx_word_topics_word` (`word_id`),
  CONSTRAINT `word_topics_ibfk_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  CONSTRAINT `word_topics_ibfk_word` FOREIGN KEY (`word_id`) REFERENCES `words` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `word_topics`
--

LOCK TABLES `word_topics` WRITE;
/*!40000 ALTER TABLE `word_topics` DISABLE KEYS */;
/*!40000 ALTER TABLE `word_topics` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `words`
--

DROP TABLE IF EXISTS `words`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8mb4 */;
CREATE TABLE `words` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `word` varchar(100) NOT NULL,
  `translation` varchar(255) NOT NULL,
  `transcription` varchar(128) DEFAULT NULL,
  `used` tinyint(1) DEFAULT 0,
  `added_by_user_id` int(11) DEFAULT NULL,
  `example` mediumtext DEFAULT NULL,
  `example_translation` mediumtext DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_words_word` (`word`),
  KEY `idx_words_added_by` (`added_by_user_id`),
  CONSTRAINT `words_ibfk_added_by` FOREIGN KEY (`added_by_user_id`) REFERENCES `users` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB AUTO_INCREMENT=253 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `words`
--

LOCK TABLES `words` WRITE;
/*!40000 ALTER TABLE `words` DISABLE KEYS */;
INSERT INTO `words` VALUES
(1,'unflinchingly','непоколебимо',NULL,1,NULL,'She gave an unflinchingly confident speech at the town hall meeting.','Она произнесла непоколебимо уверенную речь на собрании в ратуше.'),
(2,'uplifting drama','воодушевляющая драма',NULL,0,NULL,'Uplifting drama filled her day with joy.','Воодушевляющая драма наполнила её день радостью.'),
(3,'injury','травма',NULL,0,NULL,'After the fall, I was in big trouble for the knee injury.','После падения у меня были большие неприятности из-за травмы колена.'),
(4,'amateur','любитель, любительский',NULL,0,NULL,NULL,NULL),
(5,'scraping','соскабливание',NULL,0,NULL,NULL,NULL),
(6,'unexpected','неожиданный',NULL,0,NULL,NULL,NULL),
(7,'countless','бесчисленный',NULL,0,NULL,NULL,NULL),
(8,'inspiring','вдохновляющий',NULL,0,NULL,NULL,NULL),
(9,'self-destruction','самоуничтожение',NULL,0,NULL,NULL,NULL),
(10,'destruction','разрушение',NULL,0,NULL,NULL,NULL),
(11,'to redemption','к искуплению',NULL,0,NULL,NULL,NULL),
(12,'wondrous','чудесный',NULL,0,NULL,NULL,NULL),
(13,'devote','посвящать',NULL,0,NULL,NULL,NULL),
(14,'circumstances','обстоятельства',NULL,0,NULL,NULL,NULL),
(15,'arrangements','договорённости, приготовления',NULL,0,NULL,NULL,NULL),
(16,'sightseeing','осмотр достопримечательностей',NULL,0,NULL,NULL,NULL),
(17,'interchangeably','взаимозаменяемо',NULL,0,NULL,NULL,NULL),
(18,'unpredictable','непредсказуемый',NULL,0,NULL,NULL,NULL),
(19,'underrated','недооцененный',NULL,0,NULL,NULL,NULL),
(20,'above','выше',NULL,0,NULL,NULL,NULL),
(21,'below','ниже',NULL,0,NULL,NULL,NULL),
(22,'walnut','грецкий орех',NULL,0,NULL,NULL,NULL),
(23,'mates','приятели',NULL,0,NULL,NULL,NULL),
(24,'buddy','товарищ',NULL,0,NULL,NULL,NULL),
(25,'explicit','явный, откровенный',NULL,0,NULL,NULL,NULL),
(26,'threaten','угрожать',NULL,0,NULL,NULL,NULL),
(27,'side hustle','подработка',NULL,0,NULL,NULL,NULL),
(28,'justify','оправдывать',NULL,0,NULL,NULL,NULL),
(29,'reach out','связаться, обратиться',NULL,0,NULL,NULL,NULL),
(30,'for no reason','просто так',NULL,0,NULL,NULL,NULL),
(31,'without having to work','без необходимости работать',NULL,0,NULL,NULL,NULL),
(32,'in order not to go crazy','чтобы не сойти с ума',NULL,0,NULL,NULL,NULL),
(33,'observe','соблюдать, наблюдать',NULL,0,NULL,NULL,NULL),
(34,'saturates','насыщает',NULL,0,NULL,NULL,NULL),
(35,'liquid','жидкость',NULL,0,NULL,NULL,NULL),
(36,'plant','растение, завод',NULL,0,NULL,NULL,NULL),
(37,'think tank','аналитический центр',NULL,0,NULL,NULL,NULL),
(38,'joint fund','совместный фонд',NULL,0,NULL,NULL,NULL),
(39,'ceasefire','прекращение огня',NULL,0,NULL,NULL,NULL),
(40,'fragile','хрупкий',NULL,0,NULL,NULL,NULL),
(41,'in a matter of days','в считанные дни',NULL,0,NULL,NULL,NULL),
(42,'Israeli war','израильская война',NULL,0,NULL,NULL,NULL),
(43,'Hamas doesn\'t accept ceasefire','ХАМАС не принимает прекращение огня',NULL,0,NULL,NULL,NULL),
(44,'struggling to bridge','пытается преодолеть (разногласия)',NULL,0,NULL,NULL,NULL),
(45,'global warming','глобальное потепление',NULL,0,NULL,NULL,NULL),
(46,'carbon capture','улавливание углерода',NULL,0,NULL,NULL,NULL),
(47,'eliminate a lot of CO2','устранить большое количество CO2',NULL,0,NULL,NULL,NULL),
(48,'oceans regulate climate','океаны регулируют климат',NULL,0,NULL,NULL,NULL),
(49,'absorbing','поглощение',NULL,0,NULL,NULL,NULL),
(50,'harness','использовать',NULL,0,NULL,NULL,NULL),
(51,'water sucked','вода всасывается',NULL,0,NULL,NULL,NULL),
(52,'acid added','добавляется кислота',NULL,0,NULL,NULL,NULL),
(53,'CO2 removed','CO2 удаляется',NULL,0,NULL,NULL,NULL),
(54,'pumped back','закачивается обратно',NULL,0,NULL,NULL,NULL),
(55,'sold','продано',NULL,0,NULL,NULL,NULL),
(56,'cutter','резак',NULL,0,NULL,NULL,NULL),
(57,'surgery','хирургия',NULL,0,NULL,NULL,NULL),
(58,'worse','хуже',NULL,0,NULL,NULL,NULL),
(59,'imprisoned','заключённый в тюрьму',NULL,0,NULL,NULL,NULL),
(60,'sent to jail','отправлен в тюрьму',NULL,0,NULL,NULL,NULL),
(61,'chess','шахматы',NULL,0,NULL,NULL,NULL),
(62,'you better run','тебе лучше бежать',NULL,0,NULL,NULL,NULL),
(63,'robbers','грабители',NULL,0,NULL,NULL,NULL),
(64,'violence','насилие',NULL,0,NULL,NULL,NULL),
(65,'it\'s not that easy','это не так просто',NULL,0,NULL,NULL,NULL),
(66,'drug dealers','наркоторговцы',NULL,0,NULL,NULL,NULL),
(67,'those who haven\'t paid','те, кто не заплатил',NULL,0,NULL,NULL,NULL),
(68,'released','освобождён',NULL,0,NULL,NULL,NULL),
(69,'concerns','опасения',NULL,0,NULL,NULL,NULL),
(70,'workarounds','обходные пути',NULL,0,NULL,NULL,NULL),
(71,'restrictions','ограничения',NULL,0,NULL,'Traffic restrictions in the city center made it difficult for people to drive to work.','Ограничения движения в центре города затруднили для людей поездку на работу на машине.'),
(72,'negotiations','переговоры',NULL,0,NULL,NULL,NULL),
(73,'steadily','неуклонно',NULL,0,NULL,NULL,NULL),
(74,'encourage','поощрять',NULL,0,NULL,NULL,NULL),
(75,'challenge','вызов',NULL,0,NULL,NULL,NULL),
(76,'issues resolve','проблемы решаются',NULL,0,NULL,NULL,NULL),
(77,'tactic','тактика',NULL,0,NULL,NULL,NULL),
(78,'strategic','стратегический',NULL,0,NULL,NULL,NULL),
(79,'constant','постоянный',NULL,0,NULL,NULL,NULL),
(80,'get you closer','приблизить тебя',NULL,0,NULL,NULL,NULL),
(81,'responsibility','ответственность',NULL,0,NULL,NULL,NULL),
(82,'dogs','собаки',NULL,0,NULL,NULL,NULL),
(83,'Palermo','Палермо',NULL,0,NULL,NULL,NULL),
(84,'ad','реклама',NULL,0,NULL,NULL,NULL),
(85,'Vatican','Ватикан',NULL,0,NULL,NULL,NULL),
(86,'funerals','похороны',NULL,0,NULL,NULL,NULL),
(87,'Pope','Папа Римский',NULL,0,NULL,NULL,NULL),
(88,'worshippers','поклоняющиеся (верующие)',NULL,0,NULL,NULL,NULL),
(89,'US universities','университеты США',NULL,0,NULL,NULL,NULL),
(90,'endangering','подвергая опасности',NULL,0,NULL,NULL,NULL),
(91,'stocks are falling','акции падают',NULL,0,NULL,NULL,NULL),
(92,'major','основной, крупный',NULL,0,NULL,NULL,NULL),
(93,'loser','неудачник',NULL,0,NULL,NULL,NULL),
(94,'mourning','траур',NULL,0,NULL,NULL,NULL),
(95,'grief','горе',NULL,0,NULL,NULL,NULL),
(96,'subtly','тонко',NULL,0,NULL,NULL,NULL),
(97,'stained','запятнанный',NULL,0,NULL,NULL,NULL),
(98,'bunch','кучка, группа',NULL,0,NULL,NULL,NULL),
(99,'gang','банда',NULL,0,NULL,NULL,NULL),
(100,'band','группа',NULL,0,NULL,NULL,NULL),
(101,'tiny fraction','крошечная доля',NULL,0,NULL,NULL,NULL),
(102,'gig economy','экономика временных подработок',NULL,0,NULL,NULL,NULL),
(103,'the rest','остальные',NULL,0,NULL,NULL,NULL),
(104,'outrageously','возмутительно',NULL,0,NULL,NULL,NULL),
(105,'out-earn','зарабатывать больше',NULL,0,NULL,NULL,NULL),
(106,'stack','стопка, складывать',NULL,0,NULL,NULL,NULL),
(107,'exceptional','исключительный',NULL,0,NULL,NULL,NULL),
(108,'figure','цифра, личность',NULL,0,NULL,NULL,NULL),
(109,'variety','разнообразие',NULL,0,NULL,NULL,NULL),
(110,'complementary','взаимодополняющий',NULL,0,NULL,NULL,NULL),
(111,'throw in more services','добавить больше услуг',NULL,0,NULL,NULL,NULL),
(112,'niche','ниша',NULL,0,NULL,NULL,NULL),
(113,'scalability','масштабируемость',NULL,0,NULL,NULL,NULL),
(114,'afford','позволить себе',NULL,0,NULL,NULL,NULL),
(115,'out of control','вышедший из-под контроля',NULL,0,NULL,NULL,NULL),
(116,'almost','почти',NULL,0,NULL,NULL,NULL),
(117,'DDoS = network of bots','DDoS = сеть ботов',NULL,0,NULL,NULL,NULL),
(118,'simultaneously','одновременно',NULL,0,NULL,NULL,NULL),
(119,'bottleneck','узкое место',NULL,0,NULL,NULL,NULL),
(120,'server fails','сервер выходит из строя',NULL,0,NULL,NULL,NULL),
(121,'vulnerability','уязвимость',NULL,0,NULL,NULL,NULL),
(122,'backdoors','лазейки (в системах)',NULL,0,NULL,NULL,NULL),
(123,'malware = malicious','вредоносное ПО',NULL,0,NULL,NULL,NULL),
(124,'brute force','полный перебор (паролей)',NULL,0,NULL,NULL,NULL),
(125,'hack your pass','взломать твой пароль',NULL,0,NULL,NULL,NULL),
(126,'ethical hackers','этичные хакеры',NULL,0,NULL,NULL,NULL),
(127,'bounty = rewards','вознаграждение',NULL,0,NULL,NULL,NULL),
(128,'gets paid','получает оплату',NULL,0,NULL,NULL,NULL),
(129,'cyber criminals','киберпреступники',NULL,0,NULL,NULL,NULL),
(130,'power demand','спрос на электроэнергию',NULL,0,NULL,NULL,NULL),
(131,'can\'t be stopped','нельзя остановить',NULL,0,NULL,NULL,NULL),
(132,'can lead','может привести',NULL,0,NULL,NULL,NULL),
(133,'could build','могли бы построить',NULL,0,NULL,NULL,NULL),
(134,'renewables (solar, wind)','возобновляемые источники энергии (солнечная, ветровая)',NULL,0,NULL,NULL,NULL),
(135,'if we act','если мы будем действовать',NULL,0,NULL,NULL,NULL),
(136,'could find','можно найти',NULL,0,NULL,NULL,NULL),
(137,'fusion energy (tokamak)','термоядерная энергия (токамак)',NULL,0,NULL,NULL,NULL),
(138,'data centers','дата-центры',NULL,0,NULL,NULL,NULL),
(139,'small modular nuclear reactors','малые модульные ядерные реакторы',NULL,0,NULL,NULL,NULL),
(140,'meet needs','удовлетворить потребности',NULL,0,NULL,NULL,NULL),
(141,'if they don\'t find','если они не найдут',NULL,0,NULL,NULL,NULL),
(142,'we\'ll face','мы столкнёмся',NULL,0,NULL,NULL,NULL),
(143,'skyrocketing prices','стремительный рост цен',NULL,0,NULL,NULL,NULL),
(144,'near future','ближайшее будущее',NULL,0,NULL,NULL,NULL),
(145,'BTC protocol','протокол BTC (PoW)',NULL,0,NULL,NULL,NULL),
(146,'compare','сравнивать',NULL,0,NULL,NULL,NULL),
(147,'limited emission','ограниченная эмиссия',NULL,0,NULL,NULL,NULL),
(148,'predetermined','заранее определённый',NULL,0,NULL,NULL,NULL),
(149,'nobody can switch off','никто не может выключить',NULL,0,NULL,NULL,NULL),
(150,'PoS = ETH = energy friendly','PoS = ETH = энергоэффективный',NULL,0,NULL,NULL,NULL),
(151,'virtual','виртуальный',NULL,0,NULL,NULL,NULL),
(152,'one day','однажды',NULL,0,NULL,NULL,NULL),
(153,'ETF','биржевой инвестиционный фонд (ETF)',NULL,0,NULL,NULL,NULL),
(154,'wasted','потраченный впустую',NULL,0,NULL,NULL,NULL),
(155,'aimless','бесцельный',NULL,0,NULL,NULL,NULL),
(156,'useless','бесполезный',NULL,0,NULL,NULL,NULL),
(157,'by','посредством',NULL,0,NULL,NULL,NULL),
(158,'Basic Income','базовый доход',NULL,0,NULL,NULL,NULL),
(159,'UBI','безусловный базовый доход',NULL,0,NULL,NULL,NULL),
(160,'pension','пенсия',NULL,0,NULL,NULL,NULL),
(161,'remain','оставаться',NULL,0,NULL,NULL,NULL),
(162,'AI isn\'t good at','ИИ не силён в',NULL,0,NULL,NULL,NULL),
(163,'AI cannot take it into account','ИИ не может учитывать это',NULL,0,NULL,NULL,NULL),
(164,'we witness','мы становимся свидетелями',NULL,0,NULL,NULL,NULL),
(165,'mislead','вводить в заблуждение',NULL,0,NULL,NULL,NULL),
(166,'it can be a problem','это может быть проблемой',NULL,0,NULL,NULL,NULL),
(167,'competition','конкуренция',NULL,0,NULL,NULL,NULL),
(168,'AI competes','ИИ конкурирует',NULL,0,NULL,NULL,NULL),
(169,'cope','справляться',NULL,0,NULL,NULL,NULL),
(170,'with','с',NULL,0,NULL,NULL,NULL),
(171,'difficult things','трудности',NULL,0,NULL,NULL,NULL),
(172,'manage','управлять',NULL,0,NULL,NULL,NULL),
(173,'in a right way','правильным способом',NULL,0,NULL,NULL,NULL),
(174,'used to take','раньше занимал',NULL,0,NULL,NULL,NULL),
(175,'access','доступ',NULL,0,NULL,NULL,NULL),
(176,'usability','удобство использования',NULL,0,NULL,NULL,NULL),
(177,'I have realized','я осознал',NULL,0,NULL,NULL,NULL),
(179,'essay','эссе',NULL,0,NULL,NULL,NULL),
(180,'betray','предавать',NULL,0,NULL,NULL,NULL),
(181,'crucial','решающий',NULL,0,NULL,NULL,NULL),
(182,'NATO was going to involve Ukraine','НАТО собиралось втянуть Украину',NULL,0,NULL,NULL,NULL),
(183,'now US decides','теперь США решают',NULL,0,NULL,NULL,NULL),
(184,'no US boots on the ground','никаких американских солдат на земле',NULL,0,NULL,NULL,NULL),
(185,'rehab of Putin','реабилитация Путина',NULL,0,NULL,NULL,NULL),
(186,'defence spending in EU','расходы на оборону в ЕС',NULL,0,NULL,NULL,NULL),
(187,'rebuild','восстановить',NULL,0,NULL,NULL,NULL),
(188,'interest rate','процентная ставка',NULL,0,NULL,NULL,NULL),
(189,'birth rate','уровень рождаемости',NULL,0,NULL,NULL,NULL),
(190,'it wasn\'t that bad','всё было не так плохо',NULL,0,NULL,NULL,NULL),
(191,'men','мужчины',NULL,0,NULL,NULL,NULL),
(192,'are not being developed','не развиваются',NULL,0,NULL,NULL,NULL),
(193,'climate','климат',NULL,0,NULL,NULL,NULL),
(194,'underestimated','недооценённый',NULL,0,NULL,NULL,NULL),
(195,'will be needed','будет нужен',NULL,0,NULL,NULL,NULL),
(196,'agriculture','сельское хозяйство',NULL,0,NULL,NULL,NULL),
(197,'black soil','чернозём',NULL,0,NULL,NULL,NULL),
(198,'money being spent','тратятся деньги',NULL,0,NULL,NULL,NULL),
(199,'sentiment','настроение',NULL,0,NULL,NULL,NULL),
(200,'she wouldn\'t mind going','она была бы не против поехать',NULL,0,NULL,NULL,NULL),
(201,'suburb','пригород',NULL,0,NULL,NULL,NULL),
(202,'take it into account','принять во внимание',NULL,0,NULL,NULL,NULL),
(203,'victims','жертвы',NULL,0,NULL,NULL,NULL),
(204,'flooding','наводнение',NULL,0,NULL,NULL,NULL),
(205,'resilient','устойчивый',NULL,0,NULL,NULL,NULL),
(206,'resilience','устойчивость',NULL,0,NULL,NULL,NULL),
(207,'withstand','выдерживать',NULL,0,NULL,NULL,NULL),
(208,'they should have come down','им следовало бы спуститься',NULL,0,NULL,NULL,NULL),
(209,'hurricane','ураган',NULL,0,NULL,NULL,NULL),
(210,'tornado','торнадо',NULL,0,NULL,NULL,NULL),
(211,'low temperature','низкая температура',NULL,0,NULL,NULL,NULL),
(212,'common','распространённый',NULL,0,NULL,NULL,NULL),
(213,'got you going','завёл тебя',NULL,0,NULL,NULL,NULL),
(214,'gaslighting','манипуляция (психологическая)',NULL,0,NULL,NULL,NULL),
(215,'could have damaged','могло повредить',NULL,0,NULL,NULL,NULL),
(216,'exhausted','изнурённый',NULL,0,NULL,NULL,NULL),
(217,'not that bad','не так уж плохо',NULL,0,NULL,NULL,NULL),
(218,'gap','разрыв',NULL,0,NULL,NULL,NULL),
(219,'in wellbeing','в благополучии',NULL,0,NULL,NULL,NULL),
(220,'flow','поток',NULL,0,NULL,NULL,NULL),
(221,'equal','равный',NULL,0,NULL,NULL,NULL),
(222,'scholarship','стипендия',NULL,0,NULL,NULL,NULL),
(223,'priority','приоритет',NULL,0,NULL,NULL,NULL),
(224,'depends on','зависит от',NULL,0,NULL,NULL,NULL),
(225,'burnout','выгорание',NULL,0,NULL,NULL,NULL),
(226,'state','состояние',NULL,0,NULL,NULL,NULL),
(227,'condition','состояние, условие',NULL,0,NULL,NULL,NULL),
(228,'executed','выполненный, казнённый',NULL,0,NULL,NULL,NULL),
(229,'workforce','рабочая сила',NULL,0,NULL,NULL,NULL),
(230,'embrace','принимать, охватывать',NULL,0,NULL,NULL,NULL),
(231,'set apart','отличать, выделять',NULL,0,NULL,NULL,NULL),
(232,'walk the walk','подтверждать действиями',NULL,0,NULL,NULL,NULL),
(233,'betterment','улучшение',NULL,0,NULL,NULL,NULL),
(234,'involved','вовлечённый',NULL,0,NULL,NULL,NULL),
(235,'colleagues','коллеги',NULL,0,NULL,NULL,NULL),
(236,'grows','растёт',NULL,0,NULL,NULL,NULL),
(237,'growth','рост',NULL,0,NULL,NULL,NULL),
(238,'joint stock company','акционерное общество',NULL,0,NULL,NULL,NULL),
(239,'international','международный',NULL,0,NULL,NULL,NULL),
(240,'headquarters','штаб-квартира',NULL,0,NULL,NULL,NULL),
(241,'HQ','штаб-квартира',NULL,0,NULL,NULL,NULL),
(242,'resided in Russia','располагался в России',NULL,0,NULL,NULL,NULL),
(243,'horizontal structure','горизонтальная структура',NULL,0,NULL,NULL,NULL),
(244,'team lead','тимлид (руководитель команды)',NULL,0,NULL,NULL,NULL),
(245,'above me','выше меня',NULL,0,NULL,NULL,NULL),
(246,'hierarchy','иерархия',NULL,0,NULL,NULL,NULL),
(248,'Grounding','заземление',NULL,0,1,NULL,NULL),
(250,'system','система','[ˈsɪstəm]',0,1,NULL,NULL),
(251,'Only','только','[ˈəʊn.li]',0,2,NULL,NULL),
(252,'Example','пример, образец','[əɡˈzæmpl̩]',0,1,NULL,NULL);
/*!40000 ALTER TABLE `words` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `words_cn`
--

DROP TABLE IF EXISTS `words_cn`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8mb4 */;
CREATE TABLE `words_cn` (
  `id` int(11) NOT NULL,
  `word` varchar(100) NOT NULL,
  `translation` varchar(255) NOT NULL,
  `transcription` varchar(128) DEFAULT NULL,
  `used` tinyint(1) DEFAULT 0,
  `added_by_user_id` int(11) DEFAULT NULL,
  `example` mediumtext DEFAULT NULL,
  `example_translation` mediumtext DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_words_word` (`word`),
  KEY `idx_words_added_by` (`added_by_user_id`),
  CONSTRAINT `words_cn_ibfk_word` FOREIGN KEY (`id`) REFERENCES `words` (`id`) ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT `words_cn_ibfk_added_by` FOREIGN KEY (`added_by_user_id`) REFERENCES `users` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `words_cn`
--

LOCK TABLES `words_cn` WRITE;
/*!40000 ALTER TABLE `words_cn` DISABLE KEYS */;
INSERT INTO `words_cn` VALUES
(1,'unflinchingly','毫不畏缩地',NULL,1,NULL,'She gave an unflinchingly confident speech at the town hall meeting.','她在市政厅会议上发表了毫不动摇、充满自信的演讲。'),
(2,'uplifting drama','振奋人心的剧',NULL,0,NULL,'Uplifting drama filled her day with joy.','振奋人心的剧让她一整天都充满了快乐。'),
(3,'injury','受伤, 伤害',NULL,0,NULL,'After the fall, I was in big trouble for the knee injury.','摔倒之后，我因为膝盖受伤吃了不少苦头。'),
(4,'amateur','业余爱好者, 业余的',NULL,0,NULL,NULL,NULL),
(5,'scraping','刮擦',NULL,0,NULL,NULL,NULL),
(6,'unexpected','意外的',NULL,0,NULL,NULL,NULL),
(7,'countless','无数的',NULL,0,NULL,NULL,NULL),
(8,'inspiring','鼓舞人心的',NULL,0,NULL,NULL,NULL),
(9,'self-destruction','自我毁灭',NULL,0,NULL,NULL,NULL),
(10,'destruction','破坏, 毁灭',NULL,0,NULL,NULL,NULL),
(11,'to redemption','走向救赎',NULL,0,NULL,NULL,NULL),
(12,'wondrous','奇妙的',NULL,0,NULL,NULL,NULL),
(13,'devote','致力于, 奉献',NULL,0,NULL,NULL,NULL),
(14,'circumstances','情况, 环境',NULL,0,NULL,NULL,NULL),
(15,'arrangements','安排, 准备',NULL,0,NULL,NULL,NULL),
(16,'sightseeing','观光, 游览',NULL,0,NULL,NULL,NULL),
(17,'interchangeably','可互换地',NULL,0,NULL,NULL,NULL),
(18,'unpredictable','不可预测的',NULL,0,NULL,NULL,NULL),
(19,'underrated','被低估的',NULL,0,NULL,NULL,NULL),
(20,'above','在…上方, 以上',NULL,0,NULL,NULL,NULL),
(21,'below','在…下方, 以下',NULL,0,NULL,NULL,NULL),
(22,'walnut','核桃',NULL,0,NULL,NULL,NULL),
(23,'mates','伙伴, 朋友',NULL,0,NULL,NULL,NULL),
(24,'buddy','伙计, 好友',NULL,0,NULL,NULL,NULL),
(25,'explicit','明确的, 露骨的',NULL,0,NULL,NULL,NULL),
(26,'threaten','威胁',NULL,0,NULL,NULL,NULL),
(27,'side hustle','副业',NULL,0,NULL,NULL,NULL),
(28,'justify','证明…合理, 为…辩护',NULL,0,NULL,NULL,NULL),
(29,'reach out','联系, 求助',NULL,0,NULL,NULL,NULL),
(30,'for no reason','无缘无故',NULL,0,NULL,NULL,NULL),
(31,'without having to work','无需工作',NULL,0,NULL,NULL,NULL),
(32,'in order not to go crazy','为了不发疯',NULL,0,NULL,NULL,NULL),
(33,'observe','遵守, 观察',NULL,0,NULL,NULL,NULL),
(34,'saturates','使饱和, 浸透',NULL,0,NULL,NULL,NULL),
(35,'liquid','液体',NULL,0,NULL,NULL,NULL),
(36,'plant','植物, 工厂',NULL,0,NULL,NULL,NULL),
(37,'think tank','智库',NULL,0,NULL,NULL,NULL),
(38,'joint fund','联合基金',NULL,0,NULL,NULL,NULL),
(39,'ceasefire','停火',NULL,0,NULL,NULL,NULL),
(40,'fragile','脆弱的, 易碎的',NULL,0,NULL,NULL,NULL),
(41,'in a matter of days','几天之内',NULL,0,NULL,NULL,NULL),
(42,'Israeli war','以色列战争',NULL,0,NULL,NULL,NULL),
(43,'Hamas doesn\'t accept ceasefire','哈马斯不接受停火',NULL,0,NULL,NULL,NULL),
(44,'struggling to bridge','难以弥合(分歧)',NULL,0,NULL,NULL,NULL),
(45,'global warming','全球变暖',NULL,0,NULL,NULL,NULL),
(46,'carbon capture','碳捕集',NULL,0,NULL,NULL,NULL),
(47,'eliminate a lot of CO2','消除大量二氧化碳',NULL,0,NULL,NULL,NULL),
(48,'oceans regulate climate','海洋调节气候',NULL,0,NULL,NULL,NULL),
(49,'absorbing','吸收',NULL,0,NULL,NULL,NULL),
(50,'harness','利用',NULL,0,NULL,NULL,NULL),
(51,'water sucked','水被吸走',NULL,0,NULL,NULL,NULL),
(52,'acid added','加入酸',NULL,0,NULL,NULL,NULL),
(53,'CO2 removed','二氧化碳被去除',NULL,0,NULL,NULL,NULL),
(54,'pumped back','被泵回',NULL,0,NULL,NULL,NULL),
(55,'sold','已售出',NULL,0,NULL,NULL,NULL),
(56,'cutter','切割器, 刀具',NULL,0,NULL,NULL,NULL),
(57,'surgery','手术, 外科',NULL,0,NULL,NULL,NULL),
(58,'worse','更糟',NULL,0,NULL,NULL,NULL),
(59,'imprisoned','被监禁的',NULL,0,NULL,NULL,NULL),
(60,'sent to jail','被送进监狱',NULL,0,NULL,NULL,NULL),
(61,'chess','国际象棋',NULL,0,NULL,NULL,NULL),
(62,'you better run','你最好快跑',NULL,0,NULL,NULL,NULL),
(63,'robbers','强盗',NULL,0,NULL,NULL,NULL),
(64,'violence','暴力',NULL,0,NULL,NULL,NULL),
(65,'it\'s not that easy','没那么容易',NULL,0,NULL,NULL,NULL),
(66,'drug dealers','毒贩',NULL,0,NULL,NULL,NULL),
(67,'those who haven\'t paid','未付款的人',NULL,0,NULL,NULL,NULL),
(68,'released','被释放',NULL,0,NULL,NULL,NULL),
(69,'concerns','担忧',NULL,0,NULL,NULL,NULL),
(70,'workarounds','变通办法',NULL,0,NULL,NULL,NULL),
(71,'restrictions','限制',NULL,0,NULL,'Traffic restrictions in the city center made it difficult for people to drive to work.','市中心的交通限制让人们很难开车上班。'),
(72,'negotiations','谈判',NULL,0,NULL,NULL,NULL),
(73,'steadily','稳步地',NULL,0,NULL,NULL,NULL),
(74,'encourage','鼓励',NULL,0,NULL,NULL,NULL),
(75,'challenge','挑战',NULL,0,NULL,NULL,NULL),
(76,'issues resolve','问题得到解决',NULL,0,NULL,NULL,NULL),
(77,'tactic','策略, 战术',NULL,0,NULL,NULL,NULL),
(78,'strategic','战略的',NULL,0,NULL,NULL,NULL),
(79,'constant','持续的, 不变的',NULL,0,NULL,NULL,NULL),
(80,'get you closer','让你更接近',NULL,0,NULL,NULL,NULL),
(81,'responsibility','责任',NULL,0,NULL,NULL,NULL),
(82,'dogs','狗',NULL,0,NULL,NULL,NULL),
(83,'Palermo','巴勒莫',NULL,0,NULL,NULL,NULL),
(84,'ad','广告',NULL,0,NULL,NULL,NULL),
(85,'Vatican','梵蒂冈',NULL,0,NULL,NULL,NULL),
(86,'funerals','葬礼',NULL,0,NULL,NULL,NULL),
(87,'Pope','教皇',NULL,0,NULL,NULL,NULL),
(88,'worshippers','信徒, 礼拜者',NULL,0,NULL,NULL,NULL),
(89,'US universities','美国大学',NULL,0,NULL,NULL,NULL),
(90,'endangering','危及',NULL,0,NULL,NULL,NULL),
(91,'stocks are falling','股票在下跌',NULL,0,NULL,NULL,NULL),
(92,'major','主要的, 重大的',NULL,0,NULL,NULL,NULL),
(93,'loser','失败者',NULL,0,NULL,NULL,NULL),
(94,'mourning','哀悼',NULL,0,NULL,NULL,NULL),
(95,'grief','悲痛',NULL,0,NULL,NULL,NULL),
(96,'subtly','微妙地',NULL,0,NULL,NULL,NULL),
(97,'stained','有污渍的, 被玷污的',NULL,0,NULL,NULL,NULL),
(98,'bunch','一群, 一束',NULL,0,NULL,NULL,NULL),
(99,'gang','帮派',NULL,0,NULL,NULL,NULL),
(100,'band','乐队',NULL,0,NULL,NULL,NULL),
(101,'tiny fraction','极小的一部分',NULL,0,NULL,NULL,NULL),
(102,'gig economy','零工经济',NULL,0,NULL,NULL,NULL),
(103,'the rest','其余的',NULL,0,NULL,NULL,NULL),
(104,'outrageously','离谱地',NULL,0,NULL,NULL,NULL),
(105,'out-earn','比…挣得多',NULL,0,NULL,NULL,NULL),
(106,'stack','一叠, 堆叠',NULL,0,NULL,NULL,NULL),
(107,'exceptional','杰出的, 例外的',NULL,0,NULL,NULL,NULL),
(108,'figure','数字, 人物',NULL,0,NULL,NULL,NULL),
(109,'variety','多样性',NULL,0,NULL,NULL,NULL),
(110,'complementary','互补的',NULL,0,NULL,NULL,NULL),
(111,'throw in more services','附加更多服务',NULL,0,NULL,NULL,NULL),
(112,'niche','细分市场',NULL,0,NULL,NULL,NULL),
(113,'scalability','可扩展性',NULL,0,NULL,NULL,NULL),
(114,'afford','负担得起',NULL,0,NULL,NULL,NULL),
(115,'out of control','失控的',NULL,0,NULL,NULL,NULL),
(116,'almost','几乎',NULL,0,NULL,NULL,NULL),
(117,'DDoS = network of bots','DDoS = 僵尸网络',NULL,0,NULL,NULL,NULL),
(118,'simultaneously','同时',NULL,0,NULL,NULL,NULL),
(119,'bottleneck','瓶颈',NULL,0,NULL,NULL,NULL),
(120,'server fails','服务器故障',NULL,0,NULL,NULL,NULL),
(121,'vulnerability','漏洞',NULL,0,NULL,NULL,NULL),
(122,'backdoors','后门',NULL,0,NULL,NULL,NULL),
(123,'malware = malicious','恶意软件',NULL,0,NULL,NULL,NULL),
(124,'brute force','暴力破解',NULL,0,NULL,NULL,NULL),
(125,'hack your pass','破解你的密码',NULL,0,NULL,NULL,NULL),
(126,'ethical hackers','道德黑客',NULL,0,NULL,NULL,NULL),
(127,'bounty = rewards','赏金, 奖励',NULL,0,NULL,NULL,NULL),
(128,'gets paid','获得报酬',NULL,0,NULL,NULL,NULL),
(129,'cyber criminals','网络罪犯',NULL,0,NULL,NULL,NULL),
(130,'power demand','电力需求',NULL,0,NULL,NULL,NULL),
(131,'can\'t be stopped','无法阻止',NULL,0,NULL,NULL,NULL),
(132,'can lead','可能导致',NULL,0,NULL,NULL,NULL),
(133,'could build','可以建造',NULL,0,NULL,NULL,NULL),
(134,'renewables (solar, wind)','可再生能源(太阳能、风能)',NULL,0,NULL,NULL,NULL),
(135,'if we act','如果我们行动',NULL,0,NULL,NULL,NULL),
(136,'could find','可以找到',NULL,0,NULL,NULL,NULL),
(137,'fusion energy (tokamak)','核聚变能(托卡马克)',NULL,0,NULL,NULL,NULL),
(138,'data centers','数据中心',NULL,0,NULL,NULL,NULL),
(139,'small modular nuclear reactors','小型模块化核反应堆',NULL,0,NULL,NULL,NULL),
(140,'meet needs','满足需求',NULL,0,NULL,NULL,NULL),
(141,'if they don\'t find','如果他们找不到',NULL,0,NULL,NULL,NULL),
(142,'we\'ll face','我们将面临',NULL,0,NULL,NULL,NULL),
(143,'skyrocketing prices','飞涨的价格',NULL,0,NULL,NULL,NULL),
(144,'near future','不久的将来',NULL,0,NULL,NULL,NULL),
(145,'BTC protocol','比特币协议(PoW)',NULL,0,NULL,NULL,NULL),
(146,'compare','比较',NULL,0,NULL,NULL,NULL),
(147,'limited emission','有限发行',NULL,0,NULL,NULL,NULL),
(148,'predetermined','预先确定的',NULL,0,NULL,NULL,NULL),
(149,'nobody can switch off','没人能关闭',NULL,0,NULL,NULL,NULL),
(150,'PoS = ETH = energy friendly','PoS = ETH = 节能',NULL,0,NULL,NULL,NULL),
(151,'virtual','虚拟的',NULL,0,NULL,NULL,NULL),
(152,'one day','有一天',NULL,0,NULL,NULL,NULL),
(153,'ETF','交易所交易基金(ETF)',NULL,0,NULL,NULL,NULL),
(154,'wasted','浪费的',NULL,0,NULL,NULL,NULL),
(155,'aimless','漫无目的的',NULL,0,NULL,NULL,NULL),
(156,'useless','无用的',NULL,0,NULL,NULL,NULL),
(157,'by','通过, 在…之前',NULL,0,NULL,NULL,NULL),
(158,'Basic Income','基本收入',NULL,0,NULL,NULL,NULL),
(159,'UBI','全民基本收入',NULL,0,NULL,NULL,NULL),
(160,'pension','养老金',NULL,0,NULL,NULL,NULL),
(161,'remain','保持, 仍然',NULL,0,NULL,NULL,NULL),
(162,'AI isn\'t good at','人工智能不擅长',NULL,0,NULL,NULL,NULL),
(163,'AI cannot take it into account','人工智能无法考虑到这一点',NULL,0,NULL,NULL,NULL),
(164,'we witness','我们见证',NULL,0,NULL,NULL,NULL),
(165,'mislead','误导',NULL,0,NULL,NULL,NULL),
(166,'it can be a problem','这可能是个问题',NULL,0,NULL,NULL,NULL),
(167,'competition','竞争',NULL,0,NULL,NULL,NULL),
(168,'AI competes','人工智能竞争',NULL,0,NULL,NULL,NULL),
(169,'cope','应付, 处理',NULL,0,NULL,NULL,NULL),
(170,'with','和, 用',NULL,0,NULL,NULL,NULL),
(171,'difficult things','困难的事',NULL,0,NULL,NULL,NULL),
(172,'manage','管理, 设法做到',NULL,0,NULL,NULL,NULL),
(173,'in a right way','以正确的方式',NULL,0,NULL,NULL,NULL),
(174,'used to take','过去常常需要',NULL,0,NULL,NULL,NULL),
(175,'access','访问权, 使用权',NULL,0,NULL,NULL,NULL),
(176,'usability','可用性',NULL,0,NULL,NULL,NULL),
(177,'I have realized','我已经意识到',NULL,0,NULL,NULL,NULL),
(179,'essay','文章, 论文',NULL,0,NULL,NULL,NULL),
(180,'betray','背叛',NULL,0,NULL,NULL,NULL),
(181,'crucial','至关重要的',NULL,0,NULL,NULL,NULL),
(182,'NATO was going to involve Ukraine','北约本打算让乌克兰卷入',NULL,0,NULL,NULL,NULL),
(183,'now US decides','现在由美国决定',NULL,0,NULL,NULL,NULL),
(184,'no US boots on the ground','美国不派地面部队',NULL,0,NULL,NULL,NULL),
(185,'rehab of Putin','为普京恢复名誉',NULL,0,NULL,NULL,NULL),
(186,'defence spending in EU','欧盟国防开支',NULL,0,NULL,NULL,NULL),
(187,'rebuild','重建',NULL,0,NULL,NULL,NULL),
(188,'interest rate','利率',NULL,0,NULL,NULL,NULL),
(189,'birth rate','出生率',NULL,0,NULL,NULL,NULL),
(190,'it wasn\'t that bad','没那么糟',NULL,0,NULL,NULL,NULL),
(191,'men','男人',NULL,0,NULL,NULL,NULL),
(192,'are not being developed','没有被开发',NULL,0,NULL,NULL,NULL),
(193,'climate','气候',NULL,0,NULL,NULL,NULL),
(194,'underestimated','被低估的',NULL,0,NULL,NULL,NULL),
(195,'will be needed','将会被需要',NULL,0,NULL,NULL,NULL),
(196,'agriculture','农业',NULL,0,NULL,NULL,NULL),
(197,'black soil','黑土',NULL,0,NULL,NULL,NULL),
(198,'money being spent','正在花的钱',NULL,0,NULL,NULL,NULL),
(199,'sentiment','情绪, 观点',NULL,0,NULL,NULL,NULL),
(200,'she wouldn\'t mind going','她不介意去',NULL,0,NULL,NULL,NULL),
(201,'suburb','郊区',NULL,0,NULL,NULL,NULL),
(202,'take it into account','考虑到这一点',NULL,0,NULL,NULL,NULL),
(203,'victims','受害者',NULL,0,NULL,NULL,NULL),
(204,'flooding','洪水',NULL,0,NULL,NULL,NULL),
(205,'resilient','有韧性的',NULL,0,NULL,NULL,NULL),
(206,'resilience','韧性, 恢复力',NULL,0,NULL,NULL,NULL),
(207,'withstand','经受住',NULL,0,NULL,NULL,NULL),
(208,'they should have come down','他们本应该下来',NULL,0,NULL,NULL,NULL),
(209,'hurricane','飓风',NULL,0,NULL,NULL,NULL),
(210,'tornado','龙卷风',NULL,0,NULL,NULL,NULL),
(211,'low temperature','低温',NULL,0,NULL,NULL,NULL),
(212,'common','常见的, 共同的',NULL,0,NULL,NULL,NULL),
(213,'got you going','让你激动起来',NULL,0,NULL,NULL,NULL),
(214,'gaslighting','煤气灯操纵(心理操纵)',NULL,0,NULL,NULL,NULL),
(215,'could have damaged','可能已经损坏',NULL,0,NULL,NULL,NULL),
(216,'exhausted','精疲力竭的',NULL,0,NULL,NULL,NULL),
(217,'not that bad','没那么糟',NULL,0,NULL,NULL,NULL),
(218,'gap','差距, 缺口',NULL,0,NULL,NULL,NULL),
(219,'in wellbeing','在幸福感方面',NULL,0,NULL,NULL,NULL),
(220,'flow','流动',NULL,0,NULL,NULL,NULL),
(221,'equal','平等的',NULL,0,NULL,NULL,NULL),
(222,'scholarship','奖学金',NULL,0,NULL,NULL,NULL),
(223,'priority','优先事项',NULL,0,NULL,NULL,NULL),
(224,'depends on','取决于',NULL,0,NULL,NULL,NULL),
(225,'burnout','职业倦怠',NULL,0,NULL,NULL,NULL),
(226,'state','状态',NULL,0,NULL,NULL,NULL),
(227,'condition','状况, 条件',NULL,0,NULL,NULL,NULL),
(228,'executed','执行的, 被处决的',NULL,0,NULL,NULL,NULL),
(229,'workforce','劳动力',NULL,0,NULL,NULL,NULL),
(230,'embrace','接受, 拥抱',NULL,0,NULL,NULL,NULL),
(231,'set apart','使与众不同',NULL,0,NULL,NULL,NULL),
(232,'walk the walk','说到做到',NULL,0,NULL,NULL,NULL),
(233,'betterment','改善',NULL,0,NULL,NULL,NULL),
(234,'involved','参与的',NULL,0,NULL,NULL,NULL),
(235,'colleagues','同事',NULL,0,NULL,NULL,NULL),
(236,'grows','增长',NULL,0,NULL,NULL,NULL),
(237,'growth','增长',NULL,0,NULL,NULL,NULL),
(238,'joint stock company','股份公司',NULL,0,NULL,NULL,NULL),
(239,'international','国际的',NULL,0,NULL,NULL,NULL),
(240,'headquarters','总部',NULL,0,NULL,NULL,NULL),
(241,'HQ','总部',NULL,0,NULL,NULL,NULL),
(242,'resided in Russia','位于俄罗斯',NULL,0,NULL,NULL,NULL),
(243,'horizontal structure','扁平化结构',NULL,0,NULL,NULL,NULL),
(244,'team lead','团队负责人',NULL,0,NULL,NULL,NULL),
(245,'above me','在我之上',NULL,0,NULL,NULL,NULL),
(246,'hierarchy','等级制度',NULL,0,NULL,NULL,NULL),
(248,'Grounding','接地',NULL,0,1,NULL,NULL),
(250,'system','系统','[ˈsɪstəm]',0,1,NULL,NULL),
(251,'Only','只, 唯一的','[ˈəʊn.li]',0,2,NULL,NULL),
(252,'Example','例子, 榜样','[əɡˈzæmpl̩]',0,1,NULL,NULL);
/*!40000 ALTER TABLE `words_cn` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `words_vi`
--

DROP TABLE IF EXISTS `words_vi`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!40101 SET character_set_client = utf8mb4 */;
CREATE TABLE `words_vi` (
  `id` int(11) NOT NULL,
  `word` varchar(100) NOT NULL,
  `translation` varchar(255) NOT NULL,
  `transcription` varchar(128) DEFAULT NULL,
  `used` tinyint(1) DEFAULT 0,
  `added_by_user_id` int(11) DEFAULT NULL,
  `example` mediumtext DEFAULT NULL,
  `example_translation` mediumtext DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_words_word` (`word`),
  KEY `idx_words_added_by` (`added_by_user_id`),
  CONSTRAINT `words_vi_ibfk_word` FOREIGN KEY (`id`) REFERENCES `words` (`id`) ON DELETE CASCADE ON UPDATE CASCADE,
  CONSTRAINT `words_vi_ibfk_added_by` FOREIGN KEY (`added_by_user_id`) REFERENCES `users` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `words_vi`
--

LOCK TABLES `words_vi` WRITE;
/*!40000 ALTER TABLE `words_vi` DISABLE KEYS */;
INSERT INTO `words_vi` VALUES
(1,'unflinchingly','không nao núng',NULL,1,NULL,'She gave an unflinchingly confident speech at the town hall meeting.','Cô ấy đã có một bài phát biểu tự tin không chút nao núng tại cuộc họp ở tòa thị chính.'),
(2,'uplifting drama','phim chính kịch truyền cảm hứng',NULL,0,NULL,'Uplifting drama filled her day with joy.','Bộ phim chính kịch truyền cảm hứng đã khiến ngày của cô ấy tràn ngập niềm vui.'),
(3,'injury','chấn thương',NULL,0,NULL,'After the fall, I was in big trouble for the knee injury.','Sau cú ngã, tôi gặp rắc rối lớn vì chấn thương đầu gối.'),
(4,'amateur','người nghiệp dư, nghiệp dư',NULL,0,NULL,NULL,NULL),
(5,'scraping','sự cạo, cạo',NULL,0,NULL,NULL,NULL),
(6,'unexpected','bất ngờ',NULL,0,NULL,NULL,NULL),
(7,'countless','vô số',NULL,0,NULL,NULL,NULL),
(8,'inspiring','truyền cảm hứng',NULL,0,NULL,NULL,NULL),
(9,'self-destruction','sự tự hủy hoại',NULL,0,NULL,NULL,NULL),
(10,'destruction','sự phá hủy',NULL,0,NULL,NULL,NULL),
(11,'to redemption','đến sự cứu chuộc',NULL,0,NULL,NULL,NULL),
(12,'wondrous','kỳ diệu',NULL,0,NULL,NULL,NULL),
(13,'devote','cống hiến, dành cho',NULL,0,NULL,NULL,NULL),
(14,'circumstances','hoàn cảnh',NULL,0,NULL,NULL,NULL),
(15,'arrangements','sự sắp xếp, sự chuẩn bị',NULL,0,NULL,NULL,NULL),
(16,'sightseeing','tham quan',NULL,0,NULL,NULL,NULL),
(17,'interchangeably','thay thế cho nhau',NULL,0,NULL,NULL,NULL),
(18,'unpredictable','khó đoán',NULL,0,NULL,NULL,NULL),
(19,'underrated','bị đánh giá thấp',NULL,0,NULL,NULL,NULL),
(20,'above','ở trên',NULL,0,NULL,NULL,NULL),
(21,'below','ở dưới',NULL,0,NULL,NULL,NULL),
(22,'walnut','quả óc chó',NULL,0,NULL,NULL,NULL),
(23,'mates','bạn bè',NULL,0,NULL,NULL,NULL),
(24,'buddy','bạn thân',NULL,0,NULL,NULL,NULL),
(25,'explicit','rõ ràng, công khai',NULL,0,NULL,NULL,NULL),
(26,'threaten','đe dọa',NULL,0,NULL,NULL,NULL),
(27,'side hustle','nghề tay trái',NULL,0,NULL,NULL,NULL),
(28,'justify','biện minh',NULL,0,NULL,NULL,NULL),
(29,'reach out','liên hệ, tìm đến',NULL,0,NULL,NULL,NULL),
(30,'for no reason','vô cớ',NULL,0,NULL,NULL,NULL),
(31,'without having to work','mà không phải làm việc',NULL,0,NULL,NULL,NULL),
(32,'in order not to go crazy','để không phát điên',NULL,0,NULL,NULL,NULL),
(33,'observe','tuân thủ, quan sát',NULL,0,NULL,NULL,NULL),
(34,'saturates','làm bão hòa',NULL,0,NULL,NULL,NULL),
(35,'liquid','chất lỏng',NULL,0,NULL,NULL,NULL),
(36,'plant','cây, nhà máy',NULL,0,NULL,NULL,NULL),
(37,'think tank','viện nghiên cứu chính sách',NULL,0,NULL,NULL,NULL),
(38,'joint fund','quỹ chung',NULL,0,NULL,NULL,NULL),
(39,'ceasefire','ngừng bắn',NULL,0,NULL,NULL,NULL),
(40,'fragile','mong manh, dễ vỡ',NULL,0,NULL,NULL,NULL),
(41,'in a matter of days','chỉ trong vài ngày',NULL,0,NULL,NULL,NULL),
(42,'Israeli war','chiến tranh Israel',NULL,0,NULL,NULL,NULL),
(43,'Hamas doesn\'t accept ceasefire','Hamas không chấp nhận ngừng bắn',NULL,0,NULL,NULL,NULL),
(44,'struggling to bridge','chật vật thu hẹp (bất đồng)',NULL,0,NULL,NULL,NULL),
(45,'global warming','sự nóng lên toàn cầu',NULL,0,NULL,NULL,NULL),
(46,'carbon capture','thu giữ carbon',NULL,0,NULL,NULL,NULL),
(47,'eliminate a lot of CO2','loại bỏ nhiều CO2',NULL,0,NULL,NULL,NULL),
(48,'oceans regulate climate','đại dương điều hòa khí hậu',NULL,0,NULL,NULL,NULL),
(49,'absorbing','hấp thụ',NULL,0,NULL,NULL,NULL),
(50,'harness','khai thác, tận dụng',NULL,0,NULL,NULL,NULL),
(51,'water sucked','nước bị hút',NULL,0,NULL,NULL,NULL),
(52,'acid added','thêm axit',NULL,0,NULL,NULL,NULL),
(53,'CO2 removed','CO2 được loại bỏ',NULL,0,NULL,NULL,NULL),
(54,'pumped back','được bơm trở lại',NULL,0,NULL,NULL,NULL),
(55,'sold','đã bán',NULL,0,NULL,NULL,NULL),
(56,'cutter','dao cắt',NULL,0,NULL,NULL,NULL),
(57,'surgery','phẫu thuật',NULL,0,NULL,NULL,NULL),
(58,'worse','tệ hơn',NULL,0,NULL,NULL,NULL),
(59,'imprisoned','bị bỏ tù',NULL,0,NULL,NULL,NULL),
(60,'sent to jail','bị tống vào tù',NULL,0,NULL,NULL,NULL),
(61,'chess','cờ vua',NULL,0,NULL,NULL,NULL),
(62,'you better run','bạn nên chạy đi',NULL,0,NULL,NULL,NULL),
(63,'robbers','bọn cướp',NULL,0,NULL,NULL,NULL),
(64,'violence','bạo lực',NULL,0,NULL,NULL,NULL),
(65,'it\'s not that easy','không dễ như vậy đâu',NULL,0,NULL,NULL,NULL),
(66,'drug dealers','kẻ buôn ma túy',NULL,0,NULL,NULL,NULL),
(67,'those who haven\'t paid','những người chưa trả tiền',NULL,0,NULL,NULL,NULL),
(68,'released','được thả',NULL,0,NULL,NULL,NULL),
(69,'concerns','mối lo ngại',NULL,0,NULL,NULL,NULL),
(70,'workarounds','cách khắc phục tạm thời',NULL,0,NULL,NULL,NULL),
(71,'restrictions','hạn chế',NULL,0,NULL,'Traffic restrictions in the city center made it difficult for people to drive to work.','Các hạn chế giao thông ở trung tâm thành phố khiến mọi người khó lái xe đi làm.'),
(72,'negotiations','đàm phán',NULL,0,NULL,NULL,NULL),
(73,'steadily','đều đặn, vững chắc',NULL,0,NULL,NULL,NULL),
(74,'encourage','khuyến khích',NULL,0,NULL,NULL,NULL),
(75,'challenge','thử thách',NULL,0,NULL,NULL,NULL),
(76,'issues resolve','vấn đề được giải quyết',NULL,0,NULL,NULL,NULL),
(77,'tactic','chiến thuật',NULL,0,NULL,NULL,NULL),
(78,'strategic','chiến lược',NULL,0,NULL,NULL,NULL),
(79,'constant','liên tục, không đổi',NULL,0,NULL,NULL,NULL),
(80,'get you closer','đưa bạn đến gần hơn',NULL,0,NULL,NULL,NULL),
(81,'responsibility','trách nhiệm',NULL,0,NULL,NULL,NULL),
(82,'dogs','những con chó',NULL,0,NULL,NULL,NULL),
(83,'Palermo','thành phố Palermo',NULL,0,NULL,NULL,NULL),
(84,'ad','quảng cáo',NULL,0,NULL,NULL,NULL),
(85,'Vatican','Tòa Thánh Vatican',NULL,0,NULL,NULL,NULL),
(86,'funerals','đám tang',NULL,0,NULL,NULL,NULL),
(87,'Pope','Giáo hoàng',NULL,0,NULL,NULL,NULL),
(88,'worshippers','tín đồ',NULL,0,NULL,NULL,NULL),
(89,'US universities','các trường đại học Mỹ',NULL,0,NULL,NULL,NULL),
(90,'endangering','gây nguy hiểm',NULL,0,NULL,NULL,NULL),
(91,'stocks are falling','cổ phiếu đang giảm',NULL,0,NULL,NULL,NULL),
(92,'major','chủ yếu, lớn',NULL,0,NULL,NULL,NULL),
(93,'loser','kẻ thất bại',NULL,0,NULL,NULL,NULL),
(94,'mourning','để tang, tang tóc',NULL,0,NULL,NULL,NULL),
(95,'grief','nỗi đau buồn',NULL,0,NULL,NULL,NULL),
(96,'subtly','một cách tinh tế',NULL,0,NULL,NULL,NULL),
(97,'stained','bị ố, bị vấy bẩn',NULL,0,NULL,NULL,NULL),
(98,'bunch','một nhóm, một bó',NULL,0,NULL,NULL,NULL),
(99,'gang','băng đảng',NULL,0,NULL,NULL,NULL),
(100,'band','ban nhạc',NULL,0,NULL,NULL,NULL),
(101,'tiny fraction','một phần rất nhỏ',NULL,0,NULL,NULL,NULL),
(102,'gig economy','nền kinh tế việc làm tự do',NULL,0,NULL,NULL,NULL),
(103,'the rest','phần còn lại',NULL,0,NULL,NULL,NULL),
(104,'outrageously','một cách quá đáng',NULL,0,NULL,NULL,NULL),
(105,'out-earn','kiếm nhiều tiền hơn',NULL,0,NULL,NULL,NULL),
(106,'stack','chồng, xếp chồng',NULL,0,NULL,NULL,NULL),
(107,'exceptional','xuất sắc, đặc biệt',NULL,0,NULL,NULL,NULL),
(108,'figure','con số, nhân vật',NULL,0,NULL,NULL,NULL),
(109,'variety','sự đa dạng',NULL,0,NULL,NULL,NULL),
(110,'complementary','bổ sung cho nhau',NULL,0,NULL,NULL,NULL),
(111,'throw in more services','tặng kèm thêm dịch vụ',NULL,0,NULL,NULL,NULL),
(112,'niche','thị trường ngách',NULL,0,NULL,NULL,NULL),
(113,'scalability','khả năng mở rộng',NULL,0,NULL,NULL,NULL),
(114,'afford','đủ khả năng chi trả',NULL,0,NULL,NULL,NULL),
(115,'out of control','mất kiểm soát',NULL,0,NULL,NULL,NULL),
(116,'almost','gần như',NULL,0,NULL,NULL,NULL),
(117,'DDoS = network of bots','DDoS = mạng lưới bot',NULL,0,NULL,NULL,NULL),
(118,'simultaneously','đồng thời',NULL,0,NULL,NULL,NULL),
(119,'bottleneck','nút thắt cổ chai',NULL,0,NULL,NULL,NULL),
(120,'server fails','máy chủ gặp sự cố',NULL,0,NULL,NULL,NULL),
(121,'vulnerability','lỗ hổng',NULL,0,NULL,NULL,NULL),
(122,'backdoors','cửa hậu',NULL,0,NULL,NULL,NULL),
(123,'malware = malicious','phần mềm độc hại',NULL,0,NULL,NULL,NULL),
(124,'brute force','tấn công vét cạn',NULL,0,NULL,NULL,NULL),
(125,'hack your pass','bẻ khóa mật khẩu của bạn',NULL,0,NULL,NULL,NULL),
(126,'ethical hackers','tin tặc mũ trắng',NULL,0,NULL,NULL,NULL),
(127,'bounty = rewards','tiền thưởng',NULL,0,NULL,NULL,NULL),
(128,'gets paid','được trả tiền',NULL,0,NULL,NULL,NULL),
(129,'cyber criminals','tội phạm mạng',NULL,0,NULL,NULL,NULL),
(130,'power demand','nhu cầu điện năng',NULL,0,NULL,NULL,NULL),
(131,'can\'t be stopped','không thể ngăn chặn',NULL,0,NULL,NULL,NULL),
(132,'can lead','có thể dẫn đến',NULL,0,NULL,NULL,NULL),
(133,'could build','có thể xây dựng',NULL,0,NULL,NULL,NULL),
(134,'renewables (solar, wind)','năng lượng tái tạo (mặt trời, gió)',NULL,0,NULL,NULL,NULL),
(135,'if we act','nếu chúng ta hành động',NULL,0,NULL,NULL,NULL),
(136,'could find','có thể tìm thấy',NULL,0,NULL,NULL,NULL),
(137,'fusion energy (tokamak)','năng lượng nhiệt hạch (tokamak)',NULL,0,NULL,NULL,NULL),
(138,'data centers','trung tâm dữ liệu',NULL,0,NULL,NULL,NULL),
(139,'small modular nuclear reactors','lò phản ứng hạt nhân mô-đun nhỏ',NULL,0,NULL,NULL,NULL),
(140,'meet needs','đáp ứng nhu cầu',NULL,0,NULL,NULL,NULL),
(141,'if they don\'t find','nếu họ không tìm thấy',NULL,0,NULL,NULL,NULL),
(142,'we\'ll face','chúng ta sẽ đối mặt',NULL,0,NULL,NULL,NULL),
(143,'skyrocketing prices','giá cả tăng vọt',NULL,0,NULL,NULL,NULL),
(144,'near future','tương lai gần',NULL,0,NULL,NULL,NULL),
(145,'BTC protocol','giao thức BTC (PoW)',NULL,0,NULL,NULL,NULL),
(146,'compare','so sánh',NULL,0,NULL,NULL,NULL),
(147,'limited emission','phát hành có giới hạn',NULL,0,NULL,NULL,NULL),
(148,'predetermined','định trước',NULL,0,NULL,NULL,NULL),
(149,'nobody can switch off','không ai có thể tắt',NULL,0,NULL,NULL,NULL),
(150,'PoS = ETH = energy friendly','PoS = ETH = tiết kiệm năng lượng',NULL,0,NULL,NULL,NULL),
(151,'virtual','ảo',NULL,0,NULL,NULL,NULL),
(152,'one day','một ngày nào đó',NULL,0,NULL,NULL,NULL),
(153,'ETF','quỹ hoán đổi danh mục (ETF)',NULL,0,NULL,NULL,NULL),
(154,'wasted','lãng phí',NULL,0,NULL,NULL,NULL),
(155,'aimless','không mục đích',NULL,0,NULL,NULL,NULL),
(156,'useless','vô ích',NULL,0,NULL,NULL,NULL),
(157,'by','bằng cách, trước (thời hạn)',NULL,0,NULL,NULL,NULL),
(158,'Basic Income','thu nhập cơ bản',NULL,0,NULL,NULL,NULL),
(159,'UBI','thu nhập cơ bản phổ quát',NULL,0,NULL,NULL,NULL),
(160,'pension','lương hưu',NULL,0,NULL,NULL,NULL),
(161,'remain','vẫn còn, duy trì',NULL,0,NULL,NULL,NULL),
(162,'AI isn\'t good at','AI không giỏi về',NULL,0,NULL,NULL,NULL),
(163,'AI cannot take it into account','AI không thể tính đến điều đó',NULL,0,NULL,NULL,NULL),
(164,'we witness','chúng ta chứng kiến',NULL,0,NULL,NULL,NULL),
(165,'mislead','đánh lừa',NULL,0,NULL,NULL,NULL),
(166,'it can be a problem','đó có thể là một vấn đề',NULL,0,NULL,NULL,NULL),
(167,'competition','sự cạnh tranh',NULL,0,NULL,NULL,NULL),
(168,'AI competes','AI cạnh tranh',NULL,0,NULL,NULL,NULL),
(169,'cope','đối phó',NULL,0,NULL,NULL,NULL),
(170,'with','với',NULL,0,NULL,NULL,NULL),
(171,'difficult things','những điều khó khăn',NULL,0,NULL,NULL,NULL),
(172,'manage','quản lý, xoay xở',NULL,0,NULL,NULL,NULL),
(173,'in a right way','theo cách đúng đắn',NULL,0,NULL,NULL,NULL),
(174,'used to take','từng mất (thời gian)',NULL,0,NULL,NULL,NULL),
(175,'access','quyền truy cập',NULL,0,NULL,NULL,NULL),
(176,'usability','tính dễ sử dụng',NULL,0,NULL,NULL,NULL),
(177,'I have realized','tôi đã nhận ra',NULL,0,NULL,NULL,NULL),
(179,'essay','bài luận',NULL,0,NULL,NULL,NULL),
(180,'betray','phản bội',NULL,0,NULL,NULL,NULL),
(181,'crucial','then chốt',NULL,0,NULL,NULL,NULL),
(182,'NATO was going to involve Ukraine','NATO định kéo Ukraine vào cuộc',NULL,0,NULL,NULL,NULL),
(183,'now US decides','giờ đây Mỹ quyết định',NULL,0,NULL,NULL,NULL),
(184,'no US boots on the ground','không có lính Mỹ trên bộ',NULL,0,NULL,NULL,NULL),
(185,'rehab of Putin','phục hồi hình ảnh của Putin',NULL,0,NULL,NULL,NULL),
(186,'defence spending in EU','chi tiêu quốc phòng ở EU',NULL,0,NULL,NULL,NULL),
(187,'rebuild','xây dựng lại',NULL,0,NULL,NULL,NULL),
(188,'interest rate','lãi suất',NULL,0,NULL,NULL,NULL),
(189,'birth rate','tỷ lệ sinh',NULL,0,NULL,NULL,NULL),
(190,'it wasn\'t that bad','cũng không tệ lắm',NULL,0,NULL,NULL,NULL),
(191,'men','đàn ông',NULL,0,NULL,NULL,NULL),
(192,'are not being developed','không được phát triển',NULL,0,NULL,NULL,NULL),
(193,'climate','khí hậu',NULL,0,NULL,NULL,NULL),
(194,'underestimated','bị đánh giá thấp',NULL,0,NULL,NULL,NULL),
(195,'will be needed','sẽ cần đến',NULL,0,NULL,NULL,NULL),
(196,'agriculture','nông nghiệp',NULL,0,NULL,NULL,NULL),
(197,'black soil','đất đen',NULL,0,NULL,NULL,NULL),
(198,'money being spent','tiền đang được chi tiêu',NULL,0,NULL,NULL,NULL),
(199,'sentiment','tâm lý, quan điểm',NULL,0,NULL,NULL,NULL),
(200,'she wouldn\'t mind going','cô ấy không ngại đi',NULL,0,NULL,NULL,NULL),
(201,'suburb','ngoại ô',NULL,0,NULL,NULL,NULL),
(202,'take it into account','tính đến điều đó',NULL,0,NULL,NULL,NULL),
(203,'victims','nạn nhân',NULL,0,NULL,NULL,NULL),
(204,'flooding','lũ lụt',NULL,0,NULL,NULL,NULL),
(205,'resilient','kiên cường',NULL,0,NULL,NULL,NULL),
(206,'resilience','khả năng phục hồi',NULL,0,NULL,NULL,NULL),
(207,'withstand','chịu được',NULL,0,NULL,NULL,NULL),
(208,'they should have come down','lẽ ra họ nên xuống',NULL,0,NULL,NULL,NULL),
(209,'hurricane','bão',NULL,0,NULL,NULL,NULL),
(210,'tornado','lốc xoáy',NULL,0,NULL,NULL,NULL),
(211,'low temperature','nhiệt độ thấp',NULL,0,NULL,NULL,NULL),
(212,'common','phổ biến, chung',NULL,0,NULL,NULL,NULL),
(213,'got you going','khiến bạn hào hứng',NULL,0,NULL,NULL,NULL),
(214,'gaslighting','thao túng tâm lý',NULL,0,NULL,NULL,NULL),
(215,'could have damaged','có thể đã làm hỏng',NULL,0,NULL,NULL,NULL),
(216,'exhausted','kiệt sức',NULL,0,NULL,NULL,NULL),
(217,'not that bad','không tệ đến thế',NULL,0,NULL,NULL,NULL),
(218,'gap','khoảng cách',NULL,0,NULL,NULL,NULL),
(219,'in wellbeing','về phúc lợi',NULL,0,NULL,NULL,NULL),
(220,'flow','dòng chảy',NULL,0,NULL,NULL,NULL),
(221,'equal','bình đẳng',NULL,0,NULL,NULL,NULL),
(222,'scholarship','học bổng',NULL,0,NULL,NULL,NULL),
(223,'priority','ưu tiên',NULL,0,NULL,NULL,NULL),
(224,'depends on','phụ thuộc vào',NULL,0,NULL,NULL,NULL),
(225,'burnout','kiệt sức vì công việc',NULL,0,NULL,NULL,NULL),
(226,'state','trạng thái',NULL,0,NULL,NULL,NULL),
(227,'condition','tình trạng, điều kiện',NULL,0,NULL,NULL,NULL),
(228,'executed','được thực hiện, bị hành quyết',NULL,0,NULL,NULL,NULL),
(229,'workforce','lực lượng lao động',NULL,0,NULL,NULL,NULL),
(230,'embrace','đón nhận, ôm',NULL,0,NULL,NULL,NULL),
(231,'set apart','làm nổi bật, phân biệt',NULL,0,NULL,NULL,NULL),
(232,'walk the walk','nói đi đôi với làm',NULL,0,NULL,NULL,NULL),
(233,'betterment','sự cải thiện',NULL,0,NULL,NULL,NULL),
(234,'involved','tham gia',NULL,0,NULL,NULL,NULL),
(235,'colleagues','đồng nghiệp',NULL,0,NULL,NULL,NULL),
(236,'grows','tăng trưởng, phát triển',NULL,0,NULL,NULL,NULL),
(237,'growth','sự tăng trưởng',NULL,0,NULL,NULL,NULL),
(238,'joint stock company','công ty cổ phần',NULL,0,NULL,NULL,NULL),
(239,'international','quốc tế',NULL,0,NULL,NULL,NULL),
(240,'headquarters','trụ sở chính',NULL,0,NULL,NULL,NULL),
(241,'HQ','trụ sở chính',NULL,0,NULL,NULL,NULL),
(242,'resided in Russia','đặt tại Nga',NULL,0,NULL,NULL,NULL),
(243,'horizontal structure','cơ cấu ngang',NULL,0,NULL,NULL,NULL),
(244,'team lead','trưởng nhóm',NULL,0,NULL,NULL,NULL),
(245,'above me','ở trên tôi',NULL,0,NULL,NULL,NULL),
(246,'hierarchy','hệ thống cấp bậc',NULL,0,NULL,NULL,NULL),
(248,'Grounding','nối đất',NULL,0,1,NULL,NULL),
(250,'system','hệ thống','[ˈsɪstəm]',0,1,NULL,NULL),
(251,'Only','chỉ, duy nhất','[ˈəʊn.li]',0,2,NULL,NULL),
(252,'Example','ví dụ, tấm gương','[əɡˈzæmpl̩]',0,1,NULL,NULL);
/*!40000 ALTER TABLE `words_vi` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Dumping routines for database 'eduinfection_bot'
--
/*!40103 SET TIME_ZONE=@OLD_TIME_ZONE */;

/*!40101 SET SQL_MODE=@OLD_SQL_MODE */;
/*!40014 SET FOREIGN_KEY_CHECKS=@OLD_FOREIGN_KEY_CHECKS */;
/*!40014 SET UNIQUE_CHECKS=@OLD_UNIQUE_CHECKS */;
/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;
/*!40101 SET CHARACTER_SET_RESULTS=@OLD_CHARACTER_SET_RESULTS */;
/*!40101 SET COLLATION_CONNECTION=@OLD_COLLATION_CONNECTION */;
/*M!100616 SET NOTE_VERBOSITY=@OLD_NOTE_VERBOSITY */;

-- Dump completed on 2026-12-12 16:58:53
