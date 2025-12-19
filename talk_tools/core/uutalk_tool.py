from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum, Enum


# 服务端返回的 reasonCode 枚举，对应 JS 中的 u(...) 定义。
class ReasonCode(IntEnum):
    reasonUnknown = 0  # 未知原因
    reasonSuccess = 1  # 成功
    reasonAuthFail = 2  # 鉴权失败（token / uid 校验失败）
    reasonSubscriberNotExist = 3  # 订阅者不存在
    reasonInBlacklist = 4  # 在黑名单中，禁止操作
    reasonChannelNotExist = 5  # 频道不存在
    reasonUserNotOnNode = 6  # 用户不在当前节点
    reasonSenderOffline = 7  # 发送方已离线
    reasonMsgKeyError = 8  # 消息 msgKey 错误
    reasonPayloadDecodeError = 9  # payload 解码失败
    reasonForwardSendPacketError = 10  # 转发发送消息失败
    reasonNotAllowSend = 11  # 不允许发送（权限或风控限制）
    reasonConnectKick = 12  # 连接被踢下线
    reasonNotInWhitelist = 13  # 不在白名单中
    reasonQueryTokenError = 14  # 查询 token 出错
    reasonSystemError = 15  # 系统内部错误


# reasonCode → 中文说明 映射表，便于日志与调试
REASON_DESC: dict[int, str] = {
    ReasonCode.reasonUnknown: "未知原因",
    ReasonCode.reasonSuccess: "成功",
    ReasonCode.reasonAuthFail: "鉴权失败（token/uid 校验失败）",
    ReasonCode.reasonSubscriberNotExist: "订阅者不存在",
    ReasonCode.reasonInBlacklist: "在黑名单中，禁止操作",
    ReasonCode.reasonChannelNotExist: "频道不存在",
    ReasonCode.reasonUserNotOnNode: "用户不在当前节点",
    ReasonCode.reasonSenderOffline: "发送方已离线",
    ReasonCode.reasonMsgKeyError: "消息 msgKey 错误",
    ReasonCode.reasonPayloadDecodeError: "payload 解码失败",
    ReasonCode.reasonForwardSendPacketError: "转发发送消息失败",
    ReasonCode.reasonNotAllowSend: "不允许发送（权限或风控限制）",
    ReasonCode.reasonConnectKick: "连接被踢下线",
    ReasonCode.reasonNotInWhitelist: "不在白名单中",
    ReasonCode.reasonQueryTokenError: "查询 token 出错",
    ReasonCode.reasonSystemError: "系统内部错误",
}


def get_reason_desc(code: int | ReasonCode) -> str:
    """将 reasonCode 转为带中文说明的字符串。"""
    try:
        if isinstance(code, ReasonCode):
            key = int(code)
        else:
            key = int(code)
    except Exception:
        return f"未知 reasonCode（无法解析: {code}）"

    desc = REASON_DESC.get(key, "未知原因")
    return f"{key}({desc})"


# 消息类型枚举，对应协议中的 packetType 值
class PacketType(IntEnum):
    Reserved = 0  # 保留
    CONNECT = 1  # 客户端发起连接
    CONNACK = 2  # 服务端返回连接确认
    SEND = 3  # 客户端发送消息
    SENDACK = 4  # 服务端确认已收到消息
    RECV = 5  # 服务端推送消息给客户端
    RECVACK = 6  # 客户端确认已收到推送消息
    PING = 7  # 心跳请求
    PONG = 8  # 心跳响应
    DISCONNECT = 9  # 客户端断开连接
    SUB = 10  # 订阅主题
    SUBACK = 11  # 服务端返回订阅确认


class ContentType(IntEnum):
    TEXT = 1              # 普通文本
    IMAGE = 2             # 图片
    GIF = 3               # 动图
    STREAM = 98           # 流式消息（语音/视频）
    CMD = 99              # 指令类消息（系统消息、控制消息）
    SIGNAL_MESSAGE = 21000  # 信令消息（RTC 用）


#
# class PayloadDecryptor:
#     def __init__(self, aes_key: str, aes_iv: str):
#         """
#         :param aes_key: JS 里的 this.aesKey（字符串）
#         :param aes_iv:  JS 里的 this.aesIV（字符串，长度一般 16 字节）
#         """
#         self.aes_key_bytes = aes_key.encode("utf-8")
#         self.aes_iv_bytes = aes_iv.encode("utf-8")
#
#     def decryption(self, payload_bytes: bytes) -> bytes:
#         """
#         对应 JS: e.prototype.decryption(e)
#         :param payload_bytes: 协议里收到的 payload 原始字节（Uint8Array → bytes）
#         :return: 解密后的明文字节（等价于 JS 里返回的 Uint8Array）
#         """
#         # 1) Uint8Array → 字符串（Base64 文本）
#         #    JS: uintToString(Array.from(e))
#         b64_text = payload_bytes.decode("utf-8")
#
#         # 2) Base64 解码 → 密文 bytes
#         #    JS: Base64.parse(t) + Base64.stringify(...) 本质上就是 Base64 规范化
#         cipher_bytes = base64.b64decode(b64_text)
#
#         # 3) AES-CBC 解密（PKCS7）
#         cipher = AES.new(self.aes_key_bytes, AES.MODE_CBC, iv=self.aes_iv_bytes)
#         padded_plain = cipher.decrypt(cipher_bytes)
#
#         # 4) 去掉 PKCS7 填充
#         plain_bytes = self.pkcs7_unpad(padded_plain, block_size=16)
#
#         # JS 最后是 r.toString(Utf8) 然后 o.hp.from(...) 变成 Uint8Array
#         # 这里直接返回 bytes，等价于 Uint8Array
#         return plain_bytes
#
#     @staticmethod
#     def pkcs7_unpad(data: bytes, block_size: int = 16) -> bytes:
#         """去掉 PKCS7 填充"""
#         if not data:
#             raise ValueError("Invalid PKCS7 padding (empty data)")
#         pad_len = data[-1]
#         if pad_len < 1 or pad_len > block_size:
#             raise ValueError("Invalid PKCS7 padding length")
#         if data[-pad_len:] != bytes([pad_len]) * pad_len:
#             raise ValueError("Invalid PKCS7 padding bytes")
#         return data[:-pad_len]
#
#
#
# class CryptoHelper:
#     """
#     等价于 JS 里的 v.shared()，提供 encryption / encryption2 能力。
#     """
#
#     def __init__(self, aes_key: str, aes_iv: str):
#         self.aesKey = aes_key
#         self.aesIV = aes_iv
#
#     @staticmethod
#     def _to_16_bytes(s: str) -> bytes:
#         # 对应 CryptoJS Utf8.parse 后 keySize=16 的行为：取前 16 字节（不足补 0）
#         b = s.encode("utf-8")
#         if len(b) < 16:
#             b = b.ljust(16, b"\0")
#         else:
#             b = b[:16]
#         return b
#
#     def encryption(self, e: str) -> str:
#         """
#         对应 JS:
#         AES.encrypt(
#             Utf8.parse(e),
#             Utf8.parse(this.aesKey),
#             { iv: Utf8.parse(this.aesIV), mode: CBC, padding: Pkcs7 }
#         ).toString()
#
#         => AES-CBC + PKCS7，key/iv = 原始字符串按 UTF-8 编码
#         """
#         # 1. key / iv 完全仿 JS：Utf8.parse
#         key = self.aesKey.encode("utf-8")
#         iv = self.aesIV.encode("utf-8")
#
#         # 2. 明文同样 Utf8.parse
#         plaintext = e.encode("utf-8")
#
#         # 3. PKCS7 填充 + AES-CBC
#         cipher = AES.new(key, AES.MODE_CBC, iv)
#         padded = pad(plaintext, AES.block_size)
#         ciphertext = cipher.encrypt(padded)
#
#         # 4. 输出 base64 字符串（跟 JS .toString() 一样）
#         return base64.b64encode(ciphertext).decode("ascii")
#
#     def encryption2(self, e) -> str:
#         """
#         对应 JS:
#         encryption2(e) {
#             const t = String.fromCharCode.apply(null, Array.from(e));
#             const n = decodeURIComponent(escape(t));
#             return this.encryption(n);
#         }
#
#         也就是: 把 e 当成 UTF-8 字节数组 -> 解码成字符串 -> encryption(...)
#         """
#         if isinstance(e, str):
#             text = e
#         else:
#             if isinstance(e, (bytes, bytearray)):
#                 b = bytes(e)
#             else:
#                 # 假设是 iterable[int]
#                 b = bytes(e)
#             text = b.decode("utf-8")
#         return self.encryption(text)


import json


class JSONTool:
    @staticmethod
    def to_jsonable(obj):
        """
        将任意对象转换为可 JSON 序列化的数据结构：
        - dict / list：递归处理
        - Enum（如 PacketType, ReasonCode）→ 其名称字符串，例如 "CONNACK"
        - bytes / bytearray → 数组形式（与 JS Uint8Array.toJSON 行为类似）
        - 其他类型保持原样
        """
        if isinstance(obj, dict):
            return {k: JSONTool.to_jsonable(v) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [JSONTool.to_jsonable(i) for i in obj]
        elif isinstance(obj, Enum):
            return obj.name
        elif isinstance(obj, (bytes, bytearray)):
            # 也可以改成 obj.hex() 或 base64，根据你调试习惯来
            return list(obj)
        else:
            return obj

    @staticmethod
    def to_json(obj, indent: int = 2) -> str:
        """
        将对象直接序列化为 JSON 字符串，内部自动调用 to_jsonable 处理复杂类型。
        """
        return json.dumps(JSONTool.to_jsonable(obj), ensure_ascii=False, indent=indent)


@dataclass
class SendSetting:
    receiptEnabled: bool
    topic: bool
    _streamOn: bool
    _streamNo: str = ""

    def toUint8(self) -> int:
        val = 0
        if self.receiptEnabled:
            # JS 上现在这个场景下只有它是 true，结果为 128，
            # 那我们先认为 receiptEnabled 占用最高位 1<<7
            val |= 1 << 7  # 128

        # 下面两行是猜测的位，先注释掉，等你再抓几个不同 setting 的值再精确还原
        # if self.topic:
        #     val |= 1 << 6
        # if self._streamOn:
        #     val |= 1 << 5

        return val

    @property
    def streamOn(self) -> bool:
        return self._streamOn


import base64
import hashlib

from typing import Optional

from cryptography.hazmat.primitives.asymmetric.x25519 import (
    X25519PrivateKey,
    X25519PublicKey,
)
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives import padding


class UUTalkTool:
    """
    工具集合：
    - MD5 计算（等价 JS a.init）
    - X25519 ECDH（等价 JS l.Tc）
    - 从 CONNACK 推导 AES key / IV
    - 解密 payload（等价 JS v.shared().decryption）
    """

    def __init__(self, dh_private_key: Optional[bytes] = None):
        """
        :param dh_private_key: 32-byte X25519 私钥（可选）
                               如果不传，就必须在 derive_aes_from_connack 时显式传入。
        """
        self.dh_private_key = dh_private_key

    # ======================================================
    # 工具函数：等价 JS 的 a.init(s) —— MD5(s).toLowerCase()
    # ======================================================
    @staticmethod
    def md5_string(value: str) -> str:
        if not isinstance(value, str):
            value = json.dumps(value, separators=(",", ":"), ensure_ascii=False)
        return hashlib.md5(value.encode("utf-8")).hexdigest()

    # ======================================================
    # 工具函数：等价 JS 的 l.Tc(this.dhPrivateKey, serverKey)
    # 使用 X25519 实现 ECDH
    # ======================================================
    @staticmethod
    def ecdh_x25519(secret_key_bytes: bytes, peer_public_bytes: bytes) -> bytes:
        if len(secret_key_bytes) != 32:
            raise ValueError("wrong secret key length")
        if len(peer_public_bytes) != 32:
            raise ValueError("wrong public key length")

        priv = X25519PrivateKey.from_private_bytes(secret_key_bytes)
        pub = X25519PublicKey.from_public_bytes(peer_public_bytes)
        shared = priv.exchange(pub)  # 32 bytes
        return shared

    # ======================================================
    # 从 CONNACK 中推导 AES Key / IV
    # ======================================================
    def derive_aes_from_connack(
        self,
        packet: dict,
        dh_private_key: Optional[bytes] = None,
    ) -> tuple[str, str]:
        """
        :param packet: 解码后的 CONNACK 包（包含 serverKey, salt）
        :param dh_private_key: 32 字节私钥，不传则使用 self.dh_private_key
        :return: (aes_key, aes_iv)
        """
        server_key_b64 = packet.get("serverKey")
        salt = packet.get("salt") or ""

        if not server_key_b64:
            raise ValueError("CONNACK 缺少 serverKey")

        if dh_private_key is None:
            if self.dh_private_key is None:
                raise ValueError("dh_private_key 未提供且实例中也没有配置")
            dh_private_key = self.dh_private_key

        # 1) 服务端公钥：base64 → bytes(32)
        server_pub_bytes = base64.b64decode(server_key_b64)

        # 2) ECDH 共享密钥
        shared_key = self.ecdh_x25519(dh_private_key, server_pub_bytes)

        # 3) 共享密钥 → base64 字符串
        s = base64.b64encode(shared_key).decode("ascii")

        # 4) MD5(s) → 32 位 hex，小写
        c = self.md5_string(s)

        # 5) 前 16 个字符做 AES Key
        aes_key = c[:16]

        # 6) salt 前 16 字符做 IV（或整个 salt）
        aes_iv = salt[:16] if len(salt) > 16 else salt

        return aes_key, aes_iv

    # ======================================================
    # 解密 payload（等价 JS v.shared().decryption）
    # ======================================================
    @staticmethod
    def decrypt_payload_base64(aes_key: str, aes_iv: str, payload_bytes: bytes) -> bytes:
        """
        :param aes_key: 16 字符 AES key（UTF-8）
        :param aes_iv:  IV 字符串（UTF-8，一般 16 字符）
        :param payload_bytes: 协议里收到的 payload 原始字节（其实是 Base64 文本的 UTF-8）
        :return: 解密后的明文字节
        """
        # 1) Uint8Array → 字符串（Base64 文本）
        b64_text = payload_bytes.decode("utf-8")

        # 2) Base64 → 真正密文字节
        cipher_bytes = base64.b64decode(b64_text)

        # 3) AES-CBC-PKCS7 解密
        key_bytes = aes_key.encode("utf-8")
        iv_bytes = aes_iv.encode("utf-8")

        cipher = Cipher(algorithms.AES(key_bytes), modes.CBC(iv_bytes))
        decryptor = cipher.decryptor()
        padded_plain = decryptor.update(cipher_bytes) + decryptor.finalize()

        # 4) 去 PKCS7 填充
        unpadder = padding.PKCS7(128).unpadder()
        plain = unpadder.update(padded_plain) + unpadder.finalize()

        return plain

