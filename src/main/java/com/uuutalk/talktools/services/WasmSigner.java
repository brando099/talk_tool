package com.uuutalk.talktools.services;

import com.uuutalk.talktools.logging.Logging;
import io.github.bytecodealliance.wasmtime.*;
import org.slf4j.Logger;

import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.List;

/**
 * WASM 签名器
 * 基于 Python 版本的实现，使用 wasmtime-java 调用 WASM 模块
 */
public class WasmSigner {
    private static final Logger logger = Logging.getLogger(WasmSigner.class);
    private static final String WASM_FILE_NAME = "hmac_signer_bg.c51da387c65b1674ac48.wasm";
    
    private Engine engine;
    private Store<Void> store;
    private Instance instance;
    private Memory memory;
    private Func mallocFunc;
    private Func freeFunc;
    private Func genSignatureFunc;
    private boolean initialized = false;
    
    /**
     * 初始化 WASM 模块
     */
    public synchronized void init() {
        if (initialized) {
            return;
        }
        
        try {
            Path wasmPath = findWasmFile();
            if (wasmPath == null || !Files.exists(wasmPath)) {
                logger.error("未找到 WASM 文件: {}", WASM_FILE_NAME);
                throw new RuntimeException("WASM 文件不存在: " + WASM_FILE_NAME);
            }
            
            // 创建 Engine 和 Store
            engine = new Engine();
            store = Store.create(engine);
            
            // 加载 WASM 模块
            byte[] wasmBytes = Files.readAllBytes(wasmPath);
            Module module = Module.fromBinary(engine, wasmBytes);
            
            // 为所有 import 创建简单的 stub（大部分 wasm-bindgen 的辅助函数不会在我们的路径上用到）
            List<Extern> imports = new ArrayList<>();
            for (WasmImportType importType : module.imports()) {
                if (importType instanceof WasmImportType.Function) {
                    // 函数类型 import - 创建占位函数
                    WasmImportType.Function funcType = (WasmImportType.Function) importType;
                    Func stubFunc = Func.new_(store, funcType.type(), (caller, args) -> {
                        // 简单占位函数，直接返回 null 或 0
                        return new Val[0];
                    });
                    imports.add(Extern.fromFunc(stubFunc));
                } else if (importType instanceof WasmImportType.Memory) {
                    // 内存类型 import
                    WasmImportType.Memory memType = (WasmImportType.Memory) importType;
                    Memory mem = Memory.new_(store, memType.type());
                    imports.add(Extern.fromMemory(mem));
                } else {
                    throw new RuntimeException("Unsupported wasm import type: " + importType.getClass());
                }
            }
            
            // 创建实例
            instance = module.instantiate(store, imports);
            
            // 获取导出的函数和内存
            memory = instance.getExport("memory").memory();
            mallocFunc = instance.getExport("__wbindgen_malloc").func();
            freeFunc = instance.getExport("__wbindgen_free").func();
            genSignatureFunc = instance.getExport("gen_signature").func();
            
            initialized = true;
            logger.info("WASM 模块初始化成功");
        } catch (Exception e) {
            logger.error("初始化 WASM 失败", e);
            throw new RuntimeException("WASM 初始化失败", e);
        }
    }
    
    /**
     * 查找 WASM 文件路径
     */
    private Path findWasmFile() {
        // 1. 从 resources 目录查找
        InputStream is = getClass().getResourceAsStream("/assets/" + WASM_FILE_NAME);
        if (is != null) {
            try {
                is.close();
                return Paths.get(getClass().getResource("/assets/" + WASM_FILE_NAME).toURI());
            } catch (Exception e) {
                logger.warn("无法从 resources 加载 WASM 文件", e);
            }
        }
        
        // 2. 从项目根目录的 assets 目录查找
        Path projectPath = Paths.get(System.getProperty("user.dir"));
        Path assetsPath = projectPath.resolve("assets").resolve(WASM_FILE_NAME);
        if (Files.exists(assetsPath)) {
            return assetsPath;
        }
        
        // 3. 从相对路径查找
        Path relativePath = Paths.get("assets", WASM_FILE_NAME);
        if (Files.exists(relativePath)) {
            return relativePath;
        }
        
        return null;
    }
    
    /**
     * 在 WASM 内存中分配字符串
     * 对应 Python 的 _wasm_alloc_str
     */
    private long[] wasmAllocStr(String s) {
        if (s == null || s.isEmpty()) {
            return new long[]{0, 0};
        }
        
        byte[] bytes = s.getBytes(StandardCharsets.UTF_8);
        int length = bytes.length;
        
        try {
            // __wbindgen_malloc 的参数个数在不同构建中可能不同，这里根据实际类型自适应
            FuncType mallocType = mallocFunc.type(store);
            int nparams = mallocType.params().size();
            
            long ptr;
            if (nparams == 1) {
                // 常见签名：fn __wbindgen_malloc(size: usize) -> *mut u8
                Val[] result = mallocFunc.call(store, new Val[]{Val.fromI32(length)});
                ptr = result[0].i32() & 0xFFFFFFFFL; // 转换为无符号 long
            } else if (nparams == 2) {
                // 有些版本是：fn __wbindgen_malloc(size: usize, align: usize) -> *mut u8
                Val[] result = mallocFunc.call(store, new Val[]{Val.fromI32(length), Val.fromI32(1)});
                ptr = result[0].i32() & 0xFFFFFFFFL;
            } else {
                throw new RuntimeException("Unexpected __wbindgen_malloc param count: " + nparams);
            }
            
            // 写入内存
            memory.write(store, bytes, ptr);
            
            return new long[]{ptr, length};
        } catch (Exception e) {
            logger.error("WASM malloc 失败", e);
            throw new RuntimeException("WASM malloc 失败", e);
        }
    }
    
    /**
     * 从 WASM 内存读取字符串并释放
     * 对应 Python 的 _wasm_read_str
     */
    private String wasmReadStr(long ptr, int length) {
        if (ptr == 0 || length == 0) {
            return "";
        }
        
        try {
            // 读取内存
            byte[] bytes = new byte[length];
            memory.read(store, bytes, ptr);
            
            // 同样自适应 __wbindgen_free 的参数个数
            FuncType freeType = freeFunc.type(store);
            int nparams = freeType.params().size();
            
            if (nparams == 3) {
                // 常见签名：fn __wbindgen_free(ptr: *mut u8, size: usize, align: usize)
                freeFunc.call(store, new Val[]{
                    Val.fromI32((int) ptr),
                    Val.fromI32(length),
                    Val.fromI32(1)
                });
            } else if (nparams == 2) {
                // 有些构建可能只有 ptr/size 两个参数
                freeFunc.call(store, new Val[]{
                    Val.fromI32((int) ptr),
                    Val.fromI32(length)
                });
            } else {
                throw new RuntimeException("Unexpected __wbindgen_free param count: " + nparams);
            }
            
            return new String(bytes, StandardCharsets.UTF_8);
        } catch (Exception e) {
            logger.error("WASM read string 失败", e);
            throw new RuntimeException("WASM read string 失败", e);
        }
    }
    
    /**
     * 生成签名
     * 对应 Python 的 sign 方法
     * 
     * @param a 参与签名的第一个参数
     * @param timestamp 时间戳
     * @param nonce 随机数
     * @param token 令牌（可选）
     * @return 签名字符串
     */
    public String sign(String a, String timestamp, String nonce, String token) {
        if (!initialized) {
            init();
        }
        
        try {
            // 分配字符串到 WASM 内存
            long[] ptrA = wasmAllocStr(a);
            long[] ptrTs = wasmAllocStr(timestamp);
            long[] ptrNonce = wasmAllocStr(nonce);
            long[] ptrTok = wasmAllocStr(token != null ? token : "");
            
            // 调用 gen_signature 函数
            // 参数：ptr_a, len_a, ptr_ts, len_ts, ptr_nonce, len_nonce, ptr_tok, len_tok
            Val[] result = genSignatureFunc.call(store, new Val[]{
                Val.fromI32((int) ptrA[0]),
                Val.fromI32((int) ptrA[1]),
                Val.fromI32((int) ptrTs[0]),
                Val.fromI32((int) ptrTs[1]),
                Val.fromI32((int) ptrNonce[0]),
                Val.fromI32((int) ptrNonce[1]),
                Val.fromI32((int) ptrTok[0]),
                Val.fromI32((int) ptrTok[1])
            });
            
            // result expected to be a 2-element array [ptr, len]
            long outPtr = result[0].i32() & 0xFFFFFFFFL;
            int outLen = result[1].i32();
            
            // 读取结果字符串
            String signature = wasmReadStr(outPtr, outLen);
            
            logger.debug("sign inputs: a={}, timestamp={}, nonce={}, token={}, signature={}",
                    a, timestamp, nonce, token, signature);
            
            return signature;
        } catch (Exception e) {
            logger.error("WASM 签名失败", e);
            throw new RuntimeException("签名失败", e);
        }
    }
}
