# 산출물 1 — 상한과 만료가 동작하는 실행 기록

mini-redis 에 메모리 상한과 만료 시간을 더한 뒤 직접 돌려 본 기록이다.
아래 코드 블록은 모두 실제 실행의 표준 출력 원문이고, 손으로 고친 곳은 없다.

- [실행 방법](#실행-방법)
- [1. 상한을 걸고 넘기기 (한 번의 실행)](#1-상한을-걸고-넘기기-한-번의-실행)
  - [1-1. 상한 설정과 비우기](#1-1-상한-설정과-비우기)
  - [1-2. 제거된 키와 유지된 키](#1-2-제거된-키와-유지된-키)
  - [1-3. 한 쌍이 상한보다 클 때 (OOM)](#1-3-한-쌍이-상한보다-클-때-oom)
  - [1-4. 사용량·상한·제거 수 조회](#1-4-사용량상한제거-수-조회)
  - [1-5. 만료 시간의 세 가지 반환](#1-5-만료-시간의-세-가지-반환)
  - [1-6. 덮어쓰기와 만료가 지난 뒤](#1-6-덮어쓰기와-만료가-지난-뒤)
- [2. 조회한 키가 살아남는 다른 실행](#2-조회한-키가-살아남는-다른-실행)
- [3. 미션 요구사항이 어디에 있는지](#3-미션-요구사항이-어디에-있는지)

## 실행 방법

```
$ python3 main.py
```

이 문서의 기록은 아래 대본으로 다시 뽑을 수 있다. 가짜 터미널(pty)에 붙여
입력까지 화면에 남게 했다.

```
$ python3 tools/record_session.py docs/sessions/run.txt
$ python3 tools/record_session.py docs/sessions/run-protected.txt
```

## 1. 상한을 걸고 넘기기 (한 번의 실행)

아래 1-1 부터 1-6 까지는 **끊지 않은 한 번의 실행**이다. 전체 기록은
`docs/sessions/run.log` 에 그대로 있고, 여기서는 보기 좋게 구간을 나눠 옮겼다.

### 1-1. 상한 설정과 비우기

상한을 20바이트로 걸고 키 셋을 넣었다.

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
```

사용량은 키와 값을 UTF-8 로 인코딩한 바이트의 합이다.
`color`+`red` 가 8, `fruit`+`apple` 이 10 이라 둘까지는 18 로 들어간다.
여기에 `city`+`seoul` 9 를 더하면 27 이 되어 상한 20 을 넘으므로,
가장 오래 쓰지 않은 `color` 가 비워졌다. 그래서 `GET color` 가 `(nil)` 이다.

### 1-2. 제거된 키와 유지된 키

비워진 키만이 아니라 남아 있는 키도 함께 확인했다.

```
mini-redis> GET fruit
"apple"
mini-redis> GET city
"seoul"
mini-redis> KEYS
1. "fruit"
2. "city"
mini-redis> DBSIZE
(integer) 2
```

`color` 는 사라졌고 `fruit` 과 `city` 는 값까지 그대로 남아 있다.
`KEYS` 와 `DBSIZE` 에도 남은 두 개만 잡힌다.

### 1-3. 한 쌍이 상한보다 클 때 (OOM)

키와 값을 합쳐 37바이트인 쌍을 상한 20 에 넣어 보았다.

```
mini-redis> SET note this-value-is-longer-than-the-cap
(error) OOM command not allowed when used_memory > 'maxmemory'
mini-redis> GET note
(nil)
```

저장된 키를 전부 비워도 이 쌍 하나가 상한을 넘기 때문에 비우기로는
해결되지 않는다. 그래서 다른 키를 건드리지 않고 거절한다.
`GET note` 가 `(nil)` 인 것으로 저장 자체가 일어나지 않은 것을 확인했다.

### 1-4. 사용량·상한·제거 수 조회

```
mini-redis> INFO memory
used_memory:19
maxmemory:20
evicted_keys:1
```

`used_memory` 19 는 남은 두 키의 바이트 합(10+9)이고, `evicted_keys` 1 은
1-1 에서 비운 `color` 한 개다. OOM 으로 거절된 `note` 는 저장된 적이 없으니
제거 수에 들어가지 않는다.

### 1-5. 만료 시간의 세 가지 반환

```
mini-redis> EXPIRE fruit 5
(integer) 1
mini-redis> TTL fruit
(integer) 5
mini-redis> TTL city
(integer) -1
mini-redis> TTL none
(integer) -2
mini-redis> EXPIRE none 5
(integer) 0
```

`EXPIRE fruit 5` 바로 뒤의 `TTL fruit` 가 5 로 나오는 것은 남은 초를
올림하기 때문이다. 명령을 주고받는 사이에 시간이 조금 흘러 실제 남은 시간은
5초보다 조금 적지만, 올림하면 다시 5 가 된다.
만료를 걸지 않은 `city` 는 `-1`, 없는 키 `none` 은 `-2` 이고,
없는 키에 `EXPIRE` 를 걸면 `(integer) 0` 이다.

### 1-6. 덮어쓰기와 만료가 지난 뒤

`city` 에 60초를 걸어 둔 상태에서 값을 덮어쓰고, `fruit` 에 건 5초가 지나기를
기다린 뒤 조회했다.

```
mini-redis> EXPIRE city 60
(integer) 1
mini-redis> SET city busan
OK
mini-redis> TTL city
(integer) -1
mini-redis> GET fruit
(nil)
mini-redis> TTL fruit
(integer) -2
mini-redis> EXISTS fruit
(integer) 0
mini-redis> DBSIZE
(integer) 1
mini-redis> KEYS
1. "city"
mini-redis> INFO memory
used_memory:9
maxmemory:20
evicted_keys:1
```

값을 덮어쓰면 걸어 둔 만료 시간이 풀리므로 `TTL city` 가 `-1` 이 된다.
5초가 지난 `fruit` 은 `GET` 에 `(nil)`, `TTL` 에 `-2`, `EXISTS` 에 `0` 으로
없는 키와 똑같이 보인다. `DBSIZE` 와 `KEYS` 에서도 빠지고,
`used_memory` 가 19 에서 9 로 줄어 `fruit` 이 쓰던 10바이트가 돌아왔다.
반면 `evicted_keys` 는 1 그대로다. 만료로 사라진 키는 제거 수에 세지 않기 때문이다.

## 2. 조회한 키가 살아남는 다른 실행

1번과 같은 상한에 같은 두 키를 넣되, 이번에는 `color` 를 한 번 조회한 뒤
상한을 넘겼다.

```
mini-redis> CONFIG SET maxmemory 20
OK
mini-redis> SET color red
OK
mini-redis> SET fruit apple
OK
mini-redis> GET color
"red"
mini-redis> SET city seoul
OK
mini-redis> KEYS
1. "color"
2. "city"
mini-redis> GET color
"red"
mini-redis> GET city
"seoul"
mini-redis> GET fruit
(nil)
mini-redis> INFO memory
used_memory:17
maxmemory:20
evicted_keys:1
mini-redis> exit
```

`GET color` 가 `color` 를 가장 최근에 쓴 키로 끌어올렸기 때문에,
이번에는 조회하지 않은 `fruit` 이 밀려났다.
같은 키를 같은 순서로 넣어도 중간에 무엇을 읽었느냐에 따라 남는 데이터가 달라진다.

## 3. 미션 요구사항이 어디에 있는지

| 미션이 요구한 것 | 이 문서에서 볼 곳 | 다시 뽑는 명령 |
|---|---|---|
| 사용량·상한·제거 수 조회 | [1-4](#1-4-사용량상한제거-수-조회) | `python3 tools/record_session.py docs/sessions/run.txt` |
| 상한 초과 시 제거된 키 | [1-1](#1-1-상한-설정과-비우기) | 〃 |
| 상한 초과 시 유지된 키 | [1-2](#1-2-제거된-키와-유지된-키) | 〃 |
| 한 쌍이 상한보다 클 때 OOM | [1-3](#1-3-한-쌍이-상한보다-클-때-oom) | 〃 |
| 만료 남은 초 / `-1` / `-2` | [1-5](#1-5-만료-시간의-세-가지-반환) | 〃 |
| 사용량이 상한 이하로 유지됨 | [산출물 2](verification-limit.md) | `python3 check_limit.py` |
| 제거 수와 실제 제거 키 수 일치 | [산출물 2](verification-limit.md) | 〃 |
| 만료된 키 조회 시 `(nil)` | [1-6](#1-6-덮어쓰기와-만료가-지난-뒤) | `python3 tools/record_session.py docs/sessions/run.txt` |
| 덮어쓰면 만료 해제 | [1-6](#1-6-덮어쓰기와-만료가-지난-뒤) | 〃 |
| 만료 키 정리 방식과 그 이유 | [산출물 3](verification-expire.md) | — |
