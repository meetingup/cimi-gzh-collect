# 其它平台接口详细规格

HOST：`https://api.cimidata.com`
除特别说明外都是 POST，body 为 JSON，请求头 `Content-Type: application/json`。
所有接口都要带 `access_token`（query 参数或 `Authorization: Bearer` 头）。

**通用响应结构**（与微信接口一致）

```json
{"code": 200, "data": ..., "msg": "success"}
```

`code=200` 才是成功。计费接口的响应体里会额外带一个顶层 `balance` 字段，
是本次调用之后的余额，单位是**分**（`912` 即 9.12 元）。

> 本文按 2026-10 版官方 showdoc 更新。各接口标注的都是**参考价**，
> **最终以平台的实际价格和账单为准**（价目表见 <https://www.cimidata.com/api-service>）。
> 新版文档没有给所有接口标注限流和最长响应时间；没标注的按 3 次/秒兜底，
> HTTP 超时统一设 30 秒以上更稳。

---

## 目录

- [网络热榜](#网络热榜)
- [头条爆文](#头条爆文)
- [微博](#微博)
- [抖音](#抖音)
- [通用注意事项](#通用注意事项)

---

## 网络热榜

### GET /api/v3/hotrank —— 主流平台热点榜单

**这是 GET 接口**，参数放在 query string 里。

| 参数 | 必选 | 类型 | 说明 |
|---|---|---|---|
| access_token | 是 | string | 请求凭证 |
| channel_id | 是 | int | 热榜渠道，见下表 |

**热榜渠道**

| channel_id | 渠道 |
|---|---|
| 1 | 微博 |
| 2 | 知乎 |
| 3 | 百度 |
| 4 | 抖音 |
| 5 | 头条 |
| 7 | B站 |

> 没有 `channel_id=6`，别按 1~7 连续循环。

**返回**

```json
{"balance": 1965, "code": 200, "data": [
  {"created_at": "2026-04-17T16:21:03", "hot": " 7904689 ", "id": 1924786,
   "hot_tag": "热", "summary": "……仅百度热搜有……",
   "title": "以质图强 筑牢发展之基",
   "url": "https://www.baidu.com/s?wd=..."}
], "msg": "success"}
```

- `data` 直接是**数组**，没有 `items` 包一层。
- `hot` 是**字符串**，示例里带前后空格，转数字前先 `strip()`；不同渠道的 hot 可能不是纯数字。
- `summary` 目前只有百度热搜有，其他渠道可能是空串或不存在。
- `hot_tag` 常见值是 `"新"`、`"热"`、`"独家"`、空字符串等。

参考单价 0.01 元。**限流 1 次/秒**（新版文档）。文档没有给分页参数，单次返回当前榜单。

---

## 头条爆文

### POST /api/v2/hot/tt/articles —— 头条爆款文章

| 参数 | 必选 | 类型 | 说明 |
|---|---|---|---|
| category | 否 | int | 分类，见下方对照表 |
| read_num | 否 | int | 最低阅读量 |
| published_at | 否 | date | 最早发布时间 |
| last_id | 否 | int | 分页 ID，传上一次返回的 `last_id` |

**分类对照**（数字不连续，文档没列 17、18）

| category | 名称 | category | 名称 | category | 名称 |
|---|---|---|---|---|---|
| 1 | 军事 | 2 | 热点 | 3 | 历史 |
| 4 | 娱乐 | 5 | 体育 | 6 | 美食 |
| 7 | 科技 | 8 | 财经 | 9 | 星座命理 |
| 10 | 育儿 | 11 | 文案 | 12 | 生活 |
| 13 | 资讯 | 14 | 游戏 | 15 | 法律 |
| 16 | 汽车 | 19 | 时尚 | 20 | 旅游 |
| 21 | 文化 | 22 | 数码 | 23 | 教育 |
| 24 | 故事 | 25 | 房产 | 26 | 情感 |
| 27 | 家居 | 28 | 国际 | 29 | 动漫 |
| 30 | 健身 | 31 | 养生 | 32 | 健康 |

**返回**

```json
{"balance": 32, "code": 200, "data": {
  "items": [{
    "comment_count": 13, "content_url": "https://toutiao.com/group/...",
    "id": 639266, "like_num": 187, "name": "一串葡萄",
    "published_at": "2025-12-25T03:51:01", "read_num": 13955,
    "title": "美军战机坠毁委内瑞拉，现场惨烈！"
  }],
  "last_id": 639041
}, "msg": "success"}
```

- `name` 是发文账号名。
- `last_id` 为 `null` 表示到底。
- 文档没写每页条数；用 `last_id` 翻页即可。
- ⚠️ 头条的 `category` 是**整数**，不要套用微信爆款的字符串分类。

参考单价 0.10 元。新版文档未列限流，客户端按 3 次/秒兜底。

---

## 微博

### POST /api/v3/weibo/search —— 微博关键词搜索

| 参数 | 必选 | 类型 | 说明 |
|---|---|---|---|
| keyword | 是 | string | 搜索关键词 |

**返回**

```json
{"balance": 1961, "code": 200, "msg": "success", "data": {
  "keyword": "人工智能", "total": 12,
  "items": [{
    "mid": "5120834567890123", "url": "https://m.weibo.cn/status/5120834567890123",
    "uid": "1234567890", "screen_name": "科技日报",
    "created_at": "2026-04-28T19:38:40", "source": "微博 weibo.com",
    "text": "人工智能正在重塑各行各业的生产方式……",
    "is_long_text": true,
    "pics": ["https://wx1.sinaimg.cn/large/abcd1234.jpg"]
  }]
}}
```

- `data.items` 是微博列表；`total` 是返回条数。
- `is_long_text=true` 时 `text` 可能是截断的，需要再调 `weibo/detail` 拿完整正文。
- `pics` 无图片时是空数组。

参考单价 0.04 元。**限流 1 QPS**（新版文档）。

---

### POST /api/v3/weibo/detail —— 微博详情

| 参数 | 必选 | 类型 | 说明 |
|---|---|---|---|
| mid | 是 | string | 微博 ID，来自搜索结果里的 `mid` |

**返回**

```json
{"balance": 1960, "code": 200, "msg": "success", "data": {
  "mid": "5120834567890123",
  "text": "完整正文（已清洗 HTML 标签）",
  "raw_text": "原始正文（保留 <a>、<br> 等标签）",
  "reposts_count": 328, "comments_count": 156, "attitudes_count": 2041
}}
```

- `text` 是清洗过 HTML 的正文，`raw_text` 保留原始标签。
- `attitudes_count` 是点赞数。
- 只对长微博或需要互动数时调用；普通短微博用搜索结果就够了。

参考单价 0.01 元。**限流 1 QPS**（新版文档）。

---

## 抖音

### 抖音接口的共同点

- 时间字段 `create_time` 是 **Unix 秒级时间戳**，不是 ISO 字符串。
- `play_addr` / `cover` 是对象，里面是 `url_list` 数组；`cover` 可能还有 `width`/`height`/`uri`。
- `statistics` 里常见字段：`digg_count`（点赞）、`comment_count`（评论）、
  `share_count`（分享）、`collect_count`（收藏）。搜索结果的 statistics 还可能多出
  `download_count` / `forward_count` / `play_count` 等。
- 翻页统一看 `has_more`（1 有下一页、0 到底）和 `cursor`，不要用页码。

### POST /api/v3/douyin/detail —— 抖音作品详情

| 参数 | 必选 | 类型 | 说明 |
|---|---|---|---|
| aweme_id | 是 | string | 作品 ID |

**返回**

```json
{"code": 200, "msg": "success", "data": {
  "aweme_id": "7380000000000000001",
  "desc": "这是一条测试视频描述",
  "author_user_id": "123456789",
  "author_nickname": "作者昵称",
  "create_time": 1714444800,
  "statistics": {"digg_count": 10000, "comment_count": 500,
                 "share_count": 200, "collect_count": 300},
  "play_addr": {"url_list": ["https://v3-web.douyinvod.com/xxx.mp4"]},
  "cover": {"url_list": ["https://p3-sign.douyinpic.com/xxx.jpg"]},
  "images": ["https://p3-pc-sign.douyinpic.com/..."],
  "share_info": {"share_url": "https://www.douyin.com/video/7380000000000000001"}
}}
```

- `images` 是图集/图文作品的图片数组；视频作品可能是 `null` 或不存在。
- 统计字段在 `statistics` 里，不在顶层。

参考单价 0.02 元。新版文档未列限流，客户端按 3 次/秒兜底。

---

### POST /api/v3/douyin/user/posts —— 抖音用户作品列表

| 参数 | 必选 | 类型 | 说明 |
|---|---|---|---|
| sec_uid | 是 | string | 用户 sec_uid，可在用户主页 URL 中获取 |
| cursor | 否 | string/int | 分页参数，首次不传或传 `0`，之后传上一页返回的 `cursor` |

**返回**

```json
{"code": 200, "msg": "success", "data": {
  "total": null, "has_more": 1, "cursor": 20, "count": 20,
  "awemes": [{
    "aweme_id": "7380000000000000001", "desc": "...",
    "author_user_id": "123456789", "author_nickname": "作者昵称",
    "create_time": 1714444800,
    "statistics": {"digg_count": 10000, "comment_count": 500,
                   "share_count": 200, "collect_count": 300},
    "play_addr": {"url_list": ["..."]},
    "cover": {"url_list": ["..."]},
    "share_info": {"share_url": "https://www.douyin.com/video/..."}
  }]
}}
```

- `has_more=1` 表示还有下一页，`0` 表示到底。
- 把返回的 `cursor` 原样传给下一次请求。
- `awemes[]` 的字段与作品详情基本一致。

参考单价 0.10 元。新版文档未列限流，客户端按 3 次/秒兜底。

---

### POST /api/v3/douyin/comments —— 抖音作品评论列表

| 参数 | 必选 | 类型 | 说明 |
|---|---|---|---|
| aweme_id | 是 | string | 作品 ID |
| cursor | 否 | int | 分页参数，首次不传或传 `0` |

**返回**

```json
{"code": 200, "msg": "success", "data": {
  "total": 100, "has_more": 1, "cursor": 50, "count": 50,
  "comments": [{
    "cid": "7380000000000000001", "text": "这个视频太好看了！",
    "create_time": 1714444800, "digg_count": 128, "ip_label": "广东",
    "reply_comment_total": 3,
    "user": {"nickname": "用户昵称", "avatar_thumb": "https://..."}
  }]
}}
```

- `comments[].cid` 是评论 ID，查回复时要用它。
- `reply_comment_total` 是该评论的回复数；大于 0 时可以调 `douyin/replies`。

参考单价 0.04 元。新版文档未列限流，客户端按 3 次/秒兜底。

---

### POST /api/v3/douyin/replies —— 抖音评论回复列表

| 参数 | 必选 | 类型 | 说明 |
|---|---|---|---|
| aweme_id | 是 | string | 作品 ID |
| comment_id | 是 | string | 一级评论 ID，取 `comments[].cid` |
| cursor | 否 | int | 分页参数，首次不传或传 `0` |

**返回**

```json
{"code": 200, "msg": "success", "data": {
  "total": 120, "has_more": 1, "cursor": 50, "count": 50,
  "replies": [{
    "cid": "7696546564445274917", "reply_id": "7692347046921536293",
    "reply_to_reply_id": "0", "text": "确实好看",
    "create_time": 1714444801, "digg_count": 10, "ip_label": "湖南",
    "user": {"nickname": "回复用户", "avatar_thumb": "https://..."}
  }]
}}
```

- `reply_id` 是所属一级评论 ID；`reply_to_reply_id` 是回复的目标，`"0"` 表示直接回复一级评论。
- 翻页同上：`has_more=1` 时把 `cursor` 传回去。

参考单价 0.02 元。**限流 1 QPS**（新版文档）。

---

### POST /api/v3/douyin/search —— 抖音作品关键词搜索

| 参数 | 必选 | 类型 | 说明 |
|---|---|---|---|
| keyword | 是 | string | 搜索关键字 |
| cursor | 否 | int | 分页参数，首次不传或传 `0` |
| search_id | 否 | string | 首次不传；第二页起用第一页返回的 `search_id` |

**返回**

```json
{"balance": 67267, "code": 200, "msg": "success", "data": {
  "awemes": [{
    "author_nickname": "作者昵称", "author_user_id": "2199436638029149",
    "aweme_id": "7636228718280690998", "create_time": 1777983900,
    "desc": "作品描述……", "images": null,
    "cover": {"width": 720, "height": 720, "uri": "...", "url_list": ["..."]},
    "play_addr": {"width": 1440, "height": 1080, "uri": "...", "url_list": ["..."]},
    "share_info": {"share_url": "https://www.iesdouyin.com/share/video/..."},
    "statistics": {"collect_count": 5193, "comment_count": 1134,
                   "digg_count": 72654, "share_count": 4942}
  }],
  "count": 1, "cursor": 20, "has_more": 0,
  "search_id": "202610221724103C53A8FA536BC399B11A", "total": null
}}
```

- 第一页返回 `search_id`；第二页起把上一页的 `cursor` 和 `search_id` 一起带上，
  否则翻页可能拿不到后续结果。
- `has_more=1` 表示还有下一页。
- `total` 经常是 `null`，不要依赖它算总数。

参考单价 0.10 元。新版文档未列限流，客户端按 3 次/秒兜底。

---

## 通用注意事项

1. **价格**：以上都是参考价，实际以 <https://www.cimidata.com/api-service> 的价目表和
   账单为准。给用户估算时说“预估价”，别说成确定金额。
2. **限流**：新版文档明确标注 1 QPS 的接口（热榜、微博搜索/详情、抖音回复）必须放慢；
   没标注的也不要猛发，客户端统一按 3 次/秒兜底。撞到 `429 操作过于频繁` 时退避重试，
   那次调用不计费。
3. **超时**：新版文档没有给这些接口的最长响应时间，HTTP 超时建议 ≥ 30 秒。
4. **失败重试**：错误码与微信接口共用一套，见 `errors.md`。`1004` 不要立刻当成真的没有，
   等 30~60 秒重试一次；`5022` 重试也没用。
5. **付费数据边采边存**：抖音评论/作品列表、微博搜索都可能翻很多页，每采到一条就落盘，
   中途断了不用重新花钱。
6. **ID 来源**：
   - 抖音 `aweme_id` 来自作品链接；`sec_uid` 来自用户主页 URL；`comment_id` 来自评论列表的 `cid`。
   - 微博 `mid` 来自搜索结果。
   - 热榜 `channel_id` 见上面的渠道表。
