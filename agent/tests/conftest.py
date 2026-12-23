"""测试固定使用 mock 模式，不受终端里残留的 LLM_* 环境变量影响。

这里在导入 app 之前设置环境变量；需要真实模型分支的测试会自己用 monkeypatch 改 settings。
"""
import os

for _name in [k for k in os.environ if k.startswith("LLM_")]:
    os.environ.pop(_name, None)
os.environ["LLM_MODE"] = "mock"
os.environ["LLM_API_KEY"] = ""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
