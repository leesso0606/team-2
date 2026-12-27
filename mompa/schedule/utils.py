# 여러 곳에서 반복적으로 사용하는 보조 기능이나 함수를 모아두는 Python 파일
# 날짜 계산, 데이터 변환 등 공통 보조 기능
# utils.py로 분리: 여러 페이지에서 공통으로 사용하고 유지보수할 때 편리


from datetime import date, timedelta
from django.utils import timezone
from calendar import monthrange
import csv
from pathlib import Path

# 기준 날짜에 연령 단위 더하기
def add_age(base_date, value, unit):
    if unit == 'day':
        return base_date + timedelta(days=value)

    if unit == 'week':
        return base_date + timedelta(weeks=value)

    if unit == 'year':
        value *= 12

    if unit in ('month', 'year'):
        year, month = divmod(base_date.month - 1 + value, 12)
        year += base_date.year
        month += 1
        day = min(base_date.day, monthrange(year, month)[1])
        return base_date.replace(year=year, month=month, day=day)

    raise ValueError('지원하지 않는 날짜 단위입니다.')


# ---------------------------------------------------------------------------

from .models import ScheduleRule, ChildSchedule

# 아이별 건강검진 일정 계산
def get_checkup_events(child):
    events = []
    rules = ScheduleRule.objects.filter(category__in=['checkup', 'dental'])
    completed = dict(ChildSchedule.objects.filter(child=child, rule__in=rules).values_list('rule_id', 'completed_date'))

    for rule in rules:
        start_date = add_age(child.birth_date, rule.age_from, rule.age_unit)

        if rule.age_unit == 'month':
            end_date = add_age(child.birth_date, rule.age_to + 1, 'month') - timedelta(days=1)
        else:
            end_date = add_age(child.birth_date, rule.age_to, rule.age_unit)

        completed_date = completed.get(rule.rule_id)

        events.append({
            'id': rule.rule_id,
            'name': f'{rule.name} {rule.round_no}차',
            'category': rule.category,
            'date': start_date.isoformat(),
            'range_start': start_date.isoformat(),
            'range_end': end_date.isoformat(),
            'completed_date': completed_date.isoformat() if completed_date else None,
        })

    return events

# --------------------------------------------

# 일반 건강 일정 기준 ID 조회
def get_standard_rule_ids():
    file_path = Path(__file__).resolve().parent / 'data' / 'mompa_schedule_rule_guide_v0.2.csv'

    with open(file_path, encoding='utf-8-sig') as file:
        reader = csv.DictReader(file)
        return [int(row['rule_id']) for row in reader if row['display_mode'] == 'standard_reference']



# -------------------------------------------------


# 아이별 일반 예방접종 일정 계산
def get_vaccination_events(child):
    events = []
    rule_ids = get_standard_rule_ids()
    rules = ScheduleRule.objects.filter(category='vaccination', rule_id__in=rule_ids)
    completed = dict(ChildSchedule.objects.filter(child=child, rule__in=rules).values_list('rule_id', 'completed_date'))

    for rule in rules:
        start_date = add_age(child.birth_date, rule.age_from, rule.age_unit)

        if rule.age_from == rule.age_to:
            end_date = start_date
        elif rule.age_unit in ('month', 'year'):
            end_date = add_age(child.birth_date, rule.age_to + 1, rule.age_unit) - timedelta(days=1)
        else:
            end_date = add_age(child.birth_date, rule.age_to, rule.age_unit)

        completed_date = completed.get(rule.rule_id)
        previous_date = completed.get(rule.previous_rule_id)
        minimum_date = None
        note = ''

        # 선행 접종일 및 최소 접종 간격 확인
        if rule.previous_rule_id and not completed_date:
            if previous_date and rule.interval_value is not None and rule.interval_unit:
                minimum_date = add_age(previous_date, rule.interval_value, rule.interval_unit)

                if minimum_date > end_date:
                    note = ' (의료진 확인 필요)'
            else:
                note = ' (선행 기록 확인 필요)'

        events.append({
            'id': rule.rule_id,
            'name': f'{rule.name} {rule.round_no}차{note}',
            'category': rule.category,
            'date': start_date.isoformat(),
            'range_start': start_date.isoformat(),
            'range_end': end_date.isoformat(),
            'minimum_date': minimum_date.isoformat() if minimum_date else None,
            'completed_date': completed_date.isoformat() if completed_date else None,
            'read_only': False,
        })

    return events


# -------------------------------------------------------------


# 제품별 기준 번호는 실제 접종 차수 순서로 관리
PRODUCT_GROUPS = {
    'rotavirus': ('로타바이러스', '제품 모름', {
        'RV1': ('로타릭스(RV1, 1가)', [41, 42]),
        'RV5': ('로타텍(RV5, 5가)', [43, 44, 45]),
    }),
    'japanese_encephalitis': ('일본뇌염', '종류 모름', {
        'IJEV': ('불활성화 백신(IJEV)', [48, 49, 50, 51, 52]),
        'LJEV': ('약독화 생백신(LJEV)', [53, 54]),
    }),
}


# 가이드의 표시 유형과 그룹, DB의 예방접종 분류와 차수가 모두 일치해야 사용
def get_product_rules():
    path = Path(__file__).resolve().parent / 'data' / 'mompa_schedule_rule_guide_v0.2.csv'
    with open(path, encoding='utf-8-sig') as file:
        guide = {int(row['rule_id']): row for row in csv.DictReader(file)
                 if row['display_mode'] == 'product_selection'}
    rules = ScheduleRule.objects.filter(category='vaccination', pk__in=guide).in_bulk()
    products = {}
    for group, (_, _, options) in PRODUCT_GROUPS.items():
        for product, (label, ids) in options.items():
            for dose, rule_id in enumerate(ids, 1):
                rule = rules.get(rule_id)
                if rule and rule.round_no == dose and guide[rule_id]['selection_group'] == group:
                    products[rule_id] = (rule, group, product, label, guide[rule_id]['source_age'])
    return products


# 저장된 접종 기록에서 아이별 경로를 매번 다시 판단합니다.
def get_product_events(child):
    rules = get_product_rules()
    records = {record.rule_id: record for record in ChildSchedule.objects.filter(child=child, rule_id__in=rules)}
    groups = []
    events = []
    for key, (name, unknown, _) in PRODUCT_GROUPS.items():
        choices = []
        for rule_id, (rule, group, product, label, age) in rules.items():
            if group != key:
                continue
            record = records.get(rule_id)
            choices.append({
                'id': rule_id, 'group': key, 'product': product, 'label': label, 'dose': rule.round_no,
                'name': f'{rule.name} {rule.round_no}차', 'category': 'vaccination', 'age': age,
                'completed_date': record.completed_date.isoformat() if record else None,
                'record_id': record.pk if record else None,
            })
        if not choices:
            continue
        paths = {item['product'] for item in choices if item['record_id']}
        selected = next(iter(paths)) if len(paths) == 1 else ''
        mixed = len(paths) > 1
        reference = ' · '.join(f"{item['dose']}차 {item['age']}" for item in choices if item['product'] == selected)
        groups.append({'key': key, 'name': name, 'unknown': unknown, 'choices': choices,
                       'selected': selected, 'mixed': mixed, 'reference': reference})

        # 단일 경로만 표준 연령 구간으로 표시하고 혼용 시 실제 기록만 표시
        for item in choices:
            if not item['record_id'] and item['product'] != selected:
                continue
            rule = rules[item['id']][0]
            start = end = None
            if not mixed and rule.age_to is not None:
                start = add_age(child.birth_date, rule.age_from, rule.age_unit).isoformat()
                end = (add_age(child.birth_date, rule.age_to + 1, rule.age_unit) - timedelta(days=1)).isoformat()
            # 표준 연령은 월별 목록 필터에만 사용하며 특정 접종일을 생성하지 않습니다.
            events.append({**item, 'date': None, 'range_start': start, 'range_end': end, 'mixed': mixed})
    return groups, events


INFLUENZA_RULE_ID = 60


# 반복 접종은 기록별로 구분하고 달력에 실제 완료일만 전달합니다.
def get_influenza_history(child):
    records = ChildSchedule.objects.filter(
        child=child, rule_id=INFLUENZA_RULE_ID, rule__category='annual_vaccination'
    ).order_by('-completed_date', '-schedule_id')
    return [{
        'id': f'flu-{record.schedule_id}',
        'schedule_id': record.schedule_id,
        'rule_id': record.rule_id,
        'category': 'annual_vaccination',
        'name': '인플루엔자(독감)',
        'completed_date': record.completed_date.isoformat(),
    } for record in records]


# 메인페이지 다가오는 건강 일정 조회
def get_upcoming_events(child):
    today = timezone.localdate()
    events = get_checkup_events(child) + get_vaccination_events(child)
    upcoming = []

    for event in events:
        # 완료된 일정 제외
        if event['completed_date']:
            continue

        start_date = date.fromisoformat(event['range_start'])
        end_date = date.fromisoformat(event['range_end'])

        # 권장 기간이 지난 일정 제외
        if end_date < today:
            continue

        # D-day 계산
        days = (start_date - today).days

        if days > 0:
            dday = f'D-{days}'
        elif days == 0:
            dday = 'D-Day'
        else:
            dday = '기간 중'

        event['dday'] = dday
        event['start_date'] = start_date
        event['end_date'] = end_date
        event['sort_date'] = max(start_date, today)

        upcoming.append(event)

    # 진행 중이거나 가까운 일정부터 정렬
    upcoming.sort(key=lambda event: (event['sort_date'], event['end_date']))

    return upcoming[:2]

