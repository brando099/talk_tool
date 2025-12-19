package com.uuutalk.talktools.services;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.uuutalk.talktools.logging.Logging;
import okhttp3.*;
import org.slf4j.Logger;

import java.io.IOException;
import java.io.InputStream;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.*;
import java.util.concurrent.TimeUnit;

// WASM 相关导入（根据实际使用的 wasmtime-java 版本调整）
// import io.github.bytecodealliance.wasmtime.*;

/**
 * UUTalk API 客户端
 * 注意：WASM 签名功能需要额外实现（可通过 JNI 或 GraalVM）
 */
public class UuutalkApiClient {
    private static final Logger logger = Logging.getLogger(UuutalkApiClient.class);
    private static final String BASE_URL = "https://apii.uuutalk.cc/v1";
    private static final String WEB_ORIGIN = "https://web.uuutalk.co";

    private final UuutalkConfig config;
    private final OkHttpClient client;
    private final ObjectMapper objectMapper;

    // WASM 签名器
    private WasmSigner wasmSigner;

    public UuutalkApiClient() {
        this(new UuutalkConfig());
    }

    public UuutalkApiClient(UuutalkConfig config) {
        this.config = config;
        this.client = new OkHttpClient.Builder()
                .connectTimeout(10, TimeUnit.SECONDS)
                .readTimeout(15, TimeUnit.SECONDS)
                .build();
        this.objectMapper = new ObjectMapper();

        if (config.getClientUuid() == null || config.getClientUuid().isEmpty()) {
            config.setClientUuid(UUID.randomUUID().toString());
        }
        
        // 初始化 WASM 签名器（延迟初始化）
        wasmSigner = new WasmSigner();
    }

    /**
     * 签名方法（基于 WASM 实现）
     */
    private String sign(String a, String timestamp, String nonce, String token) {
        try {
            return wasmSigner.sign(a, timestamp, nonce, token);
        } catch (Exception e) {
            logger.error("签名失败", e);
            return "placeholder_signature";
        }
    }

    /**
     * 自定义编码（等价 encodeURIComponent）
     */
    private String customEncode(String value) {
        try {
            return URLEncoder.encode(value, StandardCharsets.UTF_8.toString())
                    .replace("+", "%20")
                    .replace("%21", "!")
                    .replace("%27", "'")
                    .replace("%28", "(")
                    .replace("%29", ")")
                    .replace("%7E", "~");
        } catch (Exception e) {
            return value;
        }
    }

    /**
     * 构造参与签名的第一个参数 a
     */
    private String buildAString(String method, Map<String, String> params, Object data, String url) {
        method = method != null ? method.toUpperCase() : "GET";

        if ("GET".equals(method)) {
            if (params != null && !params.isEmpty()) {
                List<String> parts = new ArrayList<>();
                for (Map.Entry<String, String> entry : params.entrySet()) {
                    String kEnc = customEncode(entry.getKey());
                    String vEnc = customEncode(entry.getValue());
                    parts.add(kEnc + "=" + vEnc);
                }
                return String.join("&", parts);
            } else {
                if (url != null && url.contains("?")) {
                    return url.split("\\?", 2)[1];
                }
                return "";
            }
        } else {
            if (data != null) {
                try {
                    if (data instanceof Map || data instanceof List) {
                        return objectMapper.writeValueAsString(data);
                    } else if (data instanceof String) {
                        return "{}";
                    }
                } catch (Exception e) {
                    logger.error("Failed to serialize data", e);
                }
            }
            return "{}";
        }
    }

    /**
     * 组装请求头
     */
    private Map<String, String> buildHeaders(String method, String urlPath, Map<String, String> params, Object data, String token) {
        Map<String, String> headers = new HashMap<>();
        headers.put("accept", "application/json, text/plain, */*");
        headers.put("accept-language", "zh-CN,zh;q=0.9");
        headers.put("cache-control", "no-cache");
        headers.put("origin", WEB_ORIGIN);
        headers.put("os", config.getOs());
        headers.put("pragma", "no-cache");
        headers.put("referer", WEB_ORIGIN + "/");
        headers.put("user-agent", config.getUserAgent());
        headers.put("x-feature-version", config.getFeatureVersion());
        headers.put("x-api-key", config.getApiKey());

        if (token != null && !token.isEmpty()) {
            headers.put("token", token);
        }

        if (config.getClientIp() != null && !config.getClientIp().isEmpty()) {
            headers.put("x-client-ip", config.getClientIp());
        }

        headers.put("x-uuid", config.getClientUuid());

        long ts = System.currentTimeMillis() + config.getServerTimeOffset();
        String tsStr = String.valueOf(ts);
        headers.put("x-timestamp", tsStr);

        String nonce = UUID.randomUUID().toString();
        headers.put("x-nonce", nonce);

        String fullUrl = BASE_URL + urlPath;
        String a = buildAString(method, params, data, fullUrl);

        String sig = sign(a, tsStr, nonce, token);
        headers.put("x-signature", sig);

        return headers;
    }

    /**
     * 获取登录 UUID 和二维码
     */
    public Map<String, Object> getLoginUuid() throws IOException {
        String path = "/user/loginuuid";
        Map<String, String> headers = buildHeaders("GET", path, null, null, null);

        Request request = new Request.Builder()
                .url(BASE_URL + path)
                .headers(Headers.of(headers))
                .get()
                .build();

        try (Response response = client.newCall(request).execute()) {
            if (!response.isSuccessful()) {
                throw new IOException("Unexpected code " + response);
            }
            return objectMapper.readValue(response.body().string(), Map.class);
        }
    }

    /**
     * 轮询扫码状态
     */
    public Map<String, Object> getLoginStatus(String uuid) throws IOException {
        String path = "/user/loginstatus";
        Map<String, String> params = new HashMap<>();
        params.put("uuid", uuid);
        Map<String, String> headers = buildHeaders("GET", path, params, null, null);

        HttpUrl url = HttpUrl.parse(BASE_URL + path).newBuilder()
                .addQueryParameter("uuid", uuid)
                .build();

        Request request = new Request.Builder()
                .url(url)
                .headers(Headers.of(headers))
                .get()
                .build();

        try (Response response = client.newCall(request).execute()) {
            if (!response.isSuccessful()) {
                throw new IOException("Unexpected code " + response);
            }
            return objectMapper.readValue(response.body().string(), Map.class);
        }
    }

    /**
     * 使用 auth_code 完成登录
     */
    public Map<String, Object> loginWithAuthCode(String authCode) throws IOException {
        String path = "/user/login_authcode/" + authCode;
        Map<String, String> headers = buildHeaders("POST", path, null, "{}", null);

        Request request = new Request.Builder()
                .url(BASE_URL + path)
                .headers(Headers.of(headers))
                .post(RequestBody.create("{}", MediaType.get("application/json")))
                .build();

        try (Response response = client.newCall(request).execute()) {
            if (!response.isSuccessful()) {
                throw new IOException("Unexpected code " + response);
            }
            return objectMapper.readValue(response.body().string(), Map.class);
        }
    }

    /**
     * 一键走完整扫码登录流程
     */
    public Map<String, Object> runQrLoginFlow(float pollInterval, int timeout) throws IOException, InterruptedException {
        // 1. 获取 uuid
        Map<String, Object> uuidInfo = getLoginUuid();
        String uuid = (String) uuidInfo.get("uuid");
        String qrcodeUrl = (String) uuidInfo.get("qrcode");

        logger.info("获取到登录 UUID: {}", uuid);
        printQrConsole(qrcodeUrl);

        long start = System.currentTimeMillis();
        String lastStatus = null;
        String authCode = null;

        // 2. 轮询扫码状态
        while (true) {
            if (System.currentTimeMillis() - start > timeout * 1000L) {
                throw new IOException("扫码登录超时");
            }

            Map<String, Object> statusResp = getLoginStatus(uuid);
            String status = (String) statusResp.get("status");
            if (!status.equals(lastStatus)) {
                logger.info("当前扫码状态: {}", status);
                lastStatus = status;
            }

            if ("waitScan".equals(status)) {
                Thread.sleep((long) (pollInterval * 1000));
                continue;
            } else if ("scanned".equals(status)) {
                String uid = (String) statusResp.get("uid");
                if (uid != null) {
                    logger.info("已扫码，UID={}，等待手机确认...", uid);
                }
                Thread.sleep((long) (pollInterval * 1000));
                continue;
            } else if ("authed".equals(status)) {
                authCode = (String) statusResp.get("auth_code");
                logger.info("手机确认登录，auth_code={}", authCode);
                if (authCode == null || authCode.isEmpty()) {
                    throw new RuntimeException("authed 状态未返回 auth_code");
                }
                break;
            } else if ("expired".equals(status)) {
                throw new RuntimeException("二维码已过期，请重新开始登录流程");
            } else {
                logger.warn("未知状态或返回：{}", statusResp);
                Thread.sleep((long) (pollInterval * 1000));
            }
        }

        // 3. 用 auth_code 完成登录
        Map<String, Object> loginResp = loginWithAuthCode(authCode);
        logger.info("扫码登录完成");
        return loginResp;
    }

    private void printQrConsole(String url) {
        logger.info("控制台输出二维码，请扫码: {}", url);
        // TODO: 使用 ZXing 生成二维码并打印到控制台
    }
}

