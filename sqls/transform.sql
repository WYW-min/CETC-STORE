-- =========================================================
-- transform.sql  （从 stage_main_latest 规范化导入）
-- 幂等：可重复执行；无外键依赖
-- 建议：psql 执行时加 -v ON_ERROR_STOP=1
-- =========================================================

BEGIN;

\set ECHO queries


-- 性能优化设置（仅当前事务）
SET LOCAL synchronous_commit = off;              -- 异步提交
SET LOCAL work_mem = '512MB';                    -- 增大工作内存
SET LOCAL maintenance_work_mem = '1GB';        -- 增大维护工作内存

-- 创建:schema_name模式（如果不存在）
CREATE SCHEMA IF NOT EXISTS :schema_name;

-- 设置当前会话使用:schema_name模式
SET search_path TO :schema_name;

-- 1) 写/更新 page
INSERT INTO page (page_id, title, restrictions, latest_rev_id)
SELECT DISTINCT ON (page_id)
  (doc->>'page_id')::BIGINT                                       AS page_id,
  doc->>'title'                                                   AS title,
  COALESCE((
    SELECT array_agg(x) FROM jsonb_array_elements_text(doc->'restrictions') AS x
  ), '{}'::TEXT[])                                                AS restrictions,
  (doc->>'revision_id')::BIGINT                                   AS latest_rev_id
FROM stage_main_latest s
ON CONFLICT (page_id) DO UPDATE
  SET title         = EXCLUDED.title,
      restrictions  = EXCLUDED.restrictions,
      latest_rev_id = EXCLUDED.latest_rev_id;

-- 2) 写入正文（按 sha256 去重）
INSERT INTO content_blob (sha256, data, size_bytes)
SELECT DISTINCT
  decode(doc->>'text_sha256','hex')                               AS sha256,
  doc->>'text'                                                    AS data,
  (doc->>'text_len')::INT                                         AS size_bytes
FROM stage_main_latest s
ON CONFLICT (sha256) DO NOTHING;

-- 3) 写/更新 revision_latest（依赖 content_blob 已存在）
INSERT INTO revision_latest (rev_id, page_id, ts, is_redirect, redirect_target, content_id)
SELECT DISTINCT ON (page_id, rev_id)
  (doc->>'revision_id')::BIGINT                                   AS rev_id,
  (doc->>'page_id')::BIGINT                                       AS page_id,
  NULLIF(doc->>'timestamp','')::timestamptz                       AS ts,
  COALESCE((doc->>'is_redirect')::BOOLEAN, FALSE)                 AS is_redirect,
  NULLIF(doc->>'redirect_target','')                              AS redirect_target,
  cb.content_id                                                   AS content_id
FROM stage_main_latest s
JOIN content_blob cb
  ON cb.sha256 = decode(s.doc->>'text_sha256','hex')
ON CONFLICT (page_id, rev_id) DO UPDATE
  SET ts              = EXCLUDED.ts,
      is_redirect     = EXCLUDED.is_redirect,
      redirect_target = EXCLUDED.redirect_target;

-- 4) 兜底回填 page.latest_rev_id（保持一致）
UPDATE page p
SET latest_rev_id = r.rev_id
FROM revision_latest r
WHERE r.page_id = p.page_id
  AND p.latest_rev_id IS DISTINCT FROM r.rev_id;

COMMIT;

-- 5) 基本校验（可留着手工检查）
-- SELECT COUNT(*) AS pages   FROM page;
-- SELECT COUNT(*) AS revs    FROM revision_latest;
-- SELECT COUNT(*) AS blobs   FROM content_blob;

-- 可选：导入后更新统计信息
ANALYZE page;
ANALYZE content_blob;
ANALYZE revision_latest;

