# LUNE 插件发布仓库

这里提供 LUNE（月白）插件的签名安装包。进入 LUNE 的 **插件 → 插件市场**，按名称或插件 ID 查找并安装。每个插件分别提供 Linux x86_64 和 ARM64 安装包，LUNE 根据运行服务的机器架构选择下载件。

## 插件列表

| 插件 | 插件 ID | 功能 | 授权要求 |
| --- | --- | --- | --- |
| HLS 去广告 | `hls-ad-filter` | 跳过受支持的 HLS 点播清单中标记或识别出的插播广告。 | Professional 或 Ultimate |
| 家长控制 | `parental-control` | 创建儿童账号，设置观看时段、每日限额、内容类型和关键词过滤。 | Professional 或 Ultimate |
| 小果视频源 | `content-source` | 导入可搜索和播放的片源，也支持纯数据片单。 | Professional 或 Ultimate |

## 自己开发插件

月白 0.5.16 起支持按包名安装签名原生插件，以及通过 GitHub Topic 发现社区订阅。查看[插件开发 Skill](skills/lune-plugin-development/SKILL.md) 和[原生 ABI、Rutis 及发布约定](skills/lune-plugin-development/native.md)。可复制整个 `skills/lune-plugin-development` 目录到本地技能目录，或使用支持 Skills 的工具安装。

```sh
npx skills add ca-x/lune-plugins-releases --skill lune-plugin-development
```

安装并启用小果视频源后，可在「导入片单与发现社区订阅」找到本仓库的两条示例。也可以复制下表中的原始地址手动导入。两条订阅可分别删除。

| 示例 | 订阅地址 | 验证方式 |
| --- | --- | --- |
| 开放电影片单 | `https://raw.githubusercontent.com/ca-x/lune-plugins-releases/main/lists.json` | 从片单入口导入，回到片库首页选择片名搜索。 |
| 演示短片片源 | `https://raw.githubusercontent.com/ca-x/lune-plugins-releases/main/source.json` | 先查看[示例脚本](skills/lune-plugin-development/examples/source.mjs)，确认信任后从片源入口导入，搜索 Big Buck Bunny。 |

示例使用 [Mux 公开测试流](https://test-streams.mux.dev/)，仅供接口联调，播放取决于外部服务。影片 Big Buck Bunny © 2008 Blender Foundation，[CC BY 3.0](https://creativecommons.org/licenses/by/3.0/)。

## 发布与校验

每个 [Release](https://github.com/ca-x/lune-plugins-releases/releases) 包含独立的插件 `.so`、列明版本与授权档位的 `plugins.json`、清单签名和发布证书。LUNE 使用内置作者公钥验证发布证书，再校验清单签名和每个安装包的 SHA-256。
