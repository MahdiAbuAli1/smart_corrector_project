from django.shortcuts import render, redirect, get_object_or_404
from django.views import View
from django.views.generic import TemplateView
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from django.core.files.storage import default_storage
from django.conf import settings
from django.http import JsonResponse, HttpResponse, FileResponse
from django.utils import timezone
import os
import json
import logging
import io
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

from .models import (
    Exam, Student, ExamResult, HandwrittenAnswer, AnswerKey,
    BubbleSheetTemplate, TemplateElement, GeneratedSheet,
    QuestionConfig, UploadedAnswerKey, ScanSession, ScannedSheet,
    Department, AcademicLevel, Question, QuestionOption, ExamInstructions
)
from .serializers import (
    BubbleSheetTemplateSerializer, BubbleSheetTemplateListSerializer,
    TemplateElementSerializer, UploadedAnswerKeySerializer,
    ScanSessionSerializer, ScanSessionListSerializer, ScannedSheetSerializer
)
from services.omr_processor import process_omr_sheet_standalone
from services.gemini_service import GeminiHandwritingGrader
from services.file_parsers import AnswerFileParser
from services.pdf_generator import BubbleSheetPDFGenerator
from services.report_generator import ReportGenerator

logger = logging.getLogger(__name__)


class DashboardView(TemplateView):
    """الصفحة الرئيسية"""
    template_name = 'dashboard.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        
        # إحصائيات
        context['total_exams'] = Exam.objects.count()
        context['total_students'] = Student.objects.count()
        context['total_results'] = ExamResult.objects.count()
        
        # آخر النتائج
        context['recent_results'] = ExamResult.objects.select_related(
            'exam', 'student'
        ).order_by('-submitted_at')[:10]
        
        return context


class OMRUploadView(TemplateView):
    """صفحة رفع OMR"""
    template_name = 'omr_upload.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['exams'] = Exam.objects.filter(exam_type__in=['mcq', 'mixed'])
        return context


class OMRProcessAPIView(APIView):
    """API لمعالجة OMR"""
    parser_classes = (MultiPartParser, FormParser)
    
    def post(self, request, *args, **kwargs):
        try:
            # استقبال البيانات
            student_sheet_file = request.FILES.get('student_sheet')
            answer_key_data = request.POST.get('answer_key')
            student_name = request.POST.get('student_name', '')
            student_id = request.POST.get('student_id', '')
            exam_id = request.POST.get('exam_id')
            
            if not student_sheet_file or not answer_key_data:
                return Response({
                    "error": "يرجى تقديم صورة الورقة ومفتاح الإجابات"
                }, status=status.HTTP_400_BAD_REQUEST)
            
            # تحويل مفتاح الإجابات
            try:
                answer_key = json.loads(answer_key_data)
            except json.JSONDecodeError:
                return Response({
                    "error": "مفتاح الإجابات غير صحيح"
                }, status=status.HTTP_400_BAD_REQUEST)
            
            # حفظ الصورة
            file_path = default_storage.save(
                f'temp/{student_sheet_file.name}',
                student_sheet_file
            )
            full_path = os.path.join(settings.MEDIA_ROOT, file_path)
            
            try:
                # معالجة OMR
                results = process_omr_sheet_standalone(full_path, answer_key)
                
                if "error" in results:
                    return Response(results, status=status.HTTP_400_BAD_REQUEST)
                
                # حفظ النتيجة في قاعدة البيانات
                exam = None
                if exam_id:
                    exam = Exam.objects.filter(id=exam_id).first()
                
                student = None
                if student_id:
                    student, _ = Student.objects.get_or_create(
                        student_id=student_id,
                        defaults={'name': student_name}
                    )
                
                exam_result = ExamResult.objects.create(
                    exam=exam,
                    student=student,
                    student_name_temp=student_name if not student else None,
                    student_id_temp=student_id if not student else None,
                    uploaded_image=file_path,
                    score=results['summary']['final_score'],
                    total_marks=results['summary']['total_marks'],
                    percentage=(results['summary']['final_score'] / results['summary']['total_marks']) * 100,
                    answers_data=results['details'],
                    correct_count=results['summary']['correct_count'],
                    wrong_count=results['summary']['wrong_count'],
                    unanswered_count=results['summary']['unanswered_count']
                )
                
                return Response({
                    "success": True,
                    "result_id": exam_result.id,
                    "summary": results['summary'],
                    "details": results['details']
                }, status=status.HTTP_200_OK)
                
            finally:
                # حذف الملف المؤقت
                if os.path.exists(full_path):
                    default_storage.delete(file_path)
                    
        except Exception as e:
            logger.error(f"خطأ في معالجة OMR: {e}")
            import traceback
            traceback.print_exc()
            return Response({
                "error": f"حدث خطأ: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class HandwritingUploadView(TemplateView):
    """صفحة رفع الكتابة اليدوية"""
    template_name = 'handwriting_upload.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['exams'] = Exam.objects.filter(exam_type__in=['essay', 'mixed'])
        return context


class HandwritingGradeAPIView(APIView):
    """API لتصحيح الكتابة اليدوية"""
    parser_classes = (MultiPartParser, FormParser)
    
    def post(self, request, *args, **kwargs):
        try:
            # استقبال البيانات
            answer_image = request.FILES.get('answer_image')
            question_text = request.POST.get('question_text')
            model_answer = request.POST.get('model_answer')
            max_score = float(request.POST.get('max_score', 10))
            language = request.POST.get('language', 'ar')
            
            if not answer_image or not question_text or not model_answer:
                return Response({
                    "error": "يرجى تقديم جميع البيانات المطلوبة"
                }, status=status.HTTP_400_BAD_REQUEST)
            
            # حفظ الصورة
            file_path = default_storage.save(
                f'handwritten/{answer_image.name}',
                answer_image
            )
            full_path = os.path.join(settings.MEDIA_ROOT, file_path)
            
            try:
                # تصحيح باستخدام Gemini
                grader = GeminiHandwritingGrader(settings.GEMINI_API_KEY)
                result = grader.grade_essay(
                    image_path=full_path,
                    question_text=question_text,
                    model_answer=model_answer,
                    max_score=max_score,
                    language=language
                )
                
                if "error" in result:
                    return Response(result, status=status.HTTP_400_BAD_REQUEST)
                
                # حفظ في قاعدة البيانات (اختياري)
                # يمكن إضافة حفظ HandwrittenAnswer هنا
                
                return Response({
                    "success": True,
                    **result
                }, status=status.HTTP_200_OK)
                
            except Exception as e:
                logger.error(f"خطأ في التصحيح: {e}")
                return Response({
                    "error": str(e)
                }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
                
        except Exception as e:
            logger.error(f"خطأ عام: {e}")
            return Response({
                "error": f"حدث خطأ: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class ResultDetailView(TemplateView):
    """صفحة عرض النتيجة التفصيلية"""
    template_name = 'result_detail.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        result_id = kwargs.get('result_id')
        context['result'] = get_object_or_404(ExamResult, id=result_id)
        return context


# احتفظ بـ OMRCorrectView القديم للتوافق
class OMRCorrectView(APIView):
    """الـ endpoint القديم للتوافق"""
    parser_classes = (MultiPartParser, FormParser)
    
    def post(self, request, *args, **kwargs):
        student_sheet_file = request.FILES.get('student_sheet_file')
        answer_key_str = request.POST.get('answer_key')
        
        if not student_sheet_file or not answer_key_str:
            return Response({
                "error": "Both 'student_sheet_file' and 'answer_key' are required."
            }, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            answer_key = json.loads(answer_key_str)
        except json.JSONDecodeError:
            return Response({
                "error": "Invalid JSON format for 'answer_key'."
            }, status=status.HTTP_400_BAD_REQUEST)
        
        student_sheet_name = default_storage.save(student_sheet_file.name, student_sheet_file)
        student_sheet_path = os.path.join(settings.MEDIA_ROOT, student_sheet_name)
        
        try:
            results = process_omr_sheet_standalone(student_sheet_path, answer_key)
            if "error" in results:
                return Response(results, status=status.HTTP_400_BAD_REQUEST)
            return Response(results, status=status.HTTP_200_OK)
        except Exception as e:
            logger.error(f"Processing error: {e}")
            return Response({
                "error": f"An unexpected error occurred: {str(e)}"
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        finally:
            if os.path.exists(student_sheet_path):
                default_storage.delete(student_sheet_name)


class ManageAnswerKeysView(TemplateView):
    """صفحة المعلم لإدارة مفاتيح الإجابات"""
    template_name = 'manage_answer_keys.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['exams'] = Exam.objects.prefetch_related('answer_keys').all()
        return context


class AnswerKeyAPIView(APIView):
    """API لإدارة مفاتيح الإجابات"""
    
    def get(self, request, pk=None, *args, **kwargs):
        """جلب الامتحانات ومفاتيح الإجابات"""
        try:
            if pk:
                # جلب مفتاح محدد
                answer_key = get_object_or_404(AnswerKey, id=pk)
                return Response({
                    "id": answer_key.id,
                    "exam_id": answer_key.exam_id,
                    "model_name": answer_key.model_name,
                    "answers": answer_key.answers
                })
            else:
                # جلب كل الامتحانات مع مفاتيحها
                exams = Exam.objects.prefetch_related('answer_keys').all()
                data = []
                for exam in exams:
                    exam_data = {
                        "id": exam.id,
                        "name": exam.name,
                        "description": exam.description,
                        "total_questions": exam.total_questions,
                        "exam_type": exam.exam_type,
                        "answer_keys": [
                            {
                                "id": key.id,
                                "model_name": key.model_name,
                                "answers": key.answers
                            }
                            for key in exam.answer_keys.all()
                        ]
                    }
                    data.append(exam_data)
                return Response({"exams": data})
        except Exception as e:
            logger.error(f"خطأ في جلب البيانات: {e}")
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    def post(self, request, *args, **kwargs):
        """إنشاء امتحان جديد أو إضافة نموذج"""
        try:
            action = request.data.get('action')
            
            if action == 'create_exam':
                name = request.data.get('name')
                total_questions = request.data.get('total_questions', 100)
                description = request.data.get('description', '')
                
                if not name:
                    return Response({"error": "اسم الامتحان مطلوب"}, status=status.HTTP_400_BAD_REQUEST)
                
                exam = Exam.objects.create(
                    name=name,
                    total_questions=total_questions,
                    description=description,
                    exam_type='mcq'
                )
                
                # إنشاء النموذج الأول تلقائياً
                AnswerKey.objects.create(
                    exam=exam,
                    model_name='أ',
                    answers={}
                )
                
                return Response({
                    "success": True,
                    "exam_id": exam.id,
                    "message": "تم إنشاء الامتحان بنجاح"
                })
            
            elif action == 'add_model':
                exam_id = request.data.get('exam_id')
                model_name = request.data.get('model_name')
                
                exam = get_object_or_404(Exam, id=exam_id)
                
                # التحقق من عدم وجود نفس النموذج
                if AnswerKey.objects.filter(exam=exam, model_name=model_name).exists():
                    return Response({"error": "هذا النموذج موجود بالفعل"}, status=status.HTTP_400_BAD_REQUEST)
                
                answer_key = AnswerKey.objects.create(
                    exam=exam,
                    model_name=model_name,
                    answers={}
                )
                
                return Response({
                    "success": True,
                    "answer_key_id": answer_key.id,
                    "message": "تم إضافة النموذج بنجاح"
                })
            
            else:
                return Response({"error": "عملية غير معروفة"}, status=status.HTTP_400_BAD_REQUEST)
                
        except Exception as e:
            logger.error(f"خطأ في الإنشاء: {e}")
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    def put(self, request, pk=None, *args, **kwargs):
        """تحديث مفتاح الإجابات"""
        try:
            answer_key = get_object_or_404(AnswerKey, id=pk)
            answers = request.data.get('answers', {})
            
            answer_key.answers = answers
            answer_key.save()
            
            return Response({
                "success": True,
                "message": "تم حفظ مفتاح الإجابات بنجاح"
            })
        except Exception as e:
            logger.error(f"خطأ في التحديث: {e}")
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    def delete(self, request, pk=None, *args, **kwargs):
        """حذف مفتاح إجابات أو امتحان"""
        try:
            delete_type = request.query_params.get('type', 'answer_key')
            
            if delete_type == 'exam':
                exam = get_object_or_404(Exam, id=pk)
                exam.delete()
                return Response({"success": True, "message": "تم حذف الامتحان"})
            else:
                answer_key = get_object_or_404(AnswerKey, id=pk)
                answer_key.delete()
                return Response({"success": True, "message": "تم حذف النموذج"})
                
        except Exception as e:
            logger.error(f"خطأ في الحذف: {e}")
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


# ============================================
# صفحات HTML الجديدة
# ============================================

class BubbleSheetDesignerView(TemplateView):
    """صفحة مصمم البابل شيت"""
    template_name = 'bubble_sheet_designer.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        template_id = kwargs.get('template_id')
        if template_id:
            context['template'] = get_object_or_404(BubbleSheetTemplate, id=template_id)
        context['templates'] = BubbleSheetTemplate.objects.filter(is_active=True)
        return context


class AnswerUploadView(TemplateView):
    """صفحة رفع الإجابات"""
    template_name = 'answer_upload.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['exams'] = Exam.objects.filter(exam_type__in=['mcq', 'mixed'])
        return context


class ScanSessionView(TemplateView):
    """صفحة جلسات المسح"""
    template_name = 'scan_session.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['exams'] = Exam.objects.all()
        context['sessions'] = ScanSession.objects.select_related('exam').order_by('-created_at')[:20]
        return context


class ReportsView(TemplateView):
    """صفحة التقارير"""
    template_name = 'reports.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['exams'] = Exam.objects.all()
        return context


# ============================================
# APIs للقوالب
# ============================================

class BubbleSheetTemplateAPIView(APIView):
    """API لإدارة قوالب البابل شيت"""
    parser_classes = (MultiPartParser, FormParser, JSONParser)
    
    def get(self, request, pk=None, *args, **kwargs):
        try:
            if pk:
                template = get_object_or_404(BubbleSheetTemplate, id=pk)
                serializer = BubbleSheetTemplateSerializer(template)
            else:
                templates = BubbleSheetTemplate.objects.filter(is_active=True)
                serializer = BubbleSheetTemplateListSerializer(templates, many=True)
            return Response(serializer.data)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    def post(self, request, *args, **kwargs):
        try:
            data = request.data
            
            template = BubbleSheetTemplate.objects.create(
                name=data.get('name', 'قالب جديد'),
                paper_size=data.get('paper_size', 'A4'),
                orientation=data.get('orientation', 'portrait'),
                direction=data.get('direction', 'rtl'),
                total_questions=data.get('total_questions', 50),
                choices_per_question=data.get('choices_per_question', 4),
                columns=data.get('columns', 2),
                layout_data=data.get('layout_data', {}),
            )
            
            # إنشاء العناصر
            elements = data.get('elements', [])
            for elem_data in elements:
                TemplateElement.objects.create(
                    template=template,
                    element_type=elem_data.get('type'),
                    position_x=elem_data.get('x', 0),
                    position_y=elem_data.get('y', 0),
                    width=elem_data.get('width', 100),
                    height=elem_data.get('height', 50),
                    config=elem_data.get('config', {})
                )
            
            return Response({
                "success": True,
                "template_id": template.id,
                "message": "تم حفظ القالب بنجاح"
            }, status=status.HTTP_201_CREATED)
            
        except Exception as e:
            logger.error(f"Template create error: {e}")
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    def put(self, request, pk=None, *args, **kwargs):
        try:
            template = get_object_or_404(BubbleSheetTemplate, id=pk)
            data = request.data
            
            for field in ['name', 'paper_size', 'orientation', 'direction', 
                         'total_questions', 'choices_per_question', 'columns', 'layout_data']:
                if field in data:
                    setattr(template, field, data[field])
            
            template.save()
            
            return Response({"success": True, "message": "تم تحديث القالب"})
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    def delete(self, request, pk=None, *args, **kwargs):
        try:
            template = get_object_or_404(BubbleSheetTemplate, id=pk)
            template.is_active = False
            template.save()
            return Response({"success": True, "message": "تم حذف القالب"})
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class TemplateElementAPIView(APIView):
    """API لإدارة عناصر القالب"""
    
    def get(self, request, template_id=None, pk=None, *args, **kwargs):
        try:
            if pk:
                element = get_object_or_404(TemplateElement, id=pk)
                serializer = TemplateElementSerializer(element)
            else:
                elements = TemplateElement.objects.filter(template_id=template_id)
                serializer = TemplateElementSerializer(elements, many=True)
            return Response(serializer.data)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    def post(self, request, template_id=None, *args, **kwargs):
        try:
            template = get_object_or_404(BubbleSheetTemplate, id=template_id)
            data = request.data
            
            element = TemplateElement.objects.create(
                template=template,
                element_type=data.get('element_type'),
                position_x=data.get('position_x', 0),
                position_y=data.get('position_y', 0),
                width=data.get('width', 100),
                height=data.get('height', 50),
                config=data.get('config', {})
            )
            
            return Response({
                "success": True,
                "element_id": element.id
            }, status=status.HTTP_201_CREATED)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class UploadAnswerKeyAPIView(APIView):
    """API لرفع مفاتيح الإجابات من ملفات"""
    parser_classes = (MultiPartParser, FormParser)
    
    def post(self, request, *args, **kwargs):
        try:
            file = request.FILES.get('file')
            exam_id = request.data.get('exam_id')
            model_name = request.data.get('model_name', 'أ')
            
            if not file or not exam_id:
                return Response({"error": "الملف ومعرف الامتحان مطلوبان"}, 
                              status=status.HTTP_400_BAD_REQUEST)
            
            exam = get_object_or_404(Exam, id=exam_id)
            
            # حفظ الملف
            file_path = default_storage.save(f'answer_keys/{file.name}', file)
            full_path = os.path.join(settings.MEDIA_ROOT, file_path)
            
            # استخراج الصيغة
            ext = file.name.split('.')[-1].lower()
            file_type = 'excel' if ext in ['xlsx', 'xls'] else ext
            
            # معالجة الملف
            parser = AnswerFileParser(exam.total_questions)
            answers, errors = parser.parse_file(full_path)
            
            # حفظ في قاعدة البيانات
            uploaded_key = UploadedAnswerKey.objects.create(
                exam=exam,
                model_name=model_name,
                uploaded_file=file_path,
                file_type=file_type,
                parsed_answers=answers,
                is_valid=len(errors) == 0,
                validation_errors=errors,
                processed_at=timezone.now()
            )
            
            # إنشاء/تحديث AnswerKey
            if len(errors) == 0:
                answer_key, created = AnswerKey.objects.update_or_create(
                    exam=exam,
                    model_name=model_name,
                    defaults={'answers': answers}
                )
            
            return Response({
                "success": True,
                "uploaded_key_id": uploaded_key.id,
                "parsed_count": len(answers),
                "errors": errors,
                "is_valid": len(errors) == 0
            })
            
        except Exception as e:
            logger.error(f"Upload answer key error: {e}")
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class ScanSessionAPIView(APIView):
    """API لجلسات المسح"""
    parser_classes = (MultiPartParser, FormParser, JSONParser)
    
    def get(self, request, pk=None, *args, **kwargs):
        try:
            if pk:
                session = get_object_or_404(ScanSession, id=pk)
                serializer = ScanSessionSerializer(session)
            else:
                sessions = ScanSession.objects.select_related('exam').order_by('-created_at')
                serializer = ScanSessionListSerializer(sessions, many=True)
            return Response(serializer.data)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    def post(self, request, *args, **kwargs):
        try:
            exam_id = request.data.get('exam_id')
            name = request.data.get('name', f'جلسة {timezone.now().strftime("%Y-%m-%d %H:%M")}')
            files = request.FILES.getlist('sheets')
            
            exam = get_object_or_404(Exam, id=exam_id)
            
            # إنشاء الجلسة
            session = ScanSession.objects.create(
                exam=exam,
                name=name,
                total_sheets=len(files),
                status='processing',
                started_at=timezone.now()
            )
            
            # معالجة الأوراق
            answer_key = exam.answer_keys.first()
            if not answer_key:
                return Response({"error": "لا يوجد مفتاح إجابات"}, 
                              status=status.HTTP_400_BAD_REQUEST)
            
            for file in files:
                # حفظ الصورة
                file_path = default_storage.save(f'scanned/{file.name}', file)
                full_path = os.path.join(settings.MEDIA_ROOT, file_path)
                
                # إنشاء سجل الورقة
                sheet = ScannedSheet.objects.create(
                    session=session,
                    image=file_path,
                    original_filename=file.name,
                    status='processing'
                )
                
                try:
                    # معالجة OMR
                    result = process_omr_sheet_standalone(full_path, answer_key.answers)
                    
                    if 'error' not in result:
                        sheet.extracted_answers = result.get('details', {})
                        sheet.score = result['summary']['final_score']
                        sheet.correct_count = result['summary']['correct_count']
                        sheet.wrong_count = result['summary']['wrong_count']
                        sheet.blank_count = result['summary']['unanswered_count']
                        sheet.status = 'success'
                        sheet.confidence_score = 0.9
                        session.successful_sheets += 1
                    else:
                        sheet.status = 'failed'
                        sheet.error_message = result.get('error', '')
                        session.failed_sheets += 1
                        
                except Exception as proc_error:
                    sheet.status = 'failed'
                    sheet.error_message = str(proc_error)
                    session.failed_sheets += 1
                
                sheet.processed_at = timezone.now()
                sheet.save()
                session.processed_sheets += 1
            
            session.status = 'completed'
            session.completed_at = timezone.now()
            session.save()
            
            return Response({
                "success": True,
                "session_id": session.id,
                "processed": session.processed_sheets,
                "successful": session.successful_sheets,
                "failed": session.failed_sheets
            })
            
        except Exception as e:
            logger.error(f"Scan session error: {e}")
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class GeneratePDFAPIView(APIView):
    """API لتوليد ملفات PDF"""
    
    def post(self, request, template_id=None, *args, **kwargs):
        try:
            template = get_object_or_404(BubbleSheetTemplate, id=template_id)
            
            config = {
                'paper_size': template.paper_size,
                'orientation': template.orientation,
                'direction': template.direction,
                'total_questions': template.total_questions,
                'choices_per_question': template.choices_per_question,
                'columns': template.columns,
                'bubble_radius': template.bubble_radius,
                'bubble_spacing_h': template.bubble_spacing_h,
                'bubble_spacing_v': template.bubble_spacing_v,
                'bubble_shape': template.bubble_shape,
                'header_text': template.header_text,
                'instructions_text': template.instructions_text,
            }
            
            # توليد PDF
            output_path = os.path.join(settings.MEDIA_ROOT, 'generated_sheets', f'sheet_{template.id}_{timezone.now().strftime("%Y%m%d%H%M%S")}.pdf')
            os.makedirs(os.path.dirname(output_path), exist_ok=True)
            
            generator = BubbleSheetPDFGenerator(config)
            result = generator.generate_pdf(output_path, request.data.get('exam_info', {}))
            
            if result.get('success'):
                # حفظ في قاعدة البيانات
                sheet = GeneratedSheet.objects.create(
                    template=template,
                    pdf_file=output_path.replace(settings.MEDIA_ROOT, '').lstrip('/\\'),
                    bubble_coordinates=result.get('bubble_coordinates', {})
                )
                
                return FileResponse(
                    open(output_path, 'rb'),
                    as_attachment=True,
                    filename=f'bubble_sheet_{template.id}.pdf'
                )
            else:
                return Response({"error": result.get('error')}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
                
        except Exception as e:
            logger.error(f"PDF generation error: {e}")
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class ExportReportAPIView(APIView):
    """API لتصدير التقارير"""
    
    def post(self, request, *args, **kwargs):
        try:
            exam_id = request.data.get('exam_id')
            format_type = request.data.get('format', 'pdf')  # pdf, excel, csv
            report_type = request.data.get('type', 'class')  # class, student
            
            exam = get_object_or_404(Exam, id=exam_id)
            results = ExamResult.objects.filter(exam=exam)
            
            # تحويل النتائج
            results_data = []
            for r in results:
                results_data.append({
                    'student_name': r.student.name if r.student else r.student_name_temp,
                    'student_id': r.student.student_id if r.student else r.student_id_temp,
                    'score': r.score,
                    'total_marks': r.total_marks,
                    'percentage': r.percentage,
                    'correct_count': r.correct_count,
                    'wrong_count': r.wrong_count,
                    'unanswered_count': r.unanswered_count,
                    'answers_data': r.answers_data,
                    'exam_name': exam.name,
                    'date': r.submitted_at.strftime('%Y-%m-%d')
                })
            
            generator = ReportGenerator()
            timestamp = timezone.now().strftime("%Y%m%d%H%M%S")
            
            if format_type == 'excel':
                output_path = os.path.join(settings.MEDIA_ROOT, 'reports', f'report_{exam_id}_{timestamp}.xlsx')
                os.makedirs(os.path.dirname(output_path), exist_ok=True)
                result = generator.export_to_excel(results_data, output_path)
                content_type = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
                filename = f'report_{exam.name}.xlsx'
                
            elif format_type == 'csv':
                output_path = os.path.join(settings.MEDIA_ROOT, 'reports', f'report_{exam_id}_{timestamp}.csv')
                os.makedirs(os.path.dirname(output_path), exist_ok=True)
                result = generator.export_to_csv(results_data, output_path)
                content_type = 'text/csv'
                filename = f'report_{exam.name}.csv'
                
            else:  # pdf
                output_path = os.path.join(settings.MEDIA_ROOT, 'reports', f'report_{exam_id}_{timestamp}.pdf')
                os.makedirs(os.path.dirname(output_path), exist_ok=True)
                result = generator.generate_class_report_pdf(results_data, {'name': exam.name}, output_path)
                content_type = 'application/pdf'
                filename = f'report_{exam.name}.pdf'
            
            if result.get('success'):
                return FileResponse(
                    open(output_path, 'rb'),
                    as_attachment=True,
                    filename=filename,
                    content_type=content_type
                )
            else:
                return Response({"error": result.get('error')}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
                
        except Exception as e:
            logger.error(f"Export report error: {e}")
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


# ============================================
# إدارة الطلاب والأقسام
# ============================================

class StudentManagementView(TemplateView):
    """صفحة إدارة الطلاب"""
    template_name = 'students.html'
    
    def get_context_data(self, **kwargs):
        from api.models import Department, AcademicLevel
        context = super().get_context_data(**kwargs)
        context['students'] = Student.objects.select_related('department', 'academic_level').all()
        context['departments'] = Department.objects.filter(is_active=True)
        context['levels'] = AcademicLevel.objects.filter(is_active=True)
        return context


class StudentAPIView(APIView):
    """API لإدارة الطلاب"""
    
    def get(self, request, pk=None, *args, **kwargs):
        from api.models import Department, AcademicLevel
        try:
            if pk:
                student = get_object_or_404(Student, id=pk)
                return Response({
                    "id": student.id,
                    "name": student.name,
                    "student_id": student.student_id,
                    "generated_code": student.generated_code,
                    "email": student.email,
                    "phone": student.phone,
                    "department_id": student.department_id,
                    "academic_level_id": student.academic_level_id,
                    "study_type": student.study_type
                })
            else:
                # دعم الفلترة
                students = Student.objects.select_related('department', 'academic_level')
                
                dept = request.query_params.get('department')
                level = request.query_params.get('level')
                study_type = request.query_params.get('study_type')
                search = request.query_params.get('search')
                
                if dept:
                    students = students.filter(department_id=dept)
                if level:
                    students = students.filter(academic_level_id=level)
                if study_type:
                    students = students.filter(study_type=study_type)
                if search:
                    students = students.filter(
                        models.Q(name__icontains=search) | 
                        models.Q(student_id__icontains=search)
                    )
                
                data = [{
                    "id": s.id,
                    "name": s.name,
                    "student_id": s.student_id,
                    "generated_code": s.generated_code,
                    "department": s.department.name if s.department else None,
                    "level": s.academic_level.name if s.academic_level else None,
                    "study_type": s.get_study_type_display()
                } for s in students]
                
                return Response({"students": data, "count": len(data)})
                
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    def post(self, request, *args, **kwargs):
        from api.models import Department, AcademicLevel
        try:
            data = request.data
            
            student = Student.objects.create(
                name=data.get('name'),
                student_id=data.get('student_id'),
                email=data.get('email', ''),
                phone=data.get('phone', ''),
                department_id=data.get('department') or None,
                academic_level_id=data.get('academic_level') or None,
                study_type=data.get('study_type', 'morning')
            )
            
            return Response({
                "success": True,
                "student_id": student.id,
                "generated_code": student.generated_code,
                "message": "تم إضافة الطالب بنجاح"
            }, status=status.HTTP_201_CREATED)
            
        except Exception as e:
            logger.error(f"Create student error: {e}")
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    def put(self, request, pk=None, *args, **kwargs):
        try:
            student = get_object_or_404(Student, id=pk)
            data = request.data
            
            for field in ['name', 'student_id', 'email', 'phone', 'study_type']:
                if field in data:
                    setattr(student, field, data[field])
            
            if 'department' in data:
                student.department_id = data['department'] or None
            if 'academic_level' in data:
                student.academic_level_id = data['academic_level'] or None
            
            student.save()
            
            return Response({"success": True, "message": "تم تحديث بيانات الطالب"})
            
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    def delete(self, request, pk=None, *args, **kwargs):
        try:
            student = get_object_or_404(Student, id=pk)
            student.delete()
            return Response({"success": True, "message": "تم حذف الطالب"})
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class DepartmentAPIView(APIView):
    """API لإدارة الأقسام"""
    parser_classes = (JSONParser, FormParser)
    
    def get(self, request, *args, **kwargs):
        departments = Department.objects.filter(is_active=True)
        data = [{"id": d.id, "name": d.name, "code": d.code} for d in departments]
        return Response({"departments": data})
    
    def post(self, request, *args, **kwargs):
        try:
            data = request.data
            dept = Department.objects.create(
                name=data.get('name'),
                code=data.get('code'),
                description=data.get('description', '')
            )
            return Response({"success": True, "department_id": dept.id})
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class AcademicLevelAPIView(APIView):
    """API لإدارة المراحل الدراسية"""
    parser_classes = (JSONParser, FormParser)
    
    def get(self, request, *args, **kwargs):
        levels = AcademicLevel.objects.filter(is_active=True).order_by('order')
        data = [{"id": l.id, "name": l.name, "order": l.order} for l in levels]
        return Response({"levels": data})
    
    def post(self, request, *args, **kwargs):
        try:
            data = request.data
            level = AcademicLevel.objects.create(
                name=data.get('name'),
                order=data.get('order', 1)
            )
            return Response({"success": True, "level_id": level.id})
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class StudentExportAPIView(View):
    """View لتصدير بيانات الطلاب إلى Excel مع فلاتر مخصصة"""
    
    def get(self, request, *args, **kwargs):
        try:
            # دعم الفلترة
            students = Student.objects.select_related('department', 'academic_level')
            
            dept = request.GET.get('department')
            level = request.GET.get('level')
            study_type = request.GET.get('study_type')
            search = request.GET.get('search')
            
            if dept:
                students = students.filter(department_id=dept)
            if level:
                students = students.filter(academic_level_id=level)
            if study_type:
                students = students.filter(study_type=study_type)
            if search:
                from django.db import models as db_models
                students = students.filter(
                    db_models.Q(name__icontains=search) | 
                    db_models.Q(student_id__icontains=search)
                )
            
            # إنشاء ملف Excel
            wb = Workbook()
            ws = wb.active
            ws.title = "بيانات الطلاب"
            ws.sheet_view.rightToLeft = True  # RTL for Arabic
            
            # الأنماط
            header_font = Font(name='Arial', size=12, bold=True, color='FFFFFF')
            header_fill = PatternFill(start_color='1a4d8c', end_color='1a4d8c', fill_type='solid')
            header_alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
            
            cell_font = Font(name='Arial', size=11)
            cell_alignment = Alignment(horizontal='right', vertical='center')
            
            thin_border = Border(
                left=Side(style='thin', color='CCCCCC'),
                right=Side(style='thin', color='CCCCCC'),
                top=Side(style='thin', color='CCCCCC'),
                bottom=Side(style='thin', color='CCCCCC')
            )
            
            # الأعمدة
            headers = [
                ('م', 5),
                ('الاسم', 30),
                ('الرقم الامتحاني', 18),
                ('الكود المولد', 15),
                ('القسم', 20),
                ('المرحلة الدراسية', 18),
                ('نوع الدراسة', 12),
                ('البريد الإلكتروني', 25),
                ('رقم الهاتف', 15),
            ]
            
            # كتابة رأس الجدول
            for col_num, (header_text, width) in enumerate(headers, 1):
                cell = ws.cell(row=1, column=col_num, value=header_text)
                cell.font = header_font
                cell.fill = header_fill
                cell.alignment = header_alignment
                cell.border = thin_border
                ws.column_dimensions[get_column_letter(col_num)].width = width
            
            # ضبط ارتفاع صف الرأس
            ws.row_dimensions[1].height = 25
            
            # كتابة البيانات
            study_type_display = {
                'morning': 'صباحي',
                'evening': 'مسائي',
                'distance': 'انتساب'
            }
            
            for row_num, student in enumerate(students, 2):
                row_data = [
                    row_num - 1,  # الترقيم
                    student.name,
                    student.student_id,
                    student.generated_code or '',
                    student.department.name if student.department else '-',
                    student.academic_level.name if student.academic_level else '-',
                    study_type_display.get(student.study_type, student.study_type),
                    student.email or '',
                    student.phone or '',
                ]
                
                for col_num, value in enumerate(row_data, 1):
                    cell = ws.cell(row=row_num, column=col_num, value=value)
                    cell.font = cell_font
                    cell.alignment = cell_alignment
                    cell.border = thin_border
                    
                    # تلوين الصفوف بالتناوب
                    if row_num % 2 == 0:
                        cell.fill = PatternFill(start_color='F5F5F5', end_color='F5F5F5', fill_type='solid')
            
            # إضافة ورقة الإحصائيات
            ws_stats = wb.create_sheet(title="الإحصائيات")
            ws_stats.sheet_view.rightToLeft = True
            
            total_students = students.count()
            morning_count = students.filter(study_type='morning').count()
            evening_count = students.filter(study_type='evening').count()
            distance_count = students.filter(study_type='distance').count()
            
            stats_data = [
                ('الإحصائية', 'القيمة'),
                ('إجمالي الطلاب', total_students),
                ('طلاب الصباحي', morning_count),
                ('طلاب المسائي', evening_count),
                ('طلاب الانتساب', distance_count),
            ]
            
            for row_num, (label, value) in enumerate(stats_data, 1):
                ws_stats.cell(row=row_num, column=1, value=label).font = Font(bold=True if row_num == 1 else False)
                ws_stats.cell(row=row_num, column=2, value=value)
                
                if row_num == 1:
                    ws_stats.cell(row=row_num, column=1).fill = header_fill
                    ws_stats.cell(row=row_num, column=1).font = header_font
                    ws_stats.cell(row=row_num, column=2).fill = header_fill
                    ws_stats.cell(row=row_num, column=2).font = header_font
            
            ws_stats.column_dimensions['A'].width = 20
            ws_stats.column_dimensions['B'].width = 15
            
            # إحصائيات حسب القسم
            ws_stats.cell(row=8, column=1, value="إحصائيات حسب القسم").font = Font(bold=True, size=12)
            row_offset = 9
            
            departments = Department.objects.filter(is_active=True)
            for dept in departments:
                count = students.filter(department=dept).count()
                if count > 0:
                    ws_stats.cell(row=row_offset, column=1, value=dept.name)
                    ws_stats.cell(row=row_offset, column=2, value=count)
                    row_offset += 1
            
            # إنشاء ملف في الذاكرة
            output = io.BytesIO()
            wb.save(output)
            excel_data = output.getvalue()
            
            # إنشاء الاستجابة - اسم ملف بسيط بدون تاريخ
            from urllib.parse import quote
            filename = 'students.xlsx'
            encoded_filename = quote(filename)
            
            response = HttpResponse(
                excel_data,
                content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
            )
            # Content-Disposition مع filename و filename* للدعم الكامل
            response['Content-Disposition'] = f"attachment; filename={filename}; filename*=UTF-8''{encoded_filename}"
            response['Content-Length'] = len(excel_data)
            
            return response
            
        except Exception as e:
            logger.error(f"Student export error: {e}")
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class StudentBulkImportAPIView(APIView):
    """API لاستيراد الطلاب من ملف Excel"""
    parser_classes = (MultiPartParser, FormParser)
    
    def post(self, request, *args, **kwargs):
        try:
            file = request.FILES.get('file')
            if not file:
                return Response({"error": "الملف مطلوب"}, status=status.HTTP_400_BAD_REQUEST)
            
            # تحميل ملف Excel
            wb = load_workbook(file, data_only=True)
            ws = wb.active
            
            # قراءة رؤوس الأعمدة
            headers = []
            for cell in ws[1]:
                headers.append(cell.value)
            
            # مطابقة الأعمدة
            column_map = {
                'الاسم': 'name',
                'name': 'name',
                'الرقم الامتحاني': 'student_id',
                'student_id': 'student_id',
                'exam_number': 'student_id',
                'القسم': 'department',
                'department': 'department',
                'المرحلة': 'academic_level',
                'المرحلة الدراسية': 'academic_level',
                'level': 'academic_level',
                'academic_level': 'academic_level',
                'نوع الدراسة': 'study_type',
                'study_type': 'study_type',
                'البريد الإلكتروني': 'email',
                'email': 'email',
                'رقم الهاتف': 'phone',
                'phone': 'phone',
            }
            
            study_type_map = {
                'صباحي': 'morning',
                'morning': 'morning',
                'صباحى': 'morning',
                'مسائي': 'evening',
                'evening': 'evening',
                'مسائى': 'evening',
                'انتساب': 'distance',
                'distance': 'distance',
            }
            
            # تحويل رؤوس الأعمدة
            mapped_headers = []
            for h in headers:
                if h:
                    mapped = column_map.get(h.strip().lower() if isinstance(h, str) else h)
                    if not mapped:
                        mapped = column_map.get(h.strip() if isinstance(h, str) else h)
                    mapped_headers.append(mapped)
                else:
                    mapped_headers.append(None)
            
            # تحميل الأقسام والمراحل للمطابقة
            departments = {d.name.lower(): d for d in Department.objects.all()}
            levels = {l.name.lower(): l for l in AcademicLevel.objects.all()}
            
            created_count = 0
            updated_count = 0
            errors = []
            
            # معالجة الصفوف
            for row_num, row in enumerate(ws.iter_rows(min_row=2, values_only=True), 2):
                try:
                    data = {}
                    for col_num, value in enumerate(row):
                        if col_num < len(mapped_headers) and mapped_headers[col_num]:
                            data[mapped_headers[col_num]] = value
                    
                    # التحقق من البيانات المطلوبة
                    if not data.get('name') or not data.get('student_id'):
                        if any(data.values()):  # تجاهل الصفوف الفارغة
                            errors.append(f"صف {row_num}: الاسم والرقم الامتحاني مطلوبان")
                        continue
                    
                    # معالجة القسم
                    dept_obj = None
                    if data.get('department'):
                        dept_name = str(data['department']).lower().strip()
                        dept_obj = departments.get(dept_name)
                    
                    # معالجة المرحلة
                    level_obj = None
                    if data.get('academic_level'):
                        level_name = str(data['academic_level']).lower().strip()
                        level_obj = levels.get(level_name)
                    
                    # معالجة نوع الدراسة
                    study_type = 'morning'
                    if data.get('study_type'):
                        raw_study_type = str(data['study_type']).lower().strip()
                        study_type = study_type_map.get(raw_study_type, 'morning')
                    
                    # إنشاء أو تحديث الطالب
                    student, created = Student.objects.update_or_create(
                        student_id=str(data['student_id']).strip(),
                        defaults={
                            'name': str(data['name']).strip(),
                            'email': str(data.get('email', '')).strip() if data.get('email') else '',
                            'phone': str(data.get('phone', '')).strip() if data.get('phone') else '',
                            'department': dept_obj,
                            'academic_level': level_obj,
                            'study_type': study_type,
                        }
                    )
                    
                    if created:
                        created_count += 1
                    else:
                        updated_count += 1
                        
                except Exception as row_error:
                    errors.append(f"صف {row_num}: {str(row_error)}")
            
            return Response({
                "success": True,
                "created": created_count,
                "updated": updated_count,
                "errors": errors[:20],  # أول 20 خطأ فقط
                "message": f"تم استيراد {created_count} طالب جديد وتحديث {updated_count} طالب"
            })
            
        except Exception as e:
            logger.error(f"Student import error: {e}")
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    def get(self, request, *args, **kwargs):
        """تحميل قالب Excel فارغ للاستيراد"""
        try:
            wb = Workbook()
            ws = wb.active
            ws.title = "قالب استيراد الطلاب"
            ws.sheet_view.rightToLeft = True
            
            # رؤوس الأعمدة
            headers = [
                'الاسم',
                'الرقم الامتحاني',
                'القسم',
                'المرحلة الدراسية',
                'نوع الدراسة',
                'البريد الإلكتروني',
                'رقم الهاتف',
            ]
            
            header_font = Font(name='Arial', size=11, bold=True, color='FFFFFF')
            header_fill = PatternFill(start_color='1a4d8c', end_color='1a4d8c', fill_type='solid')
            
            for col_num, header in enumerate(headers, 1):
                cell = ws.cell(row=1, column=col_num, value=header)
                cell.font = header_font
                cell.fill = header_fill
                ws.column_dimensions[get_column_letter(col_num)].width = 20
            
            # إضافة صف مثال
            example_data = [
                'أحمد محمد علي',
                '12345',
                'علوم الحاسوب',
                'المرحلة الأولى',
                'صباحي',
                'ahmed@example.com',
                '07701234567',
            ]
            
            for col_num, value in enumerate(example_data, 1):
                ws.cell(row=2, column=col_num, value=value)
            
            # إضافة ورقة التعليمات
            ws_help = wb.create_sheet(title="تعليمات")
            ws_help.sheet_view.rightToLeft = True
            
            instructions = [
                ("تعليمات الاستيراد", ""),
                ("", ""),
                ("الأعمدة المطلوبة:", "الاسم، الرقم الامتحاني"),
                ("الأعمدة الاختيارية:", "القسم، المرحلة، نوع الدراسة، البريد، الهاتف"),
                ("", ""),
                ("قيم نوع الدراسة المقبولة:", "صباحي، مسائي، انتساب"),
                ("", ""),
                ("ملاحظة:", "يجب أن يكون الرقم الامتحاني فريداً لكل طالب"),
            ]
            
            for row_num, (label, value) in enumerate(instructions, 1):
                ws_help.cell(row=row_num, column=1, value=label).font = Font(bold=True)
                ws_help.cell(row=row_num, column=2, value=value)
            
            ws_help.column_dimensions['A'].width = 30
            ws_help.column_dimensions['B'].width = 50
            
            # إنشاء ملف في الذاكرة
            output = io.BytesIO()
            wb.save(output)
            output.seek(0)
            
            response = HttpResponse(
                output.read(),
                content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
            )
            response['Content-Disposition'] = 'attachment; filename="student_import_template.xlsx"'
            
            return response
            
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


# ============================================
# نظام إدارة الاختبارات والأسئلة
# ============================================

class ExamManagementView(TemplateView):
    """صفحة إدارة الاختبارات"""
    template_name = 'exams.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['exams'] = Exam.objects.all()
        context['departments'] = Department.objects.filter(is_active=True)
        context['levels'] = AcademicLevel.objects.filter(is_active=True)
        return context


class ExamAPIView(APIView):
    """API لإدارة الاختبارات"""
    parser_classes = (JSONParser, FormParser)
    
    def get(self, request, pk=None, *args, **kwargs):
        """جلب الاختبارات"""
        if pk:
            exam = get_object_or_404(Exam, id=pk)
            questions = exam.questions.all().order_by('order', 'question_number')
            questions_data = []
            for q in questions:
                options = q.options.all().order_by('order')
                questions_data.append({
                    'id': q.id,
                    'question_number': q.question_number,
                    'question_text': q.question_text,
                    'question_type': q.question_type,
                    'marks': q.marks,
                    'correct_option_index': q.correct_option_index,
                    'correct_boolean': q.correct_boolean,
                    'options': [{'id': o.id, 'label': o.option_label, 'text': o.option_text, 'is_correct': o.is_correct} for o in options]
                })
            
            # الحصول على التعليمات
            instructions = None
            try:
                instr = exam.exam_instructions
                instructions = {
                    'header_text': instr.header_text,
                    'instructions_list': instr.instructions_list,
                    'footer_text': instr.footer_text,
                    'scan_instructions': instr.scan_instructions
                }
            except ExamInstructions.DoesNotExist:
                pass
            
            return Response({
                'id': exam.id,
                'name': exam.name,
                'exam_type': exam.exam_type,
                'total_questions': exam.total_questions,
                'total_marks': exam.total_marks,
                'description': exam.description,
                'duration_minutes': exam.duration_minutes,
                'questions': questions_data,
                'instructions': instructions
            })
        else:
            exams = Exam.objects.all().order_by('-created_at')
            data = [{
                'id': e.id,
                'name': e.name,
                'exam_type': e.exam_type,
                'total_questions': e.questions.count(),
                'total_marks': e.total_marks,
                'created_at': e.created_at.isoformat()
            } for e in exams]
            return Response({'exams': data})
    
    def post(self, request, *args, **kwargs):
        """إنشاء اختبار جديد"""
        try:
            data = request.data
            exam = Exam.objects.create(
                name=data.get('name'),
                exam_type=data.get('exam_type', 'mcq'),
                total_questions=data.get('total_questions', 0),
                total_marks=data.get('total_marks', 100),
                description=data.get('description', ''),
                duration_minutes=data.get('duration_minutes')
            )
            
            # إنشاء التعليمات الافتراضية
            ExamInstructions.objects.create(
                exam=exam,
                header_text="تعليمات الاختبار",
                instructions_list=[
                    "اقرأ جميع الأسئلة بعناية قبل الإجابة",
                    "استخدم قلم رصاص HB للإجابة",
                    "ظلل الدائرة بالكامل",
                    "لكل سؤال إجابة واحدة صحيحة فقط"
                ]
            )
            
            return Response({'success': True, 'exam_id': exam.id})
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    def put(self, request, pk=None, *args, **kwargs):
        """تحديث اختبار"""
        try:
            exam = get_object_or_404(Exam, id=pk)
            data = request.data
            
            exam.name = data.get('name', exam.name)
            exam.exam_type = data.get('exam_type', exam.exam_type)
            exam.total_marks = data.get('total_marks', exam.total_marks)
            exam.description = data.get('description', exam.description)
            exam.duration_minutes = data.get('duration_minutes', exam.duration_minutes)
            exam.save()
            
            return Response({'success': True})
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    def delete(self, request, pk=None, *args, **kwargs):
        """حذف اختبار"""
        try:
            exam = get_object_or_404(Exam, id=pk)
            exam.delete()
            return Response({'success': True})
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class QuestionAPIView(APIView):
    """API لإدارة الأسئلة"""
    parser_classes = (JSONParser,)
    
    def post(self, request, exam_id=None, *args, **kwargs):
        """إضافة سؤال جديد"""
        try:
            exam = get_object_or_404(Exam, id=exam_id)
            data = request.data
            
            # الحصول على آخر رقم سؤال
            last_q = exam.questions.order_by('-question_number').first()
            next_num = (last_q.question_number + 1) if last_q else 1
            
            question = Question.objects.create(
                exam=exam,
                question_number=data.get('question_number', next_num),
                question_text=data.get('question_text', ''),
                question_type=data.get('question_type', 'mcq'),
                marks=data.get('marks', 1.0),
                order=data.get('order', 0)
            )
            
            # إضافة الخيارات للأسئلة MCQ
            if data.get('question_type', 'mcq') == 'mcq':
                options_data = data.get('options', [])
                for i, opt in enumerate(options_data):
                    labels = ['A', 'B', 'C', 'D', 'E', 'F']
                    QuestionOption.objects.create(
                        question=question,
                        option_label=opt.get('label', labels[i] if i < len(labels) else str(i)),
                        option_text=opt.get('text', ''),
                        is_correct=opt.get('is_correct', False),
                        order=i
                    )
            
            # تحديث الإجابة الصحيحة
            if data.get('question_type') == 'true_false':
                question.correct_boolean = data.get('correct_boolean', True)
                question.save()
            
            # تحديث عدد الأسئلة في الاختبار
            exam.total_questions = exam.questions.count()
            exam.save()
            
            return Response({'success': True, 'question_id': question.id})
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    def put(self, request, exam_id=None, pk=None, *args, **kwargs):
        """تحديث سؤال"""
        try:
            question = get_object_or_404(Question, id=pk)
            data = request.data
            
            question.question_text = data.get('question_text', question.question_text)
            question.question_type = data.get('question_type', question.question_type)
            question.marks = data.get('marks', question.marks)
            question.save()
            
            # تحديث الخيارات
            if 'options' in data:
                question.options.all().delete()
                for i, opt in enumerate(data['options']):
                    labels = ['A', 'B', 'C', 'D', 'E', 'F']
                    QuestionOption.objects.create(
                        question=question,
                        option_label=opt.get('label', labels[i] if i < len(labels) else str(i)),
                        option_text=opt.get('text', ''),
                        is_correct=opt.get('is_correct', False),
                        order=i
                    )
            
            return Response({'success': True})
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    def delete(self, request, exam_id=None, pk=None, *args, **kwargs):
        """حذف سؤال"""
        try:
            question = get_object_or_404(Question, id=pk)
            exam = question.exam
            question.delete()
            
            # تحديث عدد الأسئلة
            exam.total_questions = exam.questions.count()
            exam.save()
            
            return Response({'success': True})
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class ExamExportView(View):
    """تصدير الاختبار بصيغ مختلفة"""
    
    def get(self, request, exam_id, format_type='excel', *args, **kwargs):
        exam = get_object_or_404(Exam, id=exam_id)
        questions = exam.questions.all().order_by('order', 'question_number')
        
        if format_type == 'excel':
            return self._export_excel(exam, questions)
        elif format_type == 'pdf':
            return self._export_pdf(exam, questions)
        else:
            return HttpResponse("صيغة غير مدعومة", status=400)
    
    def _export_excel(self, exam, questions):
        """تصدير كـ Excel"""
        wb = Workbook()
        ws = wb.active
        ws.title = "الأسئلة"
        ws.sheet_view.rightToLeft = True
        
        # الأنماط
        header_font = Font(name='Arial', size=12, bold=True, color='FFFFFF')
        header_fill = PatternFill(start_color='1a4d8c', end_color='1a4d8c', fill_type='solid')
        
        # العناوين
        headers = ['رقم السؤال', 'نص السؤال', 'نوع السؤال', 'الدرجة', 'الإجابة الصحيحة', 'خيار A', 'خيار B', 'خيار C', 'خيار D']
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.font = header_font
            cell.fill = header_fill
        
        # البيانات
        for row_num, q in enumerate(questions, 2):
            options = list(q.options.all().order_by('order'))
            ws.cell(row=row_num, column=1, value=q.question_number)
            ws.cell(row=row_num, column=2, value=q.question_text)
            ws.cell(row=row_num, column=3, value=q.get_question_type_display())
            ws.cell(row=row_num, column=4, value=q.marks)
            ws.cell(row=row_num, column=5, value=q.get_correct_answer_display() or '')
            for i, opt in enumerate(options[:4]):
                ws.cell(row=row_num, column=6+i, value=opt.option_text)
        
        # ضبط العرض
        for col in range(1, 10):
            ws.column_dimensions[get_column_letter(col)].width = 20
        
        output = io.BytesIO()
        wb.save(output)
        output.seek(0)
        
        response = HttpResponse(
            output.read(),
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        response['Content-Disposition'] = f'attachment; filename="exam_{exam.id}_questions.xlsx"'
        return response
    
    def _export_pdf(self, exam, questions):
        """تصدير كـ PDF - يستخدم ReportLab"""
        try:
            from reportlab.lib.pagesizes import A4
            from reportlab.pdfgen import canvas
            from reportlab.lib.units import cm
            from reportlab.pdfbase import pdfmetrics
            from reportlab.pdfbase.ttfonts import TTFont
            
            output = io.BytesIO()
            c = canvas.Canvas(output, pagesize=A4)
            width, height = A4
            
            # العنوان
            c.setFont("Helvetica-Bold", 18)
            c.drawCentredString(width/2, height - 2*cm, exam.name)
            
            y = height - 4*cm
            c.setFont("Helvetica", 12)
            
            for q in questions:
                if y < 3*cm:
                    c.showPage()
                    y = height - 2*cm
                
                # رقم السؤال والنص
                q_text = f"{q.question_number}. {q.question_text}"
                c.drawString(2*cm, y, q_text[:80])
                y -= 0.7*cm
                
                # الخيارات
                for opt in q.options.all().order_by('order'):
                    c.drawString(3*cm, y, f"   {opt.option_label}) {opt.option_text[:50]}")
                    y -= 0.5*cm
                
                y -= 0.3*cm
            
            c.save()
            output.seek(0)
            
            response = HttpResponse(output.read(), content_type='application/pdf')
            response['Content-Disposition'] = f'attachment; filename="exam_{exam.id}.pdf"'
            return response
            
        except ImportError:
            return HttpResponse("ReportLab غير مثبت. الرجاء تثبيته: pip install reportlab", status=500)


class ExamInstructionsAPIView(APIView):
    """API لإدارة تعليمات الاختبار"""
    parser_classes = (JSONParser,)
    
    def get(self, request, exam_id, *args, **kwargs):
        exam = get_object_or_404(Exam, id=exam_id)
        try:
            instr = exam.exam_instructions
            return Response({
                'header_text': instr.header_text,
                'instructions_list': instr.instructions_list,
                'footer_text': instr.footer_text,
                'scan_instructions': instr.scan_instructions
            })
        except ExamInstructions.DoesNotExist:
            return Response({'instructions_list': []})
    
    def put(self, request, exam_id, *args, **kwargs):
        exam = get_object_or_404(Exam, id=exam_id)
        data = request.data
        
        instr, created = ExamInstructions.objects.get_or_create(exam=exam)
        instr.header_text = data.get('header_text', instr.header_text)
        instr.instructions_list = data.get('instructions_list', instr.instructions_list)
        instr.footer_text = data.get('footer_text', instr.footer_text)
        instr.scan_instructions = data.get('scan_instructions', instr.scan_instructions)
        instr.save()
        
        return Response({'success': True})
