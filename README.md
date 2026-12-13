# PrintBridge

把手机里的文件，用一台设备上连着的 **USB 打印机** 打出来。

手机不碰任何打印驱动 —— 它只负责把文件**秒传**给局域网里的一台节点设备，由节点用自己的打印栈输出。
绕开"安卓直连网络打印机慢、排版乱、兼容差"的老问题。

```
微信/QQ/WPS/浏览器 ──分享──► PrintBridge App ──WiFi HTTP──► 节点设备 ──USB──► 打印机
                                    ▲                          │
                                    └───── 任务状态/警告 ────────┘
```

当前已实现 **Windows 节点**（生产可用，实测 PDF 0.4~1.5 秒/单页）；**ESP32 节点**处于方案设计阶段，见 [`esp32/方案设计.md`](esp32/方案设计.md)。

---

## 特性

**手机端**
- 任意 App「分享」或「用其他应用打开」→ 直接进打印弹窗，无需先在 App 里找文件
- 文件先做**页数预检**（不重复上传），按页选择打印范围：`1-3,5`、`奇数`、`偶数`
- **纸张方向**：自动 / 纵向 / 横向（横向会把竖版内容旋转 90° 铺满）
- 份数、多文件同时打印、局域网自动发现节点
- 纯 Framework API，无 AndroidX、无第三方库，APK 约 41 KB

**节点端（Windows）**
- 单文件分发的后台常驻服务，本地网页控制台（队列 / 记录 / 重打 / 试打 / 改设置）
- 三类打印引擎：PDF 用 pdfium 进程内渲染、图片走 GDI 直打、Office 交给系统关联程序
- 单实例锁 + 守护进程崩溃自愈（5 秒拉起）+ 全量日志
- 支持访问密钥、单文件大小上限、历史归档与自动清理

---

## 目录结构

```
printbridge/
├── windows/                     Windows 节点（Python 3.9+）
│   ├── server.py                HTTP 服务 / 队列 / 控制台
│   ├── printer_engine.py        打印引擎（pdfium / GDI / Sumatra / shell）
│   ├── web/index.html           本机控制台页面
│   ├── make_release.py          生成给普通用户的双击发布包（脚本转 GBK + 可选打包 exe）
│   └── requirements.txt
├── android/                     手机端（Java，免 Gradle 构建）
│   ├── app/src/main/java/...    MainActivity / ShareActivity / NetClient / Uploader / ...
│   ├── app/src/main/AndroidManifest.xml
│   ├── make_icon.py             生成应用图标（仓库不放二进制）
│   └── build_apk.sh             aapt2 + javac + d8 + apksigner 一键出 APK
└── esp32/
    └── 方案设计.md              用 ESP32-S3 替代 Windows 节点的可行性方案
```

> 仓库只存源码，不含构建产物、工具链、运行时数据与任何打印过的文件（见 `.gitignore`）。

---

## 快速开始

### Windows 节点

```bash
cd windows
pip install -r requirements.txt
python server.py
# 控制台：http://127.0.0.1:18080/
```

**部署为 Windows 服务（生产推荐）**

程序内置 SCM 控制接口（`--svc`，`StartServiceCtrlDispatcherW` + HandlerEx）：开机自启、不依赖用户登录、
**IDE / 终端 / 自动化工具退出都不受影响**，异常退出由系统按 `sc failure` 策略自动重启。

管理员身份运行 `安装服务.bat`，或手动执行：

```bat
sc create PrintBridge binPath= "\"D:\path\PrintBridge-Windows\PrintBridge.exe\" --svc" start= auto DisplayName= "PrintBridge 打印服务" obj= LocalSystem
sc description PrintBridge "安卓手机 -> 局域网 -> USB 打印机；控制台 http://127.0.0.1:18080/"
sc failure PrintBridge reset= 86400 actions= restart/5000/restart/10000/restart/30000
sc start PrintBridge
```

- 默认以 **LocalSystem** 运行。若打印时找不到打印机（LocalSystem 不继承用户的打印机上下文），
  改用当前账户：`sc config PrintBridge obj= ".\你的用户名" password= "你的Windows密码"`，再 `sc stop` + `sc start`。
- 服务与手动启动的实例共用单实例锁，不能同时运行。
- 卸载：管理员运行 `卸载服务.bat`。

打包成"双击即用"的发布目录（推荐给最终用户）：

```bash
pip install pyinstaller
python windows/make_release.py --build-exe
# 产物：release/PrintBridge-Windows/（脚本已转 GBK，Windows 上双击不乱码）
```

> 后台常驻、开机自启、防火墙放行等脚本由 `make_release.py` 生成，仓库不直接存放 GBK 脚本文件。

### 手机端 APK

```bash
cd android
python make_icon.py          # 生成 res/drawable/ic_app.png
bash build_apk.sh            # 需 JDK 17 + Android SDK(build-tools 34 / platform 34)
# 产物：dist/PrintBridge-<version>.apk
```

---

## 手机端怎么用

1. 首次打开 App → 自动扫描局域网找到节点（也可手填 `IP:端口`）→ 测试连接
2. 微信 / QQ / WPS 里打开文件 → 分享 → **PrintBridge** → 填页码范围/方向/份数 → 打印
3. 或打开 App → 「选择文件打印」→ 选文件（可多选）→ 开始打印

**页码写法**：留空=全部 · `2`=第 2 页 · `1-3` · `1-3,5,8-` · `奇数` / `偶数`
**方向**：自动（按内容宽高比选纸）/ 纵向 / 横向（竖版内容自动转 90° 铺满）

---

## HTTP 协议

默认端口 `18080`，`multipart/form-data`，兼容 `Content-Length` 与 `chunked`；配置了密钥时需带 `X-Auth-Token`。

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/ping` | 探活与发现：`{ok,name,printer,version,need_token}` |
| POST | `/api/probe` | 只取文件信息：`{ok,probe_id,pages,kind,name,size}`（文件暂存节点端，2 小时清理） |
| POST | `/api/print` | 下单打印：`file` 或 `probe_id` + `pages` + `orient` + `copies` + `device` + `printer` |
| GET | `/api/status` | 队列、最近记录、打印机列表、配置 |
| GET | `/api/job/{id}` | 单任务状态：`queued / printing / done / failed` |
| POST | `/api/settings` | 修改节点配置（即时生效） |
| POST | `/api/retry` | 重打某个任务 |
| GET | `/` | 本机网页控制台 |

---

## 打印引擎

| 类型 | 实现 | 说明 |
|---|---|---|
| PDF | **pdfium 进程内渲染** → GDI | 不依赖外部程序，页码精确，约 0.3~0.5 秒/页 |
| 图片 | GDI `StretchDIBits` | 24bpp BGR，等比缩放居中，多页 TIFF 逐页 |
| Word/Excel/PPT | 系统 `print` / `printto` 动词 | 走已装的 WPS/Office，无法传页码与方向 |
| PDF（兜底） | SumatraPDF 静默打印 | pdfium 不可用时的备选 |

纸张方向通过 **DEVMODE** 下发（真正的纸张横向，不是缩小图片）；实测 A4 物理尺寸可在 4961×7016 ↔ 7016×4961 间切换。

---

## 已知限制

- Office 文件的**页码与方向**由 WPS/Office 自身决定，命令行无法传递
- 需要节点与手机在同一局域网；跨网请走 VPN 并设置访问密钥
- Windows 节点以当前登录用户身份运行，注销后需重新登录（或用开机自启）
- ESP32 节点方案仍在设计阶段，PCLm 兼容性待验证

---

## Roadmap

- [x] Windows 节点：接收 / 队列 / 三类引擎 / 网页控制台
- [x] 手机端：分享即打印、页数预检、页码选择、纵横方向、局域网发现
- [x] 常驻与自愈：单实例锁、守护重启、日志轮转
- [ ] ESP32-S3 打印节点（透传 PCLm，详见 `esp32/方案设计.md`）
- [ ] 打印预览缩略图
- [ ] 多节点选择与负载切换

---

## License

[MIT](LICENSE)
