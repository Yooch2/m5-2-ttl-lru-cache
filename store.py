"""메모리 상한과 만료 정책을 얹은 저장소.

m5-1 에서 만든 자료구조 셋을 그대로 가져다 역할을 나눠 쓴다.

    HashMap     키 -> Record (값·사용 순서 노드·만료 시각)
    LinkedList  사용 순서. 앞이 가장 최근, 뒤가 가장 오래된 키
    MinHeap     만료 시각이 이른 키부터 꺼내 주는 대기열

자료구조 모듈은 한 줄도 고치지 않았다. 세 모듈이 내어 주는 연산만 조합한다.
"""

import math
import time

from hash_map import HashMap
from linked_list import LinkedList
from min_heap import MinHeap


# 비울 키를 고르는 기준. 흐름은 같고 고르는 방법만 다르다.
POLICY_LRU = "lru"  # 가장 오래 쓰지 않은 키
POLICY_LFU = "lfu"  # 가장 적게 쓴 키

# 만료 힙을 다시 쌓는 기준. 이보다 적게 쌓였으면 그냥 둔다.
COMPACT_MIN_ITEMS = 16
# 저장된 키 수의 몇 배를 넘으면 다시 쌓을지.
COMPACT_RATIO = 2


def byte_size(text):
    """문자열을 UTF-8 로 인코딩했을 때의 바이트 수.

    사용량은 이 값만 더해서 센다. 한글은 글자당 3바이트라서
    len() 과 다르고, 미션이 정한 기준도 글자 수가 아니라 바이트 수다.
    """
    return len(text.encode("utf-8"))


class Record:
    """키 하나에 딸린 값, 사용 순서 노드, 만료 시각을 한 덩어리로 묶은 것.

    해시맵에는 값이 아니라 이 Record 를 넣는다. 사용 순서 노드를 값 옆에
    들고 있어야 키를 찾은 그 자리에서 노드를 맨 앞으로 옮길 수 있다.
    노드를 따로 찾아다니면 연결 리스트를 훑어야 해서 O(1) 이 깨진다.
    """

    def __init__(self, value, node, expire_at=None):
        self.value = value
        self.node = node  # 사용 순서 리스트의 노드. 노드의 값은 키 문자열이다
        self.expire_at = expire_at  # time.monotonic() 기준 만료 시각. 없으면 None
        self.hits = 1  # 쓰인 횟수. 저장된 것도 한 번 쓴 것으로 센다 (LFU 에서 쓴다)


class Store:
    """키와 값을 담고 사용량을 세는 저장소."""

    def __init__(self):
        self._map = HashMap()
        self._order = LinkedList()  # 사용 순서: 앞이 최근, 뒤가 가장 오래됨
        self._expires = MinHeap()  # (만료 시각, 키)
        self._used_memory = 0
        self._maxmemory = 0  # 0 은 무제한
        self._evicted_keys = 0  # 상한 때문에 비운 키 수. 만료로 지운 키는 세지 않는다
        self._now = time.monotonic()  # 지금 처리 중인 명령의 기준 시각
        self._policy = POLICY_LRU

    # ------------------------------------------------------------------
    # 상태 조회
    # ------------------------------------------------------------------
    def __len__(self):
        return len(self._map)

    @property
    def used_memory(self):
        """저장된 키와 값의 UTF-8 바이트 합.

        꺼낼 때마다 전부 더하면 키 수에 비례해 느려지므로, 저장·갱신·삭제
        때마다 차이만큼 더하고 빼서 들고 있는다.
        """
        return self._used_memory

    @property
    def maxmemory(self):
        """메모리 상한. 0 이면 무제한."""
        return self._maxmemory

    @property
    def evicted_keys(self):
        """상한을 지키려고 비운 키의 누적 수."""
        return self._evicted_keys

    def set_maxmemory(self, limit):
        """상한을 바꾼다. 줄인 상한을 이미 넘고 있으면 그 자리에서 비운다."""
        self._maxmemory = limit
        self._evict_until_within_limit()

    @property
    def policy(self):
        """비울 키를 고르는 기준."""
        return self._policy

    def set_policy(self, policy):
        """기준을 바꾼다. 아는 기준이면 True.

        이미 저장된 데이터는 건드리지 않는다. 바꾼 기준은 다음 비우기부터
        적용된다. 사용 횟수는 기준과 무관하게 늘 세고 있으므로, 중간에
        LFU 로 바꿔도 그때까지의 횟수가 그대로 쓰인다.
        """
        if policy != POLICY_LRU and policy != POLICY_LFU:
            return False
        self._policy = policy
        return True

    def hits_of(self, key):
        """그 키가 쓰인 횟수. 두 기준이 무엇을 다르게 고르는지 볼 때 쓴다."""
        record = self._map.get(key)
        if record is None:
            return 0
        return record.hits

    @property
    def expire_queue_size(self):
        """만료 힙에 쌓여 있는 항목 수. 낡은 항목이 정리되는지 밖에서 확인할 때 쓴다."""
        return len(self._expires)

    def recent_keys(self):
        """사용 순서를 최근 쓴 것부터 늘어놓는다. 비우기 대상을 눈으로 볼 때 쓴다."""
        return self._order.forward()

    # ------------------------------------------------------------------
    # 사용 순서
    # ------------------------------------------------------------------
    def _touch(self, record):
        """이 키를 방금 쓴 것으로 표시한다. O(1).

        Record 가 자기 노드를 들고 있으므로 연결 리스트를 훑지 않고
        그 노드를 바로 맨 앞으로 옮긴다. 노드를 새로 만들지 않고 같은
        노드를 떼었다 다시 꽂는 방식이라 Record 의 참조도 그대로 쓸 수 있다.
        """
        self._order.move_to_front(record.node)
        record.hits += 1

    # ------------------------------------------------------------------
    # 만료
    # ------------------------------------------------------------------
    def begin_command(self):
        """명령 하나를 처리하기 직전에 부른다. 기준 시각을 고정하고 만료분을 비운다.

        시각을 한 번만 재어 명령이 끝날 때까지 쓰는 이유는, 정리할 때와
        남은 시간을 셀 때 서로 다른 시각을 쓰면 방금 살려 둔 키의 남은
        시간이 0 이나 음수로 나올 수 있기 때문이다. 한 명령은 한 시점에
        일어난 것으로 본다.
        """
        self._now = time.monotonic()
        self._purge_expired()

    def _purge_expired(self):
        """만료 시각이 지난 키를 비운다.

        최소 힙의 맨 위가 가장 이른 만료 시각이다. 맨 위가 아직 안 지났으면
        나머지는 그보다 늦으므로 더 볼 것이 없다. 그래서 맨 위만 보면서
        지난 것이 없을 때까지 꺼내면 만료된 키가 남김없이 사라진다.
        꺼낸 개수에만 비례하므로, 만료된 키가 없을 때는 맨 위를 한 번
        들여다보는 것으로 끝난다.
        """
        while True:
            top = self._expires.peek()
            if top is None or top[0] > self._now:
                break
            expire_at, key = self._expires.pop()
            record = self._map.get(key)
            if record is None or record.expire_at != expire_at:
                # 낡은 항목이다. 만료 시간을 다시 걸었거나, 값을 덮어써서
                # 만료가 풀렸거나, 키가 이미 지워진 경우다. 힙에서 옛 항목을
                # 찾아 지우는 대신 꺼낼 때 현재 만료 시각과 맞춰 보고 버린다.
                # 이 대조가 없으면 지난 만료 정보가 멀쩡한 키를 지워 버린다.
                continue
            self._order.remove(record.node)
            self._forget(key, record)

    def expire(self, key, seconds):
        """키에 만료 시간을 건다. 걸었으면 True, 키가 없으면 False.

        seconds 가 0 이하면 즉시 만료로 보고 그 자리에서 지운다. 이 삭제는
        상한 때문에 비운 것이 아니므로 제거 수에 세지 않는다.
        """
        record = self._map.get(key)
        if record is None:
            return False
        if seconds <= 0:
            self.delete(key)
            return True
        record.expire_at = self._now + seconds
        self._expires.push(record.expire_at, key)
        self._compact_expires_if_needed()
        return True

    def ttl(self, key):
        """남은 만료 시간(초). 만료 시간이 없으면 -1, 키가 없으면 -2.

        남은 시간은 올림한다. 5초를 건 직후라도 명령을 주고받는 사이에
        시간이 조금 흘러 4.99초가 되는데, 올림하면 다시 5 가 된다.
        """
        record = self._map.get(key)
        if record is None:
            return -2
        if record.expire_at is None:
            return -1
        return math.ceil(record.expire_at - self._now)

    def _compact_expires_if_needed(self):
        """낡은 항목이 너무 쌓였으면 만료 힙을 살아 있는 것만으로 다시 쌓는다.

        맨 위 확인만으로는 '언젠가 맨 위에 올라올' 낡은 항목이 그때까지
        힙에 남는다. 만료 시간을 거듭 걸면 한 키에 수천 개가 쌓이기도 한다
        (같은 키에 EXPIRE 를 2000번 걸면 살아 있는 정보는 1건인데 힙은 2000칸).
        만료된 키가 없으면 정리도 일어나지 않으므로 저절로 줄지 않는다.

        그래서 힙 크기가 저장된 키 수의 두 배를 넘으면 다시 쌓는다.
        만료 정보를 가진 키는 많아야 저장된 키 수만큼이므로, 두 배를
        넘었다는 것은 절반 넘게 낡은 항목이라는 뜻이다. 판정은 길이 비교
        뿐이라 O(1) 이고, 다시 쌓는 O(n log n) 은 힙이 두 배로 불어날 때만
        치르므로 EXPIRE 한 번당 비용으로 나누면 거의 늘지 않는다.
        키가 적을 때 자잘하게 다시 쌓지 않도록 최소 칸 수를 함께 둔다.
        """
        if len(self._expires) <= COMPACT_MIN_ITEMS:
            return
        if len(self._expires) <= len(self._map) * COMPACT_RATIO:
            return
        fresh = MinHeap()
        for key in self._map.keys():
            record = self._map.get(key)
            if record.expire_at is not None:
                fresh.push(record.expire_at, key)
        self._expires = fresh

    # ------------------------------------------------------------------
    # 비우기
    # ------------------------------------------------------------------
    def _forget(self, key, record):
        """해시맵에서 키를 지우고 그 키와 값이 차지하던 사용량을 되돌린다.

        사용 순서 기록에서 떼는 일은 부르는 쪽이 한다. 지울 노드를 이미
        들고 있는 경우(remove)와 맨 뒤에서 뽑아낸 경우(pop_back)가 있어서,
        어느 쪽을 거쳐 왔는지는 부르는 쪽만 안다.
        """
        self._map.delete(key)
        self._used_memory -= byte_size(key) + byte_size(record.value)

    def _least_frequent_key(self, protected):
        """가장 적게 쓴 키. 고를 것이 없으면 None.

        횟수가 같으면 더 오래 쓰지 않은 쪽을 고른다. 사용 순서 리스트를
        뒤에서부터(오래된 것부터) 훑으면서 '지금까지보다 적은' 경우에만
        바꾸므로, 같은 횟수끼리는 먼저 만난 오래된 키가 남는다.
        저장된 키를 전부 보아야 해서 O(n) 이다. 맨 뒤 하나만 보면 되는
        LRU 의 O(1) 과 갈리는 지점이고, 이 기준을 택할 때의 대가다.

        protected 로 넘어온 키는 건너뛴다. 방금 저장한 키는 쓴 횟수가 1 이라
        언제나 최소가 되어서, 그냥 두면 저장하자마자 자기 자신을 비운다.
        LRU 는 방금 쓴 키가 사용 순서 맨 앞이라 맨 뒤에서 고르는 동안
        자연히 마지막까지 밀리므로 이런 보호가 필요 없다.
        """
        chosen = None
        fewest = 0
        for key in self._order.backward():
            if key == protected:
                continue
            hits = self._map.get(key).hits
            if chosen is None or hits < fewest:
                chosen = key
                fewest = hits
        return chosen

    def _evict_one(self, protected):
        """비울 키 하나를 고르고 비운다. 비울 키가 없으면 False.

        고르는 방법만 기준에 따라 갈리고, 지우고 사용량을 되돌리고 제거 수를
        세는 뒷부분은 두 기준이 똑같이 거쳐 간다.
        LRU 는 사용 순서 리스트의 맨 뒤가 곧 답이라 떼어 내는 것으로 고르기가
        끝난다(O(1)). LFU 는 전부 훑어 고른 뒤 그 노드를 떼어 낸다(O(n)).
        """
        if self._policy == POLICY_LFU:
            key = self._least_frequent_key(protected)
            if key is None:
                return False
            record = self._map.get(key)
            self._order.remove(record.node)
        else:
            key = self._order.pop_back()
            if key is None:
                return False
            record = self._map.get(key)
        self._forget(key, record)
        self._evicted_keys += 1
        return True

    def _evict_until_within_limit(self, protected=None):
        """사용량이 상한 이하로 내려갈 때까지 비운다. 상한이 0 이면 아무것도 하지 않는다.

        protected 는 지금 저장 중이라 비우면 안 되는 키다. 상한을 바꿔서
        비울 때처럼 저장과 무관한 호출에서는 넘기지 않는다.
        """
        while self._maxmemory > 0 and self._used_memory > self._maxmemory:
            if not self._evict_one(protected):
                break

    # ------------------------------------------------------------------
    # 저장과 조회
    # ------------------------------------------------------------------
    def set(self, key, value):
        """키에 값을 저장한다. 저장했으면 True.

        키와 값 한 쌍이 상한보다 크면 아무것도 바꾸지 않고 False 를 돌려준다.
        비우기로는 해결되지 않는 경우여서다. 저장된 키를 전부 비워도
        이 쌍 하나가 상한을 넘으므로, 다른 키만 애꿎게 날아간다.
        검사를 맨 앞에서 하기 때문에 기존 키를 갱신하다 실패하더라도
        값·사용 순서·사용량이 하나도 건드려지지 않는다.
        """
        if self._maxmemory > 0 and byte_size(key) + byte_size(value) > self._maxmemory:
            return False
        record = self._map.get(key)
        if record is not None:
            # 값만 갈아 끼운다. 키 바이트는 그대로이므로 값의 차이만 반영한다.
            self._used_memory += byte_size(value) - byte_size(record.value)
            record.value = value
            # 값을 덮어쓰면 걸어 둔 만료 시간이 풀린다. 힙에 남은 옛 항목은
            # 그대로 두고, 꺼낼 때 record.expire_at 이 None 인 것을 보고 버린다.
            record.expire_at = None
            self._touch(record)
            self._evict_until_within_limit(key)
            return True
        node = self._order.push_front(key)
        self._map.set(key, Record(value, node))
        self._used_memory += byte_size(key) + byte_size(value)
        self._evict_until_within_limit(key)
        return True

    def get(self, key):
        """키에 저장된 값. 없으면 None. 찾았으면 사용 순서를 갱신한다."""
        record = self._map.get(key)
        if record is None:
            return None
        self._touch(record)
        return record.value

    def delete(self, key):
        """키를 지운다. 지웠으면 True, 없던 키면 False.

        데이터와 사용 순서 기록을 함께 지워야 한다. 한쪽만 지우면
        연결 리스트에 지워진 키가 남아 나중에 그 키를 비우려 든다.
        """
        record = self._map.get(key)
        if record is None:
            return False
        self._order.remove(record.node)
        self._forget(key, record)
        return True

    def contains(self, key):
        """키가 저장돼 있으면 True."""
        return self._map.contains(key)

    def keys(self):
        """저장된 모든 키."""
        return self._map.keys()
