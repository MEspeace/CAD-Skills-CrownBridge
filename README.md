# CAD-Skills CrownBridge

**给几个参数，它在贝尔平台的 CrownCAD 里建好零件，再装配、检查一遍。**

贝尔教育平台（`v2.bell-lab.com`）里嵌着网页版 CrownCAD。这个项目用一个本机脚本加一个 Chrome 扩展来操作它，做出来的零件和装配都有完整的特征树，可以自己接着改。它是 [CAD-Skills](https://github.com/MEspeace/CAD-Skills) 的配套项目。

[English](README_EN.md) · [安装](#安装) · [开始使用](#开始使用) · [工作流程](docs/工作流程.md) · [出错怎么办](#出错怎么办)

| 贝尔 CrownCAD 里的装配 | 本地 SolidWorks 里的同一对 |
|---|---|
| ![两个啮合的斜齿轮，在 CrownCAD 中](docs/images/gear-bell.png) | ![两个啮合的斜齿轮，在 SolidWorks 中](docs/images/gear-solidworks.png) |

## 能做什么

| 内容 | 自动完成 |
|---|---|
| **一对斜齿轮** | 左旋、右旋各建一个零件，按中心距和齿轮配合装好。转动几度再查干涉，保存重开后复查 |
| **法兰和圆柱** | 两个零件分开建，圆柱穿进法兰中心孔，同轴并保持 13 mm 端面距离 |

每个零件都在自己的“三维设计”文件里，配合只在单独的“三维装配”文件里做。

装配通过后，还能给每个零件画一张**带尺寸的二维工程图**，存在贝尔的“工程图绘制”里，见[下面](#二维工程图)。

斜齿轮有两条路径：

```
齿轮参数 ─┬─ 路径 A：直接到贝尔 ─────────────────────┐
          │                                          ▼
          └─ 路径 B：先在本地 SolidWorks       贝尔：建零件 → 装配
               建模、配合、转动、查干涉 ─通过→ → 转动后查干涉 → 重开再查
```

## 需要什么

- Windows 和 [Python 3.10](https://www.python.org/downloads/)，不用另装 Python 包
- Chrome，以及能在贝尔平台新建三维设计和三维装配的账号
- 路径 B 另外需要 SolidWorks 2025，和放在本仓库旁边的 [CAD-Skills](https://github.com/MEspeace/CAD-Skills)

## 安装

**1. 下载并生成扩展**

```powershell
git clone https://github.com/MEspeace/CAD-Skills-CrownBridge.git
```

```powershell
Set-Location .\CAD-Skills-CrownBridge\CrownBridge
```

```powershell
py -3.10 -X utf8 .\configure.py
```

最后一条会生成 `CrownBridge\extension` 文件夹，里面有只属于你这台电脑的随机密钥。**不要把这个文件夹发给别人。**

**2. 装进 Chrome**

1. 打开 `chrome://extensions`，打开右上角的“开发者模式”。
2. 点“加载已解压的扩展程序”，选刚生成的 `CrownBridge\extension`，不要选 `extension-template`。
3. 登录贝尔平台，刷新页面。

**更新时**，拉取新代码后运行下面的命令，再到 `chrome://extensions` 点扩展的刷新按钮，并刷新贝尔页面。密钥会保留。

```powershell
py -3.10 -X utf8 .\configure.py --update
```

## 开始使用

Chrome 里只留一个贝尔页面，停在**三维设计列表**。在 `CrownBridge` 文件夹里运行：

```powershell
py -3.10 -X utf8 -B -u .\gear_run.py 7001 --teeth 24 --module 3 --helix 15 --width 24 --bore 24
```

`7001` 是编号，用在所有文件名里，每次换一个新的。最后出现 `PASS` 才算完成，一般要 6 到 10 分钟，主要是等贝尔服务器。运行期间不要动那个贝尔页面。它可以在后台，也可以最小化。

先在 SolidWorks 里检验，就加上 `--via solidworks`。运行前先关掉自己的 SolidWorks：

```powershell
py -3.10 -X utf8 -B -u .\gear_run.py 7002 --via solidworks --teeth 24 --module 3 --helix 15 --width 24 --bore 24
```

法兰和圆柱：复制 [assembly-job.json](Flange/assembly-job.json) 为 `Flange\job-7003.json`，把里面三个文件名的编号改成 `7003`，再运行：

```powershell
py -3.10 -X utf8 -B -u .\split_run.py ..\Flange\job-7003.json ..\Flange\benchmark\split-7003
```

### 二维工程图

上面两条命令都可以加 `--drawing`，装配通过后接着画图。零件早就建好了，就单独运行：

```powershell
py -3.10 -X utf8 -B -u .\drawing_run.py ..\Gear\job-7001.json ..\Flange\benchmark\drawing-7001
```

每个零件一张图，按 1:1 自动选 A3 到 A0 中放得下的最小图幅。图上有主视图、剖视图（实心圆柱用投影视图）、中心线和尺寸，齿轮另有一份参数表。**每个尺寸都由网页量出来，和任务里的数值一致才放上去**，对不上就停下。

公差、表面粗糙度、材料和技术要求程序不会替你定，需要自己补。

全部选项、每条配合的含义和手动做法见[工作流程](docs/工作流程.md)。

> 每次运行都会在你的贝尔账号里新建两个零件和一个装配，加了 `--drawing` 还有两张工程图。脚本不会删除或改动其他文件，用完的测试文件要自己清理。

## 出错怎么办

先看网页的实际状态，再决定下一步。大多数情况可以接着跑，不会重建已有的内容：回到三维设计列表，运行

```powershell
py -3.10 -X utf8 -B -u .\gear_run.py 7001 --resume
```

| 提示或现象 | 处理 |
|---|---|
| 没有连接到贝尔页面 | 确认扩展已启用，刷新贝尔页面 |
| 请只保留一个贝尔页面 | 关掉多余的，留一个停在三维设计列表 |
| 端口 18763 无法监听 | 另一个脚本还在跑，先结束它。同时只能运行一个 |
| SolidWorks 正在运行 | 保存并关闭自己的 SolidWorks，再运行路径 B |
| 编号已用过 | 换一个新编号 |
| 特征未完成或未知 | 换新编号重做，旧文件自己决定留不留 |

## 准不准

实测记录都在[工作流程](docs/工作流程.md#实测记录)里，包括停下过的那些。使用前请知道：

- **结果要自己核对后才能用于生产。** 程序检查的是几何尺寸、干涉和间隙，不包括强度、精度等级和可加工性。
- **贝尔的斜齿轮不是严格的螺旋面。** 齿宽中间会略微缩进去，按体积推算约 0.05 到 0.2 mm。要精确齿形，用路径 B 在 SolidWorks 里生成的那一份。
- 贝尔的一对斜齿轮，齿数必须相同、旋向相反，压力角为 20°。
- 贝尔或 CrownCAD 改版后可能需要更新脚本。目前只支持中文界面。

## 安全

扩展只能访问贝尔平台、嵌入的 CrownCAD 和本机地址 `127.0.0.1`，并且只执行带本机密钥的脚本发来的操作。它不读取也不保存你的账号密码。详见[安全说明](SECURITY.md)。

## 文档

| 文档 | 内容 |
|---|---|
| [工作流程](docs/工作流程.md) | 自动和手动步骤、实测记录、出错处理 |
| [与 CAD-Skills 的衔接](docs/CAD-Skills衔接说明.md) | 工序记录和任务文件的格式 |
| [旧流程](docs/旧流程.md) | 最早的单零件拆分做法 |
| [参与开发](CONTRIBUTING.md) | 测试方法和提交要求 |
| [更新记录](CHANGELOG.md) | 每个版本改了什么 |

<a id="contributors"></a>
## 贡献者

由 **[mespeace](https://github.com/MEspeace)** 开发，**[Claude](https://github.com/claude)** 和 **[Codex](https://github.com/codex)** 协助。

本项目是个人作品，与贝尔、CrownCAD、达索系统没有隶属或合作关系，相关名称归各自所有者。请遵守你所用平台的使用规定。

[MIT 许可证](LICENSE)
