"""해시맵 (체이닝 방식).

키를 숫자로 바꿔 버킷 번호를 얻고, 같은 번호에 떨어진 키들은
그 버킷에 매달린 이중 연결 리스트에 줄줄이 이어 붙인다.
파이썬 내장 hash() 와 dict 는 쓰지 않고 해시 함수부터 직접 만들었다.
"""

from linked_list import LinkedList

# FNV-1a 32비트 상수. 둘 다 이 알고리즘이 정한 값이다.
FNV_OFFSET_BASIS_32 = 2166136261
FNV_PRIME_32 = 16777619
MASK_32 = 0xFFFFFFFF

INITIAL_CAPACITY = 8
# 이 값을 넘어서면 버킷을 두 배로 넓힌다. 넘지 '않으면' 그대로 둔다.
LOAD_FACTOR_LIMIT = 0.75


def fnv1a_32(text):
    """문자열을 32비트 정수로 바꾼다 (FNV-1a).

    바이트를 하나씩 보면서 XOR 로 섞은 뒤 소수를 곱한다.
    XOR 을 먼저 하는 이유는 들어온 바이트가 곧바로 하위 비트에 닿게
    하려는 것이고, 곱셈은 그 차이를 상위 비트까지 퍼뜨린다.
    마스크로 32비트를 유지해 값이 무한정 커지지 않게 했다.
    """
    h = FNV_OFFSET_BASIS_32
    for byte in text.encode("utf-8"):
        h ^= byte
        h = (h * FNV_PRIME_32) & MASK_32
    return h


class Entry:
    """체인의 노드 하나에 실려 다니는 키-값 쌍."""

    def __init__(self, key, value):
        self.key = key
        self.value = value


class HashMap:
    """키로 값을 넣고 꺼내는 해시맵. 충돌은 체이닝으로 푼다."""

    def __init__(self, capacity=INITIAL_CAPACITY):
        self._buckets = self._new_buckets(capacity)
        self._size = 0

    @staticmethod
    def _new_buckets(capacity):
        """빈 버킷 배열을 만든다. 칸마다 체인용 연결 리스트를 하나씩 둔다.

        미리 깔아 두면 저장할 때마다 "이 칸에 체인이 있나" 를 묻지 않아도 된다.
        """
        buckets = [None] * capacity
        for i in range(capacity):
            buckets[i] = LinkedList()
        return buckets

    # ------------------------------------------------------------------
    # 상태 조회
    # ------------------------------------------------------------------
    def __len__(self):
        return self._size

    @property
    def capacity(self):
        """버킷 개수."""
        return len(self._buckets)

    @property
    def load_factor(self):
        """저장된 키 수 ÷ 버킷 수. 버킷을 넓힐지 판단하는 기준."""
        return self._size / len(self._buckets)

    def bucket_index(self, key):
        """키가 떨어지는 버킷 번호. 충돌을 눈으로 확인할 때 쓴다."""
        return fnv1a_32(key) % len(self._buckets)

    def bucket_length(self, key):
        """그 키가 속한 버킷의 체인 길이.

        충돌이 실제로 한 버킷에 쌓였는지 밖에서 확인하려고 열어 두었다.
        조회 한 번에 키를 몇 개나 비교하게 되는지가 이 값이다.
        """
        return len(self._buckets[self.bucket_index(key)])

    # ------------------------------------------------------------------
    # 체인 탐색
    # ------------------------------------------------------------------
    @staticmethod
    def _find_in_chain(chain, key):
        """체인을 처음부터 훑어 키가 같은 노드를 찾는다. 없으면 None.

        in·index·count 를 쓰지 않고 노드를 하나씩 지나며 키를 직접 비교한다.
        체인 길이만큼 걸리므로, 체인이 짧게 유지되는 것이 성능의 전부다.
        """
        for node in chain.nodes():
            if node.value.key == key:
                return node
        return None

    def _find_node(self, key):
        return self._find_in_chain(self._buckets[self.bucket_index(key)], key)

    # ------------------------------------------------------------------
    # 저장과 조회
    # ------------------------------------------------------------------
    def set(self, key, value):
        """키에 값을 저장한다. 같은 키면 값만 갈아 끼우고 키 개수는 그대로 둔다."""
        chain = self._buckets[self.bucket_index(key)]
        node = self._find_in_chain(chain, key)
        if node is not None:
            node.value.value = value
            return
        # 새 키는 체인 맨 앞에 넣는다. 방금 넣은 키를 다시 찾을 때 가장 빨리 걸린다.
        chain.push_front(Entry(key, value))
        self._size += 1
        # 확장 여부는 저장을 끝낸 뒤에 따진다.
        if self.load_factor > LOAD_FACTOR_LIMIT:
            self._resize(len(self._buckets) * 2)

    def _resize(self, new_capacity):
        """버킷 배열을 새로 만들고 저장된 키를 전부 다시 배치한다.

        버킷 번호가 '해시 % 버킷 수' 라서, 버킷 수가 바뀌면 같은 키라도
        번호가 달라진다. 옛 배열을 통째로 옮겨 붙일 수 없고 키마다 번호를
        다시 구해야 하는 이유가 이것이다.
        옛 배열의 모든 칸을 끝까지 훑어 새 배열에 다 옮긴 다음에야
        배열을 갈아 끼우므로 도중에 값이 사라질 자리가 없다.
        Entry 객체를 그대로 옮기기 때문에 값을 복사하지도 않는다.
        키 수에 비례하는 O(n) 연산이고, 이때 한 번 느려진다.
        """
        old_buckets = self._buckets
        new_buckets = self._new_buckets(new_capacity)
        for i in range(len(old_buckets)):
            for node in old_buckets[i].nodes():
                entry = node.value
                new_buckets[fnv1a_32(entry.key) % new_capacity].push_front(entry)
        self._buckets = new_buckets

    def get(self, key):
        """키에 저장된 값. 없으면 None."""
        node = self._find_node(key)
        if node is None:
            return None
        return node.value.value

    def delete(self, key):
        """키를 지운다. 지웠으면 True, 없던 키면 False.

        노드를 찾아 둔 뒤 떼어내는 일 자체는 O(1)이다. 체인을 훑는 시간이
        전부라서 삭제 비용은 조회 비용과 같다.
        """
        chain = self._buckets[self.bucket_index(key)]
        node = self._find_in_chain(chain, key)
        if node is None:
            return False
        chain.remove(node)
        self._size -= 1
        return True

    def contains(self, key):
        """키가 저장돼 있으면 True."""
        return self._find_node(key) is not None

    def keys(self):
        """저장된 모든 키를 모아 돌려준다.

        어느 버킷에 무엇이 들었는지 따로 적어 두지 않으므로 전 버킷을 훑는다.
        그래서 버킷 수와 키 수를 둘 다 타는 O(버킷 수 + 키 수) 연산이다.
        """
        collected = []
        for i in range(len(self._buckets)):
            for node in self._buckets[i].nodes():
                collected.append(node.value.key)
        return collected
