# Talk Tools - Java 版本

这是 Python 版本的 Talk Tools 项目的 Java 转换版本。

## 项目结构

```
src/main/java/com/uuutalk/talktools/
├── core/              # 核心模块
│   ├── AESCipher.java
│   ├── PacketEncoder.java
│   ├── PacketDecoder.java
│   ├── PacketType.java
│   ├── ContentType.java
│   ├── ReasonCode.java
│   ├── SendSetting.java
│   ├── RecvSetting.java
│   ├── UUTalkTool.java
│   ├── PacketByteBuffer.java
│   └── DecodeBuffer.java
├── config/            # 配置
│   └── UUTalkGlobalConfig.java
├── services/          # HTTP API 客户端
│   ├── UuutalkApiClient.java
│   └── UuutalkConfig.java
├── ws/                # WebSocket
│   ├── WebSocketWrapper.java
│   └── ShareManager.java
├── handler/           # 消息处理
│   └── UUTalkOnMessage.java
├── uutalk/            # UUTalk 客户端
│   └── UUTalkClient.java
├── logging/           # 日志
│   └── Logging.java
└── Main.java          # 主入口
```

## 依赖

项目使用 Maven 管理依赖，主要依赖包括：

- **OkHttp**: HTTP 客户端和 WebSocket
- **BouncyCastle**: 加密库（AES、X25519）
- **Jackson**: JSON 处理
- **SLF4J + Logback**: 日志
- **ZXing**: 二维码生成（可选）

## 构建和运行

### 构建项目

```bash
mvn clean compile
```

### 运行

```bash
mvn exec:java -Dexec.mainClass="com.uuutalk.talktools.Main"
```

或者打包后运行：

```bash
mvn package
java -jar target/talk-tools-0.1.0.jar
```

## 注意事项

### 1. WASM 签名功能

Python 版本使用了 WASM 模块进行签名，Java 版本中 `UuutalkApiClient.sign()` 方法目前是占位实现。需要：

- 使用 JNI 调用 WASM 模块
- 或使用 GraalVM 的 WASM 支持
- 或重新实现签名算法

### 2. 二维码显示

`UuutalkApiClient.printQrConsole()` 方法需要实现二维码的终端显示，可以使用 ZXing 库。

### 3. 线程安全

某些共享状态（如 `ShareManager`）在多线程环境下需要注意同步。

### 4. 错误处理

Java 版本使用了异常处理，与 Python 的异常处理方式略有不同。

## 与 Python 版本的差异

1. **类型系统**: Java 是静态类型，需要明确的类型声明
2. **异常处理**: Java 使用 checked/unchecked 异常
3. **WASM 支持**: Java 需要额外配置才能调用 WASM
4. **异步处理**: WebSocket 回调使用接口而非函数指针
5. **包管理**: 使用 Maven 而非 pip

## 待完成功能

- [ ] 实现 WASM 签名调用
- [ ] 实现二维码终端显示
- [ ] 完善消息发送功能
- [ ] 添加单元测试
- [ ] 完善错误处理和重连逻辑

## 许可证

与 Python 版本相同，请参考 LICENSE 文件。

