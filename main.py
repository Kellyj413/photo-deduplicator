#!/usr/bin/env python3
"""
Photo Deduplicator - AI 智能清理重复照片
使用感知哈希算法 (Perceptual Hash) 检测相似图片
"""

import os
import sys
import hashlib
import argparse
from pathlib import Path
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, List, Tuple, Optional

try:
    from PIL import Image
    import imagehash
except ImportError:
    print("请安装依赖: pip install Pillow imagehash")
    sys.exit(1)


class PhotoDeduplicator:
    """AI 智能照片去重工具"""
    
    def __init__(self, similarity_threshold: float = 5.0):
        """
        初始化去重工具
        
        Args:
            similarity_threshold: 相似度阈值 (0-100)，越小越严格
        """
        self.similarity_threshold = similarity_threshold
        self.image_hashes: Dict[str, any] = {}
        self.duplicate_groups: List[List[str]] = []
    
    def calculate_phash(self, image_path: str) -> Optional[str]:
        """计算图片的感知哈希"""
        try:
            img = Image.open(image_path)
            # 使用多种哈希算法提高准确性
            phash = str(imagehash.phash(img))
            ahash = str(imagehash.average_hash(img))
            dhash = str(imagehash.dhash(img))
            whash = str(imagehash.whash(img))
            
            # 组合哈希
            combined = f"{phash}{ahash}{dhash}{whash}"
            return combined
        except Exception as e:
            print(f"[警告] 无法处理 {image_path}: {e}")
            return None
    
    def calculate_similarity(self, hash1: str, hash2: str) -> float:
        """计算两个哈希值的相似度 (0-100)"""
        if len(hash1) != len(hash2):
            return 0
        
        # 计算汉明距离
        distance = sum(c1 != c2 for c1, c2 in zip(hash1, hash2))
        max_distance = len(hash1)
        
        # 转换为相似度百分比
        similarity = (1 - distance / max_distance) * 100
        return similarity
    
    def scan_directory(self, directory: str, extensions: Tuple = ('.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp')) -> List[str]:
        """扫描目录获取所有图片文件"""
        image_files = []
        
        for ext in extensions:
            image_files.extend(Path(directory).rglob(f"*{ext}"))
            image_files.extend(Path(directory).rglob(f"*{ext.upper()}"))
        
        return [str(f) for f in image_files]
    
    def process_images(self, image_files: List[str], max_workers: int = 4) -> Dict[str, str]:
        """使用多线程处理图片哈希"""
        print(f"正在计算 {len(image_files)} 张图片的哈希值...")
        
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            results = executor.map(self.calculate_phash, image_files)
        
        hashes = {}
        for path, phash in zip(image_files, results):
            if phash:
                hashes[path] = phash
        
        print(f"成功处理 {len(hashes)} 张图片")
        return hashes
    
    def find_duplicates(self, hashes: Dict[str, str]) -> List[List[str]]:
        """查找重复图片组"""
        duplicate_groups = []
        processed = set()
        
        paths = list(hashes.keys())
        
        for i in range(len(paths)):
            if paths[i] in processed:
                continue
            
            group = [paths[i]]
            
            for j in range(i + 1, len(paths)):
                if paths[j] in processed:
                    continue
                
                similarity = self.calculate_similarity(
                    hashes[paths[i]], 
                    hashes[paths[j]]
                )
                
                if similarity >= (100 - self.similarity_threshold):
                    group.append(paths[j])
                    processed.add(paths[j])
            
            if len(group) > 1:
                duplicate_groups.append(group)
                processed.add(paths[i])
        
        return duplicate_groups
    
    def delete_duplicates(self, duplicate_groups: List[List[str]], keep_strategy: str = "first", dry_run: bool = True) -> int:
        """
        删除重复图片
        
        Args:
            duplicate_groups: 重复图片组
            keep_strategy: 保留策略 ("first" = 保留最早的, "largest" = 保留最大的)
            dry_run: 是否仅模拟运行
        """
        deleted_count = 0
        
        for group in duplicate_groups:
            # 根据策略决定保留哪张
            if keep_strategy == "first":
                # 保留文件名中最早的文件（通常编号最小）
                keep = sorted(group, key=lambda x: os.path.basename(x))[0]
            elif keep_strategy == "largest":
                # 保留文件最大的
                keep = max(group, key=lambda x: os.path.getsize(x) if os.path.exists(x) else 0)
            else:
                keep = group[0]
            
            # 删除其他重复文件
            for path in group:
                if path == keep:
                    continue
                
                if dry_run:
                    print(f"[模拟删除] {path}")
                else:
                    try:
                        os.remove(path)
                        print(f"[已删除] {path}")
                    except Exception as e:
                        print(f"[错误] 无法删除 {path}: {e}")
                
                deleted_count += 1
        
        return deleted_count
    
    def generate_report(self, duplicate_groups: List[List[str]]) -> str:
        """生成去重报告"""
        report_lines = []
        report_lines.append("=" * 60)
        report_lines.append("📸 AI 智能照片去重报告")
        report_lines.append("=" * 60)
        report_lines.append(f"发现 {len(duplicate_groups)} 组重复图片")
        report_lines.append("")
        
        total_duplicates = sum(len(group) - 1 for group in duplicate_groups)
        report_lines.append(f"共 {total_duplicates} 张重复照片待清理\n")
        
        for i, group in enumerate(duplicate_groups, 1):
            report_lines.append(f"--- 重复组 {i} ({len(group)} 张) ---")
            for path in group:
                size = os.path.getsize(path) if os.path.exists(path) else 0
                size_str = self.format_size(size)
                report_lines.append(f"  📄 {os.path.basename(path)} ({size_str})")
            report_lines.append("")
        
        return "\n".join(report_lines)
    
    @staticmethod
    def format_size(size: int) -> str:
        """格式化文件大小"""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024:
                return f"{size:.1f}{unit}"
            size /= 1024
        return f"{size:.1f}TB"
    
    def run(self, directory: str, delete: bool = False, keep: str = "first", dry_run: bool = True):
        """运行去重流程"""
        print(f"\n🚀 开始扫描目录: {directory}")
        
        # 扫描图片
        image_files = self.scan_directory(directory)
        print(f"找到 {len(image_files)} 张图片")
        
        if not image_files:
            print("未找到任何图片文件")
            return
        
        # 计算哈希
        hashes = self.process_images(image_files)
        
        # 查找重复
        print("正在查找重复图片...")
        duplicate_groups = self.find_duplicates(hashes)
        
        if not duplicate_groups:
            print("\n✅ 未发现重复图片！")
            return
        
        # 生成报告
        report = self.generate_report(duplicate_groups)
        print(f"\n{report}")
        
        # 删除重复
        if delete:
            deleted = self.delete_duplicates(duplicate_groups, keep, dry_run)
            print(f"\n{'[模拟]' if dry_run else ''}已处理 {deleted} 张重复照片")
        else:
            print("\n💡 使用 --delete 参数实际删除重复图片")


def main():
    parser = argparse.ArgumentParser(
        description="🤖 AI 智能清理重复照片 - 使用感知哈希算法检测相似图片",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例用法:
  python main.py ./photos                    # 扫描 photos 目录
  python main.py ./photos --delete           # 删除重复图片
  python main.py ./photos -t 10             # 设置更严格的相似度阈值
  python main.py ./photos --keep largest     # 保留最大的文件
        """
    )
    
    parser.add_argument("directory", help="要扫描的目录路径")
    parser.add_argument("-t", "--threshold", type=float, default=5.0,
                        help="相似度阈值 (0-100)，越小越严格 (默认: 5.0)")
    parser.add_argument("--delete", action="store_true",
                        help="实际删除重复图片（默认仅模拟）")
    parser.add_argument("--keep", choices=["first", "largest"], default="first",
                        help="保留策略: first=保留最早的, largest=保留最大的 (默认: first)")
    parser.add_argument("--workers", type=int, default=4,
                        help="并行处理的线程数 (默认: 4)")
    
    args = parser.parse_args()
    
    if not os.path.isdir(args.directory):
        print(f"错误: 目录不存在: {args.directory}")
        sys.exit(1)
    
    deduplicator = PhotoDeduplicator(similarity_threshold=args.threshold)
    deduplicator.run(args.directory, delete=args.delete, keep=args.keep)


if __name__ == "__main__":
    main()
