from django.shortcuts import render

# Create your views here.

# 로그인
def login(request):
    return render (request, 'login.html')

# 회원가입
def signup(request):
    return render (request, 'signup.html')