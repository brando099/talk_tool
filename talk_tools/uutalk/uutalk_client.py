from __future__ import annotations

import time
import uuid
import json
import base64
from typing import Tuple

from cryptography.hazmat.primitives.asymmetric import x25519
from cryptography.hazmat.primitives import serialization

from talk_tools.config.uutalk_globals import GLOBAL_CONFIG
from talk_tools.core.packet_encoder import PacketEncoder
from talk_tools.core.uutalk_tool import PacketType, SendSetting
from talk_tools.handler.uutalk_on_message import on_packet
from talk_tools.logging import get_logger
from talk_tools.ws import share_manager as sm
from talk_tools.ws.uutalk_ws import WebSocketWrapper
from talk_tools.ws.uutalk_ws_core import (
    send_text_message,
)

logger = get_logger(__name__)
WS_URL = "wss://ws.uuutalk.cc/"


# =====================================================================
# 🧩 1. DH 密钥生成（等价 JS (0,l.TZ)(t)）
# =====================================================================
def generate_dh_keypair() -> Tuple[bytes, bytes]:
    """
    Python 版本的 (0, l.TZ)(t)
    使用 X25519 生成 32 字节公钥/私钥：
    - pub_bytes:  Base64 后作为 CONNECT.clientKey 发给服务器
    - priv_bytes: 存起来用于和 serverKey 做 ECDH 得到共享密钥
    """
    private_key = x25519.X25519PrivateKey.generate()
    public_key = private_key.public_key()

    pub_bytes = public_key.public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    priv_bytes = private_key.private_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PrivateFormat.Raw,
        encryption_algorithm=serialization.NoEncryption(),
    )
    return pub_bytes, priv_bytes


# =====================================================================
# 🧩 2. CONNECT 包构造（等价 JS new C()）
# =====================================================================
def build_connect_packet(client_key_b64: str,
                         uid: str | None = None,
                         token: str | None = None) -> dict:
    """
    构造 CONNECT 握手包（JS: getProto().encode(s)）
    """

    proto_version = 3
    device_flag = 1

    # 传入为主，没有则读取 GLOBAL_CONFIG
    uid = uid or getattr(GLOBAL_CONFIG, "uid", "") or ""
    token = token or getattr(GLOBAL_CONFIG, "token", "") or ""

    # JS: N.create().toString().replace(/-/g,"") + "W"
    device_id = uuid.uuid4().hex + "W"

    packet = {
        "version": proto_version,
        "deviceFlag": device_flag,
        "deviceID": device_id,
        "uid": uid,
        "token": token,
        "clientTimestamp": int(time.time() * 1000),
        "clientKey": client_key_b64,
        "_packetType": 0,
        "packetType": int(PacketType.CONNECT),  # == 1
    }
    logger.info("CONNECT 包内容: %s", packet)
    return packet


# =====================================================================
# 🧩 3. SEND 消息构造（等价 JS: getSendPacketWithOptions）
# =====================================================================
def build_send_packet(msg_body: dict, channel: dict, options: dict | None = None):
    """
    Python 版本的 getSendPacketWithOptions(...)
    """

    # -----------------------
    # options 默认值
    # -----------------------
    if options is None:
        options = {
            "setting": SendSetting(
                receiptEnabled=True,
                topic=False,
                _streamOn=False,
                _streamNo=""
            ),
            "noPersist": False,
            "reddot": True
        }

    setting = options["setting"]

    # SendSetting 是对象，不是 dict
    stream_no = getattr(setting, "_streamNo", "")

    packet = {
        "packetType": int(PacketType.SEND),
        "reddot": True,
        "noPersist": options.get("noPersist", False),
        "setting": setting,
        "clientMsgNo": uuid.uuid4().hex + "3",
        "streamNo": stream_no,
        "clientSeq": sm.next_client_seq(),
        "fromUID": GLOBAL_CONFIG.uid,
        "channelID": channel["channelID"],
        "channelType": channel["channelType"],
        "payload": json.dumps(msg_body).encode("utf-8"),
    }

    return packet


# =====================================================================
# 🧩 4. run_ws_client —— 扫码登录后启动 WS
# =====================================================================
def run_ws_client(uid: str, token: str):
    """
    扫码登录成功后，从 main.py 调用启动 IM WS 连接。
    """

    logger.info("run_ws_client 启动, uid=%s, token=%s", uid, token)

    # 更新全局参数
    GLOBAL_CONFIG.uid = uid
    GLOBAL_CONFIG.token = token

    # 创建 WS
    ws = WebSocketWrapper(
        "wss://ws.uuutalk.cc/",
        # IMPORTANT: this Origin must match the working handshake (curl)
        origin="https://web.uuutalk.co",
        headers=[
            "User-Agent: Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:146.0) Gecko/20100101 Firefox/146.0",
            "Accept: */*",
            "Accept-Language: zh-CN,zh;q=0.8,zh-TW;q=0.7,zh-HK;q=0.5,en-US;q=0.3,en;q=0.2",
            # websocket-client will typically manage extensions; keep for parity
            "Sec-WebSocket-Extensions: permessage-deflate",
            "Pragma: no-cache",
            "Cache-Control: no-cache",
            # NOTE: Do NOT set Sec-WebSocket-Key / Version / Upgrade / Connection here.
            # websocket-client will generate/manage those automatically.
        ],
        # cookie: only set this if you have a real cookie from the working browser session
        cookie=None,
        subprotocols=None,
        enable_trace=True,
        sslopt={"cert_reqs": 0},
    )

    # 设置连接参数
    ws.reconnect_interval = 3
    ws.ping_interval = 20

    # ---------------------------------
    # onopen：连接成功 → 发 CONNECT 握手包
    # ---------------------------------
    def handle_open():
        logger.info("已连接服务器，准备发送 CONNECT 握手包...")

        try:
            # 1) 生成 DH 密钥对（X25519）
            pub_bytes, priv_bytes = generate_dh_keypair()

            # 保存 DH 私钥，CONNACK 时 derive AES 需要用
            sm.DH_PRIVATE_KEY_BYTES = priv_bytes
            logger.debug("DH 私钥 hex=%s", priv_bytes.hex())

            # 2) 公钥 base64
            client_key_b64 = base64.b64encode(pub_bytes).decode("ascii")
            logger.debug("clientKey(base64)=%s", client_key_b64)

            # 3) 构造 CONNECT 包
            connect_packet = build_connect_packet(client_key_b64, uid=uid, token=token)
            logger.info("CONNECT 包内容: %s", connect_packet)

            # 4) encode → send
            encoder = PacketEncoder()
            raw_bytes = encoder.encode(connect_packet)
            logger.info("CONNECT 字节长度: %s", len(raw_bytes))

            ws.send(raw_bytes)

        except Exception as e:
            logger.exception("发送握手包失败: %s", e)

    # 回调注册
    ws.onopen(handle_open)
    ws.onmessage(lambda msg: on_packet(msg, ws))  # 解包 + 解密 + 分发
    ws.onerror(lambda err: logger.error("WS 出错: %s", err))
    ws.onclose(lambda evt: logger.info("WS 连接关闭: %s", evt))

    # 等 AES ready 再发一条测试消息
    logger.info("等待 AES 准备好...")
    while not sm.aes_ready:
        time.sleep(2)

    logger.info("AES 已准备好，可随时发送消息")
    interactive_send(ws)


# =====================================================================
# 🧩 5. main() —— 单独测试用
# =====================================================================
def main():
    """
    main() 仅用于本文件单独运行调试，实际跑流程请用:
      ▶ main.py → run_ws_client(uid, token)
    """
    logger.info("测试模式，请在 main.py 中使用 run_ws_client(uid, token)")

    # 手动输 token / uid 测试
    uid = input("请输入 uid: ")
    token = input("请输入 token: ")

    run_ws_client(uid, token)


def interactive_send(ws: WebSocketWrapper):
    """控制台输入循环发送文本消息。"""
    channel_id = GLOBAL_CONFIG.channel_id
    channel_type = GLOBAL_CONFIG.default_channel_type

    logger.info(
        "使用预设 channelID=%s, channelType=%s，输入消息并回车发送，输入 /quit 退出",
        channel_id,
        channel_type,
    )
    while True:
        try:
            text = input("> ").strip()
        except (KeyboardInterrupt, EOFError):
            logger.info("退出发送模式")
            break

        if text.lower() in {"/quit", "quit", "exit"}:
            logger.info("退出发送模式")
            break
        if not text:
            continue

        try:
            send_text_message(ws, text, channel_id, channel_type)
        except Exception as exc:  # pragma: no cover - 运行时发送异常
            logger.error("发送失败: %s", exc)


if __name__ == "__main__":
    main()
