from django.db import models
from django.core.validators import MinValueValidator, MaxValueValidator
from django.utils import timezone


class Exam(models.Model):
    """نموذج الامتحان"""
    EXAM_TYPES = [
        ('mcq', 'Multiple Choice (OMR)'),
        ('essay', 'Essay (Handwritten)'),
        ('mixed', 'Mixed'),
    ]
    
    name = models.CharField(max_length=200, verbose_name="اسم الامتحان")
    exam_type = models.CharField(max_length=10, choices=EXAM_TYPES, default='mcq')
    total_questions = models.IntegerField(default=100, verbose_name="عدد الأسئلة")
    total_marks = models.FloatField(default=100.0, verbose_name="الدرجة الكاملة")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    # معلومات إضافية
    description = models.TextField(blank=True, null=True, verbose_name="الوصف")
    duration_minutes = models.IntegerField(null=True, blank=True, verbose_name="المدة بالدقائق")
    
    class Meta:
        verbose_name = "امتحان"
        verbose_name_plural = "الامتحانات"
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.name} ({self.get_exam_type_display()})"


class AnswerKey(models.Model):
    """مفتاح الإجابات للامتحان - يدعم نماذج متعددة"""
    MODEL_CHOICES = [
        ('أ', 'نموذج أ'),
        ('ب', 'نموذج ب'),
        ('ج', 'نموذج ج'),
        ('د', 'نموذج د'),
        ('A', 'Model A'),
        ('B', 'Model B'),
        ('C', 'Model C'),
        ('D', 'Model D'),
    ]
    
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name='answer_keys')
    model_name = models.CharField(
        max_length=50, 
        choices=MODEL_CHOICES,
        default='أ',
        verbose_name="اسم النموذج"
    )
    answers = models.JSONField(verbose_name="مفتاح الإجابات")
    # التنسيق: {"1": 2, "2": 0, "3": 1, ...} حيث 0=A, 1=B, 2=C, 3=D
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = "مفتاح إجابة"
        verbose_name_plural = "مفاتيح الإجابات"
        unique_together = ['exam', 'model_name']  # منع تكرار نفس النموذج لنفس الامتحان
    
    def __str__(self):
        return f"مفتاح إجابة: {self.exam.name} - نموذج {self.model_name}"


# ============================================
# نظام الأسئلة والاختبارات المتكامل
# ============================================

class Question(models.Model):
    """نموذج السؤال"""
    QUESTION_TYPES = [
        ('mcq', 'اختيار متعدد'),
        ('true_false', 'صح/خطأ'),
        ('text', 'نصي (مقالي)'),
    ]
    
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name='questions')
    question_number = models.IntegerField(verbose_name="رقم السؤال")
    question_text = models.TextField(verbose_name="نص السؤال")
    question_type = models.CharField(max_length=20, choices=QUESTION_TYPES, default='mcq', verbose_name="نوع السؤال")
    marks = models.FloatField(default=1.0, verbose_name="الدرجة")
    
    # الإجابة الصحيحة
    correct_option_index = models.IntegerField(null=True, blank=True, verbose_name="رقم الخيار الصحيح")  # 0=A, 1=B, 2=C, 3=D
    correct_boolean = models.BooleanField(null=True, blank=True, verbose_name="الإجابة (صح/خطأ)")  # للأسئلة صح/خطأ
    
    # ترتيب العرض
    order = models.IntegerField(default=0, verbose_name="الترتيب")
    is_active = models.BooleanField(default=True, verbose_name="نشط")
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = "سؤال"
        verbose_name_plural = "الأسئلة"
        ordering = ['order', 'question_number']
        unique_together = ['exam', 'question_number']
    
    def __str__(self):
        return f"س{self.question_number}: {self.question_text[:50]}..."
    
    def get_correct_answer_display(self):
        """إرجاع الإجابة الصحيحة بشكل مقروء"""
        if self.question_type == 'mcq':
            labels = ['A', 'B', 'C', 'D', 'E', 'F']
            if self.correct_option_index is not None and self.correct_option_index < len(labels):
                return labels[self.correct_option_index]
        elif self.question_type == 'true_false':
            return 'صح' if self.correct_boolean else 'خطأ'
        return None


class QuestionOption(models.Model):
    """خيارات الإجابة للسؤال"""
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name='options')
    option_label = models.CharField(max_length=5, verbose_name="رمز الخيار")  # A, B, C, D
    option_text = models.TextField(verbose_name="نص الخيار")
    is_correct = models.BooleanField(default=False, verbose_name="هل صحيح")
    order = models.IntegerField(default=0, verbose_name="الترتيب")
    
    class Meta:
        verbose_name = "خيار إجابة"
        verbose_name_plural = "خيارات الإجابة"
        ordering = ['order']
        unique_together = ['question', 'option_label']
    
    def __str__(self):
        return f"{self.option_label}: {self.option_text[:30]}..."
    
    def save(self, *args, **kwargs):
        # تحديث correct_option_index في Question عند حفظ خيار صحيح
        super().save(*args, **kwargs)
        if self.is_correct:
            labels_order = {'A': 0, 'B': 1, 'C': 2, 'D': 3, 'E': 4, 'F': 5}
            self.question.correct_option_index = labels_order.get(self.option_label.upper(), 0)
            self.question.save(update_fields=['correct_option_index'])


class ExamInstructions(models.Model):
    """تعليمات الاختبار"""
    exam = models.OneToOneField(Exam, on_delete=models.CASCADE, related_name='exam_instructions')
    
    # العنوان والمقدمة
    header_text = models.CharField(max_length=500, blank=True, verbose_name="عنوان التعليمات")
    
    # قائمة التعليمات
    instructions_list = models.JSONField(default=list, verbose_name="قائمة التعليمات")
    # التنسيق: ["التعليمة الأولى", "التعليمة الثانية", ...]
    
    # ملاحظات إضافية
    footer_text = models.TextField(blank=True, verbose_name="ملاحظات التذييل")
    
    # تعليمات المسح الضوئي
    scan_instructions = models.TextField(
        blank=True,
        default="ملء الدوائر بالكامل باستخدام قلم رصاص أسود HB",
        verbose_name="تعليمات المسح"
    )
    
    class Meta:
        verbose_name = "تعليمات اختبار"
        verbose_name_plural = "تعليمات الاختبارات"
    
    def __str__(self):
        return f"تعليمات: {self.exam.name}"
    
    def get_default_instructions(self):
        """إرجاع التعليمات الافتراضية"""
        return [
            "اقرأ جميع الأسئلة بعناية قبل الإجابة",
            "استخدم قلم رصاص HB للإجابة",
            "ظلل الدائرة بالكامل",
            "لا تستخدم سائل التصحيح",
            "لكل سؤال إجابة واحدة صحيحة فقط"
        ]


# ============================================
# نظام إدارة الطلاب والأقسام
# ============================================

class Department(models.Model):
    """الأقسام الدراسية"""
    name = models.CharField(max_length=100, verbose_name="اسم القسم")
    code = models.CharField(max_length=20, unique=True, verbose_name="كود القسم")
    description = models.TextField(blank=True, verbose_name="الوصف")
    is_active = models.BooleanField(default=True, verbose_name="نشط")
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        verbose_name = "قسم"
        verbose_name_plural = "الأقسام"
        ordering = ['name']
    
    def __str__(self):
        return f"{self.name} ({self.code})"


class AcademicLevel(models.Model):
    """المراحل الدراسية"""
    name = models.CharField(max_length=100, verbose_name="اسم المرحلة")
    order = models.IntegerField(default=1, verbose_name="الترتيب")
    is_active = models.BooleanField(default=True, verbose_name="نشط")
    
    class Meta:
        verbose_name = "مرحلة دراسية"
        verbose_name_plural = "المراحل الدراسية"
        ordering = ['order']
    
    def __str__(self):
        return self.name


class Student(models.Model):
    """نموذج الطالب المُحسَّن"""
    STUDY_TYPES = [
        ('morning', 'صباحي'),
        ('evening', 'مسائي'),
        ('distance', 'انتساب'),
    ]
    
    # المعلومات الأساسية
    student_id = models.CharField(max_length=50, unique=True, verbose_name="الرقم الامتحاني")
    name = models.CharField(max_length=100, verbose_name="الاسم")
    email = models.EmailField(blank=True, null=True, verbose_name="البريد الإلكتروني")
    
    # الكود المولد تلقائياً
    generated_code = models.CharField(max_length=20, unique=True, blank=True, null=True, verbose_name="الكود المولد")
    
    # القسم والمرحلة ونوع الدراسة
    department = models.ForeignKey(
        Department, 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True,
        related_name='students',
        verbose_name="القسم"
    )
    academic_level = models.ForeignKey(
        AcademicLevel, 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True,
        related_name='students',
        verbose_name="المرحلة الدراسية"
    )
    study_type = models.CharField(
        max_length=20, 
        choices=STUDY_TYPES, 
        default='morning',
        verbose_name="نوع الدراسة"
    )
    
    # معلومات إضافية
    phone = models.CharField(max_length=20, blank=True, null=True, verbose_name="رقم الهاتف")
    is_active = models.BooleanField(default=True, verbose_name="نشط")
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = "طالب"
        verbose_name_plural = "الطلاب"
        ordering = ['name']
    
    def __str__(self):
        return f"{self.name} ({self.student_id})"
    
    def save(self, *args, **kwargs):
        # توليد الكود تلقائياً إذا لم يكن موجوداً
        if not self.generated_code:
            import secrets
            self.generated_code = f"STU{secrets.token_hex(4).upper()}"
        super().save(*args, **kwargs)


class ExamResult(models.Model):
    """نتيجة الامتحان"""
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name='results')
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='exam_results', null=True, blank=True)
    
    # معلومات الطالب (إذا لم يكن مسجلاً)
    student_name_temp = models.CharField(max_length=100, blank=True, null=True)
    student_id_temp = models.CharField(max_length=50, blank=True, null=True)
    
    # ملف الصورة المرفوعة
    uploaded_image = models.ImageField(upload_to='exam_sheets/%Y/%m/%d/', verbose_name="صورة الورقة")
    
    # النتائج
    score = models.FloatField(verbose_name="الدرجة المحصلة")
    total_marks = models.FloatField(verbose_name="الدرجة الكاملة")
    percentage = models.FloatField(validators=[MinValueValidator(0), MaxValueValidator(100)])
    
    # تفاصيل الإجابات
    answers_data = models.JSONField(verbose_name="بيانات الإجابات")
    # التنسيق: {"1": {"student": 2, "correct": 2, "status": "correct"}, ...}
    
    # إحصائيات
    correct_count = models.IntegerField(default=0)
    wrong_count = models.IntegerField(default=0)
    unanswered_count = models.IntegerField(default=0)
    
    # timestamps
    submitted_at = models.DateTimeField(default=timezone.now)
    processed_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        verbose_name = "نتيجة امتحان"
        verbose_name_plural = "نتائج الامتحانات"
        ordering = ['-submitted_at']
    
    def __str__(self):
        student_name = self.student.name if self.student else self.student_name_temp
        return f"{self.exam.name} - {student_name} ({self.score}/{self.total_marks})"
    
    def get_grade(self):
        """حساب التقدير"""
        if self.percentage >= 90:
            return 'A+'
        elif self.percentage >= 85:
            return 'A'
        elif self.percentage >= 80:
            return 'B+'
        elif self.percentage >= 75:
            return 'B'
        elif self.percentage >= 70:
            return 'C+'
        elif self.percentage >= 65:
            return 'C'
        elif self.percentage >= 60:
            return 'D'
        else:
            return 'F'


class HandwrittenAnswer(models.Model):
    """إجابة مقالية مكتوبة بخط اليد"""
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name='handwritten_answers')
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='handwritten_answers', null=True, blank=True)
    
    # السؤال
    question_number = models.IntegerField(verbose_name="رقم السؤال")
    question_text = models.TextField(verbose_name="نص السؤال")
    model_answer = models.TextField(verbose_name="الإجابة النموذجية")
    max_score = models.FloatField(verbose_name="الدرجة القصوى")
    
    # صورة الإجابة
    answer_image = models.ImageField(upload_to='handwritten_answers/%Y/%m/%d/', verbose_name="صورة الإجابة")
    
    # النتيجة
    score = models.FloatField(null=True, blank=True, verbose_name="الدرجة")
    ai_feedback = models.TextField(blank=True, null=True, verbose_name="ملاحظات الذكاء الاصطناعي")
    grading_data = models.JSONField(null=True, blank=True, verbose_name="بيانات التصحيح")
    
    # الحالة
    is_graded = models.BooleanField(default=False)
    graded_at = models.DateTimeField(null=True, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        verbose_name = "إجابة مكتوبة"
        verbose_name_plural = "إجابات مكتوبة"
        ordering = ['-created_at']
    
    def __str__(self):
        return f"س{self.question_number} - {self.exam.name}"


# ============================================
# نظام تصميم البابل شيت
# ============================================

class BubbleSheetTemplate(models.Model):
    """قالب ورقة البابل شيت"""
    PAPER_SIZES = [
        ('A4', 'A4 (210×297mm)'),
        ('A3', 'A3 (297×420mm)'),
        ('Letter', 'Letter (216×279mm)'),
        ('Legal', 'Legal (216×356mm)'),
    ]
    
    ORIENTATIONS = [
        ('portrait', 'عمودي'),
        ('landscape', 'أفقي'),
    ]
    
    DIRECTIONS = [
        ('rtl', 'من اليمين لليسار'),
        ('ltr', 'من اليسار لليمين'),
    ]
    
    BUBBLE_SHAPES = [
        ('circle', 'دائرة'),
        ('square', 'مربع'),
    ]
    
    name = models.CharField(max_length=200, verbose_name="اسم القالب")
    description = models.TextField(blank=True, verbose_name="الوصف")
    
    # إعدادات الورقة
    paper_size = models.CharField(max_length=20, choices=PAPER_SIZES, default='A4')
    orientation = models.CharField(max_length=20, choices=ORIENTATIONS, default='portrait')
    direction = models.CharField(max_length=10, choices=DIRECTIONS, default='rtl', verbose_name="اتجاه الورقة")
    
    # الهوامش (بالملليمتر)
    margin_top = models.FloatField(default=10.0)
    margin_bottom = models.FloatField(default=10.0)
    margin_left = models.FloatField(default=10.0)
    margin_right = models.FloatField(default=10.0)
    
    # إعدادات الأسئلة
    total_questions = models.IntegerField(default=50, verbose_name="عدد الأسئلة")
    choices_per_question = models.IntegerField(default=4, verbose_name="عدد الخيارات")
    columns = models.IntegerField(default=2, verbose_name="عدد الأعمدة")
    
    # إعدادات الدوائر
    bubble_radius = models.FloatField(default=3.0, verbose_name="نصف قطر الدائرة (mm)")
    bubble_spacing_h = models.FloatField(default=8.0, verbose_name="المسافة الأفقية (mm)")
    bubble_spacing_v = models.FloatField(default=7.0, verbose_name="المسافة العمودية (mm)")
    bubble_shape = models.CharField(max_length=20, choices=BUBBLE_SHAPES, default='circle', verbose_name="شكل الفقاعات")
    
    # إعدادات الخط والتنسيق
    font_family = models.CharField(max_length=100, default='Arial', verbose_name="نوع الخط")
    font_size = models.IntegerField(default=12, verbose_name="حجم الخط")
    choice_labels = models.JSONField(default=list, verbose_name="تسميات الخيارات", blank=True)
    # مثال: ["A", "B", "C", "D"] أو ["أ", "ب", "ج", "د"]
    show_question_numbers = models.BooleanField(default=True, verbose_name="إظهار أرقام الأسئلة")
    
    # نصوص الرأس والتذييل
    header_text = models.CharField(max_length=500, blank=True, verbose_name="نص الرأس")
    footer_text = models.CharField(max_length=500, blank=True, verbose_name="نص التذييل")
    instructions_text = models.TextField(blank=True, verbose_name="التعليمات")
    
    # بيانات التصميم (JSON)
    layout_data = models.JSONField(default=dict, verbose_name="بيانات التخطيط")
    # التنسيق: {"elements": [...], "header": {...}, "footer": {...}}
    
    # الشعار والعلامة المائية
    logo = models.ImageField(upload_to='templates/logos/', blank=True, null=True)
    watermark = models.ImageField(upload_to='templates/watermarks/', blank=True, null=True, verbose_name="العلامة المائية")
    watermark_opacity = models.FloatField(default=0.1, verbose_name="شفافية العلامة المائية")
    
    # الحالة
    is_active = models.BooleanField(default=True)
    is_default = models.BooleanField(default=False)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = "قالب بابل شيت"
        verbose_name_plural = "قوالب البابل شيت"
        ordering = ['-created_at']
    
    def __str__(self):
        return self.name
    
    def get_paper_dimensions(self):
        """الحصول على أبعاد الورقة بالملليمتر"""
        sizes = {
            'A4': (210, 297),
            'A3': (297, 420),
            'Letter': (216, 279),
        }
        w, h = sizes.get(self.paper_size, (210, 297))
        if self.orientation == 'landscape':
            return (h, w)
        return (w, h)


class TemplateElement(models.Model):
    """عنصر في قالب البابل شيت (للسحب والإفلات)"""
    ELEMENT_TYPES = [
        ('header', 'رأس الصفحة'),
        ('logo', 'الشعار'),
        ('title', 'العنوان'),
        ('student_info', 'بيانات الطالب'),
        ('student_id_bubbles', 'رقم الطالب (دوائر)'),
        ('answer_grid', 'شبكة الإجابات'),
        ('instructions', 'التعليمات'),
        ('barcode', 'الباركود'),
        ('qrcode', 'رمز QR'),
        ('text', 'نص حر'),
        ('line', 'خط فاصل'),
        ('box', 'مربع'),
    ]
    
    template = models.ForeignKey(BubbleSheetTemplate, on_delete=models.CASCADE, related_name='elements')
    element_type = models.CharField(max_length=50, choices=ELEMENT_TYPES)
    
    # الموقع (بالنسبة المئوية أو بالملم)
    position_x = models.FloatField(default=0, verbose_name="الموضع X")
    position_y = models.FloatField(default=0, verbose_name="الموضع Y")
    width = models.FloatField(default=100, verbose_name="العرض")
    height = models.FloatField(default=50, verbose_name="الارتفاع")
    
    # الترتيب (z-index)
    z_index = models.IntegerField(default=0)
    
    # إعدادات العنصر (JSON)
    config = models.JSONField(default=dict)
    # أمثلة:
    # للنص: {"text": "...", "font_size": 14, "bold": true, "align": "center"}
    # للدوائر: {"start_question": 1, "end_question": 25, "choices": 4}
    # للشعار: {"image_url": "...", "scale": 1.0}
    
    # الحالة
    is_visible = models.BooleanField(default=True)
    is_locked = models.BooleanField(default=False)
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        verbose_name = "عنصر قالب"
        verbose_name_plural = "عناصر القوالب"
        ordering = ['z_index']


class GeneratedSheet(models.Model):
    """ورقة بابل شيت مُولَّدة"""
    template = models.ForeignKey(BubbleSheetTemplate, on_delete=models.CASCADE, related_name='sheets')
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name='generated_sheets', null=True, blank=True)
    
    # معلومات الورقة
    sheet_number = models.IntegerField(default=1)
    student_name = models.CharField(max_length=200, blank=True)
    student_id = models.CharField(max_length=50, blank=True)
    
    # الباركود
    barcode_value = models.CharField(max_length=100, blank=True)
    qr_data = models.JSONField(default=dict)
    
    # ملف PDF المُولَّد
    pdf_file = models.FileField(upload_to='generated_sheets/', blank=True, null=True)
    
    # Metadata للتصحيح
    bubble_coordinates = models.JSONField(default=dict, verbose_name="إحداثيات الدوائر")
    # التنسيق: {"1": {"A": {"x": 100, "y": 200, "r": 10}, "B": {...}}, ...}
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        verbose_name = "ورقة مُولَّدة"
        verbose_name_plural = "أوراق مُولَّدة"
    
    def __str__(self):
        return f"ورقة {self.sheet_number} - {self.template.name}"


class QuestionConfig(models.Model):
    """إعدادات السؤال الفردي في القالب"""
    QUESTION_TYPES = [
        ('mcq', 'اختيار من متعدد'),
        ('true_false', 'صح/خطأ'),
        ('scale', 'مقياس'),
        ('grid_in', 'إدخال رقمي'),
    ]
    
    template = models.ForeignKey(BubbleSheetTemplate, on_delete=models.CASCADE, related_name='question_configs')
    question_number = models.IntegerField(verbose_name="رقم السؤال")
    question_type = models.CharField(max_length=20, choices=QUESTION_TYPES, default='mcq', verbose_name="نوع السؤال")
    choices_count = models.IntegerField(default=4, verbose_name="عدد الخيارات")
    choice_labels = models.JSONField(default=list, blank=True, verbose_name="تسميات الخيارات")
    # مثال: ["A", "B", "C", "D"] أو ["صح", "خطأ"]
    
    points = models.FloatField(default=1.0, verbose_name="الدرجة")
    is_required = models.BooleanField(default=True, verbose_name="إجباري")
    allow_multiple = models.BooleanField(default=False, verbose_name="السماح بإجابات متعددة")
    
    # موقع مخصص (اختياري)
    custom_x = models.FloatField(null=True, blank=True, verbose_name="موقع X مخصص")
    custom_y = models.FloatField(null=True, blank=True, verbose_name="موقع Y مخصص")
    
    class Meta:
        verbose_name = "إعدادات سؤال"
        verbose_name_plural = "إعدادات الأسئلة"
        ordering = ['question_number']
        unique_together = ['template', 'question_number']
    
    def __str__(self):
        return f"سؤال {self.question_number} - {self.template.name}"


class UploadedAnswerKey(models.Model):
    """مفتاح إجابات مرفوع من ملف"""
    FILE_TYPES = [
        ('csv', 'CSV'),
        ('excel', 'Excel'),
        ('json', 'JSON'),
    ]
    
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name='uploaded_answer_keys')
    model_name = models.CharField(max_length=50, default='أ', verbose_name="اسم النموذج")
    
    # الملف المرفوع
    uploaded_file = models.FileField(upload_to='answer_keys/%Y/%m/%d/', verbose_name="ملف الإجابات")
    file_type = models.CharField(max_length=20, choices=FILE_TYPES)
    
    # الإجابات المستخرجة
    parsed_answers = models.JSONField(default=dict, verbose_name="الإجابات المستخرجة")
    # التنسيق: {"1": 0, "2": 2, "3": 1, ...} حيث القيمة هي index الإجابة الصحيحة
    
    # حالة المعالجة
    is_valid = models.BooleanField(default=False)
    validation_errors = models.JSONField(default=list, blank=True)
    
    uploaded_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    
    class Meta:
        verbose_name = "مفتاح إجابات مرفوع"
        verbose_name_plural = "مفاتيح الإجابات المرفوعة"
    
    def __str__(self):
        return f"مفتاح {self.exam.name} - نموذج {self.model_name}"


class ScanSession(models.Model):
    """جلسة مسح أوراق الطلاب"""
    STATUS_CHOICES = [
        ('pending', 'قيد الانتظار'),
        ('processing', 'جاري المعالجة'),
        ('completed', 'مكتمل'),
        ('failed', 'فشل'),
    ]
    
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name='scan_sessions')
    name = models.CharField(max_length=200, verbose_name="اسم الجلسة")
    
    # إحصائيات
    total_sheets = models.IntegerField(default=0, verbose_name="إجمالي الأوراق")
    processed_sheets = models.IntegerField(default=0, verbose_name="الأوراق المعالجة")
    successful_sheets = models.IntegerField(default=0, verbose_name="الأوراق الناجحة")
    failed_sheets = models.IntegerField(default=0, verbose_name="الأوراق الفاشلة")
    
    # الحالة
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    error_log = models.JSONField(default=list, blank=True)
    
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        verbose_name = "جلسة مسح"
        verbose_name_plural = "جلسات المسح"
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.name} - {self.exam.name}"
    
    @property
    def progress_percentage(self):
        if self.total_sheets == 0:
            return 0
        return round((self.processed_sheets / self.total_sheets) * 100, 1)


class ScannedSheet(models.Model):
    """ورقة ممسوحة فردية"""
    STATUS_CHOICES = [
        ('pending', 'قيد الانتظار'),
        ('processing', 'جاري المعالجة'),
        ('success', 'نجاح'),
        ('failed', 'فشل'),
        ('needs_review', 'تحتاج مراجعة'),
    ]
    
    session = models.ForeignKey(ScanSession, on_delete=models.CASCADE, related_name='scanned_sheets')
    
    # الصورة
    image = models.ImageField(upload_to='scanned_sheets/%Y/%m/%d/', verbose_name="صورة الورقة")
    original_filename = models.CharField(max_length=255, blank=True)
    
    # معلومات الطالب المستخرجة
    detected_student_id = models.CharField(max_length=50, blank=True, verbose_name="رقم الطالب المكتشف")
    detected_model = models.CharField(max_length=10, blank=True, verbose_name="النموذج المكتشف")
    
    # الإجابات المستخرجة
    extracted_answers = models.JSONField(default=dict, verbose_name="الإجابات المستخرجة")
    # التنسيق: {"1": [0], "2": [2], "3": [], ...}
    
    # نتائج التصحيح
    score = models.FloatField(null=True, blank=True, verbose_name="الدرجة")
    correct_count = models.IntegerField(default=0)
    wrong_count = models.IntegerField(default=0)
    blank_count = models.IntegerField(default=0)
    multiple_count = models.IntegerField(default=0, verbose_name="إجابات متعددة")
    
    # الحالة
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    confidence_score = models.FloatField(default=0, verbose_name="درجة الثقة")
    error_message = models.TextField(blank=True)
    
    # معلومات المعالجة
    processing_time_ms = models.IntegerField(null=True, blank=True, verbose_name="وقت المعالجة (مللي ثانية)")
    processed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        verbose_name = "ورقة ممسوحة"
        verbose_name_plural = "أوراق ممسوحة"
        ordering = ['created_at']
    
    def __str__(self):
        return f"ورقة {self.detected_student_id or 'غير معروف'} - {self.session.name}"
