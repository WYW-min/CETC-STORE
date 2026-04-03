from typing import List, Any
from pathlib import Path
import psycopg
from psycopg.types.json import Json
from itertools import batched
import orjsonl
from tqdm import tqdm
from loguru import logger
from .database_importer import DatabaseImporter

class SyncDatabaseImporter(DatabaseImporter):
    """同步数据库导入器"""
    
    def __init__(self, config_path: str = "../config.yaml"):
        super().__init__(config_path)
        self.is_test = False
        self.connection = None
        self.schema_name = None

    def __enter__(self):
        """同步上下文管理器入口"""
        db_config = self.config["database"].copy()
        self.schema_name = self.config.get("database_schema", "public")
        db_config["options"] = f"-c search_path={self.schema_name}"
        self.connection = psycopg.connect(**db_config)
        # 检查并创建模式
        self._ensure_schema_exists()

        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """同步上下文管理器出口"""
        if self.connection:
            self.connection.close()
    
    def _write_batch(self, batch: List[Any]) -> int:
        """同步写入一个批次的数据"""
        with self.connection.cursor() as cur:
            cur.executemany(
                "INSERT INTO stage_main_latest (doc) VALUES (%s)",
                [(Json(rec),) for rec in batch]
            )
            self.connection.commit()
        return len(batch)

    def _ensure_schema_exists(self):
        """检查模式是否存在，不存在则创建"""
        with self.connection.cursor() as cur:
            # 检查模式是否存在
            cur.execute("""
                SELECT 1 FROM information_schema.schemata 
                WHERE schema_name = %s
            """, (self.schema_name,))
            
            schema_exists = cur.fetchone() is not None
            
            if not schema_exists:
                logger.info(f"模式 '{self.schema_name}' 不存在，正在创建...")
                cur.execute(f"CREATE SCHEMA {self.schema_name}")
                self.connection.commit()
                logger.info(f"已成功创建模式: {self.schema_name}")
            else:
                logger.info(f"模式 '{self.schema_name}' 已存在")
    
    def _clear_table(self):
        """清空表，如果不存在则创建"""
        with self.connection.cursor() as cur:
            # 检查表是否存在，如果不存在则创建
            cur.execute("""
                CREATE TABLE IF NOT EXISTS stage_main_latest (
                    id SERIAL PRIMARY KEY,
                    doc JSONB NOT NULL
                )
            """)
            # 清空表数据
            cur.execute("TRUNCATE TABLE stage_main_latest RESTART IDENTITY")
            self.connection.commit()
    
    def _process_file(self, file_path: Path) -> int:
        """同步处理单个文件"""
        total_written = 0
        batch_generator = batched(orjsonl.stream(file_path), self.batch_size)
        
        # 计算总批次数用于进度条
        total_records = self._count_records(file_path)
        total_batches = (total_records + self.batch_size - 1) // self.batch_size
        
        for batch in tqdm(batch_generator, total=total_batches, unit="batch"):
            batch_count = self._write_batch(batch)
            total_written += batch_count
            if self.is_test:
                break

        return total_written

    def test(self):
        self.is_test = True
        
    def product(self):
        self.is_test = False

    def __call__(self):
        """导入所有文件"""
        # 清空表
        self._clear_table()
        input_paths = self._get_input_paths()
        
        for file_path in input_paths:
            logger.info(f"Processing {file_path}")
            # 同步处理文件
            total_written = self._process_file(file_path)
            logger.info(f"Completed {file_path}: {total_written} records written")