# WASM 签名器实现指南

## 概述

`WasmSigner` 类负责调用 WASM 模块进行签名。目前提供了框架代码，需要根据实际使用的 WASM 运行时库完成实现。

## 实现方案

### 方案 1: 使用 wasmtime-java（推荐）

wasmtime-java 是 wasmtime 的 Java 绑定，API 相对成熟。

#### 1. 添加依赖

在 `pom.xml` 中添加：

```xml
<dependency>
    <groupId>io.github.bytecodealliance</groupId>
    <artifactId>wasmtime</artifactId>
    <version>19.0.0</version>
</dependency>
```

#### 2. 实现代码示例

```java
import io.github.bytecodealliance.wasmtime.*;

public class WasmSigner {
    private Engine engine;
    private Store<Void> store;
    private Instance instance;
    private Memory memory;
    private Func mallocFunc;
    private Func freeFunc;
    private Func genSignatureFunc;
    
    public synchronized void init() {
        engine = new Engine();
        store = Store.create(engine);
        
        // 加载 WASM 模块
        Path wasmPath = findWasmFile();
        byte[] wasmBytes = Files.readAllBytes(wasmPath);
        Module module = Module.fromBinary(engine, wasmBytes);
        
        // 创建实例（需要处理 imports）
        instance = module.instantiate(store, new ArrayList<>());
        
        // 获取导出的函数和内存
        memory = instance.getExport("memory").memory();
        mallocFunc = instance.getExport("__wbindgen_malloc").func();
        freeFunc = instance.getExport("__wbindgen_free").func();
        genSignatureFunc = instance.getExport("gen_signature").func();
    }
    
    public String sign(String a, String timestamp, String nonce, String token) {
        // 分配内存并写入字符串
        byte[] aBytes = a.getBytes(StandardCharsets.UTF_8);
        int ptrA = allocateString(aBytes);
        
        // ... 其他参数类似处理
        
        // 调用 gen_signature
        try (Caller<Void> caller = store.caller()) {
            // 根据实际 API 调用函数
            // 注意：返回值格式需要根据 WASM 模块定义调整
        }
    }
}
```

### 方案 2: 使用 JNI 包装 wasmtime C API

如果 wasmtime-java 不可用，可以通过 JNI 直接调用 wasmtime 的 C API。

#### 1. 创建 JNI 包装

创建 C/C++ 文件 `wasm_signer_jni.c`：

```c
#include <jni.h>
#include <wasmtime.h>

JNIEXPORT jstring JNICALL
Java_com_uuutalk_talktools_services_WasmSigner_nativeSign(
    JNIEnv *env, jobject obj,
    jstring a, jstring timestamp, jstring nonce, jstring token) {
    // 实现 WASM 调用逻辑
    // ...
}
```

#### 2. 编译和链接

需要链接 wasmtime C 库，并生成 JNI 库文件。

### 方案 3: 使用 GraalVM WASM

如果使用 GraalVM，可以使用其内置的 WASM 支持。

### 方案 4: 直接实现签名算法（如果可能）

如果签名算法是标准的（如 HMAC-SHA256），可以直接在 Java 中实现：

```java
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import java.nio.charset.StandardCharsets;
import java.security.InvalidKeyException;
import java.security.NoSuchAlgorithmException;

public String sign(String a, String timestamp, String nonce, String token) {
    try {
        // 构造待签名字符串
        String message = a + timestamp + nonce + (token != null ? token : "");
        
        // 使用 HMAC-SHA256（需要确认实际的算法和密钥）
        Mac mac = Mac.getInstance("HmacSHA256");
        SecretKeySpec secretKey = new SecretKeySpec(
            "your-secret-key".getBytes(StandardCharsets.UTF_8), 
            "HmacSHA256"
        );
        mac.init(secretKey);
        
        byte[] signatureBytes = mac.doFinal(message.getBytes(StandardCharsets.UTF_8));
        return Base64.getEncoder().encodeToString(signatureBytes);
    } catch (Exception e) {
        throw new RuntimeException("签名失败", e);
    }
}
```

**注意**：这种方法需要知道实际的签名算法和密钥，可能需要逆向分析 WASM 模块。

## WASM 文件位置

WASM 文件应该位于以下位置之一：

1. `src/main/resources/assets/hmac_signer_bg.c51da387c65b1674ac48.wasm`
2. 项目根目录的 `assets/hmac_signer_bg.c51da387c65b1674ac48.wasm`
3. 运行时的相对路径 `assets/hmac_signer_bg.c51da387c65b1674ac48.wasm`

## 测试

实现完成后，可以通过以下方式测试：

```java
WasmSigner signer = new WasmSigner();
signer.init();
String signature = signer.sign("test", "1234567890", "nonce", "token");
System.out.println("Signature: " + signature);
```

## 参考资源

- wasmtime-java: https://github.com/bytecodealliance/wasmtime-java
- wasmtime 文档: https://docs.wasmtime.dev/
- GraalVM WASM: https://www.graalvm.org/latest/reference-manual/wasm/

## 注意事项

1. **wasm-bindgen**: Python 版本使用的 WASM 模块可能是用 wasm-bindgen 生成的，需要处理特定的导入/导出格式
2. **内存管理**: 需要正确管理 WASM 内存的分配和释放
3. **线程安全**: 确保 WASM 实例的访问是线程安全的
4. **错误处理**: 实现完善的错误处理机制

