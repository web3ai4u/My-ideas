# Telegram: публикация радара в канал и группу

Бот **не хранит** токен в репозитории. Всё — через GitHub Secrets.

## 1. Создать бота

1. Telegram → [@BotFather](https://t.me/BotFather) → `/newbot`
2. Имя и username (например `MyIdeasRadarBot`)
3. Скопируйте **токен** (вид `123456:ABC-DEF...`) — только в Secrets, не в чат

## 2. Канал

1. Создайте канал (или откройте существующий)
2. **Administrators → Add admin** → выберите бота
3. Право **Post Messages** обязательно
4. Chat id канала:
   - публичный: `@your_channel`
   - или числовой `-100…`: перешлите любой пост канала боту [@userinfobot](https://t.me/userinfobot) / [@getidsbot](https://t.me/getidsbot), либо откройте  
     `https://api.telegram.org/bot<TOKEN>/getUpdates` после того как бот добавлен и в канале было сообщение

## 3. Группа

1. Добавьте бота в группу
2. Сделайте администратором (или хотя бы право писать сообщения)
3. Напишите в группе любое сообщение
4. Узнайте `chat_id` (обычно `-100…`) через `getUpdates` или @getidsbot

## 4. Secrets в GitHub

Репозиторий **My-ideas** → **Settings → Secrets and variables → Actions → New repository secret**:

| Secret               | Значение                                                            |
| -------------------- | ------------------------------------------------------------------- |
| `TELEGRAM_BOT_TOKEN` | токен от BotFather                                                  |
| `TELEGRAM_CHAT_IDS`  | канал и группа через запятую, например `@my_channel,-1001234567890` |

Опционально (Settings → Variables, не secret):

| Variable   | Пример                       |
| ---------- | ---------------------------- |
| `SITE_URL` | `https://my-ideas.github.io` |

## 5. Когда публикует

Workflow **Sync repo journal** (ежедневно 06:00 UTC и вручную):

1. обновляет радар / journal
2. открывает PR (как раньше)
3. если заданы secrets — **сразу шлёт** сводку радара в канал и группу

Ручной прогон только публикации (после merge радара на main):

**Actions → Publish Telegram radar → Run workflow**

## 6. Что присылать ассистенту

**Не присылайте** токен и chat_id в чат.

Достаточно написать: «secrets добавил» / «токен и два chat_id в TELEGRAM_CHAT_IDS».

Если что-то не уходит — пришлите **текст ошибки** из лога Actions (без токена).
