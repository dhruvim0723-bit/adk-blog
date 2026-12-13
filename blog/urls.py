from django.urls import path
from . import views

urlpatterns = [
    path('', views.post_list, name='post_list'),
    path('saved/', views.saved_posts, name='saved_posts'),
    path('my-posts/', views.my_posts, name='my_posts'),
    path('profile/', views.profile_view, name='profile'),
    path('post/new/', views.post_create, name='post_create'),
    path('post/<slug:slug>/edit/', views.post_edit, name='post_edit'),
    path('post/<slug:slug>/delete/', views.post_delete, name='post_delete'),
    path('post/<slug:slug>/like/', views.toggle_like, name='toggle_like'),
    path('post/<slug:slug>/dislike/', views.toggle_dislike, name='toggle_dislike'),
    path('post/<slug:slug>/save/', views.toggle_save, name='toggle_save'),
    path('post/<slug:slug>/', views.post_detail, name='post_detail'),
    path('register/', views.register_view, name='register'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('setup-2fa/', views.setup_2fa_view, name='setup_2fa'),
    path('verify-2fa/', views.verify_2fa_view, name='verify_2fa'),
]