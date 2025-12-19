# uutalk_globals.py
"""
保存 WebSocket 公共参数：uid, token, deviceID, proto version...
类似 JS 中 De.shared().config
"""

class UUTalkGlobalConfig:
    uid: str = ""
    token: str = ""
    device_id: str = ""
    proto_version: int = 3
    device_flag: int = 1   # 同 JS 可调整
    # channel_id = "59ae5a30bcf34c349b135b9c8fccac86"
    channel_id = "b6e2232835024a3bbf97742d44ee1f97"
    default_channel_type = 2 # 1 代表私聊 2 代表群发

GLOBAL_CONFIG = UUTalkGlobalConfig()