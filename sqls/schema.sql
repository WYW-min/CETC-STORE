-- 使用psql变量语法 :variable_name
\set ECHO queries



-- 创建:schema_name模式（如果不存在）
CREATE SCHEMA IF NOT EXISTS :schema_name;

-- 设置当前会话使用:schema_name模式
SET search_path TO :schema_name;


-- 可选：staging 表（如已由 Python 脚本创建，可跳过）
CREATE TABLE IF NOT EXISTS stage_main_latest (
  doc jsonb
);

-- 页面表（仅主 namespace）
CREATE TABLE IF NOT EXISTS page (
  page_id        BIGINT PRIMARY KEY,
  title          TEXT        NOT NULL,
  restrictions   TEXT[]      NOT NULL DEFAULT '{}',
  created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  latest_rev_id  BIGINT
);

-- 正文表（不可变大文本；后续可迁至对象存储，仅保留 sha256/uri）
CREATE TABLE IF NOT EXISTS content_blob (
  content_id   BIGSERIAL PRIMARY KEY,
  sha256       BYTEA UNIQUE NOT NULL,     -- 32 字节哈希，去重用
  data         TEXT        NOT NULL,      -- 先存 TEXT；需要可改 BYTEA/URI
  size_bytes   INT         NOT NULL,
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 仅保存"最新修订"的规范化表（不加外键）
CREATE TABLE IF NOT EXISTS revision_latest (
  rev_id           BIGINT        NOT NULL,
  page_id          BIGINT        NOT NULL,
  ts               TIMESTAMPTZ,
  is_redirect      BOOLEAN       NOT NULL DEFAULT FALSE,
  redirect_target  TEXT,
  content_id       BIGINT        NOT NULL,
  PRIMARY KEY (page_id, rev_id)
);

-- 索引（查询常用）
CREATE INDEX IF NOT EXISTS idx_page_title_lower ON page (lower(title));
CREATE INDEX IF NOT EXISTS idx_page_latest_rev  ON page (latest_rev_id);
CREATE INDEX IF NOT EXISTS idx_rev_latest_page  ON revision_latest (page_id);
CREATE INDEX IF NOT EXISTS idx_rev_latest_rev   ON revision_latest (rev_id);

