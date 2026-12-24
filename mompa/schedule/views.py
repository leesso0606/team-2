from django.shortcuts import render, redirect
from django.utils import timezone
from child.models import Child, GrowthMeasurement
from . utils import get_checkup_events, get_vaccination_events,get_standard_rule_ids
from datetime import date
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_POST
from django.core.exceptions import ValidationError
from django.http import HttpResponseBadRequest
from member.models import Member
from .models import ScheduleRule, ChildSchedule
from django.urls import reverse
from child.utils import get_selected_child

# Create your views here.

# 유아 일정표
def child_schedule(request):
    session_id = request.session.get('session_id')

    if not session_id or not Member.objects.filter(member_id=session_id, is_active=True).exists():
        request.session.flush()
        return redirect('member:login')

    # 로그인 회원의 전체 아이 목록 및 선택된 아이 조회
    children, child = get_selected_child(request, session_id)

    # 아이별 건강 일정 조회
    schedule_events = []

    if child:
        schedule_events = get_checkup_events(child) + get_vaccination_events(child)

    print(len(schedule_events))
    # print(schedule_events)

    age_days = None
    latest_height = None
    latest_weight = None

    if child:
        age_days = (timezone.localdate() - child.birth_date).days

        records = GrowthMeasurement.objects.filter(child=child).order_by('-measured_date', '-growth_id')

        latest_height = records.filter(height_cm__isnull=False).first()

        latest_weight = records.filter(weight_kg__isnull=False).first()

    context = {
        'show_sidebar': True,
        'children': children,
        'child': child,
        'age_days': age_days,
        'latest_height': latest_height,
        'latest_weight': latest_weight,
        'schedule_events': schedule_events,
        'schedule_preview': False,
    }

    return render(request, 'child_schedule.html', context)


# ---------------------------------------------

# 건강 일정 완료 기록 및 수정
@require_POST
def schedule_complete(request):
    session_id = request.session.get('session_id')

    # 1. 로그인 회원 확인
    if not session_id or not Member.objects.filter(member_id=session_id, is_active=True).exists():
        request.session.flush()
        return redirect('member:login')

    # 2. 전달받은 데이터 확인
    try:
        child_id = int(request.POST.get('child_id', ''))
        rule_id = int(request.POST.get('rule_id', ''))
        completed_date = date.fromisoformat(request.POST.get('completed_date', ''))
    except (ValueError, TypeError):
        return HttpResponseBadRequest('입력값을 다시 확인해주세요.')

    # 3. 로그인 회원이 관리하는 아이인지 확인
    child = get_object_or_404(Child, child_id=child_id, member_id=session_id)

    # 4. 건강검진 및 구강검진 기준 조회
    rule = get_object_or_404(ScheduleRule, rule_id=rule_id, rule_id__in=get_standard_rule_ids(), category__in=['checkup', 'dental', 'vaccination'])

    # 5. 기존 완료 기록 조회
    record = ChildSchedule.objects.filter(child=child, rule=rule).first()

    # 6. 신규 등록 또는 기존 기록 수정
    if not record:
        record = ChildSchedule(child=child, rule=rule)

    record.completed_date = completed_date

    try:
        record.save()
    except ValidationError as error:
        return HttpResponseBadRequest(' / '.join(error.messages), content_type='text/plain; charset=utf-8')

    # 7. 일정관리 페이지로 이동
    return redirect('schedule:child_schedule')