# 内置轻量模型

三个文件均由项目自己的分类器导出。只保存用于查表的字符片段指纹、IDF、线性权重、偏置、验证阈值和汇总指标。无需反序列化 Python 对象或访问模型站。不要将指纹视作匿名化保证。原始样本、训练集、逐条预测以及第三方预训练权重不在此目录。适用于中文研究与教学演示。

| 模型 | 训练样本 | 主测试宏 F1 | 扩展宏 F1 |
| --- | ---: | ---: | ---: |
| AI 混合 SVM（默认） | 48,151 | 97.66% | 96.10% |
| AI 问答 SVM | 27,312 | 98.33% | 28.85% |
| 微博 SVM（默认） | 2,307 | 88.23% | 44.51% |

数据来自 [HC3](https://huggingface.co/datasets/Hello-SimpleAI/HC3-Chinese)、[多来源中文库](https://huggingface.co/datasets/AnxForever/chinese-ai-detection-dataset) 与 [CED](https://github.com/thunlp/Chinese_Rumor_Dataset)，微博外测为 [CrossFake](https://github.com/YingtongDou/CrossFake)。数据与引用见 [SOURCES.md](../SOURCES.md)。不使用 CHECKED 权重。混合训练与扩展测试含相同来源的不同文本。微博模型在新闻上的表现有限，分数只适合辅助人工复核。

本表来自此次重新拟合的轻量版，和首轮服务器模型的指标存在小幅差异。训练环境和同频特征的截断次序都可能影响结果。运行时直接读取文件头的本次指标。评估按前 256 字，网页按段汇总。模型表现页还列出完整实验记录，只有当前已安装的模型可以运行。

开发者准备好原项目训练数据和完整依赖后，可在独立副本执行 `python scripts/export_portable.py` 重建三个文件。脚本会覆盖该副本的同名模型，并将全部主测试和扩展测试的分类结果、分数差与原分类器逐项比对。一般用户无需执行。
