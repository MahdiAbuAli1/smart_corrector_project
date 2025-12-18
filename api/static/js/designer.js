/**
 * مصمم البابل شيت - محرك السحب والإفلات
 */

class BubbleSheetDesigner {
  constructor() {
    this.canvas = document.getElementById("paper-preview");
    this.elements = [];
    this.selectedElement = null;
    this.elementIdCounter = 0;
    this.zoom = 1;
    this.history = [];
    this.historyIndex = -1;

    this.settings = {
      paperSize: "A4",
      orientation: "portrait",
      direction: "rtl",
      totalQuestions: 50,
      choicesCount: 4,
      bubbleShape: "circle",
    };

    this.init();
  }

  init() {
    this.initDragDrop();
    this.initToolbar();
    this.initSettings();
    this.updatePaperSize();
  }

  // السحب والإفلات
  initDragDrop() {
    const items = document.querySelectorAll(".element-item");

    items.forEach((item) => {
      item.addEventListener("dragstart", (e) => {
        e.dataTransfer.setData("elementType", item.dataset.type);
        item.classList.add("dragging");
      });

      item.addEventListener("dragend", () => {
        item.classList.remove("dragging");
      });
    });

    this.canvas.addEventListener("dragover", (e) => {
      e.preventDefault();
    });

    this.canvas.addEventListener("drop", (e) => {
      e.preventDefault();
      const type = e.dataTransfer.getData("elementType");
      if (type) {
        const rect = this.canvas.getBoundingClientRect();
        const x = (e.clientX - rect.left) / this.zoom;
        const y = (e.clientY - rect.top) / this.zoom;
        this.addElement(type, x, y);
      }
    });

    // النقر على الورقة
    this.canvas.addEventListener("click", (e) => {
      if (e.target === this.canvas) {
        this.deselectAll();
      }
    });
  }

  // إضافة عنصر جديد
  addElement(type, x = 50, y = 50) {
    const id = `element-${++this.elementIdCounter}`;
    const config = this.getDefaultConfig(type);

    const element = {
      id,
      type,
      x,
      y,
      width: config.width || 150,
      height: config.height || 50,
      config,
    };

    this.elements.push(element);
    this.renderElement(element);
    this.selectElement(id);
    this.saveHistory();
  }

  getDefaultConfig(type) {
    const configs = {
      header: {
        text: "رأس الصفحة",
        fontSize: 18,
        bold: true,
        width: 400,
        height: 40,
      },
      logo: { width: 80, height: 80 },
      title: {
        text: "اسم الامتحان",
        fontSize: 24,
        bold: true,
        width: 300,
        height: 40,
      },
      student_info: { width: 200, height: 100 },
      student_id_bubbles: { digits: 10, width: 180, height: 120 },
      answer_grid: {
        startQuestion: 1,
        endQuestion: 25,
        choices: this.settings.choicesCount,
        width: 200,
        height: 400,
      },
      instructions: {
        text: "التعليمات...",
        fontSize: 12,
        width: 400,
        height: 80,
      },
      barcode: { value: "123456789", width: 150, height: 50 },
      qrcode: { data: "exam-001", size: 80, width: 80, height: 80 },
      text: { text: "نص حر", fontSize: 14, width: 200, height: 30 },
      line: { width: 400, height: 2 },
      box: { width: 100, height: 100, borderWidth: 1 },
    };
    return configs[type] || {};
  }

  renderElement(element) {
    const div = document.createElement("div");
    div.id = element.id;
    div.className = "template-element";
    div.style.cssText = `
            left: ${element.x}px;
            top: ${element.y}px;
            width: ${element.width}px;
            height: ${element.height}px;
        `;

    div.innerHTML = this.getElementHTML(element);

    // مقابض التحجيم
    ["nw", "ne", "sw", "se"].forEach((pos) => {
      const handle = document.createElement("div");
      handle.className = `resize-handle ${pos}`;
      div.appendChild(handle);
    });

    this.addElementEvents(div, element);
    this.canvas.appendChild(div);
  }

  getElementHTML(element) {
    const { type, config } = element;

    switch (type) {
      case "header":
      case "title":
      case "text":
        return `<div style="font-size:${config.fontSize}px;font-weight:${
          config.bold ? "bold" : "normal"
        };padding:5px;">${config.text}</div>`;

      case "logo":
        return `<div class="logo-placeholder" style="width:100%;height:100%;background:#f0f0f0;display:flex;align-items:center;justify-content:center;"><i class="fas fa-image" style="font-size:24px;color:#999;"></i></div>`;

      case "student_info":
        return `<div style="padding:10px;font-size:12px;border:1px solid #ccc;">
                    <div>الاسم: _______________</div>
                    <div style="margin-top:8px;">الصف: _______________</div>
                </div>`;

      case "student_id_bubbles":
        return this.renderStudentIdBubbles(config.digits);

      case "answer_grid":
        return this.renderAnswerGrid(config);

      case "instructions":
        return `<div style="font-size:${config.fontSize}px;padding:10px;border:1px solid #ddd;background:#f9f9f9;">${config.text}</div>`;

      case "barcode":
        return `<div class="barcode-element"><i class="fas fa-barcode" style="font-size:36px;"></i></div>`;

      case "qrcode":
        return `<div class="qr-element"><i class="fas fa-qrcode" style="font-size:48px;"></i></div>`;

      case "line":
        return `<div style="width:100%;height:100%;background:#333;"></div>`;

      case "box":
        return `<div style="width:100%;height:100%;border:${config.borderWidth}px solid #333;"></div>`;

      default:
        return `<div>${type}</div>`;
    }
  }

  renderStudentIdBubbles(digits) {
    let html = '<div class="student-id-grid">';
    for (let d = 0; d < digits; d++) {
      html += '<div class="id-column">';
      for (let n = 0; n <= 9; n++) {
        html += `<div class="id-bubble">${n}</div>`;
      }
      html += "</div>";
    }
    html += "</div>";
    return html;
  }

  renderAnswerGrid(config) {
    const { startQuestion, endQuestion, choices } = config;
    const labels = ["A", "B", "C", "D", "E", "F", "G", "H", "I", "J"];

    let html = '<div class="answer-grid-element">';
    for (let q = startQuestion; q <= endQuestion; q++) {
      html += `<div class="answer-row"><span class="question-num">${q}</span>`;
      for (let c = 0; c < choices; c++) {
        html += `<div class="bubble" title="${labels[c]}"></div>`;
      }
      html += "</div>";
    }
    html += "</div>";
    return html;
  }

  addElementEvents(div, element) {
    let isDragging = false;
    let startX, startY, origX, origY;

    div.addEventListener("mousedown", (e) => {
      if (e.target.classList.contains("resize-handle")) return;

      this.selectElement(element.id);
      isDragging = true;
      startX = e.clientX;
      startY = e.clientY;
      origX = element.x;
      origY = element.y;
      e.preventDefault();
    });

    document.addEventListener("mousemove", (e) => {
      if (!isDragging) return;

      const dx = (e.clientX - startX) / this.zoom;
      const dy = (e.clientY - startY) / this.zoom;

      element.x = Math.max(0, origX + dx);
      element.y = Math.max(0, origY + dy);

      div.style.left = element.x + "px";
      div.style.top = element.y + "px";
    });

    document.addEventListener("mouseup", () => {
      if (isDragging) {
        isDragging = false;
        this.saveHistory();
      }
    });

    // حذف بـ Delete
    document.addEventListener("keydown", (e) => {
      if (e.key === "Delete" && this.selectedElement === element.id) {
        this.deleteElement(element.id);
      }
    });
  }

  selectElement(id) {
    this.deselectAll();
    this.selectedElement = id;
    const div = document.getElementById(id);
    if (div) div.classList.add("selected");
    this.showProperties(id);
  }

  deselectAll() {
    document.querySelectorAll(".template-element.selected").forEach((el) => {
      el.classList.remove("selected");
    });
    this.selectedElement = null;
    document.querySelector(".no-selection").style.display = "block";
    document.querySelector(".properties-content").style.display = "none";
  }

  deleteElement(id) {
    const div = document.getElementById(id);
    if (div) div.remove();
    this.elements = this.elements.filter((e) => e.id !== id);
    this.deselectAll();
    this.saveHistory();
  }

  showProperties(id) {
    const element = this.elements.find((e) => e.id === id);
    if (!element) return;

    document.querySelector(".no-selection").style.display = "none";
    const panel = document.querySelector(".properties-content");
    panel.style.display = "block";

    panel.innerHTML = `
            <div class="settings-group">
                <label>النوع</label>
                <input type="text" value="${element.type}" disabled>
            </div>
            <div class="settings-group">
                <label>الموضع X</label>
                <input type="number" id="prop-x" value="${Math.round(
                  element.x
                )}">
            </div>
            <div class="settings-group">
                <label>الموضع Y</label>
                <input type="number" id="prop-y" value="${Math.round(
                  element.y
                )}">
            </div>
            <div class="settings-group">
                <label>العرض</label>
                <input type="number" id="prop-width" value="${element.width}">
            </div>
            <div class="settings-group">
                <label>الارتفاع</label>
                <input type="number" id="prop-height" value="${element.height}">
            </div>
            <button class="btn btn-danger" style="width:100%;margin-top:1rem;" onclick="designer.deleteElement('${id}')">
                <i class="fas fa-trash"></i> حذف
            </button>
        `;

    // تحديث القيم
    ["x", "y", "width", "height"].forEach((prop) => {
      const input = document.getElementById(`prop-${prop}`);
      if (input) {
        input.addEventListener("change", (e) => {
          element[prop] = parseFloat(e.target.value);
          const div = document.getElementById(id);
          div.style[prop === "x" ? "left" : prop === "y" ? "top" : prop] =
            element[prop] + "px";
          this.saveHistory();
        });
      }
    });
  }

  // شريط الأدوات
  initToolbar() {
    document
      .getElementById("btn-undo")
      ?.addEventListener("click", () => this.undo());
    document
      .getElementById("btn-redo")
      ?.addEventListener("click", () => this.redo());
    document
      .getElementById("btn-zoom-in")
      ?.addEventListener("click", () => this.setZoom(this.zoom + 0.1));
    document
      .getElementById("btn-zoom-out")
      ?.addEventListener("click", () => this.setZoom(this.zoom - 0.1));
    document
      .getElementById("btn-save")
      ?.addEventListener("click", () => this.save());
    document
      .getElementById("btn-export")
      ?.addEventListener("click", () => this.exportPDF());
    document
      .getElementById("btn-preview")
      ?.addEventListener("click", () => this.preview());
  }

  initSettings() {
    document.getElementById("paper-size")?.addEventListener("change", (e) => {
      this.settings.paperSize = e.target.value;
      this.updatePaperSize();
    });
    document.getElementById("orientation")?.addEventListener("change", (e) => {
      this.settings.orientation = e.target.value;
      this.updatePaperSize();
    });
    document
      .getElementById("total-questions")
      ?.addEventListener("change", (e) => {
        this.settings.totalQuestions = parseInt(e.target.value);
      });
    document
      .getElementById("choices-count")
      ?.addEventListener("change", (e) => {
        this.settings.choicesCount = parseInt(e.target.value);
      });
  }

  updatePaperSize() {
    const sizes = { A4: [210, 297], A3: [297, 420], Letter: [216, 279] };
    let [w, h] = sizes[this.settings.paperSize] || [210, 297];

    if (this.settings.orientation === "landscape") [w, h] = [h, w];

    this.canvas.style.width = w + "mm";
    this.canvas.style.minHeight = h + "mm";
    this.canvas.classList.toggle(
      "landscape",
      this.settings.orientation === "landscape"
    );
  }

  setZoom(level) {
    this.zoom = Math.max(0.5, Math.min(2, level));
    this.canvas.style.transform = `scale(${this.zoom})`;
    document.getElementById("zoom-level").textContent =
      Math.round(this.zoom * 100) + "%";
  }

  // السجل
  saveHistory() {
    this.history = this.history.slice(0, this.historyIndex + 1);
    this.history.push(JSON.stringify(this.elements));
    this.historyIndex = this.history.length - 1;
  }

  undo() {
    if (this.historyIndex > 0) {
      this.historyIndex--;
      this.loadState(this.history[this.historyIndex]);
    }
  }

  redo() {
    if (this.historyIndex < this.history.length - 1) {
      this.historyIndex++;
      this.loadState(this.history[this.historyIndex]);
    }
  }

  loadState(state) {
    this.elements = JSON.parse(state);
    this.canvas.innerHTML = "";
    this.elements.forEach((el) => this.renderElement(el));
  }

  // الحفظ والتصدير
  async save() {
    const data = {
      settings: this.settings,
      elements: this.elements,
    };

    try {
      const response = await fetch("/api/templates/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(data),
      });

      if (response.ok) {
        alert("تم الحفظ بنجاح!");
      } else {
        alert("حدث خطأ في الحفظ");
      }
    } catch (error) {
      console.error("Save error:", error);
      alert("حدث خطأ في الاتصال");
    }
  }

  async exportPDF() {
    alert("جاري تصدير PDF...");
    // سيتم التنفيذ لاحقاً
  }

  preview() {
    window.print();
  }
}

// التهيئة
const designer = new BubbleSheetDesigner();
