"""测试分类归档功能"""
import sys
from pathlib import Path

# 添加项目根目录到 sys.path
sys.path.insert(0, str(Path(__file__).parent.parent))

from oak.config import OAKConfig
from oak.core.organizer import FileOrganizer

cfg = OAKConfig()
org = FileOrganizer(cfg)

print("=== 扫描 D:\\test_organize ===")
stats = org.scan_and_organize([Path("D:/test_organize")], mode="copy")

print()
print("=== 分类结果 ===")
print(f"扫描: {stats['scanned']} 个文件")
print(f"已分类: {stats['classified']} 个文件")
print(f"错误: {stats['errors']} 个")

print()
print("=== D:\\AG_docs 目录结构 ===")
structure = org.get_folder_structure()
for name, count in structure.items():
    print(f"  {name}/ ({count} 个文件)")
