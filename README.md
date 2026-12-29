# Highlight Creator

Ứng dụng chạy trên máy Windows để cắt các pha bóng bàn, sắp xếp Highlight và xuất video có hoặc không có đường bóng. Video có thể nằm trên ổ đĩa bất kỳ. Project lưu đường dẫn tới video gốc, nên cần giữ nguyên vị trí file để mở lại.

## Chạy lần đầu

1. Cài Python 3.10 trở lên, FFmpeg và FFprobe trên `PATH`. Bộ xuất video dùng GPU NVIDIA có NVENC. Ball Track cần FFmpeg hỗ trợ bộ lọc `ass`.
2. Chạy `start.bat`. Lần đầu script tạo `venv` từ [requirements.txt](requirements.txt). Mở [ứng dụng cục bộ](http://127.0.0.1:8770) nếu trình duyệt chưa mở. Nếu cổng 8770 đang bận, script giữ nguyên tiến trình đang chạy.
3. Để dùng AI, cài `uv` và driver NVIDIA hỗ trợ CUDA. Chạy `setup-rally.bat` để cài Auto Rally và BallTrack trong `.venv-ball`. Nếu chỉ cần theo dõi bóng, chạy `setup-ball.bat`. Các detector bổ sung dùng `setup-detectors.bat`.

## Tạo video

- **Dựng thủ công.** Chọn source, đánh dấu đầu và cuối bằng **I** và **O**. Dùng **Events** để xem thử, kéo thả hoặc nhập vị trí mới. Chọn **Export highlight video** để xuất bản thường, bản có Ball Track hoặc cả hai.
- **Auto Rally.** Chọn khung hình thấy rõ hai VĐV. Đặt **Game 1 start** trước cú giao đầu tiên, vẽ vùng chơi và bốn góc bàn theo chu vi, bắt đầu bằng cạnh dài. Với **Experimental**, nên vẽ thêm hai vùng **Players** để nhận diện tư thế, giao bóng và các pha bị che khuất. Mốc bắt đầu là giới hạn cứng.
- **Kiểm tra kết quả.** Mở project Full Rallies để xem từng pha. **Review <2s** chuyển tới pha có Play ước tính dưới 2 giây. Thời gian Play loại trừ phần đệm và được giữ riêng khi chỉnh biên clip. Nếu bật **Skip possible lets**, project `Rally_All_…` vẫn giữ các pha nghi giao lại đã lọc.
- **Lưu lại.** Đặt tên rồi nhấn **Ctrl+S**. Chọn project đã lưu và bấm **Load** để mở lại.

### Các lựa chọn trong Analyze & Export

| Lựa chọn | Video được tạo |
| --- | --- |
| Full Rallies | Một bản gồm tất cả các pha được giữ lại |
| Highlight + Ball Track | Một bản có đường bóng, chỉ gồm các pha có Play lớn hơn ngưỡng |
| Both | Hai bản Highlight cùng danh sách pha, một bản thường và một bản có đường bóng |

Ngưỡng mặc định là 8 giây. Pha bằng đúng ngưỡng không được chọn. Có thể đổi ngưỡng rồi dùng **Export Highlight…** để dùng lại kết quả đã đo. Bản có đường bóng dùng BallTrack và vùng chơi, góc bàn đã chọn cho source Auto Rally. Khi đánh giá lỗi cắt, ghi kèm tên project, số event và thời gian trên source vì số thứ tự có thể thay đổi sau lọc hoặc kéo thả.

## Dữ liệu cục bộ

| Thư mục | Nội dung |
| --- | --- |
| `workspace/projects/` | Project JSON có thể mở và chỉnh sửa |
| `workspace/output/` | Video đã xuất xong. File trùng tên được thêm hậu tố |
| `workspace/ball/rallies/` | Báo cáo JSON trước lọc và cache phân tích theo source |
| `workspace/ball/rallies/temp/` | CSV và các bản đối chiếu cục bộ |
| `workspace/ball/tracks/` | Quỹ đạo dùng cho preview và xuất |
| `workspace/temp/` | File dựng tạm được dọn khi khởi động và tắt server |

Các file media, model AI và project cục bộ không đi kèm Git. Khi sao lưu bản dựng có Ball Track, giữ cả video gốc và cache liên quan.

## Phát triển

| Khi cần thay đổi | Bắt đầu từ |
| --- | --- |
| Giao diện, state, Events, preview | [index.html](frontend/index.html), [app.js](frontend/app.js), [style.css](frontend/style.css) |
| Yêu cầu xuất và tiến độ | [exports.js](frontend/exports.js), [jobs.js](frontend/jobs.js). [rally.js](frontend/rally.js) lưu ID và tự theo dõi lại khi tải trang |
| API và dữ liệu project | [main.py](backend/main.py), [schemas.py](backend/schemas.py), [storage.py](backend/storage.py) |
| Ghép video, màu, text, âm thanh | [render.py](backend/render.py). Theo dõi và hủy tiến trình ở [worker_process.py](backend/worker_process.py) |
| Chọn người chơi và tín hiệu | [rally_players.py](tracking/rally_players.py), [rally_signals.py](tracking/rally_signals.py), [rally_timing.py](tracking/rally_timing.py) |
| Tìm pha, chỉnh đầu/cuối, phân loại giao lại | [rally.py](tracking/rally.py), [rally_boundaries.py](tracking/rally_boundaries.py), [serve_review.py](tracking/serve_review.py) |
| Phân tích Auto Rally và xuất theo chế độ | [rally_worker.py](tracking/rally_worker.py), [auto_rally.py](backend/auto_rally.py) |
| Theo dõi bóng, tốc độ, overlay | [ball.js](frontend/ball.js), [ball.py](backend/ball.py), [ball_speed.py](backend/ball_speed.py), [worker.py](tracking/worker.py), [trajectory.py](tracking/trajectory.py) |

Server nạp lại khi sửa `backend/`, có thể ngắt công việc đang chạy. Sau khi sửa frontend, tải lại trang. Worker mới nạp code `tracking/` ở lần phân tích kế tiếp. Giữ môi trường AI tách khỏi server. Khi thay đổi định dạng hoặc cách trích xuất dữ liệu đã cache, kiểm tra `FEATURE_VERSION` và `ball.VERSION` trước khi dùng lại cache cũ.

### Kiểm thử từ thư mục gốc bằng PowerShell

```powershell
.\.venv-ball\Scripts\python.exe -X utf8 -m unittest discover -s tests
Get-ChildItem frontend\*.js | ForEach-Object { node --check $_.FullName }
```

Để kiểm tra một thay đổi thuật toán, chỉ định một hoặc nhiều báo cáo JSON gốc trong `workspace/ball/rallies/`. Lệnh sau dùng cache hiện có, so sánh từng pha trước lọc, không ghi vào project và trả mã khác 0 nếu có khác biệt hoặc thiếu dữ liệu. Thay tên báo cáo bằng file trên máy.

```powershell
.\.venv-ball\Scripts\python.exe -X utf8 -m tests.check_rallies workspace\ball\rallies\Rally_Experimental_1128_HoHoangAnh_R46_Review.json
```

Kiểm thử trình duyệt tùy chọn dùng Chromium ẩn, FFmpeg với libx264, NVENC, server cục bộ và dữ liệu mẫu trong thư mục tạm riêng. Hai lệnh đầu chỉ cần khi chưa có Playwright và Chromium.

```powershell
.\venv\Scripts\python.exe -m pip install playwright
.\venv\Scripts\python.exe -m playwright install chromium
.\venv\Scripts\python.exe -X utf8 -m tests.smoke_editor
```

Xem thêm [trạng thái và lịch sử](progress.md), [kế hoạch Auto Rally](AUTO_RALLY_PLAN.md), [Ball Trail](BALL_TRAIL_PLAN.md) và [việc còn mở](TODO.md).
