from __future__ import annotations

import hashlib
import struct
from typing import Any, Callable, Dict

from talk_tools.core.aes_helper import AESCipher
from talk_tools.core.uutalk_tool import PacketType, SendSetting
from talk_tools.logging import get_logger
from talk_tools.ws import share_manager as sm

logger = get_logger(__name__)


# ===== 一个简单的 buffer 类，等价于 JS 里的 g =====
class ByteBuffer:
    def __init__(self):
        self.buf = bytearray()
        self.d32 = 2 ** 32  # matches JS this.d32

    def write_uint8(self, value: int):
        self.buf.append(value & 0xFF)

    def write_int16(self, value: int):
        # 2-byte big-endian, matches JS writeInt16
        self.buf.extend(struct.pack(">H", value & 0xFFFF))

    def write_int32(self, value: int):
        # 4-byte big-endian, matches JS writeInt32
        self.buf.extend(struct.pack(">I", value & 0xFFFFFFFF))

    def write_bytes(self, data: bytes):
        self.buf.extend(data)

    def write_string(self, s: str):
        if not s:
            # JS: this.writeInt16(0)
            self.write_int16(0)
            return
        bs = s.encode("utf-8")
        # JS: this.writeInt16(n.length), then push bytes
        self.write_int16(len(bs))
        self.write_bytes(bs)

    def write_int64(self, value: int):
        """Matches JS writeInt64 (big-endian, split high/low 32-bit)."""
        # split into high 32-bit and low 32-bit
        high = (value // self.d32) & 0xFFFFFFFF
        low = (value % self.d32) & 0xFFFFFFFF

        # Write high 32 bits (big-endian)
        self.buf.append((high >> 24) & 0xFF)
        self.buf.append((high >> 16) & 0xFF)
        self.buf.append((high >> 8) & 0xFF)
        self.buf.append(high & 0xFF)

        # Write low 32 bits (big-endian)
        self.buf.append((low >> 24) & 0xFF)
        self.buf.append((low >> 16) & 0xFF)
        self.buf.append((low >> 8) & 0xFF)
        self.buf.append(low & 0xFF)


    def write_variable_length(self, value: int):
        """MQTT style variable length encoding."""
        while True:
            digit = value & 0x7F
            value >>= 7
            if value > 0:
                digit |= 0x80
            self.buf.append(digit)
            if value == 0:
                break

    def to_bytes(self):
        return bytes(self.buf)

    def to_uint8array(self):
        """Alias for JS-style Uint8Array; returns raw bytes."""
        return self.to_bytes()


class PacketEncoder:
    def __init__(self, aes_key: str | None = None, aes_iv: str | None = None):
        """
        :param aes_key: 等价 JS 里的 this.aesKey
        :param aes_iv:  等价 JS 里的 this.aesIV
        """
        self.crypto = AESCipher(aes_key, aes_iv) if aes_key and aes_iv else None
        # 对应 this.packetEncodeMap
        self.packet_encode_map: Dict[int, Callable[[dict], bytes]] = {
            PacketType.CONNECT: self.encode_connect,
            PacketType.SEND: self.encode_send,
            PacketType.RECVACK: self.encode_recvack,
            PacketType.SUB: self.encode_sub,
        }

    # ========== 关键：encode 方法 ==========
    def encode(self, packet: dict) -> bytes:
        buf = ByteBuffer()
        packet_type = packet["packetType"]

        # print("[DEBUG] encode() packetType =", packet_type)
        # print("[DEBUG] encode() packet =", packet)

        # PING / PONG 没有消息体
        if packet_type == PacketType.PING or packet_type == PacketType.PONG:
            header = self.encode_framer(packet, 0)
            # print("[DEBUG] framer header =", list(header))
            buf.write_bytes(header)
        else:
            # 1. 编码消息体（payload）
            encoder = self.packet_encode_map[packet_type]
            body = encoder(packet)  # bytes

            logger.debug("encoded body bytes=%s", list(body))
            logger.debug("encoded body length=%s", len(body))

            # 2. 编码协议头（framer），长度 = body 长度
            header = self.encode_framer(packet, len(body))

            # print("[DEBUG] framer header =", list(header))

            # 3. 组合：协议头 + 消息体
            # 协议头len[3]
            buf.write_bytes(header)
            buf.write_bytes(body)

        # 返回最终 bytes（Uint8Array）
        result = buf.to_uint8array()
        logger.debug("final bytes=%s", list(result))
        return result

    # ========== encodeFramer 头信息 ==========
    def encode_framer(self, packet: dict, body_length: int) -> bytes:
        """
        对应 JS：
        e.prototype.encodeFramer = function(e, t) {
            if (e.packetType === f.PING || e.packetType === f.PONG)
                return [e.packetType << 4];
            var n = new Array,
                r = this.encodeBool(e.dup) << 3 | ...;
            n.push(e.packetType << 4 | r);
            var i = this.encodeVariableLength(t);
            return n.push.apply(n, i), n;
        }
        """
        packet_type = packet["packetType"]

        # PING/PONG 特例
        if packet_type == PacketType.PING or packet_type == PacketType.PONG:
            return bytes([packet_type << 4])

        # 标志位（dup, syncOnce, reddot, noPersist），如果没有就当 False
        dup = packet.get("dup", False)
        sync_once = packet.get("syncOnce", False)
        reddot = packet.get("reddot", False)
        no_persist = packet.get("noPersist", False)

        flags = (
                (self.encode_bool(dup) << 3)
                | (self.encode_bool(sync_once) << 2)
                | (self.encode_bool(reddot) << 1)
                | self.encode_bool(no_persist)
        )

        header = bytearray()
        # 第一个字节：高 4 位是 packetType，低 4 位是 flags
        header.append((packet_type << 4) | flags)

        # 可变长度编码 body_length
        length_bytes = self.encode_variable_length(body_length)
        header.extend(length_bytes)

        return bytes(header)

    # ========== 帮助函数 ==========
    @staticmethod
    def encode_bool(value: Any) -> int:
        """对应 this.encodeBool：布尔 -> 0/1"""
        return 1 if value else 0

    @staticmethod
    def encode_variable_length(value: int) -> bytes:
        """
        对应 this.encodeVariableLength(t)
        一般是类似 MQTT 的可变长度编码方式：
        每个字节低 7 位是数据，高 1 位是是否还有后续字节。
        """
        if value < 0:
            raise ValueError("value must be non-negative")

        out = bytearray()
        while True:
            digit = value & 0x7F
            value >>= 7
            if value > 0:
                digit |= 0x80
            out.append(digit)
            if value == 0:
                break
        return bytes(out)

    # ========== 各种具体包体编码（你按协议自己实现） ==========
    def encode_connect(self, packet: dict) -> bytes:
        t = ByteBuffer()

        # print("[DEBUG] version =", packet["version"])
        # print("[DEBUG] deviceFlag =", packet["deviceFlag"])
        # print("[DEBUG] deviceID =", packet["deviceID"])
        # print("[DEBUG] uid =", packet["uid"])
        # print("[DEBUG] token =", packet["token"])
        # print("[DEBUG] clientTimestamp =", packet["clientTimestamp"])
        # print("[DEBUG] clientKey =", packet["clientKey"])

        t.write_uint8(packet["version"])
        t.write_uint8(packet["deviceFlag"])

        t.write_string(packet["deviceID"])
        t.write_string(packet["uid"])
        t.write_string(packet["token"])

        # clientTimestamp 是 JS 的 new r.A(x)，大概率就是 64 位毫秒时间戳
        t.write_int64(int(packet["clientTimestamp"]))

        t.write_string(packet["clientKey"])

        return t.to_bytes()

    def encode_send(self, packet: dict) -> bytes:
        """
        完整还原 JS:
        e.prototype.encodeSend = function(e) {
            var t = new m;
            t.writeByte(e.setting.toUint8()),
            t.writeInt32(e.clientSeq),
            e.clientMsgNo && "" !== e.clientMsgNo || (e.clientMsgNo = "xxxxxxxxxxxx4xxxyxxxxxxxxxxxxxxx".replace(/[xy]/g, (function(e) {
                var t = 16 * Math.random() | 0;
                return ("x" == e ? t : 3 & t | 8).toString(16)
            }))),
            t.writeString(e.clientMsgNo),
            e.setting.streamOn && t.writeString(e.streamNo),
            t.writeString(e.channelID),
            t.writeByte(e.channelType),
            b >= 3 && t.writeInt32(e.expire || 0);
            var n = Uint8Array.from(t.stringToUint(v.shared().encryption2(e.payload)))
              , r = v.shared().encryption(e.veritifyString(n));
            return t.writeString(a.init(r)),
            e.setting.topic && t.writeString(e.topic || ""),
            n && t.writeBytes(Array.from(n)),
            t.w
        }
        对应到 Python:
        - 使用 CryptoHelper.encryption2 生成 n 对应的字符串，再转 bytes 作为 n
        - veritifyString: clientSeq + clientMsgNo + (channelID || "") + channelType + n_string
        - encryption(verifyString) 再 MD5 (a.init) 得到 ticket，写入 writeString
        - 最后 writeBytes(n)
        """
        if self.crypto is None:
            raise ValueError("PacketEncoder.crypto 未初始化，请在构造时传入 aes_key / aes_iv")

        t = ByteBuffer()

        setting = packet.get("setting")
        if setting is None:
            raise ValueError("packet['setting'] is required for SEND packet")

        # --- setting.toUint8() ---
        if hasattr(setting, "to_uint8"):
            setting_uint8 = int(setting.to_uint8())
        elif hasattr(setting, "toUint8"):
            setting_uint8 = int(setting.toUint8())
        elif isinstance(setting, dict) and "toUint8" in setting:
            setting_uint8 = int(setting["toUint8"])
        else:
            # 兜底：直接当成整型
            setting_uint8 = int(setting)

        t.write_uint8(setting_uint8)

        # --- clientSeq (int32) ---
        client_seq = int(packet.get("clientSeq", 0))
        t.write_int32(client_seq)

        # --- clientMsgNo ---
        client_msg_no = packet.get("clientMsgNo") or ""
        if not client_msg_no:
            client_msg_no = self._gen_client_msg_no()
            packet["clientMsgNo"] = client_msg_no
        t.write_string(client_msg_no)

        # --- streamOn / streamNo ---
        stream_on = False
        if hasattr(setting, "streamOn"):
            stream_on = bool(getattr(setting, "streamOn"))
        elif isinstance(setting, dict):
            stream_on = bool(setting.get("streamOn", False))

        if stream_on:
            stream_no = packet.get("streamNo", "")
            t.write_string(stream_no)

        # --- channelID / channelType ---
        channel_id = packet.get("channelID", "") or ""
        channel_type = int(packet.get("channelType", 0))
        t.write_string(channel_id)
        t.write_uint8(channel_type)

        # --- expire (对应 JS 的 b >= 3 && t.writeInt32(e.expire || 0);)
        expire = packet.get("expire")
        if sm.PROTO_VERSION >= 3:
            if expire is not None:
                t.write_int32(int(expire))
            else:
                t.write_int32(0)

        # === 加密处理区域: n / veritifyString / encryption / a.init ===
        # e.payload: 原始待加密的二进制数据
        raw_payload = packet.get("payload", b"")
        if isinstance(raw_payload, bytes):
            payload_bytes = raw_payload
        elif isinstance(raw_payload, bytearray):
            payload_bytes = bytes(raw_payload)
        elif isinstance(raw_payload, list):
            # 假设是 [int, int, ...]
            payload_bytes = bytes(raw_payload)
        elif isinstance(raw_payload, str):
            payload_bytes = raw_payload.encode("utf-8")
        else:
            raise TypeError(f"Unsupported payload type: {type(raw_payload)}")

        # JS: n = Uint8Array.from(t.stringToUint(v.shared().encryption2(e.payload)))
        # stringToUint/uint8ArrayToString 组合在这里等价于: s (string) <-> s.encode('utf-8')
        n_str = self.crypto.encryption2(payload_bytes)  # base64 字符串
        n_bytes = n_str.encode("utf-8")

        # JS: veritifyString(n):
        #   var t, n = this.uint8ArrayToString(e);
        #   return "" + this.clientSeq + this.clientMsgNo + (this.channelID ?? "") + this.channelType + n
        verify_str = (
                str(client_seq)
                + client_msg_no
                + channel_id
                + str(channel_type)
                + n_str
        )

        # JS: r = v.shared().encryption(e.veritifyString(n));
        r = self.crypto.encryption(verify_str)

        # JS: a.init(r) 是一个 MD5 实现，返回 32 位 hex 小写
        ticket = hashlib.md5(r.encode("utf-8")).hexdigest()

        # t.writeString(a.init(r))
        t.write_string(ticket)

        # --- topic ---
        has_topic = False
        if hasattr(setting, "topic"):
            has_topic = bool(getattr(setting, "topic"))
        elif isinstance(setting, dict):
            has_topic = bool(setting.get("topic", False))

        if has_topic:
            t.write_string(packet.get("topic", "") or "")

        # --- 写入 n 本体 ---
        t.write_bytes(n_bytes)

        return t.to_bytes()

    def encode_recvack(self, packet: dict) -> bytes:
        t = ByteBuffer()
        t.write_int64(int(packet.get("messageID")))
        t.write_int32(int(packet.get("messageSeq")))
        return t.to_bytes()

    def encode_sub(self, packet: dict) -> bytes:
        raise NotImplementedError("encode_sub not implemented")

    def _gen_client_msg_no(self) -> str:
        # 生成类似 "xxxxxxxxxxxx4xxxyxxxxxxxxxxxxxxx" 的随机字符串
        import random

        def repl(c):
            t = random.randint(0, 15)
            if c == 'x':
                return format(t, 'x')
            else:
                return format((t & 3) | 8, 'x')

        template = "xxxxxxxxxxxx4xxxyxxxxxxxxxxxxxxx"
        return ''.join(repl(c) if c in ('x', 'y') else c for c in template)





if __name__ == '__main__':
    # encoder = PacketEncoder()
    #
    # connect_packet = {
    #     "clientKey": "B1atc431HuGIbAvFt9H8kKtddBn7UGn73qhLxigxhwY=",
    #     "clientTimestamp": 1763533338538,
    #     "deviceFlag": 1,
    #     "deviceID": "6236819d8a5441f076271d52a0d81fd6W",
    #     "token": "3f27cfa6702d4d33a2bb9a87bf62448c",
    #     "uid": "88d0888477c54cf9b128cefc0ad8dc71",
    #     "version": 4,
    #     "_packetType": 0,
    #     "packetType": CONNECT
    # }
    #
    # data = encoder.encode(connect_packet)
    # print("Final packet bytes:", list(data))

    # b = ByteBuffer()
    # b.write_int64(1763534467557)
    # print("abc bytes:", list(b.to_bytes()))




    AES_KEY = "0948713da4f92b20"  # 必须和 JS 完全一致
    AES_IV = "JzHdWbC1Sh3JoWkD"

    encoder = PacketEncoder(AES_KEY, AES_IV)

    setting = SendSetting(
        receiptEnabled=True,
        topic=False,
        _streamOn=False,
        _streamNo=""  # 你这条就是空字符串
    )

    # b = ByteBuffer()
    # b.write_uint8(setting.toUint8())
    # print("[DEBUG] body len =", list(b.to_bytes()))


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
        "12": 116,
        "13": 116,
        "14": 116,
        "15": 116,
        "16": 34,
        "17": 44,
        "18": 34,
        "19": 116,
        "20": 121,
        "21": 112,
        "22": 101,
        "23": 34,
        "24": 58,
        "25": 49,
        "26": 44,
        "27": 34,
        "28": 109,
        "29": 101,
        "30": 110,
        "31": 116,
        "32": 105,
        "33": 111,
        "34": 110,
        "35": 34,
        "36": 58,
        "37": 123,
        "38": 125,
        "39": 44,
        "40": 34,
        "41": 101,
        "42": 110,
        "43": 116,
        "44": 105,
        "45": 116,
        "46": 105,
        "47": 101,
        "48": 115,
        "49": 34,
        "50": 58,
        "51": 91,
        "52": 93,
        "53": 125
    }

    payload_bytes = bytes(js_payload[str(i)] for i in range(len(js_payload)))
    send_packet = {
        "_packetType": 0,
        "packetType": PacketType.SEND,
        "reddot": True,
        "noPersist": False,
        "setting": setting,
        "clientMsgNo": "ae4ecf556653e613fcb139dcc0eda7a33",
        "streamNo": "",
        "clientSeq": 2,
        "fromUID": "88d0888477c54cf9b128cefc0ad8dc71",
        "channelID": "59ae5a30bcf34c349b135b9c8fccac86",
        "channelType": 1,
        "payload": payload_bytes,  # 用上面转换出来的 bytes
        # "expire": 0,                             # 如果 JS 有 b>=3 时才写，这里先不写也行
        # "topic": "",                             # 只有 setting.topic = true 才会被写
    }

    data = encoder.encode(send_packet)
    hex_str = data.hex()
    logger.debug("hex=%s", hex_str)
    logger.debug("bytes=%s", list(data))
