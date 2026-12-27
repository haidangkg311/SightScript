# SightScript

**Dạy máy tính bằng hình ảnh. Dựng thành hàm. Không cần viết code.**

[English](README.md)

SightScript là ứng dụng cho Windows. Bạn chọn một cửa sổ, khoanh những chỗ cần dùng và cho biết mỗi khoanh để làm gì: bấm, đọc số, hay nhận diện. Bạn nối các phần đó thành hàm trên sơ đồ, gọi hàm từ chương trình chính rồi bấm chạy. App không biết trước gì về phần mềm nào; mọi thứ nó làm đều do bạn dựng.

![Một hàm trên sơ đồ](docs/screenshots/teach_board_vi.png)

App so ảnh với những ảnh bạn đã khoanh và đọc chữ ngay trên máy bạn. App không huấn luyện mô hình AI và không gửi gì ra ngoài.

## Có gì bên trong

- **Hàm như trong lập trình**: đầu vào, đầu ra, biến riêng, vòng lặp, điều kiện như `$a > 1 && $b < 2`, hàm gọi hàm, và hàm canh tự chen vào khi có thứ hiện ra.
- **Bảng như Excel**: biến `$lua`, ô `@B2`, component `$farm[$id].lua`, hằng số `$90`, chép dán qua lại với Excel.
- **Lỗi để dạy tiếp**: không tìm thấy thứ gì thì ảnh được giữ lại, bạn dạy phần còn thiếu ngay trên ảnh đó.
- **Chạy phía sau cửa sổ khác**: cửa sổ bị che vẫn đọc được, và chỉ hiện lên trong lúc bấm.
- **Bạn luôn kiểm soát**: chỉ chạy khi bạn bấm, hỏi trước những nút bạn đánh dấu là tốn kém, và có nút dừng khẩn cấp.
- Tiếng Việt và tiếng Anh, giao diện tối và sáng.

## Tình trạng

Đây là bản sớm, 0.1.0. Kiểm tra tự động dùng một phần mềm giả lập, nên hãy thử từng bước mỗi hàm với phần mềm của bạn. Nên đọc thêm [các hạn chế](docs/limitations.md).

**Tự động bấm có thể trái quy định của phần mềm hoặc dịch vụ, và có thể làm bạn mất tài khoản.** Hãy xem quy định trước và chỉ dùng ở nơi được phép. App hoạt động công khai và không làm gì để ẩn mình.

## Mở trên Windows 10 hoặc 11

1. Cài Python 3.12: `winget install -e --id Python.Python.3.12 --scope user`
2. Tải thư mục này về, bấm đúp **`Start.cmd`**. Lần đầu app tự cài, mất vài phút.
3. Windows hỏi quyền quản trị. Quyền này chỉ cần khi phần mềm bạn muốn bấm cũng chạy quyền quản trị.

Biểu tượng **SightScript** hiện ra trong thư mục, bấm cái nào cũng được. Biểu tượng này chạy các tệp trong thư mục bằng quyền quản trị, nên đừng cho người khác ghi vào đó.

## Thử mà không cần phần mềm khác

`examples/practice_window.py` mở một cửa sổ nhỏ có nút bấm, số thay đổi, trang tải chậm, nền chuyển động và một bảng quảng cáo chắn ngang:

```powershell
.\.venv\Scripts\python.exe examples\practice_window.py
```

[Hướng dẫn sử dụng](docs/training_guide_vi.md) chỉ từng bước dạy với cửa sổ này.

## Dữ liệu của bạn

Mọi thứ nằm trên máy bạn: `%LOCALAPPDATA%\sightscript`, hoặc thư mục trong biến `SIGHTSCRIPT_HOME`. Những gì bạn dạy nằm trong `profiles/program`. Muốn gỡ thì xóa thư mục app và thư mục dữ liệu.

[Đóng góp](CONTRIBUTING.md) (tiếng Anh) · [các thay đổi](CHANGELOG.md)

## Giấy phép

Copyright 2026 Thai Hai Dang. [PolyForm Noncommercial License 1.0.0](LICENSE).

Ai cũng được đọc, tìm hiểu, sửa và chia sẻ mã nguồn cho mọi mục đích không thương mại: học tập, nghiên cứu, sở thích cá nhân, trường học, tổ chức từ thiện. Không được dùng cho mục đích thương mại. Phần tóm tắt này không thay thế giấy phép. Đây không phải giấy phép mã nguồn mở theo nghĩa thông thường, vì loại đó phải cho phép dùng thương mại.

Các thư viện đi kèm giữ [giấy phép riêng](THIRD_PARTY.md).
