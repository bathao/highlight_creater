# Auto Rally · Kế hoạch cắt gọn một trận bóng bàn

## Nguyễn Minh Tú · bản 132256_d1f784 có 105 pha

- [x] Đối chiếu số thứ tự trên bản đã bỏ giao lại. #41 và #75 chuyển bóng, #101 chỉ lấy đuôi pha, #105 mất cú với bóng cuối.
- [x] Kiểm tra người nhận đi lùi và bắt bóng trước khi chờ lâu hơn để giao. Bảo vệ giao hỏng, đặc biệt khi dữ liệu tư thế thiếu.
- [x] Khôi phục chuỗi đôi công ngay trước đoạn rất ngắn bị nhận muộn và kiểm tra các vị trí bóng cạnh tranh ở cuối cú đánh nhanh.
- [x] Rà lại trên các cấu hình cũ, lưu video và project riêng, ghi rõ số mới.

**Experimental với hai vùng Players.** #41 và #75 cách lượt giao kế tiếp 6,1 và 9,3 giây. Khi phải chờ trên 6 đến 10 giây, chỉ loại đoạn được phát hiện từ đường bóng một chiều nếu bóng đến gần cổ tay người đang đi lùi, có đủ dữ liệu về vị trí và người chuyển bóng vào tư thế nhận giao. Hai chuỗi ba lượt giao quanh #41 và #75 trở về hai lượt.

**#101 → #99.** Đoạn cũ 30:42.050–30:43.900 chỉ lấy phần sau pha bóng. Khi đoạn ngắn không có bóng di chuyển gần bàn, kiểm tra thêm khoảng trống đến 0,8 giây nếu ngay trước đó có nhiều lượt qua lại theo cả hai hướng. Mốc mới 30:38.000–30:42.800 gồm cả cú giao và bốn đường bóng.

**#105 → #103.** Hai mẫu liên tiếp có điểm khác được ưu tiên gần tâm bàn. Rà các điểm còn lại của BallTrack khi cú đánh nhanh đi về phía người khuất. Cần thấy bóng tiếp tục cùng hướng rồi bật lên ở phía đó. Mốc kết thúc từ 31:30.200 thành 31:31.300.

**Đối chiếu.** `Rally_Experimental_1126_NguyenMinhTu_R105_Review` còn 103 pha (All có 104). 101 pha còn lại và 15 Highlight giữ nguyên mốc cắt. 121 kiểm thử đạt. So khớp dữ liệu đã lưu của 10 cấu hình cũ từ 7 source, 786 pha không đổi. Cần kiểm chứng thêm trên góc máy khác, đặc biệt khi bóng bàn bên cạnh lọt vào vùng theo dõi.

[Video so sánh](workspace/ball/rallies/temp/Review_NguyenMinhTu_41_75_101_105.mp4) · [Bảng đối chiếu số event](workspace/ball/rallies/temp/NguyenMinhTu_R105_Review_mapping.csv)

## Lốp bóng mất dấu · Nguyễn Minh Tú #29 trong Tu (#28 trong Pass_Review)

- [x] Xem lại từ 10:03.550. Bóng đi về VĐV gần, mất dấu ở mép trái. VĐV xa còn chờ, bóng xuất hiện lại lúc 10:10.900 và nảy ở nửa bàn xa trước cú đập.
- [x] Dùng tư thế chờ để tìm tiếp trong thời gian có giới hạn. Chỉ nối khi có quỹ đạo rơi, nảy và cú đánh về phía lưới phù hợp.
- [x] Kiểm tra các tình huống dễ nhầm, so sánh với Pass_Review và các trận cũ, lưu bản đối chiếu.

**Nguyên nhân.** Bước nối khi mất dấu người chỉ chờ bóng di chuyển gần bàn trong 0,5 giây đầu. Bước phục hồi #4 cần theo được bóng từ lúc bay lên tới lúc hạ xuống. Ở đây VĐV gần khuất và mất cả đỉnh quỹ đạo. VĐV xa vẫn chờ nhưng đứng cao dần, nên nếu yêu cầu giữ tư thế thấp suốt khoảng trống cũng sẽ bỏ sót.

**Thử nghiệm với hai vùng Players.** Sau đường bóng nhanh ra khỏi đầu bàn, khi mất dấu người đỡ và đối thủ vẫn chờ, tìm điểm nảy ở nửa bàn đối diện trong tối đa 2 giây tính từ mẫu bóng đi ra. Cần thấy bóng rơi từ trên cao, nảy lên, người chờ vung vợt và bóng đi ngược về lưới. Dừng theo hướng bóng khi bóng đổi chiều hoặc mất dấu, luôn chừa chỗ cho pha tiếp. Có thể vẫn bỏ sót nếu mất cả điểm nảy, góc nhìn quá thẳng hoặc bóng trở về muộn.

**Kết quả.** [Clip đã sửa](workspace/ball/rallies/temp/Review_NguyenMinhTu_Rally_29.mp4) từ 10:03.550 tới 10:12.800, thêm 2,9 giây so với mốc cũ 10:09.900. Play tăng từ 5,6 lên 8,5 giây. Pha #28 trong `Rally_Experimental_1126_NguyenMinhTu_R29_Review` là thay đổi duy nhất so với Pass_Review. Giữ 106 pha trong All, 105 sau khi bỏ một pha nghi giao lại và 15 Highlight. 118 kiểm thử đạt, 10 cấu hình cũ không đổi khi chạy lại từ dữ liệu lưu sẵn.

## Chuyển bóng cho bên sắp giao · Nguyễn Minh Tú #27, #31, #34

- [x] Đối chiếu số event của project `Tu` và `R4_Review` với video gốc. Cả ba đều là VĐV gần chuyển bóng cho VĐV xa trước lượt giao thực sự. Play của #31 đúng 2 giây.
- [x] Kiểm tra đường bóng một chiều cùng tư thế và vị trí VĐV, đối chiếu pha giao kế tiếp trước khi đếm lượt giao. Bảo vệ pha giao hỏng hoặc ăn điểm nhanh.
- [x] Kiểm tra các trận cũ, số Highlight, thay đổi nhãn giao lại và #4. Lưu project riêng cùng bảng đổi số event.

**Experimental với hai vùng Players.** Chỉ loại đoạn ngắn có một đường bóng qua bàn khi người chuyển bóng đang đứng thẳng rồi hạ thấp vào tư thế nhận giao. Cần thấy bóng đến gần cổ tay người nhận hoặc người chuyển bóng bước về phía bàn. Pha kế tiếp phải có đường giao từ phía đối diện và bóng trả lại. Giữ pha nếu phát hiện tung bóng cao, có lượt đánh trả trong đoạn đang xét hoặc thiếu bằng chứng. Classic giữ nguyên.

**Kết quả theo số cũ.** Loại #27, #31, #34 và bốn đoạn tương tự #43, #53, #66, #69. Còn 106/113 pha trong `Rally_All_Experimental_1126_NguyenMinhTu_Pass_Review`. Khi tính lại lượt giao, #32, #33, #35 tạo thành chuỗi ba lần giao của VĐV xa. Bộ lọc giao lại hiện có đánh dấu #32 (nay là #30 trong All). Chưa xác nhận bóng chạm lưới. Bản `Rally_Experimental_1126_NguyenMinhTu_Pass_Review` bật bỏ giao lại còn 105 pha. Giữ #4 đến 02:40.100 và 15 Highlight trên 5 giây. 10 cấu hình cũ không đổi khi chạy lại từ dữ liệu đã lưu. 115 kiểm thử Python đạt.

[Video đối chiếu 7 đoạn chuyển bóng và #32](workspace/ball/rallies/temp/Review_NguyenMinhTu_Passes.mp4) · [Bảng đổi số event](workspace/ball/rallies/temp/NguyenMinhTu_Pass_Review_mapping.csv)

## Đôi công có bóng bổng · Nguyễn Minh Tú #4

- [x] Đối chiếu bản `015621_280c15` với source. Đầu clip 02:31.050, Play kết thúc 02:35.900 và clip dừng 02:36.200. Cả hai VĐV còn hiện rõ và bóng tiếp tục qua lại.
- [x] Xác minh bóng lên cao rồi hạ về bàn và các lượt vung vợt tiếp theo. Tránh kéo dài khi bóng ra ngoài, người chơi đã dừng hoặc chuẩn bị giao lượt mới.
- [x] Chạy lại các cấu hình trước, kiểm tra cả danh sách Highlight và lưu project đối chiếu riêng.

**Experimental với hai vùng Players.** Khi bóng lốp cao, các mẫu có thể nằm phía trên vùng sát bàn và đường bay trên ảnh gần như thẳng đứng. Cả hai VĐV vẫn hiện rõ nên nhánh xử lý mất dấu người không kích hoạt. Bước rà mới yêu cầu quỹ đạo liên tục đi lên rồi hạ về bàn qua mốc kết thúc cũ. Chỉ nối khi cả hai bên lần lượt vung vợt trong lúc bóng di chuyển. Dừng khi mất bằng chứng chuyển động hoặc chạm biên dành cho pha kế tiếp.

**Kết quả so với `c782a4e`.** [Clip #4 đã sửa](workspace/ball/rallies/temp/Review_NguyenMinhTu_Rally_4.mp4) từ 02:31.050 đến 02:40.100, dài thêm 3,9 giây. Play ước tính tăng từ 4,4 lên 8,3 giây. Project `Rally_Experimental_1126_NguyenMinhTu_R4_Review` giữ 113 pha, số Highlight trên 5 giây tăng từ 14 lên 15. Đã giải mã clip có âm thanh và kiểm tra hình ảnh cuối pha. 112 pha khác và 10 cấu hình cũ giữ nguyên. 110 kiểm thử Python đạt. Cần đối chiếu thêm với các góc máy khác và những pha bóng bổng bị mất dấu ở đỉnh.

## Bảo trì và kiểm thử hồi quy · 30/12/2026

Đã tách thời gian lấy mẫu, đọc tín hiệu và chỉnh biên khỏi phần nhận diện rally. [Sơ đồ module và lệnh chạy](README.md#phát-triển) chỉ rõ nơi cần sửa. So với `e48d3e4`, toàn bộ 691 bản ghi trước lọc của 9 cấu hình trên 6 source khớp, kể cả thời gian, thống kê và nhãn giao lại. Các cấu hình có thể dùng chung một trận.

Khi sửa thuật toán, dùng `tests.check_rallies` với báo cáo gốc và cache tương ứng. Nếu có thay đổi chủ đích, ghi lại ID gốc, thời gian trên source và số thứ tự trong project sau lọc. Xem lại hình ảnh ở cả hai biên. Giữ riêng báo cáo cũ để so sánh.

## Bóng đi rộng khi mất dấu VĐV · Hồ Hoàng Anh #46

- [x] Đối chiếu #46 của bản `235913_3052ab` (ID gốc 47) với video và dữ liệu bóng. Clip dừng ở 20:29.275, bóng đã quay lại bàn sau khi VĐV gần ra khỏi vùng nhận diện.
- [x] Kiểm tra đường bóng đi ra rồi đổi hướng về bàn khi thiếu mẫu di chuyển ngang. Giữ điều kiện về chuyển động cổ tay, mất dấu VĐV, bóng dừng và biên pha kế tiếp.
- [x] Kiểm tra hai hướng, trường hợp bóng đi ra không quay lại, đối chiếu các nguồn cũ và lưu project xem thử riêng.

**Kết quả so với `fd3e77d`.** Trong 9 cấu hình đã lưu, chỉ #46 thay đổi. Clip bắt đầu ở 20:25.625, kết thúc ở 20:30.875, dài thêm 1,6 giây. Play ước tính tăng từ 2 lên 3,6 giây. Giữ 67 rally và 11 Highlight trên 5 giây. 98 kiểm thử Python đạt. Đã kiểm tra hình ảnh cuối clip và giải mã video xuất riêng có âm thanh.

Mở `Rally_Experimental_1128_HoHoangAnh_R46_Review` hoặc [xem riêng #46](workspace/ball/rallies/temp/Review_HoHoangAnh_Rally_46.mp4). Cần kiểm chứng thêm với các trận có đường bóng rộng bị che lâu và bóng ở bàn lân cận.

## Rà lại Play dưới 2 giây

- [x] Đối chiếu #7, #37, #42 của bản `191325_review` với video gốc, tách thời gian Play khỏi phần đệm của clip.
- [x] Kiểm tra lại đường bóng ngay cả khi clip đã có đủ phần chuẩn bị. Chỉ đổi mốc nếu có bằng chứng, không loại hoặc kéo dài pha chỉ để đủ 2 giây.
- [x] Đánh dấu các pha còn ngắn trong Events, cho phép xem lần lượt. So sánh lại các trận đã lưu và kiểm tra biên đúng 2 giây.

**Experimental với hai vùng Players.** Khi Play dưới 2 giây và đã có phần đệm dài, tìm đường bóng trong clip để tránh nhầm cú đỡ đầu tiên là giao bóng. Cần thêm mẫu chuyển động trong 0,3 giây để tránh tính cả lúc chuẩn bị. Rà cuối pha kể cả khi Play dưới 1,5 giây, vẫn yêu cầu bằng chứng bóng đang bay và chuyển động cổ tay khi mất dấu VĐV.

**Project `Rally_Experimental_1128_HoHoangAnh_Short_Review`.** Giữ 67 clip và 11 Highlight. #37 đổi mốc giao ước tính từ 832,975 sang 832,075 giây. Nút **Review <2s** duyệt #7 (1,7 giây), #37 (1,8 giây), #42 (1,9 giây) theo thứ tự trong Events, kể cả sau khi đổi vị trí. Project cũ dùng Play đã lưu.

**Đối chiếu riêng thay đổi này.** 9 cấu hình giữ nguyên biên clip, danh sách nghi giao lại và Highlight ở ngưỡng đã thử. Ngoài #37, 6 mốc giao ước tính thay đổi trong trận Dương Chí Thành. 96 kiểm thử Python đạt. Đã kiểm tra bảng Events bằng Chromium ở 7 độ rộng từ 350 đến 910 px, mô phỏng lệnh phát video.

## Kiểm tra pha ngắn và đôi công · Hồ Hoàng Anh

Mốc đối chiếu là `2636499` và số thứ tự trong Full Rallies 73 event của project `797ed9` sau lọc giao lại.

- [x] Kiểm tra các event nhặt bóng 11, 17, 20, 62, 72 và chuẩn bị chưa giao 40.
- [x] Khôi phục đầu pha 27, 38, 39, 46, 53, 65 và cuối pha 25, 51, 65. Xem lại cả khi Play rất ngắn, không loại chỉ vì thời lượng.
- [x] Giữ biên Start, không lấn pha kế tiếp, kiểm tra Highlight và nhãn giao lại. Chạy lại dữ liệu các trận cũ và lưu bản đối chiếu riêng.

**Experimental với hai vùng Players.** Trước khi đếm lượt giao, kiểm tra các pha ngắn có chuyển động ngoài vùng bàn nhưng thiếu dấu bóng quanh bàn. Tìm ngược đường bóng liên tục sau tư thế chờ đối với Play tối đa 2 giây. Nếu mất dấu một VĐV khi đôi công, xét thêm tối đa 2 giây chuyển động bóng và cổ tay, dừng khi bóng nằm yên. Phần đệm trước khi giao không cộng vào Play.

**Bản `191325_review`.** Loại 6 event, giữ 68 pha trước lọc giao lại và 67 sau lọc, 11 Highlight. Mốc cắt của 59 event khác giữ nguyên, gồm cả đoạn khởi động đầu video. Đã đối chiếu hình ảnh ở 8 pha chỉnh biên và giải mã toàn bộ file xuất. [Bảng đổi số event](workspace/ball/rallies/temp/HoHoangAnh_797ed9_to_191325_review.csv).

| Event cũ | Event mới | Chỉnh sửa |
|---|---|---|
| 25, 51 | 22, 47 | Nối thêm 1,2 và 2,1 giây cuối clip |
| 27, 38, 39, 46, 53 | 24, 35, 36, 42, 49 | Khôi phục phần giao bóng |
| 65 | 60 | Từ 24:28.725–24:31.375 thành 24:26.875–24:32.775 |

92 kiểm thử tự động đã qua. Trong 5 trận cũ với cấu hình gần nhất, FQuang đổi cuối pha 49, 80, 109 và tăng từ 19 lên 21 Highlight. Một cấu hình Vinh cũ hơn (ngưỡng 6 giây) đổi cuối pha 68. Các trận đối chiếu giữ nguyên số pha và danh sách nghi giao lại. Vẫn cần kiểm chứng thêm trường hợp bóng bị che hẳn, bóng của bàn khác và thời lượng Play ước lượng.

## Chiều cao quan sát được khi đổi sân · 29/12/2026

- [x] Experimental với hai vùng Players học riêng từng đầu bàn theo thời gian. Phân biệt thay đổi kéo dài với cúi giao, bị che, nghỉ hoặc người đi ngang. Giữ nguyên Classic và mốc Game 1 start.
- [x] Kiểm tra khi hai VĐV chênh lệch vóc dáng, đổi sân, thiếu mẫu hoặc thay áo. So sánh với các trận đã quét.
- [x] Chạy lại toàn trận Hồ Hoàng Anh từ cấu hình gốc, kiểm tra đầu pha #3, cuối pha #6 và cú giao kế tiếp. Lưu project riêng để đối chiếu.

**Cách tính.** Sau khoảng trống ít nhất 15 giây giữa các mẫu có bóng di chuyển gần bàn và hai người cùng hiện diện, so sánh tối đa 30 giây mẫu gần nhất mỗi bên trong phạm vi 2 phút. Cần ít nhất 6 giây mẫu trải trên 20 giây mỗi bên. Tách khi chiều cao khung người ở hai đầu thay đổi ngược chiều đủ rõ. Không cần biết tuổi, màu áo cố định hoặc bảng điểm. Nếu thiếu bằng chứng thì giữ cách tính cũ.

Từng đoạn dùng phân vị 80 của chiều cao khung người ở mỗi đầu để tính ngưỡng tối thiểu 49%. Giữ cách tính cũ cho chuyển động cổ tay và tư thế vì thay cả hai làm mất pha trong set 2. Nếu hai lần phân tích cùng thấy một pha, giữ phần chuẩn bị sớm hơn của bản cũ tối đa 1,2 giây, giới hạn bởi Start và cuối clip trước. Phần đệm này không cộng vào Play.

**Đối chiếu Hồ Hoàng Anh.** Project mới `Rally_Experimental_1128_HoHoangAnh_DaLat_3-0_20261229_174018_height` giữ Start 02:53.275 và ngưỡng Highlight 5 giây của `8842aa`. Chiều cao tham chiếu gần/xa theo ba đoạn lần lượt khoảng 806/193, 653/380 và 781/198 px. Từ 67 pha lên 74 trước lọc. Bỏ qua 1 pha nghi giao lại lúc 06:55.825, còn 73 pha, 11 Highlight. Bản đầy đủ có tiền tố `Rally_All_`. Event 1 vẫn là khởi động sau Start.

| Event mới | Mốc nguồn | Kiểm tra trên Full Rallies |
|---|---|---|
| 3 | 03:24.825–03:32.475 | 00:09 có chuẩn bị giao, Play 6,9 giây |
| 6 | 04:04.325–04:08.075 | 00:27 có giao và đỡ bóng |
| 7 | 04:13.575–04:16.575 | 00:31 có cú giao thứ hai của cùng VĐV |

85 kiểm thử tự động đã qua. Đã giải mã toàn bộ hình và tiếng của bản xuất 2688 × 1512. Vẫn cần đối chiếu các điểm còn lại, đặc biệt là pha bị lọc. Kết quả chưa đo được tỷ lệ bỏ sót trên toàn trận.

**So sánh với `dda63ab`.** Trên 7 cấu hình toàn trận của Dương Chí Thành, FQuang, Vinh, QVinh 3–1 và QVinh 2–3, các mốc cắt, nhãn giao lại và danh sách Highlight đều giữ nguyên giữa hai phiên bản. Tính một cấu hình gần nhất cho mỗi trận có 454 pha trước lọc, 447 pha sau lọc và 96 Highlight. QVinh 2–3 ban đầu chưa vẽ Players. Thử riêng với hai vùng ước lượng từ khung hình đầu cũng cho kết quả giống nhau giữa hai phiên bản.

## Tích hợp giao lại vào Analyze & Export

- [x] Phân tích lượt giao trong Experimental với dữ liệu người và bóng đã quét. Giữ đường chạy Classic và khả năng dùng lại cache.
- [x] Mặc định bỏ qua đúng nhãn `possible_let` khi dựng cả ba lựa chọn video. Cho phép tắt lọc và mở lại tất cả pha. Không sửa project đã lưu.
- [x] Kiểm tra cùng một danh sách pha giữa video, Highlight, Ball Track, báo cáo và giao diện. Chạy lại các nguồn đối chiếu.

**29/12/2026 · Cách sử dụng.** Trong Auto Rally → Experimental, **Skip possible lets** mặc định bật và trình duyệt ghi nhớ lựa chọn. **Analyze & Export** xét cả chuỗi trước khi lọc. Full Rallies dùng những pha được giữ. Hai chế độ Highlight áp dụng thêm ngưỡng Play trên cùng danh sách. Xuất lại từ editor dùng đúng các event đang mở.

Khi có pha bị bỏ qua, **Open all including skipped lets** mở project riêng `Rally_All_Experimental_…` với đầy đủ các pha và nhãn **Possible let**. Lưu chỉnh sửa hiện tại trước khi đổi project. Báo cáo JSON giữ toàn bộ mốc nguồn. CSV trong `workspace/ball/rallies/temp/` dùng ID gốc, ghi `skipped_let` và `in_highlight`. Tắt checkbox để giữ mọi pha trong lần phân tích mới, hoặc chọn Classic để bỏ qua bước nhận diện giao lại.

**Kiểm thử tích hợp.** Trên 454 mốc đã lưu, kết quả phân loại trùng bản 2. Xuất thử cả ba chế độ ở 720p với đoạn 03:23–03:58 trận Dương Chí Thành, đặt ngưỡng Highlight 0 giây để kiểm tra mọi pha. Giữ các pha 1, 3, 4, bỏ pha 2 ở 03:36, project đầy đủ có 4 pha. Ball Track vẽ được 3/3. Đây là nhận diện theo dấu hiệu gián tiếp. Chưa có xác nhận độc lập cho mọi pha nghi giao lại.

**26/12/2026 · Bản beta đã chạy trọn trận QVinh.** Phạm vi là đánh đơn, một file gốc, camera cố định bên hông hoặc xéo từ phía sau người chơi. Toàn bộ phân tích và xuất video chạy trên máy. Các mục 1–6 bên dưới ghi lại thiết kế và mục tiêu kiểm chứng, bao gồm cả những phần còn phải thử thêm.

<a id="giao-lai"></a>
## Thử nhận diện giao bóng và giao lại · 29/12/2026

**Mốc đối chiếu** `3a1f3c5`. Các kết quả thử riêng dưới đây dùng danh sách đầy đủ trước khi lọc.

### Bổ sung sau khi người dùng xem Review_Serve_Replays.mp4

| Tình huống | Nguồn và rally | Người dùng xác nhận |
|---|---|---|
| 11 | QVinh 3–1 #23 | VĐV xa giao không qua lưới, mất điểm |
| 12 | QVinh 2–3 #10 | VĐV xa giao chạm lưới, bóng sang bàn bên kia, giao lại |
| 13 | QVinh 2–3 #63 | VĐV gần giao tốt, VĐV xa trả không qua lưới |
| 14 | QVinh 2–3 #65 | VĐV xa giao không qua lưới, mất điểm |
| 15 | QVinh 3–1 #59 | Cú trả chạm lưới vẫn hợp lệ. Giơ tay xin lỗi, bắt bóng sau khi bóng ra ngoài |
| 16 | Vinh #60 | Bóng tốt, tính điểm |

- [x] Đếm chuỗi cùng bên giao trước và sau pha. Tách chuỗi bị cắt bởi đầu video, mất dấu và quãng nghỉ dài.
- [x] Loại nghi vấn giao lại khi quan sát đủ hai lần giao rồi đổi bên. Khi có ba lượt, dùng đường bóng và diễn biến sau cú giao để tìm đúng pha. Giữ riêng cú trả lỗi và tín hiệu xin lỗi.
- [x] Chạy lại 454 pha, kiểm tra các nhãn trên cùng đoạn mở đầu Dương Chí Thành và lưu project đối chiếu riêng.

**Bản 2.** [Video giữ thứ tự 16 tình huống](workspace/ball/rallies/temp/Review_Serve_Replays_v2.mp4) và [CSV 454 pha](workspace/ball/rallies/temp/Serve_Review_5_matches_v2.csv). Trên video, hàng trên ghi kết quả tự động. Dòng “Đã xác nhận” bên dưới lấy từ nhận xét của người dùng. Các nhãn không tham gia quyết định của thuật toán. Số 2/3 nghĩa là lần thứ hai trong chuỗi ba lần cùng bên giao quan sát được.

Mở **Saved projects → Test_Serve_7_events → Load**. Tình huống 12 ở event thứ 3, tương ứng QVinh 2–3 #10. Sáu event khác giữ biên như project cũ.

- Tách chuỗi ở chỗ đổi bên, bên giao không rõ hoặc khoảng nghỉ trên 18 giây. CSV ghi `serve_number`, `serves_in_turn`, `change_after_turn`, `two_then_change` và `review_reason`. Chỉ xét giao lại nếu còn lượt kế tiếp cùng bên. Khi đủ hai lần rồi đổi giao, giữ cả hai pha dù có giơ tay. Nếu lần đầu nằm ngay đầu đoạn quét từ giữa video, chuỗi có thể thiếu một lần giao. Khi đó cần đồng thời thấy tín hiệu giơ tay, đường trả kết thúc gần cổ tay người giao và giao tiếp nhanh như ở Dương Chí Thành #1.
- Khi thấy từ ba lần giao, vẫn phải tìm đúng pha gián đoạn. Ngoài đường trả về tay, bản 2 nhận thêm trường hợp bóng dừng sát giữa bàn rồi nảy lên và rơi xuống, không có cú trả rõ, cùng bên giao tiếp trong 4,5 giây. Khoảng cách tới cổ tay được đo ở cuối đường trả. Nếu bóng tiếp tục bay qua tay hoặc quay lại bàn thì không coi đó là bắt bóng. Vị trí trong ảnh và chuỗi giao chỉ cho phép đánh dấu nghi vấn.
- **Khớp cả sáu nhãn 11–16** khi xét giao lại hay tính điểm. #11, #13 và #14 chuyển từ bóng ngắn gần lưới sang giữ pha. #12 chuyển sang nghi giao lại. #15 và #16 tiếp tục được giữ. #16 cũng là lần thứ hai trong chuỗi ba lượt đã phát hiện, nhưng mất 5,9 giây từ cuối đường trả đến lần giao tiếp theo. Chưa suy ra bên thắng điểm hay tự động phân biệt mọi lỗi giao và đỡ.
- Trên 454 pha, có 7 nghi giao lại, 1 bóng ngắn gần lưới (tình huống 10), 1 gián đoạn, 1 hướng bóng yếu và 444 pha không gắn cờ. Khi xóa ngẫu nhiên 10% mẫu bóng qua 12 lần chạy, giữ 74/84 lượt đánh dấu, gồm 10/12 ở tình huống 12, không phát sinh đánh dấu mới. Đây là kiểm tra độ ổn định sau điều chỉnh trên các ví dụ đã biết. Cần thêm dữ liệu độc lập.

- [x] Xem lại chuỗi 03:27, 03:36 và lần giao kế tiếp của Dương Chí Thành. Đối chiếu người giao, đường bóng đầu tiên, cú trả và động tác nhận bóng trên video gốc.
- [x] So sánh hướng bóng với vị trí và động tác hai VĐV ở cả hai đầu bàn qua nhiều set. Thời điểm bóng bắt đầu bay chỉ là mốc ước lượng.
- [x] Thử tìm pha nghi giao lại khi không có bảng điểm. Kiểm tra pha ngắn, chuyền bóng, bóng dừng ở lưới, mất dấu, đổi giao và đổi sân.
- [x] Kiểm tra trên 5 trận, lưu [video 16 tình huống, 66 giây](workspace/ball/rallies/temp/Review_Serve_Replays.mp4) và [CSV tổng hợp 454 pha](workspace/ball/rallies/temp/Serve_Review_5_matches.csv). Không tự loại pha.

### Kết quả bản 1 trước phản hồi

Phân tích riêng khoảng 03:23.184–03:58.184. VĐV xa giao 3 lần liên tiếp rồi VĐV gần giao. Trên video gốc, các đường giao đầu tiên của VĐV xa xuất hiện khoảng 03:28.634, 03:37.934 và 03:42.734. Đây là mốc đầu đường bóng ở lưới lấy mẫu 10 Hz, có thể lệch vài mẫu so với lúc vợt chạm bóng. Ở lượt thứ hai, VĐV gần đưa lại bóng, VĐV xa đón bóng gần tay lúc 03:39.2. VĐV gần giơ tay, hai người chuẩn bị lại và VĐV xa giao tiếp sau khoảng 3,5 giây tính từ cuối đường trả. Tình huống phù hợp với mô tả giao lại của người dùng.

Project 72 pha bắt đầu lúc 03:30.184 nên chỉ có hai lần giao cuối của chuỗi này. Thuật toán vẫn đánh dấu #1 nhờ tín hiệu tay và bóng. Ở #37, VĐV gần giơ tay nhưng thiếu đường giao rõ, tách riêng là gián đoạn. Không thay đổi mốc bắt đầu của project.

| Nguồn và bản phân tích | Pha | Nghi giao lại | Bóng ngắn gần lưới | Còn thiếu dữ liệu |
|---|---:|---|---|---|
| Dương Chí Thành `Serves_Review` | 72 | #1 | – | #37 gián đoạn |
| FQuang `Players_Review` | 131 | – | – | – |
| Vinh `abda6f` | 86 | – | – | – |
| QVinh 3–1 `edfc2d` | 70 | #28 | #4, #23 | #70 hướng bóng yếu |
| QVinh 2–3 `dd3a47` | 95 | #30, #39, #55, #89 | #10, #63, #65 | – |

### Các phương án đã thử

1. Dùng hướng dịch chuyển đầu tiên cạnh bàn nhận nhầm 10/72 bên giao của Dương Chí Thành theo đối chiếu ban đầu, gồm #1. Yêu cầu 3 bước liên tiếp lại dễ mất đoạn bị che. Bản thử giữ nhiều vị trí bóng trên một khung, ghép theo chiều, tốc độ và khoảng cách với bàn, cho phép thiếu mẫu. Chỉ tìm đường trả bổng sau khi đã thấy đường giao, tránh nhầm cú tung cao.
2. Sắp xếp hai đầu bàn theo vị trí ngang của các khung người. Dùng chiều cao và vị trí chân để suy ra gần hoặc xa nếu phân biệt được. Không dựa vào thứ tự vẽ Players hoặc màu áo cố định. Với QVinh 3–1 #70, đường bóng ngắn theo chiều ngang. Chỉ gợi ý bên phải sau cú tung cao, không dùng gợi ý này để suy ra giao lại.
3. Đánh dấu `possible_let` khi thấy đường giao và đường trả về gần cổ tay người giao, không thấy cú tiếp diễn và cùng bên giao lại trong 4,5 giây sau đường trả. Cần thêm động tác giơ tay hoặc chuỗi ít nhất 3 lần cùng bên giao, bỏ qua các khoảng nghỉ dài. #59 QVinh 3–1 là phản ví dụ, bóng sát cổ tay rồi vẫn đi qua bàn nên giữ nguyên. Khoảng cách trong ảnh không chứng minh VĐV bắt bóng.
4. Dò lại 39 đoạn ở 50 hoặc 60 Hz. So sánh độ dốc tọa độ ngang trong 5 bước trước và sau khi bóng đến gần tâm bàn trong ảnh. Tỷ số này bằng 1,11 cho cả #1 và #5 Dương Chí Thành. #39 QVinh 2–3 giảm rõ còn 0,36 nhưng nhiều pha khác có kết quả chồng lấp. Không dùng riêng tốc độ để kết luận chạm lưới. Tâm bàn trên ảnh chỉ xấp xỉ vị trí lưới và còn phụ thuộc góc máy.

**Kiểm tra.** Trong 454 pha, 452 có ước tính bên giao. Đối chiếu thêm 15 pha mỗi trận FQuang, Vinh và hai trận QVinh, khớp cả 60 bên giao đã xem. Cột `visual_check_60` trong CSV tổng hợp ghi tập đối chiếu này. Khi giả lập mất 10% mẫu bóng với 12 hạt giống ngẫu nhiên từ 0 đến 11, giữ 64/72 lượt đánh dấu ban đầu và không thêm lượt mới. Đây là phép đo độ ổn định. Ngoài tình huống người dùng xác nhận, chưa có nhãn chạm lưới độc lập để tính độ chính xác hoặc tỷ lệ bỏ sót. 73 bài kiểm thử tự động đã qua.

### Chạy lại trên dữ liệu đã quét

**Kiểm tra trong app.** Lưu công việc đang chỉnh rồi chọn **Saved projects → Test_Serve_7_events → Load** trên máy thử. Bấm **▶ Preview event** để xem từng pha nghi giao lại đến cú giao tiếp theo. Event 1 là Dương Chí Thành #1, event 2 là QVinh 3–1 #28, các event 3–7 là QVinh 2–3 #10, #30, #39, #55, #89. Bản cũ vẫn ở `Test_Serve_6_events`.

**Thử trận khác trên Windows.** Nhấp đúp `test-serve-review.bat` và nhập số báo cáo Auto Rally hoặc Enter để dùng báo cáo mới nhất. Với nguồn mới, chạy **Analyze & Export** trước để tạo báo cáo. Nếu có pha nghi giao lại, tiện ích tạo project `Test_Serve_<số pha>_events` riêng và in tên chính xác. Nếu tên đã tồn tại sẽ có hậu tố. Lưu bản đang chỉnh trước khi tải lại trang để cập nhật danh sách. Khi không có pha nghi giao lại, tiện ích chỉ ghi CSV. Lối tắt này chạy riêng với app.

Từ thư mục gốc, dùng lệnh dưới đây cho báo cáo Auto Rally theo thứ tự thời gian. Có thể truyền nhiều tệp hoặc thư mục cache có `input.json` và `events.json`.

```powershell
.\.venv-ball\Scripts\python.exe -m tracking.serve_review workspace/ball/rallies/Rally_Experimental_1128_DuongChiThanh_Serves_Review.json
```

Công cụ ghi riêng `workspace/ball/rallies/temp/<tên>_serve_review.csv`. Cột `first_flight_s` chỉ mốc đầu đường bóng, `reset_s` đo đến đường giao kế tiếp và `wrist_distance` tính theo bề ngang bàn trên ảnh. CSV tổng hợp và video là tài liệu đối chiếu cục bộ. Công cụ không sửa file project, điểm cắt, thời lượng Play, ngưỡng Highlight hoặc luồng xuất video.

**Đề xuất tiếp theo.** Giữ nguyên mọi pha trong Full Rallies. Khi có thêm nhãn, thử bộ lọc để xem riêng các pha nghi giao lại và cho phép giữ hoặc loại thủ công. Với nguồn có bảng điểm, kiểm tra điểm số ổn định trước và sau pha làm bằng chứng bổ sung. Chưa bật tự động loại pha.

<a id="giu-giao-bong"></a>
## Giữ trọn động tác giao bóng trong Experimental · 29/12/2026

**Mục tiêu.** Trên bản Full Rallies Dương Chí Thành `f66b0e` có 72 pha, #2, #10, #26 và #41 bắt đầu sau khi VĐV xa đã giao. Ở #4 và #12, VĐV gần cũng mất phần tung bóng. Khi một người cúi thấp, bộ dò có thể nhận cú trả đầu tiên làm mốc giao bóng. Đệm cố định 0,45 giây cũng có thể thiếu với cú tung cao.

- [x] Với Experimental có hai vùng Players, dò ngược tối đa 4,5 giây từ mốc giao ước tính của từng pha bằng dữ liệu đã quét. Tìm tư thế chờ của ít nhất một VĐV và đường bóng gần giữa bàn theo một trong hai hướng. Kiểm tra khoảng ngắt để tránh kéo nhầm bóng của pha trước vào clip.
- [x] Chỉ mở rộng đầu clip khi có đủ bằng chứng. Giới hạn tại cuối clip trước và `Game 1 start`. Giữ nguyên cách tính thời lượng, ngưỡng Highlight, điểm kết thúc, Classic và chế độ không vẽ Players. Không phụ thuộc bảng điểm. Pha 03:27 nằm trước mốc 03:30.184 của project này nên nằm ngoài phạm vi.
- [x] Kiểm thử mất dấu VĐV, tung bóng cao, nhiễu bàn bên, thiếu tín hiệu và các giới hạn thời gian. So sánh từng pha với Dương Chí Thành, FQuang và Vinh, kiểm tra lại Highlight #4 và #5 của Vinh.
- [x] Lưu project riêng, rà khung đầu của 72 clip cũ và 22 clip đã đổi. [Xem 22 đoạn giao bóng](workspace/ball/rallies/temp/Review_DuongChiThanh_Serves.mp4). Màu xanh đánh dấu phần bổ sung, màu vàng bắt đầu tại điểm cắt cũ.

### Kết quả và giới hạn

[Full Rallies Dương Chí Thành · 72 pha · 05:34,88](workspace/output/Full_Rallies_Experimental_1128_DuongChiThanh_Serves_Review_20261229_121752.mp4) đã xuất ở 2688 × 1512, 59,94 fps và kiểm tra giải mã toàn bộ hình, tiếng. Có thể xem nhanh pha #2 ở 00:03,69, #10 ở 00:36,50, #26 ở 01:49,20 và #41 ở 02:57,90 trên bản ghép này.

Mở **Load saved project** → `Rally_Experimental_1128_DuongChiThanh_Serves_Review`. Giữ thiết lập hình ảnh của `f66b0e`. Đầu clip #2 lùi từ 03:43.234 về 03:41.584. Ở #33 có người đi ngang che một phần động tác trên video gốc. Các clip đổi mốc là #2, #4, #10, #12, #14, #16, #17, #24, #26, #27, #33, #34, #40, #41, #43–48, #53 và #54.

| Nguồn đối chiếu | Rally | Highlight | Thay đổi so với bản trước |
|---|---:|---:|---|
| Dương Chí Thành `f66b0e` | 72 | 13 trên 5 giây | 22 clip thêm 0,45–2,35 giây, tổng 30 giây. Trong nhóm Highlight có #33, #41 và #46 theo số thứ tự Full Rallies. |
| FQuang `Players_Review` | 131 | 19 trên 5 giây | Giữ nguyên từng điểm cắt. |
| Vinh `abda6f` | 86 | 32 trên 4,5 giây | Giữ nguyên từng điểm cắt, gồm Highlight #4 và #5 đã duyệt. |

Trong 8 cấu hình đã lưu của Dương Chí Thành, FQuang, Vinh và QVinh, Classic và Experimental không vẽ Players cho kết quả trùng từng pha với `694e68e`. Có 66 bài kiểm thử tự động đã qua. Khi mô phỏng xóa ngẫu nhiên 10% mẫu bóng trong 50 lần trên cùng 72 mốc, số pha giữ được phần mở rộng trung bình tăng từ 18,2 lên 19,56 trong 22 pha. Bộ dò chỉ nối qua một mẫu mất nếu hai phía đều thấy bóng di chuyển cùng hướng gần bàn. Đây là phép thử độ ổn định của bước chỉnh đầu clip. Chưa có nhãn độc lập cho toàn bộ cú giao.

Phần đệm mới áp dụng cho cả Full Rallies và Highlight khi dùng các điểm cắt mới. Mốc `serve` vẫn có thể muộn hơn cú giao thực tế, nên **Play** có thể thấp hơn thời lượng thi đấu. Nếu thiếu bằng chứng, hệ thống giữ nguyên điểm cắt trước đó. Bản này chưa xử lý riêng các pha giao lại do chạm lưới.

<a id="nhan-dien-vdv"></a>
## Nhận diện hai VĐV trong Experimental · 29/12/2026

**Đã triển khai, chờ kiểm chứng thêm trên video thật.** Chọn Experimental và vẽ hai vùng Players trên khung hình thấy rõ cả hai người, từ đầu đến chân nếu có thể. Giữ khung hình này khi bấm Analyze & Export. Classic và chế độ tự chọn người khi bỏ qua Players giữ cách xử lý cũ.

### Lỗi trên trận Dương Chí Thành

Hai lần phân tích `1128_DuongChiThanh_3-1.MP4` (project `752733` và `777463`, bắt đầu lúc 03:30.184) đều lưu đủ hai vùng **Players**. Ở bản `694e68e`, hàm `players()` ưu tiên người ở gần tâm vùng và vị trí đã chọn trước đó. Khi VĐV di chuyển ra ngoài, người ghi điểm có thể được chọn liên tiếp. Điểm sẵn sàng chung cao nhất chỉ đạt 0,458, dưới ngưỡng 0,49 để xác nhận giao bóng. Cả hai pha tìm được đều dựa vào đường bóng.

| Thử nghiệm trên cùng dữ liệu | Số rally |
|---|---:|
| Classic và Experimental ở bản `694e68e` | 2 mỗi chế độ |
| Chỉ nhận người nằm trong vùng đã vẽ | 28 |
| Lọc theo vị trí mép dưới khung người, điều chỉnh riêng cho góc quay này | 72 |

Kết quả mô phỏng dùng để chẩn đoán lỗi. Cần đối chiếu với video gốc để đếm pha thật, pha bị bỏ sót và pha nhận nhầm. [Xem các khung hình đối chiếu tại 08:42, 16:40 và 25:21](workspace/ball/rallies/temp/DuongChiThanh_player_check_777463.mp4). Khung đỏ là lựa chọn cũ, khung xanh là mô phỏng.

### Đã triển khai và kiểm tra

- [x] **Khởi tạo từ hai vùng Players.** Tại `setup_frame`, chọn người phù hợp ở mỗi đầu bàn. Ước lượng chiều cao, vị trí chân và lấy mẫu màu áo từ phần thân giữa vai và hông trên video gốc. Nếu bị che, tìm mẫu rõ ở các khung lân cận. Giữ cách chọn tự động khi người dùng bỏ qua Players.
- [x] **Theo dõi qua nhiều khung hình.** Kết hợp vị trí so với bàn, chiều cao theo góc nhìn, di chuyển chân, động tác đánh bóng và vị trí trước đó. Giảm ưu tiên người ngồi cố định lâu, kể cả khi họ ở trong vùng đã vẽ. Phân biệt người ghi điểm với VĐV đang cúi thấp chờ giao bóng.
- [x] **Dùng màu áo ngay từ đầu.** Ưu tiên màu áo khi mẫu rõ và dễ phân biệt. Giảm trọng số khi hai áo giống nhau, ánh sáng đổi hoặc phần thân bị che. Giữ mẫu suốt trận nếu vẫn phù hợp, không tự xóa theo thời gian hoặc số set.
- [x] **Cập nhật mẫu an toàn.** Chỉ học thêm màu khi vị trí, tư thế và chuyển động cùng xác nhận VĐV qua nhiều khung hình. Tạm dừng cập nhật khi mất dấu hoặc có nhiều ứng viên. Tránh học nhầm màu áo người ghi điểm hay người ở bàn bên.
- [x] **Nhận lại người sau giờ nghỉ.** Khi đổi sân, thử ghép hai mẫu áo với hai đầu bàn theo cả hai cách. Nếu VĐV thay áo, giảm dần ảnh hưởng của mẫu cũ và xác nhận mẫu mới bằng các tín hiệu độc lập với màu. Cho phép đổi sân và thay áo cùng lúc.
- [x] **Tận dụng dữ liệu đã quét.** Trong `tracking/rally_worker.py`, lưu riêng mẫu màu theo từng người và khung hình. Bổ sung mẫu còn thiếu cho cache cũ, dùng lại dữ liệu tư thế, bóng và âm thanh. Đo thời gian chạy lần đầu và khi dùng lại cache.

### Kết quả chạy trên dữ liệu đã lưu

- **Dương Chí Thành** tăng từ 2 lên 72 rally, có 13 Highlight trên 5 giây. Bật và tắt riêng màu áo cho cùng các điểm cắt. Tư thế và vị trí đã đủ phân biệt hai người ghi điểm trong ba đoạn đối chiếu. Khi một VĐV bị khuất lúc giao, Experimental còn kiểm tra chuỗi bóng qua bàn ngay trước mốc bắt đầu ước tính. Cách này giữ lại phần đầu pha #38 ở 14:08. Các pha khôi phục theo đường bóng được đánh dấu `review`.
- Mở **Load saved project** → `Rally_Experimental_1128_DuongChiThanh_Players_Review` hoặc [xem bốn pha #21, #38, #47 và #69](workspace/ball/rallies/temp/Review_DuongChiThanh_Experimental_Players.mp4). Pha cuối phát hiện được kết thúc ở 26:05. Không phát sinh thêm pha trong đoạn cuối khi bàn bên vẫn chơi.
- **FQuang** có 131 rally và 19 Highlight trên 5 giây. So với bản trước, hai đoạn #79 và #80 nối lại thành một pha liên tục từ 26:18.506 đến 26:27.656. #18 dài thêm 0,6 giây và #41 ngắn đi 0,2 giây. Đối chiếu theo thời gian gốc vì thứ tự sau #79 đã thay đổi. Mở `Rally_Experimental_1215_FQuang_Players_Review`. Khi tắt riêng màu áo, tổng số pha giữ nguyên nhưng có 6 pha khác kết quả.
- Trên máy thử, bổ sung màu cho cache cũ của trận Dương Chí Thành mất khoảng 3 phút 42 giây. Phân tích lại từ cache đầy đủ mất khoảng 3,4 giây, chưa tính dựng video. Với video mới, mẫu màu được lấy khi quét tư thế. Thay áo và đổi sân đồng thời đã được kiểm tra bằng dữ liệu mô phỏng, còn cần đối chiếu trên video có người thực sự thay áo.

- **Vinh** giữ nguyên toàn bộ 86 rally, 32 Highlight trên 4,5 giây và các điểm cắt #4, #5 đã duyệt. Với cả ba nguồn, kết quả Classic trùng khớp bản `694e68e` khi so sánh từng pha.

### Kiểm chứng trước khi chốt

- [x] Bổ sung kiểm thử trong `tests/test_rally_players.py` cho áo không đổi suốt trận, thay áo sau 1–2 set, đổi sân, áo trùng màu, che khuất, thiếu mẫu màu và người ngồi lọt vào vùng Players.
- [x] **Dương Chí Thành** dùng lại thiết lập `777463`, kiểm tra ba mốc nhận nhầm và đoạn sau trận, so sánh khi bật và tắt màu áo.
- [x] So sánh từng điểm cắt FQuang và Vinh với bản trước và chạy lại Classic trên cả ba nguồn.
- [ ] Duyệt thủ công từng set Dương Chí Thành, các đoạn FQuang đã thay đổi và một video có VĐV thay áo. Số rally phát hiện được chưa phải số pha đã xác nhận.
- [x] Lưu project thử nghiệm riêng và video đối chiếu để người dùng duyệt. Giữ nguyên các project và video đã xuất.

## Thử nghiệm giữ pha khi mất dấu người chơi · 28/12/2026

**Người dùng đã xác nhận Highlight #4 và #5 của trận Vinh được cắt đúng.** Thuật toán vẫn ở giai đoạn thử nghiệm. Trong **Auto Rally → Rally detection**, giao diện chọn **Experimental** ở lần đầu và ghi nhớ lựa chọn trên trình duyệt. Để quay lại thuật toán cũ, chọn **Classic** rồi bấm **Analyze & Export**. Mỗi lần phân tích tạo project riêng. Có thể mở lại project cũ ngay nếu cần đúng các điểm cắt trước đó. **Export Highlight…** luôn dùng các điểm cắt đang có.

Ở chế độ Experimental, khi mất dấu tư thế, thuật toán dùng tín hiệu bóng đang bay để duy trì pha nếu hoạt động chơi trở lại trong 1,5 giây tiếp theo. Các mẫu thiếu tư thế của một trong hai người không được tính là bằng chứng cả hai nghỉ trước pha giao bóng mới. Cần kiểm tra cả trường hợp hai pha riêng bị gộp nhầm.

Sau bước cắt đuôi, Experimental còn kiểm tra cú trả cuối trong khoảng 0,3–0,8 giây sau mốc kết thúc thi đấu dự kiến. Nếu vừa thấy bóng bay rồi mất dấu tư thế, chỉ cần một người vung vợt kèm âm thanh và hai vị trí bóng di chuyển đủ xa gần bàn. Hai vị trí có thể cách nhau một mẫu bị mất. Các lượt bóng tiếp theo được giữ khi có chuỗi chuyển động ngang gần bàn. Bước này dùng lại dữ liệu 10 Hz, giữ khoảng đệm trước lần giao bóng tiếp theo và không tạo pha mới. Video thiếu âm thanh sẽ bỏ qua bước kiểm tra cú trả cuối.

**FQuang đang chờ người dùng kiểm chứng.** Với thiết lập của project `9be6b6`, giữ nguyên 132 rally và 17 Highlight trên 5 giây. So với bản Experimental trước, #10 dài thêm 0,9 giây, #33 thêm 2,2 giây, #41 thêm 0,9 giây, #73 thêm 1,5 giây và #113 thêm 1,1 giây. #18 giữ nguyên. Mở `Rally_Experimental_1215_FQuang_Review` trên máy hoặc [xem video 5 pha đã thay đổi](workspace/ball/rallies/temp/Review_FQuang_Experimental_5_returns.mp4).

Với trận `1202_Vinh_3-2.MP4`, dùng thiết lập của project `906035` và ngưỡng 4,5 giây, Classic cho 88 rally và Experimental cho 86. Cả hai cho 32 Highlight. Hai đoạn đã xác nhận là #4 từ 02:27.44 đến 02:37.19 và #5 từ 03:05.14 đến 03:14.89. Hai thiết lập cũ khác của trận Vinh có thêm thay đổi ở các pha khác, nên cần xem lại trước khi chốt.

<a id="kiem-tra-qvinh"></a>
## Bản QVinh chờ xem lại

**Người dùng chưa kiểm chứng chất lượng cắt.** Đã kiểm tra kỹ thuật và giải mã cả hai video. Số pha và thời lượng bên dưới là kết quả tự động. Có thể tiếp tục từ **Load saved project** → `Rally_1214_QVinh_2-3_20261226_134146_dd3a47` mà không cần chạy lại AI.

Các tệp sau được lưu trên máy và nằm ngoài Git.

- [Full Rallies · 95 pha](workspace/output/Full_Rallies_1214_QVinh_2-3_20261226_134146_dd3a47_20261226_134315.mp4)
- [Highlight · 3 pha trên 8 giây](workspace/output/Highlight_over_8s_1214_QVinh_2-3_20261226_134146_dd3a47_20261226_134315.mp4)
- [Bảng thời lượng và các pha được chọn](workspace/ball/rallies/temp/Rally_1214_QVinh_2-3_20261226_134146_dd3a47.csv)

Khi xem lại, đối chiếu pha #93 được đánh dấu `review` tại 22:21,1–22:23,5 trên video gốc. Kiểm tra thêm đầu và cuối các pha #9, #52, #79 cùng những pha sát ngưỡng 8 giây.

## Cách dùng bản hiện tại

**Độ sáng khi xuất video (28/12/2026).** Chọn video rồi bấm **Auto** hoặc chỉnh **Brightness** trong Setup trước khi mở Auto Rally. Cả **Full Rallies**, **Highlight** và **Export Highlight…** dùng cùng mức sáng, gain, gamma, độ tương phản và độ bão hòa màu như **Export Video**. Nếu bật **Auto for all sources**, ứng dụng chờ đo sáng xong và giữ các mức bạn đã chỉnh tay. AI vẫn phân tích video gốc.

Project mới lưu cả mức sáng và thông số đo của nguồn. Với project cũ chưa lưu độ sáng, mở project trước, chỉnh sáng rồi dùng **Export Video** cho toàn bộ danh sách hoặc **Export Highlight…** cho các pha vượt ngưỡng. Cả hai cách đều dùng lại các điểm cắt hiện có.

**Chọn video khi bấm Analyze & Export.** Chọn **Full Rallies** để xuất một video gồm toàn bộ pha đã xác nhận. Chọn **Highlight + Ball Track** để chỉ xuất một video gồm các pha vượt ngưỡng có đường bóng. Chọn **Both** để xuất hai bản Highlight, một bản thường và một bản có đường bóng. Hai bản dùng cùng điểm cắt, thứ tự, độ sáng, màu sắc và độ phân giải.

**Export highlight video** và **Export Highlight…** vẫn cho chọn **Standard video**, **Highlight + Ball Track** hoặc **Both** trên các đoạn đã cắt.

Ngay sau khi phân tích, dùng **Export Highlight…** dưới kết quả để xuất lại các pha đủ dài. Sau khi mở project, dùng **Export highlight video** để xuất toàn bộ danh sách đang chỉnh sửa, gồm cả các thay đổi về thứ tự, điểm cắt và replay. Nếu muốn lọc lại theo thời lượng, mở **Auto Rally** và chọn **Export Highlight…**.

Với nguồn đã thiết lập Auto Rally, BallTrack chỉ tìm bóng trong **Area** và dùng biên của bốn góc bàn để ưu tiên đúng bàn. Bóng có thể bay ngoài mặt bàn. Ứng dụng lưu đường bóng riêng cho từng đoạn theo nguồn, điểm cắt, vùng chơi và góc bàn. Với nguồn khác, ứng dụng dùng vệt bóng của event nếu đã có, hoặc dò toàn khung hình. **Ball Track 24/25** nghĩa là cả 25 pha đều có trong video và 24 pha có vệt bóng. Nếu không dò được pha nào, ứng dụng báo lỗi và giữ các file đã xuất.

1. Trên máy mới có NVIDIA CUDA, FFmpeg và uv, chạy `setup-rally.bat` để cài BallTrack và YOLO26s-Pose. Máy thử nghiệm đã có sẵn môi trường. Mở app qua `start.bat`, chọn video rồi **Auto Rally · Full match**.
2. Nhập **Game 1 start** hoặc tua rồi chọn **Set from frame**. Có thể tua tiếp để chọn khung vẽ mà vẫn giữ mốc game 1. Kéo **Area** bao gồm bàn và hai người. Bấm bốn góc theo chu vi, hai góc đầu cùng cạnh dài. Nếu có nhiều bàn sát nhau, có thể vẽ thêm hai vùng đứng bằng **Players**.
3. Đặt ngưỡng **Highlight** theo giây, mặc định **8**. Chọn **Analyze & Export**. Hệ thống quét từ mốc đã chọn, lưu project và số đo rồi dựng video ở tốc độ gốc. Độ phân giải mặc định **Original** giữ nguyên kích thước khung hình của video nguồn cho cả Full Rallies và Highlight. Có thể đóng tab khi server còn chạy. Nếu hủy, chạy lại cùng nguồn, mốc, Area và dữ liệu tracking để dùng lại các khối đã quét xong.
4. **Highlight** chỉ ghép những pha có thời lượng chơi lớn hơn ngưỡng. Một pha dài đúng 8 giây bị loại ở ngưỡng 8 dù clip có thêm đệm. Nếu đã chọn xuất Highlight mà không có pha vượt ngưỡng, ứng dụng lưu project và CSV, báo không có video và cho phép chọn lại ngưỡng. **Full Rallies** luôn dùng mọi pha đã phát hiện.
5. Chọn **Open project** hoặc **Load saved project** để mở toàn bộ event. Trong **Auto Rally**, thay đổi ngưỡng để xem ngay số pha đủ dài trong project hiện tại. Bấm **Export Highlight…** để xuất riêng các pha đã đo của nguồn đang xem theo thứ tự và điểm cắt hiện tại, không phân tích lại. Có thể dùng tính năng này với project Auto Rally cũ. Nút bị khóa khi không có pha nào phù hợp.
6. **Rally CSV** lưu bảng thời lượng tại lần chạy **Analyze & Export**. Cột `highlight_over_s` ghi ngưỡng, `in_highlight` bằng 1 nếu pha có trong Highlight và 0 nếu bị loại. Xuất riêng Highlight với ngưỡng khác giữ nguyên CSV gốc. Project lưu ngưỡng ở `auto_rally.highlight_seconds`.

### Thời lượng từng rally

- `clips[i].rally.serve` là thời điểm ước tính bắt đầu động tác giao. `finish` là thời điểm ước tính pha đã ngã ngũ, sau khi xem tiếp để xác nhận. Cả hai tính bằng giây từ đầu file raw. `duration = finish - serve` được lưu ngay khi phân tích, độc lập với độ dài clip. Mỗi pha có `id`, `reason`, `confidence` và số mẫu tín hiệu hỗ trợ.
- **Play** trong danh sách event hiển thị thời lượng pha. Rê chuột để xem mốc gốc. Dấu * gợi ý kiểm tra biên. `clip.start` và `clip.end` là điểm dựng, thường đệm 0,45 giây trước và 0,30 giây sau. Experimental với hai vùng Players có thể [lùi riêng đầu clip để giữ động tác giao bóng](#giu-giao-bong). Chỉnh điểm dựng, đổi thứ tự hoặc bật replay không tính lại số đo. Ví dụ pha đầu QVinh giao lúc 94,1 giây, kết thúc lúc 95,7 giây, chơi 1,6 giây và clip dài 2,35 giây.
- `workspace/projects/<tên>.json` là bản chỉnh sửa được. `workspace/ball/rallies/<tên>.json` giữ bản phân tích gốc. `workspace/ball/rallies/temp/<tên>.csv` giữ `rally_id`, `serve_s`, `finish_s`, `rally_duration_s`, các biên và độ dài clip ban đầu, mức tin cậy và lý do. Các tệp này có ngay cả khi dựng video bị gián đoạn sau khi phân tích xong.

### Đã kiểm tra và giới hạn

- `tracking/rally_worker.py` quét tư thế, bóng và âm thanh nếu có, lưu từng khối 60 giây. Nếu có track toàn nguồn phù hợp thì dùng lại. `tracking/rally.py` ghép dữ liệu trước khi xác định biên trên lưới 0,1 giây. `backend/auto_rally.py` lưu kết quả và xuất video. `frontend/rally.js` quản lý màn hình thiết lập và tiến độ. Không cần chạy Ball Speed hoặc Video Studio V3.
- QVinh từ **01:32** với hai người được gán tự động cho **95 đoạn**. Tổng thời lượng chơi ước tính **304,5 giây**, trung bình **3,21 giây**, trung vị **2,8 giây**. Pha dài nhất #52 từ **12:42,3** đến **12:52,0** dài **9,7 giây**. **Full Rallies** dài **06:18,62**. **Highlight** trên 8 giây gồm #9 (8,4 giây), #52 (9,7 giây) và #79 (8,5 giây), tổng 26,6 giây chơi và **28,96 giây** video sau khi đệm, mã hóa và ghép. Cả hai file 1080p H.264/AAC đã qua kiểm tra giải mã.
- Góc ngang HoangGia thử đoạn 08:20–10:20 cho 11 đoạn. Thử LLaVA-OneVision-2.5-9B cục bộ trên sáu đoạn QVinh cho nhãn thiếu ổn định, bỏ sót giao bóng, nên chưa bật VLM.
- Chưa có bộ mốc chuẩn độc lập để báo độ chính xác. Độ phân giải 0,1 giây của phép lấy mẫu không đảm bảo sai số 0,1 giây. Pha rất ngắn, bóng bị che, bóng ở bàn khác, người đi ngang hoặc chuyền bóng giữa các pha có thể gây sót, nhầm hoặc lệch biên. Cần đánh giá thêm theo mục 5.

## 1. Trải nghiệm mong muốn

1. **Chọn mốc bắt đầu game 1.** Mở file full match trong **Auto Rally**. Tua đến sau khi khởi động, ngay trước lần giao chính thức đầu tiên, rồi bấm **Set game 1 start** hoặc nhập thời gian. Hiển thị mốc trên timeline và cho phép chỉnh từng khung hình. Chỉ yêu cầu một mốc cho cả trận. Người dùng có thể chọn 00:00 nếu clip bắt đầu ngay lúc thi đấu.
2. **Khoanh Area.** Mở mặc định ở khung vừa chọn. Khoanh cả bàn, vùng bóng bay và chỗ hai người lùi ra xa. Nếu bàn bị che, có thể tua tìm khung rõ hơn mà vẫn giữ nguyên mốc bắt đầu.
3. **Chọn bốn góc bàn.** Đánh dấu theo chu vi, bắt đầu bằng cạnh dài. Dùng lại thông tin đã lưu nếu đúng nguồn và góc máy.
4. **Chọn hai người nếu cần.** App tự đề xuất một người ở mỗi đầu bàn từ các khung gần mốc đã chọn. Khi có người đứng cạnh hoặc bàn sát nhau, có thể bấm vào hai người hoặc khoanh hai vùng đứng để sửa. Có thể bỏ qua bước này. Không yêu cầu cả hai có mặt ở khung đầu file hoặc đứng yên trong vùng suốt trận.
5. **Analyze & Export.** Bấm một lần. App tự tìm giao bóng đầu tiên, theo dõi qua các game, bỏ thời gian nghỉ và đổi sân, nhận lại hai phía sau khi đổi sân, tìm pha cuối rồi bỏ phần thu dọn sau trận. Không yêu cầu mốc kết thúc, chọn lại người hay duyệt từng pha.

Kết quả gồm video theo lựa chọn ở bước xuất, project mới với mỗi pha là một event chỉnh được, CSV và JSON chứa mốc gốc, mức tin cậy và lý do cắt. Giữ nguyên source và project đang có. Video giữ tiếng gốc và tốc độ thật. Bản Ball Track có thêm vệt bóng.

### Ý nghĩa mốc bắt đầu

- Lưu `match_start` theo thời gian tuyệt đối của file gốc. Đây là giới hạn sớm nhất cho phân tích và xuất. Tách riêng `setup_frame` để chọn khung vẽ. Không tự đổi From / To của tính năng xuất nguồn.
- Bỏ toàn bộ hình và âm thanh trước mốc, kể cả khi khởi động có những đường bóng giống hệt thi đấu. Khởi tạo lại trạng thái người, bóng và âm thanh tại mốc này. Nếu dùng cache toàn nguồn, chỉ đọc dữ liệu trong phạm vi cho phép.
- Nếu mốc sớm vài giây, tự tìm lần giao đầu tiên và bỏ phần chờ. Nếu mốc rơi giữa pha, giữ phần nhìn thấy từ mốc và đánh dấu thiếu đầu. Không lùi vào đoạn khởi động để lấy đệm.

### Video thử nghiệm chính · QVinh

- File raw do người dùng chọn là `D:\Table Tennis Video\2026\Match\1214_QVinh_2-3.MP4`. Video HEVC 2688 × 1512, 50 fps, âm thanh AAC stereo 48 kHz. Thời lượng file 23:15,904.
- **Mốc game 1 do người dùng xác nhận là 01:32,000** (`match_start = 92.0` giây trên file gốc, khung số 4600 nếu đếm từ 0). Loại hẳn khoảng [00:00, 01:32) khỏi phân tích, thống kê và bản xuất. Còn 21:43,904 để tìm các pha đến cuối file. Đây là cấu hình riêng của trận QVinh.
- Đề xuất `setup_frame = 92.0` giây. Bàn chính ở giữa, góc máy xéo từ sau người áo xanh, đối diện là người áo đen đỏ. Có nhiều bàn khác ở hai bên và phía sau. Chọn Area đủ rộng cho hai người di chuyển và dùng vị trí bàn chính để tránh bám nhầm bàn bên cạnh.
- Đối chiếu thủ công qua các khung hình mẫu. Khoảng 01:34,2–01:34,6 người phía xa tung bóng giao. Pha đầu ngắn, đến 01:38 người áo xanh đã rời vị trí. Bản thử phải giữ trọn cú giao này, kể cả khi đổi khung vẽ bàn sang thời điểm muộn hơn. Đây là quan sát để kiểm thử, không gán cứng thời điểm cắt vào thuật toán.

### Phạm vi tham khảo từ Video Studio V3

Thiết kế và kiểm thử mới logic phát hiện giao bóng, phân đoạn rally và chốt biên trong Highlight Creator. Chỉ đọc `video_studio_v3` để tham khảo. Tên hàm, mô tả tính năng và kết quả Auto Trim, Rally Detection hoặc Auto Score bên đó chưa được xác nhận cho bài toán này. Không dùng làm chuẩn gán nhãn, không gọi dịch vụ V3, không phụ thuộc project V3 khi chạy. Có thể thử trọng số LLaVA-OneVision-2.5-9B sẵn có qua đường dẫn cấu hình độc lập.

## 2. Quy ước cắt

| Tình huống | Mốc giữ |
|---|---|
| Giao bóng bình thường | Từ ngay trước động tác tung bóng hoặc khởi động giao rõ ràng. Bỏ thời gian đứng chờ, lau tay, nhồi bóng. |
| Giao hỏng, giao ăn điểm, đỡ hỏng ngay | Giữ dù chỉ có một cú chạm vợt. Không đặt số lượt bóng qua lưới tối thiểu. |
| Giao lại vì chạm lưới | Giữ lần giao thật như một đoạn riêng. Không suy diễn có điểm hay không. |
| Đánh hụt, vào lưới, ra ngoài, nảy hai lần | Giữ đến khi thấy kết quả. Không cắt tại cú đánh cuối nếu bóng còn đang bay. |
| Lượm bóng, đổi sân, hội ý, nghỉ giữa set, chuyền bóng về cho người giao | Loại khỏi bản ghép. Nhận lại hai vị trí ở hai đầu bàn khi người chơi quay lại. |
| Mất dấu, che khuất, lốp bóng cao | Giữ liên tục khi tư thế hoặc các lần đánh tiếp theo xác nhận cùng pha. |
| File bắt đầu hoặc kết thúc giữa pha | Giữ phần nhìn thấy, đánh dấu thiếu đầu hoặc cuối. |

Đệm tối đa 0,45 giây trước động tác giao và 0,30 giây sau kết quả. Mốc lưu theo thời gian gốc của video. Không giữ trùng khung khi hai đoạn đệm chồng nhau.

## 3. Tín hiệu và mô hình

- **Bàn và Area.** Suy ra hai cạnh cuối bàn, trục dọc, vị trí lưới và hai phía A/B. Với góc xéo, dùng hướng dọc bàn trên ảnh và vùng đứng theo phối cảnh. Không áp dụng phép chiếu mặt bàn cho chân người hoặc bóng trên không như thể chúng nằm trên mặt bàn.
- **Hai người chơi.** Thử YOLO26s-pose đã huấn luyện sẵn trên ảnh cắt từ Area, khoảng 8–12 mẫu/giây. So với YOLO26n-pose trên cùng tập thử. Khi người phía xa quá nhỏ, thử cắt riêng vùng phía xa. Dùng hông, vai, khuỷu, cổ tay, vị trí theo thời gian và độ tin cậy. Không coi cổ tay là vị trí chính xác của vợt. Gán theo phía bàn và sự liên tục của chuyển động. Chỉ thêm ByteTrack nếu thử nghiệm cho thấy thường xuyên nhầm người hoặc người đi ngang. Không cần nhận diện danh tính.
- **Bóng.** Dùng BallTrack trên video sạch ở tốc độ khung hình gốc trong bản đối chứng. Ưu tiên cache khớp file, khoảng thời gian, vùng và model. Đọc thời gian, x/y, độ tin cậy, nhóm quỹ đạo và cờ nội suy. Tìm chuyển động từ vùng tay vào bàn, đổi hướng gần hai đầu, dấu hiệu nảy và quỹ đạo rời bàn. Tách bóng bàn bên cạnh theo Area, bàn và tương quan với người chơi. Không cần vẽ vệt trước khi phân tích. Không dùng ngưỡng km/h để xác định đang chơi.
- **Âm thanh.** Tìm đỉnh âm ngắn, thử phân biệt chạm vợt, nảy bàn và tạp âm qua thời điểm, phổ và tương quan hình ảnh. Đo độ lệch âm thanh so với hình nếu có. Hạ trọng số nếu ồn, bỏ tín hiệu khi không có audio. Không dùng riêng âm thanh để mở pha vì nhiều bàn cùng chơi.
- **Điểm mơ hồ.** Đọc lại đoạn ngắn quanh biên ở FPS gốc, thử crop cục bộ và detector dự phòng nếu cần. Thử LLaVA-OneVision-2.5-9B trên các đoạn khó phân biệt giao bóng với nhồi bóng hoặc cứu bóng với đi lượm bóng. So sánh cùng tập thử khi bật và tắt VLM. Chỉ giữ nếu giảm lỗi với chi phí xử lý chấp nhận được. Khi VLM trả về chưa rõ, tự tiếp tục bằng các tín hiệu còn lại.

## 4. Ghép tín hiệu theo thời gian

Bắt đầu với bộ quy tắc có thể giải thích được, đọc cả trước và sau thời điểm đang xét. Mỗi 100 ms lưu tín hiệu quan sát và độ tin cậy riêng. Thiếu dữ liệu là trạng thái chưa biết.

1. **Nghỉ → Sẵn sàng.** Hai phía có người vào vị trí, hướng vận động phù hợp. Một người bị che ngắn hạn vẫn được giữ nếu trước và sau đó cùng vị trí. Cho phép đi thẳng vào pha khi file bắt đầu muộn.
2. **Sẵn sàng → Giao.** Dò cả hai phía. Tìm tay đưa bóng lên, thay đổi thân trên, vung tay và bóng rời vùng giao. Khi bóng bị che, kết hợp cử động đặc trưng với âm thanh hoặc phản ứng của người nhận. Xác nhận sau rồi truy ngược về đầu động tác.
3. **Giao → Đang chơi hoặc Kết thúc.** Phân biệt giao ngắn với nhồi bóng, chuyền bóng và vung vợt thử. Một lần giao rõ ràng có thể kết thúc ngay. Với rally dài, dùng chuỗi chuyển động bóng, phản ứng luân phiên và tiếng chạm phù hợp. Không buộc mọi dấu hiệu đồng thời xuất hiện.
4. **Đang chơi → Chờ xác nhận kết thúc.** Xét bóng rời vùng có thể trả, dừng ở lưới, nảy lần hai, đánh hụt, người chơi thả lỏng hoặc quay đi. Mất dấu một mình không đủ kết luận. Quan sát thêm khoảng 0,8–1,5 giây, kéo dài nếu có dấu hiệu cứu bóng. Trở lại đang chơi nếu có cú đánh tiếp nối.
5. **Chốt biên.** Tua ngược từ lúc xác nhận về đúng thời điểm kết quả đã rõ. Khoảng chờ xác nhận không đi vào video xuất. Nếu gặp động tác giao mới, tách hai pha ngay cả khi nghỉ rất ngắn. Không nối hai đoạn chỉ vì khoảng cách nhỏ.
6. **Kiểm tra tự động.** Xét lại khoảng nghỉ có dấu hiệu giao bị bỏ sót và đoạn dài bất thường có thể chứa hai pha. Nếu còn mơ hồ, ưu tiên giữ phần có bằng chứng chơi, đánh dấu để kiểm tra tùy chọn. Không xuất video trắng hoặc báo thành công nếu không tìm thấy pha nào.

## 5. Lộ trình và tiêu chí hoàn thành

| Mốc | Việc thực hiện | Đầu ra kiểm chứng |
|---|---|---|
| A · Chuẩn đối chiếu | Lấy mẫu video raw liên tục, có cả thời gian chết. Đánh dấu bắt đầu tung bóng, chạm giao, kết thúc thực và khoảng nghỉ. Bao gồm giao hỏng, bóng bổng, người che bóng, đổi sân, tiếng bàn khác. | Bộ mốc đối chiếu nội bộ cho cả hai góc. Các clip người dùng đã chọn chỉ là gợi ý, không phải danh sách đầy đủ. |
| B · Bản thử ngoại tuyến | Dùng cùng đoạn so sánh bóng đơn thuần, bóng + pose, bóng + pose + âm thanh. Thử thêm pose + âm thanh khi bóng bị che. Chưa cần UI. | MP4 ghép thử, JSON mốc, bảng số pha sót, pha giả, lỗi cắt đầu/đuôi, thời gian chạy và bộ nhớ. |
| C · Hoàn thiện biên | Sửa lỗi trên bộ phát triển, chạy trọn trận. Chốt ngưỡng rồi kiểm tra trên trận khác, tách theo trận thay vì chia ngẫu nhiên các frame. | Báo cáo riêng cho từng góc máy, kiểm tra toàn bộ khoảng đổi sân và giao ngắn. |
| D · Tối ưu | Thử quét rẻ bằng pose + chuyển động + audio rồi chạy BallTrack ở vùng nghi có bóng, có đệm và quét bù. So với bản chạy toàn trận trước khi chọn mặc định. | So sánh số pha giữ được với chi phí xử lý. Chia đoạn 30–60 giây có chồng lấn, duy trì trạng thái, bỏ trùng, lưu tiến độ để tiếp tục khi gián đoạn. |
| E · Tích hợp | Thêm màn hình Auto Rally, tiến độ, Cancel, Resume, tạo project mới và tự render. | Từ một lần bấm đến file MP4 và project mở lại được. Không thay đổi các chỉnh sửa có sẵn. |

**Các trận dự kiến.** Chạy thử đầu tiên trên QVinh từ 01:32. Bổ sung `1024_HoangGia_1-3.MP4` (ngang, 20 phút 25 giây) và `1202_Loi_3-1(2).MP4` (xéo, 21 phút 30 giây). Dành `0922_QuocHung_0-3.MP4` và `1214_TrongNghia_2-3.MP4` để kiểm tra độc lập. Kiểm tra lại góc và độ cố định trước khi chốt bộ thử. Mục tiêu ban đầu ít nhất 50 pha mỗi kiểu góc trên tập kiểm tra, bổ sung trận nếu thiếu. Gắn nhãn chuẩn chỉ là công việc phát triển, không yêu cầu người dùng gắn nhãn cho trận mới.

**Mục tiêu thử nghiệm, chưa phải kết quả.** Ghép một-một pha dự đoán với pha thật khi phần thời gian giao nhau chia cho hợp ít nhất 0,5. Đếm riêng lỗi gộp, tách và giao ngắn. Báo cả số lượng và tỷ lệ cho từng góc.

- Giữ ít nhất 98% số pha thật. Ít nhất 97% số đoạn xuất là pha thật.
- Ít nhất 95% pha ghép đúng giữ trọn từ đầu động tác giao đến khi thấy kết quả. Đếm riêng cú giao bị mất và đuôi bị cắt sớm. Báo sai lệch biên trung vị và phân vị 95.
- Loại tối thiểu 98% tổng thời lượng ngoài pha sau khi trừ phần đệm cho phép. Kiểm tra riêng thời lượng lượm bóng và đổi sân còn sót, mục tiêu bằng 0.
- Kiểm tra file có vài phút đầu trống người và khởi động như thi đấu thật. Yêu cầu không lọt hình hoặc âm thanh trước mốc, giữ cú giao đầu, tự bắt lại pha đầu sau mỗi lần đổi sân, giữ trọn pha cuối, bỏ thời gian thu dọn. Tua khung vẽ bàn sang sau cú giao không được làm mất pha đầu. Chạy thử cả khi bỏ qua chọn người và khi tắt hoàn toàn Video Studio V3.
- Kiểm tra ở chế độ không audio, góc xéo bị che, pha qua ranh giới chia đoạn, hủy và chạy tiếp, nguồn 50 và 59,94 fps. Theo dõi thời gian xử lý, RAM và VRAM. Không suy rộng số đo clip ngắn thành cam kết thời gian full match.

## 6. Điểm tích hợp trong repo

- `tracking/worker.py` và `tracking/trajectory.py` cung cấp dữ liệu bóng. Tách phân tích người, âm thanh và logic cắt thành các module độc lập. Dùng phiên bản model và cấu hình vùng để xác định cache. Không chạy lại detector chỉ vì thay đổi đệm.
- `backend/main.py` nhận yêu cầu Auto Rally và tạo job. Lưu mốc game 1, khung vẽ, Area, bốn góc bàn và hai vùng người chơi tùy chọn theo nguồn. Tách phần dựng dùng chung với `/api/render` để backend tự động tiếp tục sau phân tích ngay cả khi đóng tab. Khi chạy tiếp, kiểm tra lại source và cấu hình. Nếu đổi mốc bắt đầu, tính lại danh sách pha và loại mọi kết quả trước mốc mới.
- `frontend/app.js` và `frontend/index.html` hiển thị kết quả theo cấu trúc clips hiện tại, đưa cả danh sách vào một lần. Hỗ trợ sửa I/O thủ công sau khi đã xuất. Dữ liệu phân tích nguồn độc lập với vệt và tốc độ hiển thị trên event.
- `backend/render.py` ghép theo thứ tự thời gian và giữ tiếng gốc. Tắt slow motion và intro cho bản tự động. Kiểm tra đồng bộ âm thanh tại các điểm cắt.

## Tài liệu tham khảo

[YOLO Pose](https://docs.ultralytics.com/tasks/pose/) cung cấp mô hình có sẵn để thử trên hai người chơi. [Nghiên cứu về mốc bắt đầu rally](https://www.jstage.jst.go.jp/article/ieejeiss/142/2/142_170/_article/-char/en) phân tích tư thế người giao. [TTLab](https://github.com/EtwasJonas/TTLab) mô tả phối hợp chuyển động, âm thanh và tracking. Đây là các hướng tham khảo, không phải kết quả đo trên video của dự án.
