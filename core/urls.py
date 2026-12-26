from django.urls import path
from . import views

app_name = 'core'

urlpatterns = [
    # ==================== PUBLIC ====================
    path('', views.home, name='home'),
    path('about/', views.about, name='about'),
    path('services/', views.services_page, name='services'),
    path('contact/', views.contact, name='contact'),

    # ==================== TEAM API (consumed by About page) ====================
    path('api/team/', views.team_api, name='team_api'),

    # ==================== AUTH ====================
    path('register/', views.register_page, name='register'),
    path('login/', views.login_page, name='login'),
    path('logout/', views.logout_page, name='logout'),
    path('profile/', views.profile, name='profile'),

    # ==================== PASSWORD RESET ====================
    path('forgot-password/', views.forgot_password, name='forgot_password'),
    path('reset-password/<str:uidb64>/<str:token>/', views.reset_password, name='reset_password'),

    # ==================== PROJECTS & CLIENTS (public) ====================
    path('projects/', views.projects_list, name='projects_list'),
    path('projects/<int:project_id>/', views.project_detail, name='project_detail'),
    path('clients/', views.clients_list, name='clients_list'),

    # ==================== DASHBOARD (admin only) ====================
    path('dashboard/', views.admin_dashboard, name='admin_dashboard'),

    path('dashboard/users/', views.admin_pending, name='admin_pending'),
    path('dashboard/users/approve/<int:user_id>/', views.admin_approve, name='admin_approve'),
    path('dashboard/users/reject/<int:user_id>/', views.admin_reject, name='admin_reject'),

    path('dashboard/clients/', views.admin_clients, name='admin_clients'),
    path('dashboard/projects/', views.admin_projects, name='admin_projects'),
    path('dashboard/team/', views.admin_team, name='admin_team'),
    path('dashboard/internships/', views.admin_internships, name='admin_internships'),
    path('dashboard/messages/', views.admin_messages, name='admin_messages'),
    path('internship/', views.internship, name='internship'),
    path('internships/<int:internship_id>/placement-letter/',
     views.download_placement_letter, name='download_placement_letter'),
path('internships/placement-letter/<str:token>/',
     views.download_placement_letter_public, name='download_placement_letter_public'),
]