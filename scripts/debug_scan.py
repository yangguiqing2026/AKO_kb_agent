"""Debug scan command"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

print("Step 1: importing...", flush=True)
from oak.config import OAKConfig
from oak.utils.logging import setup_logging, logger

print("Step 2: loading config...", flush=True)
cfg = OAKConfig.from_yaml(Path(".oakrc.yaml"))

print("Step 3: setup logging...", flush=True)
setup_logging(cfg.logging.level)

print("Step 4: importing pipeline...", flush=True)
from oak.core.pipeline import AutoPipeline

print("Step 5: scanning...", flush=True)
scan_paths = [Path("D:/Downloads")]
exts = {".md", ".txt", ".pdf", ".docx", ".html"}
excludes = {".git", "__pycache__"}

discovered = AutoPipeline._scan_files(
    None, scan_paths, exts, excludes, True
)

print(f"Step 6: found {len(discovered)} files", flush=True)
for f in discovered[:10]:
    print(f"  {f}", flush=True)

print("Done!", flush=True)
