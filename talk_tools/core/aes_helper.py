import base64
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad, unpad


class AESCipher:
    """
    完全统一加密 / 解密，等价于 JS v.shared() 里的：
    - AES.encrypt
    - AES.decrypt
    - encryption2 (Array→string→AES.encrypt)
    """

    def __init__(self, aes_key: str, aes_iv: str):
        self.aes_key_bytes = aes_key.encode("utf-8")
        self.aes_iv_bytes = aes_iv.encode("utf-8")

    # -------------------------------
    #  AES 加密（明文字符串 → Base64）
    # -------------------------------
    def encryption(self, plaintext: str) -> str:
        """
        CryptoJS:
        AES.encrypt(
            Utf8.parse(plaintext),
            Utf8.parse(key),
            { iv: Utf8.parse(iv), mode: CBC, padding: Pkcs7 }
        ).toString();
        """
        pt_bytes = plaintext.encode("utf-8")

        cipher = AES.new(self.aes_key_bytes, AES.MODE_CBC, iv=self.aes_iv_bytes)
        padded = pad(pt_bytes, AES.block_size)
        ciphertext = cipher.encrypt(padded)

        return base64.b64encode(ciphertext).decode("ascii")

    # ------------------------------------------
    # encryption2：Uint8Array → 字符串 → 加密
    # ------------------------------------------
    def encryption2(self, e) -> str:
        """
        JS:
            const t = String.fromCharCode.apply(null, Array.from(e));
            const n = decodeURIComponent(escape(t));
            return this.encryption(n);
        """
        if isinstance(e, str):
            text = e
        else:
            b = bytes(e)
            text = b.decode("utf-8")

        return self.encryption(text)

    # -------------------------------
    #  AES 解密（Base64 → 明文字节）
    # -------------------------------
    def decryption(self, payload_bytes: bytes) -> bytes:
        """
        JS decryption:
            b64_text = uintToString(Array.from(payload))
            cipher = AES.decrypt(Base64.parse(b64_text), key, iv, CBC)
        """
        # Uint8Array → base64 字符串
        b64_text = payload_bytes.decode("utf-8")

        cipher_bytes = base64.b64decode(b64_text)

        cipher = AES.new(self.aes_key_bytes, AES.MODE_CBC, iv=self.aes_iv_bytes)
        padded_plain = cipher.decrypt(cipher_bytes)

        plain_bytes = unpad(padded_plain, AES.block_size)

        # 返回 bytes（等价于 JS 的 Uint8Array）
        return plain_bytes