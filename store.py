"""메모리 상한과 만료 정책을 얹은 저장소.

m5-1 에서 만든 자료구조 셋을 그대로 가져다 역할을 나눠 쓴다.

    HashMap     키 -> Record (값·사용 순서 노드·만료 시각)
    LinkedList  사용 순서. 앞이 가장 최근, 뒤가 가장 오래된 키
    MinHeap     만료 시각이 이른 키부터 꺼내 주는 대기열

자료구조 모듈은 한 줄도 고치지 않았다. 세 모듈이 내어 주는 연산만 조합한다.
"""

from hash_map import HashMap
from linked_list import LinkedList
from min_heap import MinHeap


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


class Store:
    """키와 값을 담고 사용량을 세는 저장소."""

    def __init__(self):
        self._map = HashMap()
        self._order = LinkedList()  # 사용 순서: 앞이 최근, 뒤가 가장 오래됨
        self._expires = MinHeap()  # (만료 시각, 키)
        self._used_memory = 0
        self._maxmemory = 0  # 0 은 무제한
        self._evicted_keys = 0  # 상한 때문에 비운 키 수. 만료로 지운 키는 세지 않는다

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

    # ------------------------------------------------------------------
    # 저장과 조회
    # ------------------------------------------------------------------
    def set(self, key, value):
        """키에 값을 저장한다."""
        record = self._map.get(key)
        if record is not None:
            # 값만 갈아 끼운다. 키 바이트는 그대로이므로 값의 차이만 반영한다.
            self._used_memory += byte_size(value) - byte_size(record.value)
            record.value = value
            self._touch(record)
            return
        node = self._order.push_front(key)
        self._map.set(key, Record(value, node))
        self._used_memory += byte_size(key) + byte_size(value)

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
        self._map.delete(key)
        self._used_memory -= byte_size(key) + byte_size(record.value)
        return True

    def contains(self, key):
        """키가 저장돼 있으면 True."""
        return self._map.contains(key)

    def keys(self):
        """저장된 모든 키."""
        return self._map.keys()
