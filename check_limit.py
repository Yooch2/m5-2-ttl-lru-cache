"""메모리 상한이 지켜지는지 확인하는 스크립트.

저장소 자체가 아니라 저장소의 동작을 밖에서 확인하려고 쓴 것이다.
상한을 걸어 두고 일부러 넘치게 저장하면서 두 가지를 본다.

    1. 저장할 때마다 사용량이 상한 이하로 유지되는가
    2. 제거 수(evicted_keys)가 실제로 사라진 키 개수와 같은가

2번은 저장소가 세어 준 숫자를 그대로 믿지 않고, 저장을 시도한 키 중
지금 남아 있지 않은 키를 직접 세어 맞춰 본다.
"""

from store import Store, byte_size

LIMIT = 20
PAIRS = [
    ("color", "red"),
    ("fruit", "apple"),
    ("city", "seoul"),
    ("lang", "python"),
    ("os", "linux"),
    ("tool", "git"),
    ("db", "redis"),
    ("web", "nginx"),
]


def main():
    store = Store()
    store.begin_command()
    store.set_maxmemory(LIMIT)

    print(f"상한 {LIMIT}")
    print()
    print("저장할 때마다 본 사용량")
    over_limit = 0
    for key, value in PAIRS:
        store.begin_command()
        stored = store.set(key, value)
        used = store.used_memory
        if used > LIMIT:
            over_limit += 1
        mark = "OK" if stored else "OOM"
        print(
            f"  SET {key} {value}"
            f"  (쌍 {byte_size(key) + byte_size(value)}바이트)"
            f" -> {mark}, 사용량 {used}"
        )

    store.begin_command()
    remaining = store.keys()
    removed = []
    for key, _ in PAIRS:
        if not store.contains(key):
            removed.append(key)

    print()
    print(f"저장 시도 {len(PAIRS)}건")
    print(f"남은 키 {len(remaining)}건 {sorted(remaining)}")
    print(f"사라진 키 {len(removed)}건 {sorted(removed)}")
    print(f"제거 수 {store.evicted_keys}")
    print(f"확인 시점 사용량 {store.used_memory} (상한 {LIMIT} 이하)")
    print()
    print(f"상한을 넘긴 시점 {over_limit}회")
    print(f"제거 수와 사라진 키 수 일치 여부: {store.evicted_keys == len(removed)}")

    # 확인한 내용을 조건으로도 고정해 둔다. 어긋나면 여기서 멈춘다.
    assert over_limit == 0, "저장 도중 사용량이 상한을 넘었다"
    assert store.used_memory <= LIMIT, "끝난 뒤 사용량이 상한을 넘었다"
    assert store.evicted_keys == len(removed), "제거 수가 실제 사라진 키 수와 다르다"


if __name__ == "__main__":
    main()
