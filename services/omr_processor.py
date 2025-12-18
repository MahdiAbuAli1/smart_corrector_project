# # services/omr_processor.py
# import cv2
# import numpy as np
# import imutils
# from typing import List, Dict

# def process_omr_sheet(template_path: str, student_sheet_path: str, questions_per_row: int = 5, options_per_question: int = 4) -> Dict:
#     # ... (انسخ الكود الكامل من الاستجابة السابقة هنا) ...
#     """
#     يعالج ورقة إجابة طالب بمقارنتها مع القالب المرجعي.
#     ينفذ تصحيح المنظور، اكتشاف الدوائر، وقياس نسبة التظليل.
#     """
#     print("🚀 بدء معالجة ورقة OMR...")

#     # 1. المعالجة المسبقة للقالب
#     template_image = cv2.imread(template_path)
#     template_gray = cv2.cvtColor(template_image, cv2.COLOR_BGR2GRAY)
#     template_blurred = cv2.GaussianBlur(template_gray, (5, 5), 0)
#     template_thresh = cv2.threshold(template_blurred, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)[1]

#     # 2. اكتشاف الدوائر في القالب
#     print("   - 🔍 اكتشاف دوائر الإجابة في القالب المرجعي...")
#     template_contours = cv2.findContours(template_thresh.copy(), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
#     template_contours = imutils.grab_contours(template_contours)

#     question_contours = []
#     for c in template_contours:
#         (x, y, w, h) = cv2.boundingRect(c)
#         aspect_ratio = w / float(h)
#         if w >= 20 and h >= 20 and 0.9 <= aspect_ratio <= 1.1:
#             question_contours.append(c)
    
#     if len(question_contours) == 0:
#         return {"error": "No contours found in template. Check image quality and thresholds."}
        
#     print(f"   - ✅ تم العثور على {len(question_contours)} دائرة محتملة في القالب.")

#     # 3. فرز الدوائر من الأعلى للأسفل ثم من اليسار لليمين
#     question_contours = sorted(question_contours, key=lambda c: (cv2.boundingRect(c)[1], cv2.boundingRect(c)[0]))

#     # 4. المعالجة المسبقة لورقة الطالب وتصحيح المنظور
#     print("   - 🖼️ معالجة ورقة الطالب وتصحيح المنظور...")
#     student_image = cv2.imread(student_sheet_path)
#     student_gray = cv2.cvtColor(student_image, cv2.COLOR_BGR2GRAY)

#     # محاذاة ورقة الطالب مع القالب
#     orb = cv2.ORB_create(500)
#     kp1, des1 = orb.detectAndCompute(template_gray, None)
#     kp2, des2 = orb.detectAndCompute(student_gray, None)

#     bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
#     matches = bf.match(des1, des2)
#     matches = sorted(matches, key=lambda x: x.distance)

#     # استخدام أفضل 50 مطابقة لتصحيح المنظور
#     points1 = np.float32([kp1[m.queryIdx].pt for m in matches[:50]]).reshape(-1, 1, 2)
#     points2 = np.float32([kp2[m.trainIdx].pt for m in matches[:50]]).reshape(-1, 1, 2)

#     h_matrix, _ = cv2.findHomography(points2, points1, cv2.RANSAC, 5.0)
#     height, width = template_image.shape[:2]
#     aligned_student_sheet = cv2.warpPerspective(student_image, h_matrix, (width, height))

#     # تطبيق نفس خطوات المعالجة على الورقة المحاذية
#     aligned_gray = cv2.cvtColor(aligned_student_sheet, cv2.COLOR_BGR2GRAY)
#     aligned_blurred = cv2.GaussianBlur(aligned_gray, (5, 5), 0)
#     aligned_thresh = cv2.threshold(aligned_blurred, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)[1]

#     # 5. قياس نسبة التظليل لكل دائرة
#     print("   - 📊 قياس نسبة التظليل لكل إجابة...")
#     results = {"answers": []}
#     total_questions = len(question_contours) // options_per_question

#     for q_index in range(total_questions):
#         question_num = q_index + 1
#         bubbles = question_contours[q_index * options_per_question : (q_index + 1) * options_per_question]
        
#         fill_ratios = []
#         for bubble_contour in bubbles:
#             mask = np.zeros(aligned_thresh.shape, dtype="uint8")
#             cv2.drawContours(mask, [bubble_contour], -1, 255, -1)
            
#             mask = cv2.bitwise_and(aligned_thresh, aligned_thresh, mask=mask)
#             total_pixels = cv2.countNonZero(mask)
            
#             # حساب المساحة الفعلية للدائرة لتكون النسبة أكثر دقة
#             (x, y, w, h) = cv2.boundingRect(bubble_contour)
#             bubble_area = np.pi * ((w / 2) ** 2)
#             fill_ratio = total_pixels / float(bubble_area) if bubble_area > 0 else 0
#             fill_ratios.append(round(fill_ratio, 3))

#         # 6. تحديد الإجابة المختارة وحالات الخطأ
#         fill_threshold = 0.55  # عتبة التظليل (قابلة للتعديل)
#         selected_options = [i for i, ratio in enumerate(fill_ratios) if ratio > fill_threshold]
        
#         status = "auto_corrected"
#         if len(selected_options) == 0:
#             status = "not_answered"
#         elif len(selected_options) > 1:
#             status = "review_required_multiple_bubbles"

#         results["answers"].append({
#             "question_number": question_num,
#             "selected_options": selected_options,
#             "fill_ratios": fill_ratios,
#             "status": status
#         })

#     print("✅ اكتملت معالجة OMR بنجاح.")
#     return results
# services/omr_processor.py
import cv2
import numpy as np
from typing import List, Dict

def process_omr_sheet_standalone(image_path: str, answer_key: Dict, options_per_question: int = 4) -> Dict:
    """
    يعالج ورقة OMR بدون الحاجة لقالب، ويصححها باستخدام مفتاح الإجابات.
    """
    print("🚀 بدء معالجة OMR الذكية (بدون قالب)...")
    
    image = cv2.imread(image_path)
    if image is None:
        return {"error": "Could not read the image file."}

    # 1. المعالجة المسبقة للصورة
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    thresh = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)[1]

    # 2. اكتشاف جميع الدوائر في الصفحة
    print("   - 🔍 اكتشاف جميع الدوائر في الصفحة...")
    contours, _ = cv2.findContours(thresh.copy(), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    
    question_contours = []
    for c in contours:
        (x, y, w, h) = cv2.boundingRect(c)
        aspect_ratio = w / float(h)
        # تعديل الشروط لتكون أكثر مرونة
        if 15 < w < 40 and 15 < h < 40 and 0.8 <= aspect_ratio <= 1.2:
            question_contours.append(c)
            
    if len(question_contours) < options_per_question:
        return {"error": f"Not enough bubbles found. Found only {len(question_contours)}."}

    print(f"   - ✅ تم العثور على {len(question_contours)} دائرة محتملة.")

    # 3. فرز الدوائر حسب الأعمدة ثم الصفوف
    # هذا هو الجزء الذكي: نفترض أن هناك فجوات كبيرة بين الأعمدة
    bounding_boxes = [cv2.boundingRect(c) for c in question_contours]
    
    # فرز مبدئي حسب الإحداثي السيني (X) لتحديد الأعمدة
    sorted_boxes = sorted(zip(question_contours, bounding_boxes), key=lambda b: b[1][0])
    
    columns = []
    current_column = []
    last_x = -1
    column_gap_threshold = 100 # يمكن تعديل هذه القيمة حسب المسافة بين الأعمدة

    for contour, box in sorted_boxes:
        if last_x != -1 and box[0] > last_x + column_gap_threshold:
            columns.append(current_column)
            current_column = []
        current_column.append((contour, box))
        last_x = box[0]
    columns.append(current_column)

    print(f"   - 📊 تم تقسيم الدوائر إلى {len(columns)} أعمدة.")

    # فرز الدوائر داخل كل عمود من الأعلى للأسفل
    sorted_contours = []
    for col in columns:
        col_sorted = sorted(col, key=lambda b: b[1][1])
        sorted_contours.extend([c for c, b in col_sorted])

    # 4. قياس التظليل والتصحيح
    print("   - 📝 قياس التظليل ومقارنته بمفتاح الإجابات...")
    student_answers = {}
    total_questions = len(sorted_contours) // options_per_question
    
    for q_index in range(total_questions):
        question_num = q_index + 1
        bubbles = sorted_contours[q_index * options_per_question : (q_index + 1) * options_per_question]
        
        fill_ratios = []
        for bubble_contour in bubbles:
            mask = np.zeros(thresh.shape, dtype="uint8")
            cv2.drawContours(mask, [bubble_contour], -1, 255, -1)
            mask = cv2.bitwise_and(thresh, thresh, mask=mask)
            total_pixels = cv2.countNonZero(mask)
            bubble_area = cv2.contourArea(bubble_contour)
            fill_ratio = total_pixels / float(bubble_area) if bubble_area > 0 else 0
            fill_ratios.append(fill_ratio)

        fill_threshold = 0.5
        selected_options = [i for i, ratio in enumerate(fill_ratios) if ratio > fill_threshold]
        student_answers[str(question_num)] = selected_options

    # 5. حساب النتيجة
    score = 0
    correct_answers_count = 0
    wrong_answers_count = 0
    unanswered_count = 0
    detailed_results = []

    correct_key = answer_key.get("answers", {})
    
    for q_num_str, student_choice_list in student_answers.items():
        is_correct = False
        status = ""
        
        correct_choice = correct_key.get(q_num_str)

        if len(student_choice_list) == 0:
            status = "unanswered"
            unanswered_count += 1
        elif len(student_choice_list) > 1:
            status = "multiple_answers"
            wrong_answers_count += 1
        elif correct_choice is not None and student_choice_list[0] == correct_choice:
            status = "correct"
            is_correct = True
            correct_answers_count += 1
        else:
            status = "wrong"
            wrong_answers_count += 1
            
        detailed_results.append({
            "question": q_num_str,
            "student_answer": student_choice_list,
            "correct_answer": correct_choice,
            "status": status
        })

    total_marks = answer_key.get("total_marks", total_questions)
    marks_per_question = total_marks / total_questions if total_questions > 0 else 0
    final_score = correct_answers_count * marks_per_question

    summary = {
        "final_score": round(final_score, 2),
        "total_marks": total_marks,
        "correct_count": correct_answers_count,
        "wrong_count": wrong_answers_count,
        "unanswered_count": unanswered_count,
        "total_questions": total_questions
    }

    print("✅ اكتمل التصحيح الذكي بنجاح.")
    return {"summary": summary, "details": detailed_results}
