# zhiwei

知微——面向社交媒体与新闻的 AI 生成文本与虚假信息多维检测系统

使用 Vue 3、FastAPI 和 PyTorch 实现中文文本检测、图片 OCR、视频字幕与语音分析、邮件风险筛查。支持 Chrome 和 Edge 侧栏扩展。图片和视频仅提取内容，邮件筛查基于规则。

完成文本检测后，打开「新闻核查」可查看新闻模型分数、编辑待查说法、检索辟谣资料及新闻原文。参阅[新闻跨领域检测与联网核查报告](reports/新闻跨领域检测与联网核查.md)了解训练、评估和证据更新方式。

## 快速使用

**Windows 10/11 x64 首选 [下载免安装版](https://github.com/windymastter/zhiwei/releases/latest/download/Zhiwei-Windows-x64.zip)**。请选发行版附件，完整解压到可写目录后双击 `start.cmd`。浏览器会打开 [本机工作台](http://127.0.0.1:8765/)。使用期间不要关闭命令行窗口。双击“停止智能检测平台.cmd”退出。

| 下载方式 | 运行条件 | 提供的能力 |
| --- | --- | --- |
| Windows x64 免安装包 | 自带 Python 和依赖，文本检测可离线运行 | 双维度 SVM、片段高亮、模型对比、报告、邮件与扩展、联网检索 |
| Code → Download ZIP 或 git clone | Python 3.10–3.12，首次安装依赖需要联网 | 同一套轻量模型，可另装媒体组件 |
| 研究环境及服务器 | 自行准备完整依赖、权重和阈值 | RoBERTa、门控与集成等，按实装资源启用 |

**无需训练或下载权重即可使用轻量版。** AI 默认采用混合训练 SVM，微博采用 CED SVM。另带 HC3 基线。详见[模型指标及适用范围](portable/README.md)。轻量版可同步公开新闻和辟谣入口，不带历史索引或新闻专题权重。网页“模型表现”保留研究实验成绩，“模型对比”仅显示已安装的模型。新闻风险和生成倾向均不能证明真伪。

### 源码安装

在 Windows 安装 Python 3.12 后双击 `start.cmd`，首次会创建项目内的 .venv 并安装 Web 依赖。也可以在解压后的项目根目录手动执行以下命令。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lite.txt
.\.venv\Scripts\python.exe -X utf8 scripts/start_web.py
```

macOS / Linux 使用以下命令。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-lite.txt
.venv/bin/python scripts/start_web.py
```

图片 OCR、视频字幕和画面文字需要在**源码版**的同一虚拟环境安装 `python -m pip install -r requirements-media.txt`，重启后显示相关入口。中文语音转写还需 faster-whisper 和本地语音模型。无需从源码构建网页，除非修改前端。

### 启动排查

- 只有源代码、没有 Python，或首次安装时网络错误，可改用上面的免安装 ZIP。请勿直接打开 web/dist/index.html。
- 请保留 scripts、portable、web/dist、experiments 和 extension 目录。免安装包还要保留 runtime。避免在压缩软件或只读目录中启动。
- 若浏览器还是旧版，先退出旧服务再运行新目录中的启动脚本。默认端口为 8765。端口被其他应用占用时请先核对占用程序。
- 联网检索没有资料时仍可离线检测。检测分数仅用于初筛，不代表作者身份、AI 写作比例或事实结论。

## 研究环境与完整权重

仓库包含源码、构建好的网页、浏览器扩展、轻量模型、演示样例和汇总评测结果。原始语料、神经网络权重、基础模型和训练平台压缩包单独保管。

Windows 下使用 Python 3.12，在仓库根目录执行以下命令。需要 GPU 时，请先在虚拟环境中安装匹配的 PyTorch。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-web.txt
.\.venv\Scripts\python.exe -X utf8 scripts/start_web.py
```

当本机缺少默认神经网络权重时，网页自动采用轻量模型。设置环境变量 ZHIWEI_PORTABLE=1 可强制使用轻量模式。生产容器保持原模型要求。启用研究功能前，请按下表恢复相应资源。

| 功能 | 需要的本地资源 |
| --- | --- |
| AI 与谣言双检测、视频片段评分 | `models/chinese-roberta-wwm-ext/`，以及 `experiments/first-gpu/runs/` 下的 `ai-mixed-42` 和 `rumor-roberta-42` 完整训练目录 |
| 首轮 11 个模型对比 | 其余训练目录和适配器，以及 `models/Qwen2.5-0.5B/`、`models/Qwen2.5-1.5B/` |
| 新增门控融合、加权概率集成 | 本地使用 `experiments/local-gated/{ai,rumor}/` 的 gate.safetensors、config.json 和 results.json。微博集成另需原 TextCNN 权重，仅用于本地学术研究 |
| 中文视频转写 | 执行 `.venv\Scripts\python.exe scripts/fetch_speech.py` 下载语音模型 |

原实验的文件清单见 [runs.sha256](experiments/first-gpu/reports/runs.sha256)。如需自行训练，请阅读 [数据来源](SOURCES.md) 和 [训练平台说明](训练平台使用说明.md)。公开基础模型的下载脚本无法还原本项目的微调权重。

新版默认使用 AI 加权集成和微博 RoBERTa。缺少完整新版权重包时沿用首轮模型。设置 `ZHIWEI_FUSION=0` 并重启可禁用新增模型。生产环境只从只读挂载的 `models/zhiwei-gated-v2/ai/` 加载新版 AI 模型。详见[训练、复测与部署记录](reports/模型优化与推理加速.md)。

## 本地多入口版本

查看 [阶段报告和使用方法](reports/智能检测平台升级报告.md)、[浏览器扩展](extension/) 和 [私有服务器部署模板](deploy/README.md)。图片和视频页有可直接运行的示例，邮件页提供虚构测试邮件。

现有本机环境已准备好。重新搭建时按下文安装项目依赖，使用 `.venv\Scripts\python.exe scripts/fetch_speech.py` 获取本地语音权重。图片文字识别依赖 RapidOCR 的内置 PP-OCRv4 模型。需要保留 `web/dist`、`extension` 和训练模型目录。浏览器插件只连接本机。

## 知微 · 本地检测平台

双击 `启动智能检测平台.cmd`，浏览器会打开 [检测工作台](http://127.0.0.1:8765/)。已有服务时会直接打开页面。首次加载权重需要一点时间。保留启动窗口，按 Ctrl+C 或双击 `停止智能检测平台.cmd` 可停止服务并释放显存。

- 首屏会自动分析一则虚构示例。粘贴中文或导入 UTF-8 的 TXT、MD 文件，选择双维度、AI 生成文本识别或谣言风险识别，点击“开始检测”或按 Ctrl + Enter。每次最多 3,000 字符，至少包含 4 个汉字、字母或数字。
- 点击高亮查看移除片段后该段分数的变化。用图例筛选维度。“多维分析”展示训练集各类样本的特征中位数和分段结果。“模型对比”按需加载本机权重，分别与各自的阈值比较。推理耗时不含加载模型的时间。
- 每段最多 252 个原始字符，优先在句末切分，按清洗后的字符数对各段的 sigmoid 得分加权。阈值来自原验证集，长文聚合方式未单独校准。分数不代表作者身份、AI 写作占比或事实真伪。微博模型跨新闻领域的表现较弱。
- 服务仅在本机监听。页面只在内存中保留最近 20 条手动检测记录，刷新即清空。需要留档请导出 TXT 报告。

本机已构建 `web/dist`，平时使用无需启动 Node。重装时先准备 PyTorch 和本地模型，再用项目 Python 安装 `requirements-web.txt`。修改网页后运行 `npm.cmd --prefix web ci` 和 `npm.cmd --prefix web run build`。如需更新特征中位数，在构建前运行 `.venv\Scripts\python.exe scripts/web_references.py`。服务启动后运行 `.venv\Scripts\python.exe scripts/check_workbench.py --all` 可检查全部模型。

## 已完成的首轮训练

双击 **双任务检测.cmd** 可加载本机备份的两套训练成果。AI 来源识别使用混合语料 RoBERTa，微博风险识别使用 CED RoBERTa。每次只分析前 256 字，分词上限 256。两个输出分别按验证集阈值判断。类别分数不等于实际作者身份概率或内容真实性，尤其不宜将微博模型用于一般新闻判断。

- [训练结果与输入去重复核](experiments/first-gpu/训练结果.md)
- [各模型对照表](experiments/first-gpu/results.csv) 和 [分来源结果](experiments/first-gpu/source-breakdown.csv)
- 本机模型和适配器在 `experiments/first-gpu/runs/`。原始训练平台目录为 `/root/autodl-tmp/text-detection/runs/`。重跑时请使用新输出目录，保留原始指标。
- 本地执行 `.venv\Scripts\python.exe scripts/check_backup.py` 可比对 125 个训练产物的 SHA-256。执行 `.venv\Scripts\python.exe scripts/audit_inputs.py` 可复核默认模型在去除截断重复后的指标。

## 初始演示与环境搭建

**本机体验**　双击「本地检测.cmd」，粘贴文本并点击检测。首次加载需要几秒。只使用已训练的中文问答检测器，不联网，不写入用户输入。界面显示 ChatGPT 类别分数，不能推断 AI 撰写比例或事实真伪。微博谣言分类需在平台训练后评估。

**训练平台**　先传 packages/01-core.zip，解压并进入 text-detection 目录。可在 Jupyter 打开 start.ipynb，按顺序检查并运行。也可按下面的命令操作。训练与最终评估开关默认关闭。

## 1. 选择上传材料

所有压缩包解压到同一父目录，让内容合并进同一个 text-detection 文件夹。基础包独立可用。不要上传本机 .venv、整份资料或包含账号信息的原始压缩包。

| 压缩包 | 用途 |
| --- | --- |
| 01-core.zip | 中文 AI 来源与微博谣言两套主数据、新闻外测、RoBERTa、SVM / TextCNN / 微调 / 融合入口、Notebook |
| 02-ai-extra.zip | 用户补充的中文多生成器和混写样本，供额外训练或迁移评测 |
| 03-qwen-05b.zip | Qwen2.5-0.5B 基础模型，供 qwen05 LoRA |
| 04-qwen-15b.zip | Qwen2.5-1.5B 基础模型，供 qwen15 LoRA |
| 05-english.zip | 英文四类双标签新闻资料池，独立研究用 |
| 06-linux-py311-wheels.zip | Linux x86-64、glibc 2.28+、CPython 3.11 的可选依赖，不含 PyTorch、CUDA 及 Jupyter |

## 2. 初始化一次

建议选择 Python 3.11、已安装 CUDA 版 PyTorch 2.7.1 的 GPU 平台镜像，使用独立环境。在线安装与离线安装任选一种。先检查 GPU，不要直接复制 Windows 虚拟环境。

```bash
cd text-detection
python -c "import torch; print(torch.__version__, torch.cuda.is_available())"
# 在线安装
python -m pip install -r requirements.txt
# 仅当使用 06 离线包时，以此替代在线安装
# python -m pip install --no-index --find-links wheels -r requirements.txt
python scripts/verify.py --models
```

verify 会核对已解压的权重和数据校验值、主任务标签计数、划分隔离和模型前向计算。未安装的可选模型跳过。提示 classifier 或 score 层新初始化是正常现象，不能把未训练输出当作检测结果。若仅需核对文件和数据，去掉 --models，无需安装深度学习依赖。

## 3. 正式训练时使用

推荐从数据量较小的微博任务开始。下面每一行都是独立命令。第一行仅检查，带 --mode train 的命令才会训练。每次训练使用单个设备，默认三轮，SVM 只拟合一次。

```bash
python scripts/run.py --task rumor --model roberta
python scripts/run.py --task rumor --model roberta --mode train
python scripts/run.py --task ai --model svm --mode train
python scripts/run.py --task ai --model textcnn --mode train
python scripts/run.py --task ai --model roberta --mode train
python scripts/run.py --task ai --model fusion --mode train
# 可选，需要先解压 04
python scripts/run.py --task ai --model qwen15 --batch 2 --mode train
```

task 可选 ai、rumor、ai_extra，model 可选 svm、textcnn、roberta、fusion、qwen05、qwen15。按需替换组合。显存不足可降低 --batch 或 --length。默认长度 256，先统一取正文前 256 个字符，分词后再按同一上限截断。SVM 采用字符 2–4 元组，TextCNN 采用 2/3/4 卷积核。fusion 将句长、字符多样性、重复和标点等 7 个统计值按训练集标准化，投影至 32 维后与语义向量拼接。Qwen 只训练 LoRA（q、v，秩 8）和分类头，需保留同版基础模型。

输出在 runs/任务-模型-种子 中。默认 --seed 42，已存在的目录不会覆盖。可指定 --output 新目录，评估时传入相同参数。保存验证集最佳 Macro-F1 权重、逐轮报告和配置。SVM 仅加载自己生成的 joblib 文件。请把 runs 下载或保存到平台持久磁盘。

```bash
# 固定超参数后才评估。以下要求已有对应训练结果
python scripts/run.py --task rumor --model roberta --mode eval
python scripts/run.py --task rumor --model roberta --mode eval --split external_news
python scripts/run.py --task ai --model fusion --mode eval
# 额外评测，先解压 02
python scripts/run.py --task ai --model fusion --mode eval --split extra_test
```

评估生成分类报告、混淆矩阵和按样本 id 记录的预测。不要反复用测试集调参。不同任务的分数不可直接相加。

## 4. 数据说明

| 目录 data/ready/ | 训练 | 验证 | 测试 | 标签 0 / 1 |
|---|---:|---:|---:|---|
| ai | 27,312 | 5,786 | 5,738 | 人工 / ChatGPT |
| rumor | 2,307 | 496 | 485 | 非谣言 / 谣言 |
| ai_extra | 20,839 | 2,757 | 2,857 | 原库人工 / AI 或混写 |
| rumor/external_news | — | — | 178 | 新闻真实 / 虚假 |

UTF-8 JSONL 每行一个对象。平台自带分类训练工具可分别导入 train.jsonl、val.jsonl、test.jsonl。只把 text 设为输入、label 设为标签，不输入 source、group_id、category 等元数据。保留现有划分。主数据用种子 42 按组近似 70/15/15 分配。清理链接和空白，规范化去重，少于 4 个有效字符的主样本剔除。HC3 按问题分组，长文本首尾匹配的样本归组。微博另用字符三元组相似度 ≥ 0.75 归组，仍可能存在未发现的同事件改写。详见 SOURCES.md 和 reports/data.json。

## 5. 本机维护

本机 Windows 使用 .venv，复用 Anaconda 的 CUDA 版 PyTorch。项目目录移动后可用 py -3.12 -m venv --system-site-packages .venv 重新建环境，并用 .venv\Scripts\python.exe -m pip install -r requirements.txt 安装依赖。以下命令在本机项目根目录执行。

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/verify.py --models
.\.venv\Scripts\python.exe -X utf8 scripts/demo.py "替换为待检测的中文文本"
```

仅在需要重建时，依次使用本机 scripts/fetch.py（补齐公开数据和 RoBERTa）、scripts/prepare.py（重建划分）、scripts/package.py（刷新清单和压缩包）。保留资料和 models 中的本机权重。重建会更新生成物，需保留旧版才能复现旧实验。平台基础包不包含这些重建脚本、原始数据和本地演示模型。

## 6. GitHub Actions 发布

生产网站使用站内账号。注册时填写账号、用户名和密码即可，账号忽略大小写，用户名只用于显示。注册成功后自动进入工作台，右上角账户菜单可退出登录。无需邮箱，暂不提供自助找回密码。登录会话有效期为 7 天。本机离线版保留免登录使用方式。

生产配置将账户信息、加盐的 scrypt 密码哈希和会话摘要保存到服务器的 `/opt/zhiwei/accounts/accounts.sqlite3`，容器使用 `ZHIWEI_ACCOUNTS_DB` 指向独立挂载的数据库。首次部署前为 UID/GID 10001 建立权限为 0700 的独立目录。请定期做 SQLite 在线备份，不要将数据库或备份提交到 Git。启用此功能后仅回滚到同样支持账户的版本，旧版镜像将无法通过新的鉴权和发布检查。

[发布工作流](.github/workflows/release.yml) 会检查发往 main 的 PR。主仓库更新 main 或在 Actions 中手动选择 main 运行时，还会构建 CPU 镜像、测试图片和视频、推送 GHCR，再通过 HTTPS 请求生产机更新。可在 [Actions](https://github.com/windymastter/zhiwei/actions/workflows/release.yml) 查看结果。切换容器时可能短暂中断服务。

- 生产机使用 [deploy/production](deploy/production) 中的配置，仓库变量 `ZHIWEI_HOST` 填主机名或 IP，不带协议。接收器核验 GitHub 签发的 OIDC 身份、仓库、工作流、分支、提交和镜像摘要。不要在仓库中保存服务器密码或 SSH 私钥。
- 当前生产环境复用固定摘要的 CPU 依赖。修改 requirements 文件或 Dockerfile 会触发完整构建。升级依赖时，请先确认新版本能通过在线检测，再更新工作流中的镜像摘要及三个文件的 Git 对象 ID。保留工作流引用的 GHCR 镜像。
- 权重和指标从服务器 `/opt/zhiwei/assets` 只读挂载。发布不会替换这些文件，也不会修改宿主机的 Nginx、接收器或 Compose 配置。这些文件需要管理员按需单独更新。精简模式支持 8 个分类模型，3 个 Qwen LoRA 模型和浏览器扩展配对需要使用本地版。
- 发布完成前会检查版本、首页、邮件规则和双维度推理。若切换后检查失败，会尝试恢复上次成功的镜像。已成功部署两个不同版本后，可在服务器运行 `sudo /opt/zhiwei/release.sh rollback` 切换到上一版本。此操作不更改模型文件。
