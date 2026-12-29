# 数据来源与实验边界

## 主实验
- [HC3-Chinese](https://huggingface.co/datasets/Hello-SimpleAI/HC3-Chinese) 的 all.jsonl 对应 09a687b8dc164b89e7df95abf15df3b216bc31c2。经 ModelScope 获取，和“资料/all.jsonl”校验值一致。引用 Guo 等《How Close is ChatGPT to Human Experts?》，按[原始来源许可](https://github.com/Hello-SimpleAI/chatgpt-comparison-detection)使用。以同一问题的全部回答为组，模型只读取回答。
- [THUNLP CED](https://github.com/thunlp/Chinese_Rumor_Dataset) 对应 c1178d8cfd4c245c296889a51fc252b17c9037c5，和“资料/Chinese_Rumor_Dataset-master.zip”一致。引用 Song 等《CED: Credible Early Detection of Social Media Rumors》。从同名转发文件所在目录取标签，输入为原帖正文，不输入账号、回复或审核结论。根目录单类谣言不参加训练。
- [CrossFake](https://github.com/YingtongDou/CrossFake) 对应 310f0aa2dec1da30213176684d0430fc8259a2f0。引用 Dou 等《Cross-lingual COVID-19 Fake News Detection》。实际中文列标记为 real news / fake news，取 mixed? 为 no 的中文正文，排除 clickbait、缺失、过短及重复项。178 条仅用于新闻迁移检查，按标签和事件编号归组。主题集中于新冠，不能代表所有新闻。

## 用户补充资料
- chinese-ai-detection-dataset.zip 三个主划分共 66,001 条。排除 37,027 条标注 hc3 来源的记录，另去除 2,521 条过短或重复记录，保留原始划分并优先保留测试集。test_hybrid_only.csv 是测试子集，不重复加入。保留原始 category，C2/C3/C4 按原数据 label=1 使用，未经独立核查，不解读为纯 AI。该库含多生成器和不同人类来源，须注意题材与来源偏差。可见重复已过滤，无法排除无来源标记的改写。
- Fakenews-dataset-main.zip 来自 [Fakenews-dataset](https://github.com/JinyanSu1/Fakenews-dataset)。独立保留 21,025 条英文原始样本，含 HF / HR / MF / MR 四类，H/M 为人工或机器，F/R 为假或真。字段 label_ai、label_fake 和 group_id 支持后续研究，同一语料库的相同原文 ID 需留在同组。未划分、未参与中文训练。
- Weibo_Rumor_Popularity-master.zip 研究谣言热度，标签语义不同。llm-misinformation 压缩包为英文生成实验材料，保留原文件，只查看 CSV 结构。未加载其中的 pickle。yinxingren Windows 安装包与训练无直接关系，未运行。上述文件不进入平台包。

## 模型
- [HFL 中文 RoBERTa](https://huggingface.co/hfl/chinese-roberta-wwm-ext)，基础版本 5c58d0b8ec1d9014354d691c538661bf00bfdb44，按 BERT 结构加载，Apache 2.0。
- [Hello-SimpleAI 中文检测器](https://huggingface.co/Hello-SimpleAI/chatgpt-detector-roberta-chinese)，版本 2f0f5f2af59af169a3f236c14ffad0fa7d6f072b。仅本地演示，已见过完整 HC3 中文集，不可拿它报告该库的独立测试成绩。
- 本机 Hugging Face 缓存的 [Qwen2.5-0.5B](https://huggingface.co/Qwen/Qwen2.5-0.5B) 060db6499f32faf8b98477b0a26969ef7d8b9987 和 [Qwen2.5-1.5B](https://huggingface.co/Qwen/Qwen2.5-1.5B) 8faed761d45a263340a0528343f099c05c9a4323。两者均为基础权重，附对应版本说明与许可证。

平台压缩包只用于受控的个人研究环境。原帖正文仍可能包含个人信息，未完成逐条脱敏。原始数据和第三方模型不自动取得再发布许可，公开分享前核对各自条款及用户补充语料的来源。
