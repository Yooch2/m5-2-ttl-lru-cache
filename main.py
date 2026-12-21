"""mini-redis 진입점.

직접 구현한 자료구조 위에 문자열 명령어를 얹었다.
명령어 처리는 여기에, 저장과 비우기 정책은 store.Store 에 둔다.
파이썬 dict 는 쓰지 않는다.
"""

from store import Store

PROMPT = "mini-redis> "


def tokenize(line):
    """입력 한 줄을 명령어와 인자로 쪼갠다.

    공백으로 나누되 큰따옴표로 감싼 구간은 공백이 있어도 한 덩어리로 묶는다.
    닫는 따옴표가 없으면 줄 끝까지를 한 덩어리로 본다.
    따옴표가 한 번이라도 나온 덩어리는 내용이 비어도 토큰으로 남긴다.
    그래야 SET key "" 가 인자 두 개로 읽힌다.
    """
    tokens = []
    buffer = []
    inside_quotes = False
    saw_quote = False
    for ch in line:
        if ch == '"':
            inside_quotes = not inside_quotes
            saw_quote = True
            continue
        if ch.isspace() and not inside_quotes:
            if len(buffer) > 0 or saw_quote:
                tokens.append("".join(buffer))
                buffer = []
                saw_quote = False
            continue
        buffer.append(ch)
    if len(buffer) > 0 or saw_quote:
        tokens.append("".join(buffer))
    return tokens


def error_unknown(command):
    """지원하지 않는 명령어. 사용자가 친 대소문자를 그대로 되돌려 준다."""
    return f"(error) ERR unknown command '{command}'"


def error_arity(command):
    """인자 개수가 맞지 않는 명령어."""
    return f"(error) ERR wrong number of arguments for '{command}' command"


ERROR_NOT_INTEGER = "(error) ERR value is not an integer or out of range"
ERROR_OOM = "(error) OOM command not allowed when used_memory > 'maxmemory'"


def parse_seconds(text):
    """만료 시간으로 쓸 정수를 읽는다. 정수가 아니면 None.

    0 이하도 그대로 돌려준다. 즉시 만료로 처리해야 하는 값이라서
    상한을 읽는 parse_limit 과 달리 음수를 거르지 않는다.
    """
    try:
        return int(text)
    except ValueError:
        return None


def parse_limit(text):
    """메모리 상한으로 쓸 정수를 읽는다. 정수가 아니거나 음수면 None.

    int() 는 소수점이 붙은 "20.0" 이나 글자가 섞인 값을 모두 거부하므로
    정수 여부 판정을 따로 하지 않아도 된다.
    """
    try:
        value = int(text)
    except ValueError:
        return None
    if value < 0:
        return None
    return value


def execute(store, tokens):
    """명령 하나를 실행하고 화면에 뿌릴 문자열을 돌려준다.

    명령 이름은 대소문자를 가리지 않으려고 위로 맞춰 비교하되,
    오류 문구에는 사용자가 친 원래 글자를 그대로 넣는다.
    """
    typed = tokens[0]
    name = typed.upper()
    args = tokens[1:]

    # 어떤 명령이든 처리 전에 만료된 키부터 비운다. 그래야 만료된 키가
    # 아래 모든 명령에서 "없는 키" 로 똑같이 취급된다.
    store.begin_command()

    if name == "SET":
        if len(args) != 2:
            return error_arity(typed)
        if not store.set(args[0], args[1]):
            return ERROR_OOM
        return "OK"

    if name == "GET":
        if len(args) != 1:
            return error_arity(typed)
        value = store.get(args[0])
        if value is None:
            return "(nil)"
        return f'"{value}"'

    if name == "DEL":
        if len(args) != 1:
            return error_arity(typed)
        removed = store.delete(args[0])
        return f"(integer) {1 if removed else 0}"

    if name == "EXISTS":
        if len(args) != 1:
            return error_arity(typed)
        return f"(integer) {1 if store.contains(args[0]) else 0}"

    if name == "DBSIZE":
        if len(args) != 0:
            return error_arity(typed)
        return f"(integer) {len(store)}"

    if name == "KEYS":
        if len(args) != 0:
            return error_arity(typed)
        keys = store.keys()
        if len(keys) == 0:
            return "(empty array)"
        lines = []
        for i in range(len(keys)):
            lines.append(f'{i + 1}. "{keys[i]}"')
        return "\n".join(lines)

    if name == "EXPIRE":
        if len(args) != 2:
            return error_arity(typed)
        seconds = parse_seconds(args[1])
        if seconds is None:
            return ERROR_NOT_INTEGER
        return f"(integer) {1 if store.expire(args[0], seconds) else 0}"

    if name == "TTL":
        if len(args) != 1:
            return error_arity(typed)
        return f"(integer) {store.ttl(args[0])}"

    if name == "CONFIG":
        if len(args) != 3:
            return error_arity(typed)
        if args[0].upper() != "SET":
            return f"(error) ERR unknown CONFIG subcommand '{args[0]}'"
        parameter = args[1].lower()
        if parameter == "maxmemory":
            limit = parse_limit(args[2])
            if limit is None:
                return ERROR_NOT_INTEGER
            store.set_maxmemory(limit)
            return "OK"
        if parameter == "maxmemory-policy":
            # 보너스 과제. 비울 키를 고르는 기준만 바꾼다.
            if not store.set_policy(args[2].lower()):
                return f"(error) ERR invalid policy '{args[2]}'"
            return "OK"
        return f"(error) ERR unknown parameter '{args[1]}'"

    if name == "INFO":
        if len(args) != 1:
            return error_arity(typed)
        if args[0].lower() != "memory":
            return f"(error) ERR unknown section '{args[0]}'"
        return (
            f"used_memory:{store.used_memory}\n"
            f"maxmemory:{store.maxmemory}\n"
            f"evicted_keys:{store.evicted_keys}"
        )

    return error_unknown(typed)


def run():
    """프롬프트를 띄우고 한 줄씩 받아 실행한다. exit 또는 quit 으로 끝난다."""
    store = Store()
    while True:
        try:
            line = input(PROMPT)
        except (EOFError, KeyboardInterrupt):
            # Ctrl-D 나 Ctrl-C 로 입력이 끊기면 줄을 하나 띄우고 조용히 끝낸다.
            print()
            break
        tokens = tokenize(line)
        if len(tokens) == 0:
            continue
        first = tokens[0].lower()
        if first == "exit" or first == "quit":
            break
        print(execute(store, tokens))


if __name__ == "__main__":
    run()
