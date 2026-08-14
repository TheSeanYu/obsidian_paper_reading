# obsidian_paper_reading

面向 Obsidian 论文知识库的 Agent Skills 工具集，用于论文获取、解析、语义分类、归档、结构化分析、索引维护与本地检索。

当前版本：`0.2.1`

## 主要能力

- 接受 arXiv ID/链接、公开 PDF URL、本地 PDF、项目主页、博客、网页或论文收件箱；
- 在真正归档前执行基于标题、摘要和现有分类树的语义分类；
- 支持 Agent 指定分类、终端交互选择，以及保守的 `其他` 回退；
- 优先使用 arXiv 源码或 MinerU 解析，失败时回退到本地 PDF 解析器；
- 将 PDF、解析 Markdown 和论文图片归档到 Obsidian 原生目录结构；
- 根据“通用骨架 + 类型适配器”生成或完善论文概述，同时保留用户已有内容；
- 自动维护论文导航页、分类层级和 Obsidian CSS snippet；
- 搜索已有论文笔记，并返回可点击的 Obsidian Wiki-links；
- 修复 Markdown 数学公式格式、补全项目主页和代码仓库链接。

## 包含的 Skills

| Skill | 用途 |
|---|---|
| `paper-analyze` | 论文解析、语义分类、归档、结构化分析、导航维护与辅助工具。 |
| `paper-search` | 使用共享配置搜索 Obsidian 中已有的论文笔记。 |
| `obsidian-paper-archiver` | 保留的兼容性收件箱归档器，用于旧工作流迁移。 |

## 类型自适应论文分析

`paper-analyze` 保持统一的顶层笔记结构，并根据论文的主要贡献动态选择一至两个分析适配器。当前覆盖学习模型、算法/优化/控制、系统/硬件、数据集、Benchmark、理论、实证研究和综述八类；不适用的子标题会被省略，而不是填充 `--`。

分析流程：

- 先判断一个主贡献类型，仅在确有额外分析价值时选择一个次类型；
- 只加载对应的 `paper-analyze/references/type-*.md`，由主类型决定叙事与子标题顺序；
- 在固定的“问题—方案—图表—证据—分析—关联—评价”顶层结构中生成类型相关内容；
- 按论文类型区分证据，例如理论证明与应用仿真、数据质量与模型基线、综述自身的选择/编码依据与被引工作的二手结果。

各适配器同时约束常见误读：不把训练信号当部署输入，不把仿真成功写成形式化保证，不把数据量等同于覆盖质量，也不把综述引用的实验当作综述作者自己的验证。

## 支持的 Agent

同一套 `SKILL.md` 可以安装到：

- Codex：`${CODEX_HOME:-$HOME/.codex}/skills/`
- Claude Code：`${CLAUDE_HOME:-$HOME/.claude}/skills/`

`agents/openai.yaml` 是 Codex/OpenAI Agent 元数据，不是运行时配置，也不包含 API Key。

## 环境要求

- Linux/macOS 或兼容 Bash 环境；
- Git；
- Python 3.10+；
- Python 依赖见 `requirements.txt`。

安装 Python 依赖：

```bash
python3 -m pip install -r requirements.txt
```

MinerU 为可选服务。未配置 MinerU 时，程序会尝试使用 `pypdf`、`PyPDF2` 或 `pymupdf4llm` 等本地解析器。

## 安装

```bash
git clone <你的-obsidian_paper_reading-仓库地址>
cd obsidian_paper_reading

# 同时安装到 Codex 和 Claude Code
./scripts/install.sh --target all
```

也可以只安装到一个 Agent：

```bash
./scripts/install.sh --target codex
./scripts/install.sh --target claude
```

默认使用 `copy` 模式。目标目录中存在不同版本时，安装器会先创建带时间戳的备份。开发时也可以使用符号链接：

```bash
./scripts/install.sh --target all --mode link
```

其他选项：

```text
--bin-dir PATH    指定 CLI 安装目录，默认 ~/.local/bin
--no-backup       替换已有 Skill 时不保留备份
```

安装器同时提供以下命令：

```text
paper-analyze
paper-search
paper-index
paper-backfill-links
paper-normalize-math
paper-parse-pdf
paper-archive-inbox
```

如果命令不可用，请确认 `~/.local/bin` 已加入 `PATH`。

## 配置

仓库只追踪一份无敏感信息的配置模板：

```text
paper-analyze.config.example.yaml
```

复制到用户配置目录后再填写本地路径：

```bash
mkdir -p ~/.config
cp paper-analyze.config.example.yaml ~/.config/paper-analyze.yaml
chmod 600 ~/.config/paper-analyze.yaml
```

核心字段：

```yaml
vault_path: /path/to/your/Obsidian/Vault
inbox: /path/to/your/paper-inbox
archive_root: 论文
processed_dir_name: 归档
unknown_category: 其他
maintain_paper_index: true
paper_index_filename: 论文导航.md
```

### API Key 与本地配置安全

不要把 API Key 写入仓库中的 YAML。MinerU 凭据应通过以下方式提供：

```bash
export MINERU_API_TOKEN="..."
```

或者写入仓库外的私有文件：

```text
~/.config/obsidian-paper-archiver/config.env
```

建议设置权限：

```bash
chmod 600 ~/.config/obsidian-paper-archiver/config.env
```

`.gitignore` 已排除 `paper-analyze.yaml`、`config.yaml`、`.env`、`config.env`、`secrets.yaml`、`credentials.yaml` 及相应 local/secret 变体。

## 快速使用

### 预览论文分类

```bash
paper-analyze "https://arxiv.org/abs/xxxx.xxxxx" --classify-only
```

该命令只获取分类所需元数据，不会归档论文或下载 arXiv PDF。

### 分析并归档单篇论文

```bash
paper-analyze "https://arxiv.org/abs/xxxx.xxxxx"
paper-analyze "/path/to/paper.pdf"
```

交互选择分类：

```bash
paper-analyze "/path/to/paper.pdf" --choose-category
```

由 Agent 或用户显式指定现有分类叶节点：

```bash
paper-analyze "/path/to/paper.pdf" \
  --category "Robotics/视觉语言动作-VLA/连续-扩散-流匹配" \
  --category-reason "论文以连续动作流匹配策略为核心"
```

### 批量处理收件箱

```bash
paper-analyze --inbox --dry-run
paper-analyze --inbox
```

默认情况下，成功处理的源文件会移动到：

```text
<inbox>/<processed_dir_name>/YYYY-MM-DD/
```

使用 `--keep-source` 可以保留收件箱中的源文件。

### 搜索已有论文

```bash
paper-search "VLA" "flow matching"
paper-search "motion tracking" --limit 10
```

### 维护与修复

```bash
# 重建论文导航
paper-index

# 预览数学公式格式修复
paper-normalize-math "/path/to/note.md" --dry-run

# 补全已有论文笔记中的外部链接
paper-backfill-links --dry-run
```

## 默认归档结构

```text
<vault_path>/<archive_root>/<category>/<paper-folder>/
├── assets/
│   ├── paper.pdf
│   ├── parsed-paper.md
│   └── images/
└── <paper-folder>.md
```

分类来自 `<vault_path>/<archive_root>` 下实时存在的最深层分类目录，而不是写死在代码中的固定列表。

## 测试与审计

```bash
./scripts/test.sh
./scripts/audit_repository.sh
./scripts/check_sync.sh --target all
```

也可以使用 Makefile：

```bash
make test
make audit
make install
make check-sync
```

仓库审计会检查：

- Git 当前版本和全部可达历史中的常见 API Key、私钥格式；
- 机器特定的用户绝对路径；
- 被意外追踪的本地配置或凭据文件；
- Git 中是否恰好只有一份配置模板。

## 开发约定

本仓库是三个 Skills 的唯一可编辑源。不要直接修改 `~/.codex/skills/` 或 `~/.claude/skills/` 中的部署副本。

推荐流程：

```bash
# 修改并测试
make test
make audit

# 重新部署并检查同步状态
./scripts/install.sh --target all
./scripts/check_sync.sh --target all
```

## 致谢与来源

本项目由 [juliye2025/evil-read-arxiv](https://github.com/juliye2025/evil-read-arxiv.git) 修改而来。在其基础上，本项目结合实际 Obsidian 论文库工作流进行了持续重构，包括语义分类、归档安全检查、论文导航、公式规范化、配置隔离，以及 Codex/Claude Code 双端安装与 Git 管理。

感谢原项目作者及贡献者提供的基础实现。
