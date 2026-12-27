# Hướng dẫn sử dụng

App không biết trước gì về phần mềm bạn dùng. Bạn dạy bằng ảnh, dựng thành **hàm**, rồi gọi hàm ở trang **Chạy**. Mọi thay đổi tự lưu ngay. Các ảnh minh họa dùng màn hình nhân tạo.

| Trang | Giống trong lập trình |
|---|---|
| Dạy | nơi viết hàm; ở đây không chạy gì cả |
| Chạy | `main()`: chỉ hàm được gọi ở đây mới hoạt động |
| Bảng số liệu | biến toàn cục `$x` và các ô `@B2` |

## 0. Mở app bằng biểu tượng

Mở thư mục app, bấm đúp **Start** (`Start.cmd`), rồi bấm **Có** khi Windows hỏi quyền. App mở ra và tự tạo biểu tượng **SightScript** ngay trong thư mục đó; những lần sau bấm cái nào cũng được.

Muốn có biểu tượng ngoài màn hình thì vào **Cài đặt → Biểu tượng ngoài màn hình**, bấm **Tạo biểu tượng**.

- **Chạy với quyền quản trị**: Windows hỏi mỗi lần mở, bạn bấm **Có**. Cần mục này khi phần mềm bạn muốn bấm chạy quyền quản trị, nếu không Windows chặn thao tác bấm của app.
- **Tải lại** và **Cập nhật** vẫn dùng như cũ, và không bị hỏi lại.
- Mở bằng biểu tượng thì không có cửa sổ đen. Thông báo lỗi nằm trong tệp `logs\app.log` ở thư mục dữ liệu.
- Nếu chuyển thư mục app sang chỗ khác, hãy bấm **Start** một lần, biểu tượng trong thư mục sẽ được làm lại.

## 1. Tập trước

`examples/practice_window.py` mở một cửa sổ dùng để tập (xem [README](../README.vi.md)). Bạn học được mọi phần bên dưới mà không cần phần mềm khác:

1. Chọn cửa sổ **Practice 1** theo mục 2 bên dưới rồi chụp. Khoanh **START** là chỗ để bấm.
2. Tự bấm START, chờ hiện **HOME** rồi chụp tiếp. Khoanh số cạnh STONE là chỗ để đọc, **COLLECT** là chỗ để bấm.
3. Dựng một hàm: bấm START → nhận diện HOME → đọc số → bấm COLLECT. Gọi hàm này ở trang **Chạy**.
4. Thỉnh thoảng bảng **SPECIAL OFFER** che mất trang. Khoanh chữ **X** của nó, làm thành hàm canh và bật trong main.
5. Nền chuyển động và trang tải chậm. Khi có thứ không nhận ra, mở **Chưa biết** và dạy thêm ngay trên ảnh đó. Thêm `--calm` thì tắt hết các khó khăn này.

## 2. Chọn cửa sổ và chụp ảnh

![Thẻ Cửa sổ](screenshots/teach_windows_vi.png)

1. **Dạy → Hình ảnh → Cửa sổ**: danh sách ghi **Cửa sổ 1**, **Cửa sổ 2**… Chọn một dòng rồi bấm **Chọn cửa sổ** để chỉ ra cửa sổ thật đang mở. Cần thêm thì bấm **Thêm cửa sổ**; **Đổi tên** để đặt tên riêng như "Trình duyệt".
   - **Chọn biểu tượng**: để main mở phần mềm đó giúp bạn.
   - **Bỏ qua khi đang mở**: chọn một cửa sổ khác. Khi cửa sổ kia mở thì main không nhìn cửa sổ này nữa. Hợp với launcher, để không bấm lại nút khởi động.
2. Chọn cửa sổ cần chụp ở góc trên bên trái rồi bấm **Chụp cửa sổ**. App đưa cửa sổ đó lên trước, chụp, rồi trả về chỗ cũ: nằm sau, hoặc thu nhỏ như trước. Nếu Windows không cho, app nhắc bạn tự bấm vào cửa sổ đó.
3. Kéo chuột khoanh một chỗ. App hỏi **Khoanh này để làm gì?**
   - **Bấm**: nút hoặc biểu tượng.
   - **Đọc số hoặc chữ**: số lượng, ID, trạng thái. `100K` thành 100 000; `3/5` thành 3.
   - **Chờ thấy**: một chỗ chỉ màn hình này mới có, để nhận ra màn hình.
   - Muốn kéo: bật **Vẽ đường kéo** trước, rồi kéo từ điểm đầu tới điểm cuối.
4. Chỗ vừa khoanh được lưu vào **Thư viện**. Muốn có luôn hộp trong hàm đang mở thì đánh dấu **Thêm luôn hộp vào hàm**; hộp mới nối vào sau hộp đang chọn.

Mỗi ảnh thuộc cửa sổ mà nó được chụp. Khối dùng ảnh nào thì app nhìn cửa sổ của ảnh đó, nên một hàm có thể đọc số ở Cửa sổ 1 rồi bấm ở Cửa sổ 2. Hàm canh cũng vậy. Mỗi lúc chỉ có một thao tác, vì máy chỉ có một con chuột.

- Dùng nhiều cửa sổ thì bật **Vẫn chạy khi tôi dùng cửa sổ khác** ở trang **Chạy**.
- Bấm ở cửa sổ này mà kết quả hiện ở cửa sổ khác: điền **Sau đó phải thấy** bằng ảnh của cửa sổ kia, nếu không app tưởng là bấm chưa có tác dụng.
- Muốn thử nhiều cửa sổ: mở cửa sổ tập hai lần, lần hai thêm `--number 2`.

Một ảnh khoanh được nhiều chỗ. Thẻ **Thư viện** giữ mọi màn hình và chỗ đã khoanh:

- **Tốn gem, tiền hoặc tài nguyên: luôn hỏi tôi trước**: bật cho nút mua, dùng vật phẩm, gửi tài nguyên. App không tự biết được.
- **Học thêm từ ảnh này**: dùng khi app lúc nhận ra lúc không, thường vì phong cảnh phía sau thay đổi. Dạy 3-4 ảnh.
- **Tìm ở mọi chỗ trong cửa sổ**: cho thứ không nằm cố định.

**Để app nhận ảnh chắc hơn**

- Khoanh lọt vào trong nút, chỉ lấy hình hoặc chữ. App so toàn bộ phần trong khung, nên nền lọt vào cũng bị tính.
- **Khoanh tròn**: dành cho nút tròn, chỉ tính phần trong vòng tròn. Ảnh đã khoanh từ trước thì vào **Thư viện**, đánh dấu **Chỉ tính phần tròn ở giữa**.
- **Học thêm từ ảnh này**: chụp lúc nút nằm trên nền khác rồi bấm. Từ ảnh thứ hai, app bỏ qua chỗ nào thay đổi giữa các ảnh.
- Cột cuối của **Thư viện** ghi điểm trên hình đang mở: `✓ 97% / 92%` là giống 97%, cần 92%.
- **Ngưỡng nhận ảnh**: mặc định 92%, đổi cho mọi ảnh ở **Cài đặt → Mặc định của khối**, hoặc riêng từng ảnh trong **Thư viện**. Để dưới 88 dễ bấm nhầm nút giống nhau.
- Khi không thấy ảnh, nhật ký ghi `giống nhất 89%, cần 92%`. Nếu ghi `không giữ được hai lần liên tiếp` thì ảnh đang nhấp nháy hoặc màn hình còn chuyển cảnh.

## 3. Dựng hàm

![Thẻ Sơ đồ](screenshots/teach_board_vi.png)

1. **Dạy → Sơ đồ → Hàm mới**, đặt tên, ví dụ `Gửi_đội`.
2. Kéo công cụ bên trái vào sơ đồ, hoặc bấm để thêm vào sau hộp đang chọn.
3. Nắm chấm tròn bên phải của hộp, kéo sang hộp khác để nối. Thả vào chỗ trống thì app hỏi muốn thêm hộp gì.
4. Bấm vào hộp để sửa chi tiết ở bên phải.
5. Làm với nhiều hộp cùng lúc, ở cả trang **Dạy** và **Chạy**:
   - **Chọn**: kéo chuột quét qua chỗ trống, chạm hộp nào thì chọn hộp đó. Giữ **Ctrl** rồi bấm để thêm hoặc bớt từng hộp. **Ctrl+A** chọn tất cả. Kéo một hộp thì cả nhóm đi theo.
   - **Chép và dán**: **Ctrl+C**, rồi **Ctrl+V** để dán tại chỗ con trỏ, hoặc bấm **chuột phải → Dán**. Dán được sang hàm khác, main khác. Khối của hàm chỉ dán vào hàm, khối của main chỉ dán vào main.
   - Dây nối giữa các hộp đã chép được giữ. Dây thứ tự nối ra hộp bên ngoài thì không. Giá trị lấy từ hộp bên ngoài vẫn giữ khi dán trong cùng sơ đồ; dán sang sơ đồ khác thì bạn nối lại.
   - Trong một hàm, mỗi tên Input chỉ có một hộp: dán vào hàm đã có Input đó thì dùng luôn hộp sẵn có.
   - **Delete** xóa cả nhóm, app hỏi lại trước khi xóa.
   - **Di chuyển sơ đồ**: giữ chuột phải (hoặc nút giữa) rồi kéo.

| Hộp | Làm gì | Nhánh |
|---|---|---|
| Nhận diện ảnh | chờ thấy một trong các ảnh | thấy, không thấy |
| Nhấp | chờ thấy ảnh rồi nhấp, một hoặc nhiều lần | xong, lỗi |
| Kéo thả | kéo theo đường đã vẽ | xong, lỗi |
| Quét dữ liệu | đọc một vùng, ghi vào biến | xong, lỗi |
| Màn hình nào? | thấy ảnh nào thì đi nhánh của ảnh đó | mỗi ảnh một nhánh, lỗi |
| Song song | theo dõi nhiều ảnh cùng lúc; ảnh **nhấp vào** thì nhấp rồi theo dõi tiếp, ảnh **THOÁT** thì đi tiếp theo dây của nó | mỗi ảnh một nhánh, lỗi |
| Điều kiện | so sánh dữ liệu, một hoặc nhiều vế, không cần ảnh | đúng, sai, không có giá trị |
| Lặp | chạy đi chạy lại nhánh **mỗi lần**, hết nhánh thì tự quay lại | mỗi lần, xong, lỗi |
| Đa cổng ra | một dây vào, 2 đến 8 dây ra, chạy lần lượt | mỗi cổng một nhánh, xong hết |
| Đa cổng vào | 2 đến 8 dây vào, chạy khối phía sau | từng cái, xong hết |
| Input, Output | đưa giá trị vào và ra | chỉ có chấm tím |
| Bỏ qua | không thấy ảnh thì bỏ qua, không báo lỗi | dây gạch trỏ vào khối |
| Gán, Chờ, Mở phần mềm, Gọi hàm, Tắt hàm canh, Hỏi tôi, Kết thúc | như tên gọi | |

- **Thời gian chờ**: khối đợi màn hình tải xong rồi mới nhìn. Điền số giây, biến hoặc phép tính; để trống là theo **Cài đặt**. Mặc định 1 giây, có ở mọi khối dùng ảnh. Tính từ lần cuối màn hình có thể đổi, nên nhiều khối Quét dữ liệu liền nhau chỉ chờ một lần. Khối nào đọc sai vì tải chậm thì tăng ở chính khối đó; đặt 0 là nhìn ngay. **Chờ tối đa** chỉ bắt đầu tính sau thời gian này.
- **Thử lại**: nhấp xong mà màn hình không đổi thì nhấp lại, mặc định 3 lần, mỗi lần cách nhau 3 giây; sau đó báo lỗi. Có ảnh ở **Sau đó phải thấy** thì app đợi đúng ảnh đó, chắc hơn. Khối nhấp vào chỗ vốn không làm màn hình đổi thì đặt **Thử lại** là 0. Nút tốn tài nguyên vẫn hỏi bạn từng lần.
- Các mục này nằm trong **Thêm tùy chọn** của Nhấp và Kéo thả, cùng với **Thời gian giữ** chuột.
- **Điểm nhấp**: mặc định giữa ảnh. Muốn đổi, vào **Hình ảnh → Thư viện**, chọn ảnh, bấm **Điểm nhấp** rồi bấm vào chỗ cần nhấp.
- **Số mặc định cho mọi khối** nằm ở **Cài đặt → Mặc định của khối**. Khối nào bạn đã chỉnh riêng thì giữ số riêng; bấm **↺** cạnh số đó để quay lại dùng số trong Cài đặt.
- Nhánh **không thấy**, **lỗi** hoặc **không có giá trị** chưa nối dây thì tính là lỗi: app lưu ảnh vào **Chưa biết** và hàm kết thúc là lỗi. Nhánh khác chưa nối thì hàm kết thúc là đạt.
- Chỉ có một con chuột: khi nhiều ảnh cùng hiện, ảnh ở trên được xử lý trước.

### Điều kiện nhiều vế

`$a > $b && $a < $c || $a > $b && $a != $b`

- Dấu dùng được: `>` `<` `>=` `<=` `==` `!=`, nối bằng `&&` (và), `||` (hoặc), gom bằng `( )`. `&&` tính trước `||`.
- Vế nào không còn ảnh hưởng tới kết quả thì không tính, giống code. Biến trống ở vế có tính thì báo lỗi, không coi là 0.
- Ở khối **Điều kiện**, điền vào ô **Nhiều điều kiện**. Để trống ô đó thì dùng lại phép so sánh đơn.

### Lặp

- Nối việc cần làm vào chấm **mỗi lần**. Hết nhánh thì tự quay lại khối Lặp, không cần nối dây ngược. Chấm **xong** chạy khi vòng lặp kết thúc.
- **Khi điều kiện còn đúng** (while): xét điều kiện trước mỗi lần, sai thì đi **xong**. Quá số lần **Lặp tối đa** mà vẫn đúng thì báo lỗi; mặc định 100, đổi được ở khối hoặc trong **Cài đặt**.
- **Đếm** (for): từ, đến, bước. Bước âm thì đếm ngược. Các số này chốt lúc bắt đầu lặp.
- **Từng id của component**: mỗi lần ghi một id vào biến, ví dụ `$id`. Chỉ có ở trang Chạy.
- Đếm và Từng dòng cũng thêm được điều kiện để kết thúc sớm.
- **Chạy ít nhất một lần**: lần đầu không xét điều kiện.
- **Lỗi thì sang lần sau**: một lần bị lỗi không làm dừng các lần còn lại. Lỗi liên tiếp đủ số lần đặt ở trang Chạy thì vẫn dừng.
- **Lặp vô tận**: điều kiện vẫn còn đó nhưng không được xét. Từng id của component thì hết id cuối lại từ id đầu. Chỉ dừng khi bấm Dừng, khi có lỗi, hoặc khi hết số phút, số thao tác ở trang Chạy.

### Biến, đầu vào và đầu ra

- Biến trong hàm viết không có `$`, ví dụ `doi`. Mỗi lần gọi có bộ biến riêng, không đè lên nhau, và không hiện ở trang Chạy hay Bảng số liệu.
- Chấm và dây **màu tím** truyền ảnh, số hoặc chữ. Dây màu khác là thứ tự chạy.
- **Đưa giá trị ra trang Chạy**: thả khối **Output** vào hàm, đặt tên, kéo dây từ chấm tím của khối có giá trị (ví dụ Quét dữ liệu) vào nó. Ở trang Chạy, khối gọi hàm có thêm một chấm tím bên phải. Kéo chấm đó vào khối **Output** của trang Chạy và ghi `$doi` hoặc `@B2`, hoặc cắm thẳng vào đầu vào của hàm khác.
- **Đưa giá trị vào hàm**: thả khối **Input** vào hàm, đặt tên, kéo chấm tím của nó vào chỗ cần dùng. Khối gọi hàm có thêm một chấm bên trái; cắm khối **Input** của trang Chạy vào đó. Không cắm thì dùng giá trị mặc định.
- Cách nhanh: bật **cho thay khi gọi** ở một ảnh hoặc giá trị thì app tự tạo khối Input. Kéo dây từ hai đầu đều được.
- Hàm bị lỗi hoặc bị bỏ qua thì không đưa gì ra, giá trị cũ giữ nguyên. Dây tím chưa có gì đi qua mà đã cần dùng thì báo lỗi, không tính là 0.
- Hàm gọi được hàm khác, nhưng không được gọi vòng lại chính nó.

### Đa cổng

- Cổng chạy theo tên, tên nhỏ hơn trong mã ASCII chạy trước: `10` trước `2`, chữ hoa trước chữ thường. Nên đặt `01`, `02`, `03`.
- **Đa cổng ra**: xong nhánh này mới sang nhánh sau. Một nhánh bị lỗi thì các nhánh sau không chạy.
- **Đa cổng vào**: cổng nào tới thì chạy khối phía sau với giá trị của cổng đó. Bật **Chờ đủ các cổng** để đợi đủ rồi chạy một lần.
  - Mỗi cổng có ô **Chờ (giây)**: điền số, biến như `$a1`, ô `@B2`, hoặc phép tính như `60*2`. Để trống là không chờ.
  - Các cổng đếm **cùng lúc**: chờ 4, 10 và 6 giây thì tổng là 10 giây. Cổng có dây đếm từ khi nhánh đó xong; cổng không có dây đếm từ khi chạy tới khối này.
  - Không bật **Chờ đủ các cổng** thì cổng nào hết giờ trước chạy tiếp trước.
  - Khi đang chờ, thanh nhỏ cho biết từng cổng còn bao nhiêu giây.

### Bỏ qua nếu không thấy

1. Thả một khối **Bỏ qua**, kéo dây gạch từ nó vào các khối được phép không thấy ảnh, hoặc đánh dấu trong danh sách.
2. Đặt **Chờ tối đa**, dùng chung cho các khối đó.
3. Trong hàm, chọn bỏ qua **cả hàm** hoặc **chỉ khối đó**. Ở trang Chạy, trỏ vào khối gọi hàm: thiếu một ảnh bất kỳ trong hàm thì bỏ lượt hàm đó và chạy tiếp.

Chỉ bỏ qua khi không thấy ảnh. Mất cửa sổ, số không đọc được, bấm mà không có tác dụng vẫn là lỗi. Khối nào đã nối dây **không thấy** hoặc **lỗi** thì đi theo dây đó. Ảnh bỏ qua gần nhất nằm trong **Chưa biết**.

### Hàm canh

Hàm canh giống ngắt trong lập trình: khi thấy ảnh của nó, nó chen vào làm, phần khác đứng chờ. Bấm **Đầu vào và đầu ra**, chọn **Loại hàm: Canh**. Chọn việc làm sau đó: làm tiếp chỗ main đang dở, về đầu main, tắt hàm canh này, hoặc dừng tất cả. Hàm canh chỉ hoạt động sau khi main bật nó.

## 4. Trang Chạy

![Trang Chạy](screenshots/run_vi.png)

1. Kéo hàm của bạn vào sơ đồ rồi nối lại. Hàm canh nên đặt đầu tiên.
2. Nối đầu vào và đầu ra bằng chấm tím, hoặc bấm vào hộp để điền: `$doi` hoặc ô `@B2`.
3. Chọn **Chạy một lượt rồi dừng** hoặc **Vô tận**. Vô tận dừng khi bạn bấm **Dừng**, khi gặp hộp yêu cầu dừng, hoặc sau số lỗi liên tiếp bạn ghi.
4. **Kiểm tra** cho biết còn thiếu gì; mỗi lỗi có nút **Tới chỗ lỗi** để mở đúng khối. **Chỉ chạy hộp này** để thử riêng một hàm.
5. Bấm **Chạy**.

**Nhiều main.** Mỗi main có sơ đồ và kiểu chạy riêng. Bấm nút tên main ở đầu trang để chọn main khác.

**Cửa sổ chọn hàm và main.** Nút có dấu **▾** mở một cửa sổ có ô tìm kiếm và danh sách cuộn được.

- Gõ là tìm ngay, không cần dấu hay chữ hoa: `doi hop` ra `Đổi_hộp`. Phím ↑ ↓ để di chuyển.
- **Gần đây** nằm trên cùng. Bên phải mỗi hàm là số khối và main đang dùng nó; hàm chưa ai dùng thì mờ đi.
- **Bấm đúp**, Enter hoặc nút **Chọn** để chọn. Bấm một lần chỉ tô sáng. Bấm ra ngoài hoặc Esc không đóng cửa sổ; chỉ **✕** mới đóng.
- Có quá 5 hàm thì cột trái sơ đồ main chỉ giữ 5 hàm dùng gần đây, còn lại nằm trong **Chọn hàm khác…**.

- **Thử mà không phải nối lại**: bấm **Nhân bản**, sửa trong bản sao. Main cũ giữ nguyên. **Main mới** cho một main trống.
- Bấm **Chạy** thì chỉ main đang chọn chạy. Hai main không chạy cùng lúc, vì chỉ có một con chuột. Khi đang chạy thì chưa đổi main được.
- Hàm, ảnh, bảng và biến `$` dùng chung. Sửa một hàm ở trang Dạy thì mọi main gọi hàm đó đều đổi theo; muốn thử riêng thì **Nhân bản** cả hàm rồi gọi bản sao.
- **Xóa thẻ** chỉ xóa sơ đồ của thẻ đó. Thẻ cuối cùng không xóa được.

## 5. Dạy mở phần mềm

1. Trong thẻ **Cửa sổ**, chọn biểu tượng cho cửa sổ cần mở. Phần mềm có launcher thì dùng hai cửa sổ: launcher và phần mềm chính. Khoanh nút khởi động, nút vào trong, và một chỗ chỉ có khi đã vào trong.
2. Bấm **Hàm mẫu "Mở phần mềm"**. App tạo ba hộp nối sẵn: đã ở trong chưa → mở biểu tượng → song song nhấp các nút đến khi vào trong.
3. Chọn ảnh cho mỗi chỗ còn trống. Bạn sửa hoặc xóa hộp nào cũng được.
4. Gọi hàm này ở trang **Chạy**. Nếu Windows hỏi quyền, bạn tự trả lời.

## 6. Ảnh chưa biết

![Thẻ Chưa biết](screenshots/teach_unknown_vi.png)

Mỗi lần lỗi, app lưu ảnh cùng tên hàm, tên hộp và lý do. Chọn ảnh, rồi chọn một cách:

- **Dạy thêm cho hộp đó**: thứ cần tìm có trên ảnh nhưng trông hơi khác.
- **Tạo hộp mới trong hàm**: khoanh trên ảnh, hộp mới được nối vào hộp bị lỗi.
- **Đưa vào hàm luôn canh**: cho thứ bất ngờ hiện ra, như bảng quảng cáo.

## 7. Bảng số liệu

Trang có ba thẻ: **Bảng** để nhập số liệu, **Component** cho dữ liệu cùng kiểu của nhiều id, **Biến toàn cục** để xem và quản lý mọi biến.

- `$lua` là biến toàn cục. Giá trị mới ghi đè giá trị cũ, tắt app vẫn còn.
- `@B2` là cột B, dòng 2. `@Kho@B2` là ô của bảng "Kho"; có nhiều bảng thì phải ghi cả tên. Chữ hoa hay chữ thường đều được: `@b2` cũng là `@B2`.
- Ô nhận số, chữ, biến hoặc công thức: `$lua + $go`, `@B2 - 500K`, `SUM(@B2:@B5)`, `MIN(...)`, `MAX(...)`. Phép tính chỉ có số thì thêm `=`: `=2*3`.
- **Đặt biến ngay trong ô**: gõ `$set_level = @A1` vào ô B1. Ô B1 chỉ hiện `set_level`, còn `$set_level` luôn bằng số đang có ở A1. Muốn đổi thì sửa số ở A1. Gõ thẳng `$set_level = 25` cũng được. Bấm vào ô để xem cả câu và giá trị.
- **Hằng số** là số có dấu `$` đứng trước: `$90`, `$1.5`, `$5M`. Gõ `$tran = $90` vào một ô, hoặc dùng khối **Gán** ghi `$90` vào `$tran`. Khi đó `$tran` bằng 90 và bị khóa.
  - Nơi khác ghi vào `$tran` thì nút **Kiểm tra** báo lỗi và không cho chạy. Đặt hai số khác nhau cũng là lỗi.
  - `$tran = 90` là biến thường, đổi được. `$tran = $90 + $b` chỉ là phép tính, không khóa.
  - Trong hàm cũng dùng được: khối **Gán** ghi `$90` vào `tran` thì `tran` là hằng số của riêng hàm đó.
  - `$90` chỉ nằm bên phải dấu bằng. Tên biến phải bắt đầu bằng chữ.
- **Tìm trong mọi bảng** (Ctrl+F): gõ tên biến, công thức hoặc giá trị, bấm Enter để tới từng ô, rồi sửa hoặc xóa ngay tại đó.
- **Cỡ bảng mới** là 12 cột, 30 dòng; đổi được trong **Cài đặt**.
- **Chép dán như Excel**: kéo chuột chọn vùng, rồi Ctrl+C, Ctrl+X, Ctrl+V, Delete, Ctrl+Z, Ctrl+Y, hoặc bấm chuột phải. Chép qua lại với Excel và Google Sheets đều được.
  - Dán vượt quá bảng thì bảng tự nới, tối đa 60 cột và 500 dòng. Chọn nhiều ô rồi dán một ô thì điền hết vùng chọn.
  - Chép công thức sang ô khác thì ô trong công thức dời theo: `@A1 * 10` chép xuống một dòng thành `@A2 * 10`. Cắt rồi dán thì giữ nguyên. Muốn một ô luôn cố định thì đặt biến: `$muc = @A1`.
  - Khi đang chạy thì không sửa bảng được.
- **Nối chữ** bằng `&`: `"doi" & $n`.
- Biến đã đặt trong ô thì main không ghi thêm được, để không có hai nơi cùng đổi một biến. Main vẫn ghi được vào ô A1.
- Biến hoặc ô chưa có giá trị là **trống**, không phải 0.

### Component

Component giữ cùng một bộ trường cho nhiều id, ví dụ mỗi tài khoản một dòng. Thẻ **Component** trong **Bảng số liệu** là nơi tạo và điền.

![Thẻ Component](screenshots/tables_components_vi.png)

1. Bấm **Tạo component**, điền tên, **trường chủ** (để phân biệt từng dòng, ví dụ `id`) và ít nhất một **trường con**. **▲ ▼** đổi thứ tự. Một ô nhận được nhiều tên: `go, run` hoặc `doi{1-3}`. Có thể lấy tên từ đầu ra của hàm.
2. Gõ id vào dòng cuối để thêm, hoặc bấm **Lấy từ Danh sách**. Chép dán với Excel được, Ctrl+Z để quay lại.
3. **Sửa cấu trúc** để đổi tên, thêm, bớt hoặc sắp lại trường. Đổi tên thì mọi nơi đang dùng được sửa theo. Trường đang dùng thì không xóa được.

| Bạn viết | Nghĩa là |
|---|---|
| `$farm[1001].go` | trường `go` của id 1001 |
| `$farm["farm 1"].go` | id có dấu cách thì để trong ngoặc kép |
| `$farm[$id].go` | id đang nằm trong biến `$id` |
| `COUNT($farm)` | số id |
| `$farm[1001]` | lỗi: thiếu trường con |
| `$farm` | chỉ dùng một mình trong ô, hoặc ở khối **Lặp** |

- **Tên component không được trùng tên biến**, và ngược lại.
- **Xem nhanh**: gõ `$farm` vào một ô rồi bấm vào ô đó. Bấm đúp một giá trị thì ô chuyển thành giá trị ấy.
- **Xuất ra bảng**: chọn ô bắt đầu, bấm **Xuất ra bảng**, chọn **từng id**, **theo khoảng** (theo thứ tự dòng) hoặc **tất cả**. Các trường ra đúng thứ tự đã sắp. Tích **Xuất id** và **Xuất tên trường** nếu cần. Ô đã xuất tự cập nhật; tích **Chỉ chép giá trị hiện tại** nếu muốn số đứng yên. Id thêm sau này thì cần xuất lại.
- **Main ghi**: điền `$farm[$id].go` vào **Ghi vào**. Ở khối **Gọi hàm**, mục **Ghi cả một id** đưa mọi đầu ra vào trường cùng tên. Hàm có đầu ra tên `id` thì app ghi vào `$id` trước. Lần nào không đọc được id thì báo lỗi, không ghi vào id cũ.
- **Id chưa có** thì báo lỗi và không ghi gì, vì có thể là đọc nhầm. Bật **Tự thêm id mới** để app tự thêm.
- **Chạy lần lượt**: khối **Lặp**, kiểu **Từng id của component**.
- Trong hàm không dùng component trực tiếp: main đọc giá trị rồi truyền vào đầu vào.

### Quản lý biến

![Thẻ Biến toàn cục](screenshots/tables_variables_vi.png)

Cả ba danh sách dưới đây dùng giống nhau: gõ vào ô tìm kiếm để lọc, bấm tiêu đề cột để sắp xếp, bấm đúp vào dòng để đổi tên. Tên đã có thì app báo và không đổi gì. Khi đang chạy thì không đổi tên được.

| Danh sách | Ở đâu | Đổi tên ảnh hưởng tới |
|---|---|---|
| Biến toàn cục | **Bảng số liệu → Biến toàn cục** | mọi ô, mọi main; giá trị được giữ |
| Biến của main đang mở | **Chạy → Biến của main này**, cạnh nhật ký | như trên, vì các main dùng chung biến |
| Biến của hàm | **Dạy → Biến của hàm** | mọi khối trong hàm và mọi chỗ gọi hàm |

- Cột **Loại** cho biết biến là hằng số, component, đặt trong ô, do main ghi, hay chưa đặt.
- Biến không ai dùng thì mờ đi và nằm cuối danh sách. Chỉ những biến này mới xóa được. **Ẩn biến không dùng** để danh sách gọn hơn.
- **Tới ô** mở ô đang đặt biến đó.
- Muốn đặt giá trị bằng tay: gõ `$muc = 25` vào một ô. Muốn main bắt đầu từ một số: đặt khối **Gán** `$dem = 0` ở đầu main.
- **Giá trị gần nhất** của biến trong hàm là của lần chạy cuối, tắt app thì mất.

## 8. Khi đang chạy

- **Bảng soi** cho biết vì sao máy nhận hay không nhận: bên trái là **Ảnh mẫu** bạn đã dạy, bên phải là chỗ giống nhất **Máy đang thấy**, kèm số % và lý do bằng chữ.

  ![Bảng soi](screenshots/run_sight_vi.png)

  | Khi bạn thấy | Nên làm |
  |---|---|
  | Đúng nút, thiếu vài %, chỗ giống nhì thấp hơn nhiều | **Hạ xuống …%** |
  | Đúng nút nhưng thiếu nhiều, hoặc có chỗ khác giống gần bằng | **Học thêm ảnh này** |
  | "Có ở chỗ khác trong cửa sổ" | **Tìm ở mọi chỗ** |
  | Hai ảnh khác hẳn nhau | Chưa tới màn hình đó, hoặc khoanh nhầm: khoanh lại trong **Thư viện** |

  - Nút tô đậm là cách app gợi ý. Thay đổi chỉ áp dụng cho ảnh đó, dùng được ngay khi đang chạy; khối đang chờ được tính lại thời gian từ đầu.
  - **Mở sẵn trước khi chạy**: ở trang **Chạy**, bấm **Mở bảng soi**, rồi kéo bảng tới chỗ bạn muốn. Bảng ở đó cả trước, trong và sau khi chạy, và tự mở lại ở lần mở app sau. Khi bảng đang mở, nút đó thành **Tắt bảng soi**; bấm nút đó hoặc **✕** trên bảng để tắt, lượt chạy vẫn tiếp tục.
  - Kéo ra ngoài mép màn hình cũng được. Nếu bảng ra hẳn ngoài tầm nhìn, bấm **Tắt bảng soi** rồi **Mở bảng soi** để lấy lại.
  - Nếu không mở sẵn, khi chạy bảng tự nằm cạnh cửa sổ đang làm và luôn nằm trên các cửa sổ khác. **Kéo bảng** (nắm vào chỗ trống) tới bất cứ đâu, kể cả lên trên cửa sổ đang chạy hoặc sang màn hình thứ hai: bảng ở yên đó cho cả những lần chạy sau. **⌖** trả về vị trí tự động, **▴** thu gọn.
  - Phần mềm chiếm hết màn hình thì lúc đầu chỉ có thanh nhỏ. Kéo thanh đó tới chỗ bạn muốn, hai ảnh sẽ hiện ra tại đó.
  - Bảng nằm trên cửa sổ đang chạy thì bị chụp dính vào hình. Nếu nó che chỗ máy cần nhìn hoặc cần bấm, hãy kéo nó đi: máy có thể nhận nhầm ảnh trong bảng là thật, và không bấm được chỗ bị che (báo *Một cửa sổ khác đang che nút*).
  - Có một dòng nói rõ đang chờ gì và đếm ngược từng giây, ví dụ *Đang tìm “Tìm kiếm”: còn 12 giây nữa thì bỏ cuộc*. Khi lỗi, dòng đó cho biết lỗi ở đâu và vì sao.
  - Khối nhìn nhiều ảnh thì hiện ảnh gần đạt nhất; bấm **◂ ▸** để xem ảnh khác.
  - Lượt chạy dừng vì lỗi thì hai ảnh vẫn nằm trong khung báo lỗi, bấm nút ở đó cũng được.
- **Khung báo lỗi** viền đỏ hiện ở phía trên bên phải của app và chỉ tắt khi bấm **✕**. Khung không khóa app: bạn vẫn sửa được trong lúc đọc, và kéo khung sang chỗ khác được. Lỗi giống nhau thì ghi `×3`. **Chép** để gửi nội dung lỗi.
- Lượt chạy dừng vì lỗi thì khung vẫn còn khi bạn quay lại. Từng lỗi nhỏ trong lúc chạy chỉ ghi vào nhật ký.
- Thanh nhỏ cạnh cửa sổ đang làm cho biết đang ở hộp nào và có nút **Dừng**. **Dừng khẩn cấp** ở góc trên bên phải luôn dùng được.
- **Vẫn chạy khi tôi dùng cửa sổ khác**: cửa sổ có thể bị che nhưng không được thu nhỏ. Mỗi lần thao tác, nó hiện lên khoảng một giây rồi trả lại cửa sổ của bạn. Trước đó hãy bấm **Thử nhìn phía sau** trong thẻ **Cửa sổ**.
- **Chép nhật ký** để gửi cho người giúp bạn. Nhật ký không có đường dẫn, tiêu đề cửa sổ hay hình ảnh.
- App không gõ chữ nên không thể nhập mật khẩu. Hãy theo dõi những lượt đầu.
- Nhà phát hành có thể cấm tự động bấm và khóa tài khoản. Hãy dùng tài khoản mà bạn chấp nhận mất. Xem [các hạn chế](limitations.md).

## 9. Xóa dữ liệu cũ

**Cài đặt → Xóa dữ liệu cũ** xóa ảnh, luật, runner, bảng và số đã đọc của các bản trước khi có hàm. App cho biết sẽ xóa bao nhiêu và hỏi lại; xóa rồi không lấy lại được. Biểu tượng, cửa sổ đã chọn, danh sách và cài đặt được giữ nguyên.
