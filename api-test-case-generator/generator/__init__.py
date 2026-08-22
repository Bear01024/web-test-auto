"""接口功能测试用例生成器。"""

from .cases import generate_cases
from .parser import load_document

__all__ = ["generate_cases", "load_document"]
