# 桌面猫咪 · CatPet

一只真的养在 Windows 桌面上的猫：在桌面任意位置行走、奔跑、上窗台、爬猫爬架、打盹伸懒腰；点空白处叫它跑过去，按住能牵着它走；开机问好，到点提醒今日任务，关注的人发微信会喊你，退出或关机前先把今天没做完的事报一遍再道别。

纯 Python + 纯 Win32 分层窗口，不用 Electron、不用 Qt。默认用手绘序列帧渲染（另保留一套程序化三维椭球后端作对照）。

![截图](docs/screenshot.png)

---

## 怎么跑

### 直接玩（推荐）

到 [Releases](https://github.com/gengxinlin1987-droid/cat-desktop-pet/releases) 下载 `CatPet.exe`，双击即可。单文件，不用装 Python，不用配环境。首次启动 3~8 秒（要先自解压），之后常驻；内存约 140 MB。

### 从源码跑

```bat
pip install -r requirements.txt
启动猫咪.bat
```

也可以直接双击 `main.pyw`，或 `python -m catpet`。需要带 tkinter 的官方 Python（3.10+）；缺 tkinter 时 `main.pyw` 会自己找一个装得完整的解释器重开。

> **本仓库不含序列帧素材**：`assets/sprites/`（13 套动作的 PNG + 每套一个 `frames.npy`，约 42 MB）和打包好的 exe 都没进 Git。要自己跑，需把素材目录补进 `assets/sprites/`（生成办法见下文“做一套新动作”，或从 Release 的包里取）；打包配置里用到的 `assets/app.ico` 同理，任意一张猫 PNG 都能现生成。

## 它能干什么

| 能力 | 怎么回事 |
| --- | --- |
| 桌面自由漫游 | 二维台面物理：把每个窗口**露出来的顶边**当台面，猫会走上去、沿边缘踱步、走到头再跳到别的台面；脚下的窗口被关掉会自然掉下来 |
| 动作自然 | 权重状态机：走动 / 疾跑 / 停歇 / 张望 / 坐下 / 舔毛 / 伸懒腰 / 睡觉；掉头有 5 帧转身过场，不会侧视→正视硬跳 |
| 经典卡通手感 | 拉伸挤压、前倾斜切、急停打滑、高速时半透明残影（龟兔赛跑式的橡皮管动画，全部程序生成，不搬任何影视画面） |
| 不挡活 | 只站窗口顶边不压内容；与前窗重叠 >16% 时整只淡到 45%，降到 8% 以下才淡回来（避免沿边缘走时忽明忽暗）；鼠标靠近或拖动时立即恢复 |
| 点哪跑哪 / 牵着走 | 点桌面空白 → 疾跑过去（够高就跳上窗沿），到达急停；按住拖动 → 持续引导方向；菜单里还能开“一直跟着鼠标”。靠全局鼠标轮询实现，只观察不吞事件 |
| 猫爬架 | 右下角一座四层爬架（160×330），横板当台面用；可收起、可一键让它上架/下来 |
| 小鼠客串 | 每隔 3~10 分钟冒一只小老鼠横穿桌面，猫会去追；两套皮肤（棕鼠 / 灰鼠） |
| 语音 | 微软 Edge 神经网络语音（`edge-tts`，晓伊/晓晓），MCI 播放 mp3、按句缓存；断网自动退回 SAPI |
| 开机问好 | 写 `HKCU\...\Run`，用 pythonw 启动不弹黑框；按时段问好并顺带报今天有几项任务 |
| 今日/明日任务 | 独立面板（今天 / 明天双页签），条目形如 `09:30 交季度报表`；到点冒气泡 + 语音，未点“完成”则每 10 秒再喊一次，共 4 次 |
| 微信提醒（只读） | 定期截屏微信会话列表 + Windows 自带本地 OCR，认出“关注的人”发来新消息就冒气泡念一句。不联网、不点、不发、不读聊天内容 |
| 退出 / 关机道别 | 托盘退出、右键退出、`Alt+F4`、系统关机（`WM_QUERYENDSESSION`）四条路径都会先弹面板：列出今天没做完的事 + 道别语，确认才走 |

详细实现说明（渲染管线、台面模型、状态机、语音与 OCR 细节、配置项逐条解释）在 [README-full.md](docs/README-full.md)（本地随程序发布的长文档）。

## 怎么玩

| 操作 | 反应 |
| --- | --- |
| 左键点头部 | 眯眼、蹦一下、冒爱心、喵一声 |
| 左键点身体 / 尾巴 | 扭头看你，“别戳我啦” |
| 按住拖动 | 被拎起来（四肢晃），松手落地 |
| 双击 | 打开今日任务面板 |
| 右键 | 菜单：今日任务 / 明日任务 / 设置 / 让猫睡一会儿 / 换个位置 / 上爬架 / 下来走走 / 放老鼠 / 退出 |
| 点桌面空白 | 猫跑过去（右键菜单里可以关掉） |
| 托盘图标右键 | 同上菜单 |

## 任务提醒为什么可靠

任务与“提醒时间”绑定，到点由主循环（60ms 一跳）检查，与猫当前在干什么无关：

- 到点：气泡 + 语音，气泡不会被其它想法（“唔…睡饱了”）顶掉；
- 没点“完成”：隔 10 秒再喊，共 4 次，然后放弃这一条（不骚扰一整天）；
- 迟到宽限：开机后发现已过点但当天未提醒过的，仍会补报一次；
- 跨天：零点自动把“明天”的条目并进“今天”，只并入一次。

面板入口四处：托盘菜单、猫身上右键、双击猫、设置面板里的按钮。

## 微信提醒的边界（请先读）

- **只读**：截的是微信窗口像素，不注入、不读数据库、不碰你的聊天内容；识别用 Windows 自带的 `Windows.Media.Ocr`（离线）。
- 需要微信窗口开着、且没被最小化 / 没被别的窗口完全盖住；只看得见会话列表最上面几行（默认 6 行）。
- 认名字有 OCR 误差，填“能稳定认出来的字”成功率更高（比如只填名字里的两个字）。
- 同一人 90 秒内不重复喊。

## 退出 / 关机道别

| 触发 | 行为 |
| --- | --- |
| 托盘 / 右键退出、`Alt+F4` | 先弹「先别急着走」：今天完成 n/m、未完成清单、道别语；点「确认退出」才退 |
| 关机 / 重启 / 注销 | 先**否决**这次关机（`WM_QUERYENDSESSION` 返回 0）拦下来，弹出「系统要关机了」；点「确认关机」才自己提权调 `ExitWindowsEx` 放行 |

两个面板都有 `Esc` = 取消；没有未完成任务时只给一句简洁道别，不摆空清单。设置里关掉“关机道别”则整套提醒不弹。

## 打包成 exe

```bat
pip install pyinstaller
python -m PyInstaller catpet.spec --noconfirm --clean
```

产物 `dist\CatPet.exe`（约 69 MB，单文件）。`catpet.spec` 里几个关键点：素材整目录打进去（`--add-data`）、`winsdk` 整包 `collect_all`（OCR 的 `.pyd` 是动态加载的）、`edge_tts` 等显式 `hiddenimports`、`upx=False`（压缩壳容易被杀软误报）。

只有一两个 cp 想核对打包环境是否健康，可以单独打个控制台探针：

```bat
python -m PyInstaller --noconfirm --onefile --console --name ocr_probe ^
    --collect-all winsdk --paths . tools\probe_ocr.py
dist\ocr_probe.exe
```

它会依次打印“找微信窗口 / 抓图 / 建 OCR 引擎 / 扫一轮”四步是否通过及耗时。

## 项目结构

```
main.pyw              入口（检 tkinter，必要时换解释器重开）
catpet/
  app.py              主循环：窗口、事件、任务调度、微信队列、退出/关机流程
  brain.py            行为状态机与二维台面物理（走/跳/跑/转身/扑击）
  painter.py          渲染后端分发（sprite / 3d）+ 降采样与预乘 alpha
  sprites.py          序列帧加载、按位移推进步频、镜像与回退策略
  layered_window.py   逐像素透明窗口（UpdateLayeredWindow）+ 消息回调
  ui.py               任务面板 / 设置面板 / 退出提醒面板（Tk，独立顶层窗）
  tasks.py            任务数据模型、时间解析、到点判定、跨天 rollover
  wechat.py           微信只读识别：找窗口 → 抓图 → 红点定位 → 本地 OCR → 名字比对
  speech.py           edge-tts → mp3 → MCI 播放，按句缓存，断网回退 SAPI
  tray.py             托盘图标与菜单（纯 Win32，不用第三方库）
  cattree.py          右下角猫爬架（分层窗口，鼠标穿透）
  mousecameo.py       小鼠客串：时序、路径、两套皮肤
  config.py           配置模型、迁移、读写
  desktop.py          虚拟桌面 / 工作区 / 显示器信息
  autostart.py        开机自启注册表
  render/             三维椭球后端（可选，作对照）
assets/sprites/<动作>/ 序列帧 + meta.json（**不在本仓库**，约 42 MB）
tools/                抽取素材、自检、实机验证脚本
pack/                 打包用版本信息、面向使用者的说明
catpet.spec           PyInstaller 配置
```

## 配置项（精选）

配置文件在 `%APPDATA%\CatPet\config.json`（删掉即恢复默认），日志在同目录 `catpet.log`，任务在 `tasks.json`。`CATPET_HOME` 环境变量可以把这三样改到别处。

| 字段 | 作用 |
| --- | --- |
| `name` / `width` / `height` | 名字（出现在问好道别里）/ 窗口尺寸（默认 150×170） |
| `free_roam` / `hop_chance` | 是否全屏漫游 / 换台面时选择起跳的概率 |
| `avoid_occlusion` / `ghost_alpha` | 挡住工作时是否自动变淡 / 变淡后不透明度 |
| `speech_enabled` / `voice_name` / `speech_rate` | 语音开关 / 音色 / 语速 |
| `task_remind_enabled` / `task_remind_say` | 任务到点是否语音 / 播报语（`{time}` `{text}` `{name}`） |
| `task_repeat` / `task_repeat_gap` | 未点完成时重复播报次数（4）/ 间隔秒（10） |
| `wechat_watch` / `wechat_names` / `wechat_poll` | 微信提醒开关 / 关注名单（逗号分隔）/ 扫描间隔 |
| `farewell_enabled` / `farewell_text` | 退出/关机提醒开关 / 道别语（`{done}` `{total}` `{pending}` `{percent}` `{name}` `{date}`） |
| `cat_tree` / `tree_width` / `tree_height` | 猫爬架开关 / 尺寸 |
| `mouse_cameo` / `mouse_gap_min` / `mouse_gap_max` | 小鼠客串开关 / 间隔秒数区间 |
| `autostart` | 开机自启 |

## 自检脚本

```bat
python tools\test_farewell.py     :: 退出/关机提醒三场景（真关机动作打桩）
python tools\test_remind_flow.py  :: 到点提醒链路：气泡不被顶掉、播报语、不重喊
python tools\test_tasks.py        :: 任务：时间解析、迟到宽限、跨天
python tools\test_wechat.py       :: 微信判定逻辑（离线，不用开微信）
python tools\test_tree.py         :: 猫爬架：台面、预乘、三条命令
python tools\test_mouse.py        :: 小鼠：皮肤/朝向/走位/退场
python tools\test_turn.py         :: 转身状态机
python tools\test_roam.py         :: 漫游物理（不开窗口）
python tools\smoke_test.py        :: 真窗口跑 12 秒，截图 + 帧率
```

自检脚本都用独立的 `CATPET_HOME`，不会动你真实的设置和任务。

## 做一套新动作

1. 生成一段同一角色、固定机位、纯色背景的动画短片；
2. `python tools\extract_sprite_frames.py <视频> <动作名> --auto-loop` 自动抠底、对齐、挑周期；
3. 放进 `assets/sprites/<动作名>/`，重启即生效，**不用改代码**；缺少某个动作时自动回退并打 warning，不会拿行走帧当待机播。

## 已知限制

- 仅 Windows 10/11 64 位（分层窗口 + `WM_QUERYENDSESSION` + UWP OCR 都是 Windows 专有）。
- 单文件 exe 每次启动要解压约 130 MB，开机自启会慢几秒；在意启动速度可改用 `--onedir` 打包。
- 微信 4.x 的 UIA 读不到会话列表，所以走截屏 + OCR（见“微信提醒的边界”）。
- 序列帧素材约 42 MB，不进 Git。

## 致谢

- 逐像素透明窗口 + 预乘 alpha + `UpdateLayeredWindow` 的工程套路参考了 [LWS0912/hermes-desktop-pet](https://github.com/LWS0912/hermes-desktop-pet)（`pet.pyw`）——那几个必须显式声明 `argtypes` 的坑（否则 64 位句柄截断、窗口全透明）确实是看了它的代码才少走弯路。
- 造型与玩法参考了 [ayangweb/BongoCat](https://github.com/ayangweb/BongoCat)、[qianyiai/KuroCat](https://github.com/qianyiai/KuroCat)、[ChaozhongLiu/DyberPet](https://github.com/ChaozhongLiu/DyberPet)。

## License

MIT
