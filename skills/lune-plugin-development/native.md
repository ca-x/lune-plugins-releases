# 原生接口与发布

## 包名与清单

以 `org.example.demo` 为例，改成发布者自己的唯一包名。总长最多 96 字节，至少两段。每段 1–63 字节，以小写英文字母开头，允许小写字母、数字、连字符，末尾不能是连字符。包名、仓库和能力在升级中保持不变。卸载后原有设置和发布者绑定会保留。以下是待填充的清单模板。

```json
{
  "api": 2,
  "repository": "OWNER/REPO",
  "tag": "v1.0.0",
  "plugins": [{
    "id": "org.example.demo",
    "package": "org.example.demo",
    "capability": "hls",
    "name": "Demo",
    "description": "Remove a complete publisher-defined test insert",
    "version": "v1.0.0",
    "license": "free",
    "binaries": {
      "linux-x86_64": {"name":"demo-linux-x86_64.so", "sha256":"REPLACE_WITH_64_HEX_DIGITS"}
    }
  }]
}
```

`license` 表示授权档位，可选 `free` 或 `professional`。`mature` 可标注成人片源和片单。支持的架构键还有 `linux-aarch64`。为每个平台指定独立文件名和真实 SHA-256，每个包最多 16 MiB。签名清单上限 256 KiB，最多 64 个插件。保持 `v主.次.补丁` 稳定版本，禁止降级。官方兼容别名 `hls-ad-filter`、`parental-control`、`content-source` 分别保留原有设置和接口。

## C ABI v2

用 Rust 2024 `cdylib` 提供 C 符号。所有字符串为以 NUL 结尾的 UTF-8，输入借用至调用返回。库负责分配输出，宿主读完后调用同库 `plugin_free` 一次。拒绝空指针，捕获 panic，避免跨 FFI 展开，支持并发调用，不跨请求保存用户数据。宿主会加载已验证的库，原生代码拥有服务端进程权限。仅在隔离的开发环境本地运行自己审查过的二进制。

```c
#include <stdint.h>
uint32_t plugin_api_version(void); /* returns 2 */
void plugin_free(char *value);
char *plugin_clean_playlist(const char *m3u8, const char *base_url); /* hls */
char *plugin_content_call(const char *request_json); /* source or lists */
```

- `hls` 在官方过滤后按包名字典序串联，输入是上一步的结果。无把握时返回 NULL，修改时返回以 `#EXTM3U` 开头的完整清单。这个函数只接收清单和地址。不得向日志写入带签名的 URL。先用负样本确认正片未被误删。
- `lists` 接收 `{"op":"lists","params":{},"storage":{}}`，返回 `{"ok":true,"data":...}`，把 `data` 替换为 [片单文档](examples/lists.json) 的整个 JSON 对象。宿主等待单个片单最多 4 秒，插件仍需自行设置网络和资源限制。
- `source` 接收 `{"op":"search","params":{"query":"Bunny"},"script":null,"storage":{}}`，返回 `{"ok":true,"data":{"items":[{"id":"bunny","title":"Big Buck Bunny","type":"movie"}],"next":null}}`。失败返回 `{"ok":false}`。`storage` 为当前账号该包设置值的只读快照。原生接口无需加载 JS。各操作的 `data` 可对照 [JS 示例](examples/source.mjs) 同名方法的返回值。

| `op` | `params` | `data` |
| --- | --- | --- |
| `categories` | `{}` | `[{"id":"short","label":"短片"}]` |
| `browse` | `categoryId` 和可选 `cursor` | `items`、`next` |
| `search` | `query` 和可选 `cursor` | `items`、`next` |
| `detail` | `id` | 影片信息和 `playlists[].episodes[]` |
| `play` | `id`、`mediaId`、`playlistId`、`episodeId` | `streams` 数组，每项至少有公网 HTTPS `url` 和 `format` |

## 运行原生片源和片单示例

[示例工程](examples/native-content) 使用同一套 ABI 构建两个不同的包。请保留 `examples/lists.json`，片单构建时会读入它。默认构建片源 `org.example.shorts`，提供目录、检索、详情和播放。另一次构建添加 `lists` 特性，生成片单 `org.example.weekend`，从当前账号的 `storage.label` 读取显示名称。在技能目录执行以下命令。

```sh
cd examples/native-content
cargo test --locked
cargo test --locked --features lists
out=$(mktemp -d)
cargo build --release --locked --target-dir "$out/source"
cargo build --release --locked --features lists --target-dir "$out/lists"
cp "$out/source/release/liblune_demo_content.so" "$out/shorts-linux-$(uname -m).so"
cp "$out/lists/release/liblune_demo_content.so" "$out/weekend-linux-$(uname -m).so"
sha256sum "$out"/*.so
```

两个产物分别填写 `capability` 为 `source` 和 `lists`，分别计算摘要。片源使用 [Mux 测试流](https://test-streams.mux.dev/)，仅供联调。Big Buck Bunny © 2008 Blender Foundation，[CC BY 3.0](https://creativecommons.org/licenses/by/3.0/)。片单的 `label` 可使用下面的页面编辑，刷新片库验证改动。

## 设置页和生命周期

可选清单字段 `page` 是最多 64 KiB 的非空 HTML 字符串。宿主通过沙箱 iframe 和 `window.lune.call` 提供 `host.info`、`settings.read`、`settings.write`。页面仅用内联脚本和样式，`window.lune.lang` 可用于中英文。示例在用户提交时读取之前展示的版本进行条件写入。

```html
<button id="save" disabled>保存</button><input id="label"><output id="status"></output>
<script type="module">
const field = document.querySelector('#label');
const button = document.querySelector('#save');
const notice = document.querySelector('#status');
let snapshot = await window.lune.call('settings.read');
field.value = snapshot.values.label ?? '';
button.disabled = false;
button.onclick = async () => {
  button.disabled = true;
  try {
    snapshot = await window.lune.call('settings.write', {
      revision: snapshot.revision, values: { ...snapshot.values, label: field.value }
    });
    notice.textContent = '已保存';
    button.disabled = false;
  } catch { notice.textContent = '保存失败，请重新加载并核对更改'; }
};
</script>
```

Rutis 负责宿主内部 Rust 服务的注册和生命周期，例如社区订阅索引。需要修改宿主时，用 `rutis::Plugin` 声明 `Deps`，通过 `apply` 和 `ctx.provide` 注册，宿主通过 `Ctx` 获取服务，关闭时清理资源。测试重复挂载、关闭后释放和账号隔离。外部动态库只走上面的 C ABI，不传递 `Ctx`、Rust trait 对象或异步运行时。需要新能力时先与宿主维护者约定接口。

## GitHub Topic 发布

1. 在自己的公开发布仓库添加 `lune-plugins`。可在[发布仓库 Issues](https://github.com/ca-x/lune-plugins-releases/issues/new) 联系维护者，说明仓库、包名、用途、能力及发布公钥（Ed25519 原始 32 字节，标准 Base64 去掉末尾的 `=`）。请勿附上私钥、密钥种子或访问令牌。申请与 `OWNER/REPO` 和发布公钥绑定的 `plugin-key.json` 及其 `plugin-key.json.sig`。签名私钥由发布者在受保护的 CI 中维护。没有作者认证时仍可本地测试，不能通过市场安装。
2. 计算 `sha256sum *.so` 并写入 `plugins.json`。用获得认证的 Ed25519 发布密钥对 UTF-8 字节 `LUNE plugin release catalog v1`、一个 NUL 字节及清单原始字节顺序拼接后的消息签名。`plugins.json.sig` 使用 64 字节原始签名。签名后禁止重新格式化清单。
3. 在与 `tag` 同名的最新稳定 Release 附上 `plugins.json`、`plugins.json.sig`、`plugin-key.json`、`plugin-key.json.sig` 和所有 `.so`。不要在 Release 携带私钥。市场使用 GitHub Topic 搜索的首批结果，存在缓存和索引延迟。
4. 在测试站由站长安装，使用两个账号验证默认关闭、单独启用和禁用。重启复核，测试更新保留配置、拒绝降级、卸载后片单或片源消失。检查智能直连与中继的去广告结果一致，完全直连保持原片。
