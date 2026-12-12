BỘ NHẬN LỜI VÀ GIỌNG AI OFFLINE - VIDEOCHANNEL STUDIO 1.7

Giữ nguyên thư mục speech_runtime cạnh VideoChannelStudio.exe.
Cần cả piper/PiperVoice.exe, piper/_internal, models, voices và licenses.
Không cần cài Python, ONNX Runtime hay tải mô hình khi sử dụng bản đóng gói.
Thành phần offline dùng CPU và không gửi video hoặc âm thanh nguồn lên máy chủ.
Tùy chọn Philippines trong app 1.7 gửi văn bản tới Google để dịch/tạo giọng
Filipino online; đây là nhánh riêng, không phải giọng trong bộ Piper offline.

Quy trình sử dụng
1. Chọn video rồi nhận lời để có bản nháp.
2. Đọc và sửa lại đầy đủ kịch bản. Nhận lời có thể sai từ, bỏ sót, hoặc tạo
   từ không có thật khi giọng nhỏ, lẫn nhạc hay nhiều tạp âm. Chế độ Chính xác
   dùng mô hình lớn hơn và tự tăng âm/lọc nhiễu nhẹ, vẫn cần kiểm tra tên riêng,
   con số và từ phủ định trước khi thay giọng.
3. Chọn giọng tiếng Việt VAIS1000. Giao diện dùng tốc độ bình thường 1,0.
4. Tạo giọng rồi nghe lại WAV trước khi thay âm thanh trong video.
5. Khi ghép thay giọng, kiểm tra độ dài và nội dung khớp video. Đổi giọng
   không tự sửa được lời nhận nhầm và không bảo đảm xét duyệt Shopee.

Nhận lời: OpenAI Whisper large-v3-turbo Q5_0 (Chính xác, mặc định) hoặc base
(Nhanh), cùng Silero VAD, chạy bằng bộ lọc whisper của FFmpeg 9 trên CPU.
Hỗ trợ vi/en/auto, tối đa 30 phút/tệp. Chế độ Chính xác cần mô hình khoảng
574 MB, chậm hơn nhưng nhận rõ hơn trong bài thử thực tế này. Không âm thầm
đổi sang base khi người dùng đã chọn Chính xác nhưng thiếu mô hình.
Trước ASR có highpass 70 Hz, lowpass 7600 Hz, giảm nhiễu nhẹ 6 dB, tăng âm
theo mức RMS (giới hạn +24 dB), cân âm động nhẹ và chặn đỉnh. Bộ lọc không
ghi đè nguồn. WAV gốc trích xuất và WAV đã xử lý được giữ cạnh bản chép lời
để nghe đối chiếu; báo cáo ghi thông số trước/sau và bộ lọc đã dùng.
Tệp im lặng được bỏ qua trước tăng âm, trả bản nháp trống. Tăng âm không
phục hồi được từ đã mất hoặc chứng minh mô hình nghe đúng mọi câu.
Giọng đọc: Piper 1.9.0 / ONNX Runtime CPU, VAIS1000 medium, 22050 Hz,
mono PCM 16 bit. Đây là một giọng AI tiêu chuẩn, không sao chép giọng
người nói trong video. Giao diện giới hạn kịch bản 5.000 ký tự mỗi lần.
API mức thấp hỗ trợ tối đa 20.000 ký tự, tùy chọn speed từ 0,75 đến 1,35;
đây là tùy chọn cho mã gọi API, chưa có nút chỉnh tốc độ trong giao diện.

Tệp nguồn luôn được mở để đọc; nhận lời so sánh SHA-256 trước và sau.
Đầu ra nằm trong thư mục mới, gồm TXT/SRT hoặc WAV, và báo cáo JSON/HTML.
Bạn có thể hủy tác vụ đang chạy; âm thanh WAV tạm chưa hoàn thành được dọn.

Thiết lập để phát triển / dựng lại
- Chạy python runtime_download.py ở thư mục dự án. Công cụ tải HTTPS trực
  tiếp, kiểm tra hash các mô hình và wheel; giữ nguồn và hash trong manifest.
- Cần Python 3.11 x64, ONNX Runtime, NumPy và PyInstaller để dựng helper.
- Chạy speech_runtime/build_helper.ps1. Mã helper nằm trong cùng thư mục.
- Đóng gói chỉ piper, models, voices, licenses và các tệp tài liệu/mã helper
  ở gốc speech_runtime. Không cần vendor, downloads hoặc .build.
- Môi trường VCS_SPEECH_RUNTIME có thể chỉ định thư mục runtime khác.
- Nếu Windows hoặc phần mềm bảo vệ chặn runtime, giữ nguyên thiết lập bảo
  vệ và kiểm tra với người quản trị; ứng dụng không tự bỏ chặn hay đổi bảo vệ.

Xem THIRD_PARTY_NOTICES.txt và các văn bản trong licenses để biết nguồn,
giấy phép, nguồn tương ứng GPL và ghi công dữ liệu/giọng đọc.

TinyCLIP chạy CPU để gợi ý nhóm vật thể cục bộ. Giữ models/tinyclip-int8.onnx và giấy phép licenses/TINYCLIP_MIT.txt.
