# LUNE 插件发布仓库

这里提供 LUNE（月白）插件的签名安装包。进入 LUNE 的 **插件 → 插件市场**，按名称或插件 ID 查找并安装。每个插件分别提供 Linux x86_64 和 ARM64 安装包，LUNE 根据运行服务的机器架构选择下载件。

## 插件列表

| 插件 | 插件 ID | 功能 | 授权要求 |
| --- | --- | --- | --- |
| HLS 去广告 | `hls-ad-filter` | 跳过受支持的 HLS 点播清单中标记或识别出的插播广告。 | Professional 或 Ultimate |
| 家长控制 | `parental-control` | 创建儿童账号，设置观看时段、每日限额、内容类型和关键词过滤。 | Professional 或 Ultimate |

## 发布与校验

每个 [Release](https://github.com/ca-x/lune-plugins-releases/releases) 包含独立的插件 `.so`、列明版本与授权档位的 `plugins.json`、清单签名和发布证书。LUNE 使用内置作者公钥验证发布证书，再校验清单签名和每个安装包的 SHA-256。
