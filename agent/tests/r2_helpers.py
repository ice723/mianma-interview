"""第二轮回归测试共用：加载被测仓库索引。"""
from pathlib import Path

from app.index_build import build_index

REPO = Path("/workspace/gitee-push/mianma-interview/data/repos/15/src/zhiqi-kb-pro-main")


def load_repo():
    return build_index(REPO)
