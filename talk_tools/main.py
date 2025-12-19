# main.py
"""Scan login then start the UUTalk websocket client."""

from talk_tools.config.uutalk_globals import GLOBAL_CONFIG
from talk_tools.logging import get_logger, setup_logging
from talk_tools.services.uutalk_api import UuutalkApiClient
from talk_tools.uutalk.uutalk_client import run_ws_client

setup_logging()
logger = get_logger(__name__)

# -------------------------
# 全局保存 IM 连接所需信息
# -------------------------


def main():
    # 1. 扫码登录
    api_client = UuutalkApiClient()

    # logger.info("开始扫码登录流程...")
    # login_resp = api_client.run_qr_login_flow()
    # logger.info("登录成功,login_resp: %s", login_resp)

    login_resp = {
        'app_id': '', 
        'avatar': 'users/88d0888477c54cf9b128cefc0ad8dc71/avatar', 
        'im_pub_key': '', 
        'name': '狂野山峰', 
        'short_no': '1U1WXZQLVC', 
        'token': '3f27cfa6702d4d33a2bb9a87bf62448c', 
        'uid': '88d0888477c54cf9b128cefc0ad8dc71', 
        'username': '008618617150740'
        }

    # login_resp:
    # {'app_id': '', 'avatar': '...', 'im_pub_key': '', 'name': '狂野山峰',
    #  'short_no': '1U1WXZQLVC', 'token': '3f27...', 'uid': '88d0...', 'username': '0086...'}

    uid = login_resp.get("uid")
    token = login_resp.get("token")

    if not uid or not token:
        raise RuntimeError(f"[MAIN] 登录返回中缺少 uid/token: {login_resp}")

    # ---------------------------
    # 更新全局配置
    # ---------------------------
    GLOBAL_CONFIG.uid = uid
    GLOBAL_CONFIG.token = token
    GLOBAL_CONFIG.username = login_resp.get("username")
    GLOBAL_CONFIG.avatar = login_resp.get("avatar")
    GLOBAL_CONFIG.short_no = login_resp.get("short_no")

    logger.info("扫码登录成功：uid=%s, token=%s", uid, token)

    # 2. 启动 WebSocket 客户端
    logger.info("准备连接 IM WebSocket 服务...")
    run_ws_client(uid=uid, token=token)


if __name__ == "__main__":
    main()
