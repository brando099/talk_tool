package com.uuutalk.talktools.core;

import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

/**
 * AESCipher 测试示例
 */
public class AESCipherTest {
    @Test
    public void testEncryptionDecryption() {
        String aesKey = "0948713da4f92b20";
        String aesIv = "JzHdWbC1Sh3JoWkD";
        AESCipher cipher = new AESCipher(aesKey, aesIv);

        String plaintext = "Hello, World!";
        String encrypted = cipher.encryption(plaintext);
        assertNotNull(encrypted);

        byte[] decrypted = cipher.decryption(encrypted.getBytes());
        String decryptedText = new String(decrypted);
        assertEquals(plaintext, decryptedText);
    }
}

