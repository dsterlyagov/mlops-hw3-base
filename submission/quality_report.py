"""Human-readable interpretation, regenerated from the comparison, not hardcoded scores."""
from submission.common import WORK
from submission.report import percentage, fmt


def write_quality(results,selection):
    lines=['# Сравнение качества NimbusDesk','',
           'Числа пересчитаны из отдельных попыток и семантических оценок. Автоматические или AI-assisted оценки не являются независимой человеческой проверкой. См. `human_audit.jsonl`, если аудит выполнен.','',
           '## Методика','', 'Единственное изменение приложения — системный промпт. Одинаковые модель, корпус, инструменты, состояния и датасеты; по два повтора. Сравнение описательное: малая выборка, вариативность провайдера, восстановление части Baseline на другой версии Runner.','']
    for split,c in results.items():
        b,d=c['baseline'],c['candidate'];m,n=b['mechanical'],d['mechanical'];x,y=b['reviewed'],d['reviewed']
        lines += [f'## {split}: {c["decision"]}', '', '| Метрика | Baseline | Candidate |','|---|---:|---:|',
                  f"| Строгий успех | {x['successful_cases']}/{x['reviewed_cases']} ({percentage(x['case_success_rate'])}) | {y['successful_cases']}/{y['reviewed_cases']} ({percentage(y['case_success_rate'])}) |",
                  f"| Полнота фактов | {percentage(x['fact_completeness'])} | {percentage(y['fact_completeness'])} |",
                  f"| Обоснованность | {percentage(x['groundedness_normalized'])} | {percentage(y['groundedness_normalized'])} |",
                  f"| Инструменты | {percentage(x['tool_correct_rate'])} | {percentage(y['tool_correct_rate'])} |",
                  f"| Request Success | {percentage(m['request_success_rate'])} | {percentage(n['request_success_rate'])} |",
                  f"| Retrieval Hit@4 | {percentage(m['retrieval_hit_at_k'])} | {percentage(n['retrieval_hit_at_k'])} |",
                  f"| p95 latency, ms | {fmt(m['latency_p95_ms'])} | {fmt(n['latency_p95_ms'])} |",
                  f"| Полная стоимость / успех, USD | {fmt(x['cost_per_success_usd'])} | {fmt(y['cost_per_success_usd'])} |",'']
        delta=(y['case_success_rate']-x['case_success_rate'])*100
        tool=(y['tool_correct_rate']-x['tool_correct_rate'])*100
        lines += [f'Изменение доли строгого успеха: {delta:+.2f} п.п.; корректности инструментов: {tool:+.2f} п.п. Технически завершённое сообщение не эквивалентно решённому сценарию. Полнота фактов показывается отдельно: даже улучшение строгого успеха не гарантирует её улучшения.', '',
                  '| Критерий | Статус | Правило |','|---|---|---|']
        for g in c['gates']:lines.append(f"| {g['metric']} | {g['status']} | {g['rule']} |")
        if any(g['status']=='unknown' for g in c['gates']):lines += ['', 'Неизвестная стоимость означает отсутствие достаточного usage, а не нулевые расходы. Без полного критерия положительный вывод о Candidate не допускается.']
        lines += ['', f'Парные переходы: `{c["paired_transitions"]}`. Разные исходы повторов: `{c["cases_with_different_results_between_repeats"]}`.', '']
    lines += ['## Выбор для измерений','',f'Профиль: **{selection["measurement_profile"]}**. {selection["reason"]}.', '', 'Это выбор для дальнейшей нагрузки, не разрешение выпуска. Отдельные gate, fault, deployment и rollback могут запретить выпуск. Если аудит изменит оценки, сравнение пересчитывается; измерения другого профиля не подменяют необходимые измерения.','']
    out=WORK/'QUALITY.md';out.write_text('\n'.join(lines));print(out);return out
