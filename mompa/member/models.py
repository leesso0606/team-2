from django.db import models
import uuid

# Create your models here.

# 회원 member 테이블
class Member(models.Model):
    member_id = models.BigAutoField(primary_key=True,default=uuid.uuid4,editable=False) #회원 고유 식별자
    email = models.EmailField(max_length=254, unique=True)
    password = models.CharField(max_length=128)
    nickname = models.CharField(max_length=50)

    terms_agreed = models.BooleanField(default=False)
    age_confirmed = models.BooleanField(default=False)
    notify_agreed = models.BooleanField(default=False)
    marketing_agreed = models.BooleanField(default=False)

    identity_verified = models.BooleanField(default=False)
    identity_verified_at = models.DateTimeField(null=True, blank=True)

    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'member'

    def __str__(self):
        return self.nickname
    
