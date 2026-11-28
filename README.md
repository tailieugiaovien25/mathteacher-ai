# MathTeacher AI

**Nền tảng AI hỗ trợ giáo viên Toán THCS — ưu tiên mã nguồn mở, chạy cục bộ và quản trị tập trung.**

## Phiên bản

**v0.1.0 — First Public Checkpoint**

Checkpoint này xác nhận nền tảng đã có:
- Teacher Document Library
- Shared Knowledge Library
- Cầu nối Teacher Document → Shared Knowledge
- Quản lý trạng thái đồng bộ theo từng đích
- Local Knowledge Sync dry-run
- NotebookLM adapter tùy chọn
- Kiểm thử tích hợp Shared Knowledge + NotebookLM
- Quản trị AI tập trung bởi ADMIN

## Kiến trúc tri thức

```text
Teacher Document Library
          |
          v
Shared Knowledge Library
       /       \
      v         v
  Local KB   NotebookLM
```

## Vertical slice MVP tạo đề Toán 6

Luồng tham chiếu hỗ trợ nhập và chỉnh sửa câu hỏi, ADMIN duyệt và khóa, duyệt ma trận, tạo và duyệt đề, xuất bản snapshot, khóa mã đề và tạo ZIP.

Chi tiết: [docs/math6-mvp-vertical-slice.md](docs/math6-mvp-vertical-slice.md).

## NotebookLM Bridge (tùy chọn)

NotebookLM Bridge hỗ trợ chuẩn bị gói tài liệu để giáo viên đưa vào NotebookLM cá nhân. Đây là adapter tùy chọn, không phải thành phần cốt lõi bắt buộc của nền tảng.

Bridge không gọi API riêng tư hoặc tự động điều khiển giao diện NotebookLM cá nhân.

Chi tiết: [docs/NOTEBOOKLM_BRIDGE.md](docs/NOTEBOOKLM_BRIDGE.md).

## Chief Engineer Agent V2

Chief Engineer Agent provides bounded, read-only repository inspection and an
ADMIN-approved source patch workflow. Its Windows Task Scheduler deployment
defaults to local Ollama with `qwen3:0.6b`.

Chi tiết cài đặt, cấu hình Ollama và vận hành: [docs/chief-engineer-agent-v1.md](docs/chief-engineer-agent-v1.md).

Để mở Agent bên trong Teacher Portal đã đăng nhập, chạy
`scripts/chief_engineer/Run-MathTeacherAI-QwenLocal.ps1`, đăng nhập bằng tài
khoản ADMIN rồi chọn **AI Agent** trong khu vực ADMIN. Lệnh này yêu cầu cấu hình
Supabase cục bộ và Ollama `qwen3:0.6b`.

## Quy tắc an toàn khi phát triển

- Không commit môi trường ảo, thư mục `__pycache__`, file đầu ra hoặc audit không phù hợp.
- Không đưa dữ liệu cá nhân hay tài liệu nhạy cảm vào repository công khai.
- Chạy kiểm thử trước khi commit.
- AI Kernel và AI Platform thuộc quyền quản trị của ADMIN. AI chức năng không tự ý thay đổi kiến trúc lõi, quyền truy cập, cấu hình quản trị hoặc dữ liệu production ngoài cơ chế được ADMIN phê duyệt.
