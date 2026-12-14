# 微信接口详细规格

HOST：`https://api.cimidata.com`
所有 POST 请求 body 为 JSON，请求头 `Content-Type: application/json`。
所有接口都要带 `access_token`（query 参数或 `Authorization: Bearer` 头）。

> 本文按 2026-10 版官方 showdoc 更新。非微信平台（网络热榜、头条爆文、微博、抖音）
> 的接口见 **`platforms.md`**。
>
> 新版文档没有给出所有接口的限流和最长响应时间；文中标注“旧版”的数值来自上一版文档，
> 仍可作为保守设置使用。

**通用响应结构**

```json
{"code": 200, "data": ..., "msg": "success"}
```

失败时：

```json
{"code": 6021, "data": null, "msg": "阅读量获取失败，请稍后再试", "status": "error"}
```

`code=200` 才是成功。**不要用 HTTP 状态码判断业务结果**——HTTP 状态码是混用的：
一部分业务错误返回 200，另一部分返回 400，token 相关返回 401，但它们的 body 结构完全一致。
永远只读 body 里的 `code` 字段。

计费的接口，响应体里会额外多一个顶层 `balance` 字段，是本次调用之后的余额。
值是整数分，除以 100 就是元（`912` 即 **9.12 元**）。

**关于价格**：本文档里各接口标注的都是**参考价**，**最终以平台的实际价格和账单为准**
（价目表见 <https://www.cimidata.com/api-service>）。
需要准确金额，优先看余额变化；旧版文档的 `GET /api/v2/user/expense` 新版未列，
账号若仍开放可以拿来核对实际消费。

---

## 目录

- [认证](#认证)
- [账号类接口](#账号类接口)
- [文章列表接口](#文章列表接口)
- [文章详情与数据接口](#文章详情与数据接口)
- [搜索接口](#搜索接口)
- [评论接口](#评论接口)
- [爆款文章接口](#爆款文章接口)
- [链接转换接口](#链接转换接口)
- [账户接口](#账户接口)
- [非微信平台接口](platforms.md) —— 网络热榜、头条爆文、微博、抖音

---

## 认证

### POST /api/v2/token

换取访问凭证。新版文档只列了 `/api/v2/token`；旧版文档还提供别名
`POST /api/token`、`POST /api/get_token`（三个地址同一个接口），客户端保留兼容。

| 参数 | 必选 | 类型 | 说明 |
|---|---|---|---|
| app_id | 是 | string | 见 SKILL.md「开始之前」 |
| app_secret | 是 | string | 见 SKILL.md「开始之前」 |

**返回**

```json
{"code": 200, "data": {"access_token": "xxx", "token": "xxx"}, "msg": "success"}
```

新版文档只返回 `access_token`；旧版文档还会返回同样值的 `token` 字段。
**有效期 7 天**，不可续期，过期后重新调用本接口。

**失败**：`code=4102`，提示 appid 无效或过期。参数缺失时 `code=1002`。

单价：免费。

---

## 账号类接口

### POST /api/v3/accounts/search —— 按关键字搜公众号

| 参数 | 必选 | 类型 | 说明 |
|---|---|---|---|
| keyword | 是 | string | 搜索关键字 |

**返回**：单次约 20 条

```json
{"code": 200, "data": {"accounts": [
  {"avatar": "...", "biz": "MzYzNjMyMzE0Mg==", "description": "...",
   "nickname": "青海区域医疗中心", "username": "gh_4575e82f0e96", "wxid": "gh_4575e82f0e96"}
]}, "msg": "success"}
```

参考单价 0.10 元。限流：无。**最长响应时间 4 秒**（旧版文档）。
超时或搜不到时 `code=1002`，`msg=没有找到结果，请稍后再试`（不计费）。

---

### POST /api/v2/accounts/detail —— 公众号详情

别名：`POST /api/v2/accounts/search`（两个路径指向同一个接口，属旧版文档口径）。

| 参数 | 必选 | 类型 | 说明 |
|---|---|---|---|
| nickname | 是 | string | 公众号昵称 |

**新版文档只列了 `nickname` 一个入参。** 要按 `biz` 查基础信息请用
`POST /api/v2/accounts/basic`。旧版文档说这个接口也接受 `biz`，客户端保留了兼容，
但不要把 `biz` 当主路径。

**返回**

```json
{"code": 200, "data": {
  "username": "zhengfu", "wxid": "gh_xxxx", "biz": "MzA4MDA0MzcwMA==",
  "description": "...", "avatar": "http://...", "follower_count": 2309769,
  "month_read_avg": 72378, "nickname": "中国政府网",
  "register_at": "2018-01-01"
}, "msg": "success"}
```

- `follower_count` 是预估粉丝数，`month_read_avg` 是平均阅读量。
- `register_at` 可能是 `"早于2018-01-01"` 这种非标准日期字符串，解析时要容错。
- 旧版文档还提到 `verify_info`（主体认证信息），新版未列；返回里如果有再取。

参考单价 0.04 元。**最长响应时间 10 秒**（旧版文档）。
从没查过的账号返回 `1004 未找到数据，请确认账号是否存在，30秒后重试`——
新版文档建议**等约 1 分钟**再重试。

---

### POST /api/v2/accounts/basic —— 通过 biz 拿基础信息

| 参数 | 必选 | 类型 | 说明 |
|---|---|---|---|
| biz | 是 | string | 公众号 biz |

**返回**

```json
{"code": 200, "data": {"username": "...", "wxid": "gh_xxxx", "biz": "...",
  "description": "...", "avatar": "...", "nickname": "中国政府网"}, "msg": "success"}
```

新版文档只列了 `wxid` / `avatar` / `biz` / `nickname`；`username`、`description`
是旧版文档里出现过的字段，实际返回有就取，没有别强求。

参考单价 0.05 元。

---

## 文章列表接口

### POST /api/v2/articles/current —— 当天发文

| 参数 | 必选 | 类型 | 说明 |
|---|---|---|---|
| wxid | 是 | string | 公众号原始 ID（`gh_`/`wx` 开头） |
| nickname | 否 | string | 公众号昵称 |

**新版文档要求 `wxid` 和 `nickname` 至少提供一个，并且优先用 `wxid` 查找。**
旧版文档还支持 `biz`，客户端保留了兼容参数，但新版没列，尽量别用。

用 `nickname` 首次查询可能返回错误，**等约 30 秒后重试**通常就能拿到。

**返回裸数组**：

```json
{"code": 200, "data": [
  {"title": "...", "cover": "...", "content_url": "...",
   "idx": 1, "published_at": "2023-05-17T02:02:17", "digest": "..."}
], "msg": "success"}
```

- `idx` 是发文位置，1 = 头条、2 = 次条，以此类推。
- `published_at` 是 ISO 格式（`2023-05-17T02:02:17`），**不带时区**。
- 当天还没有数据时接口会实时获取，**最长响应时间 5 秒**（旧版文档）。
- 传 `nickname` 但查不到这个账号 → `1004 未找到数据，请确认账号是否存在或使用wxid`。

参考单价 0.04 元。**限流 1 次/秒**（新版文档）。

---

### POST /api/v2/articles/history —— 历史发文（可翻页）

| 参数 | 必选 | 类型 | 说明 |
|---|---|---|---|
| wxid | 是 | string | 公众号原始 ID |
| last_id | 否 | string | 翻页游标，用上一次返回的 `last_id` |

**新版文档只列 `wxid` + `last_id`。** 旧版文档还支持 `nickname` / `id`，
客户端保留了兼容参数，但新项目请直接用 `wxid`。

**返回**

```json
{"code": 200, "data": {
  "items": [
    {"title": "...", "cover": "...", "content_url": "...", "idx": 1,
     "published_at": "2025-05-13T19:31:59", "digest": "...", "source_url": ""}
  ],
  "last_id": "CAMQHBjs6PnBBiAeOJjf28EGQAFIAVAA"
}, "msg": "success"}
```

- 每页约 10 条（最近若干次发文）。
- **`last_id` 为 `null` 表示到底了**，停止翻页。
- 首次请求不传 `last_id` 即为第一页。
- 新版文档提醒：**第一次查询可能返回错误，等约 1 分钟后重试通常就能正常返回。**

参考单价 0.05 元。限流：**3 次/秒 + 120 次/分钟**（按 token 身份计，旧版文档）。
**最长响应时间 15 秒**（旧版文档）——客户端超时务必 ≥ 20 秒。

**失败时 `code=5300 文章列表获取失败，请稍后再试`，不计费，可以重试。**
翻页时请把 `last_id` 放进 body（也支持放 query string，但 body 更稳）。

---

## 文章详情与数据接口

### POST /api/v3/articles/detail —— 文章正文 HTML（推荐）

| 参数 | 必选 | 类型 | 说明 |
|---|---|---|---|
| url | 是 | string | 文章链接 |
| need_text | 否 | bool | 是否额外返回纯文本，默认 false |

**返回**

```json
{"code": 200, "data": {
  "html": "<div class=\"rich_media_content\" id=\"js_content\">...</div>",
  "plain_text": "纯文本内容..."
}, "msg": "success", "balance": 912}
```

- `html` **只包含正文部分**，`<script>` 已被剔除。
- `plain_text` 仅在 `need_text=true` 时返回。
- 已删除的文章 → `5022 文章内容获取失败，该文章可能已删除`。
- 拿不到内容 → `5022 文章内容获取失败，请检查链接是否正确`。

参考单价 0.01 元。限流 **2 次/秒**（按 IP 计，旧版文档）。**最长响应时间 20 秒**（旧版文档）。

---

### POST /api/v2/articles/detail —— 文章完整页面 HTML

| 参数 | 必选 | 类型 | 说明 |
|---|---|---|---|
| url | 是 | string | 文章链接 |

**返回** `{"html": "..."}`。这里的 `html` 是**整页 HTML，包含 JS 代码和页面框架**，
不是纯正文。

参考单价 0.01 元。限流 **2 次/秒**（旧版文档）。

> 需要正文内容请优先用 v3 的 `/api/v3/articles/detail`，返回的 HTML 更干净。

---

### POST /api/v2/articles/info —— 从链接拿账号 + 文章信息 + 正文

| 参数 | 必选 | 类型 | 说明 |
|---|---|---|---|
| url | 是 | string | 文章链接 |
| need_text | 否 | bool | 该接口忽略此参数，纯文本不返回 |

**返回**

```json
{"code": 200, "data": {
  "account": {"username": "...", "wxid": "gh_xxxx", "biz": "...",
              "description": "...", "avatar": "...", "nickname": "..."},
  "article": {"author": "...", "title": "...", "cover": "...", "digest": "...",
              "published_at": "2026-07-30T11:53:01", "copyright_stat": 100,
              "body": "<div class=\"rich_media_content\">...</div>"}
}, "msg": "success"}
```

- 一次调用同时解决"这是哪个号的文章"和"正文是什么"，比 `detail` 划算。
- 已删除的文章 → `5022 文章信息获取失败，该文章可能已删除`。

参考单价 0.02 元。限流 **2 QPS**（新版文档，旧版写的是 3 次/秒）。

---

### POST /api/v2/articles/data —— 阅读量 / 点赞 / 在看

| 参数 | 必选 | 类型 | 说明 |
|---|---|---|---|
| url | 是 | string | 文章链接 |

**返回**

```json
{"code": 200, "data": {"read_num": 55881, "like_num": 88, "old_like_num": 273},
 "msg": "success", "balance": 912}
```

- `read_num` 阅读数、`old_like_num` 点赞数、`like_num` 在看数。
  **注意 `like_num` 是在看不是点赞**，命名反直觉，容易搞混。
- 返回体可能包含额外的字段，只取你需要的即可。
- 接口自身失败会自动重试一次（各 5 秒），仍失败则 `6021 阅读量获取失败，请稍后再试`。
- **`code=6021` 不计费**，可以安全重试。

参考单价 0.02 元。新版文档限流 **3 次/秒**；旧版文档另有 **120 次/分钟**，
客户端保守保留后者的约束。

---

### POST /api/v2/articles/data2 —— 再加评论数和分享数

| 参数 | 必选 | 类型 | 说明 |
|---|---|---|---|
| url | 是 | string | 文章链接 |

**返回**

```json
{"code": 200, "data": {"read_num": 144, "like_num": 4, "old_like_num": 7,
  "comment_count": 3, "share_num": 15}, "msg": "success", "balance": 912}
```

比 `data` 多 `comment_count`（评论数）和 `share_num`（分享转发数），参考单价贵 0.01 元，
成功率也更高一些。

> 新版**价目表标题**写的是“阅读量、点赞、在看数、评论数、分享数、赞赏数”，
> 但接口文档的返回字段只列了阅读量、点赞、在看、评论数、分享数，没有赞赏数。
> 不要向用户承诺一定有赞赏数；如果实际响应里带了，再按字段取。

参考单价 0.03 元。限流 **3 次/秒**。失败同样是 `6021`，不计费。

---

### POST /api/v2/articles/extract —— 提取封面图

| 参数 | 必选 | 类型 | 说明 |
|---|---|---|---|
| url | 是 | string | 文章链接 |

**返回** `{"cover": "https://mmbiz.qpic.cn/..."}`。

链接无效时 `1002 链接无效，请检查链接是否正确`。

参考单价 0.01 元（旧版文档）。**新版价目表没有单列这个接口**，
实际是否计费以账单为准，不要假设它免费。

---

## 搜索接口

### POST /api/v3/articles/search —— 微信搜一搜

| 参数 | 必选 | 类型 | 说明 |
|---|---|---|---|
| keyword | 是 | string | 搜索关键字（超 200 字符会被截断） |
| page | 否 | int | 页码，**1 ~ 5**，默认 1 |

**返回**

```json
{"code": 200, "data": {"items": [{
  "content_url": "...", "title": "想学<em class=\"highlight\">Python</em>语言...",
  "published_at": "2024-12-30T10:39:59", "nickname": "Python易学社",
  "username": "gh_f929eaa7e5f6", "cover": "https://mmbiz.qpic.cn/..."
}]}, "msg": "success"}
```

- 返回字段：`content_url` / `title` / `published_at` / `nickname` / `username` / `cover`。
- `title` 里带 `<em class="highlight">` 高亮标签，用之前要清洗。
- 搜索无结果或超时 → `1004 搜索失败，请稍后重试`（不计费）。

参考单价 0.05 元。**最长响应时间 5 秒**（旧版文档）。新版文档未列限流。
**只有 v3 支持翻页。**

---

### POST /api/v2/articles/search —— 库内搜索

| 参数 | 必选 | 类型 | 说明 |
|---|---|---|---|
| keyword | 是 | string | 搜索关键字 |

**返回**

```json
{"code": 200, "data": {"items": [
  {"content_url": "...", "title": "...", "published_at": "2023-02-22T08:58:45"}
]}, "msg": "success"}
```

- **只返回 3 个字段**，没有公众号信息和摘要。
- 只搜近 180 天的库内文章，按标题匹配（旧版文档口径）。
- ⚠️ **`page` 参数会被忽略**，永远返回第 1 页（20 条）。要翻页用 v3。
  — 这是旧版文档的说明；新版文档没有列 `page` 参数，行为可能变化，使用前先验证。

参考单价 0.02 元。

---

## 评论接口

### POST /api/v3/articles/comments —— 实时文章评论

| 参数 | 必选 | 类型 | 说明 |
|---|---|---|---|
| url | 是 | string | 文章链接 |
| buffer | 否 | string | 翻页游标，用上一次返回的 `buffer` |

**返回**

```json
{"code": 200, "data": {
  "comments": [{
    "content": "评论内容", "content_id": "21231231231",
    "create_time": "2024-09-23 08:20:45", "like_num": 3,
    "logo_url": "http://...", "nick_name": "智能控制-九俊楚子",
    "country_name": "中国", "province_name": "广东",
    "reply_list": [{"content": "...", "create_time": "2024-09-23 09:41:50",
                    "logo_url": "...", "nick_name": "...", "reply_like_num": 0}]
  }],
  "buffer": "xxxxx"
}, "msg": "success", "balance": 912}
```

- `create_time` 是 `YYYY-MM-DD HH:MM:SS` 格式的**字符串**，不是 ISO 格式。
- `buffer` 为空表示没有下一页。
- 新版文档的请求参数只列了 `url`，但在返回字段里仍有 `buffer`；把 `buffer` 作为翻页参数
  传回去是旧版文档的用法，客户端保留。若翻页不生效，改用每次重新请求并按内容去重。
- 失败情况：`5100 文章可能已删除，无法获取评论`、
  `5100 获取评论失败，该文章可能未开启评论或文章已删除`、
  `5100 获取评论失败，请稍后再试`。

参考单价 0.03 元。限流 **3 次/秒**（旧版文档）。**建议超时 ≥ 30 秒。**

---

## 爆款文章接口

### POST /api/v2/hot/articles —— 微信爆款文章

| 参数 | 必选 | 类型 | 说明 |
|---|---|---|---|
| category | 否 | string | 分类，见下方对照表 |
| read_num | 否 | int | 最低阅读量 |
| published_at | 否 | datetime | 最早发布时间 |
| last_id | 否 | int | 分页 ID，传上一次返回的 `last_id` |

**返回**

```json
{"code": 200, "data": {
  "items": [{
    "id": 68306521, "title": "...", "content_url": "...",
    "cover": "...", "published_at": "2025-12-18T19:22:53",
    "copyright_stat": 100, "except_value": 1, "hotness": 2846,
    "is_first": 1, "like_num": 27, "old_like_num": 37,
    "read_num": 19902, "share_num": 9, "nickname": "趣享百科视界"
  }],
  "last_id": 4564799
}, "msg": "success"}
```

- 每页 20 条。`last_id` 为 `null` 表示到底。
- `hotness` 是热度分，`except_value` 是相对该号平均阅读的倍数（取整）。
- ⚠️ `copyright_stat` 的口径在新旧文档里不一致：爆款接口文档写 **`101` = 原创、其他 = 非原创**，
  `articles/info` 文档写 **`11` = 原创、`100` = 非原创**。两边唯一一致的是 `100` 表示非原创；
  判断原创前先用实际样本核对，别硬编码单个值。

**分类对照**：`xiaolvshu`(贴图) `yuer`(育儿) `keji`(科技) `tiyu`(体育健身) `caijing`(财经)
`meishi`(美食) `yiliao`(医疗) `yule`(娱乐) `qinggan`(情感) `lishi`(历史) `junshi`(军事国际)
`shishang`(美妆时尚) `wenhua`(文化) `qiche`(汽车) `youxi`(游戏) `lvyou`(旅游) `fangchan`(房产)
`jiangkang`(健康养生) `zhichang`(职场) `sheying`(摄影) `zixun`(资讯热点) `jiaoyu`(教育)
`biancheng`(开发者) `dianying`(影视) `meizhuang`(美妆) `shenghuo`(生活) `shuma`(数码)
`meiti`(媒体) `mengchong`(宠物) `sannong`(三农) `xingzuo`(星座命理) `gaoxiao`(搞笑)
`dongman`(动漫) `jiaju`(家居) `kexue`(科学) `yingxiao`(商业营销) `chuangye`(个人成长)
`bizhi`(壁纸头像) `falv`(法律) `minsheng`(民生) `wenan`(文案) `tizhi`(体制) `wenzhai`(文摘)
`ai`(AI) `other`(其它)

参考单价 0.10 元。新版文档未列限流，客户端按 3 次/秒兜底。

---

### POST /api/v2/10w/articles —— 10w+ 爆款文章

参数同 `hot/articles`（`category` / `published_at` / `last_id`），但**不支持 `read_num`**
（阅读量固定 ≥ 100000），返回字段和结构完全一致。
`category` 里 `xiaolvshu` 的含义是"小绿书"而非"贴图"。

参考单价 0.10 元。新版文档未列限流，客户端按 3 次/秒兜底。

---

## 链接转换接口

### POST /api/v2/articles/long2short —— 长链转短链

| 参数 | 必选 | 类型 | 说明 |
|---|---|---|---|
| url | 是 | string | 微信长链接 |

**返回** `{"url": "https://mp.weixin.qq.com/s/iBeu5VMS22prSvCbmil9KQ"}`。

- 用途：把带 `poc_token` 等参数、会重定向的链接转成可直连抓取的形式。
- 转换失败 → `1003 链接转换失败，请稍后重试`（不计费）。
- ⚠️ **同一个链接重复转换会重复计费**，转换结果请在本地缓存。

参考单价 0.01 元。**限流 1 次/秒**（新版文档）。**最长响应时间 10 秒**（旧版文档）。

---

### POST /api/v2/sougou2wechat —— 搜狗临时链接转微信永久链接

| 参数 | 必选 | 类型 | 说明 |
|---|---|---|---|
| url | 是 | string | 搜狗临时链接，形如 `https://mp.weixin.qq.com/s?src=11&timestamp=...&signature=...` |

**返回** `{"url": "http://mp.weixin.qq.com/s?__biz=...&mid=...&idx=...&sn=..."}`。

- 转换失败 → `1003 链接转换超时，请稍后重试`（不计费）。
- ⚠️ 同一个链接重复转换会重复计费，结果请本地缓存。

参考单价 0.03 元。**限流 1 次/秒**（新版文档）。**最长响应时间 10 秒**（旧版文档）。

---

## 账户接口

### GET /api/v2/user/balance —— 查余额

**返回**

```json
{"code": 200, "data": {"balance": 30, "month_fee": 1250, "last_30d_fee": 3400}, "msg": "success"}
```

新版文档只列了 `balance` 一个字段；`month_fee`（本月消费）和 `last_30d_fee`（近 30 天消费）
是旧版文档里的字段，实际返回有就取。所有值都是整数分，除以 100 就是元（`912` 即 **9.12 元**）。

单价：免费。不过计费接口的响应体里本来就带 `balance`，日常监控直接用那个就行。

---

### GET /api/v2/user/expense —— 消费明细（旧版接口）

> 新版官方文档没有列出这个接口，也没有出现在新版价目表里。先确认你的账号还能调用；
> 如果返回 404 / 1002，就改用余额变化或官网账单核对成本。

| 参数 | 必选 | 类型 | 说明 |
|---|---|---|---|
| page | 否 | int | 页码，默认 1 |
| size | 否 | int | 每页条数，1~100，默认 50 |
| start_at | 否 | date | 开始日期 |
| end_at | 否 | date | 结束日期 |
| endpoint_no | 否 | int | 按接口编号过滤 |
| next_id | 否 | int | 翻页游标 |

**返回**

```json
{"code": 200, "data": {
  "items": [{"request_no": 1780000123, "endpoint_name": "阅读量",
             "fee": -2, "request_at": "2026-09-14T10:00:00", "req_path": "/api/v2/articles/data"}],
  "total": 100, "next_id": 456
}, "msg": "success"}
```

`fee` **负数表示扣费**，正数是充值/赠送。

单价：免费。
