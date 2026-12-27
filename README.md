# CAD-Skills CrownBridge

将 CAD-Skills 的 five 法兰工序记录重放到贝尔内嵌的 CrownCAD，通过 Chrome 扩展和本地 Bridge 生成原生零件与装配。操作限于 CAD 页面内，不调用系统鼠标或键盘。保留本地 SLDPRT 为主模型。

## 当前进度

- 已分段实测完成空分支法兰建模、圆柱生成、零件自动命名、原生装配、固定法兰、同轴心和 13 mm 轴向定位。
- 装配重开后，零件名称与配合保留。实测最小间隙 0.05 mm，无干涉。圆柱可绕轴转动。
- 本版支持 CN-M 示例法兰，外径 144 mm、孔径 42 mm、总长 34 mm，配 Ø41.9 × 60 mm 圆柱。仅按已验证的工序和尺寸运行。实体拆分后用标准三视图跳转至原生装配。
- 已加入圆柱边线补选和窗口状态记录。最新连续测试已暂停，尚无三轮完整计时结论。不同窗口状态下的清单刷新和选点稳定性仍待验证。

## 本地使用

使用 Python 3.10 和 Chrome。进入 CrownBridge，运行 `py -3.10 configure.py`，按提示输入贝尔模型 ID、CrownCAD 项目 ID 和测试零件文档 ID。生成的 extension 目录含本机密钥，已排除在版本控制之外。在 Chrome 扩展管理页加载该目录，打开已授权的贝尔测试项目。当前脚本按 testV2. 文档、中文界面和 MMGS 单位校验。

在 PowerShell 中执行下列命令。第二行会在项目中创建新分支、实体文档、装配和工程图，请使用未占用的分支号。

```powershell
py -3.10 -B -m unittest test_assembly_series test_series test_interfaces
.\Invoke-BellAssembly.ps1 -Branches 6101,6102,6103
```

可用 `-Calls` 指定本地 CAD-Skills 记录器的 Flange-CN-M.calls.json。入口为 cad_skills.py 的 CADSkills.native_assembly，流程见 assembly_series.py。build_flange.py、BellRecorder.cs 和补丁用于对接本机 CAD-Skills 的 five 生成器。示例工序和数值基准位于 Flange。仓库不含真实项目地址、私有密钥、运行日志或 CAD 模型。

失败时检查当前命令和分支状态。脚本不会自动重复不确定的提交。结果保存在本机 Flange/benchmark 下。计时区分零件生成、装配保存请求和重开后的完整复验。

