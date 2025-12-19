# share_manager.py
import threading
from typing import Optional


# ====== 协议版本 / 配置信息 ======
PROTO_VERSION: int = 3          # 根据你抓到的 packet 里 serverVersion 来
CLIENT_VERSION: str = "1.0.0"   # 如果有需要可以放这里

# ====== DH 私钥 ======
# 必须和你构造 CONNECT 包时 clientKey 使用的私钥对应（32 字节）
# 这里先填你逆向出来的真实私钥（bytes）
DH_PRIVATE_KEY_BYTES: bytes = bytes.fromhex(
    "00112233445566778899aabbccddeeff00112233445566778899aabbccddeeff"
)
# ↑ 示例，记得换成你自己的

# ====== 会话级 AES 状态（由 CONNACK 推导） ======
aes_key: Optional[str] = None   # 16 字符，等价 JS v.shared().aesKey
aes_iv: Optional[str] = None    # 16 字符，等价 JS v.shared().aesIV
aes_ready: bool = False


# ====== WS心跳配置 ======
ping_time: int = 0               # 上次发送 PING 的时间戳（ms）
ping_retry_count: int = 0        # 已经重试次数
ping_max_retry_count: int = 3    # 最大重试次数，按你给的 3
heart_timer = None               # 心跳定时器（threading.Timer）
pong_timer = None                # PONG 超时定时器（可选）

# ====== clientSeq 递增计数 ======
_client_seq_lock = threading.Lock()
_client_seq = 0


def next_client_seq() -> int:
    """生成递增的 clientSeq，线程安全。"""
    global _client_seq
    with _client_seq_lock:
        _client_seq += 1
        return _client_seq
