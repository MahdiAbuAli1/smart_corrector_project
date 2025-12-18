# services/omr_processor_v2.py
"""
نظام تصحيح OMR المتقدم
- يدعم اكتشاف العلامات الأربع (Corner Marks)
- تصحيح الانحراف والاستدارة (Skew & Rotation)
- التعامل مع الحواف الناقصة
- Adaptive Thresholding لتحسين الدقة
- دعم Template JSON للتصحيح الدقيق
"""
import cv2
import numpy as np
from typing import Dict, List, Tuple, Optional
import json
import math


class OMRProcessor:
    """معالج OMR متقدم مع دعم التشوهات والحواف الناقصة"""
    
    # أبعاد A4 بالبكسل (300 DPI)
    A4_WIDTH_PX = 2480  # 210mm at 300dpi
    A4_HEIGHT_PX = 3508  # 297mm at 300dpi
    
    # إعدادات التظليل
    FILL_THRESHOLD = 0.45  # عتبة اعتبار الدائرة مظللة
    CORNER_MARK_MIN_SIZE = 15  # الحد الأدنى لحجم العلامة بالبكسل
    CORNER_MARK_MAX_SIZE = 60  # الحد الأقصى لحجم العلامة بالبكسل
    
    def __init__(self, template_json: Optional[Dict] = None):
        """
        تهيئة المعالج
        :param template_json: بيانات القالب (اختياري)
        """
        self.template = template_json
        self.debug_images = {}
        
    def preprocess_image(self, image: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """
        المعالجة المسبقة للصورة
        :return: (gray_image, binary_threshold)
        """
        # تحويل لتدرج الرمادي
        if len(image.shape) == 3:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        else:
            gray = image.copy()
        
        # إزالة الضوضاء
        denoised = cv2.fastNlMeansDenoising(gray, None, 10, 7, 21)
        
        # Adaptive Threshold للتعامل مع الإضاءة غير المتساوية
        binary = cv2.adaptiveThreshold(
            denoised,
            255,
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY_INV,
            11,  # Block size
            2    # C constant
        )
        
        return gray, binary
    
    def detect_corner_marks(self, binary: np.ndarray) -> Optional[List[Tuple[int, int]]]:
        """
        اكتشاف العلامات الأربع في الزوايا
        :return: قائمة بالإحداثيات [top-left, top-right, bottom-left, bottom-right]
        """
        height, width = binary.shape
        
        # البحث عن الكونتورات
        contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        
        # فلترة الكونتورات للعثور على العلامات المربعة
        corner_candidates = []
        for contour in contours:
            x, y, w, h = cv2.boundingRect(contour)
            area = cv2.contourArea(contour)
            
            # شروط العلامة: مربعة تقريباً، حجم مناسب
            aspect_ratio = w / float(h) if h > 0 else 0
            if (self.CORNER_MARK_MIN_SIZE < w < self.CORNER_MARK_MAX_SIZE and
                self.CORNER_MARK_MIN_SIZE < h < self.CORNER_MARK_MAX_SIZE and
                0.7 < aspect_ratio < 1.3):
                
                # حساب مركز العلامة
                cx = x + w // 2
                cy = y + h // 2
                corner_candidates.append((cx, cy, area))
        
        if len(corner_candidates) < 4:
            print(f"⚠️ تم العثور على {len(corner_candidates)} علامات فقط من أصل 4")
            return None
        
        # تصنيف العلامات حسب الموقع (أقرب للزوايا الأربع)
        corners_dict = {
            'top_left': None,
            'top_right': None,
            'bottom_left': None,
            'bottom_right': None
        }
        
        # البحث عن أقرب نقطة لكل زاوية
        corner_positions = [
            ('top_left', 0, 0),
            ('top_right', width, 0),
            ('bottom_left', 0, height),
            ('bottom_right', width, height)
        ]
        
        for name, ref_x, ref_y in corner_positions:
            min_dist = float('inf')
            best_candidate = None
            for cx, cy, area in corner_candidates:
                dist = math.sqrt((cx - ref_x)**2 + (cy - ref_y)**2)
                if dist < min_dist:
                    min_dist = dist
                    best_candidate = (cx, cy)
            corners_dict[name] = best_candidate
        
        # التحقق من العثور على جميع الزوايا
        if None in corners_dict.values():
            return None
        
        return [
            corners_dict['top_left'],
            corners_dict['top_right'],
            corners_dict['bottom_left'],
            corners_dict['bottom_right']
        ]
    
    def perspective_transform(self, image: np.ndarray, 
                              corners: List[Tuple[int, int]]) -> np.ndarray:
        """
        تصحيح المنظور باستخدام العلامات الأربع
        """
        tl, tr, bl, br = corners
        
        # حساب أبعاد الصورة المستهدفة
        width = max(
            math.sqrt((tr[0] - tl[0])**2 + (tr[1] - tl[1])**2),
            math.sqrt((br[0] - bl[0])**2 + (br[1] - bl[1])**2)
        )
        height = max(
            math.sqrt((bl[0] - tl[0])**2 + (bl[1] - tl[1])**2),
            math.sqrt((br[0] - tr[0])**2 + (br[1] - tr[1])**2)
        )
        
        # نقاط المصدر والهدف
        src_pts = np.float32([tl, tr, bl, br])
        dst_pts = np.float32([
            [0, 0],
            [width - 1, 0],
            [0, height - 1],
            [width - 1, height - 1]
        ])
        
        # حساب مصفوفة التحويل
        matrix = cv2.getPerspectiveTransform(src_pts, dst_pts)
        
        # تطبيق التحويل
        result = cv2.warpPerspective(image, matrix, (int(width), int(height)))
        
        return result
    
    def correct_skew(self, image: np.ndarray) -> np.ndarray:
        """
        تصحيح ميل الورقة إذا لم يتم العثور على العلامات
        """
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if len(image.shape) == 3 else image
        
        # حافة Canny
        edges = cv2.Canny(gray, 50, 150, apertureSize=3)
        
        # خطوط Hough
        lines = cv2.HoughLinesP(edges, 1, np.pi/180, 100, minLineLength=100, maxLineGap=10)
        
        if lines is None:
            return image
        
        # حساب زاوية الميل
        angles = []
        for line in lines:
            x1, y1, x2, y2 = line[0]
            angle = math.degrees(math.atan2(y2 - y1, x2 - x1))
            if abs(angle) < 45:  # خطوط أفقية تقريباً
                angles.append(angle)
        
        if not angles:
            return image
        
        median_angle = np.median(angles)
        
        # تطبيق الدوران
        (h, w) = image.shape[:2]
        center = (w // 2, h // 2)
        rotation_matrix = cv2.getRotationMatrix2D(center, median_angle, 1.0)
        rotated = cv2.warpAffine(image, rotation_matrix, (w, h),
                                  flags=cv2.INTER_CUBIC,
                                  borderMode=cv2.BORDER_REPLICATE)
        
        return rotated
    
    def detect_bubbles(self, binary: np.ndarray, 
                       bubble_map: Optional[Dict] = None) -> List[Dict]:
        """
        اكتشاف الدوائر (الفقاعات) وقياس نسبة التظليل
        """
        if bubble_map:
            # استخدام خريطة مواقع الفقاعات من Template
            return self._detect_bubbles_from_template(binary, bubble_map)
        else:
            # اكتشاف تلقائي
            return self._detect_bubbles_auto(binary)
    
    def _detect_bubbles_auto(self, binary: np.ndarray) -> List[Dict]:
        """
        اكتشاف الفقاعات تلقائياً
        """
        contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        
        bubbles = []
        for contour in contours:
            x, y, w, h = cv2.boundingRect(contour)
            area = cv2.contourArea(contour)
            aspect_ratio = w / float(h) if h > 0 else 0
            
            # شروط الفقاعة: دائرية تقريباً، حجم مناسب
            if (12 < w < 50 and 12 < h < 50 and 
                0.7 < aspect_ratio < 1.3 and area > 100):
                
                # قياس نسبة التظليل
                mask = np.zeros(binary.shape, dtype=np.uint8)
                cv2.drawContours(mask, [contour], -1, 255, -1)
                filled_pixels = cv2.countNonZero(cv2.bitwise_and(binary, mask))
                fill_ratio = filled_pixels / area if area > 0 else 0
                
                bubbles.append({
                    'x': x,
                    'y': y,
                    'width': w,
                    'height': h,
                    'fill_ratio': fill_ratio,
                    'is_filled': fill_ratio > self.FILL_THRESHOLD
                })
        
        # ترتيب الفقاعات من أعلى لأسفل ثم من يمين لشمال
        bubbles.sort(key=lambda b: (b['y'], -b['x']))
        
        return bubbles
    
    def _detect_bubbles_from_template(self, binary: np.ndarray, 
                                       bubble_map: Dict) -> List[Dict]:
        """
        اكتشاف الفقاعات باستخدام إحداثيات Template
        """
        bubbles = []
        height, width = binary.shape
        
        for question_key, choices in bubble_map.items():
            question_bubbles = []
            for choice_key, coords in choices.items():
                x, y, r = coords['x'], coords['y'], coords.get('r', 15)
                
                # التحويل من mm إلى pixels (تقريبي: 3.78 px/mm للـ 96 DPI)
                # يمكن تعديل هذا إذا كان الـ DPI مختلف
                px_per_mm = width / 210  # A4 width = 210mm
                px = int(x * px_per_mm)
                py = int(y * (height / 297))  # A4 height = 297mm
                pr = int(r * px_per_mm)
                
                # قياس نسبة التظليل في منطقة الدائرة
                mask = np.zeros(binary.shape, dtype=np.uint8)
                cv2.circle(mask, (px, py), pr, 255, -1)
                filled_pixels = cv2.countNonZero(cv2.bitwise_and(binary, mask))
                total_pixels = np.pi * pr * pr
                fill_ratio = filled_pixels / total_pixels if total_pixels > 0 else 0
                
                question_bubbles.append({
                    'choice': choice_key,
                    'x': px,
                    'y': py,
                    'fill_ratio': fill_ratio,
                    'is_filled': fill_ratio > self.FILL_THRESHOLD
                })
            
            bubbles.append({
                'question': question_key,
                'bubbles': question_bubbles
            })
        
        return bubbles
    
    def extract_answers(self, bubbles_data: List[Dict], 
                        options_per_question: int = 4) -> Dict:
        """
        استخراج الإجابات من بيانات الفقاعات
        """
        answers = {}
        
        # إذا كانت البيانات من Template
        if bubbles_data and 'question' in bubbles_data[0]:
            for item in bubbles_data:
                qnum = item['question']
                filled = [b['choice'] for b in item['bubbles'] if b['is_filled']]
                answers[qnum] = filled
        else:
            # تجميع الفقاعات حسب السؤال
            total_questions = len(bubbles_data) // options_per_question
            for q_idx in range(total_questions):
                q_bubbles = bubbles_data[q_idx * options_per_question:(q_idx + 1) * options_per_question]
                filled = [idx for idx, b in enumerate(q_bubbles) if b['is_filled']]
                answers[str(q_idx + 1)] = filled
        
        return answers
    
    def grade_answers(self, student_answers: Dict, answer_key: Dict) -> Dict:
        """
        تصحيح الإجابات ومقارنتها مع مفتاح الإجابات
        """
        correct_key = answer_key.get('answers', {})
        total_marks = answer_key.get('total_marks', 100)
        
        results = {
            'correct_count': 0,
            'wrong_count': 0,
            'unanswered_count': 0,
            'multiple_count': 0,
            'details': []
        }
        
        total_questions = len(correct_key)
        marks_per_question = total_marks / total_questions if total_questions > 0 else 0
        
        for q_num, correct_answer in correct_key.items():
            student_answer = student_answers.get(str(q_num), [])
            
            detail = {
                'question': q_num,
                'student_answer': student_answer,
                'correct_answer': correct_answer,
                'status': ''
            }
            
            if not student_answer:
                detail['status'] = 'unanswered'
                results['unanswered_count'] += 1
            elif len(student_answer) > 1:
                detail['status'] = 'multiple'
                results['multiple_count'] += 1
            elif student_answer[0] == correct_answer:
                detail['status'] = 'correct'
                results['correct_count'] += 1
            else:
                detail['status'] = 'wrong'
                results['wrong_count'] += 1
            
            results['details'].append(detail)
        
        # حساب الدرجة النهائية
        results['score'] = round(results['correct_count'] * marks_per_question, 2)
        results['total_marks'] = total_marks
        results['percentage'] = round((results['correct_count'] / total_questions) * 100, 1) if total_questions > 0 else 0
        results['total_questions'] = total_questions
        
        return results
    
    def process_sheet(self, image_path: str, answer_key: Dict,
                      options_per_question: int = 4) -> Dict:
        """
        معالجة ورقة إجابة كاملة
        :param image_path: مسار صورة الورقة
        :param answer_key: مفتاح الإجابات
        :param options_per_question: عدد الخيارات لكل سؤال
        :return: نتائج التصحيح
        """
        print("🚀 بدء معالجة OMR المتقدمة...")
        
        # 1. قراءة الصورة
        image = cv2.imread(image_path)
        if image is None:
            return {'error': 'تعذر قراءة الصورة'}
        
        print(f"   - 📷 أبعاد الصورة: {image.shape[1]}x{image.shape[0]}")
        
        # 2. المعالجة المسبقة
        gray, binary = self.preprocess_image(image)
        print("   - ✅ تمت المعالجة المسبقة")
        
        # 3. اكتشاف العلامات الأربع
        corners = self.detect_corner_marks(binary)
        
        if corners:
            print("   - ✅ تم اكتشاف العلامات الأربع")
            # 4. تصحيح المنظور
            aligned = self.perspective_transform(image, corners)
            gray, binary = self.preprocess_image(aligned)
            print("   - ✅ تم تصحيح المنظور")
        else:
            print("   - ⚠️ لم يتم العثور على العلامات، محاولة تصحيح الميل...")
            aligned = self.correct_skew(image)
            gray, binary = self.preprocess_image(aligned)
        
        # 5. اكتشاف الفقاعات
        bubble_map = self.template.get('bubble_map') if self.template else None
        bubbles = self.detect_bubbles(binary, bubble_map)
        print(f"   - ✅ تم اكتشاف {len(bubbles)} فقاعة")
        
        # 6. استخراج الإجابات
        student_answers = self.extract_answers(bubbles, options_per_question)
        print(f"   - ✅ تم استخراج إجابات {len(student_answers)} سؤال")
        
        # 7. التصحيح
        results = self.grade_answers(student_answers, answer_key)
        print(f"   - ✅ النتيجة: {results['score']}/{results['total_marks']} ({results['percentage']}%)")
        
        print("🎉 اكتملت المعالجة بنجاح!")
        return {
            'summary': {
                'score': results['score'],
                'total_marks': results['total_marks'],
                'percentage': results['percentage'],
                'correct_count': results['correct_count'],
                'wrong_count': results['wrong_count'],
                'unanswered_count': results['unanswered_count'],
                'multiple_count': results['multiple_count'],
                'total_questions': results['total_questions']
            },
            'details': results['details']
        }


# للتوافق مع الكود القديم
def process_omr_sheet_advanced(image_path: str, answer_key: Dict, 
                                template_json: Optional[Dict] = None,
                                options_per_question: int = 4) -> Dict:
    """
    دالة مساعدة للاستخدام السريع
    """
    processor = OMRProcessor(template_json)
    return processor.process_sheet(image_path, answer_key, options_per_question)
