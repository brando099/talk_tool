from __future__ import annotations

import ctypes
import json
import time
import uuid
from datetime import datetime, timezone
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Dict, Optional

import requests
from urllib.parse import quote
from wasmtime import Func, FuncType, Instance, Memory, MemoryType, Module, Store

from talk_tools.logging import get_logger

try:
    import qrcode  # type: ignore
except ImportError:  # pragma: no cover - 提示用户安装依赖
    qrcode = None


BASE_URL = "https://apii.uuutalk.cc/v1"
WEB_ORIGIN = "https://web.uuutalk.co"
logger = get_logger(__name__)

class LoginStatus(str, Enum):
    WAIT_SCAN = "waitScan"
    SCANNED = "scanned"
    AUTHED = "authed"
    EXPIRED = "expired"


@dataclass
class UuutalkConfig:
    api_key: str = "1"
    feature_version: str = "1.3.15"
    # 模拟 localStorage.deviceId，可以自己写到本地文件持久化
    client_uuid: Optional[str] = None
    client_ip: Optional[str] = "103.36.25.141"
    os: str = "WEB"
    user_agent: str = (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/142.0.0.0 Safari/537.36"
    )
    server_time_offset: int = 240  # 对应 e._serverTimeOffset，这里先用 0


class UuutalkApiClient:
    def __init__(
        self,
        config: Optional[UuutalkConfig] = None,
        session: Optional[requests.Session] = None,
        token_callback=None,
    ):
        self.config = config or UuutalkConfig()
        self.session = session or requests.Session()
        self.token_callback = token_callback  # 对应 e.config.tokenCallback

        # 模拟 localStorage.deviceId，如果没传就生成一个
        if not self.config.client_uuid:
            self.config.client_uuid = str(uuid.uuid4())

        self._wasm_store = None
        self._wasm_instance = None
        self._wasm_memory = None
        self._wasm_malloc = None
        self._wasm_free = None
        self._wasm_gen_signature = None

    def _init_wasm(
        self,
        wasm_path: str | Path | None = None,
    ):
        """
        初始化 wasm 实例，只初始化一次。
        这里会自动根据模块的 imports 创建占位的 host 函数/内存，
        解决 "expected N imports, found 0" 的问题。
        """
        if self._wasm_instance is not None:
            return

        if wasm_path is None:
            wasm_path = (
                Path(__file__)
                .resolve()
                .parents[2]
                / "assets"
                / "hmac_signer_bg.c51da387c65b1674ac48.wasm"
            )
        wasm_path = Path(wasm_path)
        if not wasm_path.exists():
            raise FileNotFoundError(f"未找到 WASM 文件: {wasm_path}")

        store = Store()
        module = Module.from_file(store.engine, str(wasm_path))

        # 为所有 import 创建简单的 stub（大部分 wasm-bindgen 的辅助函数不会在我们的路径上用到）
        imports: list = []
        for imp in module.imports:
            ty = imp.type
            # 函数类型 import
            if isinstance(ty, FuncType):
                def _stub(*args):
                    # 简单占位函数，直接返回 None
                    return None
                imports.append(Func(store, ty, _stub))
            # 内存类型 import
            elif isinstance(ty, MemoryType):
                imports.append(Memory(store, ty))
            else:
                raise RuntimeError(f"Unsupported wasm import type: {imp.module}.{imp.name} -> {ty}")

        instance = Instance(store, module, imports)

        self._wasm_store = store
        self._wasm_instance = instance
        exports = instance.exports(store)

        # 这些导出名称基于 wasm-bindgen 的常见模式，如果这里 KeyError，可以 print(exports) 看实际名字
        self._wasm_memory = exports["memory"]
        self._wasm_malloc = exports["__wbindgen_malloc"]
        self._wasm_free = exports["__wbindgen_free"]
        self._wasm_gen_signature = exports["gen_signature"]

    def _wasm_alloc_str(self, s: str) -> tuple[int, int]:
        if s is None:
            return 0, 0
        b = s.encode("utf-8")
        length = len(b)

        # __wbindgen_malloc 的参数个数在不同构建中可能不同，这里根据实际类型自适应
        malloc_ty = self._wasm_malloc.type(self._wasm_store)
        nparams = len(malloc_ty.params)
        if nparams == 1:
            # 常见签名：fn __wbindgen_malloc(size: usize) -> *mut u8
            ptr = self._wasm_malloc(self._wasm_store, length)
        elif nparams == 2:
            # 有些版本是：fn __wbindgen_malloc(size: usize, align: usize) -> *mut u8
            ptr = self._wasm_malloc(self._wasm_store, length, 1)
        else:
            raise RuntimeError(f"Unexpected __wbindgen_malloc param count: {nparams}")

        raw_ptr = self._wasm_memory.data_ptr(self._wasm_store)
        base_addr = ctypes.addressof(raw_ptr.contents)
        buf_type = ctypes.c_char * length
        buf = buf_type.from_address(base_addr + ptr)
        buf[:] = b
        return ptr, length

    def _wasm_read_str(self, ptr: int, length: int) -> str:
        raw_ptr = self._wasm_memory.data_ptr(self._wasm_store)
        base_addr = ctypes.addressof(raw_ptr.contents)
        buf_type = ctypes.c_char * length
        buf = buf_type.from_address(base_addr + ptr)
        b = bytes(buf)

        # 同样自适应 __wbindgen_free 的参数个数
        free_ty = self._wasm_free.type(self._wasm_store)
        nparams = len(free_ty.params)
        if nparams == 3:
            # 常见签名：fn __wbindgen_free(ptr: *mut u8, size: usize, align: usize)
            self._wasm_free(self._wasm_store, ptr, length, 1)
        elif nparams == 2:
            # 有些构建可能只有 ptr/size 两个参数
            self._wasm_free(self._wasm_store, ptr, length)
        else:
            raise RuntimeError(f"Unexpected __wbindgen_free param count: {nparams}")

        return b.decode("utf-8")

    # ======== 核心：Python 版 sign（基于 wasm 实现）========
    def sign(self, a: str, timestamp: str, nonce: str, token: str) -> str:
        self._init_wasm()
        ptr_a, len_a = self._wasm_alloc_str(a)
        ptr_ts, len_ts = self._wasm_alloc_str(timestamp)
        ptr_nonce, len_nonce = self._wasm_alloc_str(nonce)
        ptr_tok, len_tok = self._wasm_alloc_str(token or "")
        result = self._wasm_gen_signature(
            self._wasm_store, ptr_a, len_a, ptr_ts, len_ts, ptr_nonce, len_nonce, ptr_tok, len_tok
        )
        # result expected to be a 2-element list or tuple [ptr, len]
        out_ptr, out_len = result[0], result[1]
        signature = self._wasm_read_str(out_ptr, out_len)

        logger.debug(
            "sign inputs: a=%s, timestamp=%s, nonce=%s, token=%s, signature=%s",
            a,
            timestamp,
            nonce,
            token,
            signature,
        )

        return signature

    # ======== JS 里的 customEncode，大概率等价 encodeURIComponent ========
    @staticmethod
    def custom_encode(value: str) -> str:
        # encodeURIComponent 默认保留 -_.!~*'()
        return quote(value, safe="-_.!~*'()")

    # ======== 构造参与签名的第一个参数 a =========
    def build_a_string(
        self,
        method: str,
        params: Optional[Dict[str, Any]] = None,
        data: Optional[Any] = None,
        url: Optional[str] = None,
    ) -> str:
        """
        和拦截器逻辑保持一致：
        - GET + params: key=val&key2=val2，用 customEncode 编码
        - GET 且无 params: 从 url 里拿 queryString（这里简单处理）
        - 非 GET + data 是对象: JSON.stringify(data)
        - 非 GET + data 是字符串: "{}"
        - 其它: "{}"
        """
        method = (method or "GET").lower()

        if method == "get":
            if params:
                parts = []
                for k, v in params.items():
                    k_enc = self.custom_encode(str(k))
                    v_enc = self.custom_encode(str(v))
                    parts.append(f"{k_enc}={v_enc}")
                return "&".join(parts)
            else:
                # 简单从 url 中截 queryString
                if url and "?" in url:
                    return url.split("?", 1)[1]
                return ""
        else:
            if data is not None:
                if isinstance(data, (dict, list)):
                    # JS JSON.stringify 默认无空格
                    return json.dumps(data, separators=(",", ":"))
                elif isinstance(data, str):
                    # 拦截器里 data 是字符串时，a = "{}"
                    return "{}"
                else:
                    return "{}"
            else:
                return "{}"

    # ======== 组装请求头（拦截器翻译版）========
    def build_headers(
        self,
        method: str,
        url_path: str,
        params: Optional[Dict[str, Any]] = None,
        data: Optional[Any] = None,
        token: Optional[str] = None,
    ) -> Dict[str, str]:

        headers = {
            "accept": "application/json, text/plain, */*",
            "accept-language": "zh-CN,zh;q=0.9",
            "cache-control": "no-cache",
            "origin": WEB_ORIGIN,
            "os": self.config.os,
            "pragma": "no-cache",
            "referer": WEB_ORIGIN + "/",
            "user-agent": self.config.user_agent,
            "x-feature-version": self.config.feature_version,
            "x-api-key": self.config.api_key,
        }

        # tokenCallback
        if self.token_callback:
            tkn = self.token_callback() or ""
        else:
            tkn = token or ""

        if tkn:
            headers["token"] = tkn

        # x-client-ip
        if self.config.client_ip:
            headers["x-client-ip"] = self.config.client_ip

        # x-uuid (设备 ID)
        headers["x-uuid"] = self.config.client_uuid

        # x-timestamp
        ts = int(time.time() * 1000 + self.config.server_time_offset)
        ts_str = str(ts)
        headers["x-timestamp"] = ts_str

        # x-nonce
        nonce = str(uuid.uuid4())
        headers["x-nonce"] = nonce

        # 构造 a
        full_url = BASE_URL + url_path
        a = self.build_a_string(method, params=params, data=data, url=full_url)

        # x-signature
        sig = self.sign(a, ts_str, nonce, tkn)
        headers["x-signature"] = sig

        return headers

    # ======== 1. 获取 UUID + 二维码 =========
    def get_login_uuid(self) -> dict:
        """
        GET /v1/user/loginuuid
        返回示例:
        {
            "qrcode": "https://api.uuutalk.cc/v1/qrcode/xxxx",
            "uuid":   "xxxx"
        }
        """
        path = "/user/loginuuid"
        method = "GET"
        headers = self.build_headers(method=method, url_path=path)

        url = BASE_URL + path

        resp = self.session.get(url, headers=headers, timeout=10)
        logger.info("loginuuid status=%s", resp.status_code)
        resp.raise_for_status()
        return resp.json()

    # ======== 2. 轮询扫码状态 =========
    def get_login_status(self, uuid_: str) -> dict:
        """
        GET /v1/user/loginstatus?uuid=...
        返回示例:
        {"app_id":"wukongchat","pub_key":"","status":"waitScan", ...}
        扫码后可能带 uid，确认后带 auth_code
        """
        path = "/user/loginstatus"
        method = "GET"
        params = {"uuid": uuid_}
        headers = self.build_headers(method=method, url_path=path, params=params)

        url = BASE_URL + path
        resp = self.session.get(url, headers=headers, params=params, timeout=15)
        logger.info("loginstatus status=%s", resp.status_code)
        resp.raise_for_status()
        return resp.json()

    # ======== 3. 使用 auth_code 完成登录 =========
    def login_with_auth_code(self, auth_code: str) -> dict:
        """
        POST /v1/user/login_authcode/{auth_code}
        """
        path = f"/user/login_authcode/{auth_code}"
        method = "POST"
        data = None  # 前端看起来是空 body，对应 a="{}"
        headers = self.build_headers(method=method, url_path=path, data=data)

        url = BASE_URL + path
        resp = self.session.post(url, headers=headers, timeout=10)
        logger.info("login_authcode status=%s", resp.status_code)
        resp.raise_for_status()
        return resp.json()

    # ======== 4. 一键走完整扫码登录流程 =========
    def run_qr_login_flow(self, poll_interval: float = 2.0, timeout: int = 180) -> dict:
        """
        1) 请求 loginuuid → 获取 uuid 与 qrcode URL
        2) 打印二维码 URL，你用手机 APP 扫码
        3) 循环轮询 loginstatus，直到 status=authed
        4) 拿到 auth_code，调用 login_authcode 完成登录
        """
        # 1. 获取 uuid
        uuid_info = self.get_login_uuid()
        uuid_ = uuid_info["uuid"]
        qrcode_url = uuid_info["qrcode"]

        logger.info("获取到登录 UUID: %s", uuid_)
        self.print_qr_console(qrcode_url)

        start = time.time()
        last_status = None
        auth_code = None

        # 2. 轮询扫码状态
        while True:
            if time.time() - start > timeout:
                raise TimeoutError("扫码登录超时")

            status_resp = self.get_login_status(uuid_)
            status = status_resp.get("status")
            if status != last_status:
                logger.info("当前扫码状态: %s", status)
                last_status = status

            if status == LoginStatus.WAIT_SCAN.value:
                # 等待用户扫码
                time.sleep(poll_interval)
                continue
            elif status == LoginStatus.SCANNED.value:
                uid = status_resp.get("uid")
                if uid:
                    logger.info("已扫码，UID=%s，等待手机确认...", uid)
                time.sleep(poll_interval)
                continue
            elif status == LoginStatus.AUTHED.value:
                # 手机确认后，应该有 auth_code
                auth_code = status_resp.get("auth_code")
                logger.info("手机确认登录，auth_code=%s", auth_code)
                if not auth_code:
                    raise RuntimeError("authed 状态未返回 auth_code，请抓包确认字段名")
                break
            elif status == LoginStatus.EXPIRED.value:
                raise RuntimeError("二维码已过期，请重新开始登录流程")
            else:
                logger.warning("未知状态或返回：%s", status_resp)
                time.sleep(poll_interval)

        # 3. 用 auth_code 完成登录
        login_resp = self.login_with_auth_code(auth_code)
        logger.info("扫码登录完成")
        return login_resp

    def print_qr_console(self, url: str):
        """
        控制台打印更小号的 ASCII 二维码
        """
        if qrcode is None:
            raise RuntimeError("缺少 qrcode 依赖，请先运行 pip install -r requirements.txt")

        logger.info("控制台输出二维码，请扫码")

        # 使用最小合适版本 + 无边框 + tty 模式，尽可能压缩尺寸
        qr = qrcode.QRCode(
            version=None,  # 让库自动选择能容纳数据的最小版本
            box_size=1,    # 每个模块占用 1 个字符宽度
            border=0,      # 去掉边框进一步压缩整体大小
        )
        qr.add_data(url)
        qr.make(fit=True)

        # tty=True 使用半块字符压缩高度，整体占用更小
        qr.print_ascii(tty=True, invert=True)

        logger.info("二维码输出完毕")

    # ======== 5. 拉取好友列表 =========
    def sync_friends(
        self,
        token: Optional[str] = None,
        version: str | int | None = None,
        api_version: int = 1,
        limit: int = 10000,
    ) -> dict:
        """
        GET /v1/friend/sync

        :param token: 鉴权 token，默认从 token_callback 获取
        :param version: 增量版本号，可传空字符串或数字
        :param api_version: 默认 1（与抓包参数一致）
        :param limit: 拉取条数上限
        """
        path = "/friend/sync"
        method = "GET"
        params: Dict[str, Any] = {
            "version": "" if version is None else version,
            "api_version": api_version,
            "limit": limit,
        }
        headers = self.build_headers(method=method, url_path=path, params=params, token=token)

        url = BASE_URL + path
        resp = self.session.get(url, headers=headers, params=params, timeout=15)
        logger.info("friend/sync status=%s", resp.status_code)
        resp.raise_for_status()
        return resp.json()

    # ======== 6. 获取 OSS STS 临时凭证（用于直传/分片上传等）========
    def get_file_sts(self, token: Optional[str] = None) -> dict:
        """
        GET /v1/file/sts

        你抓包的 curl 对应：
          curl 'https://apii.uuutalk.cc/v1/file/sts' ...

        注意：我们的 BASE_URL 是 https://api.uuutalk.cc/v1（少了一个 i）。
        如果你的环境确实需要 apii 域名，请把 BASE_URL 改成对应域名，或在这里做域名切换。
        """
        path = "/file/sts"
        method = "GET"

        # 复用拦截器逻辑生成签名头（x-timestamp/x-nonce/x-signature 等）
        headers = self.build_headers(method=method, url_path=path, token=token)

        # 补充抓包里出现但对签名无影响的头（可选，但便于对齐前端）
        headers.setdefault("x-package", "com.uuutalk.im")

        url = BASE_URL + path
        resp = self.session.get(url, headers=headers, timeout=15)
        logger.info("file/sts status=%s", resp.status_code)
        resp.raise_for_status()

        data = resp.json()

        # 方便调用方判断是否过期：把 ISO8601 的 expiration 解析成时间戳（秒）
        # 示例: 2025-12-16T10:42:36Z
        exp = data.get("expiration")
        if exp:
            try:
                # 兼容 Z 结尾
                dt = datetime.fromisoformat(exp.replace("Z", "+00:00"))
                data["expiration_ts"] = int(dt.timestamp())
            except Exception:
                # 解析失败就忽略，不影响原始字段
                pass

        return data


if __name__ == "__main__":
    client = UuutalkApiClient()

    # 这里会在 sign 里打印 a / timestamp / nonce，方便你对照前端调试
    try:
        # login_resp = client.run_qr_login_flow()
        # token = login_resp.get("token")
        # logger.info("login ok, uid=%s", login_resp.get("uid"))
        #
        # if not token:
        #     raise RuntimeError(f"登录结果缺少 token: {login_resp}")
        token = "3f27cfa6702d4d33a2bb9a87bf62448c"
        sts = client.get_file_sts(token=token)
        print("file/sts resp: ", sts)
        logger.info("file/sts resp: %s", sts)

    except NotImplementedError as e:
        logger.error("请先实现 sign() 里的真实签名逻辑: %s", e)
    except Exception as e:  # pragma: no cover
        logger.error("发生错误: %s", e)
