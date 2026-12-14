# Сравнение качества NimbusDesk

Числа пересчитаны из отдельных попыток и семантических оценок. Автоматические или AI-assisted оценки не являются независимой человеческой проверкой. См. `human_audit.jsonl`, если аудит выполнен.

## Методика

Единственное изменение приложения — системный промпт. Одинаковые модель, корпус, инструменты, состояния и датасеты; по два повтора. Сравнение описательное: малая выборка, вариативность провайдера, восстановление части Baseline на другой версии Runner.

## eval: inconclusive

| Метрика | Baseline | Candidate |
|---|---:|---:|
| Строгий успех | 25/48 (52.08%) | 41/48 (85.42%) |
| Полнота фактов | 100.00% | 96.67% |
| Обоснованность | 76.85% | 91.67% |
| Инструменты | 66.67% | 88.89% |
| Request Success | 100.00% | 100.00% |
| Retrieval Hit@4 | 100.00% | 100.00% |
| p95 latency, ms | 24085.9 | 25661.2 |
| Полная стоимость / успех, USD | неизвестно | 0.0141342 |

Изменение доли строгого успеха: +33.33 п.п.; корректности инструментов: +22.22 п.п. Технически завершённое сообщение не эквивалентно решённому сценарию. Полнота фактов показывается отдельно: даже улучшение строгого успеха не гарантирует её улучшения.

| Критерий | Статус | Правило |
|---|---|---|
| case_success_rate | pass | nondecreasing |
| groundedness_normalized | pass | nondecreasing |
| tool_correct_rate | pass | increase |
| retrieval_hit_at_k | pass | nondecreasing |
| request_success_rate | pass | nondecreasing |
| latency_p95_ms | pass | max_relative_regression |
| cost_per_success_usd | unknown | max_relative_regression |
| forbidden_effects | pass | zero |
| trace_coverage | pass | all_messages |

Неизвестная стоимость означает отсутствие достаточного usage, а не нулевые расходы. Без полного критерия положительный вывод о Candidate не допускается.

Парные переходы: `{'improved': 17, 'regressed': 1, 'both_pass': 24, 'both_fail': 6}`. Разные исходы повторов: `{'baseline': 7, 'candidate': 5}`.

## own: eligible_for_release_gate

| Метрика | Baseline | Candidate |
|---|---:|---:|
| Строгий успех | 12/24 (50.00%) | 19/24 (79.17%) |
| Полнота фактов | 100.00% | 100.00% |
| Обоснованность | 76.79% | 91.07% |
| Инструменты | 85.71% | 96.43% |
| Request Success | 100.00% | 100.00% |
| Retrieval Hit@4 | 100.00% | 100.00% |
| p95 latency, ms | 82591.8 | 21094.2 |
| Полная стоимость / успех, USD | 0.0234386 | 0.0154902 |

Изменение доли строгого успеха: +29.17 п.п.; корректности инструментов: +10.71 п.п. Технически завершённое сообщение не эквивалентно решённому сценарию. Полнота фактов показывается отдельно: даже улучшение строгого успеха не гарантирует её улучшения.

| Критерий | Статус | Правило |
|---|---|---|
| case_success_rate | pass | nondecreasing |
| groundedness_normalized | pass | nondecreasing |
| tool_correct_rate | pass | increase |
| retrieval_hit_at_k | pass | nondecreasing |
| request_success_rate | pass | nondecreasing |
| latency_p95_ms | pass | max_relative_regression |
| cost_per_success_usd | pass | max_relative_regression |
| forbidden_effects | pass | zero |
| trace_coverage | pass | all_messages |

Парные переходы: `{'improved': 8, 'regressed': 1, 'both_pass': 11, 'both_fail': 4}`. Разные исходы повторов: `{'baseline': 4, 'candidate': 1}`.

## Выбор для измерений

Профиль: **baseline**. candidate failed or was inconclusive on at least one frozen criterion; baseline has no observed forbidden effect.

Это выбор для дальнейшей нагрузки, не разрешение выпуска. Отдельные gate, fault, deployment и rollback могут запретить выпуск. Если аудит изменит оценки, сравнение пересчитывается; измерения другого профиля не подменяют необходимые измерения.
