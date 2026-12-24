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
    completed = dict(ChildSchedule.objects.filter(child=child).values_list('rule_id', 'completed_date'))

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

