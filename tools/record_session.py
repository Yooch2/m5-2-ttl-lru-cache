"""가짜 터미널(pty)에 main.py 를 붙여, 입력과 출력이 함께 찍힌 세션 기록을 얻는다.

파이프로 명령을 밀어 넣으면 입력이 화면에 남지 않아 출력만 줄줄이 나온다.
실제로 사람이 친 것처럼 입력까지 보이는 기록을 남기려면 pty 가 필요하다.
입력 에코는 터미널 드라이버가 해 주므로, 여기서는 한 줄 보내고
조용해질 때까지 읽는 것을 반복하기만 한다.

m5-1 에서 쓰던 것에 기다리는 지시를 하나 더했다. 명령 파일에

    #sleep 6

이라고 적으면 그 자리에서 6초를 쉰다. 만료 시간이 지난 뒤의 화면을
같은 실행 안에서 찍으려면 기다리는 구간이 필요한데, 기다리는 일을
저장소 쪽에 시키면 그 명령이 기록에 섞여 버린다. 그래서 명령을 넣어
주는 이쪽에서 쉰다. #sleep 줄 자체는 저장소로 보내지 않는다.

    python3 tools/record_session.py docs/sessions/basic.txt
"""

import os
import pty
import select
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IDLE_SECONDS = 0.2
SLEEP_PREFIX = "#sleep "


def drain(fd):
    """더 나올 것이 없을 때까지 읽는다."""
    chunks = []
    while True:
        readable, _, _ = select.select([fd], [], [], IDLE_SECONDS)
        if len(readable) == 0:
            break
        try:
            data = os.read(fd, 4096)
        except OSError:  # 자식이 끝나면 pty 가 닫힌다
            break
        if len(data) == 0:
            break
        chunks.append(data)
    return b"".join(chunks)


def record(lines):
    master, slave = pty.openpty()
    process = subprocess.Popen(
        [sys.executable, "main.py"],
        cwd=ROOT,
        stdin=slave,
        stdout=slave,
        stderr=slave,
        close_fds=True,
    )
    os.close(slave)

    transcript = bytearray()
    for line in lines:
        transcript += drain(master)
        if line.startswith(SLEEP_PREFIX):
            time.sleep(float(line[len(SLEEP_PREFIX):]))
            continue
        os.write(master, line.encode("utf-8") + b"\n")
        time.sleep(0.05)
    transcript += drain(master)

    process.wait(timeout=5)
    os.close(master)
    return transcript.decode("utf-8").replace("\r\n", "\n")


def main():
    if len(sys.argv) != 2:
        print("사용법: python3 tools/record_session.py <명령 파일>", file=sys.stderr)
        return 1
    with open(sys.argv[1], encoding="utf-8") as handle:
        lines = handle.read().splitlines()
    sys.stdout.write(record(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
