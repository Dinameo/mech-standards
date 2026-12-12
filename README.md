# mech-standards

**Hệ thống tiêu chuẩn bản vẽ và thiết kế cơ khí Neuro-Symbolic tất định (`TCVN` / `ISO GPS` / `DIN` / `ASME Y14.5-2018` / `GOST`)**: kết hợp bộ giải toán học Python tất định, cơ sở dữ liệu SQLite FTS5 BM25 song ngữ Việt-Anh, đường ống chuyển đổi CAD 3D `.STEP` sang bản vẽ 2D, giao diện CLI (`mech-standards`), máy chủ MCP stdio (`mech-standards-mcp`) và gói kỹ năng tác tử AI.

[![Python 3.13](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Tests: 546 passing](https://img.shields.io/badge/Tests-546%20passing-16A34A)](#kiểm-thử-và-bộ-chuẩn-đối-chiếu)
[![MCP Tools: 30](https://img.shields.io/badge/MCP%20Tools-30-111827)](#danh-mục-30-công-cụ-mcp-và-30-lệnh-cli)
[![FTS5 Clauses: 86](https://img.shields.io/badge/FTS5%20Clauses-86-0B5394)](#ma-trận-tiêu-chuẩn-bẫy-mã-và-8-tài-liệu-nguồn)
[![Checklist Rules: 42](https://img.shields.io/badge/Checklist%20Rules-42-2563EB)](#nhóm-3-p0-dung-sai-chuỗi-ren-then-ổ-lăn-côn-vật-liệu-và-checklist-7-công-cụ)
[![Mechanisms: 39](https://img.shields.io/badge/Mechanisms-39-7C3AED)](#nhóm-6-p3-thư-viện-và-động-học-cơ-cấu-3-công-cụ)
[![Ruff: Clean](https://img.shields.io/badge/Lint-Ruff%20Clean-16A34A)](#kiểm-thử-và-bộ-chuẩn-đối-chiếu)
[![License: MIT](https://img.shields.io/badge/License-MIT-4B5563)](pyproject.toml)

---

## Mục lục

- [Tổng quan và kiến trúc Neuro-Symbolic](#tổng-quan-và-kiến-trúc-neuro-symbolic)
- [Danh mục 30 công cụ MCP và 30 lệnh CLI](#danh-mục-30-công-cụ-mcp-và-30-lệnh-cli)
- [Minh họa bản vẽ 2D và ví dụ kiểm chứng thực tế](#minh-họa-bản-vẽ-2d-và-ví-dụ-kiểm-chứng-thực-tế)
- [Ví dụ ứng dụng thực tế: Kẹp gắp song song 2 hàm dùng servo MG996R (in 3D)](#ví-dụ-ứng-dụng-thực-tế-kẹp-gắp-song-song-2-hàm-dùng-servo-mg996r-in-3d)
- [Hướng dẫn cài đặt và tích hợp MCP](#hướng-dẫn-cài-đặt-và-tích-hợp-mcp)
- [Ma trận tiêu chuẩn, bẫy mã và 8 tài liệu nguồn](#ma-trận-tiêu-chuẩn-bẫy-mã-và-8-tài-liệu-nguồn)
- [Kiểm thử và bộ chuẩn đối chiếu](#kiểm-thử-và-bộ-chuẩn-đối-chiếu)
- [Cấu trúc kho mã nguồn](#cấu-trúc-kho-mã-nguồn)

---

## Tổng quan và kiến trúc Neuro-Symbolic

Các mô hình ngôn ngữ lớn (LLM) tổng quát thường tạo ra ảo giác số liệu khi tra cứu tiêu chuẩn cơ khí: sai lệch ranh giới khoảng kích thước `ISO 286`, bỏ sót quy tắc dịch chuyển $\Delta$ cho miền dung sai lỗ, nhầm lẫn mã tiêu chuẩn `TCVN` phi cơ khí, hoặc trộn lẫn nguyên lý độc lập `ISO 8015` với quy tắc bao hình `ASME Y14.5` (Rule #1).

`mech-standards` giải quyết triệt để vấn đề này bằng kiến trúc **Neuro-Symbolic**: AI đảm nhận vai trò phân tích ngữ cảnh và điều phối, còn toàn bộ phép tra bảng, tính toán dung sai, kiểm định khung `GD&T`, tính chi tiết máy, phân tích động học cơ cấu và xuất bản vẽ 2D đều được thực thi bằng mã Python tất định trên bộ dữ liệu JSON/SQLite đã kiểm chứng.

| Tiêu chí kỹ thuật | LLM thuần | Vector RAG thuần | Neuro-Symbolic `mech-standards` |
|---|---|---|---|
| **Độ chính xác `ISO 286` / `TCVN 2245`** | Ước lượng gần đúng; hay sai biên khoảng kích thước và quy tắc $\Delta$ | Cắt đoạn văn bản làm đứt gãy bảng nhiều cột | **Tất định 100%** trên miền `(0, 3150] mm`, `IT01-IT18`, `a-zc` / `A-ZC` và ngoại lệ chú thích bảng |
| **Dung sai chung (`ISO 2768` / `TCVN 2263`)** | Dễ nhầm Phần 1 (`f, m, c, v`) với Phần 2 (`H, K, L`) | Truy xuất văn bản rời rạc, không kiểm soát khoảng `(dưới, trên]` | Tra bảng chính xác kèm cảnh báo tự động thay thế **`ISO 22081:2021`** cho Phần 2 |
| **Hiệu lực và bẫy mã tiêu chuẩn** | Dễ bịa mã `TCVN` không tồn tại hoặc lệch chuyên ngành | Tương đồng ngữ nghĩa dễ va chạm theo đầu số mã | **Sổ đăng ký 66 tiêu chuẩn** tự động gắn cờ bẫy mã (`TCVN 3743`, `7573`, `7582`, `7584`, `2244-1`) và bản đã thay thế |
| **Tách biệt hệ `GD&T` (`ISO` vs `ASME`)** | Trộn lẫn quy tắc `ISO GPS` và `ASME Y14.5` | Không thực thi được kiểm tra cấu trúc khung điều khiển đặc tính (FCF) | Tách bạch **`ISO 8015:2011`** (14 đặc tính) và **`ASME Y14.5-2018`** (12 đặc tính; từ chối `concentricity` và `symmetry` đã loại bỏ) |
| **Tra cứu điều khoản song ngữ (VI / EN)** | Khó đối chiếu điều khoản gốc | Nhạy cảm với dấu tiếng Việt và yếu ở mã tiêu chuẩn chính xác | **SQLite FTS5 `bm25()` lai** có tăng trọng số mã tiêu chuẩn chính xác và chuẩn hóa dấu tiếng Việt (`đ/Đ`) |

### Sơ đồ kiến trúc hệ thống

Hệ thống gồm ba tầng tách biệt: giao diện người dùng và tác tử AI, tầng giao thức MCP/Skill, và tầng lõi tính toán tất định kết hợp cơ sở tri thức SQLite/JSON cùng đường ống CAD tùy chọn.

```mermaid
flowchart LR
    subgraph L1["Tầng 1: Tác tử AI và Giao diện CLI"]
        IDE["Tác tử AI / IDE (Claude Desktop, Cursor, VS Code, Antigravity, Orca)"]
        CLI["Dòng lệnh cục bộ (mech-standards CLI - 30 lệnh chính)"]
    end

    subgraph L2["Tầng 2: Giao thức MCP và Kỹ năng AI"]
        MCP["Máy chủ MCP stdio: mech-standards-mcp (30 Tools, 2 Resources, 1 Prompt)"]
        SKILL["Gói AI Skill (SKILL.md + Ma trận TCVN/ISO/ASME + Quy tắc GD&T)"]
    end

    subgraph L3["Tầng 3: Lõi tính toán tất định, CSDL FTS5 và CAD tùy chọn"]
        ISO286["iso286.py (Bộ giải chính xác ISO 286-1/2 và TCVN 2244-2245)"]
        ENGINE["engine.py + p0..p3_solvers.py (28 bộ giải tiêu chuẩn, thiết kế và cơ cấu)"]
        DB["CSDL SQLite + JSON (66 tiêu chuẩn, 86 điều khoản FTS5, 42 quy tắc, 39 cơ cấu)"]
        CAD["cad/ [tùy chọn] (OpenCASCADE STEP HLR + Bố cục TCVN/ISO/ASME + DXF/SVG/PDF)"]
    end

    IDE -->|"JSON-RPC qua stdio"| MCP
    SKILL -.->|"Bắt buộc quy trình gọi công cụ trước"| IDE
    CLI -->|"Gọi trực tiếp Python"| ENGINE
    CLI -.->|"Đường ống [cad] tùy chọn"| CAD
    MCP -->|"Điều phối công cụ"| ENGINE
    MCP -.->|"2 công cụ [cad] tùy chọn"| CAD
    CAD --> ENGINE
    ENGINE --> ISO286
    ENGINE --> DB
```

### Công thức toán học cốt lõi

Các mô hình tính toán tất định được cài đặt trực tiếp trong [`iso286.py`](src/mech_standards/iso286.py), [`engine.py`](src/mech_standards/engine.py), [`p2_solvers.py`](src/mech_standards/p2_solvers.py) và [`p3_solvers.py`](src/mech_standards/p3_solvers.py):

$$
\begin{aligned}
ES(\text{lỗ}) &= -ei(\text{trục}) + \Delta, \quad \Delta = IT _ n - IT _ {n-1} \quad (\text{ISO 286-1 cho } K, M, N \le IT8;\; P\text{..}ZC \le IT7;\; 3 \lt D \le 500\thinspace\mathrm{mm}) \cr
C &= \frac{D - d}{L} = 2 \tan\left(\frac{\alpha}{2}\right), \quad S _ {\text{slope}} = \frac{C}{2} = \tan\left(\frac{\alpha}{2}\right) \quad (\text{ISO 3040:2016}) \cr
t _ {\text{total}} &= t _ {\text{geo}} + \text{Bonus}, \quad \mathrm{MMVC} _ {\text{lỗ}} = D _ {\min} - t _ {\text{geo}}, \quad \mathrm{MMVC} _ {\text{trục}} = D _ {\max} + t _ {\text{geo}} \quad (\text{ISO 2692:2021}) \cr
\frac{1}{n _ {\text{Goodman}}} &= \frac{\sigma' _ a}{S _ e} + \frac{\sigma' _ m}{S _ {ut}}, \quad \lambda = \mathrm{atan2}\left(l, \pi d _ m\right) \lt \phi' = \mathrm{atan2}\left(\mu, \cos\alpha _ n\right) \quad (\text{tự hãm vít me})
\end{aligned}
$$

---

## Danh mục 30 công cụ MCP và 30 lệnh CLI

Máy chủ MCP stdio (`mech-standards-mcp`) cung cấp **30 công cụ tất định**, **2 tài nguyên JSON** và **1 mẫu quy trình kiểm tra bản vẽ**. Mọi công cụ MCP đều có lệnh tương ứng trên CLI `mech-standards` (ngoài ra CLI cung cấp thêm lệnh tiện ích `build-db --rebuild` để tái tạo tệp chỉ mục SQLite FTS5). Các lỗi tham số đầu vào được phản hồi rõ ràng qua MCP `ToolError` (`is_error: true`).

### Nhóm 1: Lõi bản vẽ và tiêu chuẩn (9 công cụ)

| # | Công cụ MCP | Lệnh CLI | Tham số chính | Chức năng tất định |
| :---: | --- | --- | --- | --- |
| 1 | `resolve_standard` | `resolve` | `code_or_query` | Tra cứu mã `TCVN` / `ISO` / `ASME` / `BS`, hiệu lực tại Việt Nam, bản ISO tương đương, ấn bản mới nhất, tiêu chuẩn thay thế và cảnh báo bẫy mã |
| 2 | `lookup_tolerance_zone` | `zone` | `nominal_mm`, `zone` | Tính chính xác sai lệch giới hạn lỗ/trục (`μm` và `mm`), kích thước giới hạn và ghi chú quy tắc $\Delta$ theo `ISO 286` / `TCVN 2245` |
| 3 | `lookup_fit` | `fit` | `nominal_mm`, `hole_or_fit`, `shaft_zone?` | Giải lắp ghép lỗ-trục: loại lắp (lỏng, trung gian, chặt), hệ thống lắp (hệ lỗ/hệ trục), độ hở/độ dôi cực đại-cực tiểu và dung sai lắp ghép |
| 4 | `lookup_general_tolerance` | `general` | `nominal_mm`, `tolerance_class`, `category?` | Tra dung sai chung `TCVN 2263-1/2` (`ISO 2768-1/2`: `f, m, c, v` và `H, K, L`) kèm cảnh báo `ISO 22081:2021` cho Phần 2 |
| 5 | `calc_taper` | `taper` | `large_diameter_mm?`, `small_diameter_mm?`, `length_mm?`, `taper_ratio?`, `included_angle_deg?`, `half_angle_deg?` | Tính tỷ lệ độ côn `1:k`, độ dốc, góc côn $2\alpha$ và nửa góc côn $\alpha$ (độ thập phân và độ-phút-giây) theo `ISO 3040:2016` / `TCVN 4367:1986` |
| 6 | `calc_bonus_tolerance` | `bonus` | `feature_type`, `min_size_mm`, `max_size_mm`, `actual_size_mm`, `geometric_tolerance_mm`, `modifier?`, `system?` | Tính dung sai thưởng và điều kiện ảo (`MMVC`/`LMVC`) cho `MMR`/`LMR` (`ISO 2692:2021`) hoặc `MMC`/`LMC` (`ASME Y14.5-2018`) |
| 7 | `verify_gdt_frame` | `gdt` | `characteristic`, `tolerance_mm`, `system?`, `datums?`, `diameter_zone?`, `material_modifier?`, `applied_to?`, `extra_modifiers?` | Kiểm định tính hợp lệ của khung điều khiển đặc tính `GD&T` theo `ISO GPS` hoặc `ASME Y14.5-2018` (luật chuẩn datum, vùng `Ø`, ký hiệu bổ sung) |
| 8 | `lookup_surface_texture` | `surface` | `ra_um?`, `n_grade?`, `legacy_tcvn_class?`, `process?`, `application?` | Tra chiều dài chuẩn $l _ r$ và chiều dài đánh giá $l _ n$, cấp nhám `N`, quy đổi 14 cấp `TCVN 2511:1995`, phương pháp gia công và lưu ý `ISO 21920:2021` |
| 9 | `search_standards_clauses` | `search` | `query`, `system?`, `domain?`, `limit?` | Tìm kiếm toàn văn lai SQLite FTS5 `bm25()` trên **86 điều khoản song ngữ** có ưu tiên mã tiêu chuẩn chính xác và chuẩn hóa dấu tiếng Việt |

### Nhóm 2: CAD 3D `.STEP` sang bản vẽ 2D (2 công cụ, gói tùy chọn `[cad]`)

| # | Công cụ MCP | Lệnh CLI | Tham số chính | Chức năng tất định |
| :---: | --- | --- | --- | --- |
| 10 | `inspect_step_model` | `inspect-step` | `step_path`, `material?` | Đọc mô hình B-Rep `.STEP`/`.STP`/`.IGES` qua OpenCASCADE; trích xuất hộp bao, thể tích (`mm³`), diện tích (`mm²`), khối lượng (`kg`), lỗ trong, trụ ngoài, bo góc, mặt côn và mặt chuẩn ứng viên (`A`, `B`, `C`) |
| 11 | `export_step_drawing` | `export-drawing` | `step_path`, `output_dir`, `title?`, `drawing_no?`, `material?`, `sheet_size?`, `scale?`, `system?`, `general_tol_class?`, `general_geo_class?`, `default_ra_um?`, `feature_tolerances?`, `gdt_callouts?`, `formats?` | Chiếu HLR OpenCASCADE xuất bản vẽ kỹ thuật `.DXF` (AutoCAD R2010), `.SVG` vector độc lập và `.PDF` tỷ lệ thực trên khổ `A3`/`A4` |

**Đặc tính kỹ thuật đường ống CAD 3D sang 2D (`src/mech_standards/cad/`):**

- **Hệ phương pháp chiếu:** hỗ trợ phương pháp chiếu góc thứ nhất (**Method E** theo `TCVN 7582-2:2006` / `ISO 5456-2`) và phương pháp chiếu góc thứ ba (**Method A** theo `ASME`), kèm hình chiếu trục đo Isometric và biểu tượng phương pháp chiếu dạng vector trong khung tên.
- **7 layer chuẩn CAD trong tệp `.DXF`:** `OUTLINE` (nét liền đậm `0.50 mm`), `HIDDEN` (nét đứt `0.25 mm`), `CENTER` (nét gạch chấm mảnh `0.18 mm`), `DIM` (đường kích thước `0.25 mm`), `GDT` (khung dung sai hình học `0.25 mm`), `TITLEBLOCK` (khung bản vẽ và khung tên `0.35 mm`), `TEXT` (chữ kỹ thuật `0.25 mm`).
- **Bố cục chống va chạm và khung tên chuẩn:** tự động chọn tỷ lệ theo `TCVN 7286:2003`, kiểm tra vùng bao chống chồng chéo cho hình chiếu, đường kích thước và tối đa 4 khung `GD&T` xếp chồng; dựng khung bản vẽ `TCVN 7285:2003` và khung tên `185 x 55 mm` theo `TCVN 3821:2008`; tích hợp trực tiếp sai lệch `ISO 286`, cảnh báo `ISO 22081:2021`, kiểm định `verify_gdt_frame` và yêu cầu nhám `ISO 21920`.

### Nhóm 3 (P0): Dung sai chuỗi, ren, then, ổ lăn, côn, vật liệu và checklist (7 công cụ)

| # | Công cụ MCP | Lệnh CLI | Tham số chính | Chức năng tất định |
| :---: | --- | --- | --- | --- |
| 12 | `solve_dimension_chain` | `chain` | `links`, `mode?`, `target_closing_tol_mm?`, `allocation_method?`, `confidence_k?` | Giải chuỗi kích thước 1 chiều: bài toán thuận (đổi lẫn hoàn toàn và xác suất RSS) và bài toán nghịch (phân bổ cùng cấp chính xác IT có khâu bồi thường hoặc phân bổ đều) |
| 13 | `lookup_metric_thread` | `thread` | `designation`, `tolerance_class?` | Tra ren hệ mét bước thô (`M1.6-M64`) và bước mịn theo `ISO 261`/`724`/`965-1` và `TCVN 1917`: đường kính trung bình $d _ 2$, đường kính chân $d _ 1$, giới hạn ren ngoài/trong, mũi khoan tạo ren `BS 1157`, lỗ thoát `ISO 273` và lỗ bậc đầu chìm `DIN 912` |
| 14 | `lookup_key_keyway` | `keyway` | `shaft_diameter_mm`, `fit_type?` | Tra tiết diện then bằng `b x h`, chiều sâu rãnh trục `t1` và rãnh bạc `t2` theo `DIN 6885-A` / `TCVN 2261` kết hợp giải trực tiếp giới hạn `ISO 286` cho kiểu lắp `free`, `normal`, `tight` |
| 15 | `lookup_bearing_fit` | `bearing-fit` | `bore_mm`, `outer_diameter_mm?`, `load_type?`, `load_intensity?`, `bearing_type?` | Chọn miền dung sai lắp ghép trục và lỗ vỏ cho ổ lăn theo `ISO 492` / `TCVN 1484` kèm sai lệch `ISO 286` (`μm`) theo dạng tải vòng trong/vòng ngoài |
| 16 | `lookup_standard_taper` | `std-taper` | `designation` | Tra kích thước côn tiêu chuẩn máy công cụ: côn Morse (`MT0-MT7`), côn `ISO 7:24` (`ISO30-ISO50`), Brown & Sharpe (`BS1-BS12`) và côn hệ mét `1:20` (`ME4-ME200`) |
| 17 | `lookup_material` | `material` | `query` | Tra cơ tính kỹ thuật (khối lượng riêng, mô đun đàn hồi $E$, hệ số Poisson $\nu$, giới hạn chảy, giới hạn bền kéo, độ cứng, ứng dụng) cho 11 vật liệu cơ khí thông dụng (thép cacbon, thép hợp kim, thép không gỉ, gang, hợp kim nhôm và đồng) |
| 18 | `get_drawing_review_checklist` | `checklist` | `drawing_type?` | Truy xuất **42 quy tắc kiểm tra bản vẽ** theo nhóm `all`, `general`, `manufacturing`, `assembly`, `schematic` tổng hợp từ tài liệu HCMUTE, Trịnh Chất Tập 2 và `TCVN`/`ISO` |

### Nhóm 4 (P1): Sổ tay lắp ghép hộp giảm tốc, then hoa và bánh răng (4 công cụ)

| # | Công cụ MCP | Lệnh CLI | Tham số chính | Chức năng tất định |
| :---: | --- | --- | --- | --- |
| 19 | `lookup_machine_joint_fit` | `joint-fit` | `joint_type`, `nominal_mm`, `load_condition?` | Chọn kiểu lắp chuẩn cho mối ghép hộp giảm tốc và máy công nghiệp (`H7/k6`, `H7/m6`, `H7/e8`, `H7/s6`, ...) theo Trịnh Chất Tập 2 Chương 20 kèm sai lệch `ISO 286`, yêu cầu `Ra` và `GD&T` |
| 20 | `lookup_spline_fit` | `spline` | `nominal_d_mm`, `series?`, `centering?`, `fit_type?` | Tra mối ghép then hoa răng chữ nhật (`TCVN 2324:1978` / `ISO 14:1982`) dãy nhẹ/trung bình/nặng, ký hiệu `z x d x D x b`, kiểu định tâm và sai lệch `ISO 286` |
| 21 | `lookup_gear_accuracy` | `gear-accuracy` | `accuracy_spec?`, `module_mm?`, `pitch_diameter_mm?`, `peripheral_velocity_ms?`, `gear_type?` | Giải mã ký hiệu cấp chính xác bánh răng trụ (`TCVN 1067:1984` / `GOST 1643-81` / `ISO 1328-1`, ví dụ `8-7-7-C`), đề xuất cấp chính xác theo vận tốc vòng và tra bảng $F _ p$, $F _ r$, $f _ {pt}$, $f _ f$, $F _ \beta$, $j _ {n\min}$, $\pm f _ a$ |
| 22 | `calc_gearbox_housing_dims` | `housing-dims` | `center_distance_aw_mm`, `stages?` | Tính kết cấu vỏ hộp giảm tốc đúc gang theo khoảng cách trục $a _ w$ (Trịnh Chất Tập 2 Bảng 18-1..18-7): chiều dày thành $\delta$, $\delta _ 1$, gân tăng cứng $e$, quy tròn bu lông nền/bích `d1..d5` (`M6-M36`), chiều rộng bích, khe hở, nắp cửa thăm và nút tháo dầu |

### Nhóm 5 (P2): Thiết kế chi tiết máy lõi (5 công cụ)

| # | Công cụ MCP | Lệnh CLI | Tham số chính | Chức năng tất định |
| :---: | --- | --- | --- | --- |
| 23 | `calc_shaft_design` | `shaft-design` | `torque_nm?`, `power_kw?`, `speed_rpm?`, `bending_moment_nm?`, `sut_mpa?`, `sy_mpa?`, `ma_nm?`, `tm_nm?`, `surface_finish?`, `reliability_pct?`, `kf?`, `kfs?`, `diameter_mm?`, `target_safety_factor?`, `criterion?` | Tính sơ bộ đường kính trục ($d _ {sb}$, $M _ {td}$ theo Trịnh Chất Tập 1 Chương 10) và kiểm nghiệm/chọn đường kính theo bền mỏi Shigley (hệ số Marin, hội tụ chính xác $k _ b(d)$, tiêu chuẩn `DE-Goodman`, `DE-ASME-Elliptic`, `DE-Soderberg`, `DE-Gerber` và kiểm tra chảy dẻo `Langer`) |
| 24 | `calc_bolted_joint` | `bolted-joint` | `thread_size`, `property_class?`, `joint_type?`, `torque_coeff_k?`, `external_load_kn?`, `stiffness_c?`, `kb_kn_mm?`, `km_kn_mm?` | Tính mối ghép bu lông chịu kéo `ISO 898-1` (`M5-M36`, cấp bền `4.6-12.9`): lực xiết trước $F _ i$, mô men xiết $T = K F _ i d$, độ cứng mối ghép $C$, hệ số an toàn bền thử $n _ p$, quá tải $n _ L$ và tách mặt ghép $n _ 0$ |
| 25 | `calc_bearing_life` | `bearing-life` | `bearing_type?`, `radial_load_kn?`, `axial_load_kn?`, `speed_rpm?`, `X?`, `Y?`, `V?`, `kt?`, `kd?`, `reliability_pct?`, `dynamic_rating_c_kn?`, `target_life_hours?` | Tính tải trọng động quy ước $Q$, hệ số tin cậy $a _ 1$ (`90-99.95%` theo `ISO 281:2007`), tuổi thọ danh định $L _ {10}$, $L _ {10h}$, $L _ {na}$, $L _ {nah}$ và khả năng tải động yêu cầu $C _ {\text{req}}$ |
| 26 | `calc_gear_geometry_forces` | `gear-design` | `module_n_mm`, `z1`, `z2`, `helix_angle_deg?`, `pressure_angle_deg?`, `face_width_mm?`, `torque1_nm?`, `power_kw?`, `speed1_rpm?`, `x1?`, `x2?` | Tính hình học bánh răng trụ răng thẳng/răng nghiêng (kiểm tra mô đun chuẩn `ISO 54`, đường kính chia/đỉnh/đáy, khoảng cách trục $a _ w$, hệ số trùng khớp $\varepsilon _ \alpha$, $\varepsilon _ \beta$), lực ăn khớp ($F _ t$, $F _ r$, $F _ a$), vận tốc vòng và đề xuất cấp chính xác `TCVN 1067` |
| 27 | `calc_vbelt_drive` | `vbelt-drive` | `profile`, `d1_mm`, `ratio?`, `d2_mm?`, `speed1_rpm?`, `power_kw?`, `slip_factor?`, `target_center_distance_mm?` | Thiết kế hình học bộ truyền đai thang thường (`Z/O`, `A`, `B`, `C`, `D`, `E` theo `ISO 4184` / Trịnh Chất Tập 1 Chương 4): kiểm tra $d _ {1\min}$, $v _ {\max}$, khe hở bánh đai, quy tròn chuẩn $d _ 2$ và chiều dài đai $L$, tính khoảng cách trục chính xác $a$, góc ôm $\alpha _ 1 \ge 120^\circ$ và lực vòng $F _ t$ |

### Nhóm 6 (P3): Thư viện và động học cơ cấu (3 công cụ)

| # | Công cụ MCP | Lệnh CLI | Tham số chính | Chức năng tất định |
| :---: | --- | --- | --- | --- |
| 28 | `lookup_mechanism` | `mechanism` | `mechanism_id?`, `query?`, `category?`, `input_motion?`, `output_motion?`, `motion_conversion?`, `limit?` | Tra cứu và lọc song ngữ Việt-Anh trong **39 cơ cấu thuộc 7 họ** (cơ cấu thanh, chuyển động gián đoạn, cam-cần đẩy, bánh răng-truyền động, khớp nối-ly hợp-phanh, vít me-tuyến tính, lò xo-đàn hồi) |
| 29 | `calc_four_bar_linkage` | `four-bar` | `ground_mm`, `input_link_mm`, `coupler_mm`, `output_link_mm`, `crank_angle_deg?`, `assembly_mode?` | Phân loại đầy đủ 6 chế độ Grashof, tính góc truyền cực trị (kiểm tra vùng khuyến nghị $40^\circ \le \mu \le 140^\circ$) và giải chính xác phương trình khép vòng hai nhánh mở/chéo (sai số khép vòng $\lt 10^{-9}\thinspace\mathrm{mm}$) |
| 30 | `calc_mechanism_kinematics` | `mech-kinematics` | `mechanism_type`, `n_slots?`, `crank_radius_mm?`, `crank_rpm?`, `rod_length_mm?`, `crank_angle_deg?`, `offset_mm?`, `pitch_diameter_mm?`, `pitch_mm?`, `axial_load_n?`, `friction_coeff?`, `starts?`, `thread_angle_deg?`, `collar_friction_coeff?`, `collar_diameter_mm?` | Giải động học và lực tất định cho 3 cơ cấu kinh điển: **cơ cấu Man ngoài (`geneva_external`)**, **tay quay con trượt đồng tâm/lệch tâm (`slider_crank`)** và **vít me lực ren vuông/hình thang/Acme (`power_screw`)** |

### Tài nguyên MCP, Prompt và lệnh tiện ích

| Thành phần | Định danh / Lệnh | Vai trò |
| --- | --- | --- |
| **MCP Resource 1** | `mech-standards://registry/summary` | Trả về JSON tổng hợp toàn bộ 66 tiêu chuẩn đã đăng ký và trạng thái hiệu lực |
| **MCP Resource 2** | `mech-standards://gdt/iso-vs-asme` | Trả về bảng đối chiếu có cấu trúc giữa `ISO GPS` (`ISO 8015` / `ISO 1101`) và `ASME Y14.5-2018 (R2024)` |
| **MCP Prompt 1** | `review_mechanical_drawing` | Mẫu quy trình soát xét bản vẽ cơ khí bắt buộc xác nhận hệ tiêu chuẩn và gọi công cụ tất định trước khi kết luận |
| **Lệnh tiện ích CLI** | `mech-standards build-db --rebuild` | Khởi tạo hoặc tái lập cơ sở dữ liệu chỉ mục SQLite FTS5 cục bộ từ nguồn JSON |

---

## Minh họa bản vẽ 2D và ví dụ kiểm chứng thực tế

### Bản vẽ kỹ thuật 2D kiểm chứng đầu-cuối (`BV-CK-LBR-01`)

Bản vẽ khổ `A3` dưới đây (*Giá đỡ chữ L*, vật liệu thép `C45`, tỷ lệ `1:1`, phương pháp chiếu góc thứ nhất **Method E** theo `TCVN 7582-2:2006`) được kiểm chứng toàn bộ dung sai, lắp ghép, khung `GD&T` và độ nhám bề mặt bằng các công cụ tất định của `mech-standards`.

![Bản vẽ kỹ thuật Giá đỡ chữ L chuẩn TCVN / ISO GPS, khổ A3, tỷ lệ 1:1](docs/assets/l-bracket-tcvn-iso.svg)

| Đặc trưng trên bản vẽ | Công cụ MCP | Kết quả kiểm chứng tất định | Tiêu chuẩn áp dụng |
|---|---|---|---|
| **Lỗ chính xác `Ø20 H7`** | `lookup_tolerance_zone(20, "H7")` | `ES = +21 μm`, `EI = 0 μm`; giới hạn `20.000-20.021 mm` (`IT7 = 21 μm`, khoảng `(18, 30]`) | `TCVN 2245:1999` / `ISO 286-2:2010` |
| **Lắp ghép chốt đề xuất `Ø20 H7/g6`** | `lookup_fit(20, "H7/g6")` | **Lắp lỏng** (hệ lỗ): trục `g6` = `-7 / -20 μm`; $S _ {\max} = 41\thinspace\mu\mathrm{m}$, $S _ {\min} = 7\thinspace\mu\mathrm{m}$, $T _ f = 34\thinspace\mu\mathrm{m}$ | `TCVN 2244-2245:1999` / `ISO 286-1/2:2010` |
| **Dung sai chung kích thước (`m`)** | `lookup_general_tolerance(D, "m", category)` | Khoảng `(30, 120]`: `±0.3 mm`; khoảng `(6, 30]`: `±0.2 mm`; bán kính/vát mép `R8` `(6, ∞)`: `±1.0 mm` | `TCVN 2263-1:2007` / `ISO 2768-1:1989` |
| **Dung sai chung hình học (`K`)** | `lookup_general_tolerance(80, "K", category)` | Độ phẳng `(30, 100]`: `0.2 mm`; độ vuông góc `(0, 100]`: `0.4 mm` kèm cảnh báo chuyển sang `ISO 22081:2021` cho bản vẽ ISO mới | `TCVN 2263-2:2007` / `ISO 22081:2021` |
| **3 khung `GD&T` đã xác thực** | `verify_gdt_frame(..., system="ISO")` | `[ ⏥ \| 0.05 ]` (mặt chuẩn A), `[ ⊥ \| 0.05 \| A ]` (mặt chuẩn B), `[ ⊥ \| Ø0.03 Ⓜ \| B ]` (trục lỗ tại MMR): đều `valid: true` | `TCVN 5906:2007` / `ISO 1101:2017` / `ISO 8015:2011` |
| **Dung sai thưởng MMR (đo thực `Ø20.015 mm`)** | `calc_bonus_tolerance("hole", 20.0, 20.021, 20.015, 0.03, "M", "ISO")` | `MMS = 20.000 mm`, `Bonus = +0.015 mm`, dung sai vuông góc tổng cho phép `Ø0.045 mm`, **`MMVC = 19.970 mm`** | `ISO 2692:2021` |
| **Độ nhám bề mặt (`Ra 1.6` và `Ra 6.3`)** | `lookup_surface_texture(ra_um=...)` | `Ra 1.6` (`N7`, $l _ r = 0.8\thinspace\mathrm{mm}$, $l _ n = 4.0\thinspace\mathrm{mm}$); `Ra 6.3` (`N9`, $l _ r = 2.5\thinspace\mathrm{mm}$, $l _ n = 12.5\thinspace\mathrm{mm}$); lưu ý quy tắc `max-rule` của `ISO 21920-1:2021` | `TCVN 5707:2007` / `ISO 21920-1/2/3:2021` |

### Ví dụ lệnh CLI và đầu ra JSON thực tế

CLI `mech-standards` hỗ trợ cờ toàn cục `--format {json,compact,text}` (mặc định `json`) đặt trước lệnh con. Các kết quả JSON dưới đây được ghi nhận trực tiếp từ thực thi lệnh thực tế.

#### 1. Giải lắp ghép trung gian `Ø40 H7/k6` (`fit`)

```bash
mech-standards --format compact fit 40 H7/k6
```

```json
{"nominal_mm":40.0,"fit":"H7/k6","fit_type":"transition","fit_type_vi":"Lắp trung gian","fit_basis":"hole_basis","hole":{"nominal_mm":40.0,"zone":"H7","feature_type":"hole","letter":"H","grade":"IT7","it_um":25,"upper_um":25,"lower_um":0,"upper_mm":0.025,"lower_mm":0.0,"max_size_mm":40.025,"min_size_mm":40.0,"mean_size_mm":40.0125,"delta_um":0,"main_step_mm":"(30, 50]","sub_step_mm":"(30, 40]","notes":[],"standards":{"tcvn":["TCVN 2244:1999","TCVN 2245:1999"],"iso":["ISO 286-1:2010","ISO 286-2:2010"]}},"shaft":{"nominal_mm":40.0,"zone":"k6","feature_type":"shaft","letter":"k","grade":"IT6","it_um":16,"upper_um":18,"lower_um":2,"upper_mm":0.018,"lower_mm":0.002,"max_size_mm":40.018,"min_size_mm":40.002,"mean_size_mm":40.01,"delta_um":0,"main_step_mm":"(30, 50]","sub_step_mm":"(30, 40]","notes":[],"standards":{"tcvn":["TCVN 2244:1999","TCVN 2245:1999"],"iso":["ISO 286-1:2010","ISO 286-2:2010"]}},"max_clearance_um":23,"min_clearance_um":-18,"max_interference_um":18,"min_interference_um":0,"max_clearance_mm":0.023,"min_clearance_mm":-0.018,"max_interference_mm":0.018,"min_interference_mm":0.0,"fit_tolerance_um":41,"standards":{"tcvn":["TCVN 2244:1999","TCVN 2245:1999"],"iso":["ISO 286-1:2010","ISO 286-2:2010"]}}
```

#### 2. Phát hiện bẫy mã tiêu chuẩn phi cơ khí `TCVN 3743` (`resolve`)

```bash
mech-standards --format compact resolve "TCVN 3743"
```

```json
{"found":true,"match_type":"alias","query":"TCVN 3743","standard":{"code":"TCVN 3743:1983","year":"1983","title_vi":"Chiếu sáng nhân tạo các nhà công nghiệp và công trình công nghiệp","title_en":"Artificial lighting for industrial buildings and facilities (NON-MECHANICAL TRAP)","domain":"non_mechanical","system":"NON_MECHANICAL","status_vn":"non_mechanical_trap","iso_equivalent":null,"latest_iso":null,"iso_status":"not_applicable","replaces":[],"replaced_by":[],"aliases":["TCVN 3743","TCVN 3743-83"],"warnings":["NON-MECHANICAL TRAP: TCVN 3743:1983 is Industrial Artificial Lighting, NOT welding symbols! For welding symbols use TCVN 3746:1983 (legacy active) or ISO 2553:2019."],"official_urls":[]},"related":[]}
```

#### 3. Thiết kế trục theo độ bền mỏi DE-Goodman (`shaft-design`)

```bash
mech-standards --format compact shaft-design --torque 120 --moment 180 --sut 650 --sy 450 --finish machined --sf 2.0
```

```json
{"mode":"fatigue_and_preliminary","preliminary_trinh_chat":{"torque_nm":120.0,"torque_nmm":120000.0,"bending_moment_nm":180.0,"allowable_tau_mpa":20.0,"allowable_sigma_mpa":null,"d_sb_mm":31.0723,"m_td_nm":207.8461,"m_td_nmm":207846.1,"d_mtd_mm":null,"standard_diameter_mm":32.0,"formula_notes":"d_sb = cbrt(T_Nmm/(0.2*[tau])), M_td = sqrt(M^2 + 0.75*T^2), d_j = cbrt(M_td/(0.1*[sigma]))"},"fatigue_shigley":{"evaluated_diameter_mm":30.0,"evaluation_mode":"sized_to_standard_diameter","criterion_selected":"goodman","target_safety_factor":2.0,"material":{"sut_mpa":650.0,"sy_mpa":450.0,"se_prime_mpa":325.0},"loads_nm":{"Ma":180.0,"Mm":0.0,"Ta":0.0,"Tm":120.0,"Kf":1.0,"Kfs":1.0},"marin_factors":{"surface_finish":"machined","ka":0.8105,"kb":0.8636,"kc":1.0,"kd":1.0,"ke":0.814,"reliability_pct":99.0,"temperature_c":20.0,"se_mpa":185.174},"stresses_mpa":{"sigma_a_vm":67.906,"sigma_m_vm":39.206,"sigma_max_vm":78.411},"safety_factors":{"de_goodman":2.3417,"de_asme_elliptic":2.6531,"de_soderberg":2.2034,"de_gerber":2.6569,"langer_yield":5.739,"langer_yield_conservative":4.2012},"minimum_diameter_mm":{"de_goodman":28.4161,"de_asme_elliptic":27.2137,"langer_yield":21.1116,"selected_criterion":28.4161,"governing":28.4161,"recommended_standard_mm":30.0},"passes_target_safety_factor":true},"recommended_standard_diameter_mm":30.0,"warnings":[]}
```

#### 4. Động học cơ cấu Man ngoài Geneva và kiểm tra tự hãm vít me lực (`mech-kinematics`)

```bash
# Cơ cấu Man ngoài 6 rãnh, bán kính tay quay 50 mm, tốc độ 120 vòng/phút
mech-standards --format compact mech-kinematics geneva_external --n-slots 6 --crank-radius 50 --rpm 120
```

```json
{"mechanism_type":"geneva_external","inputs":{"n_slots":6,"crank_radius_mm":50.0,"crank_rpm":120.0},"geometry":{"half_angle_beta0_deg":30.0,"ratio_m":2.0,"center_distance_mm":100.0,"wheel_radius_mm":86.60254,"min_slot_depth_centerline_mm":36.60254},"timing":{"wheel_index_angle_deg":60.0,"crank_indexing_angle_deg":120.0,"crank_dwell_angle_deg":240.0,"indexing_ratio":0.333333,"dwell_ratio":0.666667},"kinematics":{"crank_omega_rad_s":12.566371,"max_wheel_omega_ratio":1.0,"max_wheel_omega_rad_s":12.566371,"entry_exit_alpha_ratio":0.57735,"entry_exit_alpha_rad_s2":91.1715,"peak_alpha_crank_angle_deg":22.903062,"max_wheel_alpha_ratio":1.349637,"max_wheel_alpha_rad_s2":213.126176},"warnings":[]}
```

```bash
# Vít me lực ren vuông: dm = 29.5 mm, bước p = 5 mm, tải dọc trục F = 6400 N, hệ số ma sát 0.08
mech-standards --format compact mech-kinematics power_screw --pitch-dia 29.5 --pitch 5 --load 6400 --mu 0.08 --thread-angle 0 --collar-mu 0.08 --collar-dia 40
```

```json
{"mechanism_type":"power_screw","inputs":{"pitch_diameter_mm":29.5,"pitch_mm":5.0,"starts":1,"axial_load_n":6400.0,"friction_coeff":0.08,"thread_angle_deg":0.0,"collar_friction_coeff":0.08,"collar_diameter_mm":40.0},"geometry":{"thread_profile_hint":"square_thread","lead_mm":5.0,"lead_angle_deg":3.088161,"half_thread_angle_deg":0.0,"effective_friction_coeff":0.08,"effective_friction_angle_deg":4.573921},"torques_nm":{"raising_thread_nm":12.699771,"lowering_thread_nm":2.448474,"collar_nm":10.24,"total_raising_nm":22.939771,"total_lowering_nm":12.688474},"self_locking":{"is_self_locking":true,"margin_deg":1.48576},"efficiency":{"thread_efficiency":0.401028,"thread_efficiency_pct":40.1028,"overall_efficiency":0.222014,"overall_efficiency_pct":22.2014},"warnings":["Marginal self-locking safety margin (1.49 deg < 2.0 deg): vibration or reduced lubrication friction could cause unintended backdriving."]}
```

#### 5. Phân tích và xuất bản vẽ 2D từ mô hình 3D `.STEP` (gói `[cad]`)

```bash
# Kiểm tra hình học 3D, khối lượng và lỗ/trục/mặt côn trên tệp STEP
mech-standards inspect-step part.step --material C45

# Xuất đồng thời bản vẽ .DXF, .SVG, .PDF chuẩn TCVN/ISO (Method E, A3, khung tên TCVN 3821:2008)
mech-standards export-drawing part.step --out ./drawings \
  --title "GIA DO CHU L" --drawing-no BV-CK-LBR-01 \
  --material C45 --sheet A3 --scale auto --system ISO \
  --tol-class m --geo-class K --ra 6.3 \
  --feature-tol 20=H7 --formats dxf,svg,pdf
```

---

## Ví dụ ứng dụng thực tế: Kẹp gắp song song 2 hàm dùng servo MG996R (in 3D)

Bên cạnh kiểm chứng đơn lẻ từng chi tiết, kho mã nguồn cung cấp trọn bộ ví dụ thực tế cụm **kẹp gắp song song 2 hàm dùng servo MG996R tối ưu cho in 3D FDM** tại [`examples/servo-gripper/`](examples/servo-gripper/README.md). Toàn bộ mô hình 3D tham số được dựng bằng `build123d` (không lưu tệp nhị phân `.step`/`.stl`/`.glb` nặng trong Git; người dùng có thể tái sinh cục bộ bằng script sạch đường dẫn), kèm 7 bản vẽ kỹ thuật PDF khổ `A3` chuẩn `ISO 2768-mK` và đối chiếu trực tiếp với các công cụ `mech-standards`.

### Kết xuất 3D đa góc nhìn và kiểm chứng động học 3 trạng thái

![Kết xuất 3D đa góc nhìn cụm kẹp gắp song song MG996R](docs/assets/examples/servo-gripper/preview_sheet.png)

![Kiểm chứng động học 3 trạng thái đóng, trung gian và mở của cụm kẹp gắp MG996R](docs/assets/examples/servo-gripper/kinematics_poses.png)

### Thông số thiết kế và kết quả kiểm chứng cụm lắp

Số liệu tổng hợp trực tiếp từ hồ sơ [`examples/servo-gripper/design_summary.json`](examples/servo-gripper/design_summary.json) và mã nguồn tham số [`build_gripper.py`](examples/servo-gripper/scripts/build_gripper.py):

| Hạng mục thiết kế | Giá trị kiểm chứng | Tiêu chuẩn và công cụ `mech-standards` liên quan |
| --- | --- | --- |
| **Hành trình kẹp 2 hàm song song** | Đóng: `0.09 mm` ($\theta = 8^\circ$); Trung gian: `36.58 mm` ($\theta = 35^\circ$); Mở: `64.53 mm` ($\theta = 65^\circ$) | Cơ cấu 4 khâu song song (`calc_four_bar_linkage`, `lookup_mechanism`) |
| **Kích thước bao cụm lắp (`mm`)** | Đóng: `89.09 x 132.59 x 50.3`; Trung gian: `125.58 x 125.4 x 50.3`; Mở: `153.53 x 108.75 x 50.3` | Kiểm tra **0 va chạm** ở cả 3 trạng thái đóng / trung gian / mở |
| **Bộ truyền bánh răng thân khai (`1:1`)** | $m = 1.5\thinspace\mathrm{mm}$, $Z = 18$, $\alpha = 20^\circ$, $d = 27.0\thinspace\mathrm{mm}$, $a = 27.4\thinspace\mathrm{mm}$ (bù khe hở FDM `+0.4 mm`) | `calc_gear_geometry_forces` (`ISO 54`), `lookup_gear_accuracy` (`TCVN 1067`) |
| **Dung sai chung và soát xét bản vẽ** | `ISO 2768-mK` (`TCVN 2263-1/2`); 1 bản vẽ lắp kèm BOM + 6 bản vẽ chế tạo cho 7 chi tiết in 3D (không vẽ riêng servo COTS) | `lookup_general_tolerance`, `get_drawing_review_checklist` (42 quy tắc) |

| Chi tiết chế tạo (in 3D) | Kích thước bao `bbox_mm` (`X x Y x Z`) | Thể tích (`cm³`) | Số lượng | Bản vẽ kỹ thuật PDF |
| --- | --- | :---: | :---: | --- |
| `Base_Plate` (Thân đế gắn servo) | `81.4 x 67.65 x 16.3` | `21.31` | `1` | [`BV-02_Base_Plate.pdf`](examples/servo-gripper/drawings/BV-02_Base_Plate.pdf) |
| `Top_Retainer_Plate` (Tấm nắp giữ trục trên) | `79.4 x 44.0 x 4.4` | `9.97` | `1` | [`BV-03_Top_Retainer_Plate.pdf`](examples/servo-gripper/drawings/BV-03_Top_Retainer_Plate.pdf) |
| `Drive_Gear` (Bánh răng chủ động và tay quay) | `29.99 x 62.35 x 6.0` | `3.96` | `1` | [`BV-04_Drive_Gear.pdf`](examples/servo-gripper/drawings/BV-04_Drive_Gear.pdf) |
| `Driven_Gear` (Bánh răng bị động và tay quay) | `29.69 x 62.49 x 6.0` | `4.8` | `1` | [`BV-05_Driven_Gear.pdf`](examples/servo-gripper/drawings/BV-05_Driven_Gear.pdf) |
| `Parallel_Link` (Thanh truyền song song) | `11.0 x 53.0 x 6.0` | `2.32` | `2` | [`BV-06_Parallel_Link.pdf`](examples/servo-gripper/drawings/BV-06_Parallel_Link.pdf) |
| `Gripper_Jaw_R` (Má kẹp phải) | `44.5 x 59.0 x 16.8` | `8.07` | `1` | [`BV-07_Gripper_Jaw.pdf`](examples/servo-gripper/drawings/BV-07_Gripper_Jaw.pdf) |
| `Gripper_Jaw_L` (Má kẹp trái đối xứng) | `44.5 x 59.0 x 16.8` | `8.07` | `1` | [`BV-07_Gripper_Jaw.pdf`](examples/servo-gripper/drawings/BV-07_Gripper_Jaw.pdf) |

### Bản vẽ lắp chuẩn `ISO 2768-mK` (`BV-01_Assembly`) và bộ 7 bản vẽ PDF

![Bản vẽ lắp cụm kẹp gắp song song servo MG996R chuẩn ISO 2768-mK kèm BOM](docs/assets/examples/servo-gripper/BV-01_Assembly.png)

| Mã bản vẽ | Nội dung bản vẽ (khổ A3, chuẩn `ISO 2768-mK`) | Tỷ lệ | Tệp PDF |
| :---: | --- | :---: | --- |
| `BV-01` | Cụm kẹp gắp song song dùng servo MG996R (kèm bảng kê BOM) | `1:1` | [`BV-01_Assembly.pdf`](examples/servo-gripper/drawings/BV-01_Assembly.pdf) |
| `BV-02` | Thân đế gắn servo MG996R (`Base_Plate`) | `1.5:1` | [`BV-02_Base_Plate.pdf`](examples/servo-gripper/drawings/BV-02_Base_Plate.pdf) |
| `BV-03` | Tấm nắp giữ trục trên (`Top_Retainer_Plate`) | `1.8:1` | [`BV-03_Top_Retainer_Plate.pdf`](examples/servo-gripper/drawings/BV-03_Top_Retainer_Plate.pdf) |
| `BV-04` | Bánh răng chủ động và tay quay (`Drive_Gear`) | `2:1` | [`BV-04_Drive_Gear.pdf`](examples/servo-gripper/drawings/BV-04_Drive_Gear.pdf) |
| `BV-05` | Bánh răng bị động và tay quay (`Driven_Gear`) | `2:1` | [`BV-05_Driven_Gear.pdf`](examples/servo-gripper/drawings/BV-05_Driven_Gear.pdf) |
| `BV-06` | Thanh truyền song song (`Parallel_Link`) | `2.5:1` | [`BV-06_Parallel_Link.pdf`](examples/servo-gripper/drawings/BV-06_Parallel_Link.pdf) |
| `BV-07` | Má kẹp song song trái/phải đối xứng gương (`Gripper_Jaw_R` / `Gripper_Jaw_L`) | `2:1` | [`BV-07_Gripper_Jaw.pdf`](examples/servo-gripper/drawings/BV-07_Gripper_Jaw.pdf) |

<details>
<summary>Xem trước 6 bản vẽ chi tiết chế tạo (BV-02 đến BV-07)</summary>

| `BV-02`: Thân đế gắn servo (`Base_Plate`) | `BV-03`: Tấm nắp giữ trục (`Top_Retainer_Plate`) |
| --- | --- |
| ![BV-02 Thân đế gắn servo](docs/assets/examples/servo-gripper/BV-02_Base_Plate.png) | ![BV-03 Tấm nắp giữ trục trên](docs/assets/examples/servo-gripper/BV-03_Top_Retainer_Plate.png) |

| `BV-04`: Bánh răng chủ động (`Drive_Gear`) | `BV-05`: Bánh răng bị động (`Driven_Gear`) |
| --- | --- |
| ![BV-04 Bánh răng chủ động](docs/assets/examples/servo-gripper/BV-04_Drive_Gear.png) | ![BV-05 Bánh răng bị động](docs/assets/examples/servo-gripper/BV-05_Driven_Gear.png) |

| `BV-06`: Thanh truyền song song (`Parallel_Link`) | `BV-07`: Má kẹp song song (`Gripper_Jaw`) |
| --- | --- |
| ![BV-06 Thanh truyền song song](docs/assets/examples/servo-gripper/BV-06_Parallel_Link.png) | ![BV-07 Má kẹp song song](docs/assets/examples/servo-gripper/BV-07_Gripper_Jaw.png) |

</details>

Để tái sinh toàn bộ tệp 3D `.STEP`/`.STL`/`.GLB`, bản vẽ PDF và ảnh render trên máy cục bộ, xem hướng dẫn tại [`examples/servo-gripper/README.md`](examples/servo-gripper/README.md) và mã nguồn tại [`examples/servo-gripper/scripts/`](examples/servo-gripper/scripts/build_gripper.py).

---

## Hướng dẫn cài đặt và tích hợp MCP

Hệ thống yêu cầu `Python >= 3.11` (khuyến nghị và kiểm thử đầy đủ trên **Python 3.13**). Gói phụ thuộc CAD (`[cad]`) được nạp trễ (lazy import), cho phép phân tách rõ giữa bản cài đặt lõi nhẹ và bản đầy đủ có xử lý `.STEP`.

| Chế độ cài đặt | Gói phụ thuộc bổ sung | Phạm vi hoạt động | Bộ kiểm thử |
| --- | --- | --- | --- |
| **Lõi thuần Python** | `mcp>=1.6.0` | Đầy đủ **28 công cụ** tiêu chuẩn, thiết kế chi tiết máy, cơ cấu, CLI và MCP | `533/546` kiểm thử phi CAD |
| **Đầy đủ kèm `[cad]` (Python 3.13)** | `cadquery-ocp>=7.8`, `ezdxf>=1.4.0`, `matplotlib>=3.9.0` | Toàn bộ **30 công cụ** bao gồm `inspect_step_model` và `export_step_drawing` (`.DXF`/`.SVG`/`.PDF`) | `546/546` kiểm thử toàn hệ thống |

### Cài đặt toàn cục bằng `uv` hoặc `pip`

```bash
# Cài đặt lõi thuần Python trực tiếp vào PATH bằng uv
uv tool install git+https://github.com/Dinameo/mech-standards.git

# Hoặc cài đặt bằng pip
pip install git+https://github.com/Dinameo/mech-standards.git
```

Kiểm tra sau cài đặt:

```bash
mech-standards --version
mech-standards fit 40 H7/k6
```

### Cài đặt phát triển cục bộ (lõi và gói `[cad]` trên Python 3.13)

```bash
git clone https://github.com/Dinameo/mech-standards.git
cd mech-standards

# Tạo môi trường ảo Python 3.13 bằng uv (hoặc python -m venv .venv)
uv venv --python 3.13

# Tùy chọn A: Cài đặt lõi thuần Python + công cụ kiểm thử
uv pip install -e ".[dev]"

# Tùy chọn B: Cài đặt đầy đủ kèm đường ống CAD 3D .STEP -> 2D .DXF/.SVG/.PDF
uv pip install -e ".[dev,cad]"
```

### Cấu hình máy chủ MCP (`mech-standards-mcp`)

Các cấu hình dưới đây dùng đường dẫn minh họa trung tính; thay thế `/path/to/mech-standards` hoặc `C:/path/to/mech-standards` bằng thư mục cài đặt thực tế trên máy của bạn.

#### Claude Desktop, Cursor và Antigravity (`mcpServers`)

Khi đã cài `mech-standards-mcp` vào `PATH` toàn cục:

```json
{
  "mcpServers": {
    "mech-standards": {
      "command": "mech-standards-mcp",
      "args": []
    }
  }
}
```

Khi trỏ trực tiếp tới môi trường ảo cục bộ (Linux/macOS hoặc Windows):

```json
{
  "mcpServers": {
    "mech-standards": {
      "command": "/path/to/mech-standards/.venv/bin/mech-standards-mcp",
      "args": []
    }
  }
}
```

```json
{
  "mcpServers": {
    "mech-standards": {
      "command": "C:/path/to/mech-standards/.venv/Scripts/python.exe",
      "args": ["-m", "mech_standards.mcp_server"]
    }
  }
}
```

#### VS Code (`.vscode/mcp.json`)

```json
{
  "servers": {
    "mech-standards": {
      "type": "stdio",
      "command": "mech-standards-mcp",
      "args": []
    }
  }
}
```

#### Orca CLI

```bash
# Khi đã cài trên PATH
orca bot tools add mech-standards-mcp --name mech-standards

# Hoặc chạy qua môi trường ảo Python 3.13 có gói [cad]
orca bot tools add "C:/path/to/mech-standards/.venv/Scripts/mech-standards-mcp.exe" --name mech-standards
```

### Gói kỹ năng AI đi kèm (`skill/mechanical-drawing-standards/`)

Kho mã nguồn tích hợp sẵn gói kỹ năng tác tử tại [`skill/mechanical-drawing-standards/SKILL.md`](skill/mechanical-drawing-standards/SKILL.md) cùng hai tài liệu tham chiếu [`standards-matrix.md`](skill/mechanical-drawing-standards/references/standards-matrix.md) và [`iso-vs-asme-rules.md`](skill/mechanical-drawing-standards/references/iso-vs-asme-rules.md). Quy trình bắt buộc tác tử AI:

1. Xác nhận rõ hệ tiêu chuẩn áp dụng (`TCVN`/`ISO 8015` hay `ASME Y14.5-2018`) trước khi đọc hoặc giải thích dung sai.
2. Không suy đoán số liệu dung sai, giới hạn lắp ghép hay hiệu lực mã tiêu chuẩn từ trí nhớ; luôn gọi công cụ MCP hoặc CLI tương ứng.
3. Trích dẫn đủ 5 trường thông tin (mã và năm `TCVN`, trạng thái tại Việt Nam, bản `ISO` tương đương, ấn bản `ISO` mới nhất, cảnh báo hiệu lực).
4. Gắn cờ ngay lập tức các bẫy mã tiêu chuẩn rủi ro cao.

---

## Ma trận tiêu chuẩn, bẫy mã và 8 tài liệu nguồn

Sổ đăng ký lưu trữ **66 tiêu chuẩn đã xác thực** (`TCVN`, `ISO`, `DIN`, `ASME`, `GOST`, `BS`), **86 điều khoản song ngữ** lập chỉ mục trên SQLite FTS5, **42 quy tắc kiểm tra bản vẽ** và **39 cơ cấu cơ khí**.

### Ma trận nhóm tiêu chuẩn hỗ trợ

| Lĩnh vực kỹ thuật | Tiêu chuẩn `TCVN` chính | Trạng thái tại VN | Tương đương `ISO` | Ấn bản quốc tế mới nhất | Ghi chú |
| --- | --- | --- | --- | --- | --- |
| **Khổ giấy và khung bản vẽ** | `TCVN 7285:2003` | `active` | `ISO 5457:1999` | `ISO 5457:2017` | Thay thế `TCVN 2:1974` (`TCVN 2-74`) |
| **Khung tên và bảng kê** | `TCVN 3821:2008`, `TCVN 3824:2008`, `TCVN 7287:2003` | `active` | `ISO 7200:2004`, `ISO 7573:1983`, `ISO 6433:1981` | `ISO 7200:2004`, `ISO 7573:2008`, `ISO 6433:2012` | Khung tên `185 x 55 mm`, bảng kê chi tiết, đánh số vị trí |
| **Tỷ lệ và chữ kỹ thuật** | `TCVN 7286:2003`, `TCVN 7284-0/2:2003`, `7284-5:2005` | `active` | `ISO 5455:1979`, `ISO 3098-0/2/5` | `ISO 5455:1979`, `ISO 3098-1:2015` | Kiểu chữ CAD loại A/B |
| **Đường nét, hình chiếu, hình cắt** | `TCVN 8-1:2015`, `8-20/22/24:2002`, `8-30/34/40/44/50` | `active` | `ISO 128-1/20/22/24/30/34/40/44/50` | `ISO 128-2:2022`, `ISO 128-3:2022` | Hợp nhất các phần tại cấp ISO |
| **Phương pháp chiếu và ghi kích thước** | `TCVN 7582-1..4:2006`, `TCVN 7583-1:2006` | `active` | `ISO 5456-1..4:1996`, `ISO 129-1:2004` | `ISO 5456-1..4:1996`, `ISO 129-1:2018` | `TCVN 7583-1:2006` thay thế `TCVN 5705:1993` |
| **Chi tiết máy, mối hàn, côn** | `TCVN 5907:1995`, `TCVN 13:2008`, `TCVN 14-1/2:2008`, `TCVN 3746:1983`, `TCVN 4367:1986` | `active` / `legacy_active` | `ISO 6410-1`, `ISO 2203`, `ISO 2162-1/2` | `ISO 6410-1:2021`, `ISO 2553:2019`, `ISO 3040:2016` | Biểu diễn ren, bánh răng, lò xo, ký hiệu hàn, côn |
| **Dung sai và lắp ghép** | `TCVN 2244:1999`, `TCVN 2245:1999` | `active` | `ISO 286-1:1988`, `ISO 286-2:1988` | `ISO 286-1:2010`, `ISO 286-2:2010` | Chính xác `IT01-IT18`, `a-zc` / `A-ZC` tới `3150 mm` |
| **Dung sai chung** | `TCVN 2263-1:2007`, `TCVN 2263-2:2007` | `active` | `ISO 2768-1:1989`, `ISO 2768-2:1989` | `ISO 2768-1:1989`, **`ISO 22081:2021`** | `ISO 2768-2:1989` đã hủy tại cấp ISO |
| **Dung sai hình học (`GD&T`)** | `TCVN 5906:2007` | `active` | `ISO 1101:2004` | `ISO 1101:2017`, `ISO 5459:2024`, `ISO 8015:2011`, `ISO 2692:2021`, `ASME Y14.5-2018 (R2024)` | Tách biệt hoàn toàn `ISO GPS` và `ASME`; đăng ký kèm `BS 8888:2025` |
| **Độ nhám bề mặt** | `TCVN 5120:2007`, `TCVN 2511:2007`, `TCVN 5707:2007` | `active` | `ISO 4287:1997`, `ISO 12085:1996`, `ISO 1302:2002` | **`ISO 21920-1/2/3:2021`** | Thay thế `TCVN 2511:1995` (14 cấp nhám cũ) |
| **Chi tiết truyền động và lắp ghép cơ khí** | `TCVN 1916/1917`, `TCVN 2261`, `TCVN 1484`, `TCVN 2324`, `TCVN 1067`, `TCVN 2257/7584`, `TCVN 2332` | `active` / `legacy_active` | `ISO 898-1`, `ISO 965-1`, `ISO 2491`, `ISO 492`, `ISO 14`, `ISO 1328-1`, `ISO 54`, `ISO 281`, `ISO 4184` | `DIN 6885-1`, `DIN 912`, `GOST 1643-81`, `GOST 1284.1-80`, `ISO 2901:2016` | Ren, bu lông, then bằng, then hoa, ổ lăn, bánh răng, đai thang, vít me |

### Bẫy mã tiêu chuẩn rủi ro cao tự động cảnh báo

| Mã truy vấn | Bản chất thực tế / Rủi ro | Tiêu chuẩn đúng cần sử dụng |
| --- | --- | --- |
| `TCVN 3743:1983` | Chiếu sáng nhân tạo nhà công nghiệp (`non_mechanical_trap`) | Ký hiệu mối hàn: `TCVN 3746:1983` / `ISO 2553:2019` |
| `TCVN 7573:2006` | Thép tấm cacbon cán nóng (`ISO 16160:2005`, `non_mechanical_trap`) | Bảng kê chi tiết (`ISO 7573`): `TCVN 3824:2008` |
| `TCVN 7582-1..4:2006` | Phương pháp chiếu (`ISO 5456-1..4`), hay bị nhầm thành bảng kê | Bảng kê chi tiết: `TCVN 3824:2008` |
| `TCVN 7584:2006` | Mô đun bánh răng trụ (`ISO 54:1996`), hay bị nhầm sang độ côn | Độ côn và bề mặt côn: `ISO 3040:2016` / `TCVN 4367:1986` |
| `TCVN 2244-1` / `TCVN 2244-2` | Mã tách phần không tồn tại trong hệ VSQI (`not_adopted`) | `TCVN 2244:1999` (Phần 1) và `TCVN 2245:1999` (Phần 2) |
| `ISO 2768-2:1989` (`TCVN 2263-2:2007`) | Đã hủy hiệu lực tại cấp ISO (chỉ còn hiệu lực cho bản vẽ cũ tại VN) | `ISO 22081:2021` (dung sai biên dạng chung theo hệ chuẩn) |
| `TCVN 2-74`, `TCVN 2511:1995`, `TCVN 5705:1993` | Các ấn bản Việt Nam cũ đã bị thay thế (`superseded`) | `TCVN 7285:2003`, `TCVN 2511:2007` (`ISO 21920`), `TCVN 7583-1:2006` |

### Danh mục 8 tài liệu kỹ thuật nguồn đã chuẩn hóa

Toàn bộ bảng tra JSON và công thức tất định trong `src/mech_standards/` được chuẩn hóa và đối chiếu từ 8 tài liệu kỹ thuật nền tảng sau:

1. **Mai Đức Đãi (2021)**, *Design Calculation & Technical Drawing Guidelines* (Hướng dẫn tính toán thiết kế và trình bày bản vẽ kỹ thuật, Rev00), Bộ môn Thiết kế Máy (FMD), Trường Đại học Sư phạm Kỹ thuật TP.HCM (HCMUTE): chuẩn hóa quy tắc soát xét bản vẽ chi tiết, bản vẽ lắp và sơ đồ động.
2. **Giáo trình / Sổ tay *Dung sai lắp ghép*** (Chương 3.3 và Chương 4 mục I-IV): chuẩn hóa bài toán chuỗi kích thước 1 chiều, lắp ghép ổ lăn (`TCVN 1484`), mối ghép then bằng (`TCVN 2261`) và dung sai ren hệ mét (`TCVN 2248`, `TCVN 1917`).
3. **Ninh Đức Tốn (2005)**, *Sổ tay Dung sai lắp ghép*, NXB Giáo dục: chuẩn hóa lắp ghép then hoa răng chữ nhật (`TCVN 2324:1978`, Chương 4.2) và bảng dung sai cấp chính xác bánh răng trụ (`TCVN 1067:1984`, Chương 7.2-7.3).
4. **Trịnh Chất & Lê Văn Uyển**, *Tính toán thiết kế hệ dẫn động cơ khí (Tập 1)*, NXB Giáo dục: chuẩn hóa thiết kế bộ truyền đai thang (Chương 4), bánh răng trụ và tỷ số truyền (Chương 2, Chương 6), tính sơ bộ trục (Chương 10) và tuổi thọ ổ lăn (Chương 11).
5. **Trịnh Chất & Lê Văn Uyển**, *Tính toán thiết kế hệ dẫn động cơ khí (Tập 2)*, NXB Giáo dục: chuẩn hóa kích thước vỏ hộp giảm tốc đúc gang (Chương 18, Bảng 18-1..18-8), bảng chọn lắp ghép chi tiết máy và độ nhám/GD&T (Chương 20, Bảng 20-2..20-13) cùng quy tắc kiểm tra kết cấu bản vẽ (Chương 21-22).
6. **Machinery's Handbook Pocket Companion** (Industrial Press): chuẩn hóa bảng ren hệ mét (`ISO 261`/`724`/`965-1`), mũi khoan tạo ren (`BS 1157:2004`), lỗ bậc bu lông đầu chìm (`DIN 912`), côn tiêu chuẩn (Morse, ISO 7:24, Brown & Sharpe, Metric 1:20) và cơ tính vật liệu kỹ thuật.
7. **Richard G. Budynas & J. Keith Nisbett**, *Shigley's Mechanical Engineering Design* (McGraw-Hill): chuẩn hóa hệ số bền mỏi Marin (Chương 6), thiết kế trục theo DE-Goodman / DE-ASME-Elliptic / Langer (Chương 7), mối ghép bu lông `ISO 898-1` và vít me lực (Chương 8), tuổi thọ ổ lăn `ISO 281` (Chương 11) và lực ăn khớp bánh răng trụ (Chương 13).
8. **Neil Sclater (2011)**, *Mechanisms and Mechanical Devices Sourcebook*, ấn bản lần thứ 5 (McGraw-Hill): chuẩn hóa thư viện song ngữ 39 cơ cấu thuộc 7 họ, cơ cấu bốn khâu phẳng Grashof, cơ cấu Man ngoài Geneva, tay quay con trượt đồng tâm/lệch tâm và vít me lực.

### Cổng tra cứu cơ quan tiêu chuẩn chính thống

- **Viện Tiêu chuẩn Chất lượng Việt Nam (VSQI):** [https://tieuchuan.vsqi.gov.vn/](https://tieuchuan.vsqi.gov.vn/)
- **Cổng thông tin Tiêu chuẩn Quốc gia Việt Nam (TCVN):** [https://tcvn.gov.vn/](https://tcvn.gov.vn/)
- **ISO/TC 10 (Technical Product Documentation - TPD):** [https://committee.iso.org/home/tc10](https://committee.iso.org/home/tc10)
- **ISO/TC 213 (Geometrical Product Specifications - GPS):** [https://committee.iso.org/home/tc213](https://committee.iso.org/home/tc213)
- **ASME Y14.5 (Dimensioning and Tolerancing):** [https://www.asme.org/codes-standards/find-codes-standards/y14-5-dimensioning-tolerancing](https://www.asme.org/codes-standards/find-codes-standards/y14-5-dimensioning-tolerancing)

---

## Kiểm thử và bộ chuẩn đối chiếu

Mỗi thay đổi được kiểm định bằng **546 bài kiểm thử tự động (`pytest`)** và kiểm tra tĩnh (`ruff check .`):

```bash
# Linux / macOS
.venv/bin/pytest -v
.venv/bin/ruff check .

# Windows
.venv\Scripts\pytest -v
.venv\Scripts\ruff check .
```

| Tệp kiểm thử | Số bài kiểm thử | Phạm vi kiểm định |
| --- | :---: | --- |
| [`tests/test_golden_benchmark.py`](tests/test_golden_benchmark.py) | 146 | Dung sai và lắp ghép `ISO 286` (`IT01-IT18`, quy tắc $\Delta$, chú thích bảng), `ISO 2768-1/2`, sổ đăng ký 66 tiêu chuẩn và bẫy mã, `GD&T` (`ISO` vs `ASME`), dung sai thưởng, độ côn, độ nhám và tìm kiếm FTS5 `bm25()` |
| [`tests/test_cli_and_mcp.py`](tests/test_cli_and_mcp.py) | 3 | Kiểm thử khói CLI và tích hợp trực tiếp máy chủ MCP stdio qua JSON-RPC (`30 tools`, `2 resources`, `1 prompt`, xử lý `ToolError`) |
| [`tests/test_cad_step_pipeline.py`](tests/test_cad_step_pipeline.py) | 13 | Đường ống CAD 3D `.STEP` sang 2D: đọc B-Rep OpenCASCADE, chiếu HLR 4 hình chiếu, kiểm toán chống va chạm khung `GD&T` xếp chồng, kiểm toán `.DXF` 0 lỗi, xác thực `.SVG`/`.PDF` và kiểm thử E2E qua CLI/MCP |
| [`tests/test_tkck_p0.py`](tests/test_tkck_p0.py) | 90 | Chuỗi kích thước 1D, ren hệ mét `ISO 965-1`, then bằng `DIN 6885-A`, lắp ghép ổ lăn `ISO 492`, côn tiêu chuẩn, vật liệu, checklist kiểm tra bản vẽ, FTS5 và E2E CLI/MCP |
| [`tests/test_tkck_p1.py`](tests/test_tkck_p1.py) | 86 | Lắp ghép chi tiết máy và hộp giảm tốc, then hoa `TCVN 2324`, cấp chính xác bánh răng `TCVN 1067`, vỏ hộp giảm tốc Trịnh Chất Tập 2, 42 quy tắc checklist và E2E CLI/MCP |
| [`tests/test_tkck_p2.py`](tests/test_tkck_p2.py) | 112 | Tính trục sơ bộ và bền mỏi Shigley (hội tụ $k _ b(d)$, DE-Goodman/Elliptic/Langer), bu lông `ISO 898-1`, tuổi thọ ổ lăn `ISO 281`, hình học và lực ăn khớp bánh răng, đai thang `ISO 4184` và E2E CLI/MCP |
| [`tests/test_tkck_p3.py`](tests/test_tkck_p3.py) | 96 | Thư viện 39 cơ cấu 7 họ song ngữ, cơ cấu bốn khâu Grashof (sai số khép vòng $\lt 10^{-9}\thinspace\mathrm{mm}$), cơ cấu Man ngoài Geneva, tay quay con trượt đồng tâm/lệch tâm, vít me lực, 86 điều khoản FTS5 và kiểm thử MCP 30 công cụ |
| **Tổng cộng** | **546** | **546/546 PASS và 0 lỗi `ruff`** |

---

## Cấu trúc kho mã nguồn

```text
mech-standards/
├── docs/
│   └── assets/
│       ├── l-bracket-tcvn-iso.svg             # Bản vẽ minh họa SVG A3 chuẩn TCVN / ISO GPS
│       └── examples/
│           └── servo-gripper/                 # 2 ảnh render 3D + 7 ảnh xem trước bản vẽ kẹp gắp MG996R
├── examples/
│   └── servo-gripper/
│       ├── README.md                          # Hướng dẫn tái sinh mô hình 3D và bản vẽ cục bộ
│       ├── design_summary.json                # Hồ sơ kích thước bao, thể tích 7 chi tiết và hành trình kẹp
│       ├── drawings/                          # 7 bản vẽ kỹ thuật PDF khổ A3 chuẩn ISO 2768-mK (BV-01..BV-07)
│       └── scripts/                           # Mã nguồn tham số build123d, xuất PDF HLR và render 3D
├── skill/
│   └── mechanical-drawing-standards/
│       ├── SKILL.md                           # Quy trình tác tử AI Neuro-Symbolic
│       └── references/
│           ├── standards-matrix.md            # Ma trận TCVN <-> ISO <-> ASME và bẫy mã
│           └── iso-vs-asme-rules.md           # Bảng so sánh quy tắc ISO 8015 và ASME Y14.5-2018
├── src/
│   └── mech_standards/
│       ├── __init__.py                        # Giao diện Python công khai
│       ├── iso286.py                          # Bộ giải chính xác ISO 286-1/2 (TCVN 2244-2245)
│       ├── db.py                              # Bộ tạo CSDL SQLite và tìm kiếm lai FTS5 BM25
│       ├── engine.py                          # Lõi điều phối 28 bộ giải tiêu chuẩn, thiết kế và cơ cấu
│       ├── p0_solvers.py                      # Chuỗi kích thước, ren, then, ổ lăn, côn, vật liệu, checklist
│       ├── p1_solvers.py                      # Lắp ghép hộp giảm tốc, then hoa TCVN 2324, bánh răng TCVN 1067, vỏ hộp
│       ├── p2_solvers.py                      # Thiết kế trục bền mỏi, bu lông ISO 898-1, ổ lăn ISO 281, bánh răng, đai thang
│       ├── p3_solvers.py                      # Thư viện 39 cơ cấu, bốn khâu phẳng, Geneva, tay quay con trượt, vít me lực
│       ├── cli.py                             # Giao diện dòng lệnh `mech-standards`
│       ├── mcp_server.py                      # Máy chủ MCP stdio `mech-standards-mcp` (30 công cụ)
│       ├── cad/                               # Gói tùy chọn [cad] chuyển đổi 3D .STEP sang bản vẽ 2D
│       │   ├── __init__.py                    # Kiểm tra phụ thuộc nạp trễ và hàm xuất CAD công khai
│       │   ├── step_reader.py                 # Trích xuất đặc trưng B-Rep từ tệp STEP/IGES qua OpenCASCADE
│       │   ├── projector.py                   # Chiếu HLR 4 hình chiếu và đường tâm TCVN 8-24
│       │   ├── layout.py                      # Bố cục bản vẽ TCVN 7285/7286/3821, ASME và chống va chạm GD&T
│       │   └── exporters.py                   # Xuất DXF R2010 (7 layer), SVG vector và PDF tỷ lệ thực
│       └── data/                              # 16 bộ dữ liệu JSON chuẩn hóa (66 tiêu chuẩn, 86 điều khoản, 42 quy tắc, 39 cơ cấu)
├── tests/                                     # 7 bộ kiểm thử tự động (546 bài kiểm thử)
├── pyproject.toml                             # Khai báo gói, điểm vào CLI/MCP và phụ thuộc [dev], [cad]
└── README.md                                  # Tài liệu chính kho mã nguồn (tiếng Việt chuẩn kỹ thuật)
```
