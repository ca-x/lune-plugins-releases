---
name: lune-plugin-development
description: Use when a developer builds, tests, publishes or troubleshoots 月白 LUNE plugins, M3U8/HLS 去广告, 小果 HPP v1 片源, lune-lists/v1 片单, a Rutis host integration, a signed ABI v2 native package, or GitHub Topic discovery.
---

# 月白插件开发

适用于月白服务端 0.5.16 起的接口。先按用户场景选择交付文件。开发社区订阅只需要本目录的示例和一个公开 HTTPS 地址。原生插件会在服务端进程内执行，发布前还需要仓库签名证书。

| 需求 | 交付物 | GitHub Topics | 使用入口 |
| --- | --- | --- | --- |
| 首页片单 | [lists.json](examples/lists.json) | `lune-plugins` 和 `lune-lists` | 小果视频源 → 导入片单与发现社区订阅 |
| 可搜索、选集、播放的片源 | [source.json](examples/source.json) 和 [source.mjs](examples/source.mjs) | `lune-plugins` 和 `lune-source` | 小果视频源 → 添加订阅或发现社区订阅 |
| HLS 清单过滤、原生片源、动态片单 | ABI v2 `.so`、签名目录与证书 | `lune-plugins` | 站长从插件市场安装，各账号自行启用 |

## 直接制作订阅

1. 将所需示例复制到自己的公开仓库默认分支根目录。文件名大小写要一致。给仓库加表中 Topics。同一仓库同时添加两种子 Topic 时会出现两条独立的发现结果。在技能目录运行 `node examples/check.mjs` 验证样例。单独复制一种到其他仓库后，用 `node examples/check.mjs /path/to/repo` 检查那个目录里存在的类型。脚本会执行指定目录的 JS，只可用于自己审查过的代码。
2. **片单**使用 `schema: lune-lists/v1`，`lists` 长度 1–8。每张片单需要唯一的 `id`、`name` 和 1–50 条 `items`。每项需要 `title`，可选数字 `year` 为 1888–9999。片单与单项都能标注 `mature: true`。名称和片名分别不超过 120 和 240 个 UTF-8 字节，禁止控制字符、未知字段、脚本、封面和播放链接。点击标题发起站内搜索，结果取决于该账号可用的片源。
3. **片源**同步清单与 `meta` 的 `id` 和 `version`，导出 `protocol: 1`、`kind: source`、非空 `name` 和默认工厂。保持影片、线路、剧集 ID 稳定。按示例实现 `catalog.getCategories`、`catalog.list`、`search.search`、`media.getDetail`、`media.resolvePlayback`。最后一页返回 `next: null`。示例使用 [Mux 的 Big Buck Bunny 测试流](https://test-streams.mux.dev/)，部署前换成有权分发的公网 HTTPS 流，核对剧集归属，实测播放和拖动。避免在脚本中写入令牌或依赖 Node、浏览器 DOM。仅导入信任的脚本，导入检查会执行模块顶层代码。
4. 片单和 JS 片源 ID 均限 1–96 个 ASCII 字母、数字、点、下划线或连字符。每账号最多 8 个订阅，一个片源清单最多 64 个脚本。单个文档或脚本上限 1 MiB，脚本合计上限 8 MiB。
5. 在 Professional 或 Ultimate 站点安装并启用小果视频源。用允许个人片源的非儿童账号，手动输入原始文件地址或在发现列表中确认仓库和类型。发现读取默认分支 `https://raw.githubusercontent.com/OWNER/REPO/HEAD/lists.json` 或 `source.json`，只读取 GitHub 返回的首批仓库，未被索引时可手动导入。打开自动更新后约每天检查一次。切换订阅类型需先删除再添加。
6. 验收一次首页展示、站内搜索、更新及删除，再用另一账号检查隔离。儿童账号不应看到订阅片单。对成人内容同时标注源和条目。

## 原生包与 Rutis

先读 [原生接口、设置页与签名流程](native.md)。如果开发 Rust 片源或动态片单，可直接使用 [双模式示例](examples/native-content/src/lib.rs) 和文档里的两套构建命令。自定义包的 `id` 和 `package` 用同一个反向域名，如 `org.example.demo`。`demo` 单段名称无法注册。`capability` 只能选 `hls`、`source` 或 `lists`。一个能力可由多个不同包实现。不要占用官方 `org.cax.lune.` 前缀、短 ID 或特权接口。

在本目录运行以下命令验证 [HLS 示例](examples/hls.rs)。示例只清除自定义测试标记包围的固定片段，保留正常内容和不完整标记。真实规则还要验证密钥、初始化片段、序列号、断点及音画同步。完全直连绕过服务端过滤，验收去广告请选择中继或智能直连。

```sh
out=$(mktemp -d)
rustc --edition 2024 --test examples/hls.rs -o "$out/test" && "$out/test"
rustc --edition 2024 --crate-type cdylib examples/hls.rs -o "$out/demo.so"
python3 examples/check_abi.py "$out/demo.so"
```

## 常见问题

- 市场找不到原生包时，检查公开仓库 Topic、最新稳定 Release、仓库证书绑定、签名、平台和清单。仅添加 Topic 无法授予执行权限。无需原生代码的需求可以直接交付订阅。
- 片单可导入但无展示时，检查开关、账号限制、成人标记和首页分区。更新失败应保留上一次成功快照。
- 不要把本地编译、示例契约检查和签名安装混为一次验收。交付时列出已验证的平台、账号、测试结果与尚缺的发布条件。不要索取用户的私钥或将签名材料提交到仓库。
