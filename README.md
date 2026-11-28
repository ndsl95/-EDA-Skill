# MIPI Adapter PCB Design Skill (`mipi-adapter-pcb-design`)

![EasyEDA Pro](https://img.shields.io/badge/EasyEDA%20Pro-V4-blue)
![Antigravity](https://img.shields.io/badge/Built%20with-Antigravity-purple)
![DRC](https://img.shields.io/badge/Verification-0%20DRC%20%2B%20Visual%20Check-brightgreen)

面向 **嘉立创 EDA 专业版 V4（EasyEDA Pro V4）**、基于 **Antigravity** 开发与实战验证的 **MIPI / 显示屏 FPC 转接板** 设计规范 Skill。

本 Skill 将高速显示转接板从**机械线序核对 → 原理图绘制 → PCB 布局 → MIPI 高速差分线（强制成对过孔 + 45° 等长）→ GND 屏蔽地孔 → 铺铜与 0 DRC 验收**的完整工程铁律，以及 **嘉立创 EDA Pro V4 API 自动化避坑经验**沉淀为可复用规范，帮助 AI Agent 在后续画板与改板时一次性输出可直接打样的高质量设计。

---

## 实战验证硬件平台

本 Skill 已在以下真实硬件平台的 MIPI 显示转接板项目中完整跑通并验证（**`0` 飞线、`0` DRC 错误、`0` 警告**）：

| 项目 | 型号 / 规格 | 说明 |
| --- | --- | --- |
| **主控开发板** | **立创·泰山派 RK3566（LCSC TaishanPi RK3566）** | 31-Pin 0.3 mm 双排交错 MIPI-DSI FPC 接口（`U1`） |
| **适配显示屏** | **鱼鹰光电 4.3 寸 MIPI 屏（BOE `YDP430BT009-V1`）** | 原生分辨率 `480 × 800`（2-Lane MIPI DSI，RGB888），30-Pin 0.5 mm FPC 接口（`U2`） |
| **显示 / 触摸 IC** | 显示驱动 **`ST7102`** / 电容触摸 **`ST7123`** | 含 `TP_SCL / TP_SDA / TP_RST / TP_INT` 顶层圆形露铜测试点（`TP1~TP6`） |
| **背光升压方案** | **`MP3302DJ-LF-Z`** + 屏蔽功率电感（`L1`） | 紧凑短粗 SW 开关回路，独立背光回流走线 |
| **PCB 规格** | `37.34 × 26.29 mm`（2 层 FR4，1.6 mm） | 3 组 MIPI 差分对全部 **2 vs 2 严格成对过孔**，对内等长误差 **`0.0 mil`** |

---

## PCB 实拍效果预览（嘉立创 EDA 专业版 V4）

### 1. 3D 渲染效果图（3D Preview）
> 蓝色阻焊 + 沉金露铜测试点（`3V3 / SCL / SDA / RST / INT / GND`），单面顶层全贴片留足手焊间隔，`L1` 屏蔽功率电感与 `U1`/`U2` 异型 FPC 座子布局紧凑直观，3 组 MIPI 差分对 45° 等长蛇形线与成对过孔清晰可见。

![PCB 3D 渲染图](./images/pcb_3d.png)

### 2. PCB 顶层（正面 / Top Layer）
> 单面顶层全贴片，MIPI 3 组差分对 45° 倒角蛇形等长（`0.0 mil` 误差）、严格成对过孔，`LCM_RST` 经 `U2` 内部右侧绕至右下，原走廊补齐 GND 屏蔽地孔墙，右上角 `TP1~TP6` 顶层圆形露铜测试点带清晰丝印。

![PCB 顶层正面图](./images/pcb_top.png)

### 3. PCB 底层（背面 / Bottom Layer）
> 底层完整 GND 铺铜参考平面，MIPI 差分对从 `U1` 双排交错引脚对称下底层并排走线至成对回孔，`VLED_A / LED_K` 平行无交叉，`LCM_RST` 沿底边独立回连 `U1.5`。

![PCB 底层背面图](./images/pcb_bottom.png)

### 4. PCB 双层总览（Top + Bottom）
> 顶/底层综合视角，全板 `0` 飞线、`0` DRC 错误、`0` 警告。

![PCB 双层总览图](./images/pcb_all.png)

---

## 适用环境与前置依赖

- **EDA 软件**：嘉立创 EDA 专业版 **V4**（EasyEDA Pro V4 桌面端）
- **AI Agent 平台**：**Antigravity**
- **EDA 自动化桥接**：
  - 嘉立创 EDA 扩展：`run-api-gateway.eext`（用于连接本地 WebSocket Bridge）
  - 本地桥接服务：`easyeda-api-skill`（`bridge-server.mjs`，自动监听 `49620-49629` 端口）

---

## 目录结构

```text
.
├── SKILL.md                  # Antigravity 自动发现与加载的核心规范指令
├── README.md                 # 项目说明、硬件规格与效果展示
└── images/
    ├── pcb_3d.png            # PCB 3D 渲染效果图
    ├── pcb_top.png           # PCB 顶层（正面）渲染图
    ├── pcb_bottom.png        # PCB 底层（背面）渲染图
    └── pcb_all.png           # PCB 双层总览图
```

---

## 核心规范一览

### 1. 画图前机械与线序核对
- 结合屏幕规格书与主板定义，先行确认背靠背翻转（180°）、侧边出线等装配姿态，核对 FPC 排线同面/异面及上下接座子是否存在线序镜像。
- **绝对锁定用户手动约束**：一旦用户手动调整好板框（`Layer 11`）或核心 FPC 座子坐标/角度，后续自动布局、布线、铺铜**严禁偏移哪怕 `0.1 mil`**。

### 2. 原理图规范
- **电源与信号标注严格分离**：电源网络（`VCC_3V3`、`1V8`、`5V`、`GND` 等）**只能使用电源符号**，禁止网络标签；普通信号线（`MIPI_*`、`LCM_RST`、`TP_*` 等）**只能使用网络标签**，禁止电源符号；严禁混用。
- **可读性要求**：禁止元件与文字重叠；`VCC` / `GND` 符号需拉出短导线并调整合适朝向。

### 3. PCB 布局与结构规则
- **FPC 插拔可达性**：座子朝向必须匹配实际排线出线方向，留足插拔与翻盖锁紧空间；**严禁在 FPC 座子本体/焊盘投影范围内摆放任何阻容元件**。
- **单面手焊友好**：默认顶层单面贴片，留足手工焊接间距；去耦电容紧靠电源脚；调试接口优先采用顶层圆形露铜测试点 + 清晰丝印标注。
- **开关噪声隔离**：背光升压电感（`L1`）及 `SW` 开关节点远离 MIPI 差分线并做短粗回路；板框极紧凑时主动提示评估扩板或确认采用**屏蔽电感**。
- **紧凑与板边安全距**：减少无意义空白区域，同时保证焊盘/固定脚/走线距板框满足板厂工艺（嘉立创默认 `>= 0.30 mm`）。

### 4. MIPI 高速差分线与回流屏蔽铁律
- **严格成对过孔（核心约束）**：同一 MIPI 差分对（`CLK` / `D0` / `D1` 等）的 P/N 线**过孔数量必须完全一致**（例如 P/N 各 2 个过孔），并尽量对称/并排成对换层，禁止出现单边打孔（`2 vs 0`）造成寄生参数与 Z 轴长度不对称。
- **阻抗、转角与等长**：按板层叠层贴近 `100 Ω` 目标差分阻抗（如 2 层板 `8/8 mil`）；**禁止直角转弯、禁止走线重叠、禁止 90° 矩形蛇形**；统一采用 45° 倒角与 45° 蛇形绕线做对内等长（目标误差 `<= 5 mil`，力争 `0.0 mil`）。
- **低速线让路 + GND 屏蔽地孔围栏**：像 `LCM_RST` 这类低速直流控制信号不占用 MIPI 高速走廊，优先借连接器内部空区或板边绕行；MIPI 两侧及换层区集中布置 **GND 缝合/屏蔽过孔**，确保低感抗连续回流路径。

### 5. 铺铜、0 DRC 与嘉立创 EDA V4 API 专项避坑
- **铺铜同步**：每次板框或布线变更后，顶/底层 GND 铺铜外框必须同步对齐最新板框并执行 `rebuildCopperRegion()`，确保无铜皮孤岛与未连通地焊盘。
- **嘉立创 EDA Pro V4 API 过孔连通性避坑**：通过 `eda.pcb_PrimitiveVia.create()` 创建的过孔可能导致内部 L1↔L2 连通图未即时刷新，从而在 DRC 中误报 0 长度飞线或未连接错误；必须在创建后对所有过孔执行一次 `eda.pcb_PrimitiveVia.modify(...)` 并保存文档，再执行 DRC。
- **强制交付门槛**：飞线数 `=== 0`、DRC 返回 `0` 错误 / `0` 警告、已保存文档，并通过 `getCurrentRenderedAreaImage()` 截全板渲染图完成目视复核，才算交付完成。

---

## 在 Antigravity 中安装与使用

### 方式一：项目级使用（推荐，可随项目提交 Git）
将本仓库克隆或复制到项目根目录的 `.agents/skills/mipi-adapter-pcb-design/` 下：

```bash
git clone https://github.com/ndsl95/-EDA-Skill.git .agents/skills/mipi-adapter-pcb-design
```

### 方式二：全局使用（本机所有 Antigravity 项目通用）
将仓库克隆到 Antigravity 全局配置目录：

- **Windows**：
  ```powershell
  git clone https://github.com/ndsl95/-EDA-Skill.git "$env:USERPROFILE\.gemini\config\skills\mipi-adapter-pcb-design"
  ```
- **macOS / Linux**：
  ```bash
  git clone https://github.com/ndsl95/-EDA-Skill.git ~/.gemini/config/skills/mipi-adapter-pcb-design
  ```

### 触发提示词示例
在嘉立创 EDA 专业版 V4 中打开工程并连接 `run-api-gateway` 扩展后，在 Antigravity 对话中直接说明需求即可自动触发本 Skill：

```text
请根据 mipi-adapter-pcb-design 规范，在嘉立创 EDA 专业版 V4 中帮我检查并优化当前 MIPI 屏幕转接板：
保持 U1/U2 与板框不动，所有 MIPI 差分对严格成对过孔并做 45° 等长，低速线避开高速走廊并补齐 GND 地孔，最终跑通 0 DRC 并截图复核。
```

---

## License

MIT
