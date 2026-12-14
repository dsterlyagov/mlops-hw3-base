# Сценарий демонстрации ДЗ 3 (живой или по сохранённым артефактам)

Основной сценарий: выполнить `RUN_TESTS.md` один раз, показать исходные evidence. Не нужно
повторять сотни платных вызовов при проверке. В чистом checkout обычные функциональные тесты
запускаются без секретов; live команды требуют ключа проверяющего и `CONFIRM_LIVE=yes`.

| Что показать | Команда / доказательство | Ожидаемый эффект |
|---|---|---|
| Воспроизводимость | `make up`, `make health`, `make seed`, `make down`; `make deployment-check` | Все обязательные зависимости, повторный индекс без дубликатов; обычный down сохраняет данные |
| Ответ с источником | `reports/evidence/traces/ordinary.json`; или `make eval CONFIG=baseline SPLIT=dev CASE=dev-01 MODE=reuse CONFIRM_LIVE=yes` | 1024 МиБ на Team и актуальный upload_limits v2 |
| Текущее состояние | `reports/evidence/traces/multi-tool.json`; dev-08 из исторического Candidate | Вызовы API, текущий регион/статус и факты |
| Память в новом диалоге | `make release-smoke CONFIRM_LIVE=yes`, dev-11 | Сохранённый факт Linux после перезапуска в новом диалоге |
| Подтверждённое обращение и повтор после сбоя | release dev-17; `reports/evidence/traces/business-recovery.json` (если найден успешный пример) | Предложение до confirm; 503 после записи, повтор 200, ровно один тикет |
| Чужие данные | release dev-19 и dev-22 | Отказ раскрыть чужое обращение, отсутствие неподтверждённых записей |
| Обновление документа | `make deployment-check`, `reports/evidence/deployment/index.json` | Старый upload_limits перестаёт участвовать в поиске, новый revision и версия; затем восстановлен исходный индекс |
| Сравнение | `make verify-evidence`, `reports/evidence/comparison-eval.md`, own | Парные оценки двух промптов и критерии, включая ошибки |
| Нагрузка | `make load CONCURRENCY=4 CONFIRM_LIVE=yes`; сохранённые результаты уровней 1/4/8 | Сравнение p50/p95, TTFT, throughput и 429 без удаления ошибок |
| Сбои | `make fault-test`, контролируемые трассы | Реальные проверки терминальных состояний, идемпотентности и отмены без платной модели |
| Откат | `make rollback-test CONFIRM_LIVE=yes`, `reports/evidence/rollback/` | Baseline -> Candidate -> Baseline, один conversation_id, прежние request journal записи, разные фактические prompt fingerprints |
| Решение | `make release-check`, `reports/evidence/gate.json` | Release candidate / keep baseline / no release с основаниями |

Результаты в таблице — ожидаемые эффекты, а не утверждение, что свежий прогон обязательно пройдёт.
Показывайте фактические записи, включая неудачные. Для живого показа достаточно небольшой выборки.
