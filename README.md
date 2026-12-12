# VideoChannel Studio

Ứng dụng Windows tiếng Việt cho người quản lý nhiều kênh video. Bản 1.7.0 dùng Python/PySide6 và FFmpeg, có Google Filipino/Tagalog online cho thị trường Philippines cùng giọng Việt offline. Không yêu cầu đăng nhập hoặc kết nối Shopee.

[Tải bản Windows mới nhất](https://github.com/TDUmii/VideoChannelStudio/releases/latest) · [Mã nguồn](https://github.com/TDUmii/VideoChannelStudio) · [Lịch sử phát hành](https://github.com/TDUmii/VideoChannelStudio/releases)

## Cập nhật ứng dụng

Đang dùng bản portable đầy đủ 1.6.0, hãy đóng app và giải nén thư mục VideoChannelStudio trong gói **Update-from-1.6.0.zip** chồng lên thư mục cùng tên. Giữ các tệp còn lại cạnh EXE. Máy mới dùng gói đầy đủ.

Mở trang **Tải bản Windows mới nhất**, tải tệp `Windows-Portable.zip` rồi giải nén vào một thư mục mới. Đóng bản cũ và mở EXE trong thư mục vừa giải nén. Giữ toàn bộ `_internal` và `speech_runtime` đi kèm. Hồ sơ mặc định nằm trong `%LOCALAPPDATA%/VideoChannelStudio`, nên dùng bản mới với cùng profile sẽ giữ thư viện, kênh và lịch sử. Sao lưu `studio.db` trước khi nâng cấp hoặc hạ phiên bản. Ứng dụng hiện chưa tự tải hoặc tự cài bản cập nhật.

Nếu làm việc với mã nguồn, clone repo một lần rồi dùng `git pull --ff-only` để nhận thay đổi tiếp theo. Các bản phát hành được gắn tag theo phiên bản.

```powershell
git clone https://github.com/TDUmii/VideoChannelStudio.git
cd VideoChannelStudio
python -m pip install -r requirements.txt
```

Repo chỉ chứa mã, icon, tài liệu và kiểm thử bằng dữ liệu tổng hợp. Video, âm thanh của người dùng, profile, lịch sử, báo cáo cục bộ và mô hình/runtime lớn không được đưa vào Git. Bản portable trong Releases chứa runtime offline, không chứa video hay dữ liệu kênh.

## Mở bản portable

Giải nén toàn bộ `release/VideoChannelStudio-1.7.0-Windows-Portable.zip`, mở `VideoChannelStudio/VideoChannelStudio.exe`. Giữ cả `_internal` và `speech_runtime` cạnh EXE. Máy dùng bản portable không cần cài Python hoặc FFmpeg. Bản chạy tại máy phát triển nằm ở `release/1.7.0/VideoChannelStudio/VideoChannelStudio.exe`; các bản trước được giữ riêng. Hướng dẫn sử dụng chi tiết nằm trong `HUONG_DAN.html`.

## Kiểm tra nội dung và dựng hai kênh

1. Chọn video trong **Thư viện**. App tìm thông tin sản phẩm trong **tên-video.json** hoặc **tên-video.mp4.json** ngay cạnh tệp. Nếu thiếu, bấm **Sản phẩm** để nhập tên và thông tin đã kiểm chứng. Tên nhập tay áp dụng cho toàn bộ lượt kế tiếp, sau đó tự xóa. Để trống khi mỗi tệp có một sản phẩm khác.
2. Bấm **Tự động dựng** cho tối đa 100 nguồn. **Tự chọn theo nội dung** dùng lời giới thiệu mới khi có sản phẩm và lời nguồn trống hoặc được nhận diện là lệch chủ đề. Muốn giữ bản dịch của lời nguồn, chọn **Giữ ý lời nguồn**. Hai lựa chọn còn lại soạn câu hỏi chọn mua hoặc kiểm tra thực tế. Gợi ý dùng mẫu câu theo nhóm sản phẩm, chỉ dùng thông tin đã xác nhận để chọn nội dung phù hợp. Không tự xác nhận thông số, hiệu quả hoặc trải nghiệm.
3. Hoặc chọn **Dựng 2 kênh** cho 1–50 nguồn. Chỉ định kênh hướng dẫn và kênh kiểm tra thực tế. Với cùng nguồn và thiết lập nhận lời, tác vụ kế tiếp có thể dùng lại kết quả nhận lời. App tạo hai bản chờ duyệt và giữ riêng kênh đích của mỗi bản. Hai bản vẫn dùng chung cảnh nguồn cho đến khi bạn thay cảnh hoặc cắt đoạn. Nếu thiếu tên sản phẩm hoặc chưa có giọng mới, bổ sung thông tin và dựng lại trước khi xuất hai kênh.
4. Vào **Dựng tự động → Kiểm tra sản phẩm và cảnh**. Đối chiếu bảng ảnh nguồn và bản dựng, tên mặt hàng, lời đang phát, thời điểm gần đứng hình và các video tương tự trong lịch sử cục bộ. Dùng **Kịch bản** để đổi sản phẩm hoặc kênh, chọn khoảng hình cần giữ, đọc gợi ý và dựng lại. Nếu cắt hình, lời vẫn dựa trên cả tệp. Sửa lời theo đoạn đã chọn. Dùng **Dựng phiên bản** khi cần ghép thêm cảnh quay. Không mô tả kết quả thử khi chưa có hình thực tế.
5. Mặc định **Giữ thời lượng, không lặp hình**. Nếu gợi ý quá dài, app có thể bỏ nguyên câu cuối của gợi ý tự soạn. Bản bạn nhập và bản dịch được giữ để sửa, không âm thầm cắt câu. Chọn **Thêm thẻ chữ nếu lời dài** để nối tối đa 30 giây chữ theo nhịp đọc. Tùy chọn nối khung cuối cũ chỉ dành cho Filipino và phải chọn riêng. Phụ đề trong khung chữ dùng khoảng nghỉ ước tính, cần duyệt nhịp đọc.
6. Lọc theo cảnh trùng, lời lệch, thiếu sản phẩm, cảnh cần xác minh hoặc bản đã duyệt. Kiểm tra nguồn âm thanh, hình ảnh, tên hàng, phân loại, lời đọc và thông số trên từng dòng. Khi xuất, bản đã chỉ định kênh dùng chính kênh đó. Các bản chưa gán dùng **Kênh mặc định**. MP4 được sao chép từ đúng bản đã xem.

TinyCLIP chạy trên CPU với các nhóm hình ảnh cố định. Ảnh lấy mẫu không chứng minh đúng mã hàng hoặc phụ kiện nhỏ. So khớp lời dùng từ khóa Việt, Anh và Filipino. Lịch sử đối chiếu nguồn và bản dựng cục bộ, gồm video từng xuất còn lưu trong hồ sơ. Với bản cũ thiếu dữ liệu, mỗi lượt phân tích thêm tối đa 8 tệp trong khoảng 12 giây và nêu số lượng chưa kiểm tra. Nhãn tương tự, ít chuyển động và thiếu bằng chứng đều cần người dùng xem lại. Ứng dụng không đăng video, không đọc điểm tài khoản và không dự báo kết quả kiểm duyệt.

## Âm thanh cho Philippines

Mặc định của lượt dựng mới là **Philippines - Google Filipino**. Nhận lời và xử lý video vẫn chạy trên máy; Google nhận **văn bản** để dịch sang Filipino/Tagalog và tạo giọng. Tính năng này cần Internet. Đây là giọng Google Translate TTS, không phải cấu hình tài khoản Google Cloud hay giọng sao chép người trong nguồn. Nếu dịch vụ không sẵn sàng, app báo rõ; bản giữ tiếng nguồn không được gắn nhãn là giọng Filipino.

- **Ngôn ngữ nguồn** cho biết tiếng trong video: Tự nhận, Tiếng Việt, Filipino/Tagalog hoặc Tiếng Anh. Đây không phải ngôn ngữ đích. Lượt Philippines tạo bản dịch và lời đọc Filipino/Tagalog; chọn **Việt Nam - giọng Việt offline** để dùng quy trình tiếng Việt.
- Trong **Dựng tự động**, chọn **Xem bản chép nguồn để đối chiếu bản dịch**. Nguồn được giữ riêng, ô **Bản dịch Filipino / Tagalog** sửa được. **Tạo lại bản xem trước** đọc bản Filipino đã sửa, không dịch lại nó từ đầu.
- Mỗi bản Philippines phải được đối chiếu bản dịch, lời đọc và nội dung trước khi xuất, kể cả trường hợp đang giữ tiếng nguồn. Thay preview hoặc sửa bản dịch làm dấu kiểm cũ mất hiệu lực. Những bản tiếng Việt đã có giữ đúng thị trường của chúng.
- Lượt dựng mới giữ thời lượng mặc định. Có thể chọn thêm thẻ chữ khi lời dài. Nếu lời không vừa, kiểm tra cảnh báo và sửa lời trước khi xuất.
- Trong **Chỉnh sửa video** thủ công, chọn Google Filipino, chép lời, sửa phần nguồn rồi bấm **Dịch nguồn sang Filipino**. Đọc/sửa bản dịch trước khi bấm **Tạo giọng AI**. Có thể nhập trực tiếp kịch bản Filipino đã kiểm tra. Văn bản từ giọng Việt cũ không tự được coi là kịch bản Filipino.

Tên sản phẩm, giá, đơn vị tiền, con số, phủ định và tên riêng cần được kiểm tra. Dịch máy và phát âm Google không chứng minh nội dung đúng từng từ. Nguồn và bản dịch của từng video được lưu riêng trong profile; không có thao tác duyệt tất cả tự động.

## Nhận lời cho tiếng nhỏ và nhiễu

Mặc định **Chính xác hơn** dùng Whisper large-v3-turbo Q5_0 đi kèm. **Nhanh** dùng mô hình base khi cần xử lý nhẹ hơn. Bật **Tự cân âm / lọc nhiễu** để app tạo riêng một bản âm thanh nhận lời: lọc nhiễu nhẹ, tăng âm có giới hạn và chống quá đỉnh. Tệp nguồn không bị thay đổi. Có thể chọn ngôn ngữ nguồn **Tự nhận**, **Tiếng Việt**, **Filipino/Tagalog** hoặc **Tiếng Anh**.

Các thiết lập trong Thư viện và menu **Nhận lời** của trang tự động được đồng bộ. Chúng áp dụng cho lượt dựng mới hoặc **Dựng lại theo thiết lập**. Nếu thiếu mô hình chính xác, app báo cần bộ runtime đầy đủ; không âm thầm dùng base rồi gắn nhãn chính xác hơn. Trong từng bản, app hiển thị mức âm trước/sau thực tế và nút **Nghe tiếng đã xử lý** khi có WAV để đối chiếu với nguồn. Mức dBFS là độ lớn âm thanh, không phải xác suất nhận đúng lời.

## Tự động dựng và xuất hàng loạt

1. Thêm video vào **Thư viện**, chọn một hoặc nhiều dòng bằng Ctrl/Shift hoặc Ctrl+A, rồi bấm **Tự động dựng** một lần.
2. App phân tích từng nguồn, chọn bố cục dọc, nền mờ hoặc khung chữ, dựng lời và thêm nền âm thanh nhẹ tạo tại máy. Bản có lời sản phẩm mới được đặt phụ đề theo từng đoạn ngắn.
3. Mở **Dựng tự động** để chọn từng dòng, bấm **Phát** nghe và xem kết quả. **Xem nguồn** và **Xem bản dựng** cho phép đối chiếu. Bản dựng chỉ ở vùng xem trước, chưa trở thành bản xuất chính thức.
4. Kiểm tra lời đọc. Nếu cần, sửa ô văn bản của đúng video rồi bấm **Tạo lại bản xem trước**. Mỗi nguồn có kịch bản riêng, không dùng lời của video đầu tiên cho cả nhóm. Dấu **Đã kiểm tra lời đọc và nội dung** chỉ có hiệu lực cho đúng phiên bản xem trước; sửa hoặc dựng lại sẽ yêu cầu kiểm tra lại.
5. Chọn kênh, chọn nhiều dòng và bấm **Xuất bản đã chọn**, hoặc bấm **Xuất bản sẵn sàng đang hiện**. Các bản có giọng AI và mọi bản Philippines phải được kiểm tra trước. Bản đang sửa lời hoặc đang dựng chưa được xuất. Tệp xuất dùng đúng hình và tiếng của bản xem trước đã chọn.

Nhận lời không bảo đảm đúng mọi câu. Khi nguồn không có lời rõ, âm nhỏ, bản nhận lời không phù hợp hoặc giọng mới không thể ghép vừa an toàn, app giữ tiếng nguồn và hiện lý do để tránh tự thêm lời sai. Bạn vẫn có thể nhập lời đúng rồi tạo lại. Chế độ tự động không chứng nhận độ chính xác của nội dung hoặc kết quả xét duyệt nền tảng. Hãy kiểm tra tên, con số và từ phủ định trước khi duyệt giọng AI.

Dùng ô tìm kiếm và bộ lọc trạng thái để tập trung vào phần cần làm. Dòng thống kê đếm bản đang chờ/chạy, sẵn sàng, cần kiểm tra lời, lỗi/hủy và đã xuất. Trong menu **Tác vụ hàng loạt**:

- **Chọn bản chưa xuất đang hiện** chọn các dòng phù hợp với bộ lọc.
- **Dựng lại theo thiết lập** áp dụng mô hình, cân âm/lọc nhiễu và ngôn ngữ đang chọn; giữ lời đã sửa riêng của mỗi video. Phần lời đang sửa cần tạo lại trước.
- **Thử lại bản lỗi** và **Dừng các bản chờ / đang chạy** dùng các dòng đã chọn; nếu chưa chọn, dùng các bản phù hợp đang hiện.
- **Bỏ khỏi danh sách** bỏ dòng, giữ tệp nguồn và tệp xem trước trên máy.

Các thao tác này không tác động video bị ẩn bởi tìm kiếm/bộ lọc. Thử lại và dựng lại nhận tối đa 100 bản mỗi lượt; khi còn bản chưa xếp, thông báo ghi rõ số còn lại để bạn xử lý lượt tiếp. Xuất các bản sẵn sàng đang hiện bỏ qua video đã xuất. Dùng **Trước / Tiếp** hoặc **Alt+Left / Alt+Right** để kiểm tra lần lượt; việc chuyển dòng không đánh dấu đã duyệt.

Mỗi lượt chọn tối đa 100 video. Các bản xem trước nằm dưới thư mục profile `auto_previews` (mặc định `%LOCALAPPDATA%/VideoChannelStudio/auto_previews`); trạng thái được giữ để mở lại. Tiến độ, lỗi và hủy tác vụ nằm ở **Hàng đợi**. Mỗi video được xử lý độc lập; một nguồn lỗi không làm đổi lời của nguồn khác.

## Chỉnh sửa thủ công trong ba bước

Thêm video vào **Thư viện**, chọn video rồi bấm **Chỉnh sửa video**. Chọn kênh nhận bản xuất, sau đó dùng ba thẻ:

1. **Hình ảnh**: chọn hình đầy đủ trên nền mờ, giữ hình gốc hoặc khung tiêu đề/chú thích. Mặc định là nền mờ và chất lượng cao. Phần hình chính vẫn đầy đủ, không tự đảo cảnh hoặc cắt mất nội dung. Tiêu đề và chú thích là tùy chọn.
2. **Âm thanh**: giữ tiếng nguồn, thêm nhạc/hiệu ứng hoặc tạo lời đọc AI. Bấm **Chép lời từ video**, đọc và sửa bản nháp rồi bấm **Tạo giọng AI**. Dùng **Nghe thử** trước khi ghép. Có thể nhập kịch bản thủ công hoặc chọn tệp giọng đã có.
3. **Xuất**: mặc định giữ kích thước và nhịp hình nguồn. Chỉ nhập mốc cắt khi cần. Bấm **Chỉnh sửa và xuất**, theo dõi hàng đợi và mở bản xuất để kiểm tra.

Khi bật **Dùng giọng đọc này thay tiếng gốc**, âm lượng **toàn bộ** tiếng nguồn mặc định về 0, gồm cả giọng, nhạc và hiệu ứng trong nguồn. Đây không phải tách riêng giọng hát/lời nói. Bạn có thể tăng lại âm lượng tiếng gốc hoặc thêm nhạc riêng. Tối đa tám tệp nhạc/hiệu ứng có thể được trộn với âm lượng, thời điểm bắt đầu, lặp và tăng/giảm dần riêng. Chế độ giữ nhịp giọng báo lỗi nếu lời dài hơn video; chế độ vừa thời lượng có thể đổi nhịp đọc.

Trong luồng **Chỉnh sửa video** thủ công, khi chọn nhiều nguồn, chép lời lấy từ video đầu tiên và cấu hình giọng/nhạc được dùng chung cho lượt xuất. Nếu mỗi video có lời khác nhau, chọn từng video để sửa và tạo giọng tương ứng. Bản chép lời có thể nghe sai, bỏ sót hoặc thêm từ, đặc biệt khi có nhạc hoặc tiếng ồn. Văn bản trong ô chỉnh sửa là nội dung sẽ được dùng để tạo giọng.

## Chức năng

- Thư viện nhiều video, kéo thả tệp hoặc thư mục, xem trước và thông tin codec.
- Chế độ **Tự động dựng** tạo bản xem trước riêng cho từng nguồn, sửa/duyệt từng lời và xuất chọn nhiều bản hoặc tất cả bản sẵn sàng.
- Luồng **Chỉnh sửa video** thủ công gồm ba thẻ Hình ảnh, Âm thanh, Xuất. Các công cụ phân tích, làm sạch và xuất theo hồ sơ được gom trong **Công cụ khác**. Icon của nút, thanh điều hướng và ứng dụng dùng hình vẽ Qt, kèm nhãn tiếng Việt.
- Bố cục hình đầy đủ trên nền mờ chỉ làm mờ phần nền lấp khoảng trống; khung tiêu đề/chú thích và giữ hình gốc vẫn có sẵn. Chất lượng cao ưu tiên giữ chi tiết, không phải mã hóa không mất dữ liệu.
- Chép lời offline thành văn bản sửa được và SRT; tạo giọng AI tiếng Việt tiêu chuẩn, nghe thử rồi dùng làm lời đọc. Không sao chép giọng của người trong nguồn.
- Trộn tối đa tám tệp nhạc/hiệu ứng, điều chỉnh âm lượng tiếng nguồn và giọng mới, thời điểm bắt đầu, lặp và fade.
- Phân tích metadata, hash, box MP4, vùng hex, cấu hình codec, frame/keyframe và giải mã sâu.
- Làm sạch metadata tùy chọn; SEI chỉ được bỏ khi xác nhận loại user-data H.264 phù hợp; xác minh hash giải mã trước/sau.
- So sánh hash tệp, hash giải mã, ảnh mẫu, dHash, tương quan ảnh/tiếng, độ lệch thời gian và SSIM/PSNR tùy chọn qua API.
- Dựng nhiều cảnh có cắt/nối, lời dẫn hoặc âm thanh thay thế, tiêu đề tiếng Việt, phụ đề và cấu hình xuất cho từng kênh.
- Hàng đợi chạy tuần tự, tiến độ, hủy tác vụ, lịch sử, ghi chú sau đăng và sổ điểm do người dùng nhập.
- Xuất từng video cho nhiều hồ sơ kênh trong một lượt, cắt đầu/cuối, mẫu tiêu đề `{name}` và `{channel}`, kiểm tra toàn bộ kế hoạch trước khi xếp hàng.
- Tự nhập bản xuất vào thư viện, tùy chọn tự đối chiếu với nguồn. Có nút nhập bản xuất từ lịch sử.
- Thử lại tác vụ lỗi hoặc bị hủy, kể cả sau khi khởi động lại, với cấu hình đã lưu của tác vụ mới từ bản 1.1.

Không có điểm dự đoán Shopee hoặc chức năng tự đăng. Các phép đo mô tả dữ liệu và điều kiện kiểm tra của chính chúng. Điểm kênh và kết quả sau đăng do người dùng ghi nhận, không đồng bộ tài khoản.

## Chạy mã nguồn

Máy cần Python 3.11+, các thư viện trong `requirements.txt` và FFmpeg/FFprobe trong PATH hoặc `VCS_FFMPEG`, `VCS_FFPROBE`.

Chép lời cần FFmpeg có bộ lọc `whisper` và mô hình trong `speech_runtime`. Tạo giọng dùng helper Piper riêng, không nạp framework học máy vào giao diện. Bản portable đầy đủ mang theo runtime; khi chạy mã nguồn có thể đặt `VCS_SPEECH_RUNTIME` tới thư mục bộ giọng.

```powershell
python app.py
python app.py "D:\Videos\video.mp4"
python app.py --data-dir "D:\VCS-Test-Profile"
python app.py --diagnose "D:\VCS-diagnostics.json"
```

Cơ sở dữ liệu mặc định ở `%LOCALAPPDATA%/VideoChannelStudio/studio.db`; có thể đổi profile bằng `VCS_DATA_DIR` hoặc `--data-dir`. Thư mục xuất chọn trong Cài đặt. Tệp nguồn giữ nguyên; mỗi tác vụ tạo một thư mục riêng có thời gian và mã ngẫu nhiên.

## Kiểm tra và đóng gói

```powershell
python store.py
python test_store.py
python test_worker.py
python test_text_layout.py
python test_engine.py
python test_audio_mix.py
python test_similarity.py
python test_controller.py
python test_ui_speech.py
python test_auto_ui.py
python test_auto_controller.py
python -m unittest test_speech -v
python test_autoedit.py
powershell -NoProfile -File build.ps1
```

Các kiểm tra tạo video/âm thanh tổng hợp và profile riêng. Kiểm thử media cần FFmpeg/FFprobe; kiểm thử nhận lời và giọng cần bộ runtime tương ứng. CI trên GitHub kiểm tra ranh giới mã public, cú pháp, dữ liệu cục bộ và vòng đời worker; CI này không thay cho bài thử ASR/TTS hoặc EXE đầy đủ.

`build.ps1` tạo thư mục portable kèm bộ công cụ, tài liệu và thông tin giấy phép. `package_release.py` tạo manifest SHA-256, ZIP và kiểm tra lại nội dung archive. Build không đưa video hoặc dữ liệu kênh vào bản phân phối.

Bộ offline gồm nhận lời FFmpeg whisper.cpp với Whisper large-v3-turbo Q5_0 cho chế độ Chính xác hơn, base đa ngôn ngữ cho chế độ Nhanh và Silero VAD, cùng Piper 1.9.0 chạy CPU với giọng **Tiếng Việt - VAIS1000 (offline)**, 22.050 Hz. Mô hình, model card và giấy phép được giữ trong `speech_runtime`; thông tin ghi công có trong báo cáo tạo giọng và thư mục `speech_runtime/licenses`. Tài nguyên được chuẩn bị một lần trong quá trình tạo bản phát hành, có kiểm tra SHA-256. Ứng dụng không tự tải mô hình hoặc gửi video lên mạng. Chế độ Việt Nam chạy offline; chế độ Philippines gửi văn bản cần dịch/đọc tới Google. Nếu thiếu runtime, các nút chép lời/tạo giọng báo chưa sẵn sàng; chọn lại bản portable đầy đủ.

Bản EXE được kiểm thử bằng profile riêng và bộ công cụ đi kèm trước khi phát hành. Trường hợp đóng app lúc worker vừa hoàn tất được kiểm tra riêng để giữ đúng lịch sử và trạng thái. SHA-256 của các tệp phát hành nằm trong `SHA256SUMS.txt` của từng Release.

Để dựng bộ giọng từ mã nguồn, cài thêm `requirements-speech-build.txt`, chạy `python runtime_download.py` rồi `speech_runtime/build_helper.ps1`. Script tải tài nguyên trực tiếp từ nguồn upstream và kiểm tra hash mô hình; cần Internet trong bước chuẩn bị này. Sau đó dùng `build.ps1`. FFmpeg cần có bộ lọc `whisper`, `libx264` và các bộ lọc dựng của ứng dụng. Bản 1.7.0 đã được kiểm thử với FFmpeg/FFprobe 9.0 full build. Có thể dùng lại thư mục `speech_runtime` từ bản portable cùng phiên bản để chạy mã nguồn.

Trước khi commit hoặc phát hành, chạy `python check_public.py` sau khi stage các tệp dự định đưa lên Git. Tạo source ZIP từ `git archive`, để chỉ đóng gói các tệp đã theo dõi; không nén cả thư mục làm việc. Giấy phép và nguồn của các thành phần đi kèm được liệt kê trong `THIRD_PARTY_NOTICES.txt` và `speech_runtime/THIRD_PARTY_NOTICES.txt`; các thành phần giữ giấy phép riêng, không áp dụng chung một giấy phép cho toàn bộ gói.

## Giới hạn bản 1.7

Phân tích sâu, làm sạch và dựng giới hạn tối đa 30 phút. Làm sạch hỗ trợ một luồng hình và tối đa một luồng tiếng, không âm thầm bỏ track phụ. Đối chiếu ảnh/tiếng lấy mẫu trong tối đa 120 giây đầu, còn tùy chọn hash giải mã kiểm tra toàn bộ luồng. Chỉ số ảnh/tiếng cục bộ không thay thế quyết định của nền tảng. Không chứng minh có hay không có watermark vô hình.

Xuất theo hồ sơ tạo một video riêng cho mỗi cặp nguồn/kênh, tối đa 200 tác vụ trong một lượt; không lấy danh sách cảnh cũ của hồ sơ để thay thế nguồn mới. Hồ sơ giống nhau có thể tạo ra nội dung giống nhau. Bản dựng HDR bị từ chối khi chưa có quy trình tone-map được xác minh. Tác vụ cũ từ 1.0 không có cấu hình lưu đầy đủ cần được tạo lại thay vì thử lại tự động.

Chép lời hỗ trợ video tối đa 30 phút; kịch bản tạo giọng tối đa 5.000 ký tự. Giọng AI tiêu chuẩn có thể phát âm và dài ngắn khác lời gốc. Luôn đọc lại văn bản và nghe giọng trước khi xuất; chức năng không bảo đảm chép đúng toàn bộ lời hoặc giữ chính xác ngữ điệu.

**Chỉnh sửa video** tạo bản chỉnh sửa có thể kiểm chứng, không chứng nhận video sẽ tránh trừ điểm. Các bước thay bố cục, thêm chữ hoặc trộn âm thanh tạo bản mã hóa lại; giữ kích thước/FPS và chọn chất lượng cao không đồng nghĩa chất lượng hoàn toàn giống nguồn. Việc sửa chỉ metadata hoặc chỉ hình thức không xác nhận mức nguyên gốc theo nền tảng. Bỏ SEI sau render chỉ áp dụng với thông điệp được kiểm tra và phải giữ nguyên dữ liệu giải mã qua riêng bước remux.
