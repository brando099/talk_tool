from __future__ import annotations

import json
import uuid

from talk_tools.core.packet_encoder import PacketEncoder
from talk_tools.core.uutalk_tool import PacketType, SendSetting
from talk_tools.logging import get_logger
from talk_tools.ws import share_manager as sm
from talk_tools.config.uutalk_globals import GLOBAL_CONFIG

logger = get_logger(__name__)


def send_text_message(
        ws,
        content: str,
        channel_id: str = GLOBAL_CONFIG.channel_id,
        channel_type: int = GLOBAL_CONFIG.default_channel_type,
):
    """构造并发送文本消息。"""
    msg = {
        "content": content,
        "type": 1,
        "mention": {},
        "entities": [],
    }

    # msg = {
    #     "width": 1440,
    #     "height": 1440,
    #     "url": "file/preview/chat/2/b6e2232835024a3bbf97742d44ee1f97/2317f0e429627f987b20c2148c42eede.jpg",
    #     "size": 74326,
    #     "isOriginalImage": True,
    #     "type": 2}

    channel = {
        "channelID": channel_id,
        "channelType": channel_type,
    }

    packet = build_send_packet(msg, channel)
    logger.info("发送消息体: %s", packet)
    encoder = PacketEncoder(sm.aes_key, sm.aes_iv)
    raw = encoder.encode(packet)

    logger.info("发送 SEND 消息")
    ws.send(raw)


def send_text(
        ws,
        content: str = "python",
        channel_id: str = GLOBAL_CONFIG.device_id,
        channel_type: int = GLOBAL_CONFIG.default_channel_type,
):
    """兼容旧接口的发送函数，默认使用预设频道。"""
    return send_text_message(
        ws,
        content=content,
        channel_id=channel_id,
        channel_type=channel_type,
    )


def build_send_packet(msg_body: dict, channel: dict, options: dict | None = None):
    """
    Python 版本的 getSendPacketWithOptions(...)
    """

    # -----------------------------
    # 1. 处理 options
    # -----------------------------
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

    setting = options.get("setting")
    # setting 是 SendSetting 对象，不是 dict，不能用 .get()
    # 这里直接取属性，如果没有就使用空字符串
    if isinstance(setting, SendSetting):
        stream_no = getattr(setting, "_streamNo", "")
    else:
        # 兼容老的 dict 写法
        stream_no = setting.get("_streamNo", "") if isinstance(setting, dict) else ""

    # -----------------------------
    # 2. 构造 SendPacket
    # -----------------------------

    js_payload = {
        "0": 123,
        "1": 34,
        "2": 99,
        "3": 111,
        "4": 110,
        "5": 116,
        "6": 101,
        "7": 110,
        "8": 116,
        "9": 34,
        "10": 58,
        "11": 34,
        "12": 114,
        "13": 114,
        "14": 114,
        "15": 34,
        "16": 44,
        "17": 34,
        "18": 116,
        "19": 121,
        "20": 112,
        "21": 101,
        "22": 34,
        "23": 58,
        "24": 49,
        "25": 44,
        "26": 34,
        "27": 109,
        "28": 101,
        "29": 110,
        "30": 116,
        "31": 105,
        "32": 111,
        "33": 110,
        "34": 34,
        "35": 58,
        "36": 123,
        "37": 125,
        "38": 44,
        "39": 34,
        "40": 101,
        "41": 110,
        "42": 116,
        "43": 105,
        "44": 116,
        "45": 105,
        "46": 101,
        "47": 115,
        "48": 34,
        "49": 58,
        "50": 91,
        "51": 93,
        "52": 125
    }

    # payload_bytes = bytes(js_payload[str(i)] for i in range(len(js_payload)))
    payload_bytes = json.dumps(msg_body).encode("utf-8")
    logger.debug("[PLAYLOAD] bytes=%s", list(payload_bytes))
    packet = {
        "packetType": PacketType.SEND,  # SEND = 3
        "reddot": True,  # JS 强制 reddot = true
        # "noPersist": options.get("noPersist", False),
        "noPersist": False,
        "setting": setting,
        "clientMsgNo": uuid.uuid4().hex + "3",  # JS: uuid + "3"
        "streamNo": "",
        "clientSeq": sm.next_client_seq(),
        "fromUID": GLOBAL_CONFIG.uid,
        "channelID": channel["channelID"],
        "channelType": channel["channelType"],

        # -----------------------------
        # 3. payload：JSON → UTF-8 bytes
        # -----------------------------
        "payload": payload_bytes,
    }

    # send_packet = {
    #     "_packetType": 0,
    #     "packetType": PacketType.SEND,
    #     "reddot": True,
    #     "noPersist": False,
    #     "setting": setting,
    #     "clientMsgNo": "ae4ecf556653e613fcb139dcc0eda7a33",
    #     "streamNo": "",
    #     "clientSeq": 2,
    #     "fromUID": "88d0888477c54cf9b128cefc0ad8dc71",
    #     "channelID": "59ae5a30bcf34c349b135b9c8fccac86",
    #     "channelType": 1,
    #     "payload": payload_bytes,  # 用上面转换出来的 bytes
    #     # "expire": 0,                             # 如果 JS 有 b>=3 时才写，这里先不写也行
    #     # "topic": "",                             # 只有 setting.topic = true 才会被写
    # }

    return packet


if __name__ == '__main__':
    msg = {
        "content": "3333",
        "type": 1,
        "mention": {},
        "entities": []
    }
    logger.debug("示例编码结果: %s", list(json.dumps(msg).encode("utf-8")))
