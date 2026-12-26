# Ball Trail cho Highlight Creator

**Trạng thái ngày 26/12/2026 · Ball Trail beta.** Đã tích hợp phân tích, xem trước, lưu project và xuất vệt bóng 2D cho toàn bộ nguồn hoặc từng highlight. Video và quỹ đạo được xử lý trên máy. Không giới hạn cố định 30 giây. Phần đầu tài liệu mô tả tính năng hiện tại và kết quả thử nghiệm. Các mục 1–3 ở cuối lưu kế hoạch ban đầu.

## Kế hoạch Ball Speed · 26/12/2026

**Đã triển khai bước 1–4 ở mức thử nghiệm.** Bước 5 còn mở.

1. Dùng lại tọa độ và thời gian gốc trong cache. Người dùng chọn bốn góc mặt bàn theo chu vi, bắt đầu bằng cạnh dài. Lưu riêng từng góc quay, không tự dùng khung bao của Qwen làm kích thước bàn.
2. Ước tính tốc độ chuyển động trên ảnh theo tỷ lệ ở tâm bàn. Lọc nhiễu trên một cửa sổ ngắn, ngắt phép đo khi mất dấu, ẩn điểm, đổi cảnh hoặc đổi quỹ đạo. Không cần phân loại rally hay cú đánh.
3. Vẽ bảng hai cột cố định phía trên bên phải. **Current Speed** cập nhật theo thời gian video, hiện dấu gạch khi thiếu dữ liệu. **Fastest Speed** là một kỷ lục duy nhất tính đến khung hình đang xem. Giữ kỷ lục qua các pha, các cảnh và các highlight trong cùng bản dựng. Khi tua, tra lại theo mốc thời gian. Replay dùng thời gian gốc.
4. Dùng chung kết quả cho preview, xuất FFmpeg, lưu và mở lại project. Thử trên dữ liệu tổng hợp và các video đã track. Không thay đổi mặc định của project cũ.
5. Sau bản thử nghiệm, đối chiếu với phép đo độc lập, thử nhận diện góc bàn tự động và tái dựng 3D. Một camera không xác định được chính xác vận tốc theo chiều sâu. Không dùng số ước tính như số đo radar.

## Dùng ngay

### Hiển thị tốc độ

1. Mở **● Ball trail · Full source** hoặc **● Trail** của highlight đã track. Bật **Show ball speed**. Có thể tắt **Show trail** nếu chỉ cần bảng tốc độ. **Replay only** chỉ áp dụng cho vệt.
2. Chọn khung nhìn rõ bàn bằng thanh trượt. Bấm hai đầu của cùng một **cạnh dài** rồi bấm tiếp hai góc còn lại theo chu vi. Bấm **Use table**. Bấm **Set table corners** để sửa. Với video ghép, chọn cảnh hoặc bấm **Use & next scene**. Dấu ✓ cho biết cảnh đã hiệu chỉnh. **Remove calibration** gỡ hiệu chỉnh của cảnh đang chọn.
3. Bấm **Preview**. Bảng ở góc phải phía trên hiển thị **Current Speed** màu trắng và **Fastest Speed** màu Lime. Tốc độ tính theo giây của nguồn. Bản phát lại do ứng dụng tạo giữ nguyên tốc độ bóng và kỷ lục. Nếu bản gốc đã làm chậm sẵn, số đo có thể thấp hơn thực tế.
4. Khi xuất một phần nguồn, kỷ lục tính từ đầu nguồn đến thời điểm đang xem. Khi ghép highlight, kỷ lục tính theo thứ tự bản dựng trên các đoạn đã bật tốc độ. Xuất riêng một highlight chỉ tính trong highlight đó. Kéo trên dải vàng để loại phần track nhầm khỏi cả hai cột. **Save** lưu các góc theo track, không ghi đè cache AI.

**Cách tính và giới hạn.** Dùng tỷ lệ ảnh gần tâm bàn 2,74 × 1,525 m. Khớp chuyển động thẳng trên tối đa 105 ms gần nhất, cần ít nhất bốn điểm trực tiếp trong khoảng từ 45 ms trở lên. Bỏ điểm nội suy, độ tin cậy dưới 0,1, đoạn nhảy bất thường và ước tính trên 160 km/h. Đây là ngưỡng lọc thử nghiệm. Dấu ≈ chỉ tốc độ biểu kiến quy đổi sang km/h. Góc quay ngang cố định phù hợp nhất. Chuyển động theo chiều sâu, camera di chuyển, sai góc bàn hoặc bắt nhầm bóng bàn khác có thể làm sai cả kỷ lục.

Đã thử trên các track HoangGia, QHung và QuocHung. File mẫu cục bộ trong `workspace/ball/showcase/` gồm `14-Ball-Speed_20261226_122918.mp4` và `15-Speed-Replay_20261226_123155.mp4`. Chưa đối chiếu với radar.

### Kiểu vệt bóng

**Mặc định cho vệt mới** là xanh chanh nhạt `#D6FF4D`, rộng 7 px ở 1080p, độ đậm 90% và đuôi 180 ms. Cả bản xem trước và video xuất đều bỏ viền tối, kể cả khi mở project cũ. Các vệt đã lưu giữ màu và độ đậm cũ. Bấm **Lime** để áp dụng mặc định mới cho vệt đang chỉnh mà không cần chạy lại AI.

Đã kiểm tra vệt mới trên nền thảm đỏ và bàn xanh. Bản xuất 1080p trên máy phát triển nằm ở `workspace/ball/showcase/13-Soft-Lime.mp4`.

### Theo dõi toàn bộ video nguồn

1. Chọn video trong **Source video**. Bấm **Track ball · Full source** ngay dưới nút chọn file. Không cần đánh dấu I/O hay thêm highlight.
2. Chọn detector và chế độ chọn bàn trong bảng dưới player. Bấm **Track full source**. Ứng dụng phân tích từ đầu đến hết video, kể cả khi bạn đã đặt **From / To**.
3. Bấm **Preview** hoặc phát video nguồn. Chỉnh vệt, tắt **Show trail** hoặc kéo trên dải vàng để ẩn đoạn sai. Lưu project để giữ các tùy chọn theo từng nguồn.
4. Dùng **Export full source** để xuất cả video hoặc đặt **From / To** và bấm **Export selected part**. Cả hai dùng chung kết quả phân tích. Điểm đầu đoạn cắt không mang theo đuôi vệt từ trước mốc From. Video nguồn không có replay tự tạo nên tùy chọn **Replay only** chỉ hiện khi chỉnh highlight.

Vệt nguồn và vệt highlight độc lập. **Preview output**, **Export** trên từng event và **Render** chỉ dùng vệt của chính các event. Trên máy phát triển có bản mẫu trong `workspace/ball/showcase/08-Full-Source-Trail.mp4` và `09-Trimmed-Source-Trail.mp4`.

### Theo dõi từng highlight

1. Mở ứng dụng bằng `start.bat`. Dùng **Save** để lưu phiên dựng và **Load** để mở lại project đang làm. Chọn model trong bảng **Track ball** và chỉnh kiểu vệt ngay tại đó. Video mẫu và ảnh giao diện nằm trong `workspace/ball/showcase/`, chỉ có trên máy này.
2. Với video khác, dùng I/O đánh dấu pha bóng. Bấm **Track ball** ở hàng event. Chọn detector rồi chọn vùng phân tích và bấm **Track ball** trong bảng dưới player. **BallTrack** là mặc định, có thể chọn **BlurBall** hoặc **TrackNetV3** để đối chiếu. Sau khi đổi detector, bấm **Re-analyze**. Nếu chỉ đổi lựa chọn mà chưa chạy, vệt đang xem vẫn thuộc detector trước.
   - **Main table** dùng Qwen3-VL 8B qua Ollama để tìm bàn chính trên một ảnh gần đầu event. Detector tìm bóng ở mỗi khung hình. Thuật toán ưu tiên chuyển động gần bàn đã chọn, vẫn cho phép bóng đi ra ngoài mặt bàn. Nếu Qwen không hoạt động, ứng dụng báo và phân tích toàn ảnh.
   - **Full frame** chạy detector trực tiếp, thích hợp khi chỉ có một bàn.
   - **Draw playing area** loại bỏ các điểm ngoài vùng khoanh. Chừa khoảng trống cho bóng bay cao và qua hai đầu bàn. Vùng này độc lập với Crop. Chọn **Re-analyze** sau khi đổi chế độ hoặc vùng chơi.
3. Bấm **● Trail** để xem lại và chỉnh màu, độ dài đuôi, bề rộng, độ đậm. Dải vàng chỉ các khoảng có quỹ đạo. Bấm để tua, kéo để ẩn đoạn sai, **Restore hidden sections** để khôi phục. **Replay only** cần bật SLO khi xem trước replay. Khi xuất riêng, chọn **Export + Replay** để có replay.
4. Lưu project. Crop, màu và tốc độ phát lại dùng chung quỹ đạo. Thay mốc đầu/cuối của event cần phân tích lại. Giữ nguyên video nguồn và thư mục `workspace/ball/tracks/` nếu muốn dùng lại cache. Nếu cache mất, chọn **Re-analyze** hoặc tắt cả **Show trail** và **Show ball speed**.

## Cài đặt và bảo trì

Để cài thêm hai detector thử nghiệm sau khi đã có môi trường BallTrack, chạy [setup-detectors.bat](setup-detectors.bat). Cả ba đã được cài trên máy phát triển. Giữ các checkpoint và file kiến trúc trong `workspace/ball/models`. Khi mở project cũ, khóa cache BallTrack vẫn hoạt động. Mỗi detector có cache riêng. Các tệp JSON mẫu nằm trong `workspace/ball/demos/`, tách khỏi danh sách project của người dùng trong `workspace/projects/`.

- Máy hiện tại đã cài xong. Trên máy Windows mới cần môi trường Highlight Creator, FFmpeg có bộ lọc `ass` và NVENC, GPU NVIDIA tương thích CUDA, driver phù hợp và `uv`. Chạy [setup-ball.bat](setup-ball.bat) để tạo `.venv-ball` Python 3.12, cài PyTorch 2.11.0 cu128, PyAV, OpenCV và tải [checkpoint BallTrack](https://huggingface.co/linfeng302/RacketVision-Models/tree/main/checkpoints). Script kiểm tra SHA-256 sau khi tải. Kiểm tra quyền sử dụng model trước khi phân phối lại.
- Tùy chọn cho Main table, cài Ollama và chạy `ollama pull qwen3-vl:8b`. Worker dùng Ollama trên loopback hoặc khởi động một tiến trình riêng trên cổng 11483 rồi đóng nó. Không tải video lên dịch vụ bên ngoài. Sau bước chuẩn bị model, phân tích chạy offline.
- [Worker](tracking/worker.py) dùng PTS nguồn và chuỗi 4 ảnh liên tiếp kèm nền trung vị, suy luận FP16 theo lô 8. [Bộ lọc](tracking/trajectory.py) chọn chuỗi ứng viên theo điểm tin cậy, vận tốc và thay đổi hướng. Chỉ nội suy khoảng mất 1–2 khung khi hai phía phù hợp. Cảnh thay đổi mạnh sẽ ngắt quỹ đạo. Thuật toán có thể bỏ sót chuyển cảnh nhẹ, cảnh cùng góc quay hoặc nhầm đèn flash với đổi cảnh.
- [Backend](backend/ball.py) lưu JSON theo nguồn, mốc thời gian, phiên bản và chế độ. Mỗi điểm có dạng `[giây nguồn, x chuẩn hóa, y chuẩn hóa, độ tin cậy, mã đoạn]`. Điểm nội suy có độ tin cậy bằng 0. [Preview](frontend/ball.js) dùng Canvas. [Render](backend/render.py) dùng hình vector ASS qua FFmpeg. Tắt hiệu ứng sẽ bỏ qua bước này. Chạy `python -m unittest discover -s tests -v` để kiểm thử logic mà không cần GPU.

## Kết quả thử nghiệm trên RTX 5060 Ti 16 GB

| Đầu vào | Chế độ | Thời gian từ gửi đến nhận kết quả | Khung có điểm đo / khung nguồn |
|---|---|---|---|
| DJI HEVC 2688×1512, 59,94 fps, 30 giây | Full frame | 35,1 giây | 1.560 / 1.798 |
| Cùng nguồn, 45 giây | Full frame | 50,8 giây | 2.189 / 2.697 |
| 3 event dài 5,3 / 11,3 / 12,2 giây | Main table | 19,1 / 24,6 / 26,1 giây | 217 / 318, 497 / 678, 430 / 610 |

Thời gian bao gồm khởi động worker và nạp model, chưa gồm xuất MP4. Đỉnh bộ nhớ tensor PyTorch cho đoạn 30 giây khoảng 993 MiB, chưa tính Ollama và phần bộ nhớ khác của GPU. Các số đếm cho biết **độ phủ**, gồm cả thời gian trước và sau pha bóng. Chưa có bộ nhãn đủ lớn để kết luận precision và recall. Kiểm tra đồng bộ trên 458 khung chuyển động nhanh cho thấy vệt xuất 1080p đi qua vùng bán kính 8 px quanh điểm dự đoán ở cả 458 khung. Kiểm tra này chỉ đo độ khớp giữa render và tọa độ model.

## So sánh ba detector trên cùng đoạn video

File `workspace/ball/showcase/06-Ball-Detector-Comparison.mp4` hiển thị bốn ô đồng thời và thêm vòng tròn đánh dấu tâm dự đoán. Trong video so sánh này, vệt vàng là BallTrack, xanh nhạt là TrackNetV3, hồng là BlurBall. File `07-Three-Models-Export.mp4` phát nối tiếp ba lần cùng một pha bóng.

Ba detector nhận cùng mốc thời gian, cùng tọa độ bàn từ Qwen3-VL và cùng bộ lọc quỹ đạo. Mỗi ô trong ba cột đầu ghi số khung có điểm đo và thời gian worker (tính cả Qwen). Một số lượt dùng lại số đo đã lưu trong cache. Bộ nhớ chỉ tính tensor PyTorch trên GPU.

| Detector | 5,3 giây · 318 khung | 11,3 giây · 678 khung | 12,2 giây · 610 khung | Đỉnh GPU |
|---|---|---|---|---|
| BallTrack | 217 · 16,2 s | 497 · 22,6 s | 430 · 24,0 s | 993 MiB |
| TrackNetV3 | 250 · 27,9 s | 503 · 46,2 s | 449 · 40,2 s | 2.327 MiB |
| BlurBall | 154 · 21,3 s | 528 · 22,5 s | 531 · 21,8 s | 525 MiB |

**Giữ BallTrack mặc định.** Trên 21 khung rõ bóng đánh dấu bằng tay (ba chuỗi liên tiếp, mỗi chuỗi 7 khung), BallTrack có 21/21 điểm đo cách nhãn tối đa 10 px ở kích thước quy đổi 1920×1080, sai số trung vị 1,1 px. TrackNetV3 đạt 21/21, trung vị 7,1 px. BlurBall đạt 19/21, trung vị 1,3 px trên 19 điểm đo, thiếu 2 khung. Các nhãn được ước lượng trên bản xem thu nhỏ. Mẫu nhỏ, có tương quan thời gian và thiên về các khung dễ nhìn, chưa đại diện cho các trận khác. Số khung có điểm đo cao có thể bao gồm bóng ở bàn khác. Trên hai clip dài hơn, BlurBall tăng độ phủ và đáng thử nếu BallTrack mất dấu.

### Nguồn và cấu hình

- [TrackNetV3](https://github.com/qaz812345/TrackNetV3) dùng [checkpoint từ tác giả](https://drive.google.com/file/d/1CfzE87a0f6LhBp0kniSl1-89zaLCZ8cA/view). [So sánh độc lập](tracking/compare_v3.py) chạy TrackNet trên 8 khung RGB cùng nền trung vị lấy mẫu, gộp bản đồ nhiệt có trọng số, lấy hộp lớn nhất vượt 0,5, sau đó chạy InpaintNet 16 khung. Trên ba file đầy đủ có 1.611 khung, số điểm khác 0 tăng từ 1.330 lên 1.455 sau InpaintNet. Có trường hợp nhảy sang bàn khác. Trong ứng dụng, TrackNetV3 dùng các đỉnh nhiệt và bộ lọc chuyển động chung thay cho InpaintNet. Các số liệu trong bảng là của phiên bản ứng dụng. BallTrack dùng checkpoint RacketVision riêng và cửa sổ 4 khung.
- [BlurBall](https://github.com/cogsys-tuebingen/blurball) dùng kiến trúc của tác giả tại commit `2f0f5496`. Máy chủ Nextcloud chính thức không kết nối được. [Bản wellcomez](https://github.com/wellcomez/blurball/blob/ea3968bdb4fd13a16ec70701bd64df43da81d685/blurball_best) và [bản alissonSCA](https://github.com/alissonSCA/blurball/blob/fa522169191e5fa7407248222ae22984e1e8a1dd/blurball_models/blurball_best) trùng SHA-256 `3545206c7155194ea654899d33579c88c9fd8e82c632cbdbae3b0c0ec3f2985f`. Cả 464 tensor khớp và nạp được với strict=True. Chưa đối chiếu được với tệp chính chủ. Quyền phân phối lại trọng số chưa được xác nhận. [Trình cài](tracking/install_detectors.py) kiểm tra hash trước khi dùng.
- [So sánh BlurBall](tracking/compare_blur.py) thử bước 1 ở ngưỡng 0,7 (trung bình bản đồ xác suất chồng nhau) và bước 3 ở ngưỡng 0,5. Bước 3 cho 154/528/531 điểm đo sau lọc so với 134/489/517 ở bước 1. Ứng dụng dùng bước 3, mỗi lượt suy luận ba khung liên tiếp và trả đủ ba bản đồ. Trên đoạn cuối thiếu khung, chỉ giữ kết quả của khung thật. Ứng dụng dùng tâm điểm sáng có trọng số, chưa khai thác ước lượng góc và độ dài nhòe của nhóm tác giả.
- Để thử độc lập trong môi trường AI, chạy `.venv-ball\Scripts\python.exe tracking\compare_v3.py clip.mp4` hoặc `.venv-ball\Scripts\python.exe tracking\compare_blur.py --step 3 clip.mp4`. JSON chẩn đoán nằm ở `workspace/ball/benchmark/`. Các script so sánh đọc toàn bộ file, chỉ nên dùng với clip ngắn. Worker của ứng dụng xử lý cuốn chiếu theo khoảng thời gian đã chọn.
- Thử nghiệm [TTNet](tracking/compare_tt.py) dùng hai checkpoint của Hruno cho 120 và 30 fps. Ở tầng global, mỗi bản có 0/768 cửa sổ vượt ngưỡng kiểm tra 0,05 trên bốn clip 50/59,94 fps. Chưa đánh giá tầng local hoặc sự kiện nảy bóng. Molmo3 chưa được đo.

**Còn lại** gồm gắn nhãn thêm nhiều pha độc lập để đo theo các chỉ tiêu ở mục A, kiểm tra khung hình trùng, đối chiếu bản BlurBall chính chủ khi máy chủ hoạt động và đánh giá lại các đoạn nhầm bàn. Các mục 1–3 bên dưới lưu kế hoạch nghiên cứu ban đầu và tiêu chí đánh giá, bao gồm cả các phương án chưa triển khai.

## Giả thuyết ON/OFF · Chưa triển khai

Vệt bóng có thể giúp VLM nhận ra lúc một pha bóng bắt đầu hoặc kết thúc. Hiện Qwen3-VL chỉ nhận một ảnh nguồn để tìm bàn chính. Ứng dụng chưa phân loại ON/OFF, xác định bóng nảy trong hay ngoài bàn hoặc tự tạo highlight. Chưa có phép đo so sánh VLM trên cùng một pha bóng có và không có vệt.

## 1. Trải nghiệm đề xuất

1. Chọn một event bằng I/O như hiện tại. Bấm **Track ball** ở hàng event để phân tích trọn đoạn đã chọn, kể cả khi dài hơn 30 giây.
2. Ứng dụng phân tích một lần, hiển thị tiến độ và cho hủy. Khi có nhiều bàn, người dùng có thể khoanh vùng bàn cần theo dõi, chừa khoảng trống cho bóng bay ngoài mép bàn. Vùng này độc lập với Crop dùng để xuất.
3. Xem lại ở 1× hoặc slow motion. Thử mặc định vệt vàng nhạt, mảnh ở đuôi, đậm dần về phía bóng, dài 150 ms theo thời gian nguồn. Ở 60 fps có khoảng 9 vị trí gần nhất. Chừa tâm bóng thoáng. Cho bật/tắt và chọn chỉ hiện ở replay nếu có replay.
4. Đoạn mất dấu được đánh dấu trên timeline để duyệt nhanh. Khi thiếu bằng chứng, ngắt vệt. Bản đầu ưu tiên cho phép ẩn đoạn sai. Chỉnh bằng cách bấm lại tâm bóng là bước sau nếu cần.
5. Xuất **Export**, **Export + Replay** và highlight ghép nhiều event. Tính năng mặc định tắt. Mở rộng sang **Export source From / To** sau khi ổn định. Đo tốc độ thật, dựng 3D và tự chấm điểm nằm ngoài phạm vi bản đầu.

## 2. Chọn model trên máy hiện tại

Máy Windows có i9-14900KF, RAM 32 GB, RTX 5060 Ti 16 GB, driver 610.88. Hai video gốc HEVC 2688×1512 ở 59,94 fps. Có 12 MP4 dưới 30 giây trong thư mục output, dài 4,4–12,6 giây ở 50 hoặc 59,94 fps theo ffprobe. Cần xem nội dung trước khi chọn mẫu vì clip xuất có thể chứa replay hoặc khung hình lặp.

| Vai trò | Lựa chọn | Lý do và phép thử |
|---|---|---|
| Xác định tâm bóng trên từng khung hình | [BlurBall](https://github.com/cogsys-tuebingen/blurball) | Chuyên bóng bàn, dùng nhiều khung liên tiếp, ước lượng cả tâm và vệt nhòe. Bắt đầu với step=1, threshold=0,7. So với step=3 để đo tốc độ và sai số. |
| VLM local hỗ trợ | [Qwen3-VL 8B](https://huggingface.co/Qwen/Qwen3-VL-8B-Instruct) qua Ollama, đã có trên máy | Đề xuất vùng chơi trên vài khung hình lấy mẫu. Nếu có nhiều bàn, yêu cầu chọn bàn. So với chạy toàn khung và khoanh tay. Giữ chế độ tự động nếu giảm nhầm bàn và không cắt mất bóng. |
| VLM trực tiếp để đối chứng | [Molmo3-4B](https://huggingface.co/allenai/Molmo3-4B) | Có tác vụ tracking, mặc định lấy mẫu 2 fps. Thử trên cửa sổ ngắn 0,5–1 giây, đo số khung thực sự được xử lý, VRAM và sai số. Kiểm tra khả năng tăng mật độ lấy mẫu. Không tính điểm nội suy là quan sát thực. |
| Đối chứng chuyên dụng và dự phòng | [RacketVision BallTrack](https://github.com/OrcustD/RacketVision#3-pre-trained-checkpoints) | TrackNetV3 có checkpoint riêng cho module BallTrack, hỗ trợ dữ liệu bóng bàn. Nguồn tải độc lập qua Hugging Face. |
| Đối chứng về độ chính xác và điểm nảy | [TTNet của maudzung](https://github.com/maudzung/TTNet-Real-time-Analysis-System-for-Table-Tennis-Pytorch) | Thử định vị hai bước và đánh giá riêng tín hiệu bóng nảy, chạm lưới. Chỉ dùng tín hiệu đó để giữ góc đổi hướng nếu kiểm chứng được trên video DJI. |

[Bảng 3 trong bài CVPR Workshops 2026](https://openaccess.thecvf.com/content/CVPR2026W/CVsports/papers/Gossard_BlurBall_Joint_Ball_and_Motion_Blur_Estimation_for_Table_Tennis_CVPRW_2026_paper.pdf#page=7) ghi F1 97,17% cho BlurBall ở bước 1 với ngưỡng 0,7 và 96,00% cho WASB ở bước 1. Tác giả dùng đầu vào 512×288 và ngưỡng khoảng cách 4 pixel. Số liệu này đo phát hiện trên bộ thử của nhóm tác giả. Một đường vẽ đẹp còn phụ thuộc độ rung, tính liên tục và việc bám đúng bóng suốt pha. [Dữ liệu huấn luyện dùng camera cố định](https://arxiv.org/html/2509.18387v1), nên cần tách riêng clip rung, lia máy và góc siêu rộng khi đánh giá.

**Điều kiện chạy thử.** Repo công bố [trọng số BlurBall](https://github.com/cogsys-tuebingen/blurball#weights) nhưng kết nối đến máy chủ trường đã hết thời gian chờ khi kiểm tra. Thử lại, xác minh nguồn, phiên bản và điều kiện sử dụng trước khi tích hợp. Nếu vẫn không tải được, chạy BallTrack trước. Giữ trọng số ngoài Git.

**Môi trường.** Tách worker Python 3.11 hoặc 3.12 khỏi venv Python 3.13 đang chạy app. [Repo gốc ghim torch 2.2.2](https://github.com/cogsys-tuebingen/blurball/blob/main/requirements.txt). Chọn bản [PyTorch hỗ trợ Blackwell](https://pytorch.org/blog/pytorch-2-7/) cho Windows, xác nhận [sm_120](https://developer.nvidia.com/cuda/gpus) và chạy thử một batch thật trên GPU. Chỉ cài phần phục vụ suy luận. Đo FP32 trước, thử FP16 nếu tọa độ vẫn ổn. Chạy VLM và detector tuần tự, giải phóng VRAM giữa các bước. Ollama tắt vẫn có thể chọn vùng thủ công.

### Thử nghiệm TTNet trên nguồn DJI

- **Trọng số.** [Demo](https://github.com/maudzung/TTNet-Real-time-Analysis-System-for-Table-Tennis-Pytorch/blob/master/src/demo.sh) cần checkpoint giai đoạn 3. [Hruno](https://huggingface.co/Hruno/TTNet-TableTennis) mô tả hai bản huấn luyện cho 120 và 30 fps, đồng thời ghi nhận trường hợp mất dấu toàn bộ trên video nhà thi đấu khác. Kiểm tra khả năng tải và tương thích trước. Thử nhanh trên một pha rõ bóng và một pha khó ở 50 hoặc 59,94 fps. Loại tọa độ ngoài ảnh, phát hiện tọa độ đứng yên bất thường khi bóng đang di chuyển.
- **Chi tiết ảnh.** [Bộ đọc video](https://github.com/maudzung/TTNet-Real-time-Analysis-System-for-Table-Tennis-Pytorch/blob/master/src/data_process/ttnet_video_loader.py#L41-L64) thu nhỏ từng khung xuống 320×128. [Nhánh tinh chỉnh](https://github.com/maudzung/TTNet-Real-time-Analysis-System-for-Table-Tennis-Pytorch/blob/master/src/models/TTNet.py#L249-L304) phóng ảnh này lên 1920×1080 rồi cắt. Giữ đúng cách tiền xử lý của checkpoint khi đo TTNet. Nếu tâm bóng còn rung, thử riêng việc tinh chỉnh điểm BlurBall trên vùng ảnh gốc DJI, đo mức cải thiện và thời gian tăng thêm.
- **Đồng bộ thời gian.** Theo [bài báo TTNet](https://openaccess.thecvf.com/content_CVPRW_2020/papers/w53/Voeikov_TTNet_Real-Time_Temporal_and_Spatial_Video_Analysis_of_Table_Tennis_CVPRW_2020_paper.pdf), trong 9 khung liên tiếp, tâm bóng ứng với khung 9 và sự kiện ứng với khung 5. Gắn từng kết quả với PTS tương ứng và xác minh trên pha nảy đã đánh dấu. Ở 59,94 fps, 4 khung cách nhau khoảng 67 ms. So sánh vệt khi bật/tắt tín hiệu sự kiện, nhất là quanh điểm nảy.

## 3. Các mốc triển khai

### A. Chứng minh chất lượng trước khi sửa giao diện

- Chọn 6 pha khác nhau, gồm sáng rõ, thiếu sáng, đập nhanh, bóng sát áo hoặc vạch trắng, che khuất, nhiều bàn. Thử thêm các đoạn nguồn liên tục dài 30 và 45 giây để đo tải và kiểm tra vệt qua mốc 30 giây đến hết đoạn. Nếu thiếu tình huống, ghi rõ phần chưa được thử. Tách 3 pha chỉnh tham số và 3 pha kiểm tra theo trận hoặc nguồn để tránh trùng cảnh.
- Đánh dấu tâm vệt nhòe trên các đoạn liên tục dài 1–2 giây mỗi pha, gồm cả lúc đổi hướng. Đánh dấu riêng khung bị che, ra ngoài hình hoặc không xác định được. Không dùng dự đoán model làm đáp án.
- So sánh toàn khung, vùng do Qwen đề xuất và vùng thủ công trên cùng đoạn. Dùng chung quy tắc quy đổi về pixel nguồn. So BlurBall với BallTrack, thêm TTNet nếu vượt qua thử nghiệm nhanh và thử Molmo3 trên cùng đoạn khó nếu chạy vừa VRAM.
- Bàn giao video đối chiếu chậm có điểm thô và vệt sau lọc, JSON tọa độ, bảng theo clip gồm độ chính xác, tỷ lệ tìm thấy bóng, quãng mất dấu dài nhất, số lần nhảy sang bóng khác, thời gian và đỉnh VRAM. Tách thời gian nạp model, phân tích, dựng video.

**Tiêu chí đề xuất để chuyển sang giao diện** trên tập kiểm tra riêng, quy đổi sai số về chiều cao 1080 px.

| Chỉ số | Mục tiêu thử nghiệm |
|---|---|
| Điểm phát hiện đúng trong bán kính 10 px | Precision ≥ 97%, recall ≥ 90% trên các khung có bóng nhìn thấy được. Điểm vẽ khi bóng đã ra khỏi hình tính là sai. Báo cả trước và sau lọc. |
| Độ lệch tâm | Trung vị ≤ 5 px, báo thêm phân vị 95 và kết quả riêng ở cú đập, điểm nảy |
| Tính liên tục | Không nối vệt xuyên lần cắt cảnh, không nhảy sang bàn khác. Duyệt toàn bộ đoạn ở tốc độ chậm. |
| Thời gian | Mục tiêu phân tích ≤ 60 giây cho 30 giây nguồn sau khi nạp model. Đo trên máy thực, chưa phải cam kết. |

Nếu chưa đạt, phân loại lỗi trước. Bóng quá nhỏ thì thu hẹp vùng phân tích hoặc tinh chỉnh tâm ở độ phân giải gốc. Nếu đổi nhầm bóng thì giới hạn vùng và chọn lại quỹ đạo. Chỉ cân nhắc fine-tune khi lỗi lặp lại trên nhiều trận sau các bước trên.

### B. Tạo dữ liệu quỹ đạo dùng lại được

- Đọc đúng đoạn nguồn theo timestamp trình chiếu (PTS), lấy thêm khung lân cận cho model ở hai đầu khi có thể. Giữ đủ 50/59,94 fps, xử lý cuốn chiếu. Khi chuyển lô, giữ các khung lân cận và trạng thái quỹ đạo để vệt liền mạch, chỉ ghi kết quả mỗi khung một lần. Với khung lặp do mã hóa, giữ ánh xạ thời gian khi loại bản lặp. Tôn trọng biến đổi tỷ lệ và khoảng đệm của ảnh đầu vào.
- Lưu thời gian nguồn, tâm x/y chuẩn hóa theo toàn ảnh gốc, độ tin cậy, trạng thái quan sát/nội suy/mất dấu và mã đoạn liên tục. Không đổi tọa độ lưu khi chỉnh crop, màu hoặc tốc độ replay.
- Chọn chuỗi điểm hợp lý dựa vào độ tin cậy và chuyển động lân cận theo cả hai chiều thời gian. Giữ góc đổi hướng khi chạm vợt hoặc bàn. Chỉ nội suy tối đa 1–2 khung nếu hai phía chắc chắn và cùng hướng. Ngắt khi mất lâu, cắt cảnh hoặc nghi đổi bóng.
- Dùng tệp JSON riêng trong workspace, loại khỏi Git và tách khỏi thư mục temp tự dọn. Khóa cache gồm định danh và phiên bản nguồn, mốc thời gian, vùng phân tích, model, tham số và phiên bản xử lý. Lưu tham chiếu cùng tùy chọn vệt trong project. Nếu cache mất, báo cần phân tích lại.

### C. Tích hợp vào Highlight Creator

- Trong [backend/main.py](backend/main.py), thêm job phân tích nền có tiến độ SSE và hủy. Kiểm tra mốc đầu và cuối theo thời lượng nguồn, tính tiến độ trên toàn bộ đoạn đã chọn. Tái sử dụng cơ chế chọn nguồn và quản lý job. Giới hạn một tác vụ AI trên GPU mỗi lần.
- Trong [frontend/app.js](frontend/app.js), vẽ Canvas trong player theo requestVideoFrameCallback và mediaTime. Dùng cùng phép biến đổi crop, scale, letterbox và fullscreen với video. Đặt lại đuôi vệt ở đầu event và đầu replay, kể cả sau khi tua.
- Trong [backend/render.py](backend/render.py), dùng cùng dữ liệu tọa độ để tạo lớp phủ trong suốt theo từng khung, đưa vào FFmpeg sau khi xử lý crop, tỷ lệ và màu, trước badge và chữ. Dùng PTS nguồn tương ứng với khung sau khi đổi tốc độ. Với replay 0,5×, một giây phát ứng với 0,5 giây nguồn. Tái sử dụng kết quả phân tích cho cả hai lượt.
- Kiểm tra xuất 720p, 1080p, 1440p, crop tự do, nhiều nguồn, replay, intro, chữ, nhạc, seek, hủy, lưu/mở lại và project cũ. So preview với file ở cùng mốc, sai lệch thời gian tối đa một khung. Khi tắt hiệu ứng, giữ nguyên đường render cũ và không yêu cầu cài AI.

**Quyết định sau thử nghiệm** dựa trên ba video so sánh và số đo ở mốc A. Nếu chất lượng tương đương, chọn phương án ít thao tác và chạy nhanh hơn. Chưa cần huấn luyện model hoặc thay đổi quy trình dựng hiện tại.
