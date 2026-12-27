# 安全说明 / Security

## 扩展能做什么

| 项目 | 说明 |
|---|---|
| 能访问的地址 | `v2.bell-lab.com`、嵌入的 `cad-aps2.crowncad.com`，以及本机 `127.0.0.1` |
| 谁能让它操作 | 只有本机上持有密钥的脚本。监听只开在 `127.0.0.1:18763`，脚本结束就关闭 |
| 操作范围 | 每个操作都写明页面类型和文件 ID，与当前页面不符就不执行。列表页的删除、复制和导出不开放 |
| 账号信息 | 不读取、不保存密码。它使用你在 Chrome 里已登录的贝尔页面 |

同一台电脑上能读取你个人文件的程序，也能读到这个密钥。不用时可以在 `chrome://extensions` 里停用扩展。

## 不要分享的文件

以下内容已被 Git 忽略，提交前仍请看一眼：

- `CrownBridge/extension/`：内有 `key.js` 密钥，用旧流程时还有你的文件 ID
- `Flange/benchmark/`、`Gear/work/`：运行记录，内有贝尔文件 ID 和本机路径

密钥泄露时，删掉整个 `extension` 文件夹，重新运行 `configure.py`，再到 Chrome 里重新加载。

## 报告安全问题

请用本仓库 **Security** 页的 **Report a vulnerability** 私下报告。没有这个按钮时，请只开一个不含细节的 Issue，说明需要私下联系。不要在公开 Issue 里贴密钥、账号或运行日志。

---

The extension reaches only the Bell platform, its embedded CrownCAD frame and `127.0.0.1`. It acts only for a local script that holds the random key in `CrownBridge/extension/key.js`. It never reads or stores passwords. Do not share the `extension` folder or run logs. Report problems privately through the **Security** tab, or open an issue without details and ask for a private contact.
