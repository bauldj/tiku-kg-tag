# tiku-kg-tag 知识图谱打标 + 诊断

WorkBuddy 双模式技能包：**打标**（28 学科 31,290 条考点，逐题考点 + 整卷分布）+ **诊断**（12 学科教材章节点、7,068 条先修边、17,816 道题，从薄弱点回溯根因并排出补学顺序）。

> 本包为 **V2 分发版**（打标 ID 为 200001+ 零碰撞号段），可对外分享，不含原始编号映射表。

## 安装（三步）

1. 点击绿色 **Code → Download ZIP** 下载本仓库，解压得到 `tiku-kg-tag` 文件夹。
2. **先合并数据**：在解压目录里运行一次
   ```bash
   python merge_data.py
   ```
   它把仓库中分块存储的三份大 JSON（`topics.json`、`kg_index.json`、`questions.json`）拼回完整文件。只需做一次，约几秒。
3. 把整个 `tiku-kg-tag` 文件夹放到 WorkBuddy 用户级技能目录：
   - Windows：`C://Users//<你的用户名>//.workbuddy//skills//`
   - macOS / Linux：`~/.workbuddy/skills/`
   然后**新开一个对话**，直接说话即可：
   - 打标：`把这份试卷打标`、`分析考点分布`
   - 诊断：`诊断配方法`、`孩子二次函数总错，帮我查漏补缺`

零基础老师请先读仓库里的 **《给老师的快速上手.md》**——只需照着说话，无需懂技术。

## 为什么要合并步骤

GitHub 文件接口对单个请求有大小上限，三份大数据文件以 `.part001`…分块存储。`merge_data.py` 用标准库按顺序拼接并校验长度，合并后分块文件可保留或删除。

## 文件结构

```
tiku-kg-tag/
├── SKILL.md                  技能定义（触发词与工作流）
├── INSTALL.md                安装与命令手册
├── 给老师的快速上手.md         零基础教师使用说明
├── merge_data.py / merge_manifest.json   分块合并脚本与清单
├── scripts/
│   ├── recall.py             打标召回脚本
│   └── diagnose.py           诊断回溯脚本
└── data/
    ├── kg_index.json(.partN) 打标图谱（28 学科，200xxx ID）
    └── diagnosis/
        ├── topics.json(.partN) / dependencies.json / questions.json(.partN)
        ├── cn-curriculum-standards.json
        ├── questions/         按学科拆分的题库
        └── LICENSE-CC-BY-NC-4.0.txt
```

## 两个模式的边界

| 模式 | 回答的问题 | 数据源 |
|---|---|---|
| 打标 | 这道题/这份卷考哪个知识点 | 智能题库 28 学科细粒度考点树（2026-10-28） |
| 诊断 | 这个知识点没学会，根子在哪、怎么补 | cn-math-taxonomy v2026.12.11 先修图 + 题库 |

两模式**不做 ID 映射**：打标得到薄弱考点后，由教师确认对应的教材章节点名称，再进入诊断模式。

## 授权与免责

- 打标图谱：静态快照，供校内教研使用。
- 诊断数据来自 [cn-math-taxonomy](https://github.com/xiaoyang111222/cn-math-taxonomy) v2026.12.11，许可 **CC BY-NC 4.0**：教学、研究可免费使用并署名；付费课程、付费 App、机构收费服务需单独授权（邮箱 499749204@qq.com）。
- 诊断的根因链为 AI 判断、未经教师审核；九下、小学四下/六下教材目录待核。教学决策前请教师逐条复核。
