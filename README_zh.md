<div align="center">

# Helium 便携版

全自动构建的 [Helium](https://github.com/imputnet/helium) Windows x64 便携版，集成 Chrome++ 便携化组件。

[![最新版本][badge-release]][link-release]
[![总下载量][badge-downloads]][link-release]
[![构建状态][badge-build]][link-actions]
[![许可证][badge-license]][link-license]

**[English](README.md)** · **简体中文**

**[⬇ 下载最新版本][link-release]** · **[🪣 Scoop Bucket][link-bucket]** · **[📖 使用说明与常见问题][link-site]**

</div>

> 本仓库是 [Piracola/Helium_Portable](https://github.com/Piracola/Helium_Portable) 的个人自用 fork（构建核心来自 [ChromiumPortable](https://github.com/Piracola/ChromiumPortable)），仅面向 Windows x64 正式版构建，每个新版本独立发布 Release 并适配 [Scoop](https://scoop.sh) 自动更新。

## 快速开始

### 方式一：通过 Scoop 安装（推荐）

由 [TuringRiff-bucket](https://github.com/TuringRiff/TuringRiff-bucket) 自动追踪本仓库最新版本，自动注册开始菜单快捷方式并持久化 `Data`、`Cache` 目录：

```powershell
scoop bucket add TuringRiff-bucket https://github.com/TuringRiff/TuringRiff-bucket.git
scoop install TuringRiff-bucket/helium-portable
```

后续更新前请先关闭全部 Helium 窗口，然后执行 `scoop update helium-portable` 即可。

### 方式二：手动下载解压

**安装**

1. 从 [Releases](https://github.com/TuringRiff/Helium_Portable/releases/latest) 下载最新的 `Helium_版本号.7z`（可选：用同名的 `.sha256` 校验完整性：`sha256sum -c Helium_版本号.7z.sha256`）。
2. 解压到任意目录。
3. 运行 `开始.bat` 在解压根目录生成 `Helium.lnk` 快捷方式，之后从快捷方式启动（或直接运行 `Helium\chrome.exe`）。

**更新**

1. 关闭所有 Helium 窗口（重要数据建议先备份 `Data` 目录）。
2. 删除旧版 `Helium` 文件夹（或先改名为 `Helium.old` 以便随时回退）。
3. 将新版压缩包内的 `Helium` 文件夹解压到原位置；同级的 `Data`、`Cache` 目录保持原样不动（书签、密码和全部配置都在 `Data`，切勿移入 `Helium` 内部）。

**卸载**

删除解压根目录（或同时删除 `Helium`、`Data`、`Cache` 三个文件夹）即可。便携版不写系统注册表，删完即卸载干净；若只删 `Helium`，`Data` 里的浏览记录与已保存密码会留在原地。

## 功能特性

- **真便携数据隔离**：用户数据与缓存默认保存在与 `Helium` **同级**的 `Data`、`Cache` 目录，随目录整体移动无需重新配置
- **集成 Chrome++ 增强**（默认启用，可在 `Helium\chrome++.ini` 中按需调整或关闭）：
  - 双击关闭标签页、关闭最后一个标签页时不退出浏览器
  - 悬停标签栏时滚轮切换标签页
  - 地址栏与书签默认在新前台标签页打开
  - 免验证系统登录密码即可查看已保存密码
  - 支持右键关闭标签、老板键、翻译快捷键、按键映射、启动/退出钩子等扩展（默认未启用，详见 `chrome++.ini`）
- **防静默覆盖安装**：在 Chrome++ 与快捷方式双层阻断 Helium 自带的 WinSparkle 整体自动更新，防止官方安装器偷偷装进 C 盘并劫持默认浏览器关联；Chromium 安全组件与扩展更新不受影响
- **免打扰运行**：默认关闭默认浏览器检查，不会反复弹窗要求修改系统默认应用
- **独立历史版本 & Scoop 友好**：GitHub Actions 每 4 小时自动检查 [imputnet/helium-windows](https://github.com/imputnet/helium-windows) 正式版，每个新版本独立发布 `v版本号` Release（历史版本永久保留），固定产出无日期的 `Helium_版本号.7z` 与 LF 行尾 `.sha256` 校验文件

## 进阶与排障

<details>
<summary>更改数据与缓存目录位置</summary>

退出全部 Helium 窗口后，编辑 `Helium\chrome++.ini`（**UTF-16 / Unicode** 编码，保存时需保持原编码）：

```ini
[general]
data_dir=D:\HeliumData\Data
cache_dir=D:\HeliumData\Cache
```

默认值为 `%app%\..\Data` 与 `%app%\..\Cache`（`%app%` 为 `chrome.exe` 所在目录）。若使用 Scoop 安装，每次更新会重置 `chrome++.ini`，自定义修改请另行备份。

</details>

<details>
<summary>C 盘已出现安装版（默认浏览器被覆盖）的清理步骤</summary>

旧版或官方版自带的更新器会将 Helium 安装到 `%LOCALAPPDATA%\imput\Helium\Application` 并抢占默认浏览器关联。恢复步骤：

1. 关闭所有 Helium 窗口，在 Windows「设置 > 应用 > 已安装的应用」中卸载 Helium（若上述目录仍残留且无需要的数据，手动删除）。
2. 下载并双击运行 [清理Helium安装版注册表.bat](清理Helium安装版注册表.bat)（需管理员权限；支持 `--dry-run` 仅预览）。脚本会自动备份相关项至 `%LOCALAPPDATA%\HeliumPortable\RegistryBackups`，仅清理默认应用关联，不删用户数据。
3. 启动 Helium 便携版，在浏览器设置中重新设为默认浏览器。

</details>

<details>
<summary>本地构建与测试</summary>

本地构建使用 `Piracola/ChromiumPortable` 预编译引擎，版本检查与原子发布由纯 Python 3 标准库脚本 [scripts/release.py](scripts/release.py) 处理（完整架构与契约说明见 [AGENTS.md](AGENTS.md)）：

```powershell
gh release download v2.6 --repo Piracola/ChromiumPortable --pattern 'portable-builder-windows-x64.zip*' --dir _engine
Expand-Archive _engine\portable-builder-windows-x64.zip -DestinationPath _engine -Force

_engine\portable-builder-windows-x64\portable-builder.exe --config browser.json --target helium_stable --workdir . build
_engine\portable-builder-windows-x64\portable-builder.exe --config browser.json --target helium_stable --workdir . archive
_engine\portable-builder-windows-x64\portable-builder.exe --config browser.json --target helium_stable --workdir . verify

python -m unittest discover -s tests -v
```

</details>

<details>
<summary>致谢</summary>

- [imputnet/helium](https://github.com/imputnet/helium) & [imputnet/helium-windows](https://github.com/imputnet/helium-windows) — Helium 浏览器源码与官方 Windows 构建
- [Bush2021/chrome_plus](https://github.com/Bush2021/chrome_plus) — Chrome++ 便携化组件
- [Piracola/ChromiumPortable](https://github.com/Piracola/ChromiumPortable) & [Piracola/Helium_Portable](https://github.com/Piracola/Helium_Portable) — 便携版构建核心与上游仓库

</details>

## 许可证

本仓库构建与发布脚本遵循 [MIT 许可证][link-license]。Helium、Chromium 与 Chrome++ 的版权与许可证归各自上游项目所有。

---

<div align="center">

<sub>原项目由 <b>Piracola</b> 构建与维护 · <a href="https://github.com/Piracola/Helium_Portable">Piracola/Helium_Portable</a></sub>

<sub>本 fork 由 <b>TuringRiff</b> 自用维护</sub>

</div>

<!-- 徽标定义：中文标签需 percent-encode，否则 shields.io 无法解析。 -->
<!-- 修改标签文字时请一并更新编码，例如 最新版本 -> %E6%9C%80%E6%96%B0%E7%89%88%E6%9C%AC -->
[badge-release]: https://img.shields.io/github/v/release/TuringRiff/Helium_Portable?display_name=tag&style=flat-square&color=5b5bd6&label=%E6%9C%80%E6%96%B0%E7%89%88%E6%9C%AC
[badge-downloads]: https://img.shields.io/github/downloads/TuringRiff/Helium_Portable/total?style=flat-square&color=2ea043&label=%E6%80%BB%E4%B8%8B%E8%BD%BD%E9%87%8F
[badge-build]: https://img.shields.io/github/actions/workflow/status/TuringRiff/Helium_Portable/build.yml?branch=main&style=flat-square&label=%E6%9E%84%E5%BB%BA%E7%8A%B6%E6%80%81
[badge-license]: https://img.shields.io/github/license/TuringRiff/Helium_Portable?style=flat-square&color=6e7681&label=%E8%AE%B8%E5%8F%AF%E8%AF%81

[link-release]: https://github.com/TuringRiff/Helium_Portable/releases/latest
[link-bucket]: https://github.com/TuringRiff/TuringRiff-bucket
[link-site]: https://piracola.github.io/ChromiumPortable/helium/
[link-actions]: https://github.com/TuringRiff/Helium_Portable/actions/workflows/build.yml
[link-license]: https://github.com/TuringRiff/Helium_Portable/blob/main/LICENSE
