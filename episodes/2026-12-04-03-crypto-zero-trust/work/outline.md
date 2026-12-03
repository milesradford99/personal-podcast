# 选料与大纲：02-现代密码学工程与零信任鉴权体系

原文：https://app.notion.com/p/423d45e5266781bcacd4f5c425896e54

## 选料

- **一句话主题**：现代密码学与零信任鉴权在工程上其实都在做同一件事——把静态的、长期的、靠网络边界硬撑的信任，替换成带上下文绑定、短生命周期、且能随时撤销的密码学证明。
- **贯穿主线**：“信任边界与秘密的生命周期”。从单条密文开始（只防偷看不防篡改不行，还要绑定上下文 AAD），到加密密钥（不能写死，用 KMS 信封加密分层轮换），到用户登录态（JWT 签出去收不回，只能短效加轮换），再到微服务内网（静态 API Key 没人敢换，用 SPIFFE 一小时证书加 mTLS 替代），再到复杂文档与 RAG 权限（静态角色表扛不住动态继承与即时撤销，用 Zanzibar 关系图谱加 Zookie 解决）。五层架构，同一条工程主线。
- **钩子**：用最标准的 AES-256-GCM 加密数据，密钥没泄露、代码测试全绿，仅仅因为把同一个 12 字节的 Nonce 用在了两条不同消息上，攻击者拿到这两条密文，不仅能直接推回明文，还能把防篡改认证密钥反算出来，从此不用知道你的加密密钥就能任意伪造合法密文。开场抛出，在“四个坑”的坑一用底层机制（CTR 流加密异或 + GHASH 多项式求根）回收。
- **伏笔**：
  1. **AAD 与 Nonce 生日界限**：第一章拆解 AES-256-GCM 时埋下两点——原笔记 Go 代码里 `gcm.Seal` 第四个参数传了 `nil`（漏了 AAD），引出跨行密文替换风险，并在第二章 KMS `Encryption Context` 呼应；12 字节随机 Nonce 在同一把密钥下有 $2^{32}$ 次的生日碰撞上限，在第二章 KMS 信封加密的“本地 DEK 缓存上限与轮换”回收。
  2. **“无状态”与“即时撤销”的张力**：第三章对比 Redis Session 与 JWT 时，搭档质疑“为了踢人加黑名单，无状态不就破功了吗？”——在第三章用短效 Access Token + Refresh Token 轮换 + 短生命周期黑名单给出工程折中，并在第五章 Zanzibar 的 Zookie（解决分布式缓存下的“新敌人问题”）再次回收。
  3. **静态密钥三年不敢换**：开场提到微服务间写死 `INTERNAL_API_KEY` 没人敢动，在第五章 SPIFFE/SPIRE + mTLS（工作负载证明 + 1 小时自动续期证书）彻底回收。
- **留下和舍弃**：
  - 开场四个业务痛点：全部保留，但去掉原笔记里的虚构人名（“外包小王”“新人小李”“外部顾问老张”）和比喻（“城堡”“寄机密文件”），改为真实工程角色与架构表述。
  - 五大场景算法菜单表：不念表格，按业务场景拆开讲透核心取舍（密码哈希、AEAD、指纹、HMAC、非对称签名）。
  - Go 的 AES-256-GCM 代码块：不逐行念代码，提炼出 `aes.NewCipher`、`cipher.NewGCM`、`crypto/rand` 生成 12 字节 Nonce、`gcm.Seal` 拼接 Nonce 与密文，以及指出第四个参数 `nil`（AAD）的实战隐患。
  - KMS 信封加密流程图：转为口述加密/解密与轮换路径，补充工程细节。
  - Session / JWT / 双 Token / OAuth 2.1：全部保留并深化工程边界。
  - 四个坑：全部保留，深化原理与高阶变体。
  - SPIFFE/SPIRE + mTLS 与 Zanzibar ReBAC：全部保留并补全核心机制。
  - 末尾思维导图与重复小结：舍弃，收尾由搭档按主线压缩总结，主讲补一句并引出“继续阅读”中的《03-服务端安全攻防与AIAgent安全模型》。

## 发现的勘误、纠偏与补充内容

1. **补全 AEAD 中的 AAD（Associated Data）**：原笔记强调了 Tag 防篡改，但 Go 示例代码 `gcm.Seal(nonce, nonce, plaintext, nil)` 传了 `nil` 且全文未提 AAD。补充说明：不传 AAD 时，拥有数据库写权限的攻击者可以把 A 用户的密文整段复制到 B 用户字段里（跨行密文替换），解密依然通过；把 `user_id`、字段名或租户 ID 作为 AAD 绑定进 Tag 计算即可阻断。
2. **补充 AES-GCM 12 字节随机 Nonce 的 $2^{32}$ 生日界限与选型**：原笔记只强调每次用 `crypto/rand` 生成 12 字节 Nonce，但在同一把密钥下加密次数超过 NIST SP 800-38D 建议的 $2^{32}$（约 42.9 亿次）时随机碰撞概率不再可忽略。补充解法：配合信封加密定期轮换 DEK，或改用 24 字节 Nonce 的 XChaCha20-Poly1305、抗误用的 AES-GCM-SIV；同时补充 ChaCha20-Poly1305 在无 AES-NI 硬件加速环境下的性能与抗缓存时序优势。
3. **深化 Argon2id vs bcrypt 与 Ed25519 vs ECDSA**：补充 bcrypt 存在 72 字节密码截断限制且仅占约 4KB 内存，而 Argon2id 是内存硬函数（OWASP 基线推荐 19 MiB 内存、2 次迭代，生产按硬件调到 50～100ms，并用 PHC 字符串存参数以便日后平滑升级）；补充 ECDSA 签名依赖每次高质量随机数 `k`，一旦复用或偏置会直接泄露私钥，而 Ed25519 原生确定性签名更难配错。
4. **理清 KMS 信封加密的 KEK 轮换与 DEK 轮换、DEK 缓存边界与 Encryption Context**：原笔记把“轮换密钥”笼统说成“新数据用新 DEK，老数据按需惰性重加密”。纠正并区分：轮换 KEK 时 KMS 保留旧版本，可用 `ReEncrypt` 只重新包裹加密后的 DEK 而不碰几 GB 的业务密文；只有 DEK 本身怀疑泄露才需要重加密业务数据。同时补充云上标准做法是调 `GenerateDataKey`，本地缓存明文 DEK 必须同时限制 TTL 和最大加密消息数，以及 KMS 的 `Encryption Context` 本质就是 DEK 的 AAD。
5. **补全 JWT 双 Token 轮换的并发刷新竞态与前端存储**：原笔记讲了 Refresh Token Reuse Detection，但遗漏了真实业务里 SPA/App 多个并发请求同时 401 拿同一把 Refresh Token 刷新导致正常用户被误杀的坑。补充客户端 single-flight 互斥锁 + 服务端短宽限期（grace period）解法；补充 `HttpOnly; Secure; SameSite` Cookie 与 `localStorage` 的安全取舍，以及 JWKS + `kid` 公钥平滑轮换。
6. **核准 OAuth 2.1 规范状态**：明确 OAuth 2.1 目前仍是 IETF Internet-Draft（整合了 RFC 9700 等安全最佳实践），但主流身份平台已按此落地；除了砍掉 Implicit 模式，也砍掉了 ROPC（密码模式）。
7. **补全 JWT 算法混淆攻击与恒定时间比较的长度细节**：原笔记只提了 `alg: none`（现代库多已默认拦截），补充更危险的 `RS256` 改 `HS256` 算法混淆（拿服务端公开的公钥当对称密钥伪造签名），说明强制白名单的必要性；指出 JWT Payload 是 Base64URL 编码；补充 `subtle.ConstantTimeCompare` 在长度不等时会提前返回，固定长度 MAC 无碍，但比较变长 API Key 时应先做定长哈希再比对。
8. **补全 SPIFFE/SPIRE 的工作负载证明与 AuthN/AuthZ 边界**：回答“SPIRE Agent 怎么相信本地进程真的是 `order-api`”的鸡生蛋问题——靠内核级工作负载证明（Workload Attestation：UID/PID、cgroup、K8s ServiceAccount、镜像或二进制哈希）通过本地 Unix Domain Socket 发证，彻底摆脱静态引导密钥；同时点明 mTLS 只解决认证（AuthN），鉴权（AuthZ）仍需配合 Istio AuthorizationPolicy 或 OPA。
9. **补全 Zanzibar 的 Zookie（新敌人问题）与 RAG 权限过滤权衡**：原笔记称“删一条边 0 秒生效”，但分布式权限系统有副本与缓存，可能触发论文里著名的“新敌人问题（New Enemy Problem）”。补充 Zanzibar 用 Zookie 一致性令牌把文档更新版本与权限快照绑定，兼顾低延迟缓存与因果一致的即时撤销；补充企业级 RAG 里 `ListObjects` 与 top-K 候选集 `BatchCheck` 的工程折中。

## 详细大纲

### 1. 开场：四个线上事故，和一个让防篡改失效的随机数
- 原文：导语里的四个典型业务翻车场景。
- 钩子：抛出 AES-256-GCM 复用一次 Nonce 导致明文和认证密钥同时失守的反直觉后果，先不揭晓数学原因。
- 主线：点明全篇五块内容都在解决同一件事——干掉静态、长期、靠边界硬撑的秘密。
- 搭档接话：切中工程师共鸣——这些代码平时单元测试全绿，不出事谁都看不出来。

### 2. 现代算法菜单：别自己发明，也别抄过时的
- 原文：第一节算法选型表 + AEAD 原理 + Go 示例代码。
- 啊哈时刻：
  1. 密码哈希不是“加盐防彩虹表”就够了，关键是故意做慢且吃内存（Argon2id vs bcrypt 72 字节截断）。
  2. 裸 AES-CBC 为什么不安全：填充预言机攻击（Padding Oracle），改几个字节靠报错差异反推明文。
  3. 揪出原笔记 Go 代码的隐患：`gcm.Seal` 第四个参数传 `nil` 漏掉了 AAD（跨行密文替换攻击），以及 12 字节随机 Nonce 的 $2^{32}$ 生日上限（埋伏笔）。
- 搭档质疑：“既然 AES-256-GCM 这么挑 Nonce，为什么不直接全上 ChaCha20-Poly1305？还有，文件指纹用 SHA-256，接口签名为什么不能直接 `SHA256(secret + body)`？”

### 3. KMS 信封加密：那把 32 字节的密钥放哪？
- 原文：第二节 KMS 信封加密。
- 啊哈时刻：KEK 永远不出 KMS 硬件，DEK 在应用内存高速加解密大数据；厘清 KEK 轮换（`ReEncrypt` 只重包 DEK）与 DEK 轮换的区别；回收第一章伏笔——本地缓存明文 DEK 不能只设 5 分钟 TTL，必须加最大加密次数上限，否则既扩大泄露面又可能撞穿 Nonce 生日界限；KMS `Encryption Context` 呼应 AAD。
- 搭档质疑：“如果把明文 DEK 缓存在应用内存里五分钟，那这五分钟里如果我吊销了 KMS 权限，或者机器被 dump 内存了怎么办？”

### 4. 用户登录态：Session、JWT 双 Token 与 OAuth 2.1
- 原文：第三节 Session vs JWT、双 Token、OAuth 2.1。
- 啊哈时刻：
  1. 单体和中小微服务别迷信 JWT，Redis 不透明 Session 删一条记录毫秒级踢人最省心。
  2. 双 Token（短 Access + 轮换 Refresh + 旧券重用检测废掉整个家族 + 短黑名单）的工程闭环，以及实战中必须处理的“并发刷新竞态”（客户端单飞锁 + 服务端短宽限期）。
  3. OAuth 2.1 收口到 Authorization Code + PKCE（核准草案状态，砍掉 Implicit 和 ROPC）。
- 搭档质疑：“大家吹 JWT 是因为无状态，结果你为了踢人又加 Redis 黑名单、为了轮换又在库里存 Refresh Token，那不又绕回有状态了吗？”（埋下“缓存加速 vs 即时撤销”伏笔）

### 5. 工程里最致命的四个密码学与鉴权坑
- 原文：第四节四个常见坑。
- 啊哈时刻：
  1. **回收开场钩子**：拆开 AES-GCM 复用 Nonce 的 Forbidden Attack——CTR 流加密异或暴露明文，GHASH 多项式联立直接解出认证密钥 H，从此任意伪造合法密文。
  2. 快哈希存密码的算力不对等（显卡每秒几十亿次 vs Argon2id 50ms 换几百万倍破解成本）。
  3. JWT 是 Base64URL 编码不是加密，加上比 `alg: none` 更狠的 `RS256` 改 `HS256` 算法混淆攻击。
  4. `==` 时序攻击与 `subtle.ConstantTimeCompare`（补充变长 API Key 先哈希再比较，防长度泄露）。
- 搭档质疑：“公网延迟抖动动辄几十毫秒，微秒级的字符串比较耗时差，黑客在公网上真的测得出来吗？”

### 6. 进阶一：微服务零信任，用 SPIFFE 和 mTLS 干掉静态密钥
- 原文：第五节第一部分 mTLS 与 SPIFFE。
- 啊哈时刻：回收开场 `INTERNAL_API_KEY` 痛点；拆解“鸡生蛋”问题——SPIRE Agent 靠内核级工作负载证明（Workload Attestation）签发一小时 X.509 SVID，走本地 Unix Domain Socket 下发并静默续期，全程零静态引导密钥；点明 mTLS 管认证（AuthN），权限控制（AuthZ）交给策略层。
- 搭档质疑：“等一下，SPIRE Agent 凭什么相信跑在这台机器上的进程真的就是 `order-api`？要是为了拿证书还得先配一把初始化密钥，那不还是回到原点了？”

### 7. 进阶二：RBAC 撑不住时的 Zanzibar（ReBAC）与收尾
- 原文：第五节第二部分 Zanzibar ReBAC + 继续阅读。
- 啊哈时刻：把权限建模成 `(对象, 关系, 主体)` 关系图谱，删掉一条部门成员边即断掉所有继承链；回收“状态与撤销”伏笔——拆解分布式权限里的“新敌人问题”与 Zanzibar 的 Zookie 令牌，以及企业级 RAG 检索中 `BatchCheck` 的工程落点。
- 搭档质疑：“原笔记说删掉一条边，零秒内就在 RAG 检索里过滤掉。但这种全球分布式权限引擎肯定有缓存和只读副本，怎么可能真的零秒生效不读到脏缓存？”
- 收尾：搭档用几句话串联全集五层防线做总结；主讲补一句工程心法，并抛出下一集方向——《03-服务端安全攻防与AIAgent安全模型》。
