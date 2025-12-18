"""
خدمة Gemini API لتصحيح الأسئلة المقالية
"""

import google.generativeai as genai
from PIL import Image
import json
from typing import Dict, Any, Optional
import logging

logger = logging.getLogger(__name__)


class GeminiHandwritingGrader:
    """
    تصحيح الأسئلة المقالية المكتوبة بخط اليد باستخدام Gemini
    """
    
    def __init__(self, api_key: str):
        """
        تهيئة الخدمة
        
        Args:
            api_key: مفتاح API من Google
        """
        genai.configure(api_key=api_key)
        # استخدام gemini-1.5-pro الذي يدعم الصور والنصوص
        self.model = genai.GenerativeModel('gemini-1.5-pro')
        logger.info("تم تهيئة Gemini API بنجاح")
    
    def extract_text_from_image(self, image_path: str, language: str = "ar") -> Dict[str, Any]:
        """
        استخراج النص من صورة الإجابة المكتوبة بخط اليد
        
        Args:
            image_path: مسار صورة الإجابة
            language: لغة النص (ar للعربية، en للإنجليزية)
        
        Returns:
            قاموس يحتوي على:
            - extracted_text: النص المستخرج
            - confidence: مستوى الثقة في الاستخراج
        """
        try:
            image = Image.open(image_path)
            
            if language == "ar":
                prompt = """
اقرأ النص المكتوب بخط اليد في هذه الصورة بدقة.
استخرج كل النص الموجود في الصورة كما هو، حتى لو كان الخط غير واضح.

**المطلوب:**
1. اقرأ النص بالكامل
2. احتفظ بتنسيق النص (فقرات، نقاط، إلخ)
3. إذا كانت هناك كلمات غير واضحة، ضع [غير واضح] مكانها

**الرد يجب أن يكون فقط النص المستخرج، بدون أي إضافات.**
"""
            else:
                prompt = """
Read the handwritten text in this image carefully.
Extract all the text exactly as written, even if the handwriting is unclear.

**Required:**
1. Read all the text
2. Keep text formatting (paragraphs, bullets, etc.)
3. If any words are unclear, put [unclear] in their place

**Response should be ONLY the extracted text, nothing else.**
"""
            
            response = self.model.generate_content([prompt, image])
            extracted_text = response.text.strip()
            
            logger.info(f"تم استخراج النص بنجاح. الطول: {len(extracted_text)} حرف")
            
            return {
                "success": True,
                "extracted_text": extracted_text,
                "raw_response": response.text
            }
            
        except Exception as e:
            logger.error(f"خطأ في استخراج النص: {str(e)}")
            return {
                "success": False,
                "error": str(e),
                "extracted_text": ""
            }
    
    def grade_essay(
        self, 
        image_path: str, 
        question_text: str,
        model_answer: str, 
        max_score: float,
        language: str = "ar"
    ) -> Dict[str, Any]:
        """
        تصحيح إجابة مقالية
        
        الطريقة:
        1. استخراج نص إجابة الطالب من الصورة
        2. مقارنتها مع الإجابة النموذجية
        3. إعطاء درجة وتقييم
        
        Args:
            image_path: مسار صورة الإجابة
            question_text: نص السؤال (يكتبه المدرس)
            model_answer: الإجابة النموذجية (يكتبها المدرس)
            max_score: الدرجة القصوى
            language: لغة التصحيح (ar للعربية، en للإنجليزية)
        
        Returns:
            قاموس يحتوي على:
            - student_answer_text: نص إجابة الطالب المستخرج
            - score: الدرجة المقترحة
            - feedback: التغذية الراجعة
            - strengths: نقاط القوة
            - weaknesses: نقاط الضعف
            - suggestions: اقتراحات للتحسين
        """
        try:
            # الخطوة 1: استخراج نص إجابة الطالب
            logger.info("الخطوة 1: استخراج نص إجابة الطالب من الصورة...")
            extraction_result = self.extract_text_from_image(image_path, language)
            
            if not extraction_result.get("success"):
                return {
                    "error": "فشل في استخراج النص من الصورة",
                    "details": extraction_result.get("error"),
                    "score": 0
                }
            
            student_answer_text = extraction_result["extracted_text"]
            
            # الخطوة 2: تصحيح الإجابة بناءً على النص المستخرج
            logger.info("الخطوة 2: تصحيح الإجابة ومقارنتها بالإجابة النموذجية...")
            grading_result = self._grade_extracted_text(
                question_text=question_text,
                student_answer_text=student_answer_text,
                model_answer=model_answer,
                max_score=max_score,
                language=language
            )
            
            # إضافة النص المستخرج للنتيجة
            grading_result['student_answer_text'] = student_answer_text
            
            return grading_result
            
        except Exception as e:
            logger.error(f"خطأ في التصحيح: {str(e)}")
            return {
                "error": str(e),
                "score": 0,
                "feedback": "حدث خطأ أثناء التصحيح",
                "strengths": [],
                "weaknesses": [],
                "suggestions": []
            }
    
    def _grade_extracted_text(
        self,
        question_text: str,
        student_answer_text: str,
        model_answer: str,
        max_score: float,
        language: str
    ) -> Dict[str, Any]:
        """
        تصحيح النص المستخرج من إجابة الطالب
        """
        
        if language == "ar":
            prompt = f"""
أنت مصحح خبير للأسئلة المقالية. مهمتك تصحيح إجابة الطالب ومقارنتها بالإجابة النموذجية.

**السؤال:**
{question_text}

**الإجابة النموذجية:**
{model_answer}

**إجابة الطالب (تم استخراجها من الصورة):**
{student_answer_text}

**الدرجة القصوى:** {max_score}

**المطلوب منك:**
1. قراءة إجابة الطالب بعناية
2. مقارنتها بالإجابة النموذجية
3. تقييم مدى صحة ودقة واكتمال الإجابة
4. إعطاء درجة عادلة من {max_score}

**معايير التقييم:**
- المحتوى الصحيح: هل ذكر النقاط الأساسية؟
- الدقة: هل المعلومات صحيحة؟
- الاكتمال: هل أجاب على جميع جوانب السؤال؟
- التنظيم: هل الإجابة منظمة ومفهومة؟

**يرجى تقديم تقييمك بهذا التنسيق الدقيق (JSON فقط):**

{{
  "score": [الدرجة من {max_score}],
  "feedback": "[تعليق عام مفصل على الإجابة]",
  "strengths": ["نقطة قوة 1", "نقطة قوة 2", ...],
  "weaknesses": ["نقطة ضعف 1", "نقطة ضعف 2", ...],
  "suggestions": ["اقتراح للتحسين 1", "اقتراح 2", ...],
  "missing_points": ["نقطة مهمة من الإجابة النموذجية لم يذكرها الطالب 1", ...]
}}

**ملاحظات مهمة:**
- كن عادلاً ودقيقاً في التقييم
- أعط درجات جزئية للإجابات الصحيحة جزئياً
- ركز على المحتوى والفهم
- استخدم JSON صحيح فقط في الرد
"""
        else:  # English
            prompt = f"""
You are an expert essay grader. Your task is to grade the student's answer and compare it with the model answer.

**Question:**
{question_text}

**Model Answer:**
{model_answer}

**Student's Answer (extracted from image):**
{student_answer_text}

**Maximum Score:** {max_score}

**Your Task:**
1. Carefully read the student's answer
2. Compare it with the model answer
3. Evaluate accuracy, completeness, and understanding
4. Assign a fair score out of {max_score}

**Grading Criteria:**
- Correct Content: Did they mention key points?
- Accuracy: Is the information correct?
- Completeness: Did they answer all aspects?
- Organization: Is the answer well-organized?

**Please provide your assessment in this exact format (JSON only):**

{{
  "score": [score out of {max_score}],
  "feedback": "[detailed general comment]",
  "strengths": ["strength 1", "strength 2", ...],
  "weaknesses": ["weakness 1", "weakness 2", ...],
  "suggestions": ["improvement suggestion 1", "suggestion 2", ...],
  "missing_points": ["important point from model answer that student missed 1", ...]
}}

**Important Notes:**
- Be fair and accurate
- Give partial credit for partially correct answers
- Focus on content and understanding
- Use only valid JSON in response
"""
        
        try:
            response = self.model.generate_content(prompt)
            result = self._parse_response(response.text, max_score)
            return result
            
        except Exception as e:
            logger.error(f"خطأ في التصحيح: {e}")
            return {
                "score": 0,
                "feedback": f"خطأ في التصحيح: {str(e)}",
                "strengths": [],
                "weaknesses": [],
                "suggestions": []
            }
    
    def _parse_response(self, response_text: str, max_score: float) -> Dict[str, Any]:
        """تحليل استجابة Gemini"""
        try:
            # محاولة استخراج JSON من النص
            start = response_text.find('{')
            end = response_text.rfind('}') + 1
            
            if start != -1 and end != 0:
                json_str = response_text[start:end]
                result = json.loads(json_str)
                
                # التحقق من الدرجة
                score = float(result.get('score', 0))
                if score > max_score:
                    score = max_score
                elif score < 0:
                    score = 0
                
                return {
                    "score": round(score, 2),
                    "feedback": result.get('feedback', ''),
                    "strengths": result.get('strengths', []),
                    "weaknesses": result.get('weaknesses', []),
                    "suggestions": result.get('suggestions', []),
                    "missing_points": result.get('missing_points', []),
                    "raw_response": response_text
                }
            else:
                # إذا فشل التحليل
                return {
                    "score": max_score * 0.5,
                    "feedback": response_text,
                    "strengths": [],
                    "weaknesses": [],
                    "suggestions": [],
                    "missing_points": [],
                    "raw_response": response_text,
                    "parsing_error": "لم يتم العثور على JSON صحيح"
                }
                
        except json.JSONDecodeError as e:
            logger.error(f"خطأ في تحليل JSON: {e}")
            return {
                "score": 0,
                "feedback": response_text,
                "strengths": [],
                "weaknesses": [],
                "suggestions": [],
                "missing_points": [],
                "raw_response": response_text,
                "parsing_error": str(e)
            }


# دالة مساعدة للاستخدام السريع
def grade_handwritten_answer(
    api_key: str,
    image_path: str,
    question_text: str,
    model_answer: str,
    max_score: float,
    language: str = "ar"
) -> Dict[str, Any]:
    """
    دالة سريعة لتصحيح إجابة واحدة
    """
    grader = GeminiHandwritingGrader(api_key)
    return grader.grade_essay(
        image_path=image_path,
        question_text=question_text,
        model_answer=model_answer,
        max_score=max_score,
        language=language
    )
