# 산출물 2 — 상한 유지 확인 기록

메모리 상한을 걸어 두고 일부러 넘치게 저장하면서 두 가지를 확인한 기록이다.

1. 저장할 때마다 사용량이 상한 이하로 유지되는가
2. 제거 수( `evicted_keys` )가 실제로 사라진 키 개수와 같은가

- [확인 방법](#확인-방법)
- [1. 확인 스크립트 실행 결과](#1-확인-스크립트-실행-결과)
- [2. 사용량이 상한을 넘지 않는 이유](#2-사용량이-상한을-넘지-않는-이유)
- [3. 제거 수가 실제 제거 키 수와 같은지](#3-제거-수가-실제-제거-키-수와-같은지)
- [4. 명령행에서 본 같은 확인](#4-명령행에서-본-같은-확인)
- [5. 더 큰 규모에서의 확인](#5-더-큰-규모에서의-확인)
- [6. 이 확인이 무엇을 못 보는가](#6-이-확인이-무엇을-못-보는가)

## 확인 방법

저장소가 스스로 알려 주는 숫자만 믿으면 확인이 되지 않는다.
`evicted_keys` 를 세는 코드가 틀렸다면 그 숫자도 함께 틀리기 때문이다.
그래서 **밖에서 따로 세어 맞춰 보는** 방식으로 확인했다.

- 사용량은 저장할 때마다 읽어 상한과 견준다. 끝난 뒤 한 번만 보는 것으로는
  중간에 넘었다가 돌아온 경우를 놓친다.
- 제거된 키 개수는 저장을 시도한 키를 하나씩 `EXISTS` 로 확인해 직접 센다.
  그 수와 저장소가 센 `evicted_keys` 를 맞춘다.

확인에 쓴 스크립트는 `check_limit.py` 다. 미션 산출물 자체가 아니라
위 두 가지를 확인하려고 쓴 것이다.

```
$ python3 check_limit.py
```

## 1. 확인 스크립트 실행 결과

```
상한 20

저장할 때마다 본 사용량
  SET color red  (쌍 8바이트) -> OK, 사용량 8
  SET fruit apple  (쌍 10바이트) -> OK, 사용량 18
  SET city seoul  (쌍 9바이트) -> OK, 사용량 19
  SET lang python  (쌍 10바이트) -> OK, 사용량 19
  SET os linux  (쌍 7바이트) -> OK, 사용량 17
  SET tool git  (쌍 7바이트) -> OK, 사용량 14
  SET db redis  (쌍 7바이트) -> OK, 사용량 14
  SET web nginx  (쌍 8바이트) -> OK, 사용량 15

저장 시도 8건
남은 키 2건 ['db', 'web']
사라진 키 6건 ['city', 'color', 'fruit', 'lang', 'os', 'tool']
제거 수 6
확인 시점 사용량 15 (상한 20 이하)

상한을 넘긴 시점 0회
제거 수와 사라진 키 수 일치 여부: True
```

## 2. 사용량이 상한을 넘지 않는 이유

저장 시도 여덟 번 모두에서 사용량이 상한 20 이하였다(`상한을 넘긴 시점 0회`).

눈여겨볼 것은 **중간 값이 상한을 넘었다가 돌아오는 것이 아니라는 점**이다.
저장과 비우기가 한 명령 안에서 끝나기 때문에, 명령이 끝난 시점의 사용량은
언제나 상한 이하다. 위 출력에서 사용량이 19 → 19 → 17 → 14 처럼
오르내리는 것은 비우기가 그때마다 일어났기 때문이다.

쌍의 크기가 제각각이라 상한에 딱 맞게 차지 않는다. 예를 들어 사용량 14 에서
8바이트짜리 쌍을 넣으면 22 가 되어 상한을 넘으므로 7바이트짜리 키 하나를
비우고 15 가 된다. 남는 5바이트에 더 넣을 수 있는 쌍이 없어서 생기는 여유다.

## 3. 제거 수가 실제 제거 키 수와 같은지

저장을 시도한 여덟 개 중 둘만 남았고 여섯이 사라졌다. 저장소가 센
`제거 수 6` 과 직접 센 `사라진 키 6건` 이 같다.

이 둘이 어긋날 수 있는 자리가 둘 있는데, 양쪽 다 이번 확인에 들어 있다.

- **OOM 으로 거절된 저장을 제거로 세는 경우**: 거절은 저장이 일어나지 않은
  것이라 제거가 아니다. 위 실행에는 OOM 이 없지만,
  [산출물 1 의 1-4](run.md#1-4-사용량상한제거-수-조회) 에서 OOM 뒤에도
  `evicted_keys` 가 그대로인 것을 확인했다.
- **만료로 사라진 키를 제거로 세는 경우**: 미션이 세지 말라고 정한 것이다.
  [산출물 1 의 1-6](run.md#1-6-덮어쓰기와-만료가-지난-뒤) 에서 키 하나가
  만료로 사라졌는데도 `evicted_keys` 가 1 그대로인 것을 확인했다.

## 4. 명령행에서 본 같은 확인

스크립트가 아니라 프로그램을 직접 두드려서도 같은 것을 확인했다.

```
mini-redis> CONFIG SET maxmemory 20
OK
mini-redis> SET color red
OK
mini-redis> SET fruit apple
OK
mini-redis> SET city seoul
OK
mini-redis> GET color
(nil)
mini-redis> INFO memory
used_memory:19
maxmemory:20
evicted_keys:1
```

`color` 가 비워진 뒤 `used_memory` 19 는 남은 두 키의 바이트 합(10+9)과 맞고,
`evicted_keys` 1 은 사라진 키 한 개와 맞는다.

## 5. 더 큰 규모에서의 확인

여덟 건으로는 우연히 맞았을 수 있어서, 더 많이 넣는 경우를 테스트로 고정했다.

- `test_used_memory_never_exceeds_limit` — 상한 30 에 60건을 저장하면서
  **저장할 때마다** 사용량이 상한 이하인지 확인한다.
- `test_evicted_count_matches_missing_keys` — 상한 30 에 40건을 저장한 뒤
  남지 않은 키를 직접 세어 `evicted_keys` 와 맞춘다.

```
$ python3 -m unittest -v test_mini_redis.EvictionTest
test_evicted_count_matches_missing_keys (test_mini_redis.EvictionTest.test_evicted_count_matches_missing_keys) ... ok
test_evicts_least_recently_used (test_mini_redis.EvictionTest.test_evicts_least_recently_used) ... ok
test_expiry_is_not_counted_as_eviction (test_mini_redis.EvictionTest.test_expiry_is_not_counted_as_eviction) ... ok
test_get_protects_a_key_from_eviction (test_mini_redis.EvictionTest.test_get_protects_a_key_from_eviction) ... ok
test_order_updates_do_not_change_size (test_mini_redis.EvictionTest.test_order_updates_do_not_change_size) ... ok
test_used_memory_never_exceeds_limit (test_mini_redis.EvictionTest.test_used_memory_never_exceeds_limit) ... ok

----------------------------------------------------------------------
Ran 6 tests in 0.001s

OK
```

## 6. 이 확인이 무엇을 못 보는가

솔직하게 적어 둔다.

- **자료구조 자체가 쓰는 메모리는 세지 않는다.** 미션이 키와 값의 바이트만
  세라고 정했기 때문이다. 해시맵의 버킷 배열, 연결 리스트 노드, 만료 힙의
  배열은 실제로 메모리를 쓰지만 `used_memory` 에 들어가지 않는다.
  그래서 이 확인은 "미션이 정한 기준의 사용량" 이 상한 이하임을 보인 것이지,
  프로세스가 쓰는 실제 메모리가 20바이트 이하라는 뜻이 아니다.
- **상한을 지키는 시점은 명령이 끝난 뒤다.** 한 명령 안에서는 저장을 먼저
  하고 그 다음에 비우므로, 그 사이의 순간에는 사용량이 상한을 넘어 있다.
  밖에서 보이는 모든 시점에서 상한 이하라는 뜻으로 읽으면 안 된다.
- 동시에 여러 곳에서 쓰는 경우는 미션 범위 밖이라 확인하지 않았다.
