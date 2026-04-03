#!/usr/bin/env python3
"""
将 .jsonl.zst 文件转换为 .jsonl.zip 文件的脚本
支持多进程处理和进度显示
使用 orjsonl 和 xopen 实现高效流式处理
"""

import orjsonl
import xopen
from pathlib import Path
from multiprocessing import Pool, cpu_count
from tqdm import tqdm
import argparse


def convert_file(args):
    """转换单个文件从 .jsonl.zst 到 .jsonl.zip"""
    input_file, output_dir = args
    
    input_path = Path(input_file)
    output_path = Path(output_dir) / (input_path.stem + '.bz2')
    
    # 确保输出目录存在
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    # 使用 orjsonl 和 xopen 进行流式转换
    # xopen 自动处理 .zst 解压，orjsonl 提供高效的 JSONL 流式处理
    def get_jsonobj():
        yield from orjsonl.stream(input_path)
    
    orjsonl.save(output_path, get_jsonobj(), compression_format = "bz2")    
    
    return str(output_path)


def find_zst_files(input_dir):
    """查找所有 .jsonl.zst 文件"""
    input_path = Path(input_dir)
    return list(input_path.glob('**/*.jsonl.zst'))


def main():
    parser = argparse.ArgumentParser(description='将 .jsonl.zst 文件转换为 .jsonl.zip 文件')
    parser.add_argument('--input_dir', '-i', help='输入目录路径')
    parser.add_argument('--output_dir', '-o',help='输出目录路径')
    parser.add_argument('--processes', '-p', type=int, default=cpu_count(), 
                       help=f'并行进程数 (默认: {cpu_count()})')
    
    args = parser.parse_args()
    
    # 查找所有需要转换的文件
    zst_files = find_zst_files(args.input_dir)
    
    if not zst_files:
        print(f"在 {args.input_dir} 中未找到 .jsonl.zst 文件")
        return
    
    print(f"找到 {len(zst_files)} 个 .jsonl.zst 文件")
    print(f"使用 {args.processes} 个进程进行转换")
    
    # 准备多进程参数
    process_args = [(str(file), args.output_dir) for file in zst_files]
    
    # 使用多进程池处理文件转换
    with Pool(processes=args.processes) as pool:
        # 使用 tqdm 显示进度条
        results = list(tqdm(
            pool.imap(convert_file, process_args),
            total=len(process_args),
            desc="转换进度",
            unit="文件"
        ))
    
    print(f"\n转换完成! 共处理 {len(results)} 个文件")
    print(f"输出目录: {args.output_dir}")


if __name__ == '__main__':
    main()