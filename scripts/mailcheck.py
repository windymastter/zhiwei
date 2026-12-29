"""Evidence-only screening. Never visit a mail link or persist a message."""
import re
from email.utils import parseaddr
from urllib.parse import urlsplit

from fastapi import HTTPException
from pydantic import BaseModel, Field


class Link(BaseModel):
    label: str = Field(default="", max_length=500)
    href: str = Field(max_length=2048)


class Mail(BaseModel):
    text: str = Field(max_length=20000)
    subject: str = Field(default="", max_length=300)
    sender: str = Field(default="", max_length=500)
    links: list[Link] = Field(default_factory=list, max_length=50)


RULES = [
    ("promo", "促销或折扣", r"优惠券|限时优惠|促销|折扣|买一送一|立减|满减|特价|[0-9]+折|discount|coupon|sale ends|% off"),
    ("promo", "招揽或推广", r"立即抢购|立即购买|立即下单|免费领取|点击领取|扫码领取|推广合作|招商加盟|shop now|buy now|claim your offer"),
    ("promo", "订阅或群发提示", r"取消订阅|退订|unsubscribe|manage preferences"),
    ("urgent", "催促操作或威胁停用", r"紧急|立即验证|马上验证|即将失效|[一二三四五六七八九十两\d]+(?:个)?(?:分钟|小时)内|冻结|停用|封禁|urgent|immediately|suspend(?:ed)?|within \d+ hours"),
    ("secret", "要求提交账户信息", r"(?:提供|填写|输入|发送|告知|回复|提交|验证|更新|确认|核实|重新设置|重置).{0,14}?(?:密码|口令|验证码|银行卡号|身份证号|账户|账号)|(?:enter|confirm|verify|update|reset|send).{0,20}?(?:password|code|account|credentials)"),
    ("money", "付款或资金请求", r"汇款|转账|支付保证金|垫付|预付手续费|代购礼品卡|wire transfer|send money|gift cards?"),
    ("reward", "奖金或返利诱导", r"恭喜.{0,12}中奖|领取奖金|高额回报|稳赚不赔|claim your prize|lottery winner"),
]
URL = re.compile(r"https?://[a-zA-Z0-9._~:/?#\[\]@!$&'()*+,;=%-]+", re.I)
DOMAIN = re.compile(r"^(?:https?://)?(?:[\w-]+\.)+[\w-]{2,}(?::\d+)?(?:[/#?].*)?$", re.I)


def host(value):
    try:
        url = urlsplit(value if "://" in value else "https://" + value)
        if url.scheme not in {"http", "https"}:
            return ""
        return (url.hostname or "").rstrip(".").encode("idna").decode("ascii").lower()
    except (ValueError, UnicodeError):
        return ""


def inspect_mail(body: Mail):
    if not (body.subject.strip() or body.text.strip()):
        raise HTTPException(422, "请提供邮件主题或正文。")
    evidence = []
    def add(key, label, field, excerpt):
        evidence.append(dict(key=key, label=label, field=field, excerpt=excerpt[:180]))

    for key, label, pattern in RULES:
        for field, value in [("主题", body.subject), ("正文", body.text)]:
            for match in re.finditer(pattern, value, re.I):
                if key in ("money", "secret") and re.search(
                        r"不要|切勿|请勿|无需|不会|勿向|never|do not|don't", value[max(0,match.start()-16):match.start()], re.I):
                    continue
                add(key, label, field, match.group())
                break

    sender_domain = ""
    if body.sender:
        display, addr = parseaddr(body.sender)
        if "@" in addr:
            sender_domain = host(addr.rsplit("@",1)[1])
            shown = re.search(r"@([\w.-]+\.[A-Za-z]{2,})", display)
            if shown and sender_domain and host(shown[1]) != sender_domain:
                add("mismatch", "显示名称中的地址与发件域名不同", "发件人", f"{shown[1]} → {sender_domain}")
    targets = list(body.links)
    targets.extend(Link(href=s[:2048]) for s in URL.findall(body.text)[:50])
    domains = set()
    for link in targets:
        target = host(link.href.strip())
        if not target:
            continue
        domains.add(target)
        label = link.label.strip()
        if DOMAIN.fullmatch(label) and host(label).removeprefix("www.") != target.removeprefix("www."):
            add("mismatch", "显示域名与链接目标不一致", "链接", host(label)+" → "+target)
        if "@" in urlsplit(link.href).netloc:
            add("mismatch", "地址包含用户信息，需核实实际域名", "链接", target)

    flags = {item["key"] for item in evidence}
    promo = len({e["label"] for e in evidence if e["key"] == "promo"})
    strong = ("mismatch" in flags and bool(flags & {"urgent","secret","money","reward"})) or (
        bool(flags & {"money","secret"}) and bool(flags & {"urgent","reward"}))
    level = "high" if strong else "review" if flags - {"promo"} else "unknown" if len(body.text.strip()) < 8 else "quiet"
    return dict(
        level=level,
        phishing={"high":"优先核实","review":"建议复核","quiet":"未发现明显线索","unknown":"信息不足"}[level],
        marketing="疑似营销" if promo>=2 else "有推广线索" if promo else "无明显营销线索",
        sender=sender_domain, domains=sorted(domains), evidence=evidence,
        advice="请通过已知官方渠道独立核实，不要通过邮件提交密码、验证码或转账。" if level in ("high","review")
        else "这次检查仅覆盖可见内容。合法订阅也可能含营销措辞，未知链接仍需核实。",
        unchecked=([] if sender_domain else ["发件域名"])+([] if body.links and domains else ["按钮真实目标"])+["邮件认证","附件","目标网站内容"],
    )
