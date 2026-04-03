import multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor, as_completed
from tqdm import tqdm
import orjsonl
from pathlib import Path
import yaml
from tool import process_single_file
from loguru import logger
from datetime import datetime
import sys

def process_files_parallel(config):
    outpath = Path(config["data_sources"]["parsed_data_path"])
    outpath.mkdir(parents=True, exist_ok=True)
    compression = config.get("compression", None)
    file_paths = list(Path(config["data_sources"]["raw_data_path"]).glob("**/*.bz2"))

    # 准备参数
    args_list = [(file_path, outpath, compression) for file_path in file_paths]
    
    # 使用进程池
    max_workers = min(len(file_paths), mp.cpu_count())
    logger.info(f"使用 {max_workers} 个进程处理 {len(file_paths)} 个文件")
    
    with ProcessPoolExecutor(max_workers=max_workers) as executor:
        # 提交所有任务
        future_to_file = {executor.submit(process_single_file, args): args[0] 
                         for args in args_list}
        
        # 收集结果
        results = []
        # 强制启用进度条显示
        for future in tqdm(as_completed(future_to_file), 
                          total=len(future_to_file),
                          desc="处理进度",
                          file=sys.stdout,  # 强制输出到stdout
                          dynamic_ncols=True,  # 动态调整列宽
                          disable=False):  # 强制启用
            file_path = future_to_file[future]
            try:
                result = future.result()
                results.append(result)
                logger.info(f"✅ 完成处理: {result['file']}")
            except Exception as e:
                logger.error(f"❌ 处理失败: {file_path.name} - {e}")
                results.append({
                    'file': file_path.name,
                    'status': 'error',
                    'error': str(e)
                })
    
    return results

if __name__ == "__main__":
    now_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    # 加载config
    config_path = Path("config.yaml")
    config = yaml.safe_load(config_path.read_text())

    # 记录日志
    log_path = Path(config["log_path"]) / now_str
    logger.add(log_path)

    # 执行并行处理
    results = process_files_parallel(config)

    # 打印结果摘要
    successful = [r for r in results if r['status'] == 'success']
    failed = [r for r in results if r['status'] == 'error']

    logger.info(f"📊 处理摘要:")
    logger.info(f"✅ 成功: {len(successful)}")
    logger.info(f"❌ 失败: {len(failed)}")

    if failed:
        logger.error(f"❌ 失败文件:")
        for f in failed:
            logger.error(f"  - {f['file']}: {f['error']}")
