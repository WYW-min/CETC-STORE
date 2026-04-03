from pathlib import Path
import bz2, gzip, json, hashlib, re
import mwxml
import mwparserfromhell
import orjsonl
import multiprocessing as mp
from tqdm import tqdm
def process_single_file(args):
    """处理单个文件的函数"""
    file_path, outpath, compression  = args
    assert compression in [None, 'bz2', 'gz', 'zst'], f"不支持的压缩格式: {compression}"
    try:
        # 为每个进程创建单独的输出路径
        file_name = f"{file_path.stem}.jsonl"
        if compression in ['bz2' , 'gz', "zst"]:
            file_name += f".{compression}"
        text_storage_path = outpath / file_name
        
        # 使用 tqdm 显示进度
        progress_desc = f"Processing {file_path.name}"
        
        # 重新迭代并保存（因为生成器只能使用一次）
        def iter_with_progress():
            for item in tqdm(iter_main_latest(file_path), 
                           desc=progress_desc, 
                           position=mp.current_process()._identity[0] if mp.current_process()._identity else 0):
                yield item
        
        # 保存数据
        orjsonl.save(text_storage_path, iter_with_progress(), compression_format=compression)
        
        return {
            'file': file_path.name,
            'output': text_storage_path,
            'status': 'success'
        }
        
    except Exception as e:
        return {
            'file': file_path.name,
            'status': 'error',
            'error': str(e)
        }



REDIRECT_RE = re.compile(r'^\s*#(?:redirect|重定向)\s*\[\[(.+?)\]\]', re.I)

def parse_redirect(text: str):
    if not text:
        return None
    
    try:
        wikicode = mwparserfromhell.parse(text)
        # Check if the page is a redirect by looking for redirect syntax
        text_clean = text.strip()
        if text_clean.upper().startswith('#REDIRECT') or text_clean.startswith('#重定向'):
            # Extract wikilinks from the parsed content
            wikilinks = wikicode.filter_wikilinks()
            if wikilinks:
                return str(wikilinks[0].title).strip()
    except Exception:
        # Fallback to regex if parsing fails
        m = REDIRECT_RE.match(text or "")
        return m.group(1).strip() if m else None
    
    return None

def iter_main_latest(file_path: Path):
    # 逐页流式解析
    with bz2.open(file_path, 'rt', encoding='utf-8') as f:
        dump = mwxml.Dump.from_file(f)
        for page in dump:
            if getattr(page, "namespace", 0) != 0:  # 只要主空间
                continue

            last_with_text = None
            for rev in page:  # 一页内多修订：保留“最后一个有文本的”
                if rev.text is not None:
                    last_with_text = rev


            text = last_with_text.text or ""
            redirect_target = parse_redirect(text)

            # 哈希/长度用于后续去重与落库
            sha = hashlib.sha256(text.encode("utf-8")).hexdigest()

            yield {
                "page_id": int(page.id),
                "title": page.title,
                "restrictions": getattr(page, "restrictions", None),
                "revision_id": int(last_with_text.id),
                "timestamp": last_with_text.timestamp.strftime('%Y-%m-%d %H:%M:%S') if last_with_text.timestamp else None,
                "is_redirect": redirect_target is not None,
                "redirect_target": redirect_target,
                "text_len": len(text),
                "text_sha256": sha,
                "text": text,
            }