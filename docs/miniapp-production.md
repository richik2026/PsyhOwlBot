# Mini App 0.8 — ввод в эксплуатацию

Миграция 0008 добавляет 1500 приветственных секунд один раз (включая существующие аккаунты, поскольку раньше реальный учёт отсутствовал), дневник, журнал звонков и настройки. Существующие продажи и подписки не удаляются.

## Timeweb App Platform
Ветка main, Docker Compose. Не меняйте DATABASE_URL и BOT_TOKEN.
Добавьте OPENAI_API_KEY (секрет, не отправляйте его в чат и не сохраняйте в GitHub).
OPENAI_REALTIME_MODEL по умолчанию gpt-realtime-2.1-mini, OPENAI_TEXT_MODEL gpt-4o-mini.
OPENAI_CHAT_ENABLED=true — необязательное отдельное включение текстового ИИ.

После успешной миграции проверьте /health, затем откройте Mini App из Telegram
(подписанный initData необходим; аккаунт в обычном браузере недоступен).
При конфликте порта 9000 остановите прежнее приложение и запустите новую
версию; не удаляйте приложение или базу. Перед миграцией сделайте резервную копию.

## Tribute
Ссылка из существующего бота: https://t.me/tribute/app?startapp=s12Ac.
Проверьте, что это действительно тариф 60 часов / месяц за 5 000 ₽,
и что способ оплаты соответствует действующим требованиям Telegram
для цифровых услуг (Telegram Stars). Не принимайте реальные платежи,
пока не проверили интеграцию и правила платформы.

В кабинете Tribute: API Keys, создайте ключ, webhook:
https://richik2026-psyhowlbot-e78e.twc1.net/tribute/webhook
В Timeweb: TRIBUTE_API_KEY, TRIBUTE_SUBSCRIPTION_ID, TRIBUTE_PERIOD_ID.
ID берутся из каталога Creator API/подтверждённого webhook. Секрет HMAC
проверяется по сырому телу, повтор одного периода не начисляет доступ повторно.
Интеграция ожидает Creator события new_subscription / renewed_subscription,
payload.subscription_id, period_id, telegram_user_id, amount (в минорных
единицах), currency, expires_at (ISO8601 с часовым поясом), type=regular.
Проверить реальную подписанную тестовую доставку до продаж; если
формат отличается, согласовать маппинг. Отмена не лишает оплаченного срока.
Только после проверки поставьте TRIBUTE_CHECKOUT_ENABLED=true и передеплойте.
До этого покупка закрыта в интерфейсе, чтобы деньги не принимались без начисления.

## Ограничения
Платные 216000 секунд обновляются на новый оплаченный период по expires_at.
Приветственные секунды отдельны, не восстанавливаются при повторном входе
или очистке дневника. Сервер резервирует блоки до 10 секунд, при обычном
завершении возвращает неиспользованные секунды с округлением; аварийное
отключение процесса может стоить до 10 секунд. Только одно соединение
на пользователя; голос прекращается сервером, а не только таймером браузера.
Пауза/тишина в открытом разговоре входит в длительность соединения.
Один сеанс ограничен 3500 секундами (после него можно начать следующий).
Настройки голоса и характера глобальны для новых звонков и меняются только
авторизованными администраторами. В оформлении пока единственный фирменный образ.
Дневник хранит отметки по датам с регистрации. AI-заметка по запросу и согласию
получает только последние 30 реальных оценок с датами; готовые оценки
не выдаются при отсутствии API. Очистка данных не сбрасывает финансовый журнал.
Голосовые записи и транскрипты не сохраняются; долговременная память разговоров
отдельный этап. Текстовый ИИ необязателен и по умолчанию выключен.

## Проверка
GitHub Actions miniapp-tests.yml использует отдельный тестовый PostgreSQL.
Ни один тест не совершает реальные платежи и не обращается к OpenAI.
Для проверки реального голоса требуется разрешённый микрофон Telegram,
настроенный ключ OpenAI и HTTPS/WebSocket через Timeweb.

## Mini App 0.9: приветствие, рефералы и статистика
Новых миграций нет. Подписчики получают новый баннер и актуальный
остаток оплаченного пакета; подарок отображается отдельно.
Владелец видит всех пользователей; остальные активные администраторы —
только приглашённых ими. Личные беседы, заметки и дневники не выдаются.
Ссылка формируется один раз при назначении или первом открытии панели.
Код не меняется при повторных входах и повторном назначении. Старые
реферальные ссылки продолжают работать. Только первая регистрация по
валидной ссылке активного администратора создаёт атрибуцию; прямой
/start, неизвестный код, самоприглашение и повторный вход её не меняют.
BOT_USERNAME (по умолчанию PsyhOwlBot) задаёт имя бота для ссылок.

Статистика показывает остаток/расход текущего пакета и записанные оплаты
за всё время отдельно по валютам. Расчётная голосовая маржа за всё время =
записанные рублёвые оплаты за вычетом предполагаемой комиссии минус
учтённые секунды голосовых сессий × условная цена минуты.
Настройки Timeweb: ADMIN_VOICE_RUB_PER_MIN (6 для обычной Realtime,
2.5 для mini по умолчанию), ADMIN_PAYMENT_FEE_PERCENT (10 по умолчанию).
Это сценарные предположения, не счета OpenAI или Tribute. Из-за отсутствия
исторического биллинга не учитываются старые звонки до появления журнала,
расходы текстового ИИ, сервер, налоги и иные расходы. Неизвестный курс
не подменяется вымышленным. Для нерублёвых оплат маржа не рассчитывается.

## 1.0: Tribute — цифровые товары и три тарифа
Миграция 0009 только добавляет таблицы; прежние пользователи, продажи, подарочные
минуты и подписки сохраняются. Новые покупки не перезаписывают прежние права:
каждому платежу соответствует собственный пакет; одновременно действующие пакеты
расходуются по сроку окончания, самый ранний первым, подарочные минуты раньше.
Знакомство: 25 минут / 7 дней, 399 ₽. Plus: 3 600 минут / 30 дней, 4 990 ₽.
Premium: три периода по 3 600 минут / 30 дней, всего 10 800 минут (180 часов) /
90 дней, 12 990 ₽. Неиспользованные минуты периода не переносятся.
В Plus и Premium общий дневной предел всех голосовых сессий — 120 минут,
новый день по Москве. Дневной учёт начинается с миграции. Все покупки разовые.

Публичные ссылки в каталоге автора: OJY, OK0, OK1. Внимание: при проверке
карточки Premium было указано 200 часов; исправить на 180 часов до включения.
Если создаётся новый товар, задать новый код TRIBUTE_PRODUCT_PREMIUM.
Для продажи цифровых услуг внутри Telegram используем ссылку на Telegram
Stars checkout Tribute, не ссылку на оплату банковской картой в браузере.

1. В Timeweb добавить TRIBUTE_API_KEY из кабинета Tribute, не публикуя ключ.
2. Webhook: https://richik2026-psyhowlbot-e78e.twc1.net/tribute/webhook
3. Держать TRIBUTE_DIGITAL_CHECKOUT_ENABLED=false. Для проверки владельцем
   можно поставить TRIBUTE_TEST_CHECKOUT=true: только его Mini App показывает
   проверенный товар «Знакомство» (реальный платёж он подтверждает сам).
4. Проверить раздел оплаты в админ-панели. Каталог проверяется через официальный
   API автора: совпадение ссылки, цены, статуса, типа и включённых Stars.
   Если карта не подтверждена, исправить параметры товара, не обходить проверку.
5. Проверить полученный подписанный new_digital_product с purchase_id, product_id,
   telegram_user_id, amount и currency. Повторный webhook не должен начислять
   минуты повторно. Если сумма/валюта не совпадает — не открывать продажи до
   разбирательства. Возврат отнимает доступ только соответствующей покупке и
   записывает отрицательную продажу (не инициирует реальный возврат автоматически).
6. После проверки установить TRIBUTE_DIGITAL_CHECKOUT_ENABLED=true,
   TRIBUTE_TEST_CHECKOUT=false; TRIBUTE_PREMIUM_ENABLED=true только после исправления
   условий Premium. Перезапустить деплой. Старый TRIBUTE_CHECKOUT_ENABLED не открывает
   новые тарифы. Никогда не включать неподтверждённый каталог.

## Голосовой профиль Криша
Для первого запуска пополните баланс организации OpenAI, к которой относится
OPENAI_API_KEY. В Timeweb задайте OPENAI_REALTIME_MODEL=gpt-realtime-2.1-mini;
явная настройка модели сохраняет приоритет над новым значением по умолчанию.
В админ-панели → Голос и характер Совёнка доступны Cedar и Marin,
четыре прежних голоса и стиль «Живой». Для новых настроек рекомендуем Cedar,
«Заботливый»; ранее сохранённые настройки остаются неизменными.
Параметры применяются со следующего звонка. Для сравнения полной модели
установите OPENAI_REALTIME_MODEL=gpt-realtime-2.1 вручную в Timeweb; она
дороже Mini. Серверный VAD с порогом 0.62 и паузой 850 мс уменьшает
риск случайного прерывания. Аудиопакеты ждут подтверждения новой
резервации, не отправляются после исчерпания минут; плеер буферизует
160 мс и не сбрасывает очереди при обычном опережении воспроизведения. Реальную интонацию,
задержку и расходы необходимо измерить в Telegram после пополнения баланса.
Категории ошибок провайдера доступны владельцу; сырые ответы и ключи
не выдаются пользователю. Оплата Tribute и учёт минут не изменяются.

## Сохранённый голосовой агент Yandex AI Studio

Сначала создайте и проверьте агента в Agent Atelier. Сохраните модель,
промпт, голос, амплуа и настройки распознавания. Не добавляйте инструменты
или переменные в пилотного агента. В системном промпте сохраните ограничения:
Криш — ИИ, не врач или человек, не ставит диагнозы, не формирует зависимость,
при непосредственной угрозе помогает обратиться за реальной экстренной помощью.

В Timeweb задайте переменные API-сервиса:
- VOICE_OWNER_PROVIDER=yandex (для всех пользователей, по умолчанию openai; имя сохранено для совместимости)
- YANDEX_CLOUD_API_KEY — секретный ключ сервисного аккаунта с областью
  yc.ai.foundationModels.execute и ролью ai.models.user в каталоге.
- YANDEX_CLOUD_FOLDER_ID — ID каталога агента.
- YANDEX_VOICE_AGENT_ID — ID сохранённого голосового агента.
- YANDEX_REALTIME_MODEL=speech-realtime-deepseek-v4-flash
  (или точный код другой выбранной модели).

Realtime API использует сохранённый prompt.id, а не промпт OpenAI или голос
из старой админ-панели. Аудиомост переводит PCM 24 кГц Mini App в формат сохранённого агента (по умолчанию 44,1 кГц).
Бэкенд передаёт x-data-logging-enabled:false и не записывает аудио/транскрипт.
Политику хранения провайдера нужно отдельно проверить перед публичным запуском.
При ошибке не переключаем пользователей автоматически на другой платный API.
Для возврата к OpenAI установите VOICE_OWNER_PROVIDER=openai и передеплойте.

Платежи, авторизация, учёт минут и текстовые функции не меняются.
Перед передачей голоса Mini App запрашивает согласие на обработку у текущего провайдера; старый клиент без согласия на Яндекс должен обновиться. Реальная сессия и затраты не проверены.
Существующие финансовые оценки админ-панели остаются оценками OpenAI.

### Qwen voice provider
Set DASHSCOPE_API_KEY and QWEN_REALTIME_URL in the Timeweb API environment, using the workspace-specific WSS address without query parameters. Optional QWEN_REALTIME_VOICE defaults to Tina. The model is qwen3.8-omni-flash-realtime. In the Mini App admin appearance settings, select Yandex or Qwen. The selection persists in the existing settings table and applies to newly initiated calls for all users; existing calls keep their provider. The API rejects unconfigured providers and mismatched consent. Keys stay server-side; the browser continues using 24 kHz PCM and the server converts Qwen input to 16 kHz. No new database migration.

### Voice transport (PCM negotiation)

The Mini App requests one microphone channel and device/browser echo cancellation,
noise suppression and automatic gain control. Browser/WebView support varies;
no extra software gain or local voice activity gate is applied. The worklet
is enabled only after the backend acknowledges readiness. Its output is mono
signed little-endian PCM16 in 20 ms frames, with continuous sample phase and an
anti-alias filter when downsampling.

New clients request 44100 Hz for Yandex, 16000 Hz for Qwen or 24000 Hz for OpenAI.
The backend validates the requested rate and echoes it in the ready event;
old clients and old servers use 24000 Hz. Provider PCM settings are negotiated
separately, and playback remains 24000 Hz. The rate-scaled input limit preserves
the admission checks. If the browser's WebSocket queue exceeds two seconds of
PCM, the call fails visibly rather than silently dropping speech. While muted,
only zero samples are sent, allowing server VAD to finish an existing turn.
The voice agent's saved prompt, voice and VAD settings remain authoritative;
Yandex requests Russian recognition explicitly. No call audio or transcripts
are saved by this path; the Yandex request disables data logging.

Deploy backend main and GitHub Pages together; compatibility permits either
deployment order. To run focused checks: from backend,
`python -m unittest discover -s tests -p 'test_voice*.py' -v`; in gh-pages,
`node --test tests/capture-pcm.test.cjs`. These use synthetic data, not recorded
speech. Verify actual iOS/Android Telegram microphone behavior separately.

### Krish long-term memory

Migration 0010 adds per-account opt-in and up to 30 short structured facts
(200 characters each) to the existing PostgreSQL/Neon database. No new service
or API key is required. Memory is off by default. In Profile → Privacy →
Krish Memory users can enable it, request a copy, and disable it (which
deletes all stored facts). Clearing the diary and personal data deletes memory
as well. The voice agent uses a bounded function to save useful neutral facts
only, and includes saved facts in subsequent sessions. Yandex uses a system
conversation item without replacing its saved agent prompt; Qwen/OpenAI use
additional per-session instructions. Text chat can read memory but does not
automatically add facts. The current speech provider receives memory context
only after opt-in and the existing voice consent; the chat provider receives
it when the enabled text chat is used. Neither audio nor transcript events
are saved to the database. Manual changes and disabling invalidate older
session write permissions; an existing provider session may still contain
earlier context until the call ends. No automatic recovery of prior calls.
Memory functionality uses the existing database and provider credentials.
Run migrations before deployment, and verify voice function calling with
an opted-in account on each configured provider.

Migration 0011 adds a separate opt-in for conversation summaries. Existing
fact-only accounts remain fact-only until they opt in. With consent, a voice
agent can call save_topic during a call. The same topic in the same call is
updated in place. The newest 60 topic summaries per account are retained,
including an optional open question. The three newest are loaded at voice
startup. find_topic searches by keyword prefixes, with recent matches first
on ties. Chat can read matches but does not write summaries. If the model
does not call the tool or the call stops before a checkpoint, that portion
cannot be recovered. The settings screen only retrieves status by default.
Disabling memory or clearing personal data removes facts and summaries.
