"""
مولد أوراق البابل شيت PDF
"""

import os
import logging
from typing import Dict, List, Tuple, Optional
from io import BytesIO

logger = logging.getLogger(__name__)

# الأبعاد بالنقاط (1 inch = 72 points, 1 mm = 2.834645 points)
MM_TO_PT = 2.834645

PAPER_SIZES = {
    'A4': (210 * MM_TO_PT, 297 * MM_TO_PT),
    'A3': (297 * MM_TO_PT, 420 * MM_TO_PT),
    'Letter': (216 * MM_TO_PT, 279 * MM_TO_PT),
    'Legal': (216 * MM_TO_PT, 356 * MM_TO_PT),
}


class BubbleSheetPDFGenerator:
    """مولد أوراق البابل شيت PDF"""
    
    def __init__(self, template_config: dict):
        """
        Args:
            template_config: إعدادات القالب
        """
        self.config = template_config
        self.paper_size = template_config.get('paper_size', 'A4')
        self.orientation = template_config.get('orientation', 'portrait')
        self.direction = template_config.get('direction', 'rtl')
        
        # الهوامش
        self.margin_top = template_config.get('margin_top', 15) * MM_TO_PT
        self.margin_bottom = template_config.get('margin_bottom', 15) * MM_TO_PT
        self.margin_left = template_config.get('margin_left', 15) * MM_TO_PT
        self.margin_right = template_config.get('margin_right', 15) * MM_TO_PT
        
        # إعدادات الأسئلة
        self.total_questions = template_config.get('total_questions', 50)
        self.choices_per_question = template_config.get('choices_per_question', 4)
        self.columns = template_config.get('columns', 2)
        
        # إعدادات الدوائر
        self.bubble_radius = template_config.get('bubble_radius', 3.5) * MM_TO_PT
        self.bubble_spacing_h = template_config.get('bubble_spacing_h', 8) * MM_TO_PT
        self.bubble_spacing_v = template_config.get('bubble_spacing_v', 7) * MM_TO_PT
        self.bubble_shape = template_config.get('bubble_shape', 'circle')
        
        # التسميات
        self.choice_labels = template_config.get('choice_labels', ['A', 'B', 'C', 'D', 'E', 'F'])
        
        # حساب أبعاد الورقة
        self.page_width, self.page_height = self._get_page_dimensions()
        
        # إحداثيات الدوائر للتصحيح
        self.bubble_coordinates = {}
    
    def _get_page_dimensions(self) -> Tuple[float, float]:
        """الحصول على أبعاد الصفحة"""
        w, h = PAPER_SIZES.get(self.paper_size, PAPER_SIZES['A4'])
        if self.orientation == 'landscape':
            return (h, w)
        return (w, h)
    
    def generate_pdf(self, output_path: str, exam_info: dict = None) -> dict:
        """
        توليد ملف PDF
        
        Args:
            output_path: مسار الملف
            exam_info: معلومات الامتحان
            
        Returns:
            dict: نتيجة التوليد مع إحداثيات الدوائر
        """
        try:
            from reportlab.lib.pagesizes import A4, A3, letter, legal
            from reportlab.pdfgen import canvas
            from reportlab.lib.units import mm
            from reportlab.pdfbase import pdfmetrics
            from reportlab.pdfbase.ttfonts import TTFont
            
            # إنشاء PDF
            c = canvas.Canvas(output_path, pagesize=(self.page_width, self.page_height))
            
            # رسم العناصر
            self._draw_fiducial_markers(c)
            self._draw_header(c, exam_info or {})
            self._draw_student_info(c)
            self._draw_student_id_bubbles(c)
            self._draw_answer_grid(c)
            self._draw_instructions(c)
            
            c.save()
            
            return {
                'success': True,
                'file_path': output_path,
                'bubble_coordinates': self.bubble_coordinates,
                'total_questions': self.total_questions,
                'choices_per_question': self.choices_per_question
            }
            
        except ImportError:
            logger.error("ReportLab not installed")
            return {'success': False, 'error': 'مكتبة reportlab غير مثبتة'}
        except Exception as e:
            logger.error(f"PDF generation error: {e}")
            return {'success': False, 'error': str(e)}
    
    def _draw_fiducial_markers(self, c):
        """رسم العلامات المرجعية في الزوايا"""
        marker_size = 8 * MM_TO_PT
        margin = 5 * MM_TO_PT
        
        c.setFillColorRGB(0, 0, 0)
        
        # الزوايا الأربع
        positions = [
            (margin, self.page_height - margin - marker_size),  # أعلى يسار
            (self.page_width - margin - marker_size, self.page_height - margin - marker_size),  # أعلى يمين
            (margin, margin),  # أسفل يسار
            (self.page_width - margin - marker_size, margin),  # أسفل يمين
        ]
        
        for x, y in positions:
            c.rect(x, y, marker_size, marker_size, fill=1, stroke=0)
    
    def _draw_header(self, c, exam_info: dict):
        """رسم رأس الصفحة"""
        header_y = self.page_height - self.margin_top - 20 * MM_TO_PT
        
        c.setFont("Helvetica-Bold", 16)
        
        title = exam_info.get('title', self.config.get('header_text', 'ورقة الإجابة'))
        
        # محاذاة النص
        text_width = c.stringWidth(title, "Helvetica-Bold", 16)
        x = (self.page_width - text_width) / 2
        
        c.drawString(x, header_y, title)
        
        # خط تحت العنوان
        c.setLineWidth(0.5)
        c.line(self.margin_left, header_y - 5 * MM_TO_PT, 
               self.page_width - self.margin_right, header_y - 5 * MM_TO_PT)
    
    def _draw_student_info(self, c):
        """رسم منطقة بيانات الطالب"""
        start_y = self.page_height - self.margin_top - 35 * MM_TO_PT
        
        c.setFont("Helvetica", 10)
        
        fields = [
            "الاسم: _______________________________",
            "الصف: ____________  التاريخ: ____________"
        ]
        
        for i, field in enumerate(fields):
            c.drawString(self.margin_left + 10 * MM_TO_PT, start_y - i * 8 * MM_TO_PT, field)
    
    def _draw_student_id_bubbles(self, c):
        """رسم دوائر رقم الطالب"""
        start_x = self.page_width - self.margin_right - 60 * MM_TO_PT
        start_y = self.page_height - self.margin_top - 35 * MM_TO_PT
        
        digits = 8
        bubble_r = 2.5 * MM_TO_PT
        h_spacing = 5 * MM_TO_PT
        v_spacing = 4 * MM_TO_PT
        
        c.setFont("Helvetica", 6)
        c.setLineWidth(0.5)
        
        # عنوان
        c.setFont("Helvetica-Bold", 8)
        c.drawString(start_x, start_y + 5 * MM_TO_PT, "رقم الطالب")
        
        for d in range(digits):
            x = start_x + d * h_spacing
            
            for n in range(10):
                y = start_y - n * v_spacing
                
                if self.bubble_shape == 'circle':
                    c.circle(x, y, bubble_r, stroke=1, fill=0)
                else:
                    c.rect(x - bubble_r, y - bubble_r, bubble_r * 2, bubble_r * 2, stroke=1, fill=0)
                
                # الرقم
                c.setFont("Helvetica", 5)
                c.drawCentredString(x, y - 1.5, str(n))
    
    def _draw_answer_grid(self, c):
        """رسم شبكة الإجابات"""
        start_y = self.page_height - self.margin_top - 90 * MM_TO_PT
        
        questions_per_column = (self.total_questions + self.columns - 1) // self.columns
        column_width = (self.page_width - self.margin_left - self.margin_right) / self.columns
        
        c.setLineWidth(0.5)
        c.setFont("Helvetica", 8)
        
        for col in range(self.columns):
            col_x = self.margin_left + col * column_width + 10 * MM_TO_PT
            
            for row in range(questions_per_column):
                q_num = col * questions_per_column + row + 1
                if q_num > self.total_questions:
                    break
                
                y = start_y - row * self.bubble_spacing_v
                
                # رقم السؤال
                c.drawString(col_x, y, f"{q_num}.")
                
                # الدوائر
                self.bubble_coordinates[str(q_num)] = {}
                
                for choice in range(self.choices_per_question):
                    bubble_x = col_x + 15 * MM_TO_PT + choice * self.bubble_spacing_h
                    
                    if self.bubble_shape == 'circle':
                        c.circle(bubble_x, y + 1 * MM_TO_PT, self.bubble_radius, stroke=1, fill=0)
                    else:
                        c.rect(bubble_x - self.bubble_radius, y + 1 * MM_TO_PT - self.bubble_radius,
                               self.bubble_radius * 2, self.bubble_radius * 2, stroke=1, fill=0)
                    
                    # حفظ الإحداثيات
                    label = self.choice_labels[choice] if choice < len(self.choice_labels) else chr(65 + choice)
                    self.bubble_coordinates[str(q_num)][label] = {
                        'x': bubble_x,
                        'y': y + 1 * MM_TO_PT,
                        'r': self.bubble_radius
                    }
                    
                    # تسمية الخيار
                    c.setFont("Helvetica", 6)
                    c.drawCentredString(bubble_x, y + 1 * MM_TO_PT - 1, label)
    
    def _draw_instructions(self, c):
        """رسم التعليمات"""
        instructions = self.config.get('instructions_text', 
            "التعليمات: ظلل الدائرة المناسبة باستخدام قلم رصاص. لتغيير إجابتك، امسح جيداً ثم ظلل الإجابة الجديدة.")
        
        c.setFont("Helvetica", 8)
        y = self.margin_bottom + 10 * MM_TO_PT
        c.drawString(self.margin_left, y, instructions)


def generate_bubble_sheet(template_config: dict, output_path: str, exam_info: dict = None) -> dict:
    """دالة مساعدة لتوليد PDF"""
    generator = BubbleSheetPDFGenerator(template_config)
    return generator.generate_pdf(output_path, exam_info)
