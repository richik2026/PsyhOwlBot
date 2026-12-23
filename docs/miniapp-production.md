# Mini App 0.8 — ввод в эксплуатацию

Миграция 0008 добавляет 1500 приветственных секунд один раз (включая существующие аккаунты, поскольку раньше реальный учёт отсутствовал), дневник, журнал звонков и настройки. Существующие продажи и подписки не удаляются.

## Timeweb App Platform
Ветка main, Docker Compose. Не меняйте DATABASE_URL и BOT_TOKEN.
Добавьте OPENAI_API_KEY (секрет, не отправляйте его в чат и не сохраняйте в GitHub).
OPENAI_REALTIME_MODEL по умолчанию gpt-realtime-2.1-mini, OPENAI_TEXT_MODEL gpt-4o-mini.
Чат включается при наличии YANDEX_CLOUD_API_KEY и YANDEX_CLOUD_FOLDER_ID.
Для ключа нужен доступ к текстовой генерации. YANDEX_TEXT_MODEL по умолчанию yandexgpt/latest.
При отсутствии настроек Яндекса прежний текстовый провайдер доступен только с
OPENAI_CHAT_ENABLED=true и OPENAI_API_KEY. Автоматической пересылки при ошибке нет.
Для голосового режима и чата используется backend/app/miniapp/krish_prompt.txt.
Консоль голосового агента сохраняет собственные инструкции, голос и определение пауз.
В переписке передаются до 12 недавних реплик в пределах 12 000 символов из памяти окна.
Приложение не записывает переписку в базу. Нужен положительный остаток времени,
сообщения не списывают голосовые минуты. Генерация оплачивается по тарифу провайдера.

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
Длительность ограничена доступным остатком. При закрытии потока Яндексом после 30 секунд сервер пробует открыть новый поток в том же звонке. Во время восстановления возможна пауза.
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

## Tribute — пакеты времени
Миграция 0009 только добавляет таблицы; прежние пользователи, продажи, подарочные
минуты и подписки сохраняются. Новые покупки не перезаписывают прежние права:
каждому платежу соответствует собственный пакет; одновременно действующие пакеты
расходуются по сроку окончания, самый ранний первым, подарочные минуты раньше.
Миграция 0013 устанавливает 10 бесплатных минут при первой регистрации. Старые остатки и даты
сохраняются. Нет суточного лимита. Для бессрочных покупок ends_at равен NULL.
Новые покупки на 1 и 4 часа дают 30 дней с начисления каждой покупки. Минуты на 12, 24 и 36 часов и ранее выданные бессрочные минуты не сгорают. Срок не затрагивает ответы в чате.
Встроены коды OUr, OUs, OUu, OUv, OUw для 1, 4, 12, 24, 36 часов соответственно.
Непустые переменные Timeweb имеют приоритет. Для замены товара укажите часть ссылки
после /p/ с сохранением регистра. Старые коды нужны для обработки прежних заказов.

| Переменная | Пакет | Часы | ₽ |
|---|---|---:|---:|
| TRIBUTE_PRODUCT_HOUR1 | Знакомство | 1 | 990 |
| TRIBUTE_PRODUCT_HOUR4 | Поддержка | 4 | 3290 |
| TRIBUTE_PRODUCT_HOUR12 | Гармония | 12 | 8990 |
| TRIBUTE_PRODUCT_HOUR24 | Равновесие | 24 | 15990 |
| TRIBUTE_PRODUCT_HOUR36 | Без границ | 36 | 21990 |

До появления первого проверенного основного пакета остаются прежние ссылки.
При переходе добавьте коды одновременно. Архивируйте прежние продажи в Tribute.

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

Accounts without a recorded preference default to facts and conversation topics
(revision zero). Reading settings does not record agreement acceptance. Existing
choices, including disabling memory and facts-only mode, survive login. Clearing
personal data or turning memory off deletes stored facts and summaries and
invalidates earlier session writes. Profile → Memory provides controls and export.
Voice startup shows the active setting. Up to 30 facts and 1000 topic summaries
are retained. The agent can request older topics by keyword and receives up to
15 recent summaries for context. Chat reads relevant summaries. Audio and full
transcripts are not stored. Changes take effect on the next call.
