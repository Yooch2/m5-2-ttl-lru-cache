"""m5-2 에서 더한 기능의 회귀 테스트.

표준 unittest 만 쓴다. python3 -m unittest -v test_mini_redis 로 돌린다.

만료 테스트는 대부분 실제로 기다리지 않는다. Store 가 명령마다 기준 시각을
한 번 재어 쓰는 구조라서, 그 시각만 앞으로 옮기고 정리를 부르면 시간이
흐른 것과 같은 상태가 된다(advance). 진짜 time.monotonic() 경로도
한 번은 확인해야 하므로 실제로 기다리는 테스트를 하나 따로 두었다.
"""

import time
import unittest

import main
from store import POLICY_LFU, POLICY_LRU, Store, byte_size


def advance(store, seconds):
    """기다리지 않고 시계를 앞으로 돌린다. 기준 시각만 옮기고 만료분을 비운다."""
    store._now += seconds
    store._purge_expired()


def new_store(maxmemory=0):
    store = Store()
    store.begin_command()
    if maxmemory:
        store.set_maxmemory(maxmemory)
    return store


def run_command(store, line):
    """명령 한 줄을 실제 진입점과 같은 경로로 실행하고 출력 문자열을 돌려준다."""
    return main.execute(store, main.tokenize(line))


class ExistingCommandTest(unittest.TestCase):
    """m5-1 에서 만든 명령 여섯 종이 그대로 도는지."""

    def test_set_get_del_exists(self):
        store = new_store()
        self.assertEqual(run_command(store, "SET color red"), "OK")
        self.assertEqual(run_command(store, "GET color"), '"red"')
        self.assertEqual(run_command(store, "EXISTS color"), "(integer) 1")
        self.assertEqual(run_command(store, "DEL color"), "(integer) 1")
        self.assertEqual(run_command(store, "GET color"), "(nil)")
        self.assertEqual(run_command(store, "DEL color"), "(integer) 0")

    def test_dbsize_and_keys(self):
        store = new_store()
        self.assertEqual(run_command(store, "DBSIZE"), "(integer) 0")
        self.assertEqual(run_command(store, "KEYS"), "(empty array)")
        run_command(store, "SET a 1")
        run_command(store, "SET b 2")
        self.assertEqual(run_command(store, "DBSIZE"), "(integer) 2")
        self.assertEqual(len(run_command(store, "KEYS").split("\n")), 2)

    def test_errors(self):
        store = new_store()
        self.assertEqual(
            run_command(store, "GET"),
            "(error) ERR wrong number of arguments for 'GET' command",
        )
        self.assertEqual(
            run_command(store, "NOPE x"), "(error) ERR unknown command 'NOPE'"
        )

    def test_command_name_is_case_insensitive(self):
        store = new_store()
        self.assertEqual(run_command(store, "set color red"), "OK")
        self.assertEqual(run_command(store, "GeT color"), '"red"')


class UsedMemoryTest(unittest.TestCase):
    """사용량이 키와 값의 UTF-8 바이트 합과 맞는지."""

    def test_new_key_adds_key_and_value_bytes(self):
        store = new_store()
        store.set("color", "red")
        self.assertEqual(store.used_memory, 8)

    def test_overwrite_reflects_difference_only(self):
        store = new_store()
        store.set("color", "red")
        store.set("color", "crimson")
        self.assertEqual(store.used_memory, byte_size("color") + byte_size("crimson"))

    def test_delete_gives_back_memory(self):
        store = new_store()
        store.set("color", "red")
        store.delete("color")
        self.assertEqual(store.used_memory, 0)

    def test_korean_counts_bytes_not_characters(self):
        store = new_store()
        store.set("도시", "서울")
        # 한글은 UTF-8 에서 글자당 3바이트다. 글자 수로 세면 4 가 된다.
        self.assertEqual(store.used_memory, 12)

    def test_expired_key_gives_back_memory(self):
        store = new_store()
        store.set("a", "1")
        store.expire("a", 5)
        advance(store, 6)
        self.assertEqual(store.used_memory, 0)


class MaxMemoryCommandTest(unittest.TestCase):
    """CONFIG SET maxmemory 와 INFO memory 의 반환."""

    def test_set_and_info(self):
        store = new_store()
        self.assertEqual(run_command(store, "CONFIG SET maxmemory 20"), "OK")
        run_command(store, "SET color red")
        self.assertEqual(
            run_command(store, "INFO memory"),
            "used_memory:8\nmaxmemory:20\nevicted_keys:0",
        )

    def test_rejects_negative_and_non_integer(self):
        store = new_store()
        for bad in ["-1", "abc", "20.0", "1e3", ""]:
            self.assertEqual(
                run_command(store, f'CONFIG SET maxmemory "{bad}"'),
                "(error) ERR value is not an integer or out of range",
                msg=f"거부해야 할 값: {bad!r}",
            )

    def test_zero_means_unlimited(self):
        store = new_store(maxmemory=10)
        run_command(store, "CONFIG SET maxmemory 0")
        for i in range(50):
            store.begin_command()
            store.set(f"key{i}", "value")
        self.assertEqual(len(store), 50)
        self.assertEqual(store.evicted_keys, 0)

    def test_lowering_limit_evicts_right_away(self):
        store = new_store()
        for name in ["a", "b", "c"]:
            store.begin_command()
            store.set(name, "11111")
        self.assertEqual(store.used_memory, 18)
        store.begin_command()
        store.set_maxmemory(12)
        self.assertEqual(store.used_memory, 12)
        self.assertEqual(store.evicted_keys, 1)
        self.assertFalse(store.contains("a"))  # 가장 오래된 것부터


class EvictionTest(unittest.TestCase):
    """상한을 넘었을 때 비우는 순서와 제거 수."""

    def test_evicts_least_recently_used(self):
        store = new_store(maxmemory=20)
        for key, value in [("color", "red"), ("fruit", "apple"), ("city", "seoul")]:
            store.begin_command()
            store.set(key, value)
        self.assertFalse(store.contains("color"))  # 가장 오래 쓰지 않은 키
        self.assertTrue(store.contains("fruit"))
        self.assertTrue(store.contains("city"))
        self.assertEqual(store.used_memory, 19)
        self.assertEqual(store.evicted_keys, 1)

    def test_get_protects_a_key_from_eviction(self):
        store = new_store(maxmemory=20)
        store.begin_command()
        store.set("color", "red")
        store.begin_command()
        store.set("fruit", "apple")
        store.begin_command()
        store.get("color")  # 조회가 사용 순서를 끌어올린다
        store.begin_command()
        store.set("city", "seoul")
        self.assertTrue(store.contains("color"))
        self.assertFalse(store.contains("fruit"))  # 이번에는 이쪽이 밀려난다

    def test_used_memory_never_exceeds_limit(self):
        store = new_store(maxmemory=30)
        for i in range(60):
            store.begin_command()
            store.set(f"key{i:03d}", f"value{i:03d}")
            self.assertLessEqual(store.used_memory, 30)

    def test_evicted_count_matches_missing_keys(self):
        store = new_store(maxmemory=30)
        names = [f"key{i:03d}" for i in range(40)]
        for name in names:
            store.begin_command()
            store.set(name, "value")
        missing = 0
        for name in names:
            if not store.contains(name):
                missing += 1
        self.assertEqual(store.evicted_keys, missing)

    def test_expiry_is_not_counted_as_eviction(self):
        store = new_store(maxmemory=100)
        store.set("a", "1")
        store.expire("a", 5)
        advance(store, 6)
        self.assertEqual(store.evicted_keys, 0)
        self.assertEqual(len(store), 0)

    def test_order_updates_do_not_change_size(self):
        store = new_store()
        for name in ["a", "b", "c"]:
            store.begin_command()
            store.set(name, "1")
        for _ in range(10):
            store.begin_command()
            store.get("a")
        self.assertEqual(len(store), 3)
        self.assertEqual(store.recent_keys(), ["a", "c", "b"])


class OomTest(unittest.TestCase):
    """한 쌍이 상한보다 클 때."""

    def test_new_key_bigger_than_limit_is_refused(self):
        store = new_store(maxmemory=20)
        self.assertEqual(
            run_command(store, "SET note this-value-is-longer-than-the-cap"),
            "(error) OOM command not allowed when used_memory > 'maxmemory'",
        )
        self.assertEqual(len(store), 0)

    def test_failed_overwrite_keeps_old_value(self):
        store = new_store(maxmemory=20)
        store.begin_command()
        store.set("color", "red")
        store.begin_command()
        store.set("fruit", "apple")
        before = store.used_memory
        store.begin_command()
        self.assertFalse(store.set("color", "a" * 20))
        self.assertEqual(store.get("color"), "red")
        self.assertEqual(store.used_memory, before)
        self.assertTrue(store.contains("fruit"))  # 엉뚱한 키가 비워지지도 않는다

    def test_pair_exactly_at_limit_is_stored(self):
        store = new_store(maxmemory=8)
        store.begin_command()
        self.assertTrue(store.set("color", "red"))  # 5 + 3 = 8, 초과가 아니다
        self.assertEqual(store.used_memory, 8)

    def test_no_limit_means_no_oom(self):
        store = new_store()
        self.assertTrue(store.set("note", "x" * 10000))


class ExpireCommandTest(unittest.TestCase):
    """EXPIRE 와 TTL 의 반환."""

    def test_expire_returns_one_and_zero(self):
        store = new_store()
        run_command(store, "SET fruit apple")
        self.assertEqual(run_command(store, "EXPIRE fruit 5"), "(integer) 1")
        self.assertEqual(run_command(store, "EXPIRE none 5"), "(integer) 0")

    def test_ttl_three_returns(self):
        store = new_store()
        run_command(store, "SET fruit apple")
        run_command(store, "SET city seoul")
        run_command(store, "EXPIRE fruit 5")
        self.assertEqual(run_command(store, "TTL fruit"), "(integer) 5")
        self.assertEqual(run_command(store, "TTL city"), "(integer) -1")
        self.assertEqual(run_command(store, "TTL none"), "(integer) -2")

    def test_ttl_rounds_up(self):
        store = new_store()
        store.set("a", "1")
        store.expire("a", 5)
        store._now += 0.4  # 0.4초 흐르면 남은 시간은 4.6초
        self.assertEqual(store.ttl("a"), 5)
        store._now += 1.0  # 3.6초 남음
        self.assertEqual(store.ttl("a"), 4)

    def test_non_integer_seconds_is_refused(self):
        store = new_store()
        run_command(store, "SET a 1")
        self.assertEqual(
            run_command(store, "EXPIRE a soon"),
            "(error) ERR value is not an integer or out of range",
        )
        self.assertEqual(run_command(store, "TTL a"), "(integer) -1")

    def test_zero_or_negative_expires_at_once(self):
        store = new_store()
        run_command(store, "SET a 1")
        self.assertEqual(run_command(store, "EXPIRE a 0"), "(integer) 1")
        self.assertEqual(run_command(store, "EXISTS a"), "(integer) 0")
        run_command(store, "SET b 2")
        self.assertEqual(run_command(store, "EXPIRE b -3"), "(integer) 1")
        self.assertEqual(run_command(store, "EXISTS b"), "(integer) 0")
        self.assertEqual(store.evicted_keys, 0)  # 만료지 비우기가 아니다

    def test_zero_on_missing_key_returns_zero(self):
        store = new_store()
        self.assertEqual(run_command(store, "EXPIRE none 0"), "(integer) 0")

    def test_real_clock_expiry(self):
        """실제 time.monotonic() 으로도 만료되는지. 여기서만 실제로 기다린다."""
        store = new_store()
        run_command(store, "SET fruit apple")
        run_command(store, "EXPIRE fruit 1")
        time.sleep(1.1)
        self.assertEqual(run_command(store, "GET fruit"), "(nil)")
        self.assertEqual(run_command(store, "DBSIZE"), "(integer) 0")


class ExpiredKeyBoundaryTest(unittest.TestCase):
    """만료된 키를 명령어마다 어떻게 보는지 (미션 경계 규칙 표)."""

    def setUp(self):
        self.store = new_store()
        run_command(self.store, "SET gone x")
        run_command(self.store, "SET stay y")
        run_command(self.store, "EXPIRE gone 5")
        advance(self.store, 6)

    def test_get_returns_nil(self):
        self.assertEqual(run_command(self.store, "GET gone"), "(nil)")

    def test_del_returns_zero(self):
        self.assertEqual(run_command(self.store, "DEL gone"), "(integer) 0")

    def test_exists_returns_zero(self):
        self.assertEqual(run_command(self.store, "EXISTS gone"), "(integer) 0")

    def test_dbsize_excludes_it(self):
        self.assertEqual(run_command(self.store, "DBSIZE"), "(integer) 1")

    def test_keys_excludes_it(self):
        self.assertEqual(run_command(self.store, "KEYS"), '1. "stay"')

    def test_expire_returns_zero(self):
        self.assertEqual(run_command(self.store, "EXPIRE gone 10"), "(integer) 0")

    def test_ttl_returns_minus_two(self):
        self.assertEqual(run_command(self.store, "TTL gone"), "(integer) -2")

    def test_info_memory_excludes_it(self):
        self.assertEqual(
            run_command(self.store, "INFO memory"),
            "used_memory:5\nmaxmemory:0\nevicted_keys:0",
        )

    def test_set_stores_it_as_a_new_key(self):
        self.assertEqual(run_command(self.store, "SET gone z"), "OK")
        self.assertEqual(run_command(self.store, "GET gone"), '"z"')
        self.assertEqual(run_command(self.store, "TTL gone"), "(integer) -1")


class StaleExpiryTest(unittest.TestCase):
    """낡은 만료 정보가 멀쩡한 키를 지우지 않는지. 이 미션에서 제일 조심한 곳이다."""

    def test_resetting_expiry_does_not_delete_later(self):
        store = new_store()
        store.set("k", "v")
        store.expire("k", 5)
        store.expire("k", 100)  # 힙에 5초짜리 낡은 항목이 남는다
        advance(store, 6)
        self.assertEqual(store.get("k"), "v")
        self.assertEqual(store.ttl("k"), 94)

    def test_overwrite_clears_expiry(self):
        store = new_store()
        run_command(store, "SET city seoul")
        run_command(store, "EXPIRE city 60")
        self.assertEqual(run_command(store, "SET city busan"), "OK")
        self.assertEqual(run_command(store, "TTL city"), "(integer) -1")

    def test_old_entry_does_not_delete_overwritten_key(self):
        store = new_store()
        store.set("k", "v1")
        store.expire("k", 5)
        store.set("k", "v2")  # 만료가 풀린다
        advance(store, 6)
        self.assertEqual(store.get("k"), "v2")

    def test_recreated_key_does_not_inherit_old_expiry(self):
        store = new_store()
        store.set("k", "v1")
        store.expire("k", 5)
        store.delete("k")
        store.set("k", "v2")
        advance(store, 6)
        self.assertEqual(store.get("k"), "v2")
        self.assertEqual(store.ttl("k"), -1)

    def test_deleted_key_stays_deleted(self):
        store = new_store()
        store.set("k", "v")
        store.expire("k", 5)
        store.delete("k")
        advance(store, 6)  # 힙에 남은 항목을 꺼내도 터지지 않아야 한다
        self.assertEqual(store.get("k"), None)
        self.assertEqual(len(store), 0)

    def test_evicted_key_stays_evicted(self):
        store = new_store(maxmemory=20)
        store.begin_command()
        store.set("color", "red")
        store.expire("color", 5)
        store.begin_command()
        store.set("fruit", "apple")
        store.begin_command()
        store.set("city", "seoul")  # color 가 상한 때문에 밀려난다
        self.assertFalse(store.contains("color"))
        advance(store, 6)  # 그 뒤 만료 시각이 지나도 탈이 없어야 한다
        self.assertTrue(store.contains("fruit"))
        self.assertTrue(store.contains("city"))


class ExpireQueueCompactionTest(unittest.TestCase):
    """낡은 항목이 쌓였을 때 만료 힙을 다시 쌓는지."""

    def test_repeated_expire_does_not_grow_queue_forever(self):
        store = new_store()
        store.set("k", "v")
        for i in range(1, 501):
            store.begin_command()
            store.expire("k", 100 + i)
        self.assertEqual(len(store), 1)
        self.assertLessEqual(store.expire_queue_size, 16)
        self.assertEqual(store.ttl("k"), 600)  # 마지막에 건 값은 그대로다

    def test_normal_use_is_not_compacted(self):
        store = new_store()
        for i in range(50):
            store.begin_command()
            store.set(f"key{i}", "v")
            store.expire(f"key{i}", 100)
        self.assertEqual(store.expire_queue_size, 50)

    def test_compaction_keeps_every_live_expiry(self):
        store = new_store()
        for i in range(40):
            store.begin_command()
            store.set(f"key{i}", "v")
            store.expire(f"key{i}", 10 + i)
        for _ in range(200):  # 한 키에만 거듭 걸어 낡은 항목을 쌓는다
            store.begin_command()
            store.expire("key0", 500)
        store.begin_command()
        for i in range(1, 40):
            self.assertEqual(store.ttl(f"key{i}"), 10 + i)
        self.assertEqual(store.ttl("key0"), 500)


class LfuPolicyTest(unittest.TestCase):
    """보너스 과제: 고르는 기준만 LFU 로 바꿨을 때."""

    def test_default_policy_is_lru(self):
        self.assertEqual(new_store().policy, POLICY_LRU)

    def test_policy_command(self):
        store = new_store()
        self.assertEqual(run_command(store, "CONFIG SET maxmemory-policy lfu"), "OK")
        self.assertEqual(store.policy, POLICY_LFU)
        self.assertEqual(run_command(store, "CONFIG SET maxmemory-policy LRU"), "OK")
        self.assertEqual(store.policy, POLICY_LRU)

    def test_unknown_policy_is_refused(self):
        store = new_store()
        self.assertEqual(
            run_command(store, "CONFIG SET maxmemory-policy random"),
            "(error) ERR invalid policy 'random'",
        )
        self.assertEqual(store.policy, POLICY_LRU)

    def test_evicts_least_frequently_used(self):
        store = new_store(maxmemory=18)
        for name in ["a", "b", "c"]:
            store.begin_command()
            store.set(name, "11111")
        store.begin_command()
        store.set_policy(POLICY_LFU)
        for _ in range(3):  # a 를 자주 쓴다. 다만 쓴 지는 오래되게 둔다
            store.begin_command()
            store.get("a")
        store.begin_command()
        store.get("b")
        store.begin_command()
        store.get("c")
        store.begin_command()
        store.set("d", "11111")
        self.assertTrue(store.contains("a"))  # 횟수가 가장 많아 살아남는다
        self.assertFalse(store.contains("b"))  # 적게 쓴 쪽이 밀려난다

    def test_does_not_evict_the_key_being_stored(self):
        """방금 저장한 키는 쓴 횟수가 1 이라 그냥 두면 자기 자신을 비운다."""
        store = new_store(maxmemory=18)
        for name in ["a", "b", "c"]:
            store.begin_command()
            store.set(name, "11111")
            store.begin_command()
            store.get(name)
        store.begin_command()
        store.set_policy(POLICY_LFU)
        store.begin_command()
        store.set("d", "11111")
        self.assertTrue(store.contains("d"))
        self.assertEqual(store.get("d"), "11111")

    def test_ties_fall_back_to_oldest(self):
        store = new_store(maxmemory=18)
        store.begin_command()
        store.set_policy(POLICY_LFU)
        for name in ["a", "b", "c"]:  # 셋 다 쓴 횟수가 1 로 같다
            store.begin_command()
            store.set(name, "11111")
        store.begin_command()
        store.set("d", "11111")
        self.assertFalse(store.contains("a"))  # 같으면 가장 오래된 쪽

    def test_two_policies_pick_different_keys(self):
        """같은 손놀림을 두 기준에 먹이면 남는 데이터가 달라진다."""
        gone = []
        for policy in [POLICY_LRU, POLICY_LFU]:
            store = new_store(maxmemory=24)
            store.begin_command()
            store.set_policy(policy)
            for name in ["key-a", "key-b", "key-c", "key-d"]:
                store.begin_command()
                store.set(name, "v")
            for _ in range(5):
                store.begin_command()
                store.get("key-a")
            for name in ["key-b", "key-c", "key-d"]:
                store.begin_command()
                store.get(name)
            store.begin_command()
            store.set("key-e", "v")
            missing = []
            for name in ["key-a", "key-b", "key-c", "key-d"]:
                if not store.contains(name):
                    missing.append(name)
            gone.append(missing)
        self.assertEqual(gone[0], ["key-a"])  # LRU: 쓴 지 가장 오래된 키
        self.assertEqual(gone[1], ["key-b"])  # LFU: 적게 쓴 키 중 가장 오래된 쪽

    def test_hits_are_counted_regardless_of_policy(self):
        store = new_store()
        store.set("a", "1")  # 저장도 한 번 쓴 것으로 센다
        self.assertEqual(store.hits_of("a"), 1)
        store.begin_command()
        store.get("a")
        self.assertEqual(store.hits_of("a"), 2)
        store.begin_command()
        store.set("a", "2")  # 덮어쓰기도 쓴 것이다
        self.assertEqual(store.hits_of("a"), 3)
        self.assertEqual(store.hits_of("none"), 0)


if __name__ == "__main__":
    unittest.main()
