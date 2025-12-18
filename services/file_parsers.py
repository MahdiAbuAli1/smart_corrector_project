"""
معالج ملفات الإجابات
يدعم CSV, Excel, JSON
"""

import csv
import json
import logging
from typing import Dict, List, Tuple, Optional
from io import StringIO
from pathlib import Path

logger = logging.getLogger(__name__)


class AnswerFileParser:
    """معالج ملفات الإجابات الصحيحة"""
    
    SUPPORTED_FORMATS = ['csv', 'xlsx', 'xls', 'json']
    CHOICE_MAPPINGS = {
        'A': 0, 'B': 1, 'C': 2, 'D': 3, 'E': 4, 'F': 5,
        'a': 0, 'b': 1, 'c': 2, 'd': 3, 'e': 4, 'f': 5,
        'أ': 0, 'ب': 1, 'ج': 2, 'د': 3, 'هـ': 4, 'و': 5,
        '1': 0, '2': 1, '3': 2, '4': 3, '5': 4, '6': 5,
    }
    
    def __init__(self, total_questions: int = 100, choices_per_question: int = 4):
        self.total_questions = total_questions
        self.choices_per_question = choices_per_question
    
    def parse_file(self, file_path: str) -> Tuple[Dict[str, int], List[str]]:
        """
        قراءة ملف الإجابات
        
        Returns:
            Tuple[Dict, List]: (الإجابات المستخرجة, قائمة الأخطاء)
        """
        path = Path(file_path)
        ext = path.suffix.lower().lstrip('.')
        
        if ext == 'csv':
            return self.parse_csv(file_path)
        elif ext in ['xlsx', 'xls']:
            return self.parse_excel(file_path)
        elif ext == 'json':
            return self.parse_json(file_path)
        else:
            return {}, [f"صيغة الملف غير مدعومة: {ext}"]
    
    def parse_csv(self, file_path: str) -> Tuple[Dict[str, int], List[str]]:
        """قراءة إجابات من ملف CSV"""
        answers = {}
        errors = []
        
        try:
            with open(file_path, 'r', encoding='utf-8-sig') as f:
                # محاولة اكتشاف الفاصل
                sample = f.read(1024)
                f.seek(0)
                
                dialect = csv.Sniffer().sniff(sample, delimiters=',;\t')
                reader = csv.DictReader(f, dialect=dialect)
                
                # البحث عن أعمدة السؤال والإجابة
                fieldnames = reader.fieldnames or []
                q_col = self._find_column(fieldnames, ['question', 'q', 'رقم', 'سؤال', 'رقم السؤال'])
                a_col = self._find_column(fieldnames, ['answer', 'a', 'إجابة', 'الإجابة', 'الجواب'])
                
                if not q_col or not a_col:
                    # محاولة قراءة بدون أسماء أعمدة
                    f.seek(0)
                    reader = csv.reader(f, dialect=dialect)
                    for row in reader:
                        if len(row) >= 2:
                            q_num = str(row[0]).strip()
                            answer = str(row[1]).strip()
                            result = self._parse_answer(q_num, answer)
                            if result:
                                answers[result[0]] = result[1]
                            elif q_num.isdigit():
                                errors.append(f"إجابة غير صالحة للسؤال {q_num}: {answer}")
                else:
                    for row in reader:
                        q_num = str(row.get(q_col, '')).strip()
                        answer = str(row.get(a_col, '')).strip()
                        result = self._parse_answer(q_num, answer)
                        if result:
                            answers[result[0]] = result[1]
                        elif q_num:
                            errors.append(f"إجابة غير صالحة للسؤال {q_num}: {answer}")
                            
        except Exception as e:
            errors.append(f"خطأ في قراءة ملف CSV: {str(e)}")
            logger.error(f"CSV parse error: {e}")
        
        return answers, errors
    
    def parse_excel(self, file_path: str) -> Tuple[Dict[str, int], List[str]]:
        """قراءة إجابات من ملف Excel"""
        answers = {}
        errors = []
        
        try:
            import openpyxl
            
            wb = openpyxl.load_workbook(file_path, read_only=True)
            ws = wb.active
            
            rows = list(ws.iter_rows(values_only=True))
            if not rows:
                return {}, ["الملف فارغ"]
            
            # البحث عن صف الرأس
            header = rows[0] if rows else []
            q_col_idx = self._find_column_index(header, ['question', 'q', 'رقم', 'سؤال'])
            a_col_idx = self._find_column_index(header, ['answer', 'a', 'إجابة', 'الإجابة'])
            
            start_row = 1 if q_col_idx is not None else 0
            if q_col_idx is None:
                q_col_idx = 0
            if a_col_idx is None:
                a_col_idx = 1
            
            for row in rows[start_row:]:
                if len(row) > max(q_col_idx, a_col_idx):
                    q_num = str(row[q_col_idx] or '').strip()
                    answer = str(row[a_col_idx] or '').strip()
                    result = self._parse_answer(q_num, answer)
                    if result:
                        answers[result[0]] = result[1]
                    elif q_num and q_num.replace('.', '').isdigit():
                        errors.append(f"إجابة غير صالحة للسؤال {q_num}: {answer}")
            
            wb.close()
            
        except ImportError:
            errors.append("مكتبة openpyxl غير مثبتة. قم بتنفيذ: pip install openpyxl")
        except Exception as e:
            errors.append(f"خطأ في قراءة ملف Excel: {str(e)}")
            logger.error(f"Excel parse error: {e}")
        
        return answers, errors
    
    def parse_json(self, file_path: str) -> Tuple[Dict[str, int], List[str]]:
        """قراءة إجابات من ملف JSON"""
        answers = {}
        errors = []
        
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            # دعم تنسيقات متعددة
            if isinstance(data, dict):
                if 'answers' in data:
                    data = data['answers']
                
                for key, value in data.items():
                    result = self._parse_answer(str(key), str(value))
                    if result:
                        answers[result[0]] = result[1]
                    else:
                        errors.append(f"إجابة غير صالحة للسؤال {key}: {value}")
                        
            elif isinstance(data, list):
                for i, item in enumerate(data, 1):
                    if isinstance(item, dict):
                        q_num = str(item.get('question', item.get('q', i)))
                        answer = str(item.get('answer', item.get('a', '')))
                    else:
                        q_num = str(i)
                        answer = str(item)
                    
                    result = self._parse_answer(q_num, answer)
                    if result:
                        answers[result[0]] = result[1]
                    else:
                        errors.append(f"إجابة غير صالحة للسؤال {q_num}: {answer}")
                        
        except json.JSONDecodeError as e:
            errors.append(f"ملف JSON غير صالح: {str(e)}")
        except Exception as e:
            errors.append(f"خطأ في قراءة ملف JSON: {str(e)}")
            logger.error(f"JSON parse error: {e}")
        
        return answers, errors
    
    def parse_from_content(self, content: str, file_type: str) -> Tuple[Dict[str, int], List[str]]:
        """قراءة من محتوى نصي"""
        if file_type == 'json':
            try:
                data = json.loads(content)
                answers = {}
                errors = []
                for key, value in data.items():
                    result = self._parse_answer(str(key), str(value))
                    if result:
                        answers[result[0]] = result[1]
                return answers, errors
            except:
                return {}, ["JSON غير صالح"]
        
        elif file_type == 'csv':
            answers = {}
            errors = []
            reader = csv.reader(StringIO(content))
            for row in reader:
                if len(row) >= 2:
                    result = self._parse_answer(row[0].strip(), row[1].strip())
                    if result:
                        answers[result[0]] = result[1]
            return answers, errors
        
        return {}, [f"نوع غير مدعوم: {file_type}"]
    
    def _parse_answer(self, question: str, answer: str) -> Optional[Tuple[str, int]]:
        """تحويل الإجابة إلى رقم"""
        # تنظيف رقم السؤال
        q_num = question.replace('.', '').strip()
        if not q_num.isdigit():
            return None
        
        # تحويل الإجابة
        answer = answer.strip().upper()
        
        if answer in self.CHOICE_MAPPINGS:
            return (q_num, self.CHOICE_MAPPINGS[answer])
        
        # محاولة كرقم
        if answer.isdigit():
            idx = int(answer)
            if 0 <= idx < self.choices_per_question:
                return (q_num, idx)
            elif 1 <= idx <= self.choices_per_question:
                return (q_num, idx - 1)
        
        return None
    
    def _find_column(self, columns: List[str], patterns: List[str]) -> Optional[str]:
        """البحث عن عمود بأنماط متعددة"""
        for col in columns:
            col_lower = col.lower().strip()
            for pattern in patterns:
                if pattern.lower() in col_lower:
                    return col
        return None
    
    def _find_column_index(self, columns: tuple, patterns: List[str]) -> Optional[int]:
        """البحث عن فهرس العمود"""
        for i, col in enumerate(columns):
            if col:
                col_lower = str(col).lower().strip()
                for pattern in patterns:
                    if pattern.lower() in col_lower:
                        return i
        return None
    
    def validate_answers(self, answers: Dict[str, int]) -> Tuple[bool, List[str]]:
        """التحقق من صحة الإجابات"""
        errors = []
        
        if not answers:
            errors.append("لا توجد إجابات")
            return False, errors
        
        # التحقق من الأرقام
        for q_num, answer in answers.items():
            if not isinstance(answer, int) or answer < 0 or answer >= self.choices_per_question:
                errors.append(f"إجابة غير صالحة للسؤال {q_num}: {answer}")
        
        # التحقق من الأسئلة المفقودة
        for i in range(1, self.total_questions + 1):
            if str(i) not in answers:
                errors.append(f"السؤال {i} غير موجود")
        
        return len(errors) == 0, errors


def parse_answer_file(file_path: str, total_questions: int = 100, choices: int = 4) -> dict:
    """دالة مساعدة للاستخدام السريع"""
    parser = AnswerFileParser(total_questions, choices)
    answers, errors = parser.parse_file(file_path)
    return {
        'answers': answers,
        'errors': errors,
        'is_valid': len(errors) == 0,
        'count': len(answers)
    }
