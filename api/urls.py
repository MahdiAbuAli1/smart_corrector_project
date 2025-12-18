# api/urls.py
from django.urls import path

from .views import (
    # صفحات HTML
    DashboardView,
    OMRUploadView,
    HandwritingUploadView,
    ResultDetailView,
    ManageAnswerKeysView,
    BubbleSheetDesignerView,
    AnswerUploadView,
    ScanSessionView,
    ReportsView,
    StudentManagementView,
    ExamManagementView,
    # APIs
    OMRCorrectView, 
    OMRProcessAPIView,
    HandwritingGradeAPIView,
    AnswerKeyAPIView,
    BubbleSheetTemplateAPIView,
    TemplateElementAPIView,
    UploadAnswerKeyAPIView,
    ScanSessionAPIView,
    GeneratePDFAPIView,
    ExportReportAPIView,
    StudentAPIView,
    DepartmentAPIView,
    AcademicLevelAPIView,
    StudentExportAPIView,
    StudentBulkImportAPIView,
    ExamAPIView,
    QuestionAPIView,
    ExamExportView,
    ExamInstructionsAPIView,
)

urlpatterns = [
    # ============ صفحات HTML ============
    path('', DashboardView.as_view(), name='dashboard'),
    path('omr/upload/', OMRUploadView.as_view(), name='omr-upload'),
    path('handwriting/upload/', HandwritingUploadView.as_view(), name='handwriting-upload'),
    path('result/<int:result_id>/', ResultDetailView.as_view(), name='result-detail'),
    path('answer-keys/', ManageAnswerKeysView.as_view(), name='manage-answer-keys'),
    path('designer/', BubbleSheetDesignerView.as_view(), name='bubble-sheet-designer'),
    path('designer/<int:template_id>/', BubbleSheetDesignerView.as_view(), name='bubble-sheet-designer-edit'),
    path('answers/upload/', AnswerUploadView.as_view(), name='answer-upload'),
    path('scan/', ScanSessionView.as_view(), name='scan-session'),
    path('reports/', ReportsView.as_view(), name='reports'),
    path('students/', StudentManagementView.as_view(), name='student-management'),
    path('exams/', ExamManagementView.as_view(), name='exam-management'),
    
    # ============ API Endpoints ============
    # OMR
    path('omr/correct/', OMRCorrectView.as_view(), name='omr-correct'),
    path('omr/process/', OMRProcessAPIView.as_view(), name='omr-process'),
    
    # Handwriting
    path('handwriting/grade/', HandwritingGradeAPIView.as_view(), name='handwriting-grade'),
    
    # Answer Keys
    path('answer-keys-api/', AnswerKeyAPIView.as_view(), name='answer-keys-api'),
    path('answer-keys-api/<int:pk>/', AnswerKeyAPIView.as_view(), name='answer-key-detail'),
    
    # Templates
    path('templates/', BubbleSheetTemplateAPIView.as_view(), name='templates-api'),
    path('templates/<int:pk>/', BubbleSheetTemplateAPIView.as_view(), name='template-detail'),
    path('templates/<int:template_id>/elements/', TemplateElementAPIView.as_view(), name='template-elements'),
    path('templates/<int:template_id>/elements/<int:pk>/', TemplateElementAPIView.as_view(), name='element-detail'),
    
    # Upload Answer Keys (from files)
    path('upload-answers/', UploadAnswerKeyAPIView.as_view(), name='upload-answers-api'),
    
    # Scanning
    path('scan-sessions/', ScanSessionAPIView.as_view(), name='scan-sessions-api'),
    path('scan-sessions/<int:pk>/', ScanSessionAPIView.as_view(), name='scan-session-detail'),
    path('scan-sessions/<int:session_id>/sheets/', ScanSessionAPIView.as_view(), name='scan-sheets'),
    
    # PDF Generation
    path('generate-pdf/<int:template_id>/', GeneratePDFAPIView.as_view(), name='generate-pdf'),
    
    # Reports Export
    path('export/report/', ExportReportAPIView.as_view(), name='export-report'),
    
    # Students & Departments
    path('students-data/', StudentAPIView.as_view(), name='students-api'),
    path('students-data/<int:pk>/', StudentAPIView.as_view(), name='student-detail'),
    path('students/export/', StudentExportAPIView.as_view(), name='students-export'),
    path('students/import/', StudentBulkImportAPIView.as_view(), name='students-import'),
    path('departments/', DepartmentAPIView.as_view(), name='departments-api'),
    path('academic-levels/', AcademicLevelAPIView.as_view(), name='academic-levels-api'),
    
    # ============ Exams & Questions ============
    path('exams-api/', ExamAPIView.as_view(), name='exams-api'),
    path('exams-api/<int:pk>/', ExamAPIView.as_view(), name='exam-detail'),
    path('exams-api/<int:exam_id>/questions/', QuestionAPIView.as_view(), name='exam-questions'),
    path('exams-api/<int:exam_id>/questions/<int:pk>/', QuestionAPIView.as_view(), name='question-detail'),
    path('exams-api/<int:exam_id>/instructions/', ExamInstructionsAPIView.as_view(), name='exam-instructions'),
    path('exams/<int:exam_id>/export/<str:format_type>/', ExamExportView.as_view(), name='exam-export'),
]
