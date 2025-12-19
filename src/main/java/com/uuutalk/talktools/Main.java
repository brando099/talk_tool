package com.uuutalk.talktools;

import com.uuutalk.talktools.config.UUTalkGlobalConfig;
import com.uuutalk.talktools.logging.Logging;
import com.uuutalk.talktools.services.UuutalkApiClient;
import com.uuutalk.talktools.uutalk.UUTalkClient;
import org.slf4j.Logger;

import java.util.Map;

/**
 * 主入口类
 */
public class Main {
    private static final Logger logger = Logging.getLogger(Main.class);
    private static final UUTalkGlobalConfig GLOBAL_CONFIG = new UUTalkGlobalConfig();

    public static void main(String[] args) {
        Logging.setupLogging();

        try {
            // 1. 扫码登录
            UuutalkApiClient apiClient = new UuutalkApiClient();
            logger.info("开始扫码登录流程...");
            Map<String, Object> loginResp = apiClient.runQrLoginFlow(2.0f, 180);
            logger.info("登录成功, loginResp: {}", loginResp);

            String uid = (String) loginResp.get("uid");
            String token = (String) loginResp.get("token");

            if (uid == null || token == null) {
                throw new RuntimeException("登录返回中缺少 uid/token: " + loginResp);
            }

            // 更新全局配置
            GLOBAL_CONFIG.uid = uid;
            GLOBAL_CONFIG.token = token;
            GLOBAL_CONFIG.username = (String) loginResp.get("username");
            GLOBAL_CONFIG.avatar = (String) loginResp.get("avatar");
            GLOBAL_CONFIG.shortNo = (String) loginResp.get("short_no");

            logger.info("扫码登录成功：uid={}, token={}", uid, token);

            // 2. 启动 WebSocket 客户端
            logger.info("准备连接 IM WebSocket 服务...");
            UUTalkClient.runWsClient(uid, token);

        } catch (Exception e) {
            logger.error("发生错误", e);
            System.exit(1);
        }
    }
}

