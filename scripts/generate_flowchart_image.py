"""Generate a high-resolution, professional flowchart image for Slide 2 (Task 4 NLP Flowchart).
Styled like Visual Paradigm / enterprise architectural diagrams with clear shapes and Vietnamese labels.
"""

from pathlib import Path
import matplotlib.pyplot as plt
import matplotlib.patches as patches

# Set plot style and font
plt.rcParams['font.family'] = 'Segoe UI'
plt.rcParams['font.size'] = 10.5

fig, ax = plt.subplots(figsize=(13, 16), dpi=300)
ax.set_xlim(0, 100)
ax.set_ylim(0, 115)
ax.axis('off')

# Color palette
C_START = "#2563EB"     # Royal Blue
C_INPUT = "#E0E7FF"     # Light Indigo
C_PROCESS = "#F0FDF4"   # Soft Mint / White
C_BORDER_P = "#16A34A"  # Forest Green
C_DECISION = "#FEF3C7"  # Soft Amber
C_BORDER_D = "#D97706"  # Amber
C_WARN = "#FEE2E2"      # Soft Red/Pink
C_BORDER_W = "#DC2626"  # Crimson
C_DB = "#EDE9FE"        # Soft Purple
C_BORDER_DB = "#7C3AED" # Purple
C_ARROW = "#334155"     # Slate grey

def draw_pill(ax, x, y, w, h, text, bg_color, border_color, text_color="white", bold=True):
    p = patches.FancyBboxPatch(
        (x - w/2, y - h/2), w, h,
        boxstyle="round,pad=0.2,rounding_size=1.2",
        facecolor=bg_color, edgecolor=border_color, linewidth=2, zorder=3
    )
    ax.add_patch(p)
    weight = "bold" if bold else "normal"
    ax.text(x, y, text, ha="center", va="center", color=text_color, fontweight=weight, fontsize=11, zorder=4)

def draw_rect(ax, x, y, w, h, text, bg_color, border_color, title="", zorder=3):
    p = patches.FancyBboxPatch(
        (x - w/2, y - h/2), w, h,
        boxstyle="round,pad=0.2,rounding_size=0.4",
        facecolor=bg_color, edgecolor=border_color, linewidth=1.8, zorder=zorder
    )
    ax.add_patch(p)
    if title:
        ax.text(x, y + h*0.25, title, ha="center", va="center", color="#0F172A", fontweight="bold", fontsize=10.5, zorder=zorder+1)
        ax.text(x, y - h*0.18, text, ha="center", va="center", color="#334155", fontsize=9.2, zorder=zorder+1)
    else:
        ax.text(x, y, text, ha="center", va="center", color="#0F172A", fontweight="normal", fontsize=10, zorder=zorder+1)

def draw_diamond(ax, x, y, w, h, text, bg_color, border_color):
    poly = patches.Polygon(
        [[x, y + h/2], [x + w/2, y], [x, y - h/2], [x - w/2, y]],
        closed=True, facecolor=bg_color, edgecolor=border_color, linewidth=2, zorder=3
    )
    ax.add_patch(poly)
    ax.text(x, y, text, ha="center", va="center", color="#92400E", fontweight="bold", fontsize=10.5, zorder=4)

def draw_cylinder(ax, x, y, w, h, title, text, bg_color, border_color):
    draw_rect(ax, x, y, w, h, text, bg_color, border_color, title=title)
    # top decorative ellipse
    top_el = patches.Ellipse((x, y + h/2), w*0.9, h*0.25, facecolor="#DDD6FE", edgecolor=border_color, linewidth=1.5, zorder=5)
    ax.add_patch(top_el)

def draw_arrow(ax, x1, y1, x2, y2, label=""):
    ax.annotate(
        "", xy=(x2, y2), xytext=(x1, y1),
        arrowprops=dict(arrowstyle="-|>", color=C_ARROW, lw=1.8, shrinkA=0, shrinkB=0),
        zorder=2
    )
    if label:
        mx, my = (x1 + x2)/2, (y1 + y2)/2
        ax.text(mx, my, label, ha="center", va="center", backgroundcolor="white",
                color="#047857" if label in ("Có", "Hợp lệ") else "#B91C1C",
                fontweight="bold", fontsize=9.5, zorder=6,
                bbox=dict(boxstyle="square,pad=0.2", fc="white", ec="none"))

# --- DIAGRAM HEADER ---
ax.text(50, 111, "LƯU ĐỒ NLP XỬ LÝ & ĐỐI SOÁT CV (TASK 4)", ha="center", va="center",
        color="#1E293B", fontweight="bold", fontsize=15)
ax.text(50, 107.5, "Quy trình trích xuất văn bản, trích kỹ năng, tóm tắt và sinh câu hỏi phỏng vấn", ha="center", va="center",
        color="#64748B", fontsize=10.5)

# --- NODES COORDINATES ---
# 1. Start & Upload
draw_pill(ax, 50, 102, 38, 4.5, "Bắt đầu: Tải lên tệp CV (.PDF)", C_START, C_START, bold=True)
draw_arrow(ax, 50, 99.7, 50, 94.5)

# 2. Validation
draw_rect(ax, 50, 91.5, 48, 5.5,
          "Kiểm định định dạng .pdf, MIME type và kích thước file <= 8MB",
          "#F8FAFC", "#64748B", title="1. Kiểm tra tính hợp lệ & an toàn file")
draw_arrow(ax, 50, 88.5, 50, 83.5)

# 3. PyMuPDF Extraction
draw_rect(ax, 50, 80.5, 48, 5.5,
          "Bóc tách văn bản thô từ toàn bộ các trang PDF (Text Layer)",
          "#F0F9FF", "#0284C7", title="2. Trích xuất văn bản với PyMuPDF (fitz)")
draw_arrow(ax, 50, 77.5, 50, 72)

# 4. Decision: Text >= 50 chars?
draw_diamond(ax, 50, 68, 28, 8, "Văn bản bóc tách\n>= 50 ký tự?", C_DECISION, C_BORDER_D)

# Branch NO -> Needs OCR
draw_arrow(ax, 64, 68, 82, 68, label="Không")
draw_arrow(ax, 82, 68, 82, 60.5)
draw_rect(ax, 82, 57, 26, 6.5,
          "Gắn cờ trạng thái NEEDS_OCR\nYêu cầu OCR xử lý lớp ảnh scan",
          C_WARN, C_BORDER_W, title="PDF dạng ảnh scan")

# Branch YES -> NLP Preprocessing
draw_arrow(ax, 50, 64, 50, 58, label="Có")
draw_rect(ax, 50, 54.5, 48, 6.5,
          "Loại bỏ dấu tiếng Việt, chuẩn hóa ký tự khoảng trắng, tách câu/đoạn",
          "#F5F3FF", "#8B5CF6", title="3. Tiền xử lý NLP văn bản")

# Split into two parallel processing streams: Skills vs Summarization
draw_arrow(ax, 38, 51, 30, 44.5)
draw_arrow(ax, 62, 51, 70, 44.5)

# Stream A: Skill Extraction
draw_rect(ax, 30, 40.5, 36, 7.5,
          "Regex biên từ + Tra cứu Alias 50+ kỹ năng\n(Python, Docker, SQL, Machine Learning...)",
          "#ECFDF5", "#059669", title="4A. Trích xuất kỹ năng")

# Stream B: Section Summarization
draw_rect(ax, 70, 40.5, 36, 7.5,
          "Bóc tách Kinh nghiệm làm việc & Dự án\n(Lọc bullet points thành tựu kỹ thuật)",
          "#F0FDF4", "#16A34A", title="4B. Tóm tắt nội dung CV")

# Under 4A -> 5. Match with Job Description
draw_arrow(ax, 30, 36.5, 30, 30)
draw_rect(ax, 30, 26, 36, 7.5,
          "Match Score = Matched / Required * 100%\nPhân loại Kỹ năng có & Kỹ năng thiếu",
          "#EFF6FF", "#3B82F6", title="5. Đối soát yêu cầu công việc (JD)")

# Under 5 -> 6. Interview Question Generation
draw_arrow(ax, 30, 22, 30, 15.5)
draw_rect(ax, 30, 11.5, 36, 7.5,
          "Sinh câu hỏi khai thác Kỹ năng thiếu\n& Đào sâu thực chiến Kỹ năng thế mạnh",
          "#FEF3C7", "#D97706", title="6. Gợi ý câu hỏi phỏng vấn")

# Connect Stream A (node 6) and Stream B (node 4B) into Database Storage
# Line from 4B down to row y=4
ax.plot([70, 70], [36.5, 4], color=C_ARROW, lw=1.8, zorder=2)
# Line from 6 down to row y=4
ax.plot([30, 30], [7.5, 4], color=C_ARROW, lw=1.8, zorder=2)
# Horizontal merge line
ax.plot([30, 70], [4, 4], color=C_ARROW, lw=1.8, zorder=2)
# Down to DB
draw_arrow(ax, 50, 4, 50, -0.5)

# 7. Database
draw_cylinder(ax, 50, -4.5, 38, 7.5,
              "Kho dữ liệu: ai_cv_analysis",
              "Lưu điểm, kỹ năng, tóm tắt & câu hỏi",
              C_DB, C_BORDER_DB)

# 8. Human-in-the-loop HR Review
draw_arrow(ax, 50, -8.5, 50, -13.5)
draw_pill(ax, 50, -16.5, 44, 5.5,
          "HR kiểm duyệt kết quả (Duyệt / Từ chối / Yêu cầu sửa)\n-> Kết thúc luồng",
          "#059669", "#059669", bold=True)

# Adjust y limits for bottom elements
ax.set_ylim(-21, 115)

plt.tight_layout()
output_path = Path(__file__).resolve().parent.parent / "slide2_flowchart_nlp.png"
fig.savefig(output_path, bbox_inches='tight', dpi=300)
plt.close(fig)
print(f"Flowchart successfully saved to: {output_path}")
