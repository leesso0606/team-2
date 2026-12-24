from django.db import models
from django.core.exceptions import ValidationError
from child.models import Child, validate_not_future

# Create your models here.

# 1. 공통 건강 일정 기준
class ScheduleRule(models.Model):
    CATEGORIES = [('checkup', '건강검진'),('dental', '구강검진'),('vaccination', '예방접종'),
                ('annual_vaccination', '연간 반복 예방접종'),('risk_vaccination', '고위험군 예방접종'),]

    UNITS = [('day', '일'),('week', '주'),('month', '개월'),('year', '년'),]

    rule_id = models.BigAutoField(primary_key=True)
    category = models.CharField('일정 분류', max_length=20, choices=CATEGORIES)
    name = models.CharField('일정 이름', max_length=100)
    round_no = models.PositiveIntegerField('회차')
    age_from = models.PositiveIntegerField('시작 연령')
    age_to = models.PositiveIntegerField('종료 연령', null=True, blank=True)
    age_unit = models.CharField('연령 단위', max_length=10, choices=UNITS)
    previous_rule = models.ForeignKey('self', on_delete=models.PROTECT, null=True, blank=True, verbose_name='선행 일정')
    interval_value = models.PositiveIntegerField('접종 간격', null=True, blank=True)
    interval_unit = models.CharField('접종 간격 단위', max_length=10, choices=UNITS, null=True, blank=True)

    class Meta:
        db_table = 'schedule_rule'
        verbose_name = verbose_name_plural = '건강 일정 기준'

        constraints = [
            # 시작 연령이 종료 연령보다 클 수 없음
            models.CheckConstraint(
                condition=(
                    models.Q(age_to__isnull=True) |
                    models.Q(age_to__gte=models.F('age_from'))
                ),
                name='schedule_valid_age_range'
            ),

            # 간격 값과 단위는 함께 입력하거나 함께 NULL
            models.CheckConstraint(
                condition=(
                    models.Q(interval_value__isnull=True,interval_unit__isnull=True) |
                    (models.Q(interval_value__isnull=False) &models.Q(interval_unit__isnull=False) 
                    &~models.Q(interval_unit=''))
                ),
                name='schedule_valid_interval'
            ),

            models.UniqueConstraint(
                fields=['category', 'name', 'round_no'],name='schedule_unique_rule'
            ),
        ]

    def __str__(self):
        return f'{self.category},{self.name} ({self.round_no}회차)'


# 2. 아이별 일정 완료 기록
class ChildSchedule(models.Model):
    schedule_id = models.BigAutoField(primary_key=True)
    child = models.ForeignKey(Child, on_delete=models.PROTECT, verbose_name='대상 아이')
    rule = models.ForeignKey(ScheduleRule, on_delete=models.PROTECT, verbose_name='일정 기준')
    completed_date = models.DateField('완료일', validators=[validate_not_future])
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'child_schedule'
        verbose_name = verbose_name_plural = '건강 일정 완료 기록'

        constraints = [
            # 동일한 아이·일정·완료일의 중복 저장 방지
            models.UniqueConstraint(
                fields=['child', 'rule', 'completed_date'],
                name='child_schedule_unique_completion'
            )
        ]

    def clean(self):

        # 출생일 이전 완료 기록 방지
        if self.child_id and self.completed_date:
            if Child.objects.filter(
                pk=self.child_id,
                birth_date__gt=self.completed_date
            ).exists():
                raise ValidationError({
                    'completed_date':'아이의 출생일 이전에는 기록할 수 없습니다.'
                })

        if self.child_id and self.rule_id:
            rule = ScheduleRule.objects.filter(pk=self.rule_id).first()

            if rule:
                # 정보 안내 전용 일정은 완료 기록 생성 금지
                if (
                    rule.round_no == 0
                    and rule.category != 'annual_vaccination'
                ):
                    raise ValidationError({
                        'rule': '안내 전용 일정입니다.'
                    })

                # 일반 회차는 중복 완료 기록 방지
                if rule.category != 'annual_vaccination':
                    if ChildSchedule.objects.filter(
                        child_id=self.child_id,
                        rule_id=self.rule_id
                    ).exclude(pk=self.pk).exists():
                        raise ValidationError({
                            'rule': '이미 완료된 일정입니다.'
                        })

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.child.name} / {self.rule.name}'