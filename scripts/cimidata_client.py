#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
次幂数据（CimiData）数据采集客户端

零依赖，只用 Python 标准库，Python 3.6+ 可直接运行。
覆盖公众号、网络热榜、头条爆文、微博和抖音接口。

    from cimidata_client import CimidataClient

    client = CimidataClient(app_id="你的app_id", app_secret="你的app_secret")

    # 1. 按名字找号，拿到 wxid
    accounts = client.search_accounts("人民日报")
    wxid = accounts[0]["wxid"]

    # 2. 拉历史发文（自动翻页）
    for article in client.iter_articles_history(wxid=wxid, max_pages=3):
        print(article["title"], article["content_url"])

    # 3. 逐篇取阅读量
    data = client.article_data(article["content_url"])
    print(data["read_num"])

    # 4. 其它平台
    for item in client.hotrank(1):                  # 1=微博热榜
        print(item["title"])
    print(client.weibo_search("人工智能"))
    print(client.douyin_detail("7380000000000000001"))

命令行自测：

    python cimidata_client.py <app_id> <app_secret> 人民日报

还没拿到 app_id / app_secret 的话，按这个流程申请：

    1. 注册并登录 https://www.cimidata.com
    2. 打开 https://www.cimidata.com/api-service 开通 API 服务
    3. 在该页面创建 app_id 和密钥

各方法里标注的是**参考单价**，最终以平台的实际价格和账单为准，
价目表见 https://www.cimidata.com/api-service。

设计说明（这些细节直接关系到会不会白花钱，改动时请保留）：

* token 缓存 7 天，不做缓存的话每个脚本都在重复换 token
* 超时默认 35 秒——articles/detail 最长要等 20 秒，设短了会被客户端主动掐断
* 失败不计费的错误码自动重试（策略见 RETRY_POLICY），其余一律不重试，避免重复计费
* 每个可重试错误码都有次数上限——无上限的重试在批量采集时会把整个任务拖死
* 主动节流：有限流的接口按 RATE_LIMITS，其余按 DEFAULT_RATE_LIMIT，批量采集不会猛发
* 抖音/微博/热榜接口共用同一套重试和节流，翻页方法都有 max_pages 上限
"""

from __future__ import annotations

import collections
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, Iterator, List, Optional

DEFAULT_BASE_URL = "https://api.cimidata.com"

# 失败不计费、可以安全重试的错误码 -> (重试前等待秒数, 最多重试几次)
#
# 这些错误发生时调用没有产生费用，所以重试是白试的，失败了先重试再说。
# 唯一要控制的是次数和间隔：没有上限的重试在批量采集时会拖垮整个任务，
# 所以每个码都给了明确的次数上限。想调策略改这里就行。
RETRY_POLICY = {
    1004: (60, 1),  # 数据这会儿还没有；新版文档建议等约 1 分钟，再没有就当真的没有
    1003: (2, 2),   # 链接转换失败/超时
    5300: (2, 2),   # 历史文章列表获取失败
    6021: (2, 2),   # 阅读量获取失败
    429:  (10, 3),  # 触发限流，退避重试；限流时接口没执行，不计费
}

# 各接口的调用频率上限 -> (每秒上限, 每分钟上限)，None 表示该维度不限。
# 客户端按这个表主动节流，正常情况不会撞到 429。
#
# 数据来源：新版文档明确标注的限流优先；没标注的沿用旧版文档或按 DEFAULT_RATE_LIMIT。
# articles/data 和 articles/history 的 120 次/分钟来自旧版文档，新版只写了 3 次/秒，
# 这里保留更保守的约束；确认平台已放开后再调大。
RATE_LIMITS = {
    "/api/v2/articles/current": (1, None),
    "/api/v2/articles/detail": (2, None),
    "/api/v3/articles/detail": (2, None),
    "/api/v2/articles/data":   (3, 120),
    "/api/v2/articles/history": (3, 120),
    "/api/v2/articles/data2":  (3, None),
    "/api/v2/articles/info":   (2, None),
    "/api/v3/articles/comments": (3, None),
    "/api/v2/articles/long2short": (1, None),
    "/api/v2/sougou2wechat": (1, None),
    "/api/v3/hotrank":         (1, None),
    "/api/v3/weibo/search":    (1, None),
    "/api/v3/weibo/detail":    (1, None),
    "/api/v3/douyin/replies":  (1, None),
}

# 网络热榜渠道。文档里没有 6，别按 1~7 连续循环。
HOTRANK_CHANNELS = {
    1: "微博",
    2: "知乎",
    3: "百度",
    4: "抖音",
    5: "头条",
    7: "B站",
}

# 不在上表里的接口，统一按这个频率发请求。
# 接口本身没有硬性频率限制，不代表可以一次几十个请求打过去——那同样会给服务造成压力，
# 所以客户端自己兜一个保守值。设成 None 表示完全不限。
#
# 注意这些接口是共用一个节流桶的：否则只要在几个接口之间轮着调，就能绕过节流继续猛发。
DEFAULT_RATE_LIMIT = (3, None)

# 这些路径不参与默认节流。token 接口只在 token 过期时（7 天一次）调一次，
# 而且是嵌在业务请求内部触发的——算进共享桶的话会平白占掉业务调用的名额，
# 让本该放行的调用被多等一拍。
NO_DEFAULT_THROTTLE = frozenset({
    "/api/v2/token",
    "/api/token",
    "/api/get_token",
})

TOKEN_TTL_SECONDS = 7 * 24 * 3600  # token 有效期 7 天

CREDENTIAL_HELP = """\
缺少 app_id / app_secret。获取方式：

  1. 注册并登录 https://www.cimidata.com
  2. 打开 https://www.cimidata.com/api-service 开通 API 服务
  3. 在该页面创建 app_id 和密钥

如果按上面走完仍拿不到，或者凭据报错，到上面那个页面扫码添加客服微信即可"""


class CimidataError(Exception):
    """次幂接口返回的业务错误"""

    def __init__(self, code: int, msg: str, data: Any = None, http_status: int = 200):
        super().__init__("[%s] %s" % (code, msg))
        self.code = code
        self.msg = msg
        self.data = data
        self.http_status = http_status

    @property
    def retryable(self) -> bool:
        """这类失败不计费，客户端会自动重试"""
        return self.code in RETRY_POLICY

    @property
    def balance_empty(self) -> bool:
        return self.code == 6020


class CimidataClient:
    """次幂数据 API 客户端

    :param app_id:            见模块说明里的申请流程
    :param app_secret:        见模块说明里的申请流程
    :param base_url:          HOST，默认 https://api.cimidata.com
    :param timeout:           单次 HTTP 超时（秒）。不要低于 20，
                              articles/detail 最长要等 20 秒。

    重试策略见模块顶部的 RETRY_POLICY，不需要在这里配。
    """

    def __init__(
        self,
        app_id: str,
        app_secret: str,
        base_url: str = DEFAULT_BASE_URL,
        timeout: int = 35,
    ):
        if not app_id or not app_secret:
            raise ValueError(CREDENTIAL_HELP)

        self.app_id = app_id
        self.app_secret = app_secret
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

        self._token: Optional[str] = None
        self._token_at: float = 0.0
        # 最近一次计费接口返回的余额（分）。响应里直接带了，
        # 不用另外调 /user/balance
        self.last_balance: Optional[int] = None
        # 每个路径最近的调用时刻，用于按 RATE_LIMITS 节流
        self._call_times: Dict[str, "collections.deque"] = {}

    # ------------------------------------------------------------------
    # 底层
    # ------------------------------------------------------------------

    def _throttle(self, path: str) -> None:
        """主动节流，避免并发过高或撞到接口的调用频率上限。

        规则：接口在 RATE_LIMITS 里就按它自己的限；不在表里的统一按
        DEFAULT_RATE_LIMIT，并且**共用一个节流桶**——否则在几个接口之间轮着调
        就能绕过节流。对每个桶保留最近一分钟的调用时刻，调用前算出「最早的合法
        时刻」，没到就等到那时。

        批量采集时这一步是必需的：不限速的话几秒钟就会撞上限流，整批任务都卡住。
        """
        limits = RATE_LIMITS.get(path)
        bucket = path
        if limits is None:
            if path in NO_DEFAULT_THROTTLE:
                return
            limits = DEFAULT_RATE_LIMIT
            bucket = ""  # 所有没单独限流的接口共用
        if not limits:
            return
        per_second, per_minute = limits

        now = time.monotonic()
        stamps = self._call_times.setdefault(bucket, collections.deque())
        while stamps and now - stamps[0] > 60:
            stamps.popleft()

        wait = 0.0
        if per_second and len(stamps) >= per_second:
            # 往前数第 N 个调用必须已经过去 1 秒，新调用才不会挤进同一秒
            wait = max(wait, stamps[-per_second] + 1.0 - now)
        if per_minute and len(stamps) >= per_minute:
            wait = max(wait, stamps[-per_minute] + 60.0 - now)

        if wait > 0:
            time.sleep(wait)
        stamps.append(time.monotonic())

    def _http(self, method: str, path: str, body: Optional[dict] = None,
              params: Optional[dict] = None, with_token: bool = True) -> dict:
        """发一次 HTTP 请求，返回完整的响应信封（含 code/msg/data）"""
        self._throttle(path)
        query = dict(params or {})
        if with_token:
            query["access_token"] = self._ensure_token()

        url = self.base_url + path
        if query:
            url += "?" + urllib.parse.urlencode(query)

        headers = {"Accept": "application/json"}
        payload = None
        if body is not None:
            payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"

        req = urllib.request.Request(url, data=payload, headers=headers, method=method)

        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8")
                status = resp.status
        except urllib.error.HTTPError as e:
            # 业务错误也可能是 400/401，body 结构是一样的，照样解析
            raw = e.read().decode("utf-8")
            status = e.code
        except urllib.error.URLError as e:
            raise CimidataError(0, "网络请求失败：%s" % e.reason, http_status=0)

        try:
            envelope = json.loads(raw)
        except ValueError:
            raise CimidataError(0, "服务返回了非 JSON 内容（HTTP %s）：%s" % (status, raw[:200]),
                                http_status=status)

        if envelope.get("balance") is not None:
            self.last_balance = envelope["balance"]
        return envelope

    def _ensure_token(self, force: bool = False) -> str:
        """取 token，带内存缓存。token 7 天过期，过期后自动重新换取"""
        fresh = self._token and (time.time() - self._token_at) < TOKEN_TTL_SECONDS
        if fresh and not force:
            return self._token

        envelope = self._http(
            "POST", "/api/v2/token",
            body={"app_id": self.app_id, "app_secret": self.app_secret},
            with_token=False,
        )
        if envelope.get("code") != 200:
            raise CimidataError(envelope.get("code", 0), envelope.get("msg", "换取 token 失败"),
                                data=envelope.get("data"))
        self._token = envelope["data"]["access_token"]
        self._token_at = time.time()
        return self._token

    def request(self, method: str, path: str, body: Optional[dict] = None,
                params: Optional[dict] = None) -> Any:
        """调用接口并返回 data 字段

        遇到 RETRY_POLICY 里列出的错误码会自动等待后重试——这些失败不计费，
        重试是白试的。其余错误一律直接抛出，避免重复计费。
        """
        # 每个可重试错误码各自的剩余次数
        attempts_left = {code: limit for code, (_, limit) in RETRY_POLICY.items()}
        # token 刷新单独计数：换完 token 还报 2040/2041 说明凭据本身有问题，
        # 再换多少次都没用，必须退出循环把错误抛出去
        token_refreshes = 1

        while True:
            envelope = self._http(method, path, body=body, params=params)
            code = envelope.get("code")

            if code == 200:
                return envelope.get("data")

            # token 过期：换一个再试，不消耗普通重试次数
            if code in (2040, 2041) and token_refreshes > 0:
                token_refreshes -= 1
                self._ensure_token(force=True)
                continue

            error = CimidataError(code, envelope.get("msg", ""), data=envelope.get("data"))

            if attempts_left.get(code, 0) > 0:
                attempts_left[code] -= 1
                time.sleep(RETRY_POLICY[code][0])
                continue

            raise error

    # ------------------------------------------------------------------
    # 账号
    # ------------------------------------------------------------------

    def search_accounts(self, keyword: str) -> List[dict]:
        """按关键字搜公众号，返回约 20 条 [{nickname, username, wxid, biz, ...}]

        参考单价 0.10 元。最长响应时间 4 秒。
        """
        data = self.request("POST", "/api/v3/accounts/search", body={"keyword": keyword})
        return (data or {}).get("accounts", [])

    def account_detail(self, nickname: Optional[str] = None,
                       biz: Optional[str] = None) -> dict:
        """公众号详情。新版文档只列 nickname；按 biz 查请用 account_basic()。

        biz 参数是旧版文档的兼容用法，仍保留，但不要把它当主路径。
        首次查新号可能返回 1004，客户端会等 60 秒重试一次。
        参考单价 0.04 元。
        """
        if not nickname and not biz:
            raise ValueError("nickname 和 biz 至少要给一个")
        body = {}
        if nickname:
            body["nickname"] = nickname
        if biz:
            body["biz"] = biz
        return self.request("POST", "/api/v2/accounts/detail", body=body)

    def account_basic(self, biz: str) -> dict:
        """按 biz 拿公众号基础信息。参考单价 0.05 元。"""
        return self.request("POST", "/api/v2/accounts/basic", body={"biz": biz})

    # ------------------------------------------------------------------
    # 发文列表
    # ------------------------------------------------------------------

    def articles_today(self, wxid: Optional[str] = None, nickname: Optional[str] = None,
                       biz: Optional[str] = None) -> List[dict]:
        """某账号今天的发文。参考单价 0.04 元。

        新版文档要求 wxid 和 nickname 至少给一个，并且**优先用 wxid**；
        biz 是旧版文档的兼容参数，新版没列，尽量别用。
        用 nickname 首次查询可能返回错误，客户端会等 60 秒重试一次
        （新版文档建议约 30 秒，这里统一按更保守的等待时间）。
        限流 1 次/秒。
        """
        if not (wxid or nickname or biz):
            raise ValueError("wxid 和 nickname 至少给一个（biz 是旧版兼容参数）")
        body = {}
        if nickname:
            body["nickname"] = nickname
        if biz:
            body["biz"] = biz
        if wxid:
            body["wxid"] = wxid
        return self.request("POST", "/api/v2/articles/current", body=body) or []

    def articles_history(self, wxid: Optional[str] = None, nickname: Optional[str] = None,
                         account_id: Optional[str] = None,
                         last_id: Optional[str] = None) -> dict:
        """历史发文单页。参考单价 0.05 元。

        新版文档只列 wxid + last_id；nickname / account_id 是旧版兼容参数，
        新项目请直接用 wxid。首次查询可能失败，客户端会等 60 秒重试一次。
        返回 {"items": [...], "last_id": "游标"}，last_id 为 None 表示到底了。
        最长响应时间 15 秒（旧版文档）——客户端超时必须 ≥ 20 秒。
        限流 3 次/秒 + 120 次/分钟（旧版文档，客户端保守保留）。

        大多数场景直接用 iter_articles_history() 自动翻页。
        """
        if not (wxid or nickname or account_id):
            raise ValueError("wxid / nickname / account_id 至少要给一个；新项目请直接用 wxid")
        body: Dict[str, Any] = {}
        if wxid:
            body["wxid"] = wxid
        if nickname:
            body["nickname"] = nickname
        if account_id:
            body["id"] = account_id
        if last_id:
            body["last_id"] = last_id
        return self.request("POST", "/api/v2/articles/history", body=body) or {}

    def iter_articles_history(self, wxid: Optional[str] = None,
                              nickname: Optional[str] = None,
                              account_id: Optional[str] = None,
                              max_pages: Optional[int] = None,
                              start_last_id: Optional[str] = None) -> Iterator[dict]:
        """历史发文，逐条 yield，自动翻页。

        每页 0.05 元——这不是个便宜的接口，用 max_pages 控制成本。
        max_pages=None 表示一直翻到底（可能翻出很多页，注意余额）。
        """
        last_id = start_last_id
        page = 0
        while max_pages is None or page < max_pages:
            result = self.articles_history(wxid=wxid, nickname=nickname,
                                           account_id=account_id, last_id=last_id)
            items = result.get("items") or []
            for item in items:
                yield item

            last_id = result.get("last_id")
            page += 1
            if not last_id or not items:
                return

    # ------------------------------------------------------------------
    # 文章详情与数据
    # ------------------------------------------------------------------

    def article_detail(self, url: str, need_text: bool = False) -> dict:
        """文章正文 HTML（只含正文，已剔除 script）。参考单价 0.01 元。

        返回 {"html": "...", "plain_text": "..."}，plain_text 仅在 need_text=True 时返回。
        """
        return self.request("POST", "/api/v3/articles/detail",
                            body={"url": url, "need_text": need_text})

    def article_full_page(self, url: str) -> dict:
        """文章完整页面 HTML（含 JS 和页面框架）。参考单价 0.01 元。

        需要干净的正文请用 article_detail()。
        """
        return self.request("POST", "/api/v2/articles/detail", body={"url": url})

    def article_info(self, url: str) -> dict:
        """一次拿到 账号信息 + 文章信息 + 正文。参考单价 0.02 元。

        比「先 detail 再 accounts/basic」划算，适合从一条链接反查作者。
        """
        return self.request("POST", "/api/v2/articles/info", body={"url": url})

    def article_data(self, url: str) -> dict:
        """阅读量 / 点赞 / 在看。参考单价 0.02 元。

        read_num=阅读数, old_like_num=点赞数, like_num=在看数。
        注意 like_num 是在看不是点赞，命名反直觉。
        失败抛 6021（不计费，客户端会自动重试）。
        限流 3 次/秒；旧版文档另有 120 次/分钟，客户端保守保留。
        """
        return self.request("POST", "/api/v2/articles/data", body={"url": url})

    def article_data2(self, url: str) -> dict:
        """上面三个 + 评论数 + 分享数。参考单价 0.03 元。"""
        return self.request("POST", "/api/v2/articles/data2", body={"url": url})

    def article_cover(self, url: str) -> Optional[str]:
        """提取文章封面图。参考单价 0.01 元。"""
        data = self.request("POST", "/api/v2/articles/extract", body={"url": url})
        return (data or {}).get("cover")

    # ------------------------------------------------------------------
    # 搜索
    # ------------------------------------------------------------------

    def search_articles(self, keyword: str, page: int = 1) -> List[dict]:
        """微信搜一搜。参考单价 0.05 元。page 取值 1~5。

        只有这个接口支持翻页——v2 的 page 参数会被忽略。
        返回字段：content_url / title / published_at / nickname / username / cover。
        title 里带 <em class="highlight"> 高亮标签，用之前要清洗。
        """
        data = self.request("POST", "/api/v3/articles/search",
                            body={"keyword": keyword, "page": page})
        return (data or {}).get("items", [])

    def search_articles_in_db(self, keyword: str) -> List[dict]:
        """库内搜索（近 180 天，按标题匹配）。参考单价 0.02 元。

        只返回 content_url / title / published_at 三个字段。
        page 参数会被忽略，永远返回第 1 页。
        """
        data = self.request("POST", "/api/v2/articles/search", body={"keyword": keyword})
        return (data or {}).get("items", [])

    # ------------------------------------------------------------------
    # 评论
    # ------------------------------------------------------------------

    def article_comments(self, url: str, buffer: Optional[str] = None) -> dict:
        """文章评论单页。参考单价 0.03 元。

        返回 {"comments": [...], "buffer": "游标"}，buffer 为空表示没有下一页。
        新版文档的请求参数只列了 url，buffer 翻页是旧版用法，客户端保留；
        如果翻页不生效，就每次重新请求并按评论内容去重。
        """
        body: Dict[str, Any] = {"url": url}
        if buffer:
            body["buffer"] = buffer
        return self.request("POST", "/api/v3/articles/comments", body=body) or {}

    def iter_article_comments(self, url: str, max_pages: Optional[int] = None) -> Iterator[dict]:
        """文章评论，逐条 yield，自动翻页。每页 0.03 元。"""
        buffer = None
        page = 0
        while max_pages is None or page < max_pages:
            result = self.article_comments(url, buffer=buffer)
            comments = result.get("comments") or []
            for comment in comments:
                yield comment

            buffer = result.get("buffer")
            page += 1
            if not buffer or not comments:
                return

    # ------------------------------------------------------------------
    # 爆款文章
    # ------------------------------------------------------------------

    def hot_articles(self, category: Optional[str] = None, read_num: Optional[int] = None,
                     last_id: Optional[int] = None,
                     published_at: Optional[str] = None) -> dict:
        """微信爆款文章。参考单价 0.10 元。每页 20 条。

        category 是字符串分类（keji / caijing / ai ...）；published_at 传最早的发布时间。
        注意 copyright_stat 的口径在新旧文档里不一致，别硬编码判断原创。
        """
        body: Dict[str, Any] = {}
        if category:
            body["category"] = category
        if read_num:
            body["read_num"] = read_num
        if published_at:
            body["published_at"] = published_at
        if last_id:
            body["last_id"] = last_id
        return self.request("POST", "/api/v2/hot/articles", body=body) or {}

    def hot_10w_articles(self, category: Optional[str] = None,
                         last_id: Optional[int] = None,
                         published_at: Optional[str] = None) -> dict:
        """10w+ 爆款文章（阅读量固定 ≥ 100000）。参考单价 0.10 元。

        category 是字符串分类；不支持 read_num。published_at 传最早的发布时间。
        """
        body: Dict[str, Any] = {}
        if category:
            body["category"] = category
        if published_at:
            body["published_at"] = published_at
        if last_id:
            body["last_id"] = last_id
        return self.request("POST", "/api/v2/10w/articles", body=body) or {}

    def toutiao_hot_articles(self, category: Optional[int] = None,
                             read_num: Optional[int] = None,
                             published_at: Optional[str] = None,
                             last_id: Optional[int] = None) -> dict:
        """头条爆款文章。参考单价 0.10 元。

        category 是整数分类（1=军事, 7=科技, 8=财经 ...），别套用微信的字符串分类。
        返回 {"items": [...], "last_id": ...}，last_id 为 None 表示到底。
        """
        body: Dict[str, Any] = {}
        if category is not None:
            body["category"] = category
        if read_num:
            body["read_num"] = read_num
        if published_at:
            body["published_at"] = published_at
        if last_id:
            body["last_id"] = last_id
        return self.request("POST", "/api/v2/hot/tt/articles", body=body) or {}

    # ------------------------------------------------------------------
    # 网络热榜
    # ------------------------------------------------------------------

    def hotrank(self, channel_id: int) -> List[dict]:
        """主流平台热点榜单。参考单价 0.01 元。限流 1 次/秒。

        channel_id：1=微博, 2=知乎, 3=百度, 4=抖音, 5=头条, 7=B站（没有 6）。
        返回的是裸数组。hot 字段是字符串，可能带前后空格，转数字前先 strip()。
        """
        try:
            channel_id = int(channel_id)
        except (TypeError, ValueError):
            raise ValueError("channel_id 必须是整数")
        if channel_id not in HOTRANK_CHANNELS:
            raise ValueError("未知的 channel_id：%s。支持：%s" % (
                channel_id, ", ".join("%s=%s" % (k, v) for k, v in sorted(HOTRANK_CHANNELS.items()))))
        return self.request("GET", "/api/v3/hotrank", params={"channel_id": channel_id}) or []

    # ------------------------------------------------------------------
    # 微博
    # ------------------------------------------------------------------

    def weibo_search(self, keyword: str) -> dict:
        """微博关键词搜索。参考单价 0.04 元。限流 1 QPS。

        返回 {"keyword": ..., "total": ..., "items": [...]}。
        items 里的 text 可能是截断的；is_long_text=true 时再调 weibo_detail()。
        """
        return self.request("POST", "/api/v3/weibo/search",
                            body={"keyword": keyword}) or {}

    def weibo_detail(self, mid: str) -> dict:
        """微博详情。参考单价 0.01 元。限流 1 QPS。

        返回完整正文 text / raw_text，以及 reposts_count / comments_count / attitudes_count。
        """
        return self.request("POST", "/api/v3/weibo/detail", body={"mid": mid}) or {}

    # ------------------------------------------------------------------
    # 抖音
    # ------------------------------------------------------------------

    def douyin_detail(self, aweme_id: str) -> dict:
        """抖音作品详情。参考单价 0.02 元。

        create_time 是 Unix 秒级时间戳；统计字段在 statistics 里。
        """
        return self.request("POST", "/api/v3/douyin/detail",
                            body={"aweme_id": aweme_id}) or {}

    def douyin_user_posts(self, sec_uid: str, cursor: Optional[Any] = None) -> dict:
        """抖音用户作品列表单页。参考单价 0.10 元。

        返回 {"total", "has_more", "cursor", "count", "awemes"}。
        has_more=1 时把返回的 cursor 传给下一次请求。
        """
        body: Dict[str, Any] = {"sec_uid": sec_uid}
        if cursor is not None:
            body["cursor"] = cursor
        return self.request("POST", "/api/v3/douyin/user/posts", body=body) or {}

    def iter_douyin_user_posts(self, sec_uid: str,
                               max_pages: Optional[int] = None) -> Iterator[dict]:
        """抖音用户作品列表，逐条 yield，自动翻页。每页 0.10 元。"""
        cursor = None
        page = 0
        while max_pages is None or page < max_pages:
            result = self.douyin_user_posts(sec_uid, cursor=cursor)
            items = result.get("awemes") or []
            for item in items:
                yield item
            page += 1
            if not result.get("has_more"):
                return
            next_cursor = result.get("cursor")
            if next_cursor is None or next_cursor == cursor:
                return
            cursor = next_cursor

    def douyin_comments(self, aweme_id: str, cursor: Optional[Any] = None) -> dict:
        """抖音作品评论单页。参考单价 0.04 元。

        返回 {"total", "has_more", "cursor", "count", "comments"}。
        comments[].cid 是评论 ID，查回复时要用它。
        """
        body: Dict[str, Any] = {"aweme_id": aweme_id}
        if cursor is not None:
            body["cursor"] = cursor
        return self.request("POST", "/api/v3/douyin/comments", body=body) or {}

    def iter_douyin_comments(self, aweme_id: str,
                             max_pages: Optional[int] = None) -> Iterator[dict]:
        """抖音作品评论，逐条 yield，自动翻页。每页 0.04 元。"""
        cursor = None
        page = 0
        while max_pages is None or page < max_pages:
            result = self.douyin_comments(aweme_id, cursor=cursor)
            items = result.get("comments") or []
            for item in items:
                yield item
            page += 1
            if not result.get("has_more"):
                return
            next_cursor = result.get("cursor")
            if next_cursor is None or next_cursor == cursor:
                return
            cursor = next_cursor

    def douyin_replies(self, aweme_id: str, comment_id: str,
                       cursor: Optional[Any] = None) -> dict:
        """抖音评论回复单页。参考单价 0.02 元。限流 1 QPS。

        comment_id 取「抖音评论列表」返回的 comments[].cid。
        返回 {"total", "has_more", "cursor", "count", "replies"}。
        """
        body: Dict[str, Any] = {"aweme_id": aweme_id, "comment_id": comment_id}
        if cursor is not None:
            body["cursor"] = cursor
        return self.request("POST", "/api/v3/douyin/replies", body=body) or {}

    def iter_douyin_replies(self, aweme_id: str, comment_id: str,
                            max_pages: Optional[int] = None) -> Iterator[dict]:
        """抖音评论回复，逐条 yield，自动翻页。每页 0.02 元。"""
        cursor = None
        page = 0
        while max_pages is None or page < max_pages:
            result = self.douyin_replies(aweme_id, comment_id, cursor=cursor)
            items = result.get("replies") or []
            for item in items:
                yield item
            page += 1
            if not result.get("has_more"):
                return
            next_cursor = result.get("cursor")
            if next_cursor is None or next_cursor == cursor:
                return
            cursor = next_cursor

    def douyin_search(self, keyword: str, cursor: Optional[Any] = None,
                      search_id: Optional[str] = None) -> dict:
        """抖音作品关键词搜索单页。参考单价 0.10 元。

        返回 {"awemes", "count", "cursor", "has_more", "search_id", "total"}。
        第二页起要把上一页的 cursor 和 search_id 一起带上。
        """
        body: Dict[str, Any] = {"keyword": keyword}
        if cursor is not None:
            body["cursor"] = cursor
        if search_id:
            body["search_id"] = search_id
        return self.request("POST", "/api/v3/douyin/search", body=body) or {}

    def iter_douyin_search(self, keyword: str,
                           max_pages: Optional[int] = None) -> Iterator[dict]:
        """抖音作品搜索，逐条 yield，自动翻页。每页 0.10 元。"""
        cursor = None
        search_id = None
        page = 0
        while max_pages is None or page < max_pages:
            result = self.douyin_search(keyword, cursor=cursor, search_id=search_id)
            items = result.get("awemes") or []
            for item in items:
                yield item
            page += 1
            if not result.get("has_more"):
                return
            next_cursor = result.get("cursor")
            next_search_id = result.get("search_id") or search_id
            if next_cursor is None or next_cursor == cursor:
                return
            cursor = next_cursor
            search_id = next_search_id

    # ------------------------------------------------------------------
    # 链接转换
    # ------------------------------------------------------------------

    def long2short(self, url: str) -> Optional[str]:
        """微信长链转短链。参考单价 0.01 元。

        带 poc_token 等会重定向的链接必须先转，否则别的接口会拒绝。
        **同一个链接重复转换会重复计费**——结果请本地缓存，别拿它做轮询。
        """
        data = self.request("POST", "/api/v2/articles/long2short", body={"url": url})
        return (data or {}).get("url")

    def sougou2wechat(self, url: str) -> Optional[str]:
        """搜狗临时链转微信永久链。参考单价 0.03 元。同一链接重复转换会重复计费。"""
        data = self.request("POST", "/api/v2/sougou2wechat", body={"url": url})
        return (data or {}).get("url")

    # ------------------------------------------------------------------
    # 账户
    # ------------------------------------------------------------------

    def balance(self) -> dict:
        """查余额。免费。返回 {balance, month_fee, last_30d_fee}，值是整数分，除以 100 即元（912 = 9.12 元）。

        新版文档只列了 balance；month_fee / last_30d_fee 是旧版字段，有就取。
        计费接口的响应会直接把 balance 放在 self.last_balance，
        日常监控用那个就行，不用额外调这个接口。
        """
        return self.request("GET", "/api/v2/user/balance") or {}

    def expense(self, page: int = 1, size: int = 50,
                start_at: Optional[str] = None, end_at: Optional[str] = None,
                endpoint_no: Optional[int] = None,
                next_id: Optional[int] = None) -> dict:
        """查消费明细。免费。

        **这是旧版文档的接口，新版文档和价目表都没有列**，先确认账号还能调用；
        不可用就改用余额变化或官网账单核对成本。fee 为负数表示扣费。
        """
        params: Dict[str, Any] = {"page": page, "size": size}
        if start_at:
            params["start_at"] = start_at
        if end_at:
            params["end_at"] = end_at
        if endpoint_no is not None:
            params["endpoint_no"] = endpoint_no
        if next_id is not None:
            params["next_id"] = next_id
        return self.request("GET", "/api/v2/user/expense", params=params) or {}


def _demo(app_id: str, app_secret: str, keyword: str) -> None:
    """命令行自测：搜一个号，拉一页历史发文，取第一篇的阅读量"""
    client = CimidataClient(app_id=app_id, app_secret=app_secret)

    bal = client.balance()
    print("余额：%.2f 元" % (bal.get("balance", 0) / 100))

    accounts = client.search_accounts(keyword)
    print("搜到 %d 个账号" % len(accounts))
    if not accounts:
        return

    account = accounts[0]
    print("选中：%s (wxid=%s, username=%s)" % (account["nickname"],
                                              account.get("wxid"), account.get("username")))

    articles = client.articles_history(wxid=account["wxid"])
    items = articles.get("items") or []
    print("拿到 %d 篇文章（last_id=%s）" % (len(items), articles.get("last_id")))

    if items:
        first = items[0]
        print("第一篇：", first["title"])
        data = client.article_data(first["content_url"])
        print("阅读量：%s  点赞：%s  在看：%s" % (data.get("read_num"),
                                                 data.get("old_like_num"),
                                                 data.get("like_num")))

    if client.last_balance is not None:
        print("扣费后余额：%.2f 元" % (client.last_balance / 100))


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 4:
        print(__doc__)
        print("用法：python cimidata_client.py <app_id> <app_secret> <公众号关键字>")
        sys.exit(1)

    _demo(sys.argv[1], sys.argv[2], sys.argv[3])
