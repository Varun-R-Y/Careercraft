from django.urls import path
from django.views.decorators.cache import never_cache
from . import views

urlpatterns = [
    path('', never_cache(views.index), name='index'),
    path('getstarted/', never_cache(views.getstarted), name='getstarted'),
    path('login/', never_cache(views.login_view), name='login'),
    path('logout/', never_cache(views.logout_view), name='logout'),
    path('dashboard/', never_cache(views.dashboard), name='dashboard'),
    path('templates/', never_cache(views.template_gallery), name='template_gallery'),
    path('resume/create/<str:template_key>/', never_cache(views.create_resume), name='create_resume'),
    path('resume/create-db/<int:template_id>/', never_cache(views.create_resume_db), name='create_resume_db'),
    path('resume/ready/', never_cache(views.resume_ready), name='resume_ready'),
    path('download/', never_cache(views.download_resume), name='download_resume'),
    path('download/all/', never_cache(views.download_all_templates), name='download_all_templates'),
    path('templates/preview/<int:template_id>/', never_cache(views.preview_template), name='preview_template'),
    path('admin-dashboard/', never_cache(views.admin_dashboard), name='admin_dashboard'),
    # Custom admin pages
    path('manage-users/', never_cache(views.manage_users), name='manage_users'),
    path('manage-users/approve/<int:user_id>/', never_cache(views.approve_user), name='approve_user'),
    path('manage-users/delete/<int:user_id>/', never_cache(views.delete_user), name='delete_user'),
    path('manage-templates/', never_cache(views.manage_templates), name='manage_templates'),
    path('manage-templates/add/', never_cache(views.add_template), name='add_template'),
    path('manage-templates/edit/<int:template_id>/', never_cache(views.edit_template), name='edit_template'),
    path('manage-templates/delete/<int:template_id>/', never_cache(views.delete_template), name='delete_template'),
    path('manage-activities/download-pdf/', never_cache(views.download_activities_pdf), name='download_activities_pdf'),
]
