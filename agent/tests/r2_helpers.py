"""第二轮回归测试共用：加载被测仓库索引。"""
import os
from pathlib import Path

from app.index_build import build_index

_CANDIDATES = [
    Path(os.environ["MIANMA_TEST_REPO"]) if os.environ.get("MIANMA_TEST_REPO") else None,
    Path("/workspace/gitee-push/mianma-interview/data/repos/15/src/zhiqi-kb-pro-main"),
    Path(__file__).resolve().parents[2] / "data" / "fixtures" / "zhiqi-kb-pro",
]


def _repo_root() -> Path:
    for item in _CANDIDATES:
        if item and item.exists():
            return item
    return _CANDIDATES[1]


REPO = _repo_root()


def load_repo():
    return build_index(REPO)
