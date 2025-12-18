"""
مولد التقارير
تقارير الطلاب والفصل بصيغ PDF و Excel و CSV
"""

import os
import csv
import json
import logging
from typing import List, Dict, Optional
from datetime import datetime
from io import BytesIO

logger = logging.getLogger(__name__)


class ReportGenerator:
    """مولد التقارير"""
    
    def __init__(self):
        self.reports_dir = 'reports'
    
    def generate_student_report_pdf(self, result_data: dict, output_path: str) -> dict:
        """
        توليد تقرير PDF فردي للطالب
        
        Args:
            result_data: بيانات نتيجة الطالب
            output_path: مسار الملف
        """
        try:
            from reportlab.lib.pagesizes import A4
            from reportlab.lib import colors
            from reportlab.lib.units import mm
            from reportlab.pdfgen import canvas
            from reportlab.platypus import Table, TableStyle
            
            c = canvas.Canvas(output_path, pagesize=A4)
            width, height = A4
            
            # العنوان
            c.setFont("Helvetica-Bold", 18)
            c.drawCentredString(width / 2, height - 40 * mm, "تقرير نتيجة الامتحان")
            
            # معلومات الطالب
            c.setFont("Helvetica", 12)
            y = height - 60 * mm
            
            info = [
                f"الطالب: {result_data.get('student_name', 'غير معروف')}",
                f"رقم الطالب: {result_data.get('student_id', '-')}",
                f"الامتحان: {result_data.get('exam_name', '-')}",
                f"التاريخ: {result_data.get('date', datetime.now().strftime('%Y-%m-%d'))}",
            ]
            
            for line in info:
                c.drawString(40 * mm, y, line)
                y -= 8 * mm
            
            # النتيجة
            y -= 10 * mm
            c.setFont("Helvetica-Bold", 14)
            c.drawString(40 * mm, y, "النتيجة:")
            
            y -= 15 * mm
            c.setFont("Helvetica", 12)
            
            score = result_data.get('score', 0)
            total = result_data.get('total_marks', 100)
            percentage = (score / total * 100) if total > 0 else 0
            
            results = [
                f"الدرجة: {score} / {total}",
                f"النسبة المئوية: {percentage:.1f}%",
                f"الإجابات الصحيحة: {result_data.get('correct_count', 0)}",
                f"الإجابات الخاطئة: {result_data.get('wrong_count', 0)}",
                f"بدون إجابة: {result_data.get('unanswered_count', 0)}",
                f"التقدير: {self._get_grade(percentage)}",
            ]
            
            for line in results:
                c.drawString(50 * mm, y, line)
                y -= 8 * mm
            
            # جدول الإجابات (اختياري)
            answers_data = result_data.get('answers_data', {})
            if answers_data and len(answers_data) <= 50:
                y -= 15 * mm
                c.setFont("Helvetica-Bold", 12)
                c.drawString(40 * mm, y, "تفاصيل الإجابات:")
                y -= 10 * mm
                
                # إنشاء جدول مختصر
                table_data = [['السؤال', 'إجابتك', 'الصحيحة', 'الحالة']]
                
                for q_num, q_data in sorted(answers_data.items(), key=lambda x: int(x[0])):
                    student_ans = self._choice_to_letter(q_data.get('student', -1))
                    correct_ans = self._choice_to_letter(q_data.get('correct', -1))
                    status = '✓' if q_data.get('status') == 'correct' else '✗'
                    table_data.append([q_num, student_ans, correct_ans, status])
                    
                    if len(table_data) > 26:  # حد للجدول
                        table_data.append(['...', '...', '...', '...'])
                        break
            
            c.save()
            return {'success': True, 'file_path': output_path}
            
        except Exception as e:
            logger.error(f"PDF report error: {e}")
            return {'success': False, 'error': str(e)}
    
    def generate_class_report_pdf(self, results: List[dict], exam_info: dict, output_path: str) -> dict:
        """توليد تقرير PDF جماعي للفصل"""
        try:
            from reportlab.lib.pagesizes import A4
            from reportlab.lib import colors
            from reportlab.lib.units import mm
            from reportlab.pdfgen import canvas
            
            c = canvas.Canvas(output_path, pagesize=A4)
            width, height = A4
            
            # العنوان
            c.setFont("Helvetica-Bold", 18)
            c.drawCentredString(width / 2, height - 30 * mm, "تقرير نتائج الفصل")
            
            c.setFont("Helvetica", 12)
            c.drawCentredString(width / 2, height - 40 * mm, exam_info.get('name', 'الامتحان'))
            
            # الإحصائيات
            y = height - 60 * mm
            c.setFont("Helvetica-Bold", 12)
            c.drawString(40 * mm, y, "إحصائيات عامة:")
            
            y -= 10 * mm
            c.setFont("Helvetica", 11)
            
            total_students = len(results)
            avg_score = sum(r.get('percentage', 0) for r in results) / total_students if total_students > 0 else 0
            max_score = max((r.get('percentage', 0) for r in results), default=0)
            min_score = min((r.get('percentage', 0) for r in results), default=0)
            passed = sum(1 for r in results if r.get('percentage', 0) >= 60)
            
            stats = [
                f"عدد الطلاب: {total_students}",
                f"المتوسط: {avg_score:.1f}%",
                f"أعلى درجة: {max_score:.1f}%",
                f"أدنى درجة: {min_score:.1f}%",
                f"نسبة النجاح: {(passed/total_students*100):.1f}%" if total_students > 0 else "نسبة النجاح: 0%",
            ]
            
            for stat in stats:
                c.drawString(50 * mm, y, stat)
                y -= 7 * mm
            
            # جدول النتائج
            y -= 15 * mm
            c.setFont("Helvetica-Bold", 12)
            c.drawString(40 * mm, y, "النتائج:")
            
            y -= 10 * mm
            c.setFont("Helvetica", 9)
            
            # رأس الجدول
            headers = ['#', 'الاسم', 'الدرجة', 'النسبة', 'التقدير']
            x_positions = [20 * mm, 35 * mm, 100 * mm, 130 * mm, 160 * mm]
            
            for i, header in enumerate(headers):
                c.drawString(x_positions[i], y, header)
            
            y -= 5 * mm
            c.line(20 * mm, y, 180 * mm, y)
            y -= 5 * mm
            
            # البيانات
            for idx, result in enumerate(sorted(results, key=lambda x: x.get('percentage', 0), reverse=True), 1):
                if y < 30 * mm:
                    c.showPage()
                    y = height - 30 * mm
                
                row = [
                    str(idx),
                    result.get('student_name', '-')[:20],
                    f"{result.get('score', 0)}/{result.get('total_marks', 100)}",
                    f"{result.get('percentage', 0):.1f}%",
                    self._get_grade(result.get('percentage', 0))
                ]
                
                for i, cell in enumerate(row):
                    c.drawString(x_positions[i], y, str(cell))
                
                y -= 6 * mm
            
            c.save()
            return {'success': True, 'file_path': output_path}
            
        except Exception as e:
            logger.error(f"Class report error: {e}")
            return {'success': False, 'error': str(e)}
    
    def export_to_excel(self, results: List[dict], output_path: str) -> dict:
        """تصدير النتائج إلى Excel"""
        try:
            import openpyxl
            from openpyxl.styles import Font, Alignment, Border, Side, PatternFill
            
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "النتائج"
            
            # تنسيق الرأس
            header_font = Font(bold=True, size=12)
            header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
            header_font_white = Font(bold=True, size=12, color="FFFFFF")
            
            headers = ['#', 'اسم الطالب', 'رقم الطالب', 'الدرجة', 'الدرجة الكاملة', 
                      'النسبة %', 'صحيح', 'خطأ', 'فارغ', 'التقدير']
            
            for col, header in enumerate(headers, 1):
                cell = ws.cell(row=1, column=col, value=header)
                cell.font = header_font_white
                cell.fill = header_fill
                cell.alignment = Alignment(horizontal='center')
            
            # البيانات
            for idx, result in enumerate(results, 1):
                row = idx + 1
                percentage = result.get('percentage', 0)
                
                ws.cell(row=row, column=1, value=idx)
                ws.cell(row=row, column=2, value=result.get('student_name', '-'))
                ws.cell(row=row, column=3, value=result.get('student_id', '-'))
                ws.cell(row=row, column=4, value=result.get('score', 0))
                ws.cell(row=row, column=5, value=result.get('total_marks', 100))
                ws.cell(row=row, column=6, value=round(percentage, 1))
                ws.cell(row=row, column=7, value=result.get('correct_count', 0))
                ws.cell(row=row, column=8, value=result.get('wrong_count', 0))
                ws.cell(row=row, column=9, value=result.get('unanswered_count', 0))
                ws.cell(row=row, column=10, value=self._get_grade(percentage))
            
            # تعديل عرض الأعمدة
            ws.column_dimensions['B'].width = 25
            ws.column_dimensions['C'].width = 15
            
            wb.save(output_path)
            return {'success': True, 'file_path': output_path}
            
        except ImportError:
            return {'success': False, 'error': 'مكتبة openpyxl غير مثبتة'}
        except Exception as e:
            logger.error(f"Excel export error: {e}")
            return {'success': False, 'error': str(e)}
    
    def export_to_csv(self, results: List[dict], output_path: str) -> dict:
        """تصدير النتائج إلى CSV"""
        try:
            with open(output_path, 'w', newline='', encoding='utf-8-sig') as f:
                writer = csv.writer(f)
                
                # الرأس
                writer.writerow(['#', 'اسم الطالب', 'رقم الطالب', 'الدرجة', 
                               'الدرجة الكاملة', 'النسبة %', 'صحيح', 'خطأ', 'فارغ', 'التقدير'])
                
                # البيانات
                for idx, result in enumerate(results, 1):
                    percentage = result.get('percentage', 0)
                    writer.writerow([
                        idx,
                        result.get('student_name', '-'),
                        result.get('student_id', '-'),
                        result.get('score', 0),
                        result.get('total_marks', 100),
                        round(percentage, 1),
                        result.get('correct_count', 0),
                        result.get('wrong_count', 0),
                        result.get('unanswered_count', 0),
                        self._get_grade(percentage)
                    ])
            
            return {'success': True, 'file_path': output_path}
            
        except Exception as e:
            logger.error(f"CSV export error: {e}")
            return {'success': False, 'error': str(e)}
    
    def _get_grade(self, percentage: float) -> str:
        """حساب التقدير"""
        if percentage >= 90: return 'A+'
        elif percentage >= 85: return 'A'
        elif percentage >= 80: return 'B+'
        elif percentage >= 75: return 'B'
        elif percentage >= 70: return 'C+'
        elif percentage >= 65: return 'C'
        elif percentage >= 60: return 'D'
        else: return 'F'
    
    def _choice_to_letter(self, choice: int) -> str:
        """تحويل رقم الاختيار إلى حرف"""
        if choice < 0: return '-'
        return chr(65 + choice)  # A, B, C, D...
