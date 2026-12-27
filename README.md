# CAD-Skills CrownBridge

将 [CAD-Skills](https://github.com/MEspeace/CAD-Skills) 的法兰工序记录重放到贝尔内嵌的 CrownCAD，生成带原生特征树的法兰、配合圆柱和装配文档。本地 **SLDPRT 是主模型**，设计核算与验算留在本地。Bridge 读取工序 JSON，在网页端复刻几何，并检查装配结果。

**当前状态**　CN-M 法兰和圆柱已分段跑通，装配保存并重开后，两个零件名、固定状态、同轴心和轴向距离均保留。连续实验已暂停，尚无三轮无中断的完整耗时或最快成绩。

[安装](#安装) · [使用](#使用) · [已实现的功能](#已实现的功能) · [结果与计时](#结果与计时) · [未解决的问题](#未解决的问题) · [排查与恢复](#排查与恢复)

## 安装

### 1. 准备环境

| 组件 | 用途 |
| --- | --- |
| Windows、PowerShell 5.1 或更高版本、Python 3.10 和 `py` 启动器 | 运行原生装配流程。Python 主流程使用标准库 |
| Chrome、已登录的贝尔账号 | 加载 CrownBridge，需有权在测试项目中创建分支、零件、工程图和装配 |
| Git 或 GitHub 仓库 ZIP | 下载私有仓库，需要仓库读取权限 |
| Node.js（可选） | 使用 `bridge.cjs status` 检查连接，或运行旧版命令接口 |
| SOLIDWORKS 和 CAD-Skills 的 `five` 构建环境（可选） | 在本地重新生成主模型与工序记录。使用随仓库提供的示例记录可跳过 |

在 PowerShell 中下载仓库。使用 ZIP 时，解压后进入其中的 `CrownBridge` 文件夹即可。下文命令均在该文件夹内执行。

```powershell
git clone https://github.com/MEspeace/CAD-Skills-CrownBridge.git
Set-Location .\CAD-Skills-CrownBridge\CrownBridge
py -3.10 --version
```

### 2. 绑定贝尔测试零件

当前流程按**中文界面、MMGS 单位和名为 `testV2.` 的零件文档**校验，文档名末尾有英文句点。版本历史需要有“起始”节点。从贝尔进入该零件，在 Chrome 开发者工具的“元素”面板中查找 `cad-aps2.crowncad.com/cad/workspace/p/`，读取嵌入框架的 `src`。只使用自己有权编辑的测试项目。

| 配置提示 | 从哪里取值 | 格式 |
| --- | --- | --- |
| `Bell test model ID` | 贝尔地址 `https://v2.bell-lab.com/solidworks/model?id=<模型ID>` | 1 至 24 位数字 |
| `CrownCAD project ID` | 框架地址 `…/cad/workspace/p/<项目ID>/d/<零件文档ID>` 中的 `p/` 后一段 | 24 位小写十六进制 |
| `CrownCAD test part document ID` | 同一框架地址中 `d/` 后的零件文档 ID，去掉查询参数 | 24 位小写十六进制 |

只输入 ID，不要粘贴完整链接。第三项应对应源零件，避免填入装配或工程图的 ID。

```powershell
py -3.10 .\configure.py
```

[配置脚本](CrownBridge/configure.py) 从 `extension-template` 生成本机的 `extension`，将目标文档写入 `target.json`，并创建随机密钥 `key.js`。整个生成目录已被 Git 忽略，请勿分享。脚本不会覆盖已存在的目录。

### 3. 加载 Chrome 扩展

1. 打开 `chrome://extensions/`，启用开发者模式，选择“加载已解压的扩展程序”。
2. 选择上一步生成的 **`CrownBridge\extension`**，不要选择 `extension-template`。确认出现 **CrownBridge · test**。
3. 保存网页中已有的工作后，刷新贝尔测试页并打开源零件。只保留一个已连接的目标页面，等模型加载完毕。
4. 更换项目或更新扩展模板时，先停止本地脚本，将原 `extension` 移到仓库外妥善保管，再运行配置脚本，在扩展管理页重新加载扩展并刷新测试页。新配置会生成新密钥，Chrome 与本地脚本必须使用同一份目录。

Bridge 通过本机 `127.0.0.1:18763` 通信。运行命令时脚本会启动监听，无需单独启动常驻服务。一次只运行一个 Bridge 命令。建模由扩展向 CAD 页面内的控件和画布发送事件，不移动系统鼠标，不发送系统键盘输入，也不依赖 ChatGPT 浏览器扩展。

## 使用

### 先检查连接和输入

下列命令按需执行。第一条仅查询网页状态，需要 Node.js。第二条离线解析示例工序，不连接贝尔，也不会创建模型。

```powershell
node .\bridge.cjs status
py -3.10 -X utf8 .\cad_skills.py plan ..\Flange\Flange-CN-M.calls.json
```

连接成功时检查 `ok`、`mm` 和 `dialog`。待运行的源零件应显示 `ok: true`、`mm: true`、`dialog: false`，并且没有正在编辑的草图。原文档可以已有模型，脚本会从“起始”另建空分支。离线 `plan` 只能检查命令转换，不能证明网页装配已成功。

开发者也可以按需执行以下离线单元测试，检查工序转换、保存回执处理、装配引用校验、扩展配置和本机通信。这些测试不会打开 SOLIDWORKS 或连接贝尔。测试会短暂占用 18763 端口，请先结束其他 Bridge 命令。

```powershell
py -3.10 -X utf8 -B -m unittest test_assembly_series test_series test_interfaces test_offline test_picks test_catalog test_routing test_extension test_pitch test_split_parts test_split_assembly test_gears test_gear_run
```

### 生成一套原生装配

> **以下命令会写入贝尔项目。** 每轮会创建一个测试分支、两个零件文档、一个装配文档和一张用于跳转的工程图。先确认没有未保存的编辑和未完成的命令，选用未占用的分支号。脚本不会清理旧分支或旧文档。

以下两种入口任选一种。示例以新分支 `6101` 为例。

```powershell
.\Invoke-BellAssembly.ps1 -Branches 6101
```

也可以直接使用 Python，显式指定一个尚不存在的结果目录。

```powershell
py -3.10 -X utf8 -B -u .\assembly_series.py ..\Flange\benchmark\run-6101 6101
```

连续运行时，按顺序传入多个新分支号。任一轮出错，当前批次停止，后面的分支不会继续创建。

```powershell
.\Invoke-BellAssembly.ps1 -Branches 6102,6103,6104 -Pace 0.32
```

| PowerShell 参数 | 说明 |
| --- | --- |
| `-Branches` | 必填。每个编号为 1 至 9999 的整数，同批不得重复 |
| `-BridgeDirectory` | 默认为启动脚本所在的目录。将启动脚本放到其他位置时，指定包含 `assembly_series.py` 和已配置扩展的目录 |
| `-Calls` | 默认使用 [Flange-CN-M.calls.json](Flange/Flange-CN-M.calls.json)。只接受与当前已验证工序和尺寸一致的记录 |
| `-ResultDirectory` | 默认写入 `Flange\benchmark\assembly-yyyyMMdd-HHmmss`。指定时必须使用新目录 |
| `-Pace` | 默认 0.32，范围 0.25 至 1.0。调节部分建模操作的等待时间。数值越小等待越短，选点和预览可能更不稳定 |

运行时可使用其他应用。贝尔窗口可展开或最小化，保持目标页面打开，避免同时编辑该 CAD 文档。装配选点要求 CAD **画布**宽至少 900 像素、高至少 360 像素，宽高比大于 1.5。不要在选点过程中调整页面缩放或画布布局。

### 使用本地 CAD-Skills 记录

已有 `cad-skills-ops/1` 格式、单位为 `mm` 的 CN-M 法兰记录时，直接通过 `-Calls` 传入。网页入口读取 `.calls.json`，不能直接解析 `.SLDPRT`、STEP 或旧版 `replay.json`。

如需重新生成本地记录，先准备含 `sw/solidworks-automation/scripts/five` 的兼容 CAD-Skills 仓库和可用的 SOLIDWORKS 环境。下面的第一条命令在临时副本中编译并调用本地 SOLIDWORKS，第二条才写入贝尔。请按本机环境修改仓库路径，构建和输出目录均需为新目录。

```powershell
py -3.10 -X utf8 .\build_flange.py "D:\CAD-Skills" ..\work\five-build ..\work\flange-out
.\Invoke-BellAssembly.ps1 -Branches 6105 -Calls ..\work\flange-out\Flange-CN-M.calls.json
```

[build_flange.py](CrownBridge/build_flange.py) 通过 [BellRecorder.cs](CrownBridge/BellRecorder.cs) 记录原始工序，生成本地 SLDPRT、STEP 和工序文件。原生装配使用 [CADSkills.native_assembly](CrownBridge/cad_skills.py) 调用 [assembly_series.py](CrownBridge/assembly_series.py)。`build_flange.py --sync` 属于旧版回放路径，本流程无需该选项。

### 分文件装配

每个零件建在自己的「三维设计」文件里，再新建一个「三维装配」文件调入并配合。不经过保存实体、清单刷新和工程图跳转。需要扩展 0.6.1 或更高版本。

```powershell
py -3.10 -X utf8 -B .\configure.py --update
py -3.10 -X utf8 -B -u .\split_run.py ..\Flange\assembly-job.json ..\Flange\benchmark\split-7001
```

第一条只在更新模板后需要，它保留密钥和原有 ID。随后运行 `extension_reload.py`，或在扩展管理页手动重新加载，再刷新贝尔页面。

1. 复制 [assembly-job.json](Flange/assembly-job.json)，把三个文件名改成贝尔中没有用过的名称。
2. 只保留一个贝尔页面，停在三维设计列表。
3. 运行上面第二条命令。中途停止时，先看结果目录中 `progress.jsonl` 的最后一行，在列表页用同一命令加 `--resume` 继续。

| 选项 | 作用 |
| --- | --- |
| `--resume` | 从网页的实际状态继续，不重建已有文件、特征和配合 |
| `--part flange` | 只做一个零件，不装配 |
| `--back` | 通过后回到三维设计列表，便于接着运行下一个任务 |
| `--use "文件名=ID"` | 使用已有的贝尔文件。空零件会建模，完成的零件只核对并保存 |

配合全部在装配树中选取：两条 `基准线1` 重合，两个 `前视基准面` 相距 13 mm。验收时分别读取两个零件的质量属性，重心差须为 `(0, 0, 5.608)` mm。差值为 31.608 表示方向相反，程序会修改一次再复核。

#### 斜齿轮

一条命令从参数做到贝尔装配，需要 [CAD-Skills](https://github.com/MEspeace/CAD-Skills) 中带斜齿轮的版本：

```powershell
py -3.10 -X utf8 -B -u .\gear_run.py 7001 --teeth 24 --module 3 --helix 15 --width 24 --bore 24
```

加上 `--via solidworks` 会先在本地 SolidWorks 里建两个齿轮、配合、转动并检查干涉，全部通过后才把同一组参数转给贝尔。

两个齿轮分别用贝尔的「圆柱齿轮」生成，再按中心线、中心距、相位角和齿轮配合啮合。验收包括转动几度后重新检查干涉。两个齿轮的齿数须相同、旋向相反，原因和手动步骤见 [工作流程](docs/工作流程.md)。

## 已实现的功能

| 阶段 | 已实现的行为 |
| --- | --- |
| 法兰建模 | 从空分支生成 4 个草图、2 个拉伸凸台、2 个拉伸切除、1 个圆周阵列，共 9 个建模节点。核对直径、孔位尺寸、体积、表面积和重心 |
| 配合圆柱 | 在同一分支添加独立的 Ø41.9 × 60 mm 圆柱，底面中心为 `(0, 0, -13)` mm。此时共有两个实体 |
| 拆分与命名 | 使用贝尔“保存实体”生成独立零件和装配，按零件类型、直径、分支号命名，回读名称并检查装配实例引用 |
| 原生装配 | 通过新工程图的“标准三视图”引用装配，再用“跳转装配”打开。固定法兰，建立端面距离和同轴心配合，反转距离方向，使圆柱两端各伸出 13 mm |
| 保存与复验 | 关闭装配标签并从工程图重新打开，复核文档 ID、两个实例、固定状态和两条配合，再检查质量属性、干涉及最小间隙 |
| 脚本接口 | [bridge_api.py](CrownBridge/bridge_api.py) 提供基本几何命令，[cad_skills.py](CrownBridge/cad_skills.py) 接收 CAD-Skills 工序。原生装配流程有独立的输入校验 |

以分支 `6101` 为例，项目内应出现零件 `法兰-D144-6101`、`圆柱-D41.9-6101`、装配 `法兰装配-6101` 和工程图 `视图-6101`。在装配树中查找 `距离1` 和 `同轴心1`。圆柱保留绕轴旋转的自由度，显示“欠定义”符合这个示例的设计。工程图用于重新打开装配，未做生产出图。

### 已验证的样件

法兰外径 Ø144 mm，盘厚 16 mm，凸台外径 Ø76 mm，总长 34 mm，中心孔 Ø42 mm。6 个 Ø12 mm 螺栓孔沿 Ø112 mm 分度圆等距分布。

| 检查项 | 已有装配重开记录 |
| --- | --- |
| 实例与配合 | 2 个原生零件实例，法兰固定，同轴心和 13 mm 端面距离均保留 |
| 间隙与干涉 | 间隙检查阈值 0.1 mm，报告最小间隙 0.05 mm，无干涉。孔与轴直径差为 0.10 mm |
| 装配质量属性 | 体积 367001.328 mm³，表面积 58740.265 mm²，重心 `(0, 0, 12.656)` mm |

## 结果与计时

在结果目录查看 `source.json`（本批输入）、`<分支号>/progress.jsonl`（逐步记录）和 `summary.json`（已通过的轮次）。单件的 `result.json` 只覆盖法兰。**以日志中的 `verified` 和该轮 `PASS` 判断装配完成**。仅有 `save_requested` 不能证明装配已持久化。首轮中途停止时可能还没有 `summary.json`。

用 [run_report.py](CrownBridge/run_report.py) 汇总一个或多个装配结果目录。它只读本地日志，列出每轮是否通过、最慢的三个步骤，以及中断时应先在贝尔核对的内容。日志只能说明本地最后确认到哪一步，云端状态以网页为准。

```powershell
py -3.10 -X utf8 .\run_report.py ..\Flange\benchmark
```

| 字段 | 含义，单位为秒 |
| --- | --- |
| `flange` / `flange_verified_saved` | 从开始建模到法兰树完成 / 单件校验并保存 |
| `cylinder` / `pair_saved` | 单独创建圆柱的耗时 / 从开始建模到双实体源零件保存 |
| `assembly_seconds` | 从双实体源零件保存到装配保存请求阶段结束，包含拆分、刷新清单、工程图跳转和配合 |
| `through_verification` | 从空树开始建模到装配重开复验通过。整批成功后，脚本按此字段选出 `FASTEST` |
| `with_setup` | 在完整复验耗时上再计入返回源文档、创建分支和准备视图的时间 |

**进度记录**　5301 完成原生装配复验。5312 已核实自定义零件名，法兰成形用时 57.86 秒，单独创建圆柱用时 1.39 秒，从开始建模到双实体源零件保存累计 63.68 秒。该轮在同轴心选边时中断，补选后完成重开复验，不能计作连续跑通的全程成绩。5313 在螺栓孔定位尺寸回读后暂停，未计入结果。

## 未解决的问题

| 问题 | 当前边界和处理方式 |
| --- | --- |
| 画布选点偶发未命中 | 阵列轴和圆柱圆边依赖视图及画布比例。已有重新定向和候选点补选，提交前核对实际面、边和实例名。补选逻辑仍待连续验证 |
| 项目清单更新慢 | 保存实体后，当前会话有时查不到新装配。现流程重载源文档以刷新清单。5312 从拆分完成到清单就绪约 100 秒，耗时随会话波动 |
| 窗口切换与断线 | 当前装配入口记录可见性和焦点。已有隐藏运行及中途切换的记录，尚未证明展开、最小化、来回切换三种情况下都能稳定完成多轮。浏览器冻结、刷新或服务断开仍可能中止任务 |
| 保存超时和续跑 | 单件保存可查版本历史，装配需要重开复验。缺少跨阶段自动续跑和自动回滚，超时后要先查云端结果 |
| 适用范围 | 目前限指定站点、中文界面、文档标题、模板和 CN-M 尺寸。还不能复刻任意 SLDPRT、保证任意模型两端树节点一一对应，或向任意现有装配直接插入、替换零件 |
| 性能结论 | 尚无三轮端到端连续成功的对照数据，无法给出可靠的最快时间和成功率 |

## 排查与恢复

- **连接超时或端口占用**　确认只有一个本地 Bridge 进程，扩展和脚本来自同一配置目录。检查贝尔页面地址与框架中的项目、零件 ID。若有两个已加载的 CrownBridge 副本，只保留本次配置的副本。
- **找不到版本历史、分支或画布**　确认源文档标题为 `testV2.`，切回零件页，等“起始”节点加载。遇到 `Branch already exists` 时先查原分支，另开一轮请换用新编号。
- **名称退回“圆周阵列1”或“圆柱体1”**　检查日志的 `names.mode`。新版扩展支持 `semantic`，旧扩展可能使用 `native`。更新模板后要重新生成并加载扩展，单独刷新 CAD 页不会更新已加载的扩展代码。
- **出现 `stopped`、连接中断或手动暂停**　先运行 `run_report.py` 查看该分支最后确认的步骤，再核对网页中的活动命令、版本历史、已生成文档和配合树。不要直接重复提交“保存实体”或“确定”。已生成的文档可能仍然存在，脚本不会自动删除。确认状态后再决定保留现场或用全新分支和结果目录重跑。

仓库只提供扩展模板、示例工序和核对基准。生成的扩展包含真实项目地址和本机密钥，运行结果也可能包含内部文档 ID，请将它们保留在本地。
