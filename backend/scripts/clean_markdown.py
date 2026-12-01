"""
Markdown 文件清理脚本（一次性）

清理内容：
1. 移除文件末尾的固定句子（Issue/Pull request 提示）
2. 移除图片引用 ![alt](url)

使用方法：
    python scripts/clean_markdown.py          # 实际执行
    python scripts/clean_markdown.py --dry    # 只统计不修改
"""
import re
import sys
from pathlib import Path

DISHES_DIR = Path(__file__).resolve().parents[1] / "dishes"

FOOTER_PATTERN = re.compile(r"^.*如果您遵循本指南的制作流程.*$\n?", re.MULTILINE)
IMAGE_PATTERN = re.compile(r"!\[[^\]]*\]\([^)]*\)")
MULTI_BLANK = re.compile(r"\n{3,}")


def clean_file(path: Path, dry: bool) -> bool:
    original = path.read_text(encoding="utf-8")
    text = FOOTER_PATTERN.sub("", original)
    text = IMAGE_PATTERN.sub("", text)
    text = MULTI_BLANK.sub("\n\n", text)
    text = text.rstrip() + "\n"

    if text != original:
        if not dry:
            path.write_text(text, encoding="utf-8")
        return True
    return False


def main():
    dry = "--dry" in sys.argv
    files = sorted(DISHES_DIR.rglob("*.md"))
    changed = sum(clean_file(f, dry) for f in files)
    mode = "将修改" if dry else "已修改"
    print(f"✅ 扫描 {len(files)} 个文件，{mode} {changed} 个")


if __name__ == "__main__":
    main()
