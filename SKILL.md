---
name: cimidata-gzh-collect
description: 用次幂数据（CimiData）API 采集微信公众号数据——查公众号、拉当天/历史发文列表、抓文章正文、取阅读量/点赞/在看/评论/分享数、搜文章、拉爆款文章。同一套 API 也支持抖音作品/评论/搜索、微博搜索与详情、头条爆文和全网热榜；用户提到次幂/cimidata 并要求这些平台的数据时同样适用。当用户提到「次幂数据」「次幂API」「cimidata」「api.cimidata.com」，或提供 app_id/app_secret，或要求获取公众号文章、公众号发文、阅读量、在看数、10w+爆文时，都要使用本 skill。用户说「帮我采集某个公众号」「爬一下这个号的最近发文」「这篇文章的数据是多少」并且给了公众号名字或 mp.weixin.qq.com 链接时，同样适用——即使他没有明说是用次幂数据。
---

# 次幂数据 API — 公众号数据采集

次幂数据提供微信公众号数据的商业接口。客户用 `app_id` / `app_secret` 换取 token，
再调用接口拿公众号和文章数据。**所有数据按次计费**（单位：元），余额不足会直接拒绝服务。

同一套接口还覆盖**抖音、微博、头条爆文和全网热榜**，见下方「其它平台」和
`references/platforms.md`。

> 本文档按 2026-10 版官方 showdoc 更新：新增其它平台接口，并修正了部分旧版参数说明。

- **HOST**：`https://api.cimidata.com`
- **POST 请求**：body 必须是 JSON，请求头必须带 `Content-Type: application/json`
- 微信接口参数表见 `references/endpoints.md`，其它平台见 `references/platforms.md`，
  错误码见 `references/errors.md`，现成的调用封装见 `scripts/cimidata_client.py`

## 开始之前：先确认有没有 app_id 和 app_secret

这个 skill 的一切调用都需要一对 `app_id` / `app_secret`。**动手写任何代码之前，
先确认用户手上有没有。**

如果用户还没提供、或者不确定有没有，把这个获取流程告诉他（几分钟就能办完）：

1. 注册并登录 <https://www.cimidata.com>
2. 打开 <https://www.cimidata.com/api-service> 开通 API 服务
3. 在该页面创建 `app_id` 和密钥

拿到之后再往下走。

**需要联系客服**时，让用户打开 <https://www.cimidata.com/api-service>，
页面上有「添加客服微信」的二维码，扫码即可。

## 认证

```http
POST /api/v2/token
Content-Type: application/json

{"app_id": "xxxxxxxxxx", "app_secret": "yyyyyyyyyyyyyyyyyyyy"}
```

返回 `data.access_token`，**有效期 7 天**。后续请求二选一携带：

- query 参数：`?access_token=xxxxx`
- 请求头：`Authorization: Bearer xxxxx`

**token 要缓存复用。** 它 7 天才过期，每次调用前都重新获取纯属浪费。客户端脚本已经内置了缓存。

凭据无效时 `/api/v2/token` 返回 `code=4102`。

## 公众号采集的主线

绝大多数采集需求都是这五步。**顺序很重要**——第 2 步拿到的 `wxid` 是后面几步的钥匙。

```
1. 换取 token            POST /api/v2/token                           免费
2. 定位公众号             POST /api/v3/accounts/search  {keyword}      0.10元 → 拿到 wxid / username
   └─ 已知 wxid 或 biz 就跳过这步
3. 拿发文列表
   ├─ 当天发文           POST /api/v2/articles/current  {wxid}         0.04元
   └─ 历史发文           POST /api/v2/articles/history  {wxid, last_id} 0.05元（翻页）
4. 逐篇取详情（按需）
   ├─ 正文 HTML          POST /api/v3/articles/detail   {url}          0.01元
   ├─ 阅读量+点赞+在看    POST /api/v2/articles/data     {url}          0.02元
   ├─ 上面全部+评论+分享  POST /api/v2/articles/data2    {url}          0.03元
   └─ 评论列表           POST /api/v3/articles/comments {url, buffer}   0.03元
```

> 上图里的金额是**参考价**，实际以平台的实际价格和账单为准，详见下面「计费规则」。


### 关于 `wxid`、`username`、`biz` 的区别

三个 ID 看着像，用途完全不能互换，用错了会拿不到数据：

- **`wxid`**（`gh_` 或 `wx` 开头）——`current` / `history` 用它定位账号。最常用。
- **`username`**（微信号，如 `zhengfu`）——接口会一并返回，但采集流程用的是 `wxid`，别混用。
- **`biz`**（`MzA4MDA0MzcwMA==` 形式）——`accounts/basic` 用它。可从文章长链接的 `__biz` 参数直接拿到。

取 `wxid` 的两个快捷方式：打开 <https://www.cimidata.com/tools/wxid> 查询；或打开公众号文章
页面源码（Ctrl+U），搜 `var user_name`，`gh` / `wx` 开头的那串就是。


## 接口选型速查

| 要做的事 | 接口 | 参考单价 |
|---|---|---|
| 按名字搜公众号 | `POST /api/v3/accounts/search` | 0.10元 |
| 公众号详情（预估粉丝、月均阅读、注册时间） | `POST /api/v2/accounts/detail` | 0.04元 |
| 已知 biz 拿基础信息 | `POST /api/v2/accounts/basic` | 0.05元 |
| 当天发文 | `POST /api/v2/articles/current` | 0.04元 |
| 历史发文（可翻页） | `POST /api/v2/articles/history` | 0.05元 |
| 文章正文 HTML | `POST /api/v3/articles/detail` | 0.01元 |
| 文章正文（含页面 JS 的完整 HTML） | `POST /api/v2/articles/detail` | 0.01元 |
| 链接 → 账号+文章信息+正文 | `POST /api/v2/articles/info` | 0.02元 |
| 阅读量/点赞/在看 | `POST /api/v2/articles/data` | 0.02元 |
| 再加评论数、分享数 | `POST /api/v2/articles/data2` | 0.03元 |
| 文章评论 | `POST /api/v3/articles/comments` | 0.03元 |
| 文章封面图 | `POST /api/v2/articles/extract` | 0.01元（价目表未单列） |
| 搜文章（微信搜一搜，可翻页） | `POST /api/v3/articles/search` | 0.05元 |
| 搜文章（库内搜索） | `POST /api/v2/articles/search` | 0.02元 |
| 爆款文章 / 10w+ | `POST /api/v2/hot/articles`、`/api/v2/10w/articles` | 0.10元 |
| 长链转短链 | `POST /api/v2/articles/long2short` | 0.01元 |
| 搜狗临时链转永久链 | `POST /api/v2/sougou2wechat` | 0.03元 |
| 查余额 | `GET /api/v2/user/balance` | 免费 |

> 表里是**参考价**，**最终以平台的实际价格和账单为准**
> （价目表见 <https://www.cimidata.com/api-service>）。
> 别把这里的数字写死进成本核算——要算准确成本，看 `/api/v2/user/balance` 的余额变化；
> 旧版文档还提供 `GET /api/v2/user/expense` 消费明细，新版文档未列，账号若仍开放可以优先用。

参数、返回字段、限流、最长响应时间的完整规格见 **`references/endpoints.md`**。

## 其它平台（同一套 API）

| 要做的事 | 接口 | 参考单价 |
|---|---|---|
| 全网热榜（微博/知乎/百度/抖音/头条/B站） | `GET /api/v3/hotrank` | 0.01元 |
| 头条爆款文章 | `POST /api/v2/hot/tt/articles` | 0.10元 |
| 微博搜索 | `POST /api/v3/weibo/search` | 0.04元 |
| 微博详情（长文正文 + 互动数） | `POST /api/v3/weibo/detail` | 0.01元 |
| 抖音作品详情 | `POST /api/v3/douyin/detail` | 0.02元 |
| 抖音用户作品列表 | `POST /api/v3/douyin/user/posts` | 0.10元 |
| 抖音作品评论 | `POST /api/v3/douyin/comments` | 0.04元 |
| 抖音评论回复 | `POST /api/v3/douyin/replies` | 0.02元 |
| 抖音作品搜索 | `POST /api/v3/douyin/search` | 0.10元 |

完整参数、返回字段和分类对照见 **`references/platforms.md`**。

## 必须知道的坑

### 1. 失败先重试，别急着当它不存在

接口报错时先重试一次再说——**大多数失败都是暂时的**，等一会儿再试往往就成功了。
这类失败不计费，重试是白试的，客户端脚本已经内置了重试策略，不用自己写。

`1004 数据不存在` 尤其容易误判：它既可能是"这会儿还没有"，也可能是"真的没有"，
光看错误码分不出来。**等 30~60 秒重试一次，还是 1004 才当成真的没有。**
新版文档对 `accounts/detail` 和 `articles/history` 明确建议等约 **1 分钟**再试；
`articles/current` 用昵称首次查询则建议等约 **30 秒**。

真正不值得重试的只有 `5022`（文章已删除）——重试多少次结果都一样；
`1002` / `400` 这类参数错误、`6020` 余额不足也不该重试。

### 2. 有些接口要等比较久，超时要设够

| 接口 | 最长响应时间 |
|---|---|
| `articles/history` | **15 秒** |
| `articles/detail`（v2 / v3） | 20 秒 |
| `accounts/detail` | 10 秒 |
| `long2short` / `sougou2wechat` | 10 秒 |
| `articles/current` | 5 秒 |
| `articles/data` / `data2` | 5 秒 × 最多 2 次 |
| `articles/search`（v3） | 5 秒 |

客户端 HTTP 超时**至少要设 20 秒**。设 10 秒的话 `history` 会被你主动掐断，而那次调用
可能已经计费了。新版文档没给新接口标注最长响应时间，**统一按 30 秒以上超时**更稳。

### 3. 接口有调用频率上限

批量采集时连续快速调用会被限流。目前有频率限制的接口：

| 接口 | 上限 |
|---|---|
| `articles/current` | 1 次/秒（新版文档） |
| `articles/detail`（v2 / v3） | 2 次/秒（旧版文档） |
| `articles/data` | 3 次/秒；旧版文档另有 **120 次/分钟** |
| `articles/history` | 3 次/秒 + **120 次/分钟**（旧版文档） |
| `articles/data2` | 3 次/秒 |
| `articles/info` | **2 次/秒**（新版文档，旧版写的是 3） |
| `articles/comments`（v3） | 3 次/秒 |
| `long2short` / `sougou2wechat` | 1 次/秒（新版文档） |
| `hotrank` / `weibo/search` / `weibo/detail` / `douyin/replies` | 1 次/秒（新版文档） |

新版文档没列限流的接口（微博/抖音其余接口、爆款接口等）**不代表可以猛发**——
建议统一按 3 次/秒以内兜底。撞上限流会返回 `429 操作过于频繁`，那一次调用不计费，
退避几秒重试就行。

**客户端脚本自带节流**：表里的接口按表限速，其余接口统一按 3 次/秒兜底。
`articles/data` 和 `articles/history` 的 120 次/分钟是旧版文档留下的保守约束，
客户端仍保留；如果确认平台已放开，可以再调大。

### 4. 文章链接格式卡得很死

不通过直接返回 `1002`：

- **短链**：必须是 `https://mp.weixin.qq.com/s/{22位字符}`。多一个少一个字符都不行。
- **长链**：必须**同时带齐** `__biz`、`mid`、`idx`、`sn` 四个参数。
- **带 `poc_token` 的长链**会被拒绝，报错提示"请先调用长链转短链接口"——即先调
  `POST /api/v2/articles/long2short` 转换后再用。
- 搜狗来的临时链（`/s?src=11&timestamp=...&signature=...`）要用 `POST /api/v2/sougou2wechat`。

**优先用长链接**，响应更快（短链接要多一次跳转解析）。

### 5. 几个容易搞错的字段定义

| 字段 | 正确取值 / 行为 |
|---|---|
| `accounts/detail` 的入参 | 新版文档只列 `nickname`（必填）；按 `biz` 查请用 `accounts/basic`。旧版 detail 也接受 `biz`，客户端保留兼容 |
| `accounts/detail` 的 `register_at` | 可能是 `"早于2018-01-01"` 这类非标准日期串 |
| `articles/current` 的入参优先级 | **`wxid` → `nickname`**（新版文档）。`wxid` 是首选；旧版文档曾支持 `biz`，兼容保留 |
| `articles/history` 的入参 | 新版文档只保证 **`wxid` + `last_id`**；`nickname` / `id` 是旧版兼容参数，尽量别用 |
| `articles/search`（v2）的 `page` | **会被忽略**，永远返回第 1 页。要翻页只能用 v3 |
| `copyright_stat` | **`100` = 非原创**；原创值新旧文档口径不一（`articles/info` 写 `11`，爆款接口写 `101`），别用固定值判断原创 |
| `articles/data` 的 `like_num` | 是**在看数**，不是点赞数。点赞数是 `old_like_num` |
| 微信文章时间字段 | 不带时区的 ISO 串（如 `2023-05-17T02:02:17`） |
| 微博 / 抖音时间字段 | 微博 `created_at` 是 ISO 串；抖音 `create_time` 是 **Unix 秒级时间戳**，要自己转换 |

### 6. 错误码语义

- `1004` —— 数据不存在。**未必是真的没有**，等 30~60 秒重试一次通常就有了。
- `6020` —— 余额不足，此时接口根本没执行。
- `6021` —— 阅读量获取失败。可以安全重试（不计费）。
- `5300` —— 历史列表获取失败。不计费，可以重试。
- `5022` —— 内容异常。文章可能已删除，或接口拿不到非文本内容。
- `400` —— 新版错误码表列出的“缺少请求参数或参数有误”；部分场景仍可能返回 `1002`。

完整错误码表见 **`references/errors.md`**。

### 7. 计费规则

- **以下价格都是参考价**，**最终以平台的实际价格和账单为准**
  （价目表见 <https://www.cimidata.com/api-service>）。要算准确成本，看
  `/api/v2/user/balance` 的余额变化；旧版文档的 `GET /api/v2/user/expense` 若账号可用，
  也可以拿实际消费记录核对。
- **给用户估算某个任务要花多少钱时，明确说这是「预估价」。** 用参考价乘上预计的调用次数
  算出来的只是个估算——说「这次大约 3 毛钱」就够，别说成确定金额。实际扣费以账单为准。
- 单价以**元**为单位，例如 `0.04元/次`。
- **失败不计费。** 接口返回了错误（`1004`、`1003`、`5300`、`6021`）就没有产生费用，
  可以放心重试，只有成功返回数据的那次调用才计费。
- **响应体里带一个 `balance` 字段**，是这次调用之后的余额。响应里是整数分，除以 100 就是元
  （`912` 即 **9.12 元**），可以直接用来做余额监控，不用额外调 `/user/balance`。
- **同一链接重复调用会重复计费。** `long2short` 和 `sougou2wechat` 尤其要注意——
  同一个链接转两次就是两次的钱。这类结果请在本地缓存。
- **封面图接口 `articles/extract` 没出现在新版价目表里**，旧版参考价是 0.01 元/次；
  实际是否计费以账单为准，不要把它当成免费接口。
- **`data2` 的价目表标题写了“赞赏数”**，但新版接口文档的返回字段只列了评论数和分享数。
  别向用户承诺一定拿得到赞赏数；如果响应里确实带了，再按实际字段取。
- **不要盲目重试。** 除了上面列出的那几类"失败不计费"的错误，重复调用就是重复花钱。

### 8. 付费数据要边采边存

采集是花钱的，**别把整轮结果攒在内存里最后一次性写盘**。中途一旦崩溃、断网、
或者余额耗尽，这一轮已经付过费的数据就全丢了，只能重新花钱再采一遍。

稳妥的做法是**每采到一条就立刻落盘**（写一行 CSV / 存一条数据库记录 / 追加一行 JSONL），
这样任何时刻中断，已花的钱都留得住，下次接着采剩下的就行。

### 9. 非微信平台的几个易错点

- **抖音时间戳是 Unix 秒**（`create_time`），不是 ISO 字符串；微博 `created_at` 是 ISO 字符串。
- **抖音翻页用 `cursor` + `has_more`**；搜索接口的第一页还会返回 `search_id`，
  第二页起要把 `cursor` 和 `search_id` 一起带上。
- **微博搜索只给摘要**。`is_long_text=true` 的微博需要再调 `weibo/detail` 才能拿到完整正文
  和转发/评论/点赞数。
- **热榜 `channel_id` 没有 6**：微博 1、知乎 2、百度 3、抖音 4、头条 5、B站 7。
  返回的 `hot` 是**字符串**，可能带前后空格，转数字前先 `strip()`。
- **头条爆文的 `category` 是整数**（取值见 `references/platforms.md` 的分类表，数字不连续），
  不是微信爆款那种字符串分类，别混用。
- 新版文档明确标注 1 次/秒的有热榜、微博搜索/详情、抖音回复；其余没标注的按
  3 次/秒兜底，批量采集时放慢，不要猛发。

## 参考文件

- **`references/endpoints.md`** —— 微信接口的完整规格：参数、返回字段、单价、限流、最长响应时间
- **`references/platforms.md`** —— 网络热榜、头条爆文、微博、抖音接口的完整规格
- **`references/errors.md`** —— 错误码表和对应的处理建议
- **`scripts/cimidata_client.py`** —— 零依赖的 Python 客户端，封装了 token 缓存、
  频率节流、自动重试、翻页、错误码翻译。让用户填 `app_id` / `app_secret` 就能直接跑
