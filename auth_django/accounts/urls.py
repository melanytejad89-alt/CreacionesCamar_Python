from django.urls import path

from . import views


urlpatterns = [
    path("health/", views.health, name="auth-health"),
    path("login/", views.login, name="auth-login"),
    path("register/", views.register, name="auth-register"),
    path("me/", views.me, name="auth-me"),
]
