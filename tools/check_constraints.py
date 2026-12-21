"""미션 7절 제약을 저장소의 모든 파이썬 파일에서 기계적으로 검사한다.

문자열 찾기(grep)로는 주석이나 문자열 안의 글자까지 걸리고, 반대로
`for x in y` 같은 반복과 `x in y` 같은 포함 검사를 구분하지 못한다.
그래서 구문 트리(AST)를 직접 훑는다.

검사하는 것:
  - dict / set 리터럴과 내포, dict() / set() / frozenset() 호출
  - collections 임포트
  - 내장 hash() 호출
  - 포함 검사 연산자 (`in`, `not in`)  ← 반복문의 in 은 걸리지 않는다
  - .index() / .count() 호출

    python3 tools/check_constraints.py
"""

import ast
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BANNED_CALLS = ("dict", "set", "frozenset", "hash")
BANNED_METHODS = ("index", "count")


def matches_any(name, candidates):
    """name 이 candidates 가운데 하나와 같은지 직접 훑어 본다.

    `name in candidates` 로 쓰면 이 도구 자신이 검사하려는 그 포함 검사를
    쓰게 되어, 스스로를 검사했을 때 위반으로 잡힌다. 미션이 요구한
    "직접 구현한 탐색" 이 어떤 모양인지 보이는 자리이기도 하다.
    """
    for candidate in candidates:
        if name == candidate:
            return True
    return False


def collect_files():
    paths = []
    for folder, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d != "__pycache__" and not d.startswith(".")]
        for name in sorted(filenames):
            if name.endswith(".py"):
                paths.append(os.path.join(folder, name))
    return sorted(paths)


def inspect(path):
    """한 파일에서 찾은 위반을 (줄 번호, 무엇) 목록으로 돌려준다."""
    with open(path, encoding="utf-8") as handle:
        tree = ast.parse(handle.read(), filename=path)
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Dict):
            found.append((node.lineno, "dict 리터럴 {}"))
        elif isinstance(node, ast.Set):
            found.append((node.lineno, "set 리터럴"))
        elif isinstance(node, ast.DictComp):
            found.append((node.lineno, "dict 내포"))
        elif isinstance(node, ast.SetComp):
            found.append((node.lineno, "set 내포"))
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            name = getattr(node, "module", None) or ""
            names = [alias.name for alias in node.names]
            if name.startswith("collections") or any(
                n.startswith("collections") for n in names
            ):
                found.append((node.lineno, "collections 임포트"))
        elif isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and matches_any(func.id, BANNED_CALLS):
                found.append((node.lineno, f"{func.id}() 호출"))
            elif isinstance(func, ast.Attribute) and matches_any(
                func.attr, BANNED_METHODS
            ):
                found.append((node.lineno, f".{func.attr}() 호출"))
        elif isinstance(node, ast.Compare):
            for op in node.ops:
                if isinstance(op, ast.In):
                    found.append((node.lineno, "포함 검사 `in`"))
                elif isinstance(op, ast.NotIn):
                    found.append((node.lineno, "포함 검사 `not in`"))
    return found


def main():
    files = collect_files()
    total = 0
    print(f"검사한 파이썬 파일: {len(files)}개")
    for path in files:
        violations = inspect(path)
        relative = os.path.relpath(path, ROOT)
        if len(violations) == 0:
            print(f"  OK   {relative}")
        else:
            total += len(violations)
            print(f"  위반 {relative}")
            for lineno, what in violations:
                print(f"         {lineno}행: {what}")
    print()
    if total == 0:
        print("위반 0건")
        return 0
    print(f"위반 {total}건")
    return 1


if __name__ == "__main__":
    sys.exit(main())
