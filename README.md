# 王朝兴衰图鉴（明 · 清）

以动态地图为主线的王朝通史讲解。网站分三部分，各朝代同级：

| 地址 | 内容 |
| --- | --- |
| https://bluesky-rgb.github.io/ming-atlas/ | 朝代入口：时间长卷、各朝代简介与章节目录 |
| https://bluesky-rgb.github.io/ming-atlas/ming/ | 明朝兴衰图鉴：从元末群雄到甲申国变，14 章、87 段旁白，约 26 分钟 |
| https://bluesky-rgb.github.io/ming-atlas/qing/ | 清朝兴衰图鉴：从后金崛起到宣统退位，15 章、88 段旁白，约 33 分钟 |

旧链接 `…/ming-atlas/#c05` 会自动转到明朝对应章节。

以下内容先说明明朝部分，清朝部分见“清朝”一节；入口页由 `portal/build.py` 生成。

本地预览：在 `web` 目录运行 `python -m http.server`，再打开 http://localhost:8000 。直接双击 `index.html` 也能播放，但浏览器会拦截本地字体，标题会退回系统字体。

功能：

- 地图随旁白移动镜头，显示疆域变化、行军与航海路线、战役步骤、人物卡
- 顶部年号时间轴，右侧章节卡、事件列表与国力曲线（示意）
- 底部字幕；“文稿”按钮切换为歌词式滚动全文稿，点任意一句即从那里播放
- 右侧“世系”标签：十六帝、十七个年号，点击跳到对应时期；“参考”标签：有争议说法的处理说明与可对照的史料
- 旁白中带虚线下划线的词（内阁、一条鞭法、东林……），点一下弹出简短解释
- 一键连续播放全部，记住上次播放位置，支持 `#c05` 直达某章
- 配音：默认用浏览器朗读，也可导入 OpenAI 生成的 mp3

## 目录

| 路径 | 内容 |
| --- | --- |
| `web/story.json` | **全部内容**：章节、旁白文字、年份、镜头、地图动作；帝王世系 `emperors`、处理说明 `notes`、参考书目 `refs`、名词解释 `glossary` |
| `web/template.html` | 页面、地图渲染与播放引擎 |
| `web/build.py` | 把地理数据和 story.json 注入模板，生成 `index.html`，并检查地名引用 |
| `web/index.html` | 生成好的页面 |
| `web/fonts/` | 裁剪后的思源宋体（只含页面用到的约 1400 个字），国内也能加载 |
| `web/make_fonts.py` | 重新裁剪字体；`build.py` 提示缺字时运行 |
| `web/cover.jpg`、`web/icon.png` | 分享卡片封面与网站图标 |
| `web/gen_audio.py` | 用 OpenAI 文字转语音批量生成旁白 mp3，并用语音识别生成逐字时间表 `timing.json` |
| `geo.py` | 手绘的海岸线、疆域、长城、黄河长江运河与地名坐标 |
| `video/` | 早期的 MP4 版本（`make.py` 卷轴版，`film.py` 地图版）与配乐合成脚本 |
| `tests/` | 自动测试（完整播放、逐字时间、时间对齐、配音自动加载）与截图脚本 |
| `data/` | 真实海岸线（Natural Earth）与画像来源，由“下载外部素材”流程生成 |
| `web/img/emperors/` | 明代帝王坐像（台北故宫藏，公有领域）及裁出的头像 |
| `tools/` | 下载外部素材、裁头像的脚本 |
| `qing/src/` | 清朝源文件：`story.json`（旁白与地图动作）、`geo.json`（地名与长城运河山脉）、`map.json`（真实海岸、河湖与各时期疆域）、`template.html`、`voice.json` |
| `qing/build.py` | 生成 `qing/index.html`，检查地名引用和字体缺字；`--fonts` 重新裁剪字体 |
| `qing/index.html`、`qing/fonts/` | 生成好的清朝页面与裁剪字体，发布到 `/qing/` |
| `portal/` | 朝代入口页；`python portal/build.py` 从各朝代页面读取章节目录重新生成，并裁剪入口页字体 |

## 修改内容

```bash
# 改 web/story.json 或 web/template.html 之后
python web/build.py        # 输出段数与预计时长；检查地名引用和字体缺字
python tests/test_full.py  # 完整播放一遍，检查卡顿与报错
```

推送到 GitHub 后，`.github/workflows/test.yml` 会自动跑构建检查和这些测试。

依赖：Python 3、numpy；测试需要 `playwright`（`pip install playwright && playwright install chromium`）。

## 清朝

```bash
# 改 qing/src/story.json 或 qing/src/template.html 之后
python qing/build.py             # 检查地名引用和字体缺字，生成 qing/index.html
python qing/build.py --fonts     # 提示缺字时：重新裁剪字体再生成
python tests/test_qing.py        # 配音自动加载、逐章跳转
```

清朝的配音与明朝共用同一套流程和音色（`qing/src/voice.json`，读音替换里处理了曾国藩、瑷珲、奕訢等），生成结果放在 Release “audio-qing”，发布时放到 `/qing/audio/`。改 `qing/src/story.json` 推送后会自动只重做改过的段落；Actions 里手动运行“生成配音”时可以选只做明朝或清朝。

疆域边界是以 Natural Earth 现代省界为底、按条约记载拼合的示意，见页面“资料”。

## 发布

推送到 `main` 后，GitHub Actions（`.github/workflows/pages.yml`）会重新构建明朝页面，把入口页放在站点根目录、明朝放在 `/ming/`、清朝放在 `/qing/`，发布到 `gh-pages` 分支，由 GitHub Pages 提供上面的在线地址。明朝的配音和试音页随明朝页面一起放在 `/ming/` 下，清朝配音放在 `/qing/audio/`。

## 生成配音

**推荐：在 GitHub 上生成（不用在自己电脑上装任何东西）**

1. 仓库 Settings → Secrets and variables → Actions → New repository secret，名字填 `OPENAI_API_KEY`，值填你的密钥。密钥只保存在 GitHub，不会出现在代码和网页里。
2. 先试音：“配音试音”流程会用多个候选音色读同一段旁白，生成试听页 `/voices.html`（含读错字检查、语速、停顿等指标）。选定后把音色写进 `web/voice.json` 并把 `ready` 改为 `true`，推送即开始正式生成。
   也可以在 Actions 标签页 → “生成配音” → Run workflow 手动开始。约十几分钟后完成，配音和逐字时间表放在 Release “audio” 里，网页自动重新发布，打开就是配音版。
3. 以后修改 `web/story.json` 推送时，会自动只重做改过的段落。

费用参考（按 OpenAI 公布的价格）：gpt-4o-mini-tts 约每分钟 1.5 美分，whisper-1 每分钟 0.6 美分；全片约 26 分钟，一次全部生成不到 1 美元。

**也可以在自己电脑上生成：**

```bash
pip install openai
export OPENAI_API_KEY="sk-..."      # 只放在环境变量里，不要写进网页或代码
cd web
python gen_audio.py --force         # 改稿后全部重新生成
python gen_audio.py --timing-only   # 已有 mp3，只补做逐字时间表
```

把 `audio/` 里的 mp3 和 `timing.json` 在网页“配音 → 导入配音文件”里一次多选导入。有时间表时，字幕和文稿的高亮与声音逐字对齐；改过稿的段落会自动识别出时间表已过期，退回按字数估算。

配音约 0.6 万字；时间表用 whisper-1 识别，全部 87 段约 26 分钟音频。

## 说明

- 海岸线来自 Natural Earth（公有领域）；疆域范围为示意；国力曲线为示意，非量化数据。
- 皇帝画像为台北故宫博物院藏明代帝王坐像，经维基共享资源取得，属公有领域，来源见 `data/portraits.json`。
- 有争议或史料不一的数字，旁白中以“号称”“约”“史家多认为”等标出。
