# Submission RC1: дополнения поверх frozen 0.15.2

## Архитектурное решение

Не редактировать `src/`, frozen `Makefile`, Dockerfile, конфигурации, prompts, data,
`evaluation/*.py`, зависимости и `experiment.json` после частичного holdout. RC1 — оболочка
сдачи; пакет Python остаётся 0.15.2, HTTP metadata унаследована (0.15.1). Изменение
версии lock-файла или API metadata нарушило бы исходные контрольные суммы.

`GNUmakefile` включает исходные Make targets. `submission/cli.py` использует отдельную
host-стадию с flock, registry и валидацией frozen-протокола. `stages.py` выбирает точные
matching manifests, не перезапускает завершённые прогоны, импортирует только
проверенную legacy recovery, подготавливает ручную разметку, вызывает существующий
компаратор. Отдельные helper scripts не меняют агентное поведение.

## Компоненты

- `common.py`: блокировки, временный Stack, metadata/checksum, изоляция, cleanup.
- `checks.py`: тесты в отдельном disposable Docker project с логами, без реальной LLM;
  `fault_trace.py` сохраняет in-process controlled trace и проверяет его фактический исход.
- `load_client.py` выполняется внутри контейнера, HTTP SSE + ThreadPoolExecutor, общий
  измеряемый интервал, три warmup, 30 запросов; `load.py` сохраняет каждую запись, собирает
  метрики, проверяет реальные overlap, runtime, следы запрещённых данных и снимки состояния.
- `deployment.py`: health, идемпотентный seed, обновлённый временный корпус и восстановление;
  внешний индекс и обычные данные не затрагиваются.
- `rollback.py`: переключение config, пересоздание только app, один диалог и журнал,
  фактические prompt fingerprints; изолированный synthetic stack.
- `gate.py`: frozen сравнение обоих splits, отдельная predeclared load policy, offline checks,
  semantic release smoke, rollback, выбор или отказ выпуска. Неизвестные метрики не считаются PASS.
- `report.py`: экспорт конкретных зарегистрированных отчётов, исходных измерений, четырёх
  трасс, recovery и фактических метрик в структуру REPORT_TEMPLATE. Проверка completeness,
  checksum и локальных credentials, итоговая упаковка исходников и curated evidence.
- `tests/test_submission_faults.py`: восемь новых управляемых тестов.
- `submission/tests/test_submission.py`: десять host unit tests (synthetic fixtures, не реальные результаты).

## Ограничения

Docker unavailable в среде авторинга, реальные load/deployment/rollback не проверены.
Строгая независимость частичного Baseline ограничена изменением startup scheduling
0.15.1 -> 0.15.2; компаратор сохраняет это ограничение. Семантические оценки только после
проверки человеком. Partial load сохранён, но отдельные запросы уровня не resume из-за
целостности throughput. Последовательный отчёт не гарантирует прохождение gate, при критических
ошибках нужен разбор. Источник тарифов/дата записаны в .env.example, фактический счёт не проверен.
Полная production-безопасность не доказана синтетическим набором. Предметные Skills отложены.
