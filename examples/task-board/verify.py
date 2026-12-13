# -*- coding: utf-8 -*-
"""只读核验：直接对 Base 主网的 SICEscrow 合约发起 eth_call，确认
  · 合约地址上有代码
  · VERSION() 能读到
  · nextTaskId() 读出真实任务数
  · getTask(i) 能解出 11 个字段

不依赖任何第三方库（自带 keccak256 + JSON-RPC）。
"""
import json
import sys
import urllib.request

CONTRACT = "0x6a156bb17046cb941b79ac7691b242163f98a472"
RPCS = [
    "https://mainnet.base.org",
    "https://base.llamarpc.com",
    "https://1rpc.io/base",
]

# ------------------------------------------------------------------ keccak256

RC = [
    0x0000000000000001, 0x0000000000008082, 0x800000000000808A, 0x8000000080008000,
    0x000000000000808B, 0x0000000080000001, 0x8000000080008081, 0x8000000000008009,
    0x000000000000008A, 0x0000000000000088, 0x0000000080008009, 0x000000008000000A,
    0x000000008000808B, 0x800000000000008B, 0x8000000000008089, 0x8000000000008003,
    0x8000000000008002, 0x8000000000000080, 0x000000000000800A, 0x800000008000000A,
    0x8000000080008081, 0x8000000000008080, 0x0000000080000001, 0x8000000080008008,
]
ROT = [
    [0, 36, 3, 41, 18],
    [1, 44, 10, 45, 2],
    [62, 6, 43, 15, 61],
    [28, 55, 25, 21, 56],
    [27, 20, 39, 8, 14],
]
MASK = (1 << 64) - 1


def _rol(x, n):
    n %= 64
    return ((x << n) | (x >> (64 - n))) & MASK if n else x


def keccak_f(state):
    for rnd in range(24):
        c = [state[x][0] ^ state[x][1] ^ state[x][2] ^ state[x][3] ^ state[x][4] for x in range(5)]
        d = [c[(x - 1) % 5] ^ _rol(c[(x + 1) % 5], 1) for x in range(5)]
        for x in range(5):
            for y in range(5):
                state[x][y] ^= d[x]
        b = [[0] * 5 for _ in range(5)]
        for x in range(5):
            for y in range(5):
                b[y][(2 * x + 3 * y) % 5] = _rol(state[x][y], ROT[x][y])
        for x in range(5):
            for y in range(5):
                state[x][y] = b[x][y] ^ ((~b[(x + 1) % 5][y]) & b[(x + 2) % 5][y] & MASK)
        state[0][0] ^= RC[rnd]
    return state


def keccak256(data: bytes) -> bytes:
    rate = 136
    state = [[0] * 5 for _ in range(5)]
    msg = bytearray(data)
    msg.append(0x01)
    while len(msg) % rate != 0:
        msg.append(0x00)
    msg[-1] ^= 0x80
    for off in range(0, len(msg), rate):
        block = msg[off:off + rate]
        for i in range(rate // 8):
            lane = int.from_bytes(block[i * 8:(i + 1) * 8], "little")
            x, y = i % 5, i // 5
            state[x][y] ^= lane
        keccak_f(state)
    out = b""
    for i in range(4):
        x, y = i % 5, i // 5
        out += state[x][y].to_bytes(8, "little")
    return out


def selector(sig: str) -> str:
    return "0x" + keccak256(sig.encode()).hex()[:8]


# ------------------------------------------------------------------ RPC

def rpc_call(method, params):
    last = None
    for url in RPCS:
        try:
            body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
            req = urllib.request.Request(
                url, data=body, headers={"Content-Type": "application/json", "User-Agent": "sic-board-check/1.0"}
            )
            with urllib.request.urlopen(req, timeout=20) as r:
                data = json.loads(r.read())
            if "error" in data:
                raise RuntimeError(data["error"])
            return data["result"], url
        except Exception as e:  # 换下一个公共节点
            last = e
            continue
    raise RuntimeError(f"all RPCs failed: {last}")


def decode_string(result: str) -> str:
    raw = bytes.fromhex(result[2:])
    offset = int.from_bytes(raw[0:32], "big")
    length = int.from_bytes(raw[offset:offset + 32], "big")
    return raw[offset + 32:offset + 32 + length].decode("utf-8", "replace")


STATUS = ["None", "Open", "Assigned", "Submitted", "Disputed", "Accepted", "Refunded", "Resolved", "Cancelled"]


def decode_task(raw: bytes):
    def word(i):
        return raw[i * 32:(i + 1) * 32]

    def addr(i):
        return "0x" + word(i)[12:].hex()

    def u(i, bits=256):
        return int.from_bytes(word(i), "big") & ((1 << bits) - 1)

    def h(i):
        return "0x" + word(i).hex()

    return {
        "poster": addr(0), "worker": addr(1), "amount": u(2), "amount_usdc": u(2) / 1e6,
        "deadline": u(3, 64), "postedAt": u(4, 64), "submittedAt": u(5, 64),
        "feeBps": u(6, 16), "status": STATUS[u(7, 8)], "specHash": h(8),
        "resultHash": h(9), "disputeReasonHash": h(10),
    }


def main():
    print("keccak256('') =", keccak256(b"").hex())
    assert keccak256(b"").hex() == "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470"

    sel_version = selector("VERSION()")
    sel_next = selector("nextTaskId()")
    sel_task = selector("getTask(uint256)")
    print("selectors:", sel_version, sel_next, sel_task)

    code, url = rpc_call("eth_getCode", [CONTRACT, "latest"])
    print("rpc:", url)
    print("contract code size:", (len(code) - 2) // 2, "bytes")
    assert len(code) > 4, "该地址没有代码"

    ver_raw, _ = rpc_call("eth_call", [{"to": CONTRACT, "data": sel_version}, "latest"])
    print("VERSION():", decode_string(ver_raw))

    nxt_raw, _ = rpc_call("eth_call", [{"to": CONTRACT, "data": sel_next}, "latest"])
    next_id = int(nxt_raw, 16)
    print("nextTaskId():", next_id)

    found = 0
    for i in range(1, next_id):
        data = sel_task + format(i, "064x")
        try:
            res, _ = rpc_call("eth_call", [{"to": CONTRACT, "data": data}, "latest"])
        except Exception as e:
            print(f"  task {i}: 读取失败 {e}")
            continue
        t = decode_task(bytes.fromhex(res[2:]))
        found += 1
        print(f"  task {i}: {t['status']:9s} {t['amount_usdc']:>8.3f} USDC  fee={t['feeBps']}bps  "
              f"poster={t['poster'][:10]}…  deadline={t['deadline']}")
    print(f"\n共读到 {found} 个任务（nextTaskId={next_id}，说明存在 {next_id - 1} 个）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
