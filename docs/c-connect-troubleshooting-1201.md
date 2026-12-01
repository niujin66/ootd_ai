# 试衣页「连不上服务器」问题排查与修复说明（C，2026-12-01）

## 1. 现象
队友（含 B 已更新后的版本）把 APK 装到手机后，进入「试衣」点「拉取目录」连不上后端；
但服务器本身正常：浏览器 / curl 访问共享后端 `https://<ngrok地址>/v1/health` 返回 `{"status":"ok"}`，带 token 访问 `/v1/catalog` 返回 200、4 个资产齐全。

**结论：不是服务器问题，是 APK 把后端地址写死成了 `http://127.0.0.1:8000`。** 手机装上后 `127.0.0.1` 指的是手机自己，当然连不到跑在 C 电脑上的后端。

## 2. 根因（带代码位置）
后端地址是**编译期**写进 `BuildConfig` 的，且默认值是 `127.0.0.1`：

- `android/app/build.gradle.kts:14-15`
  ```kotlin
  val ootdApiBaseUrl = localProps.getProperty("ootd.apiBaseUrl") ?: "http://127.0.0.1:8000"
  val ootdApiToken   = localProps.getProperty("ootd.apiToken") ?: ""
  ```
- `android/app/build.gradle.kts`（buildConfigField）
  ```kotlin
  buildConfigField("String", "OOTD_API_BASE_URL", "\"$ootdApiBaseUrl\"")
  buildConfigField("String", "OOTD_API_TOKEN", "\"$ootdApiToken\"")
  ```
- `android/app/src/main/java/com/ootd/ai/ui/TryOnScreen.kt:130`
  ```kotlin
  CatalogApi(BuildConfig.OOTD_API_BASE_URL, BuildConfig.OOTD_API_TOKEN)
  ```
- 仓库里 `android/local.properties` 当前就是 `ootd.apiBaseUrl=http://127.0.0.1:8000`
  （该文件被 `android/.gitignore` 忽略，每台机器本地各自一份，不会进仓库）。

B 最近那次修复（`8f1b4ca`）只是给请求补了「跳过 ngrok 免费版警告页」的头：
- `android/app/src/main/java/com/ootd/ai/data/CaptureGuideApi.kt:74`
- `android/app/src/main/java/com/ootd/ai/data/CatalogApi.kt:29`
各加了 `ngrok-skip-browser-warning`。**没有改 base URL，也没有给试衣页做运行时地址覆盖。**
（采集页「开发者调试」里能填 `customServerBaseUrl`，但试衣页不读这个值。）

所以：任何用仓库默认 `local.properties` 打出来的包，装到手机上都会去连 `127.0.0.1:8000` → 必然连不上。

## 3. 已做的验证（证明是配置问题，不是代码问题）
用**同一份最新代码**（`origin/main @ 8f1b4ca`），只把本地 `android/local.properties` 的
`ootd.apiBaseUrl` 从 `http://127.0.0.1:8000` 改成 ngrok 的 https 地址，`gradlew assembleDebug` 重打包 → 装 x86_64 模拟器 → 进试衣页 → 右上角 `⋯` →「拉取目录」：

- 界面底部由「已从本机恢复上次生效的素材（fixture-face-04）」变为 **「已加载远端目录 fixture-face-04」**；
- 后端 `uvicorn.log` 同步新增 `GET /v1/catalog?person_id=person-001 200`（经 ngrok 从公网打进来）。

修好的验证包：`app-debug.apk`（arm64-v8a + x86_64），
SHA-256 `4AF539FF7507733CE3EA10524DFF2953DCDF4F979BFCBB5FFD4C4EDB3FFEFDB6`，大小 58,700,063 B。
（已确认其 `classes.dex` 里是 ngrok 域名 + token + `ngrok-skip-browser-warning`，不含 `127.0.0.1:8000`。）

## 4. 修复方案（三选一，推荐 A）
### A. 给试衣页加「运行时服务器地址设置」（推荐，B 侧改动）
目标：一个 APK 走天下，队友在 App 内填共享后端地址即可，无需重新打包。做法参照采集页的 `customServerBaseUrl`：
1. 用一个持久化存储（DataStore / SharedPreferences）保存 `serverBaseUrl`，默认取 `BuildConfig.OOTD_API_BASE_URL`；
2. `TryOnScreen` 构造 `CatalogApi(serverBaseUrl, token)` 时用这个运行时的值，而不是直接读 `BuildConfig`；
3. 在右上角 `⋯` 菜单里，在「拉取目录 / 返回首页」旁加一项「设置服务器地址」，弹一个输入框（预填当前值）。
   伪代码：
   ```kotlin
   // 读取
   val baseUrl by serverPrefs.baseUrlFlow.collectAsState(initial = BuildConfig.OOTD_API_BASE_URL)
   // 使用
   val api = remember(baseUrl) { CatalogApi(baseUrl, BuildConfig.OOTD_API_TOKEN) }
   // ⋯ 菜单新增
   DropdownMenuItem(text = { Text("设置服务器地址") }, onClick = { showServerDialog = true })
   ```

### B. 打包时在 `local.properties` 填地址（临时，出包方负责）
出包机器在 `android/local.properties` 写：
```properties
ootd.apiBaseUrl=https://evasion-cardiac-eligible.ngrok-free.dev
ootd.apiToken=ootd-team-2026-C
```
再 `gradlew assembleDebug`。缺点：每次换地址都要重打包，且每台出包机都得配对。

### C. 本机联调应急
- USB 真机：`adb reverse tcp:8000 tcp:8000`，此时 `127.0.0.1:8000` 才指到电脑；
- 同局域网：后端用 `--host 0.0.0.0` 起，App 填内网 IP（如 `http://192.168.x.x:8000`）。

## 5. 队友怎么连（连接卡）
- Base URL：`https://evasion-cardiac-eligible.ngrok-free.dev`（ngrok 免费版绑定账号后的固定域名；重启隧道进程才可能变）
- 鉴权：`Authorization: Bearer ootd-team-2026-C`
- 目录版本：`fixture-face-04`（person-001 + top-001/top-002/top-003 共 4 个资产）
- 公开探活：`GET /v1/health`；带 token：`GET /v1/catalog?person_id=person-001`
- 自测：
  ```bash
  curl https://evasion-cardiac-eligible.ngrok-free.dev/v1/health
  curl -H "Authorization: Bearer ootd-team-2026-C" \
       "https://evasion-cardiac-eligible.ngrok-free.dev/v1/catalog?person_id=person-001"
  ```
- App 用 okhttp 请求，不受 ngrok 浏览器警告页影响；用浏览器直接打开才需要 `ngrok-skip-browser-warning` 头或换 UA。

## 6. 注意事项
- `android/local.properties` 含内网/令牌信息，**已被 gitignore，不要提交、不要塞进仓库或截图外发**。
- `ootd-team-2026-C` 是对外访问令牌（能消耗后端 AI 额度），曾在公开 issue #19 贴过；仓库是 public，注意仅作共享测试用途。
- 后端 AI 走腾讯混元 Hy4-flash（`OOTD_AI_MODE=ai`），断网/额度用尽时推荐与补拍会降级（503）。

---
（C / uniquebugle-stack 记录，供 B 修 Android 端参考）
