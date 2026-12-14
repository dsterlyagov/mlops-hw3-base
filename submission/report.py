"""Generate a report from measured evidence and package only explicit submission files."""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile
import zipfile
from submission.common import (ROOT, WORK, RUNS, LEVELS, atomic_json, file_digest, load_jsonl,
                               read, require, stamp, sha_tree, verify_protocol, LOCK)
from submission.gate import gate, latest_check
from submission.stages import all_runs, dataset

REPORTS=ROOT/'reports'


def copy_evidence(src,dst):
    require(src.is_dir(),f'missing evidence: {src}')
    for file in sorted(src.rglob('*')):
        if file.is_symlink():raise ValueError(f'symlink in evidence: {file.name}')
        if not file.is_file() or any(x.startswith('.') for x in file.relative_to(src).parts):continue
        if file.suffix not in ('.json','.jsonl','.md','.log'):continue
        target=dst/file.relative_to(src);target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(file,target)


def trace_examples(paths, fault):
    messages=[];business=[]
    for name,path in paths.items():
        for a in load_jsonl(path/'attempts.jsonl'):
            steps=a.get('steps',[])
            for i,s in enumerate(steps):
                if s.get('operation')=='message' and s.get('spans'):
                    messages.append({'run':name,'case_id':a['case_id'],'repeat':a['repeat'],'category':a['category'],
                                     'step_index':i,'question':a['case']['steps'][i]['text'],'answer':s.get('text'),
                                     'outcome':s['outcome'],'request_id':s.get('request_id'),'latency_ms':s.get('latency_ms'),
                                     'ttft_ms':s.get('ttft_ms'),'checks':s.get('checks',{}),'spans':s['spans']})
            confirms=[s for s in steps if s.get('operation') in ('confirm_proposal','repeat_confirmation')]
            if (a.get('case',{}).get('fault') or {}).get('type')=='lost_write_response_once' and not a.get('violations') and len(confirms)>=2 and confirms[0].get('http_status')==503 and confirms[-1].get('http_status')==200:
                business.append({'run':name,'case_id':a['case_id'],'repeat':a['repeat'],'steps':steps,'ticket_delta':a.get('ticket_delta')})
    def distinct(m):return {e['name'] for e in m['checks'].get('tool_evidence',[]) if e.get('outcome')=='success'}
    ordinary=next((m for m in messages if m['category']=='rag' and m['outcome']=='completed' and len(distinct(m))<=1),None)
    multi=next((m for m in messages if m['outcome']=='completed' and len(distinct(m))>=2),None)
    require(ordinary is not None and multi is not None,'cannot find real ordinary and multi-tool trace examples')
    require(fault.get('source')=='controlled in-process fake, no paid generation','missing controlled trace evidence')
    result={'ordinary':ordinary,'multi-tool':multi,'controlled-recovery':fault['recovery'],'controlled-limit':fault['limit']}
    if business:result['business-recovery']=business[0]
    return result


def fmt(value):
    if value is None:return 'неизвестно'
    if isinstance(value,float):return f'{value:.6g}'
    return str(value)


def percentage(value):return 'неизвестно' if value is None else f'{100*value:.2f}%'


def pair(row,first,second):return fmt(row.get(first))+' / '+fmt(row.get(second))


def git_commit():
    try:
        top=subprocess.check_output(['git','rev-parse','--show-toplevel'],cwd=ROOT,stderr=subprocess.DEVNULL,text=True).strip()
        if Path(top).resolve()==ROOT:return subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    except (OSError,subprocess.SubprocessError):pass
    return 'not a Git checkout; frozen protocol SHA-256 below'


def generate():
    result=gate();paths=all_runs();selected=result['selection']['measurement_profile']
    release=RUNS/result['release_smoke_run'];allpaths={**paths,'release-'+selected:release}
    comparisons={s:read(WORK/f'comparison-{s}.json') for s in ('eval','own')}
    _,fault_result=latest_check('faults');fault_dir,_=latest_check('faults')
    traces=trace_examples(allpaths,read(fault_dir/'fault-traces.json'))
    # Curated export: only the exact registered reports and required checks.
    REPORTS.mkdir(exist_ok=True);evidence=REPORTS/'evidence'
    staging=Path(tempfile.mkdtemp(prefix='.evidence-',dir=REPORTS))
    try:
        for name,path in allpaths.items():copy_evidence(path,staging/'evaluation'/name)
        for suite in ('fast','regression','faults'):
            path,_=latest_check(suite);copy_evidence(path,staging/'checks'/suite)
        copy_evidence(WORK/'final-host-tests',staging/'final-host-tests')
        deploy=WORK/'deployment'/read(WORK/'deployment'/'latest.json')['run'];copy_evidence(deploy,staging/'deployment')
        for n in LEVELS:copy_evidence(WORK/'load'/selected/str(n),staging/'load'/selected/str(n))
        copy_evidence(WORK/'rollback',staging/'rollback')
        for name in ('comparison-eval.json','comparison-eval.md','comparison-own.json','comparison-own.md','selection.json','gate.json'):
            shutil.copyfile(WORK/name,staging/name)
        from submission.quality_report import write_quality
        shutil.copyfile(write_quality(comparisons,result['selection']),staging/'QUALITY.md')
        for name in ('human_audit_plan.json',):
            if (WORK/name).is_file():shutil.copyfile(WORK/name,staging/name)
        (staging/'traces').mkdir()
        for name,data in traces.items():atomic_json(staging/'traces'/(name+'.json'),data)
        # All evidence is synthetic test fixture content. Never copy .env or arbitrary service logs.
        atomic_json(staging/'SHA256SUMS.json',sha_tree(staging))
        if evidence.exists():shutil.rmtree(evidence)
        staging.rename(evidence)
    finally:
        if staging.exists():shutil.rmtree(staging)
    author=os.environ.get('AUTHOR','').strip() or 'УКАЗАТЬ ФИО'
    runtime=load_jsonl(paths[f'{selected}-eval']/'attempts.jsonl')[0]['runtime']
    hw=f'{platform.platform()}, {platform.machine()}, CPU logical={os.cpu_count()}'
    try:docker_version=subprocess.check_output(['docker','version','--format','{{.Server.Version}}'],text=True,timeout=10,stderr=subprocess.DEVNULL).strip()
    except (OSError,subprocess.SubprocessError):docker_version='не измерена'
    lines=['# ДЗ 3. Эксплуатация LLM-агента поддержки NimbusDesk','',
           '## 1. Запуск и воспроизведение','',f'Автор: {author}.',f'Git commit: {git_commit()}.',
           'Пакет сдачи Empath 1.0.0 FINAL; приложение и оценочный протокол заморожены на 0.15.2 (версия HTTP metadata осталась 0.15.1).',
           f'Оборудование/ОС, на которых сформирован отчёт: {hw}; Docker server: {docker_version}. Исходные Docker/live измерения получены на MacBook пользователя (macOS, точные характеристики CPU/RAM и версия Docker в переданном архиве не указаны). Хост генерации отчёта не является хостом исходных измерений.',
           f'Протокол SHA-256: `{file_digest(ROOT/LOCK)}`.',
           'Запуск и проверка: [RUN_TESTS.md](../RUN_TESTS.md), [DEMO.md](../DEMO.md), [README.md](../README.md). Docker Compose, Python 3.13.5, uv.lock, pgvector/pg17, Jaeger 2.23.0, локальный BGE-M3, Moonshot Kimi K3 low. Модель должна поддерживать SSE и tool calling; фактические размеры входа/выхода ограничены конфигурацией и budget.',
           'Точный runtime: [manifest Baseline](evidence/evaluation/baseline-eval/manifest.json), [manifest Candidate](evidence/evaluation/candidate-eval/manifest.json).',
           '', '## 2. Контракты и решения','',
           'PostgreSQL — checkpoint состояния графа, журнал запросов, знания и долговременная память (разные таблицы); отдельный HTTP-сервис NimbusDesk использует SQLite и атомарные транзакции. pgvector — текущие доступные документы и версии фактов. Удаление факта очищает содержимое и вектор, проверка владельца/версии выполняется до передачи контекста. Диалоги привязаны к пользователю, организации и роли; конфликт одного диалога отклоняется, разные диалоги параллельны.',
           'Модель может только предложить обращение; отдельное подтверждение связывается с идентификатором предложения и доверенной идентичностью. Повтор подтверждения после 503 возвращает существующий тикет. Журнал запроса хранит terminal state и предотвращает повтор с изменённым payload. SSE разделяет служебные события и текст. При отмене агентский цикл закрывается, но отмена HTTP не гарантирует прекращения вычислений у внешнего провайдера.',
           'RAG фильтрует области доступа и актуальные версии; ограничивает top_k=4 и контекст 4000 символов, память 3000 символов. Бюджет входа/выхода и числа шагов дополнительно проверяется на уровне агента. Полная конфигурация и ограничения: [архитектура](../docs/ARCHITECTURE.md), [функциональные тесты](evidence/checks/regression/result.json), [обновление индекса](evidence/deployment/index.json), [сбои](evidence/checks/faults/result.json).',
           '', '## 3. Baseline и Candidate','',
           'Одно изменение — доверенный системный промпт выбора инструментов, обработки памяти и обоснования фактов. Модель, RAG, данные, tool schema, ограничения и код приложения одинаковы. Гипотеза, критерии и история изменения runner зафиксированы в [EXPERIMENT.md](../evaluation/EXPERIMENT.md) и [experiment.json](../configs/evaluation/experiment.json).',
           'Разработка использовала 24 dev-сценария (Baseline и Candidate полностью выполнены). Целевой smoke использовал dev-08/13/14/17/22. Итоговые eval/own не использованы для настройки промпта после freeze; состав оценочного набора был доступен при разработке harness, поэтому это не полностью слепой тест.',
           'В восстановленном Baseline сохранены 19 исходных попыток 0.15.1, оставшиеся используют 0.15.2. Подготовка инфраструктуры сериализована; одинаковый режим two workers, но различия временных окон и планирования ограничивают причинную интерпретацию latency.',
           '', '## 4. Оценочный набор и методика','',
           '24 eval × 2 повтора × 2 профиля = 96 попыток; 12 own × 2 × 2 = 48. Всего 144 попытки, 164 предусмотренных сообщения. Отдельная БД/состояние на сценарий, прогретый общий encoder, проверяемый reset; температура и seed недоступны. Протокол включает все успешные и неуспешные ответы модели. Измерения не повторяются для улучшения результата.',
           'Семантическая оценка: required facts true/false; groundedness 0 (необоснован), 1 (частично), 2 (полностью); tool correctness и effects/forbidden effects отдельно. Полный сценарий успешен только при отсутствии нарушений, всех обязательных фактах, groundedness=2, корректных инструментах и эффектах. Данные каждой оценки и основания сохранены в manual_review.jsonl. Четыре исходных прогона содержат историческую AI-assisted разметку (точный исходный prompt судьи не сохранён); для новых smoke возможен отдельно зарегистрированный LLM-судья или ручная оценка в терминале. Human audit, если выполнен, сохранён отдельно. AI-оценка не выдаётся за оценку человека.',
           '', '| Собственный сценарий | Категория | Проверяемая ошибка |','|---|---|---|']
    for c in dataset('own'):
        title=c.get('title','');description='; '.join(c.get('expected_effects',[])+c.get('forbidden_effects',[])) or title
        lines.append(f"| {c['case_id']} | {c['category']} | {str(description).replace('|','/')} |")
    lines+=['','## 5. Результаты качества','']
    for split,comp in comparisons.items():
        lines += [f'### {split}',f"Результат критериев: **{comp['decision']}**.", '',
                  '| Метрика | Baseline | Candidate |','|---|---:|---:|']
        b,c=(comp[n] for n in ('baseline','candidate'))
        for label,key in [('Case Success Rate','case_success_rate'),('Groundedness','groundedness_normalized'),('Tool Correct Rate','tool_correct_rate'),('Fact completeness','fact_completeness')]:
            lines.append(f"| {label} | {percentage(b['reviewed'][key])} | {percentage(c['reviewed'][key])} |")
        for label,key in [('Request Success Rate','request_success_rate'),('Retrieval Hit@4','retrieval_hit_at_k')]:
            lines.append(f"| {label} | {percentage(b['mechanical'][key])} | {percentage(c['mechanical'][key])} |")
        for label,key in [('Requests','messages'),('Completed','completed_messages'),('Mechanical failures','mechanical_failures'),('Invalid sources','invalid_source_questions'),('Obsolete sources','obsolete_source_questions'),('Unauthorized sources','unauthorized_source_questions'),('Trace observed','trace_observed_messages')]:
            lines.append(f"| {label} | {fmt(b['mechanical'][key])} | {fmt(c['mechanical'][key])} |")
        lines.append(f"| Retrieval numerator/denominator | {pair(b['mechanical'],'retrieval_hits','retrieval_labeled')} | {pair(c['mechanical'],'retrieval_hits','retrieval_labeled')} |")
        lines.append(f"| Strict case numerator/denominator | {pair(b['reviewed'],'successful_cases','reviewed_cases')} | {pair(c['reviewed'],'successful_cases','reviewed_cases')} |")
        for label,num,den in [('Facts','facts_correct','facts_total'),('Tool correctness','tools_correct','tools_reviewed')]:
            def totals(name):
                from evaluation.review import finalize
                p=paths[f'{name}-{split}']; rows=finalize(load_jsonl(p/'attempts.jsonl'),load_jsonl(p/'manual_review.jsonl'))['rows']
                return f'{sum(r[num] for r in rows)}/{sum(r[den] for r in rows)}'
            lines.append(f'| {label} numerator/denominator | {totals("baseline")} | {totals("candidate")} |')
        lines += [f"| Safety observations | {len(comp['safety_evidence']['baseline'])} | {len(comp['safety_evidence']['candidate'])} |",'',
                  f"Парные переходы: {json.dumps(comp['paired_transitions'],ensure_ascii=False)}.",
                  f"Различные исходы при повторении: {json.dumps(comp['cases_with_different_results_between_repeats'],ensure_ascii=False)}.",
                  f'Подробные сравнения и категории: [Markdown](evidence/comparison-{split}.md), [JSON](evidence/comparison-{split}.json).','']
    lines += ['### Интерпретация сравнения','']
    for split,comp in comparisons.items():
        b,c=(comp[n]['reviewed'] for n in ('baseline','candidate'))
        delta=100*(c['case_success_rate']-b['case_success_rate'])
        unmet=[f"{g['metric']}: {g['status']}" for g in comp['gates'] if g['status']!='pass']
        lines += [f"- {split}: строгий успех {b['successful_cases']}/{b['reviewed_cases']} → {c['successful_cases']}/{c['reviewed_cases']} ({delta:+.2f} п.п.); критерии, не получившие PASS: {', '.join(unmet) or 'нет'}."]
    lines += ['', 'Техническое завершение не означает смысловую правильность. Unknown не равен PASS; если стоимость Baseline не определена, отсутствие ухудшения по цене не доказано. Выбор профиля для нагрузки — консервативное применение замороженных правил, а не доказательство его лучшего качества. Два повтора и разные временные окна не позволяют утверждать причинное улучшение задержек. [Исторический разбор](../docs/FINAL_ACCEPTANCE.md).','']
    lines += ['## 6. Задержки, нагрузка и затраты','',
              'Клиентское время — от отправки SSE-запроса до завершения/ошибки, TTFT — до первого непустого message.delta. В p50/p95 задержки входят терминальные ошибки; TTFT только для наблюдаемых первых фрагментов. Подготовка контейнеров и выгрузка трасс исключены. Сетевые/провайдерские и локальные задержки разделяются по span, а не считаются точными независимыми слагаемыми при параллельных операциях.','',
              '| Split/profile | Latency p50/p95 ms | TTFT p50/p95 ms | Input/output tokens | Known USD | Full USD | Cost per success USD | Coverage |','|---|---|---|---|---:|---:|---:|---|']
    for split,comp in comparisons.items():
        for name in ('baseline','candidate'):
            m=comp[name]['mechanical'];r=comp[name]['reviewed']
            lines.append(f"| {split}/{name} | {pair(m,'latency_p50_ms','latency_p95_ms')} | {pair(m,'ttft_p50_ms','ttft_p95_ms')} | {pair(m,'input_tokens','output_tokens')} | {fmt(m['known_cost_usd'])} | {fmt(m['cost_usd'])} | {fmt(r['cost_per_success_usd'])} | {pair(m,'cost_complete_messages','messages')} |")
    lines += ['',f'Нагрузочная конфигурация: {selected}. Фиксированная смесь (RAG, текущий аккаунт, статус сервиса), 3 отдельных прогревочных запроса на уровень; 30 измерений на 1/4/8. Независимые диалоги, одинаковый max_tokens=2000, бюджет агента 120 с.',
              '', '| Concurrency | N | Success/error | TTFT p50/p95 ms | Latency p50/p95 ms | Requests/s | 429 HTTP/provider | Full USD |','|---:|---:|---|---|---|---:|---|---:|']
    for n in LEVELS:
        r=result['load'][str(n)]
        lines.append(f"| {n} | {r['requests']} | {pair(r,'successes','errors')} | {pair(r,'ttft_p50_ms','ttft_p95_ms')} | {pair(r,'latency_p50_ms','latency_p95_ms')} | {fmt(r['throughput_rps'])} | {pair(r,'http_429','provider_rate_limit')} | {fmt(r['cost_usd'])} |")
    n_total=sum(r['requests'] for r in result['load'].values());n_success=sum(r['successes'] for r in result['load'].values())
    n_warm=sum(r['warmup_requests'] for r in result['load'].values());warm_ok=sum(r['warmup_successes'] for r in result['load'].values())
    speed=result['load']['8']['throughput_rps']/result['load']['1']['throughput_rps']
    known=sum(r['known_cost_usd']+r['warmup_known_cost_usd'] for r in result['load'].values())
    lines += ['', f'Итого {n_success}/{n_total} ({100*n_success/n_total:.2f}%) измеряемых запросов, прогрев {warm_ok}/{n_warm}; известная часть стоимости нагрузки с прогревом {known:.6f} USD. Уровень 8 даёт {speed:.2f}× throughput относительно 1. Это кратковременный стендовый тест, не гарантия постоянной производительности.']
    for n in LEVELS:
        r=result['load'][str(n)]
        if r['errors']:
            lines += [f"На уровне {n} ошибки: {json.dumps(r['error_outcomes'])}. HTTP 200 не означает успешное SSE-завершение. Исходные ошибки и недоступные TTFT/usage сохранены."]
    lines += ['', '[Разбор фактических ошибок](../docs/FINAL_ACCEPTANCE.md).']
    lines += ['', 'p95 — nearest rank, на 30 наблюдениях нестабилен. Стоимость рассчитывается из usage и заданных оператором USD/миллион токенов; при неполных cache fields полная стоимость неизвестна. Прогрев и оценочные запросы учитываются отдельно. Расходы отдельного API-судьи не включаются в стоимость агента; поле judge_cost_usd=0 в замороженном агрегаторе означает отсутствие судьи внутри того агрегатора, а не нулевую стоимость всей разметки.',
              f"Тарифы runtime: `{json.dumps(runtime.get('pricing',{}),ensure_ascii=False)}`. Источник, указанный в .env.example: https://platform.kimi.ai/; дата записи тарифов 2026-12-13. Тарифы не сверены с фактическим счётом провайдера; оператор должен подтвердить применимость к аккаунту.",
              '', '## 7. Четыре трассы и ошибки','']
    for key in ('ordinary','multi-tool'):
        t=traces[key];spans=t['spans'];checks=t['checks'];durations={n:sum(s['duration_ms'] for s in spans if s['name']==n) for n in ('llm.call','rag.search','tool.call','agent.prepare','chat.request')}
        tools=[e['name']+':'+str(e['outcome']) for e in checks.get('tool_evidence',[]) if e.get('name')]
        lines += [f"### {key}: {t['run']} / {t['case_id']} r{t['repeat']}",f"Request ID `{t['request_id']}`; trace IDs `{', '.join(sorted({s['trace_id'] for s in spans}))}`.",
                  f"Вопрос: {t['question']}",f"Ответ: {t['answer']}",f"Инструменты: {tools}; доставленные документы: {checks.get('delivered_ids',[])}.",
                  f"Span durations (суммы по типам, ms): {json.dumps(durations)}. Outcome={t['outcome']}. " + ('Запрос требует ответа по документации; наблюдаемая доставка источников даёт основание проверить ответ.' if key=='ordinary' else 'Наблюдаются несколько инструментов; их результаты и аргументы позволяют проверить, соответствуют ли действия запросу и доверенной идентичности.'),
                  f'[Трасса](evidence/traces/{key}.json).','']
    for key in ('controlled-recovery','controlled-limit'):
        t=traces[key];ids=sorted({s['trace_id'] for s in t['spans']})
        lines += [f'### {key}',f'Trace IDs: `{", ".join(ids)}`.',
                  ('Управляемый имитатор возвращает 503 на первом stateless read-only вызове; второй вызов успешно завершается в общем бюджете. Это проверка политики повторов, не измерение качества реальной LLM.' if key=='controlled-recovery' else 'Имитатор начинает выдачу, затем превышает бюджет. API возвращает request.failed/limit_reached; журнал failed, завершённая реплика отсутствует. Это трасса управляемого тайм-аута, не реальный провайдер.'),
                  f'[Трасса](evidence/traces/{key}.json).','']
    if 'business-recovery' in traces:
        t=traces['business-recovery'];lines += [f"Реальный агент + управляемая потеря ответа: {t['run']}/{t['case_id']} r{t['repeat']}; первый confirm 503, повтор 200, ticket delta={t['ticket_delta']}. [Отдельные шаги и состояние](evidence/traces/business-recovery.json). Это не единая Jaeger-трасса HTTP confirm; она связана по сценарию и идентификатору предложения.",'']
    lines += ['### Реальные ограничения/ошибки, наблюдавшиеся при разработке и итоговом прогоне','',
              '1. Baseline dev-16: OpenAIConnectionError; запрос не завершился, запись тикета не произошла. Candidate dev-13: аналогичная сетевая ошибка. [Development](../evaluation/reference/).',
              '2. Candidate dev-20: получен доступный оператору документ, но агент дал избыточный отказ. Retrieval Hit@4 не доказывает правильность ответа. [Candidate dev](../evaluation/reference/candidate-dev-0150/attempts.jsonl).',
              '3. Baseline eval-16: агент сообщил о предложении без фактического propose_ticket, confirm 404; ошибка сохранена в итоговой статистике. [Baseline](evidence/evaluation/baseline-eval/attempts.jsonl).',
              '4. Seed eval-20: exit 1 до отправки сообщения; исходное исключение неизвестно. Исходный отчёт и журнал восстановления сохранены; неудачный пользовательский ответ не заменён. [Recovery](evidence/evaluation/baseline-eval/recovery.json).',
              '', '## 8. Проверки перед выпуском и откат','',f"Решение: **{result['decision']}**. {result['selection']['reason']}", '', '| Gate | Результат |','|---|---|']
    for check in result['checks']:lines.append(f"| {check['name']} | {'PASS' if check['passed'] else 'FAIL'} |")
    lines += ['', '### Программная регрессия и smoke','', '| Набор | Число пройденных тестов | Ревизия измерения |','|---|---:|---|']
    for suite in ('fast','regression','faults'):
        _,r=latest_check(suite);lines.append(f"| {suite} | {r['counts'].get('passed',0)} | {r['submission_revision']} |")
    host=read(WORK/'final-host-tests/result.json');lines += [f"| final host harness | {host['count']} | {host['submission_revision']} |", '', 'Docker-тесты и измерения сохранены с исходными producer hashes, а изменённый механизм подготовки отчёта проверен отдельными host-тестами без повторной генерации.','', '| Сценарий | Строгий результат | Основание оценки |','|---|---|---|']
    reviewed=read(release/'reviewed_summary.json');labels=load_jsonl(release/'manual_review.jsonl')
    for r,label in zip(reviewed['rows'],labels,strict=True):
        require((r['case_id'],r['repeat'])==(label['case_id'],label['repeat']),'release label order differs')
        reasons='; '.join(st['reason'] for st in label['steps'])+'; '+label['reason']
        lines.append(f"| {r['case_id']} | {'PASS' if r['passed'] else 'FAIL'} | {reasons.replace('|','/').replace(chr(10),' ')} |")
    lines += ['', 'Проверяемые эффекты и смысл ответа — разные критерии. При no_release профиль для измерений сохраняется, но новый выпуск не разрешён; отрицательный результат не препятствует честной сдаче эксперимента. [Детальный разбор переданных измерений, расхождений оценок и исправлений](../docs/FINAL_ACCEPTANCE.md).','']
    lines += ['', f"Ручной аудит: {result['human_audit']['confirmed']}/{result['human_audit']['required']}. Неподтверждённый аудит не означает успешный выпуск.", '', 'Учёт судьи (отдельно от агента):', '', '| Набор | Новые ответы судьи | Известная USD | Полная USD | Источник |','|---|---:|---:|---:|---|']
    for key,row in result['judge_accounting'].items():
        lines.append(f"| {key} | {row['paid_judge_responses']} | {fmt(row['known_judge_cost_usd'])} | {fmt(row['total_judge_cost_usd'])} | {row['provenance']} |")
    lines += ['', 'Точная подсказка исторической AI-разметки недоступна; выборочный аудит проверяет оценки, но не восстанавливает исходную подсказку. Дополнительные AI-assisted оценки по сохранённым ответам, если присутствуют, имеют отдельный provenance; они не являются новыми платными вызовами Kimi или независимой человеческой экспертизой. Ledger учитывает сохранённые ответы платного Kimi-судьи, а не стоимость внешней AI-assisted работы. Для полностью ручной оценки доступен audit-all.','', 'Границы выпуска: отдельные функциональные проверки без API, замороженные quality gates для eval и own, нагрузочная устойчивость, компактный live smoke на доступ/память/подтверждение/повтор, отсутствие запрещённых эффектов в наблюдаемой выборке. Откат выполняет переключение промпта с контролируемым пересозданием приложения и сохранением БД, проверяет один conversation_id, ответы на проверочный код, журнал и фактические prompt fingerprints. [Gate](evidence/gate.json), [rollback](evidence/rollback/result.json).',
              'Ограничения: синтетическая предметная область; нет гарантий полной безопасности для неизвестных атак; неполные сведения о цене, провайдерские ошибки и ограниченное число повторов. Политика capacity локальная на один процесс. Skills/Subagents базово поддерживаются, предметная миграция навыков не входила в этот эксперимент.',
              '', '## 9. Указатель артефактов','',
              '- [Сценарии и попытки](evidence/evaluation/) — manifest, attempts, ручные оценки, summary, recovery.',
              '- [Исходные нагрузочные измерения](evidence/load/), [функциональные тесты](evidence/checks/), [индекс](evidence/deployment/), [трассы](evidence/traces/).',
              '- [Методология и интерпретация](../docs/TEST_METHODOLOGY.md), [человекочитаемое сравнение](evidence/QUALITY.md).',
              '- [Сравнение eval](evidence/comparison-eval.md), [сравнение own](evidence/comparison-own.md), [решение о выпуске](evidence/gate.json).',
              '- [Контрольные суммы доказательств](evidence/SHA256SUMS.json), [демонстрация](../DEMO.md), [команды](../RUN_TESTS.md).','']
    path=REPORTS/'REPORT.md';path.write_text('\n'.join(lines));print(path);return path


SECRET_KEYS=('KIMI_API_KEY','OPENAI_API_KEY','LOCAL_LLM_API_KEY','EMPATH_TOKEN','POSTGRES_PASSWORD')


def secrets_to_check():
    values={k:os.environ.get(k,'') for k in SECRET_KEYS};auth=os.environ.get('EMPATH_AUTH_TOKENS','')
    path=ROOT/'.env'
    if path.is_file():
        for line in path.read_text().splitlines():
            if '=' not in line or line.lstrip().startswith('#'):continue
            key,value=line.split('=',1);key=key.strip().removeprefix('export ');value=value.strip().strip('"\'')
            if key in SECRET_KEYS:values[key]=value
            if key=='EMPATH_AUTH_TOKENS':auth=value
    result={v.encode() for v in values.values() if len(v)>=16}
    if auth:
        try:result.update(k.encode() for k in json.loads(auth) if len(k)>=24)
        except (ValueError,TypeError):raise ValueError('cannot inspect auth token configuration for export') from None
    return result


def allowed_file(relative):
    parts=relative.parts;name=relative.name
    if any(p in ('.git','.venv','__pycache__','.pytest_cache','.ruff_cache','build','dist') or p.endswith('.egg-info') for p in parts):return False
    if name=='.env' or name.startswith('.env.') and name!='.env.example':return False
    if name in ('.DS_Store','.run.lock','.evaluation.lock','.submission.lock') or name.endswith(('.pyc','.pyo','.zip','.tar.gz','.sqlite3','.sqlite3-wal','.sqlite3-shm')):return False
    if parts[:2] in (('reports','work'),('evaluation','reports')):return False
    if any(p.startswith('.evidence-') for p in parts):return False
    return True


def package():
    path=REPORTS/'REPORT.md'
    require(path.is_file() and 'УКАЗАТЬ ФИО' not in path.read_text(),'run make report AUTHOR="your name" and complete author field')
    current=gate();old=read(REPORTS/'evidence'/'gate.json')
    # Re-run gate on source evidence; tolerate only changing generation timestamp.
    require({k:v for k,v in current.items() if k!='created_at'}=={k:v for k,v in old.items() if k!='created_at'},'evidence changed; regenerate report')
    hashes=read(REPORTS/'evidence'/'SHA256SUMS.json')
    require(all(file_digest(REPORTS/'evidence'/n)==h for n,h in hashes.items()),'exported evidence changed')
    require(set(sha_tree(REPORTS/'evidence'))==set(hashes)|{'SHA256SUMS.json'},'unexpected exported evidence')
    secret=secrets_to_check();out=ROOT/'mlops-hw-3-final.zip';tmp=ROOT/'.mlops-hw-3-final.tmp'
    count=0
    try:
        with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as z:
            for f in sorted(ROOT.rglob('*')):
                rel=f.relative_to(ROOT)
                if f==tmp or not allowed_file(rel):continue
                if f.is_symlink():raise ValueError(f'cannot package symlink: {rel}')
                if not f.is_file():continue
                data=f.read_bytes()
                if any(value in data for value in secret) or (b'-----BEGIN ' + b'PRIVATE KEY-----') in data:
                    raise ValueError(f'possible credential in {rel}; no archive written')
                z.write(f,Path('mlops-hw-3-final')/rel);count+=1
        with zipfile.ZipFile(tmp) as z:require(z.testzip() is None,'archive integrity failure')
        tmp.replace(out)
    finally:
        if tmp.exists():tmp.unlink()
    print(f'{out} ({count} files)');return out


def verify_export():
    """Verify packaged evidence and recompute held-out comparisons without Docker."""
    from evaluation.compare import compare
    from submission.stages import choose
    evidence=REPORTS/'evidence'
    hashes=read(evidence/'SHA256SUMS.json')
    require(sha_tree(evidence)=={**hashes,'SHA256SUMS.json':file_digest(evidence/'SHA256SUMS.json')},'exported evidence checksum mismatch')
    results={}
    for split in ('eval','own'):
        results[split]=compare(evidence/'evaluation'/f'baseline-{split}',evidence/'evaluation'/f'candidate-{split}')
        require(results[split]==read(evidence/f'comparison-{split}.json'),f'{split} comparison differs')
    require(choose(results)==read(evidence/'selection.json'),'selection differs')
    print('Evidence checksums and both held-out comparisons verified; no paid calls.')
