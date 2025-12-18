"""
Serializers لـ نظام البابل شيت
"""

from rest_framework import serializers
from .models import (
    Exam, AnswerKey, Student, ExamResult, HandwrittenAnswer,
    BubbleSheetTemplate, TemplateElement, GeneratedSheet,
    QuestionConfig, UploadedAnswerKey, ScanSession, ScannedSheet
)


class AnswerKeySerializer(serializers.ModelSerializer):
    """Serializer لمفتاح الإجابات"""
    class Meta:
        model = AnswerKey
        fields = ['id', 'exam', 'model_name', 'answers', 'created_at', 'updated_at']
        read_only_fields = ['created_at', 'updated_at']


class ExamSerializer(serializers.ModelSerializer):
    """Serializer للامتحان"""
    answer_keys = AnswerKeySerializer(many=True, read_only=True)
    
    class Meta:
        model = Exam
        fields = [
            'id', 'name', 'exam_type', 'total_questions', 'total_marks',
            'description', 'duration_minutes', 'answer_keys',
            'created_at', 'updated_at'
        ]
        read_only_fields = ['created_at', 'updated_at']


class StudentSerializer(serializers.ModelSerializer):
    """Serializer للطالب"""
    class Meta:
        model = Student
        fields = ['id', 'student_id', 'name', 'email', 'created_at']
        read_only_fields = ['created_at']


class ExamResultSerializer(serializers.ModelSerializer):
    """Serializer لنتيجة الامتحان"""
    student_name = serializers.SerializerMethodField()
    grade = serializers.SerializerMethodField()
    
    class Meta:
        model = ExamResult
        fields = [
            'id', 'exam', 'student', 'student_name', 'uploaded_image',
            'score', 'total_marks', 'percentage', 'grade',
            'correct_count', 'wrong_count', 'unanswered_count',
            'answers_data', 'submitted_at', 'processed_at'
        ]
        read_only_fields = ['processed_at']
    
    def get_student_name(self, obj):
        if obj.student:
            return obj.student.name
        return obj.student_name_temp
    
    def get_grade(self, obj):
        return obj.get_grade()


# ============================================
# Serializers لنظام تصميم البابل شيت
# ============================================

class TemplateElementSerializer(serializers.ModelSerializer):
    """Serializer لعنصر القالب"""
    element_type_display = serializers.CharField(source='get_element_type_display', read_only=True)
    
    class Meta:
        model = TemplateElement
        fields = [
            'id', 'template', 'element_type', 'element_type_display',
            'position_x', 'position_y', 'width', 'height',
            'z_index', 'config', 'is_visible', 'is_locked', 'created_at'
        ]
        read_only_fields = ['created_at']


class QuestionConfigSerializer(serializers.ModelSerializer):
    """Serializer لإعدادات السؤال"""
    question_type_display = serializers.CharField(source='get_question_type_display', read_only=True)
    
    class Meta:
        model = QuestionConfig
        fields = [
            'id', 'template', 'question_number', 'question_type',
            'question_type_display', 'choices_count', 'choice_labels',
            'points', 'is_required', 'allow_multiple',
            'custom_x', 'custom_y'
        ]


class BubbleSheetTemplateSerializer(serializers.ModelSerializer):
    """Serializer لقالب البابل شيت"""
    elements = TemplateElementSerializer(many=True, read_only=True)
    question_configs = QuestionConfigSerializer(many=True, read_only=True)
    paper_dimensions = serializers.SerializerMethodField()
    paper_size_display = serializers.CharField(source='get_paper_size_display', read_only=True)
    orientation_display = serializers.CharField(source='get_orientation_display', read_only=True)
    direction_display = serializers.CharField(source='get_direction_display', read_only=True)
    bubble_shape_display = serializers.CharField(source='get_bubble_shape_display', read_only=True)
    
    class Meta:
        model = BubbleSheetTemplate
        fields = [
            'id', 'name', 'description',
            # إعدادات الورقة
            'paper_size', 'paper_size_display', 'paper_dimensions',
            'orientation', 'orientation_display',
            'direction', 'direction_display',
            # الهوامش
            'margin_top', 'margin_bottom', 'margin_left', 'margin_right',
            # إعدادات الأسئلة
            'total_questions', 'choices_per_question', 'columns',
            # إعدادات الدوائر
            'bubble_radius', 'bubble_spacing_h', 'bubble_spacing_v',
            'bubble_shape', 'bubble_shape_display',
            # إعدادات الخط
            'font_family', 'font_size', 'choice_labels', 'show_question_numbers',
            # النصوص
            'header_text', 'footer_text', 'instructions_text',
            # بيانات التصميم
            'layout_data',
            # الشعار والعلامة المائية
            'logo', 'watermark', 'watermark_opacity',
            # الحالة
            'is_active', 'is_default',
            # التاريخ
            'created_at', 'updated_at',
            # العلاقات
            'elements', 'question_configs'
        ]
        read_only_fields = ['created_at', 'updated_at']
    
    def get_paper_dimensions(self, obj):
        w, h = obj.get_paper_dimensions()
        return {'width': w, 'height': h}


class BubbleSheetTemplateListSerializer(serializers.ModelSerializer):
    """Serializer مختصر للقوالب في القوائم"""
    paper_dimensions = serializers.SerializerMethodField()
    elements_count = serializers.SerializerMethodField()
    
    class Meta:
        model = BubbleSheetTemplate
        fields = [
            'id', 'name', 'description', 'paper_size', 'orientation',
            'total_questions', 'choices_per_question',
            'paper_dimensions', 'elements_count',
            'is_active', 'is_default', 'created_at'
        ]
    
    def get_paper_dimensions(self, obj):
        w, h = obj.get_paper_dimensions()
        return {'width': w, 'height': h}
    
    def get_elements_count(self, obj):
        return obj.elements.count()


class GeneratedSheetSerializer(serializers.ModelSerializer):
    """Serializer للورقة المولدة"""
    template_name = serializers.CharField(source='template.name', read_only=True)
    
    class Meta:
        model = GeneratedSheet
        fields = [
            'id', 'template', 'template_name', 'exam',
            'sheet_number', 'student_name', 'student_id',
            'barcode_value', 'qr_data', 'pdf_file',
            'bubble_coordinates', 'created_at'
        ]
        read_only_fields = ['created_at', 'bubble_coordinates']


# ============================================
# Serializers لنظام رفع الإجابات
# ============================================

class UploadedAnswerKeySerializer(serializers.ModelSerializer):
    """Serializer لمفتاح الإجابات المرفوع"""
    exam_name = serializers.CharField(source='exam.name', read_only=True)
    file_type_display = serializers.CharField(source='get_file_type_display', read_only=True)
    
    class Meta:
        model = UploadedAnswerKey
        fields = [
            'id', 'exam', 'exam_name', 'model_name',
            'uploaded_file', 'file_type', 'file_type_display',
            'parsed_answers', 'is_valid', 'validation_errors',
            'uploaded_at', 'processed_at'
        ]
        read_only_fields = ['parsed_answers', 'is_valid', 'validation_errors', 'uploaded_at', 'processed_at']


# ============================================
# Serializers لجلسات المسح
# ============================================

class ScannedSheetSerializer(serializers.ModelSerializer):
    """Serializer للورقة الممسوحة"""
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    
    class Meta:
        model = ScannedSheet
        fields = [
            'id', 'session', 'image', 'original_filename',
            'detected_student_id', 'detected_model',
            'extracted_answers', 'score',
            'correct_count', 'wrong_count', 'blank_count', 'multiple_count',
            'status', 'status_display', 'confidence_score', 'error_message',
            'processing_time_ms', 'processed_at', 'created_at'
        ]
        read_only_fields = [
            'detected_student_id', 'detected_model', 'extracted_answers',
            'score', 'correct_count', 'wrong_count', 'blank_count', 'multiple_count',
            'confidence_score', 'processing_time_ms', 'processed_at', 'created_at'
        ]


class ScanSessionSerializer(serializers.ModelSerializer):
    """Serializer لجلسة المسح"""
    exam_name = serializers.CharField(source='exam.name', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    scanned_sheets = ScannedSheetSerializer(many=True, read_only=True)
    
    class Meta:
        model = ScanSession
        fields = [
            'id', 'exam', 'exam_name', 'name',
            'total_sheets', 'processed_sheets', 'successful_sheets', 'failed_sheets',
            'progress_percentage', 'status', 'status_display', 'error_log',
            'started_at', 'completed_at', 'created_at',
            'scanned_sheets'
        ]
        read_only_fields = [
            'total_sheets', 'processed_sheets', 'successful_sheets', 'failed_sheets',
            'progress_percentage', 'status', 'error_log',
            'started_at', 'completed_at', 'created_at'
        ]


class ScanSessionListSerializer(serializers.ModelSerializer):
    """Serializer مختصر لجلسات المسح في القوائم"""
    exam_name = serializers.CharField(source='exam.name', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    
    class Meta:
        model = ScanSession
        fields = [
            'id', 'exam', 'exam_name', 'name',
            'total_sheets', 'processed_sheets', 'successful_sheets', 'failed_sheets',
            'progress_percentage', 'status', 'status_display',
            'created_at'
        ]
