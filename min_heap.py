"""최소 힙.

완전 이진 트리를 배열 하나로 표현한다.
인덱스 i 의 두 자식은 2i+1 과 2i+2, 부모는 (i-1)//2 다.
자식을 가리키는 참조를 따로 두지 않고 산술만으로 오르내릴 수 있어서,
트리를 쓰면서도 메모리는 배열 하나뿐이다.
우선순위가 가장 작은 쌍은 언제나 0번 자리에 있다.
"""


class MinHeap:
    """(우선순위, 값) 쌍을 담고 가장 작은 우선순위를 먼저 내어 주는 힙."""

    def __init__(self):
        # 칸마다 (우선순위, 값) 쌍. 끝에 붙이기와 끝에서 떼기만 쓴다.
        self._items = []

    def __len__(self):
        return len(self._items)

    def is_empty(self):
        return len(self._items) == 0

    def _swap(self, a, b):
        self._items[a], self._items[b] = self._items[b], self._items[a]

    # ------------------------------------------------------------------
    # 힙 성질 회복
    # ------------------------------------------------------------------
    def _sift_up(self, index):
        """부모보다 작으면 부모와 자리를 바꾸며 위로 올라간다.

        한 번 올라갈 때마다 깊이가 1 줄어드니 최대 log n 번이다.
        """
        while index > 0:
            parent = (index - 1) // 2
            if self._items[parent][0] <= self._items[index][0]:
                break
            self._swap(parent, index)
            index = parent

    def _sift_down(self, index):
        """두 자식 중 작은 쪽보다 크면 그쪽과 자리를 바꾸며 내려간다.

        더 큰 자식과 바꾸면 바꾼 자리에서 다시 힙 성질이 깨지므로
        반드시 '작은 쪽' 과 바꿔야 한다.
        """
        size = len(self._items)
        while True:
            left = index * 2 + 1
            right = left + 1
            smallest = index
            if left < size and self._items[left][0] < self._items[smallest][0]:
                smallest = left
            if right < size and self._items[right][0] < self._items[smallest][0]:
                smallest = right
            if smallest == index:
                break
            self._swap(index, smallest)
            index = smallest

    # ------------------------------------------------------------------
    # 삽입과 추출
    # ------------------------------------------------------------------
    def push(self, priority, value):
        """쌍을 넣는다. 배열 맨 끝에 붙인 뒤 제자리까지 끌어올린다. O(log n).

        끝에 붙이는 것은 완전 이진 트리의 마지막 줄 오른쪽에 잎을 다는 것과 같다.
        """
        self._items.append((priority, value))
        self._sift_up(len(self._items) - 1)

    def peek(self):
        """우선순위가 가장 작은 쌍을 보기만 한다. 비었으면 None. O(1)."""
        if len(self._items) == 0:
            return None
        return self._items[0]

    def to_level_order(self):
        """저장 배열을 앞에서부터 그대로 돌려준다.

        이 배열 순서가 곧 완전 이진 트리를 위에서 아래로, 왼쪽에서 오른쪽으로
        읽은 순서(레벨 순회)다. 힙이 트리를 배열로 표현한 것임을 밖에서
        확인할 수 있도록 열어 두었다 (bonus/binary_tree.py 에서 쓴다).
        """
        copied = []
        for i in range(len(self._items)):
            copied.append(self._items[i])
        return copied

    def pop(self):
        """우선순위가 가장 작은 쌍을 꺼낸다. 비었으면 None. O(log n).

        뿌리를 바로 빼면 트리가 두 조각 난다. 그래서 맨 끝 쌍을 뿌리 자리로
        옮겨 모양을 먼저 완전 이진 트리로 되돌린 다음, 그 쌍을 아래로 내려보낸다.
        """
        if len(self._items) == 0:
            return None
        smallest = self._items[0]
        last = self._items.pop()
        if len(self._items) > 0:
            self._items[0] = last
            self._sift_down(0)
        return smallest
