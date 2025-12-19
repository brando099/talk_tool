import json
import threading
import time

from talk_tools.core.packet_decode import PacketDecoder
from talk_tools.core.packet_encoder import PacketEncoder
from talk_tools.core.uutalk_tool import ContentType, PacketType, UUTalkTool
from talk_tools.logging import get_logger
from talk_tools.ws import share_manager as sm
from talk_tools.ws.uutalk_ws import WebSocketWrapper

decoder = PacketDecoder()
logger = get_logger(__name__)


def on_packet(raw_bytes: bytes, ws: WebSocketWrapper):
    """
    ws: WebSocketWrapper 实例，使内部可主动发包
    raw_bytes: WebSocket 收到的二进制
    """

    try:
        packet = decoder.decode(raw_bytes)
        logger.debug("收到包内容: %s", packet)
    except Exception as e:
        logger.exception("解码失败: %s", e)
        return

    packet_type = packet.get("packetType")
    logger.info("收到包类型: %s", packet_type)

    # ======================================================
    # 1) CONNACK （握手回应）→ 推导 AES Key / IV
    # ======================================================
    if packet_type == PacketType.CONNACK:
        logger.info("CONNACK 内容:")
        node_id = str(packet.get("nodeId", ""))
        reason_code = packet.get("reasonCode")
        logger.info("成功连接到节点[%s], reasonCode=%s", node_id, reason_code)

        # 只在 reasonCode == 1（成功）时启动心跳
        if reason_code == 1:
            # 启动一个线程定时发送 PING
            restHeart(ws, interval_ms=60000)  # 或读取你的配置

            try:
                tool = UUTalkTool(dh_private_key=sm.DH_PRIVATE_KEY_BYTES)
                aes_k, aes_v = tool.derive_aes_from_connack(packet)
            except Exception as e:
                logger.exception("推导 AES Key/IV 失败: %s", e)
                return

            sm.aes_key = aes_k
            sm.aes_iv = aes_v
            sm.aes_ready = True

            logger.info("[CONNACK] AES 解密环境准备完成")
        else:
            logger.warning("[CONNACK] 连接失败，reasonCode=%s", reason_code)

        return

    # ======================================================
    # 2) PONG
    # ======================================================
    elif packet_type == PacketType.PONG:
        now = int(time.time() * 1000)
        delay = now - sm.ping_time if sm.ping_time else -1
        logger.info("收到 PONG，网络延迟约 %s ms", delay)
        sm.ping_retry_count = 0

        if sm.pong_timer is not None:
            sm.pong_timer.cancel()
            sm.pong_timer = None

    # ======================================================
    # 3) DISCONNECT
    # ======================================================
    elif packet_type == PacketType.DISCONNECT:
        logger.warning("连接被踢")
        # this.status = B.ConnectKick,
        # this.needReconnect = !1,
        # this.notifyConnectStatusListeners(u.reasonCode)

    # ======================================================
    # 4) SUBACK
    # ======================================================
    elif packet_type == PacketType.SUBACK:
        logger.info("订阅回执: %s", packet.get("action"))

    else:
        logger.info("收到非 CONNACK/RECV 包，暂未处理: %s", packet)
    # 始终都会执行
    on_packet_hanlder(packet, ws)


def send_recvack_packet(packet, ws):
    recvack_packet = {
        "packetType": PacketType.RECVACK,
        "_packetType": packet.get("_packetType"),
        "noPersist": packet.get("noPersist"),
        "syncOnce": packet.get("syncOnce"),
        "reddot": packet.get("reddot"),
        "messageID": packet.get("messageID"),
        "messageSeq": packet.get("messageSeq")
    }
    logger.debug("发送 ACK 消息: %s", recvack_packet)
    encoder = PacketEncoder()
    raw_bytes = encoder.encode(recvack_packet)
    ws.send(raw_bytes)


def on_packet_hanlder(packet: dict, ws: WebSocketWrapper):
    logger.info("收到消息包...: %s", packet)

    if PacketType.SENDACK == packet.get("packetType"):
        return

    # 2. 解密消息体 payload
    if not sm.aes_ready or not sm.aes_key or not sm.aes_iv:
        logger.warning("AES 尚未准备好，无法解密 payload")
        return

    payload = packet.get("payload", b"")
    # decoder 返回的可能是 list[int]，也可能已经是 bytes
    if isinstance(payload, list):
        payload_bytes = bytes(payload)
    elif isinstance(payload, (bytes, bytearray)):
        payload_bytes = bytes(payload)
    else:
        logger.warning("未知 payload 类型: %s", type(payload))
        return

    try:
        tool = UUTalkTool(dh_private_key=sm.DH_PRIVATE_KEY_BYTES)
        plain = tool.decrypt_payload_base64(sm.aes_key, sm.aes_iv, payload_bytes)
    except Exception as e:
        logger.exception("解密失败: %s", e)
        return

    # 4. 发送收消息（recv ack）
    send_recvack_packet(packet, ws)

    # 5. 判断消息类型是否是 CMD 命令
    contentType = packet.get("type")
    if contentType == ContentType.CMD:
        # this.notifyCMDListeners(i);
        return


    # 尝试按 UTF-8 和 JSON 解析
    try:
        text = plain.decode("utf-8")
        logger.info("解密文本: %s", text)

        try:
            obj = json.loads(text)
            packet["payload_decoded"] = obj
            logger.debug("解密 JSON 对象: %s", json.dumps(obj, ensure_ascii=False))
        except json.JSONDecodeError:
            packet["payload_decoded"] = text

    except UnicodeDecodeError:
        # 非 UTF-8 文本，直接给 bytes
        packet["payload_decoded"] = plain
        logger.info("解密结果为二进制数据，共 %s 字节", len(plain))

    # 你可以在这里再把 packet 分发给上层业务
    return


def restHeart(ws: WebSocketWrapper, interval_ms: int = 60000):
    """
    重置心跳定时器：每 interval_ms 毫秒发送一次 PING，并根据 pingRetryCount 做重试控制。
    等价 JS 的 restHeart。
    """

    # 1) 清理历史的定时器
    if sm.heart_timer is not None:
        sm.heart_timer.cancel()
        sm.heart_timer = None

    if sm.pong_timer is not None:
        sm.pong_timer.cancel()
        sm.pong_timer = None

    # 重置重试次数
    sm.ping_retry_count = 0

    def _loop():
        # 每次 Timer 触发：
        send_ping(ws)

        if sm.ping_retry_count > sm.ping_max_retry_count:
            # 等价：
            # notifyConnectDelayListeners(9999)
            logger.warning("ping 没有响应，断开连接。")

            # 这里简单粗暴：直接关闭连接，重连逻辑交给 WebSocketWrapper
            ws.close()
            return

        elif sm.ping_retry_count > 1:
            logger.debug("第 %s 次，尝试 ping。", sm.ping_retry_count)

        # 再次安排下一轮定时
        sm.heart_timer = threading.Timer(interval_ms / 1000.0, _loop)
        sm.heart_timer.daemon = True
        sm.heart_timer.start()

    # 启动第一轮定时
    sm.heart_timer = threading.Timer(interval_ms / 1000.0, _loop)
    sm.heart_timer.daemon = True
    sm.heart_timer.start()


def send_ping(ws: WebSocketWrapper):
    """
    协议层 PING：
      - 发送一个 {packetType: PING}
      - 记录 ping_time
      - 累加 ping_retry_count
      - 启动一个 PONG 超时定时器（可选）
    """
    sm.ping_retry_count += 1
    sm.ping_time = int(time.time() * 1000)

    ping_packet = {"packetType": int(PacketType.PING)}
    raw = PacketEncoder().encode(ping_packet)

    logger.debug("发送第 %s 次 PING", sm.ping_retry_count)
    ws.send(raw)

    # ---- PONG 超时检测（可选）----
    # 例如 10 秒没收到 PONG 就认为超时
    if sm.pong_timer is not None:
        sm.pong_timer.cancel()
        sm.pong_timer = None

    def on_pong_timeout():
            logger.warning("PONG 超时（可能会触发重连逻辑）")

    timer = threading.Timer(10, on_pong_timeout)
    timer.daemon = True
    sm.pong_timer = timer
    timer.start()


if __name__ == "__main__":
    logger.info("=== 测试 derive_aes_from_connack ===")

    # ====== 你需要填写的两个东西 ======
    # 1) 真实 32 字节 DH 私钥（和 CONNECT 中 clientKey 使用的私钥一致）
    logger.info("当前 DH 私钥: %s", sm.DH_PRIVATE_KEY_BYTES.hex())

    # 2) 模拟一个 JS 收到的 CONNACK 包
    #    这是你在 JS WS 调试中打印出来的 packet
    test_connack = {
        "packetType": PacketType.CONNACK,
        "serverVersion": 3,
        "timeDiff": 123,
        "reasonCode": 1,
        "serverKey": "rVV9IGXpLDQPh0THGGWCsHderaeIxKK59sTUEoduSWk=",  # ← 这是你的真实示例
        "salt": "JJGt0CpAOTfC9c2J",  # ← 你的示例
        "nodeId": 1991060
    }

    logger.info("[测试] 模拟 CONNACK：%s", test_connack)

    try:
        tool = UUTalkTool(dh_private_key=sm.DH_PRIVATE_KEY_BYTES)
        aes_k, aes_v = tool.derive_aes_from_connack(test_connack)
    except Exception as e:
        logger.error("[错误] derive AES 失败 → %s", e)
        exit(1)

    logger.info("=== 推导结果 ===")
    logger.info("AES Key: %s", aes_k)
    logger.info("AES IV : %s", aes_v)

    logger.info("=== 长度检查 ===")
    logger.info("AES Key 长度: %s", len(aes_k))
    logger.info("AES IV  长度: %s", len(aes_v))

    logger.info("=== 测试完成 ===")
