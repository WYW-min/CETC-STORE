from typing import List, Any
from pathlib import Path
import asyncio
import psycopg
from psycopg.types.json import Json
from itertools import batched
import orjsonl
from tqdm import tqdm
from loguru import logger
from .database_importer import DatabaseImporter

class AsyncDatabaseImporter(DatabaseImporter):
    """异步数据库导入器"""
    
    def __init__(self, config_path: str = "../config.yaml"):
        super().__init__(config_path)
        self.is_test = False
        self.connection = None
    
    async def __aenter__(self):
        """异步上下文管理器入口"""
        self.connection = await psycopg.AsyncConnection.connect(**self.config["database"])
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """异步上下文管理器出口"""
        if self.connection:
            await self.connection.close()
    
    async def _write_batch(self, batch: List[Any]) -> int:
        """异步写入一个批次的数据"""
        async with self.connection.cursor() as cur:
            await cur.executemany(
                "INSERT INTO public.stage_main_latest (doc) VALUES (%s)",
                [(Json(rec),) for rec in batch]
            )
            await self.connection.commit()
        return len(batch)
    
    async def _write_batch_with_connection(self, batch: List[Any], connection) -> int:
        """使用指定连接异步写入一个批次的数据"""
        async with connection.cursor() as cur:
            await cur.executemany(
                "INSERT INTO public.stage_main_latest (doc) VALUES (%s)",
                [(Json(rec),) for rec in batch]
            )
            await connection.commit()
        return len(batch)
    
    async def _clear_table(self):
        """清空表，如果不存在则创建"""
        async with self.connection.cursor() as cur:
            # 检查表是否存在，如果不存在则创建
            await cur.execute("""
                CREATE TABLE IF NOT EXISTS public.stage_main_latest (
                    id SERIAL PRIMARY KEY,
                    doc JSONB NOT NULL
                )
            """)
            # 清空表数据
            await cur.execute("TRUNCATE TABLE public.stage_main_latest RESTART IDENTITY")
            await self.connection.commit()
    
    async def _process_file(self, file_path: Path) -> int:
        """异步处理单个文件"""
        total_written = 0
        batch_generator = batched(orjsonl.stream(file_path), self.batch_size)
        
        # 计算总批次数用于进度条
        total_records = self._count_records(file_path)
        total_batches = (total_records + self.batch_size - 1) // self.batch_size
        
        for batch in tqdm(batch_generator, total=total_batches, unit="batch"):
            batch_count = await self._write_batch(batch)
            total_written += batch_count
            if self.is_test:
                break

        return total_written
    
    async def _process_file_with_connection(self, file_path: Path, connection) -> int:
        """使用指定连接处理单个文件"""
        total_written = 0
        batch_generator = batched(orjsonl.stream(file_path), self.batch_size)
        
        # 计算总批次数用于进度条
        total_records = self._count_records(file_path)
        total_batches = (total_records + self.batch_size - 1) // self.batch_size
        
        for batch in tqdm(batch_generator, total=total_batches, unit="batch", desc=f"处理 {file_path.name}"):
            batch_count = await self._write_batch_with_connection(batch, connection)
            total_written += batch_count
            if self.is_test:
                break

        return total_written

    def test(self):
        self.is_test = True
        
    def product(self):
        self.is_test = False

    async def __call__(self):
        """导入所有文件"""
        # 清空表
        await self._clear_table()
        input_paths = self._get_input_paths()
        
        # 创建所有文件处理任务
        logger.info(f"正在为共 {len(input_paths)} 个文件创建处理任务，分别为：{"\n".join(map(str,input_paths))}")
        self.tasks = [self._process_file_with_logging(file_path) for file_path in input_paths]
    
        # 并发执行所有文件处理任务
        if self.tasks:
            results = await asyncio.gather(*self.tasks, return_exceptions=True)
            self._handle_results(results, input_paths)
        else:
            logger.warning("没有找到任何输入文件进行处理。")

    def _handle_results(self, results: List[Any], input_paths: List[Path]):
        # 处理结果和异常
        total_records = 0
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.error(f"处理文件 {input_paths[i]} 时发生错误: {result}")
            else:
                total_records += result
        logger.info(f"所有文件处理完成。总记录数: {total_records}")
    
    async def _process_file_with_logging(self, file_path: Path) -> int:
        """处理单个文件并记录日志，使用独立的数据库连接"""
        # 为每个文件处理任务创建独立的连接
        async with await psycopg.AsyncConnection.connect(**self.config["database"]) as conn:
            try:
                logger.info(f"正在处理 {file_path}")
                total_written = await self._process_file_with_connection(file_path, conn)
                logger.info(f"完成处理 {file_path}: 已写入 {total_written} 条记录")
                return total_written
            except Exception as e:
                logger.error(f"处理文件 {file_path} 失败: {e}")
                raise