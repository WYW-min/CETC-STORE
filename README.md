# 中电科_入库

将本地 Wikipedia `latest-pages-articles-multistream` dump 解析后导入 PostgreSQL，作为后续再解析和下游处理的上游能力。

## 能力边界

- 输入：本地 `.bz2` 格式的 Wikipedia multistream dump
- 输出：PostgreSQL schema 下的 `page`、`content_blob`、`revision_latest`
- 中间产物：`jsonl.zst` 格式的初次解析结果

当前仓库不负责自动下载 dump，也不负责再解析 infobox/category/markdown。

## 处理流程

1. `step1.py`
   从 `raw_data_path` 读取 `.bz2` 文件，逐页解析 XML，生成 `jsonl`/`jsonl.zst` 中间文件。
2. `step2.py`
   将中间文件导入 `stage_main_latest`。
3. `sqls/schema.sql` + `sqls/transform.sql`
   将 `stage_main_latest` 规范化写入正式表。

对应快捷入口见 `run.sh`：

```bash
bash run.sh 1  # dump -> jsonl.zst
bash run.sh 2  # jsonl.zst -> stage_main_latest
bash run.sh 3  # stage_main_latest -> 正式表
```

## 数据约束

- 只处理主命名空间 `namespace = 0`
- 每个页面只保留“最后一个有文本的 revision”
- 记录重定向目标、正文长度、正文哈希，便于后续去重和规范化入库

这意味着它更接近“当前页面快照入库”，不是全命名空间、全历史修订归档。

## 关键配置

配置文件为 `config.yaml`，主要字段：

- `data_sources.raw_data_path`：原始 dump 目录
- `data_sources.parsed_data_path`：中间 `jsonl.zst` 输出目录
- `compression`：中间文件压缩格式
- `database`：PostgreSQL 连接参数
- `database_schema`：目标 schema

## 表结构

规范化后的核心表：

- `page`
- `content_blob`
- `revision_latest`

导入前的 staging 表：

- `stage_main_latest`

## 依赖

代码中实际使用到的主要依赖包括：

- `mwxml`
- `mwparserfromhell`
- `orjsonl`
- `psycopg`
- `PyYAML`
- `tqdm`
- `loguru`

`run.sh` 默认通过 `conda run -n data_3.13` 执行 Python 脚本。

## 适合的下游场景

- 作为 wiki 当前快照的统一入库器
- 给再解析程序提供稳定的数据源
- 给分类、抽取、知识加工等任务提供上游表结构

## 已知限制

- 不自动下载或校验 dump
- 不生成下游结构化解析结果
- 未在仓库内提供 `v_page_with_current_revision` 这类下游读取视图

