"""보너스 과제: 같은 키 묶음을 두 기준으로 비워 보고 결과를 견준다.

비우기 흐름은 하나뿐이고 비울 키를 고르는 기준만 바꾼다.
LRU 는 '마지막으로 쓴 때', LFU 는 '쓴 횟수' 를 본다.
두 기준이 갈리는 자리를 보려고, 자주 쓰지만 최근에는 안 쓴 키를 하나 심어 둔다.
"""

from store import POLICY_LFU, POLICY_LRU, Store

LIMIT = 24  # 키 하나당 6바이트짜리 쌍이 네 개 들어가는 크기
PAIRS = [("key-a", "v"), ("key-b", "v"), ("key-c", "v"), ("key-d", "v")]
EXTRA = ("key-e", "v")


def build(policy):
    """같은 손놀림을 두 기준에 똑같이 먹인다.

    key-a 만 여러 번 조회한 뒤 나머지를 한 번씩 조회한다. 그러면 key-a 는
    가장 많이 쓴 키이면서 가장 오래전에 쓴 키가 된다.
    """
    store = Store()
    store.begin_command()
    store.set_maxmemory(LIMIT)
    store.set_policy(policy)

    for key, value in PAIRS:
        store.begin_command()
        store.set(key, value)

    for _ in range(5):
        store.begin_command()
        store.get("key-a")

    for key, _ in PAIRS[1:]:
        store.begin_command()
        store.get(key)

    return store


def describe(store):
    store.begin_command()
    hits = []
    for key, _ in PAIRS:
        hits.append(f"{key}={store.hits_of(key)}")
    print(f"  쓴 횟수      {' '.join(hits)}")
    print(f"  사용 순서    {store.recent_keys()}  (앞이 최근)")


def main():
    print(f"상한 {LIMIT}, 키 4개를 채운 뒤 {EXTRA[0]} 를 더 넣어 비우기를 일으킨다.")
    print()

    results = []
    for policy in [POLICY_LRU, POLICY_LFU]:
        store = build(policy)
        print(f"[{policy}] 비우기 직전")
        describe(store)

        store.begin_command()
        store.set(*EXTRA)

        gone = []
        for key, _ in PAIRS:
            if not store.contains(key):
                gone.append(key)
        print(f"  -> 비운 키    {gone}")
        print(f"  -> 남은 키    {sorted(store.keys())}")
        print(f"  -> 사용량 {store.used_memory} / 제거 수 {store.evicted_keys}")
        print()
        results.append((policy, gone))

    print("두 기준이 고른 키")
    for policy, gone in results:
        print(f"  {policy}: {gone}")
    if results[0][1] != results[1][1]:
        print("  같은 키 묶음, 같은 상한인데 남는 데이터가 달라진다.")
    else:
        print("  이번 묶음에서는 두 기준이 같은 키를 골랐다.")


if __name__ == "__main__":
    main()
