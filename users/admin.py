from django.contrib import admin
from .models import Resume, Activity, ResumeTemplate, UserProfile

admin.site.register(ResumeTemplate)
admin.site.register(Resume)
admin.site.register(Activity)
admin.site.register(UserProfile)
