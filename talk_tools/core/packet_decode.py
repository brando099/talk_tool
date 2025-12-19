from talk_tools.core.aes_helper import AESCipher
from talk_tools.core.uutalk_tool import JSONTool, PacketType
from talk_tools.logging import get_logger

logger = get_logger(__name__)


class PacketDecoder:
    def __init__(self):
        self.server_version = 3
        self.packet_decode_map = {
            PacketType.CONNACK: self.decode_connack,
            PacketType.DISCONNECT: self.decode_disconnect,
            PacketType.RECV: self.decode_recv,
            PacketType.SENDACK: self.decode_sendack,
            PacketType.SUBACK: self.decode_suback,
        }

    def decode_framer(self, buf):
        first = buf.read_uint8()
        packet_type_int = first >> 4
        flags = first & 0x0F

        packet_type = PacketType(packet_type_int)

        framer = {
            "packetType": packet_type,
            "noPersist": (flags & 0b0001) > 0,
            "reddot": (flags >> 1 & 0b0001) > 0,
            "syncOnce": (flags >> 2 & 0b0001) > 0,
            "dup": (flags >> 3 & 0b0001) > 0,
        }

        if packet_type not in (PacketType.PING, PacketType.PONG):
            framer["remainingLength"] = buf.read_variable_length()

        # 特殊：CONNACK 使用最低位标记 hasServerVersion
        if packet_type == PacketType.CONNACK:
            framer["hasServerVersion"] = (flags & 0b0001) > 0

        return framer

    def decode(self, data: bytes):
        buf = DecodeBuffer(data)

        framer = self.decode_framer(buf)
        packet_type = framer["packetType"]

        if packet_type == PacketType.PING:
            return {"packetType": PacketType.PING}

        if packet_type == PacketType.PONG:
            return {"packetType": PacketType.PONG}

        decoder = self.packet_decode_map.get(packet_type)
        if decoder is None:
            logger.warning("不支持的协议包 -> %s", packet_type)
            return None

        return decoder(framer, buf)

    # -------- individual decoders (需根据协议补全) --------
    def decode_connack(self, framer, buf):
        # 对应 JS: decodeConnect(e, t)
        result = dict(framer)  # n.from(e)

        # hasServerVersion 时先读一个字节
        if framer.get("hasServerVersion"):
            server_version = buf.read_uint8()
            result["serverVersion"] = server_version
            # 保存协议版本，供后续 RECV 包使用
            self.server_version = server_version
            logger.info("服务器协议版本: %s", server_version)

        # timeDiff: int64
        result["timeDiff"] = buf.read_int64()
        # reasonCode: 1 byte
        result["reasonCode"] = buf.read_uint8()
        # serverKey / salt: string
        result["serverKey"] = buf.read_string()
        result["salt"] = buf.read_string()

        # serverVersion >= 4 时有 nodeId:int64
        if result.get("serverVersion", 0) >= 4:
            result["nodeId"] = buf.read_int64()

        result["type"] = "CONNACK"
        return result

    def decode_recv(self, framer, buf):
        # 对应 JS: decodeRecvPacket(e, t)
        result = dict(framer)

        # 1 字节 setting 位图
        setting_byte = buf.read_uint8()
        setting = RecvSetting(setting_byte)
        # 同时保留可读形式
        result["setting"] = setting.to_dict()

        # 基础字段
        result["msgKey"] = buf.read_string()
        result["fromUID"] = buf.read_string()
        result["channelID"] = buf.read_string()
        result["channelType"] = buf.read_uint8()

        # 协议版本 >= 3 时有 expire 字段
        server_version = getattr(self, "server_version", 0)
        if server_version >= 3:
            result["expire"] = buf.read_int32()

        # 客户端消息号
        result["clientMsgNo"] = buf.read_string()

        # 流式消息字段（语音/视频/文件分片）
        if setting.streamOn:
            result["streamNo"] = buf.read_string()
            result["streamSeq"] = buf.read_int32()
            result["streamFlag"] = buf.read_uint8()

        # 核心消息 ID / 序号 / 时间戳
        result["messageID"] = str(buf.read_int64())
        result["messageSeq"] = buf.read_int32()
        result["timestamp"] = buf.read_int32()

        # topic 相关
        if setting.topic:
            result["topic"] = buf.read_string()

        # 剩余字节作为 payload
        result["payload"] = buf.read_remaining()

        result["type"] = "RECV"
        return result

    def decode_sendack(self, framer, buf):
        # 对应 JS: decodeSendackPacket(e, t)
        result = dict(framer)
        result["messageID"] = buf.read_int64()
        result["clientSeq"] = buf.read_int32()
        result["messageSeq"] = buf.read_int32()
        result["reasonCode"] = buf.read_uint8()
        result["type"] = "SENDACK"
        return result

    def decode_disconnect(self, framer, buf):
        # 对应 JS: decodeDisconnect(e, t)
        result = dict(framer)
        result["reasonCode"] = buf.read_uint8()
        result["reason"] = buf.read_string()
        result["type"] = "DISCONNECT"
        return result

    def decode_suback(self, framer, buf):
        # TODO: 根据 JS 协议补充 SUBACK 具体字段
        result = dict(framer)
        result["type"] = "SUBACK"
        return result


class RecvSetting:
    def __init__(self, value: int):
        self.raw = value
        # bit7: receiptEnabled
        self.receiptEnabled = ((value >> 7) & 1) > 0
        # bit3: topic
        self.topic = ((value >> 3) & 1) > 0
        # bit2: streamOn
        self.streamOn = ((value >> 2) & 1) > 0

    def to_dict(self):
        return {
            "raw": self.raw,
            "receiptEnabled": self.receiptEnabled,
            "topic": self.topic,
            "streamOn": self.streamOn,
        }


# -------- Buffer reader --------
class DecodeBuffer:
    def __init__(self, data: bytes):
        self.buf = data
        self.pos = 0

    def read_uint8(self):
        val = self.buf[self.pos]
        self.pos += 1
        return val

    def read_uint16(self):
        b0 = self.buf[self.pos]
        b1 = self.buf[self.pos + 1]
        self.pos += 2
        return (b0 << 8) | b1

    def read_int32(self):
        # 大端 4 字节，对应 JS readInt32()
        b0 = self.buf[self.pos]
        b1 = self.buf[self.pos + 1]
        b2 = self.buf[self.pos + 2]
        b3 = self.buf[self.pos + 3]
        self.pos += 4
        return (b0 << 24) | (b1 << 16) | (b2 << 8) | b3

    def read_bytes(self, length):
        val = self.buf[self.pos:self.pos + length]
        self.pos += length
        return val

    def read_int64(self):
        # 大端 8 字节，对应 JS readInt64()
        raw = self.read_bytes(8)
        return int.from_bytes(raw, byteorder="big", signed=False)

    def read_string(self):
        length = self.read_uint16()
        val = self.read_bytes(length)
        return val.decode("utf-8")

    def read_remaining(self):
        # 读取剩余所有字节，对应 JS t.readRemaining()
        if self.pos >= len(self.buf):
            return b""
        data = self.buf[self.pos:]
        self.pos = len(self.buf)
        return bytes(data)

    def read_variable_length(self):
        # 读取可变长度字段，类似 MQTT 剩余长度编码
        multiplier = 1
        value = 0
        while True:
            encoded_byte = self.read_uint8()
            value += (encoded_byte & 127) * multiplier
            if (encoded_byte & 128) == 0:
                break
            multiplier *= 128
            if multiplier > 128 * 128 * 128:
                raise Exception("Malformed Remaining Length")
        return value


if __name__ == '__main__':
    arr = [
        33, 74, 3, 0, 0, 0, 0, 0, 0, 0,
        123, 1, 0, 44, 81, 105, 98, 112, 56, 78,
        82, 74, 48, 73, 90, 116, 74, 104, 84, 78,
        77, 106, 79, 70, 105, 82, 121, 56, 105, 87,
        107, 79, 70, 98, 89, 84, 114, 65, 100, 113,
        108, 102, 104, 67, 106, 49, 115, 61, 0, 16,
        48, 77, 52, 121, 79, 110, 71, 79, 116, 115,
        78, 90, 103, 97, 80, 55
    ]

    arr1 = [
        82, 223, 1, 128, 0, 32, 53, 101, 101, 97,
        52, 54, 54, 100, 49, 54, 98, 54, 53, 101,
        56, 49, 52, 53, 101, 52, 55, 102, 55, 50,
        100, 102, 100, 57, 100, 102, 101, 97, 0, 32,
        53, 57, 97, 101, 53, 97, 51, 48, 98, 99,
        102, 51, 52, 99, 51, 52, 57, 98, 49, 51,
        53, 98, 57, 99, 56, 102, 99, 99, 97, 99,
        56, 54, 0, 32, 53, 57, 97, 101, 53, 97,
        51, 48, 98, 99, 102, 51, 52, 99, 51, 52,
        57, 98, 49, 51, 53, 98, 57, 99, 56, 102,
        99, 99, 97, 99, 56, 54, 1, 0, 0, 0,
        0, 0, 33, 67, 53, 48, 66, 51, 70, 69,
        57, 52, 66, 57, 51, 52, 50, 53, 50, 65,
        55, 52, 51, 52, 56, 52, 68, 56, 54, 49,
        52, 69, 67, 68, 50, 50, 27, 161, 186, 133,
        139, 64, 0, 0, 0, 0, 0, 33, 105, 29,
        143, 33, 89, 71, 57, 54, 49, 101, 110, 82,
        85, 98, 66, 73, 57, 102, 112, 67, 105, 122,
        105, 110, 81, 85, 68, 83, 119, 105, 109, 115,
        83, 102, 86, 48, 111, 99, 54, 106, 104, 113,
        73, 48, 84, 57, 66, 69, 68, 78, 111, 101,
        65, 84, 48, 49, 103, 115, 105, 50, 116, 87,
        97, 57, 105, 99, 86, 55
    ]
    data = bytes(arr1)

    decoder = PacketDecoder()
    recv = decoder.decode(data)

    logger.info('收到消息 >> %s', JSONTool.to_json(recv))
    payload_bytes = bytes(recv["payload"])
    # 2. 构造解密器（确保 aes_key / aes_iv 和 JS 端完全一致！）
    decryptor = AESCipher(aes_key="3157af639c3eeab4", aes_iv="MObSgNTjmGCETQGu")

    # 3. 解密
    plain_bytes = decryptor.decryption(payload_bytes)
    # 4. 看看明文长啥样（通常是 JSON 字符串）
    try:
        plain_text = plain_bytes.decode("utf-8")
        logger.info("解密后的明文字符串: %s", plain_text)
    except UnicodeDecodeError:
        logger.warning("解密结果不是纯 UTF-8 文本，可能还有别的编码/二进制格式")
