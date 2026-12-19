# 桌面猫咪 · CatPet

一只真的养在 Windows 桌面上的猫：**用三维椭球实时渲染出来的**，会走动、会转身、会坐下打盹、会跟着鼠标看你，开机自己出现跟你打招呼，关机时跟你道别并汇报今天任务做完没有。

![截图](docs/screenshot.png)

---

## 为什么不是“会动的贴图”

大多数桌宠是几帧 PNG 循环播放，只能正面看。这只猫的每一帧都是**当场算出来的三维画面**：

- 猫由约 50 个**带朝向的三维椭球**组成（躯干、头、腮、口鼻、眼、耳、四肢、尾节……）。
- 每个椭球都用“沿视线解二次方程求交点”的方式逐像素成像，带 **z-buffer**，所以前后遮挡是真的，不是叠图。
- 因此它能**连续转向**：从正面 0° 到侧面 90° 到背影 180°，中间任何角度都成立；走路转身时你能看到它整个身体转过去。
- 光照按法线实时计算（环境光 + 漫反射 + 边缘光 + 高光），所以姿态一变，明暗跟着变。
- 输出是**逐像素 alpha 的预乘位图**，交给 `UpdateLayeredWindow`，边缘干净、没有锯齿方框，透明区域鼠标可以直接点穿。

## 功能

| 需求 | 实现 |
| --- | --- |
| 三维立体感、多角度 | 自研椭球 impostor 渲染器（`catpet/render/`），实时任意角度 |
| 桌面自由走动、动作自然随机 | 权重状态机：走动/停歇/张望/坐下/舔毛/伸懒腰/睡觉，带四腿对角步态、呼吸、眨眼、耳朵抽动、尾巴摆动 |
| 开机自启并自动显示 | 写 `HKCU\...\Run`，用 `pythonw` 启动，不弹黑框 |
| 开机主动问好 | 按时段问好，并顺带报告今天有几项任务 |
| 鼠标点击 / 界面互动 | 单击摸头（眯眼、蹦一下、冒爱心）、拖动搬家、双击开任务面板、右键菜单 |
| 关机自动道别 + 提示任务完成情况 | 捕获 `WM_QUERYENDSESSION`，语音播报“完成 X 项 / 共 Y 项 / 还有 Z 项” |
| 关机提示语可自定义 | 设置面板里直接改文本，支持 `{done}` `{total}` `{pending}` `{percent}` `{name}` `{date}` 占位符，可试听 |
| 代码结构清晰可维护 | 渲染 / 行为 / 窗口 / 语音 / 任务 / 界面分层，互不越界 |

其它细节：深夜更爱睡觉、鼠标靠近会盯着看、贴边自动掉头、同一时间只允许一只猫（互斥量）、位置和设置自动记住。

## 快速开始

```bat
:: 1) 装依赖（Pillow / numpy / pywin32）
pip install -r requirements.txt

:: 2) 启动
启动猫咪.bat
```

也可以直接双击 `main.pyw`，或命令行 `python -m catpet`。

> **需要带 tkinter 的 Python**（官方 python.org 安装包默认带）。如果当前解释器是精简版（没有 tcl/tk），`main.pyw` 会自动换一个装得完整的 Python 重新启动自己。

首次启动会自动把开机自启写进注册表（可在设置里关掉）。

## 怎么玩

| 操作 | 反应 |
| --- | --- |
| 左键单击头部 | 眯眼、蹦一下、冒爱心、喵一声 |
| 左键单击身体/尾巴 | 扭头看你，“别戳我啦” |
| 按住左键拖动 | 整只猫被拎起来（四肢垂下），松手落地 |
| 双击 | 打开「今日任务」面板 |
| 右键 | 菜单：今日任务 / 设置 / 让它睡觉 / 换个位置 / 退出 |
| 鼠标靠近 | 它会盯着鼠标看，瞳孔跟着移动 |

任务面板里勾选完成，猫会当场夸你；全部做完还会专门说一句。

## 关机道别

关机（或注销）时 Windows 会先发 `WM_QUERYENDSESSION`，猫会赶在关机前把这句话念出来：

```
主人，今天辛苦了。今天的任务完成了 {done} 项，一共 {total} 项，
还有 {pending} 项没有完成哦。我先睡啦，晚安，明天见！
```

这句话在「设置 → 关机道别」里可以随便改，占位符会被替换成真实数字：

| 占位符 | 含义 |
| --- | --- |
| `{done}` | 今天已完成项数 |
| `{total}` | 今天总项数 |
| `{pending}` | 还没做的项数 |
| `{percent}` | 完成百分比 |
| `{name}` | 猫的名字 |
| `{date}` | 今天的日期 |

## 目录结构

```
cat-desktop-pet/
├─ main.pyw                 入口（自动挑选可用的 Python）
├─ 启动猫咪.bat             双击启动
├─ catpet/
│  ├─ app.py                主循环、消息泵、菜单、开关机事件、各模块接线
│  ├─ config.py             配置读写（%APPDATA%\CatPet\config.json）
│  ├─ brain.py              行为状态机：此刻在做什么、身体怎么动
│  ├─ painter.py            一帧画面：地面阴影 + 三维猫 + 气泡/特效
│  ├─ layered_window.py     逐像素透明窗口（Win32 分层窗口 + ULW）
│  ├─ speech.py             SAPI 语音，失败自动退回 PowerShell
│  ├─ tasks.py              当日任务与跨天结算
│  ├─ autostart.py          开机自启（注册表 Run 项）
│  ├─ runtime.py            找一个能用的 Python 解释器
│  ├─ ui.py                 tkinter 面板：今日任务 / 设置
│  └─ render/
│     ├─ rasterizer.py      椭球 impostor + z-buffer 软件渲染器
│     ├─ cat_model.py       骨骼姿态、七种预设、程序化毛色花纹
│     ├─ primitives.py      Ellipsoid / capsule / sphere_chain
│     ├─ math3d.py          旋转、插值、缓动
│     └─ compositor.py      预乘 alpha 合成
└─ tools/                   开发者工具（预览、基准、自检、截图）
```

**分层原则**：`render/` 完全不知道“猫在干什么”，只认姿态参数；`brain.py` 完全不知道“怎么画”，只产出姿态和位置；`app.py` 负责把两者和操作系统缝合起来。想换毛色只改 `cat_model.py`，想改行为只改 `brain.py`。

## 渲染是怎么做到实时的

软件三维渲染最怕“每个像素跑一堆 numpy 调用”。这里的做法：

1. **椭球 impostor**：不生成网格、不做三角形光栅化，直接用“射线与椭球求交”的解析解算覆盖率，天然带抗锯齿。
2. **包围盒 + z-buffer**：每个椭球只算它投影框内的像素，深度测试决定谁在前面。
3. **缓冲复用**：颜色/深度/覆盖三块缓冲只分配一次，每帧 `fill(0)`。
4. **分区着色**：小部件走“整块着色再掩码写回”，大部件走“抽取像素 → 着色 → 布尔赋值”，避开 numpy 的 gather 开销。
5. **便宜函数**：用三次方代替 `pow(x, 2.6)`、反复平方代替高次幂、三角波/hash 代替 `sin` 做绒毛噪声。
6. **超采样可选**：`supersample=1` 流畅模式（约 24 fps@264×310），`2` 高清抗锯齿（约 15 fps），设置面板里可切换。

## 配置文件

`%APPDATA%\CatPet\config.json`（删掉即恢复默认）：

| 字段 | 说明 |
| --- | --- |
| `name` | 猫的名字，会出现在问好和道别里 |
| `scale` / `width` / `height` | 大小与窗口尺寸 |
| `supersample` | 1=流畅，2=高清 |
| `topmost` / `shadow` | 置顶 / 地面阴影 |
| `walk_speed` / `curious` | 走动速度 / 跟随鼠标的意愿 |
| `night_sleep` | 深夜更爱睡觉 |
| `speech_enabled` / `speech_rate` / `speech_volume` | 语音开关、语速、音量 |
| `greet_on_start` / `farewell_enabled` | 开机问好 / 关机道别 |
| `farewell_text` | 关机播报文案（支持占位符） |
| `autostart` | 开机自启 |

任务存在 `%APPDATA%\CatPet\tasks.json`，日志在 `%APPDATA%\CatPet\catpet.log`。
设置 `CATPET_HOME` 环境变量可以把这三样都放到别处（便携模式）。

## 开发者工具

```bat
python tools\preview_render.py   :: 六角度 × 七姿态对照图 -> preview\sheet.png
python tools\bench.py            :: 分段耗时（建模/渲染/降采样）
python tools\smoke_test.py       :: 真窗口跑 12 秒，截图 + 帧率统计
python tools\ui_test.py          :: 两个面板开一遍、走一遍保存流程
python tools\make_screenshot.py  :: 生成 README 截图
```

自检脚本都用独立的 `CATPET_HOME`，不会动你真实的设置和任务。

## 致谢

- 逐像素透明窗口 + 预乘 alpha + `UpdateLayeredWindow` 的工程套路参考了 [LWS0912/hermes-desktop-pet](https://github.com/LWS0912/hermes-desktop-pet)（`pet.pyw`）。本项目没有沿用它的 tkinter 贴图方案，改成纯 Win32 分层窗口 + 自研三维渲染，但那几个必须显式声明 `argtypes` 的坑（否则 64 位句柄截断、窗口全透明）确实是看了它的代码才少走弯路。
- 造型与玩法参考了 [ayangweb/BongoCat](https://github.com/ayangweb/BongoCat)、[qianyiai/KuroCat](https://github.com/qianyiai/KuroCat)、[ChaozhongLiu/DyberPet](https://github.com/ChaozhongLiu/DyberPet)。

## License

MIT
