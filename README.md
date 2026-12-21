# m5-2 — 저장소가 오래된 데이터를 알아서 비우게 만들기

[m5-1 에서 만든 mini-redis](https://github.com/Yooch2/m5-1-mini-redis) 에
**메모리 상한(LRU 비우기)** 과 **만료 시간(TTL)** 을 더했다.
자료구조 3종은 m5-1 에서 만든 것을 그대로 가져왔고, 그 위에 정책만 얹었다.
파이썬 표준 라이브러리만 쓴다.

## 어디에 무엇이 있는지

| 물어볼 만한 것 | 설명 위치 | 직접 확인하는 법 |
|---|---|---|
| 상한을 넘으면 무슨 일이 일어나는가 | [산출물 1 의 1-1](docs/run.md#1-1-상한-설정과-비우기) | `python3 main.py` 로 `CONFIG SET maxmemory 20` 뒤 키 셋 저장 |
| 사용량·상한·제거 수는 어떻게 보는가 | [산출물 1 의 1-4](docs/run.md#1-4-사용량상한제거-수-조회) | `INFO memory` |
| 한 쌍이 상한보다 크면 | [산출물 1 의 1-3](docs/run.md#1-3-한-쌍이-상한보다-클-때-oom) | 상한보다 긴 값을 `SET` |
| 사용량이 정말 상한 이하로 유지되는가 | [산출물 2](docs/verification-limit.md) | `python3 check_limit.py` |
| 제거 수가 실제 제거 키 수와 같은가 | [산출물 2 의 3절](docs/verification-limit.md#3-제거-수가-실제-제거-키-수와-같은지) | 〃 |
| 만료된 키를 언제 어떻게 지우는가 | [산출물 3 의 4절](docs/verification-expire.md#4-만료된-키를-언제-어떻게-정리하는가) | — |
| 만료가 다른 명령에 어떻게 보이는가 | [산출물 3 의 3절](docs/verification-expire.md#3-만료된-키를-명령어마다-어떻게-보는가) | `python3 tools/record_session.py docs/sessions/expire-boundary.txt` |
| 낡은 만료 정보가 멀쩡한 키를 지우지 않는가 | [산출물 3 의 5절](docs/verification-expire.md#5-낡은-만료-정보가-멀쩡한-키를-지우지-않는지) | `python3 tools/record_session.py docs/sessions/expire-stale.txt` |
| 사용 순서 갱신이 왜 O(1) 인가 | [아래 설계 요약](#설계-요약) · [산출물 3 의 7절](docs/verification-expire.md#7-자료구조-모듈-수정-여부) | `store.py` 의 `_touch` |
| 보너스로 만든 다른 기준은 | [아래 보너스 과제](#보너스-과제-1가지) | `python3 check_policy.py` |

## 실행 방법

```
$ python3 main.py
mini-redis> CONFIG SET maxmemory 20
OK
mini-redis> SET color red
OK
mini-redis> GET color
"red"
mini-redis> exit
```

`exit` 또는 `quit`, Ctrl-D 로 끝난다. 파이썬 3.10 이상이면 되고 설치할 것은 없다.

확인한 환경은 macOS (Darwin 27.2) 의 Python 3.14.8 · 3.12.14 이고,
양쪽 다 테스트 56개가 통과한다. 손에 3.10·3.11 이 없어 그 둘은 확인하지 못했다.
참고로 3.9.6 에서도 통과하는데, 3.10 부터 들어온 문법을 쓴 곳이 없어서다.

## 명령어

m5-1 에서 만든 여섯 종에 네 종을 더했다. 명령 이름은 대소문자를 가리지 않는다.

| 명령어 | 하는 일 | 반환 |
|---|---|---|
| `SET key value` | 저장. 이미 있으면 덮어쓰고 **만료가 풀린다** | `OK` 또는 OOM 오류 |
| `GET key` | 조회. 성공하면 사용 순서가 갱신된다 | `"값"` 또는 `(nil)` |
| `DEL key` | 삭제 | `(integer) 1` / `0` |
| `EXISTS key` | 있는지 확인 | `(integer) 1` / `0` |
| `DBSIZE` | 키 개수 | `(integer) n` |
| `KEYS` | 전체 키 | 번호 붙인 목록 또는 `(empty array)` |
| `EXPIRE key seconds` | 만료 시간을 건다. `0` 이하면 즉시 만료 | `(integer) 1` / `0` |
| `TTL key` | 남은 초(올림) | 남은 초 / `-1`(만료 없음) / `-2`(키 없음) |
| `CONFIG SET maxmemory bytes` | 상한 설정. `0` 은 무제한 | `OK` 또는 오류 |
| `INFO memory` | 사용량·상한·제거 수 | 세 줄 |

보너스로 `CONFIG SET maxmemory-policy lru|lfu` 를 더 받는다.

## 파일 구조

```
.
|-- main.py              진입점. 명령 파싱과 반환 형식
|-- store.py             상한·만료·사용 순서 정책 (m5-2 에서 새로 쓴 것)
|-- linked_list.py       m5-1 에서 가져옴 (수정 없음)
|-- hash_map.py          m5-1 에서 가져옴 (수정 없음)
|-- min_heap.py          m5-1 에서 가져옴 (수정 없음)
|-- check_limit.py       상한 유지 확인용 (산출물 아님)
|-- check_policy.py      두 비우기 기준 비교용 (산출물 아님)
|-- test_mini_redis.py   회귀 테스트 56개
|-- tools/
|   |-- check_constraints.py   금지 문법 전수 검사
|   `-- record_session.py      실행 기록을 뽑는 도구
`-- docs/
    |-- run.md                   산출물 1 — 실행 기록
    |-- verification-limit.md    산출물 2 — 상한 유지 확인
    |-- verification-expire.md   산출물 3 — 만료·경계 규칙 확인
    `-- sessions/                기록을 다시 뽑는 대본과 그 출력
```

미션이 정한 대로 **진입점은 `main.py` 하나**다. 정책은 `store.py` 로 뺐지만
새 진입점을 만들지 않았다.

## 설계 요약

**세 자료구조가 맡은 일**

```
HashMap     키 -> Record(값, 사용 순서 노드, 만료 시각, 쓴 횟수)
LinkedList  사용 순서. 앞이 가장 최근, 뒤가 가장 오래된 키
MinHeap     (만료 시각, 키). 맨 위가 가장 이른 만료
```

**사용 순서 갱신이 O(1) 인 이유** — 해시맵의 값 자리에 값만 넣지 않고
**연결 리스트의 노드를 함께 넣었다**. 키로 찾은 그 자리에서 노드를 들고 있으니
리스트를 훑지 않고 바로 맨 앞으로 옮길 수 있다. 노드를 새로 만들지 않고
같은 노드를 떼었다 다시 꽂는 `move_to_front` 라서 들고 있던 참조도 그대로 쓴다.

**만료를 최소 힙으로 관리하는 이유** — 맨 위가 가장 이른 만료 시각이므로,
맨 위가 안 지났으면 나머지도 안 지났다. "지금 지난 것이 있는가"를 맨 앞 하나로
답할 수 있어서, 만료된 키가 없을 때는 들여다보는 것만으로 끝난다.

**낡은 만료 정보** — 만료를 다시 걸거나 값을 덮어쓰거나 키를 지우면 힙에 옛 항목이
남는다. 힙에서 찾아 지우지 않고, **꺼낼 때 해시맵의 현재 만료 시각과 맞춰 보고
같을 때만** 지운다. 자세한 이유는
[산출물 3 의 4-4](docs/verification-expire.md#4-4-낡은-만료-정보를-지우지-않고-버리는-이유).

## 미션 요구사항이 어디에 있는지

| 미션이 요구한 것 | 구현 위치 | 확인할 곳 |
|---|---|---|
| 상한 설정·조회 (`CONFIG SET` / `INFO memory`) | `main.py` 의 `CONFIG`·`INFO` 분기 | [산출물 1 의 1-4](docs/run.md#1-4-사용량상한제거-수-조회) |
| 음수·비정수 거부 | `main.py` 의 `parse_limit` | `test_rejects_negative_and_non_integer` |
| 사용량 = 키·값 UTF-8 바이트 합 | `store.py` 의 `byte_size`, `used_memory` | `UsedMemoryTest` |
| 상한 초과 시 LRU 비우기 | `store.py` 의 `_evict_until_within_limit` | [산출물 2](docs/verification-limit.md) |
| 제거 수 누적 (만료 제외) | `store.py` 의 `_evict_one` | [산출물 2 의 3절](docs/verification-limit.md#3-제거-수가-실제-제거-키-수와-같은지) |
| OOM 오류와 원래 값 유지 | `store.py` 의 `Store.set` 첫 검사 | [산출물 1 의 1-3](docs/run.md#1-3-한-쌍이-상한보다-클-때-oom) |
| 사용 순서 갱신 O(1) | `store.py` 의 `_touch` | [위 설계 요약](#설계-요약) |
| `EXPIRE` / `TTL` 반환 규약 | `store.py` 의 `expire`, `ttl` | [산출물 1 의 1-5](docs/run.md#1-5-만료-시간의-세-가지-반환) |
| 남은 초 올림 | `ttl` 의 `math.ceil` | `test_ttl_rounds_up` |
| 모든 명령 전 힙 맨 위 확인 | `store.py` 의 `begin_command` | [산출물 3 의 4-2](docs/verification-expire.md#4-2-왜-맨-위만-봐도-되는가) |
| 낡은 만료 정보로 오삭제 안 됨 | `_purge_expired` 의 만료 시각 대조 | [산출물 3 의 5절](docs/verification-expire.md#5-낡은-만료-정보가-멀쩡한-키를-지우지-않는지) |
| 정리 시점·방식과 그 이유 | — | [산출물 3 의 4절](docs/verification-expire.md#4-만료된-키를-언제-어떻게-정리하는가) |
| 명령어별 경계 규칙 표 | `main.py` 전체 + `begin_command` | [산출물 3 의 3절](docs/verification-expire.md#3-만료된-키를-명령어마다-어떻게-보는가) |
| 덮어쓰면 만료 해제 | `Store.set` 의 `expire_at = None` | [산출물 3 의 2절](docs/verification-expire.md#2-값을-덮어쓰면-만료가-풀린다) |
| 모듈 수정 없음 | — | [산출물 3 의 7절](docs/verification-expire.md#7-자료구조-모듈-수정-여부) |

## 보너스 과제 1가지

| 미션이 요구한 것 | 구현 위치 | 확인 명령 |
|---|---|---|
| 다른 기준으로 비울 대상 고르기 | `store.py` 의 `_least_frequent_key` | `python3 check_policy.py` |
| 비우기 흐름은 그대로, 기준만 변경 | `store.py` 의 `_evict_one` | 〃 |
| 두 기준이 무엇을 다르게 비우는지 비교 | [아래 비교](#같은-키-묶음에-두-기준을-먹여-보면) | 〃 |
| 어느 쪽이 나은지 / 바꾼 기준의 한계 | [아래 한계](#어느-쪽이-나은가--바꾼-기준의-한계) | — |

### 보너스 1 — 사용 빈도 기준(LFU)

> 배움 포인트: *"오래 쓰지 않은 순서 대신 다른 기준으로 비울 대상을 고르는 정책을
> 하나 더 만든다. 요구사항 2 에서 만든 비우기 흐름을 그대로 사용하고 비울 대상을
> 고르는 기준만 변경한다."* (미션 5절)

`CONFIG SET maxmemory-policy lfu` 로 기준을 바꾼다. 기본값은 `lru` 다.

**흐름을 그대로 쓴다는 것**은 `_evict_one` 에서 갈리는 부분이 "누구를 고르는가"
한 군데뿐이라는 뜻이다. 고른 뒤에 지우고, 사용량을 되돌리고, 제거 수를 세고,
상한 이하가 될 때까지 되풀이하는 부분은 두 기준이 똑같이 거쳐 간다.

```python
if self._policy == POLICY_LFU:
    key = self._least_frequent_key(protected)   # 전부 훑어 고른다 O(n)
    ...
    self._order.remove(record.node)
else:
    key = self._order.pop_back()                # 맨 뒤가 곧 답이다 O(1)
    ...
self._forget(key, record)      # 여기서부터는 두 기준이 같다
self._evicted_keys += 1
```

쓴 횟수는 기준과 상관없이 늘 센다(`Record.hits`, `_touch` 에서 증가).
그래서 도중에 `lfu` 로 바꿔도 그때까지의 횟수가 그대로 쓰인다.

#### 같은 키 묶음에 두 기준을 먹여 보면

`key-a` 만 여러 번 조회한 뒤 나머지를 한 번씩 조회했다.
그러면 `key-a` 는 **가장 많이 쓴 키이면서 동시에 가장 오래전에 쓴 키**가 된다.
두 기준이 정반대로 갈리는 자리다.

```
$ python3 check_policy.py
상한 24, 키 4개를 채운 뒤 key-e 를 더 넣어 비우기를 일으킨다.

[lru] 비우기 직전
  쓴 횟수      key-a=6 key-b=2 key-c=2 key-d=2
  사용 순서    ['key-d', 'key-c', 'key-b', 'key-a']  (앞이 최근)
  -> 비운 키    ['key-a']
  -> 남은 키    ['key-b', 'key-c', 'key-d', 'key-e']
  -> 사용량 24 / 제거 수 1

[lfu] 비우기 직전
  쓴 횟수      key-a=6 key-b=2 key-c=2 key-d=2
  사용 순서    ['key-d', 'key-c', 'key-b', 'key-a']  (앞이 최근)
  -> 비운 키    ['key-b']
  -> 남은 키    ['key-a', 'key-c', 'key-d', 'key-e']
  -> 사용량 24 / 제거 수 1

두 기준이 고른 키
  lru: ['key-a']
  lfu: ['key-b']
  같은 키 묶음, 같은 상한인데 남는 데이터가 달라진다.
```

같은 상한에 같은 키를 같은 순서로 넣고 같은 조회를 했는데 **남는 데이터가 다르다.**
LRU 는 쓴 지 가장 오래된 `key-a` 를 비웠고, LFU 는 적게 쓴 것 중 가장 오래된
`key-b` 를 비웠다. LFU 쪽에서는 자주 쓰이는 `key-a` 가 살아남는다.

#### 어느 쪽이 나은가 / 바꾼 기준의 한계

- **LRU 가 나은 때**: 최근에 쓴 것을 곧 다시 쓰는 경우. 로그인 세션이나 방금 연
  대화방처럼 "지금 쓰는 것" 위주로 몰리는 데이터가 여기에 맞는다.
  무엇보다 **고르는 비용이 O(1)** 이라 상한을 자주 넘겨도 싸다.
- **LFU 가 나은 때**: 전체 기간에 걸쳐 꾸준히 읽히는 데이터가 섞여 있는 경우.
  한 번씩 훑고 지나가는 요청(배치 작업처럼) 때문에 자주 쓰이던 키가 밀려나는
  일을 막는다. 위 실험의 `key-a` 가 그 경우다.
- **바꾼 기준의 한계 — 고르는 비용이 O(n) 이다.** 쓴 횟수가 가장 적은 키를
  찾으려면 저장된 키를 전부 보아야 한다. 횟수별로 묶어 두는 자료구조를 따로
  두면 줄일 수 있지만, 그러면 "비우기 흐름은 그대로 두고 기준만 바꾼다" 는
  이번 보너스의 조건을 넘어선다.
- **또 하나의 한계 — 쓴 횟수가 줄지 않는다.** 옛날에 한 번 크게 쓰이고 그 뒤로
  아무도 안 찾는 키가 높은 횟수를 그대로 들고 영영 남는다(cache pollution).
  실제 Redis 는 이것 때문에 횟수를 시간에 따라 깎지만, 여기서는 넣지 않았다.
- **직접 겪은 함정**: 처음 구현에서 LFU 가 **방금 저장한 키를 자기 저장 때문에
  도로 비웠다.** 새 키는 쓴 횟수가 1 이라 언제나 최소이기 때문이다.
  LRU 는 새 키가 사용 순서 맨 앞이라 맨 뒤에서 고르는 동안 자연히 마지막까지
  밀려서 이 문제가 없다. 저장 중인 키를 `protected` 로 넘겨 건너뛰게 고쳤고,
  `test_does_not_evict_the_key_being_stored` 로 묶어 두었다.

## 확인한 것

```
$ python3 -m unittest test_mini_redis
Ran 56 tests in 1.119s

OK

$ python3 tools/check_constraints.py
검사한 파이썬 파일: 10개
...
위반 0건
```

- **회귀 테스트 56개** — 사용량 집계, 비우기 순서, OOM, 만료 반환 규약,
  경계 규칙 표 아홉 줄, 낡은 만료 정보 여섯 경우, 힙 다시 쌓기, LFU 를 덮는다.
- **금지 문법 전수 검사** — `dict`·`set`·`collections`·내장 `hash()`·포함 검사 `in`·
  `.index()`·`.count()` 를 구문 트리로 훑는다. 문자열 찾기로는 주석 속 글자까지
  걸리고 `for x in y` 와 `x in y` 를 구분하지 못해서 AST 로 본다.
- **외부 의존 0** — `time`, `math`, `unittest`, `ast`, `os`, `sys` 만 쓴다.
- **방어를 꺼 보고 확인** — 낡은 만료 대조·OOM 선검사·사용 순서 갱신을 하나씩
  꺼서 각각 어떤 테스트가 깨지는지 확인했다
  ([산출물 3 의 6절](docs/verification-expire.md#6-방어를-꺼-보고-확인한-것)).

## 미션이 고르라고 한 것들에 대한 선택

| 고를 것 | 고른 것 | 이유 |
|---|---|---|
| 만료 키 정리 시점·방식 | 명령 직전 맨 위 확인 + 꺼낼 때 대조 + 힙 다시 쌓기 | [산출물 3 의 4절](docs/verification-expire.md#4-만료된-키를-언제-어떻게-정리하는가) |
| 상한을 넘긴 순간 처리 | 저장을 먼저 하고 그 다음 비운다 | 명령이 끝난 시점의 사용량이 언제나 상한 이하가 된다 |
| 기준 시각 | 명령마다 한 번만 잰다 | 정리와 `TTL` 이 다른 시각을 쓰면 남은 시간이 0 이하로 나온다 |
| `CONFIG SET` 의 다른 파라미터 | 미션이 정한 `maxmemory` 와 보너스의 `maxmemory-policy` 만 | 나머지는 `unknown parameter` 로 거절 |
| `EXPIRE` 의 비정수 인자 | `maxmemory` 와 같은 오류 문구 | 미션에 정해진 것이 없어 Redis 의 문구를 따랐다 |
