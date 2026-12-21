"""이중 연결 리스트.

양 끝에 값이 없는 더미 노드(센티넬)를 하나씩 두었다.
그래서 "리스트가 비었나", "지울 노드가 맨 앞인가" 같은 경계 분기가
아예 없어지고, 모든 연산이 참조 네 줄을 바꾸는 것으로 끝난다.
대상 노드를 이미 들고 있다면 삽입·삭제·이동은 전부 O(1)이다.
"""


class Node:
    """값 하나와 양옆 노드를 가리키는 참조를 들고 있는 칸."""

    def __init__(self, value=None):
        self.value = value
        self.prev = None
        self.next = None


class LinkedList:
    """머리·꼬리 센티넬 사이에 실제 노드를 늘어놓는 이중 연결 리스트."""

    def __init__(self):
        self._head = Node()  # 센티넬: 값을 담지 않고 자리만 지킨다
        self._tail = Node()
        self._head.next = self._tail
        self._tail.prev = self._head
        self._size = 0

    def __len__(self):
        return self._size

    def is_empty(self):
        return self._size == 0

    # ------------------------------------------------------------------
    # 연결 조작 (모든 삽입·삭제·이동이 이 두 개 위에 올라간다)
    # ------------------------------------------------------------------
    def _link_between(self, node, left, right):
        """node 를 left 와 right 사이에 끼워 넣는다."""
        node.prev = left
        node.next = right
        left.next = node
        right.prev = node

    def _unlink(self, node):
        """node 의 양옆을 서로 직접 잇는다. node 는 아직 양옆을 가리킨 채다."""
        node.prev.next = node.next
        node.next.prev = node.prev

    # ------------------------------------------------------------------
    # 삽입
    # ------------------------------------------------------------------
    def push_front(self, value):
        """맨 앞에 값을 넣고 만들어진 노드를 돌려준다. O(1)."""
        node = Node(value)
        self._link_between(node, self._head, self._head.next)
        self._size += 1
        return node

    def push_back(self, value):
        """맨 뒤에 값을 넣고 만들어진 노드를 돌려준다. O(1)."""
        node = Node(value)
        self._link_between(node, self._tail.prev, self._tail)
        self._size += 1
        return node

    # ------------------------------------------------------------------
    # 삭제
    # ------------------------------------------------------------------
    def remove(self, node):
        """노드를 떼어내고 그 값을 돌려준다. 위치와 무관하게 O(1)."""
        self._unlink(node)
        node.prev = None
        node.next = None
        self._size -= 1
        return node.value

    def pop_front(self):
        """맨 앞 값을 꺼낸다. 비어 있으면 None."""
        if self._size == 0:
            return None
        return self.remove(self._head.next)

    def pop_back(self):
        """맨 뒤 값을 꺼낸다. 비어 있으면 None."""
        if self._size == 0:
            return None
        return self.remove(self._tail.prev)

    # ------------------------------------------------------------------
    # 이동
    # ------------------------------------------------------------------
    def move_to_front(self, node):
        """노드를 맨 앞으로 옮긴다. O(1).

        remove 뒤 push_front 를 부르면 노드가 새로 만들어져,
        호출한 쪽이 들고 있던 참조가 끊긴다. 그래서 값을 옮기지 않고
        같은 노드를 떼었다가 머리 뒤에 다시 꽂는다. 크기는 그대로다.
        """
        if node is self._head.next:
            return node
        self._unlink(node)
        self._link_between(node, self._head, self._head.next)
        return node

    # ------------------------------------------------------------------
    # 순회
    # ------------------------------------------------------------------
    def forward(self):
        """머리에서 꼬리 방향으로 값을 모아 돌려준다. O(n)."""
        values = []
        node = self._head.next
        while node is not self._tail:
            values.append(node.value)
            node = node.next
        return values

    def backward(self):
        """꼬리에서 머리 방향으로 값을 모아 돌려준다. O(n)."""
        values = []
        node = self._tail.prev
        while node is not self._head:
            values.append(node.value)
            node = node.prev
        return values

    def nodes(self):
        """머리부터 노드를 하나씩 내어 준다. 해시맵의 체인 탐색에 쓴다.

        다음 노드를 미리 들고 있어서, 순회 도중 지금 노드를 지워도
        남은 순회가 끊기지 않는다.
        """
        node = self._head.next
        while node is not self._tail:
            following = node.next
            yield node
            node = following
