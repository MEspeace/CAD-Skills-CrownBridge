# 参与开发

由 **[mespeace](https://github.com/MEspeace)** 开发，**Claude** 和 **Codex** 协助。欢迎提 Issue 和 PR，中文或英文都可以。

## 提 Issue

写清楚运行的命令、停在哪一步、网页当时的样子。日志在 `Flange/benchmark/<本次文件夹>/progress.jsonl`，**粘贴前先删掉里面的文件 ID**，不要上传整个文件夹或 `extension` 文件夹。

## 改代码

先跑离线测试，不会打开贝尔或 SolidWorks。测试要用 18763 端口，请先结束正在运行的脚本。在 `CrownBridge` 文件夹里：

```powershell
py -3.10 -X utf8 -B -m unittest discover -p "test_*.py"
```

改了扩展的脚本，再跑下面这条，需要 Node.js：

```powershell
node --test test_extension.cjs
```

几条约定：

- **不能盲目重复提交。** “确定”“确认”“创建”点过之后，先读网页的实际状态，再决定下一步。
- 每次改扩展都要提高版本号，并同步更新各脚本接受的版本列表。扩展模板在 `extension-template`，不要直接改生成的 `extension`。
- 离线测试通过不代表网页上能用。改到贝尔操作时，请在 PR 里写明实测的编号、参数和结果，停下过也要写。
- 只提交你有权公开的内容，不要提交客户图纸、账号信息和运行日志。

贡献的内容按 [MIT 许可证](LICENSE) 发布。
