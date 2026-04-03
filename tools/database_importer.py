import yaml
from typing import List, Any
from pathlib import Path
import orjsonl
class DatabaseImporter:
    """数据库导入器基类"""
    
    def __init__(self, config_path: str = "../config.yaml"):
        self.config = yaml.safe_load(open(config_path))
        self.batch_size = self.config.get("write_db_chunk_size", 20)
        
    def _get_input_paths(self) -> List[Path]:
        """获取输入文件路径"""
        compression = self.config.get("compression", None)  # 目前未使用
        if compression not in ['bz2', 'gz', 'zst']:
            compression = ""

        return sorted(list(Path(self.config["data_sources"]["parsed_data_path"]).glob(f"./*.jsonl.{compression}")))

    def _count_records(self, file_path: Path) -> int:
        """计算文件中的记录总数"""
        return sum(1 for _ in orjsonl.stream(file_path))