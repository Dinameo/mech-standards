# Ví dụ tham số: Kẹp gắp song song 2 hàm dùng servo MG996R (in 3D)

Thư mục này lưu trữ mã nguồn mô hình hóa 3D tham số, hồ sơ thông số kiểm chứng và bộ 7 bản vẽ kỹ thuật PDF chuẩn `ISO 2768-mK` cho cụm kẹp gắp song song 2 hàm dẫn động bằng servo tiêu chuẩn MG996R. Các tệp 3D nhị phân dung lượng lớn (`.step`, `.stl`, `.glb`) không được lưu trong Git mà được tái sinh trực tiếp cục bộ từ mã nguồn Python.

## Cấu trúc thư mục

```text
examples/servo-gripper/
├── README.md                        # Tài liệu hướng dẫn tái sinh 3D và bản vẽ cục bộ
├── design_summary.json              # Hồ sơ kích thước bao, thể tích 7 chi tiết và hành trình kẹp
├── drawings/                        # 7 bản vẽ kỹ thuật PDF khổ A3 chuẩn ISO 2768-mK
│   ├── BV-01_Assembly.pdf           # Bản vẽ lắp cụm kẹp gắp kèm bảng kê BOM (1:1)
│   ├── BV-02_Base_Plate.pdf         # Thân đế gắn servo MG996R (1.5:1)
│   ├── BV-03_Top_Retainer_Plate.pdf # Tấm nắp giữ trục trên (1.8:1)
│   ├── BV-04_Drive_Gear.pdf         # Bánh răng chủ động và tay quay (2:1)
│   ├── BV-05_Driven_Gear.pdf        # Bánh răng bị động và tay quay (2:1)
│   ├── BV-06_Parallel_Link.pdf      # Thanh truyền song song (2.5:1)
│   └── BV-07_Gripper_Jaw.pdf        # Má kẹp song song trái/phải đối xứng gương (2:1)
└── scripts/
    ├── build_gripper.py             # Dựng 7 chi tiết in 3D, kiểm tra 0 va chạm, xuất STEP/STL/GLB
    ├── generate_drawings.py         # Chiếu HLR OpenCASCADE và xuất 7 bản vẽ PDF khổ A3
    └── render_previews.py           # Kết xuất ảnh xem trước 3D đa góc nhìn và 3 trạng thái động học
```

## Thông số kỹ thuật chính

Toàn bộ giá trị dưới đây trích xuất trực tiếp từ [`design_summary.json`](design_summary.json) và [`scripts/build_gripper.py`](scripts/build_gripper.py):

- **Hành trình kẹp 2 hàm song song:** tối thiểu `0.09 mm` (trạng thái đóng, góc $\theta = 8^\circ$), trung gian `36.58 mm` ($\theta = 35^\circ$), tối đa `64.53 mm` (trạng thái mở, $\theta = 65^\circ$).
- **Kích thước bao cụm lắp (`mm`):** đóng `89.09 x 132.59 x 50.3`, trung gian `125.58 x 125.4 x 50.3`, mở `153.53 x 108.75 x 50.3`.
- **Bộ truyền bánh răng thân khai (`1:1`):** mô đun $m = 1.5\thinspace\mathrm{mm}$, số răng $Z = 18$, góc ăn khớp $\alpha = 20^\circ$, đường kính chia $d = 27.0\thinspace\mathrm{mm}$, đường kính đỉnh $d _ a = 30.0\thinspace\mathrm{mm}$, đường kính chân $d _ f = 23.25\thinspace\mathrm{mm}$, khoảng cách trục $a = 27.4\thinspace\mathrm{mm}$ (bù khe hở FDM `+0.4 mm`).
- **Kiểm tra va chạm:** `0` va chạm giữa tất cả chi tiết ở cả 3 trạng thái đóng, trung gian và mở.
- **Tiêu chuẩn bản vẽ:** dung sai chung `ISO 2768-mK` (`TCVN 2263-1/2`), khổ giấy `A3`, gồm 1 bản vẽ lắp kèm BOM và 6 bản vẽ chế tạo cho 7 chi tiết in 3D (không lập bản vẽ chế tạo riêng cho servo mua sẵn MG996R).

| Chi tiết chế tạo | Kích thước bao `bbox_mm` (`X x Y x Z`) | Thể tích (`cm³`) | Bản vẽ chế tạo |
| --- | --- | :---: | --- |
| `Base_Plate` | `81.4 x 67.65 x 16.3` | `21.31` | [`BV-02_Base_Plate.pdf`](drawings/BV-02_Base_Plate.pdf) |
| `Top_Retainer_Plate` | `79.4 x 44.0 x 4.4` | `9.97` | [`BV-03_Top_Retainer_Plate.pdf`](drawings/BV-03_Top_Retainer_Plate.pdf) |
| `Drive_Gear` | `29.99 x 62.35 x 6.0` | `3.96` | [`BV-04_Drive_Gear.pdf`](drawings/BV-04_Drive_Gear.pdf) |
| `Driven_Gear` | `29.69 x 62.49 x 6.0` | `4.8` | [`BV-05_Driven_Gear.pdf`](drawings/BV-05_Driven_Gear.pdf) |
| `Parallel_Link` (SL: 2) | `11.0 x 53.0 x 6.0` | `2.32` | [`BV-06_Parallel_Link.pdf`](drawings/BV-06_Parallel_Link.pdf) |
| `Gripper_Jaw_R` | `44.5 x 59.0 x 16.8` | `8.07` | [`BV-07_Gripper_Jaw.pdf`](drawings/BV-07_Gripper_Jaw.pdf) |
| `Gripper_Jaw_L` (đối xứng) | `44.5 x 59.0 x 16.8` | `8.07` | [`BV-07_Gripper_Jaw.pdf`](drawings/BV-07_Gripper_Jaw.pdf) |

## Hướng dẫn tái sinh mô hình 3D và bản vẽ cục bộ

### 1. Cài đặt thư viện phụ thuộc

Yêu cầu Python `3.11-3.13` với các gói `build123d`, `reportlab`, `matplotlib` và `numpy`:

```bash
pip install build123d reportlab matplotlib numpy
```

### 2. Chạy tái sinh tệp 3D, bản vẽ PDF và ảnh render

Mọi script sử dụng đường dẫn tương đối theo thư mục `examples/servo-gripper/` (`Path(__file__).resolve().parent.parent`), có thể thực thi trực tiếp từ thư mục gốc kho mã nguồn:

```bash
# Bước 1: Kiểm tra 0 va chạm và xuất toàn bộ tệp 3D (.step, .stl, .glb) cùng design_summary.json
python examples/servo-gripper/scripts/build_gripper.py

# Bước 2: Tái sinh 7 bản vẽ kỹ thuật PDF chuẩn ISO 2768-mK trong drawings/
python examples/servo-gripper/scripts/generate_drawings.py

# Bước 3: Tái sinh 2 ảnh render 3D (preview_sheet.png và kinematics_poses.png) trong renders/
python examples/servo-gripper/scripts/render_previews.py
```

Các tệp 3D xuất ra sẽ nằm trong `examples/servo-gripper/3d/{step,stl,glb}/`. Khi làm việc với Git, không commit thư mục `3d/` và `renders/` cục bộ để giữ kho mã nguồn gọn nhẹ.

## Kiểm chứng song song bằng công cụ `mech-standards`

Các thông số dung sai, bánh răng và danh mục kiểm tra bản vẽ của ví dụ này đối chiếu trực tiếp qua CLI `mech-standards`:

```bash
# Kiểm tra hình học bánh răng trụ m = 1.5 mm, Z1 = Z2 = 18 theo ISO 54 / TCVN 1067
mech-standards gear-design --module 1.5 --z1 18 --z2 18

# Tra dung sai chung tuyến tính ISO 2768-m và hình học ISO 2768-K (kèm cảnh báo ISO 22081:2021)
mech-standards general 81.4 m --category linear
mech-standards general 81.4 K --category flatness

# Truy xuất 42 quy tắc kiểm tra bản vẽ chế tạo và bản vẽ lắp (bao gồm bảng kê BOM)
mech-standards checklist --type assembly
mech-standards checklist --type manufacturing
```
