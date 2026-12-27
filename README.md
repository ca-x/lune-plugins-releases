# LUNE 插件发布仓库

这里提供 LUNE（月白）插件的签名安装包。进入 LUNE 的 **插件 → 插件市场**，按名称或插件 ID 查找并安装。每个插件分别提供 Linux x86_64 和 ARM64 安装包，LUNE 根据运行服务的机器架构选择下载件。

## 插件列表

| 插件 | 插件 ID | 功能 | 授权要求 |
| --- | --- | --- | --- |
| HLS 去广告 | `hls-ad-filter` | 跳过受支持的 HLS 点播清单中标记或识别出的插播广告。 | Professional 或 Ultimate |
| 家长控制 | `parental-control` | 创建儿童账号，设置观看时段、每日限额、内容类型和关键词过滤。 | Professional 或 Ultimate |
| 小果视频源 | `content-source` | 导入可搜索和播放的片源，也支持纯数据片单。 | Professional 或 Ultimate |
| 小雅影库 | `xiaoya` | 浏览已配置的小雅目录、播放影片。 | 基础功能免费，索引和搜索需要小雅增强授权 |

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

**目录版本不等于插件版本。** 每份目录都列出全部插件，市场只提示有更高版本的已安装项。比如从 v0.3.13 检查 v0.3.15 目录，只有 HLS 去广告升级到 v0.3.14，家长控制、小果视频源和小雅影库继续用 v0.3.13。已经安装 v0.3.14 的用户无需卸载或回退。

原生客户端 0.3.7 起在「设置 → 插件」查看已安装项和内置镜像。安装和升级仍由站长在 Web 插件市场完成。月白 0.5.26 起，启用并授权的 HLS 去广告插件支持原生选项。

### 维护者：在本仓库构建

先在私有源码仓更新工作区目录版本，仅将实际有变更的插件升到新目录版本，推送对应稳定标签。发布流程对比上一公开目录所对应的源码标签，检查各插件的源码、页面、元数据和依赖。只构建变化项，其他条目连同已验签的两架构二进制原样复用。漏升、空升、同版本内容漂移或无变化的新目录都会阻止发布。

在本仓库 **Actions → LUNE plugins → Run workflow** 选 `main`，或运行：

```sh
# 以最新已发布目录演练复用和验签；发布前改为候选标签，先演练构建。
NEW_TAG=$(gh release view -R ca-x/lune-plugins-releases --json tagName -q .tagName)
gh workflow run release.yml -R ca-x/lune-plugins-releases --ref main -f tag="$NEW_TAG" -f verify=true
# 新版本确认无误后，以新标签发布：
gh workflow run release.yml -R ca-x/lune-plugins-releases --ref main -f tag="$NEW_TAG" -f verify=false
```

两个 Environment 都只允许 `main`：`plugin-source` 的 `PLUGIN_SOURCE_DEPLOY_KEY` 仅能读取插件源码；`plugin-release` 的 `LUNE_PLUGIN_SIGNING_KEY` 只供独立签名任务使用。构建固定同一源码提交，不上传源码、编译日志或缓存。签名任务不运行插件代码；核对作者证书、四个官方插件的身份、架构和摘要，演练只在内存中签名并验签。仅正式发布任务获得本仓库的 `contents: write`，不需要跨仓写令牌或作者私钥。已有公开标签不能覆盖。

下载某版本的全部 12 个附件到空目录后，可以离线验证：

```sh
node .github/catalog.mjs verify v0.3.15 ./dist
```
