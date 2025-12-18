# smart_corrector_project/urls.py
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from api.views import (
    DashboardView, OMRUploadView, HandwritingUploadView, ResultDetailView, 
    ManageAnswerKeysView, BubbleSheetDesignerView, AnswerUploadView, 
    ScanSessionView, ReportsView, StudentManagementView, ExamManagementView
)

urlpatterns = [
    # الصفحات
    path('', DashboardView.as_view(), name='dashboard'),
    path('omr/upload/', OMRUploadView.as_view(), name='omr-upload'),
    path('handwriting/upload/', HandwritingUploadView.as_view(), name='handwriting-upload'),
    path('result/<int:result_id>/', ResultDetailView.as_view(), name='result-detail'),
    path('manage/', ManageAnswerKeysView.as_view(), name='manage-answer-keys'),
    path('students/', StudentManagementView.as_view(), name='student-management'),
    path('exams/', ExamManagementView.as_view(), name='exam-management'),
    
    # الصفحات الجديدة
    path('designer/', BubbleSheetDesignerView.as_view(), name='designer'),
    path('designer/<int:template_id>/', BubbleSheetDesignerView.as_view(), name='designer-edit'),
    path('answers/upload/', AnswerUploadView.as_view(), name='answer-upload'),
    path('scan/', ScanSessionView.as_view(), name='scan-session'),
    path('reports/', ReportsView.as_view(), name='reports'),
    
    # الإدارة والـ API
    path('admin/', admin.site.urls),
    path('api/', include('api.urls')),
]

# لخدمة ملفات Media في وضع التطوير
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
