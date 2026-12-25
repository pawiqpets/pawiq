"""pawIQ Learn site builder (pre-launch, GitHub Pages).

Only APPROVED posts live in this repo (the repo is public). Drafts stay on the review page.
Source posts: _learn/posts/<handle>.html (house template body + header comments)
Registry:     _learn/posts.json  [{"handle": "...", "date": "YYYY-MM-DD", "hub": "Gut health", "updated": "YYYY-MM-DD" (optional, only after a real body-text change)}]
              hub can also come from a <!-- HUB: ... --> header comment in the post file.
Outputs:      blogs/learn.html                 -> https://www.pawiqpets.com/blogs/learn
              blogs/learn/<handle>.html        -> https://www.pawiqpets.com/blogs/learn/<handle>
              sitemap.xml (Learn URLs inside the LEARN markers only; other entries untouched)
Addresses match Shopify's blog URLs so posts can be imported at launch without redirects.
Usage: python3 _learn/build.py
"""
import datetime
import hashlib
import html
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://www.pawiqpets.com"
# Edit note at the end of posts (Roger, Dec 7, 2026): pilot on one post first; set to None to show on every post.
EDIT_NOTE_POSTS = None
EDIT_NOTE = '<p class="edit-note">Educational information, not veterinary advice. Spot an error? Email <a href="mailto:info@pawiqpets.com">info@pawiqpets.com</a>.<br><a href="/pages/editorial-policy">How we write Learn</a></p>'
LOGO = "/assets/learn/logo-charcoal.svg"
CSS_HREF = "/assets/learn/learn.css?v=20"
ORG_ID = SITE + "/#organization"
HUBS = ["Gut health", "Skin and coat", "Joints and mobility", "Calm and behavior", "Senior and life stages",
        "Food and safety", "Labels and ingredients", "Daily routines", "Seasonal care"]
NEIGHBOURS = {
    "Gut health": ["Food and safety", "Labels and ingredients"],
    "Skin and coat": ["Labels and ingredients", "Daily routines"],
    "Joints and mobility": ["Senior and life stages", "Daily routines"],
    "Calm and behavior": ["Daily routines", "Senior and life stages"],
    "Senior and life stages": ["Joints and mobility", "Food and safety"],
    "Food and safety": ["Gut health", "Labels and ingredients"],
    "Labels and ingredients": ["Gut health", "Skin and coat"],
    "Daily routines": ["Calm and behavior", "Skin and coat"],
    "Seasonal care": ["Food and safety", "Daily routines"],
}
SIZES = (480, 800, 1200)
e = html.escape



def mark_wide(html):
    """Tables with 3 or more columns get class wide (they scroll sideways on a phone); narrower ones fit as is."""
    def one(m):
        t = m.group(0)
        head = re.search(r"<thead>(.*?)</thead>", t, re.S)
        n = len(re.findall(r"<th[ >]", head.group(1))) if head else 0
        return t.replace("<table>", '<table class="wide">', 1) if n >= 3 else t
    return re.sub(r"<table>.*?</table>", one, html, flags=re.S)


def label_cells(html):
    """Phone tables: copy each column heading onto its cells (data-label) so the CSS can stack rows into cards."""
    def one(m):
        t = m.group(0)
        head = re.search(r"<thead>(.*?)</thead>", t, re.S)
        if not head:
            return t
        names = [re.sub(r"<[^>]+>", "", x).strip() for x in re.findall(r"<th[^>]*>(.*?)</th>", head.group(1), re.S)]
        def row(r):
            i = [-1]
            def cell(c):
                i[0] += 1
                if c.group(1) == "th" and "scope=\"row\"" in c.group(2): return c.group(0)
                lab = names[i[0]] if i[0] < len(names) else ""
                return "<td%s data-label=\"%s\">" % (c.group(2), lab.replace('"', "&quot;")) if c.group(1) == "td" else c.group(0)
            return re.sub(r"<(td|th)([^>]*)>", cell, r.group(0))
        body = re.search(r"<tbody>.*?</tbody>", t, re.S)
        return t.replace(body.group(0), re.sub(r"<tr>.*?</tr>", row, body.group(0), flags=re.S)) if body else t
    return re.sub(r"<table>.*?</table>", one, html, flags=re.S)

def meta(src, key):
    m = re.search(r"<!-- %s: (.*?) -->" % re.escape(key), src, re.S)
    return m.group(1).strip() if m else ""


def load(handle):
    src = open(os.path.join(ROOT, "_learn", "posts", handle + ".html"), encoding="utf-8").read()
    hero_page, credit, alt = [x.strip() for x in meta(src, "HERO").split("|")]
    body = re.sub(r"<!--.*?-->", "", src, flags=re.S).strip()
    words = len(re.sub(r"<[^>]+>", " ", body).split())
    return {
        "handle": handle,
        "title": meta(src, "TITLE"),
        "standfirst": meta(src, "STANDFIRST (excerpt)"),
        "mtitle": meta(src, "META TITLE"),
        "mdesc": meta(src, "META DESCRIPTION"),
        "hero_img": (SITE + "/assets/learn/img/%s.jpg" % handle) if os.path.exists(os.path.join(ROOT, "assets", "learn", "img", handle + ".jpg")) else meta(src, "HERO IMG"),
        "hero_page": hero_page,
        "credit": credit.replace("Credit: ", ""),
        "alt": alt.replace("ALT: ", ""),
        "body": body,
        "mins": max(1, round(words / 230)),
        "url": f"{SITE}/blogs/learn/{handle}",
        "hub": meta(src, "HUB"),
        "local_img": os.path.exists(os.path.join(ROOT, "assets", "learn", "img", handle + ".jpg")),
    }


def make_sizes(handle):
    """Write 480/800/1200 px copies of the hero next to the 1600 px original (needs Pillow; skipped without it)."""
    src = os.path.join(ROOT, "assets", "learn", "img", handle + ".jpg")
    if not os.path.exists(src):
        return
    try:
        from PIL import Image
    except ImportError:
        return
    im = None
    for w in SIZES:
        out = os.path.join(ROOT, "assets", "learn", "img", "%s-%d.jpg" % (handle, w))
        if os.path.exists(out) and os.path.getmtime(out) >= os.path.getmtime(src):
            continue
        im = im or Image.open(src).convert("RGB")
        h = round(im.height * w / im.width)
        im.resize((w, h), Image.LANCZOS).save(out, "JPEG", quality=72, optimize=True, progressive=True)


PIN_W, PIN_H, PIN_PHOTO = 1000, 1500, 800


def make_pin(p):
    """Write a 1000x1500 Pinterest image (photo on top, title below) to assets/learn/pins/<handle>.jpg. Needs Pillow; skipped without it."""
    handle = p["handle"]
    src = os.path.join(ROOT, "assets", "learn", "img", handle + ".jpg")
    out_dir = os.path.join(ROOT, "assets", "learn", "pins")
    out = os.path.join(out_dir, handle + ".jpg")
    if not os.path.exists(src):
        return
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return
    stamp = hashlib.sha256((p["title"] + "|" + hashlib.sha256(open(src, "rb").read()).hexdigest() + "|pin-v5").encode()).hexdigest()[:12]
    marker = os.path.join(ROOT, "_learn", "pins", handle + ".key")
    os.makedirs(os.path.dirname(marker), exist_ok=True)
    if os.path.exists(out) and os.path.exists(marker) and open(marker).read().strip() == stamp:
        return
    os.makedirs(out_dir, exist_ok=True)
    fonts = os.path.join(ROOT, "assets", "fonts")
    cream, ink, blue = (246, 246, 241), (0, 8, 11), (122, 195, 255)
    pin = Image.new("RGB", (PIN_W, PIN_H), cream)
    ph = Image.open(src).convert("RGB")
    scale = max(PIN_W / ph.width, PIN_PHOTO / ph.height)
    ph = ph.resize((round(ph.width * scale), round(ph.height * scale)), Image.LANCZOS)
    left, top = (ph.width - PIN_W) // 2, (ph.height - PIN_PHOTO) // 2
    pin.paste(ph.crop((left, top, left + PIN_W, top + PIN_PHOTO)), (0, 0))
    d = ImageDraw.Draw(pin)
    d.rectangle((0, PIN_PHOTO, PIN_W, PIN_PHOTO + 14), fill=blue)
    margin, box_top, box_bottom = 64, PIN_PHOTO + 56, PIN_H - 190
    title = p["title"]
    for size in range(140, 60, -4):
        f = ImageFont.truetype(os.path.join(fonts, "Thunder-LC.ttf"), size)
        def wrap(width):
            out, cur = [], ""
            for w in title.split():
                t = (cur + " " + w).strip()
                if d.textlength(t, font=f) <= width or not cur:
                    cur = t
                else:
                    out.append(cur)
                    cur = w
            return out + [cur]
        lines = wrap(PIN_W - 2 * margin)
        lh = round(size * 0.98)
        if len(lines) <= 4 and lh * len(lines) <= box_bottom - box_top:
            width = PIN_W - 2 * margin
            while width > 300 and len(wrap(width - 10)) == len(lines):
                width -= 10
            lines = wrap(width)
            break
    y = box_top
    for ln in lines:
        d.text((margin, y), ln, font=f, fill=ink)
        y += lh
    logo = Image.open(os.path.join(ROOT, "assets", "learn", "logo-charcoal.png")).convert("RGBA")
    logo = logo.resize((200, round(200 * logo.height / logo.width)), Image.LANCZOS)
    pin.paste(logo, (margin, PIN_H - 64 - logo.height), logo)
    sf = ImageFont.truetype(os.path.join(fonts, "Satoshi-Variable.ttf"), 32)
    try:
        sf.set_variation_by_name("Medium")
    except Exception:
        pass
    label = "Every fact linked to its source"
    d.text((PIN_W - margin - d.textlength(label, font=sf), PIN_H - 64 - 38), label, font=sf, fill=ink)
    pin.save(out, "JPEG", quality=82, progressive=True)
    open(marker, "w").write(stamp + "\n")


def update_pin_feed(posts):
    """RSS 2.0 feed for Pinterest auto-publish: one item per guide with its 1000x1500 pin image."""
    items = []
    for p, d in posts:
        img = os.path.join(ROOT, "assets", "learn", "pins", p["handle"] + ".jpg")
        if not os.path.exists(img):
            continue
        url = "%s/assets/learn/pins/%s.jpg" % (SITE, p["handle"])
        pub = datetime.datetime.strptime(d, "%Y-%m-%d").strftime("%a, %d %b %Y 15:00:00 +0000")
        items.append("  <item>\n    <title>%s</title>\n    <link>%s</link>\n    <guid isPermaLink=\"true\">%s</guid>\n    <pubDate>%s</pubDate>\n    <description>%s</description>\n    <enclosure url=\"%s\" length=\"%d\" type=\"image/jpeg\"/>\n    <media:content url=\"%s\" medium=\"image\" type=\"image/jpeg\" width=\"%d\" height=\"%d\"/>\n  </item>"
                     % (e(p["title"]), p["url"], p["url"], pub, e(p["mdesc"]), url, os.path.getsize(img), url, PIN_W, PIN_H))
    out = ['<?xml version="1.0" encoding="utf-8"?>', '<rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/">', "<channel>",
           "  <title>pawIQ Learn</title>", "  <link>%s/blogs/learn</link>" % SITE,
           "  <description>Plain answers to the questions dog owners ask, with every fact linked to its source.</description>",
           "  <language>en-us</language>"] + items + ["</channel>", "</rss>"]
    open(os.path.join(ROOT, "pinterest.xml"), "w", encoding="utf-8").write("\n".join(out) + "\n")


def srcset(p):
    """srcset for a local hero, empty for a hotlinked one."""
    if not p.get("local_img"):
        return ""
    parts = []
    for w in SIZES:
        if os.path.exists(os.path.join(ROOT, "assets", "learn", "img", "%s-%d.jpg" % (p["handle"], w))):
            parts.append("%s/assets/learn/img/%s-%d.jpg %dw" % (SITE, p["handle"], w, w))
    if not parts:
        return ""
    parts.append("%s %dw" % (p["hero_img"], 1600))
    return ' srcset="%s"' % ", ".join(parts)


def card_srcset(p):
    """480 and 800 px copies for Learn cards, so phones load the small one (outside audit #23, Dec 15, 2026)."""
    if not p.get("local_img"):
        return ""
    parts = ["%s/assets/learn/img/%s-%d.jpg %dw" % (SITE, p["handle"], w, w) for w in (480, 800) if os.path.exists(os.path.join(ROOT, "assets", "learn", "img", "%s-%d.jpg" % (p["handle"], w)))]
    return (' srcset="%s" sizes="(max-width: 700px) 92vw, 360px"' % ", ".join(parts)) if len(parts) == 2 else ""


def card_img(p):
    """Card image: the 800 px copy when it exists, else the original."""
    if p.get("local_img") and os.path.exists(os.path.join(ROOT, "assets", "learn", "img", "%s-800.jpg" % p["handle"])):
        return "%s/assets/learn/img/%s-800.jpg" % (SITE, p["handle"])
    return p["hero_img"]


def signup_href(handle):
    return "https://www.pawiqpets.com/?src=learn-%s#signupBlock" % handle


GA_ID = "G-8HJWP2B6DD"  # Google Analytics 4, stream "pawIQ site" (Roger, Nov 2, 2026)


def head(title, desc, url, og_type, og_image, extra=""):
    return f"""<!doctype html>
<html lang="en">
<head>
<script async src="https://www.googletagmanager.com/gtag/js?id={GA_ID}"></script>
<script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments);}}gtag('js',new Date());gtag('config','{GA_ID}');
document.addEventListener('click',function(ev){{var a=ev.target.closest&&ev.target.closest('a[href*="#signupBlock"]');if(a)gtag('event','learn_signup_click',{{link_url:a.href,page_path:location.pathname}});}});</script>
<meta charset="utf-8">
<link rel="icon" type="image/svg+xml" href="/favicon.svg">
<link rel="icon" type="image/png" sizes="32x32" href="/favicon-32.png">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{url}">
<meta name="robots" content="index, follow, max-image-preview:large">
<meta name="theme-color" content="#F6F6F1">
<meta property="og:type" content="{og_type}">
<meta property="og:url" content="{url}">
<meta property="og:site_name" content="pawIQ">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:image" content="{e(og_image)}">
<meta property="og:locale" content="en_US">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{e(title)}">
<meta name="twitter:description" content="{e(desc)}">
<link rel="preload" href="/assets/fonts/Thunder-LC.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="/assets/fonts/Satoshi-Variable.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="{CSS_HREF}">
<link rel="alternate" type="application/atom+xml" title="pawIQ Learn" href="{SITE}/blogs/learn/feed.xml">
{extra}</head>
<body>
<header class="site-head"><a class="logo" href="/" aria-label="pawIQ home"><img src="{LOGO}" alt="pawIQ" width="120" height="36"></a><a class="head-link" href="/#signupBlock">Get launch updates</a></header>
"""


FOOT = """<footer class="site-foot"><a href="/blogs/learn">Learn</a><a href="/pages/tools">Tools</a><a href="/">Home</a><a href="/#signupBlock">Get launch updates</a><a href="/pages/editorial-policy">How we write Learn</a><a href="/policies/privacy-policy">Privacy policy</a></footer>
<script>document.querySelectorAll(".table-wrap").forEach(function(w){function f(){w.classList.toggle("has-more",w.scrollWidth-w.clientWidth-w.scrollLeft>4)}f();w.addEventListener("scroll",f,{passive:true});addEventListener("resize",f)})</script>
</body>
</html>
"""


def faq_items(body):
    sec = re.search(r'<section class="learn-faq">(.*?)</section>', body, re.S)
    if not sec:
        return []
    clean = lambda t: html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<sup>.*?</sup>", "", t, flags=re.S))).strip()
    return [(clean(q), clean(a)) for q, a in re.findall(r"<h3>(.*?)</h3>\s*<p>(.*?)</p>", sec.group(1), re.S)]


def fmt_date(d):
    return datetime.date.fromisoformat(d).strftime("%B %-d, %Y")


TOOL_LINKS = {}

# "On this page" jump links (system audit Dec 2026, report 3, template row 7; Roger approved Dec 25, 2026).
# Shown only on long posts: at least TOC_MIN_WORDS words AND at least TOC_MIN_SECTIONS H2 sections,
# not counting the headings in TOC_SKIP. Built from the H2 headings, so no post file is edited by hand.
TOC_MIN_WORDS = 1200
TOC_MIN_SECTIONS = 4
TOC_TITLE = "On this page"
TOC_SKIP = ("sources",)                # never listed
TOC_NOT_COUNTED = ("sources", "frequently asked questions")  # listed or not, these do not count as sections
# Time and time zone added to machine-readable dates (system audit Dec 2026, report 3, finding T11: Google and Bing
# ask for a time zone). 10:30 AM Vancouver is when the hub's daily publish job runs; British Columbia keeps UTC-7 all year.
# A fixed text, so every machine builds the same pages. The date a reader sees does not change.
DATE_STAMP = "T10:30:00-07:00"


def stamp(d):
    """2026-10-28 -> 2026-10-28T10:30:00-07:00. Used in JSON-LD, Open Graph and the sitemap."""
    return d + DATE_STAMP if d and re.fullmatch(r"\d{4}-\d\d-\d\d", d) else d


def heading_slug(inner):
    t = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<sup>.*?</sup>", "", inner, flags=re.S)))
    t = t.lower().replace("'", "").replace("\u2019", "")
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-") or "section"


def heading_ids(body):
    """Give every H2 a stable id made from its own words (an id already in the post, such as vet-asap, is kept).
    Returns the new body and the list of (id, plain heading text) in page order."""
    used = set(re.findall(r'\bid="([^"]+)"', body))
    found = []
    def one(m):
        attrs, inner = m.group(1), m.group(2)
        text = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<sup>.*?</sup>", "", inner, flags=re.S))).strip()
        had = re.search(r'\bid="([^"]+)"', attrs)
        if had:
            found.append((had.group(1), text))
            return m.group(0)
        base = heading_slug(inner)
        hid, n = base, 2
        while hid in used:
            hid, n = "%s-%d" % (base, n), n + 1
        used.add(hid)
        found.append((hid, text))
        return '<h2%s id="%s">%s</h2>' % (attrs, hid, inner)
    return re.sub(r"<h2([^>]*)>(.*?)</h2>", one, body, flags=re.S), found


def toc_html(heads, words):
    """The "On this page" list for a long post, or an empty string for a short one."""
    key = lambda t: t.rstrip(".").strip().lower()
    sections = [h for h in heads if key(h[1]) not in TOC_NOT_COUNTED]
    if words < TOC_MIN_WORDS or len(sections) < TOC_MIN_SECTIONS:
        return ""
    items = "".join('<li><a href="#%s">%s</a></li>' % (i, e(t.rstrip(".") if key(t) in TOC_NOT_COUNTED else t)) for i, t in heads if key(t) not in TOC_SKIP)
    return '<nav class="toc" aria-label="%s"><p class="toc-title">%s</p><ol>%s</ol></nav>\n' % (TOC_TITLE, TOC_TITLE, items)


def render_post(p, date, review_html="", others=()):
    article_ld = {
        "@context": "https://schema.org", "@type": "BlogPosting", "headline": p["title"],
        "description": p["mdesc"], "image": [p["hero_img"]],
        "author": {"@type": "Organization", "@id": ORG_ID, "name": "pawIQ", "url": SITE + "/"},
        "publisher": {"@type": "Organization", "@id": ORG_ID, "name": "pawIQ", "url": SITE + "/", "logo": {"@type": "ImageObject", "url": SITE + "/assets/learn/logo-charcoal.png"}},
        "mainEntityOfPage": p["url"], "url": p["url"], "inLanguage": "en-US",
        "isPartOf": {"@type": "Blog", "@id": SITE + "/blogs/learn", "name": "pawIQ Learn"},
        "wordCount": len(re.sub(r"<[^>]+>", " ", p["body"]).split()),
    }
    cites = re.findall(r'<li id="src-\d+">.*?<a href="([^"]+)"[^>]*>(.*?)</a>', p["body"], re.S)
    if cites:
        article_ld["citation"] = [{"@type": "CreativeWork", "name": n.strip(), "url": u} for u, n in cites]
    if date:
        article_ld["datePublished"] = stamp(date)
        article_ld["dateModified"] = stamp(p.get("updated") or date)
    lds = [article_ld]
    faqs = faq_items(p["body"])
    if faqs:
        lds.append({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faqs]})
    lds.append({"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Home", "item": SITE + "/"},
        {"@type": "ListItem", "position": 2, "name": "Learn", "item": SITE + "/blogs/learn"},
        {"@type": "ListItem", "position": 3, "name": p["mtitle"].replace(" | pawIQ", ""), "item": p["url"]}]})
    extra = "".join('<script type="application/ld+json">%s</script>\n' % json.dumps(x, ensure_ascii=False) for x in lds)
    if date:
        extra = ('<meta property="article:published_time" content="%s">\n<meta property="article:modified_time" content="%s">\n' % (stamp(date), stamp(p.get("updated") or date))) + extra
    extra = ('<meta property="article:author" content="pawIQ">\n<meta property="article:section" content="Learn">\n<meta name="twitter:image" content="%s">\n' % e(p["hero_img"])) + extra
    body = mark_wide(p["body"]).replace("<table", '<div class="table-wrap"><table').replace("</table>", '</table></div><p class="swipe-hint" aria-hidden="true">Swipe the table for more</p>')
    body = re.sub(r"<p>pawIQ ", '<p class="closing">pawIQ ', body, count=1)
    # Tag the launch-list link with the post it came from, so signups can be traced to Learn.
    body = body.replace('href="https://www.pawiqpets.com/#signupBlock"', 'href="%s"' % signup_href(p["handle"]))
    credit = re.sub(r"Photo by (.*?) on Unsplash",
                    r'Photo by \1 on <a href="%s" rel="noopener" target="_blank">Unsplash</a>' % e(p["hero_page"]), e(p["credit"]))
    # Edit note sits at the very end of the post, under Sources (Roger, Dec 7, 2026).
    if EDIT_NOTE_POSTS is None or p["handle"] in EDIT_NOTE_POSTS:
        body = body + EDIT_NOTE
    tl = TOOL_LINKS.get(p["handle"])
    tool_html = ('<p class="related-tool"><strong>Free tool:</strong> <a href="%s">%s</a>. %s</p>\n' % (tl[0], tl[1], tl[2])) if tl else ""
    reviewed = p.get("updated") or date
    date_label = fmt_date(reviewed) if reviewed else "Draft, not published"
    # Answer first (outside audit #18, Roger Dec 15, 2026): the post's opening answer paragraph sits above the hero photo.
    lead = ""
    m = re.match(r"\s*(<p\b.*?</p>)", body, re.S)
    if m:
        lead, body = m.group(1), body[m.end():].lstrip()
    body, heads = heading_ids(body)
    toc = toc_html(heads, article_ld["wordCount"])
    if toc:
        # The list sits right above the first section heading, after any opening paragraphs, so the opening reads in one piece.
        i = body.find("<h2")
        body = body[:i] + toc + body[i:]
    return head(p["mtitle"], p["mdesc"], p["url"], "article", p["hero_img"], extra) + f"""<main>
<div class="wrap">
<p class="crumb"><a href="/">Home</a> / <a href="/blogs/learn">Learn</a></p>
</div>
<article>
<div class="wrap">
<h1>{e(p["title"])}</h1>
<p class="standfirst">{e(p["standfirst"])}</p>
<p class="meta">Written by the pawIQ team · {("Last updated <time datetime=\"%s\">%s</time>" % (reviewed, date_label)) if reviewed else date_label} · {p["mins"]} min read</p>
</div>
{('<div class="wrap post lead-answer">' + lead + '</div>') if lead else ''}
<figure class="hero"><img src="{e(p["hero_img"])}"{srcset(p)} sizes="(max-width: 1100px) 100vw, 1100px" alt="{e(p["alt"])}" width="1600" height="1067" fetchpriority="high"><figcaption>{credit}</figcaption></figure>
<div class="wrap post post-body">
{body}
{tool_html}</div>
</article>
{more_block(related(p, others))}</main>
{review_html}""" + FOOT


DIGESTIVE_SYMPTOMS = re.compile(r"\b(stool|poop|diarrh\w*|vomit\w*|stomach upset|upset stomach|upset (?:your|a|the) (?:dog's )?stomach|gurgl\w*|constipat\w*|gas|bloat\w*)\b", re.I)


LOAD = {}  # how many related-cards each post has been given so far: spreads links so no guide is left with almost none (Nov 6, 2026)


def related(p, others):
    """Up to 3 related posts: same hub, then neighbouring hubs, then newest. Evergreen posts never show seasonal ones."""
    pool = [x for x in others if not (p.get("hub") != "Seasonal care" and x[0].get("hub") == "Seasonal care")]
    # Never show a gut-health card on a post that discusses digestive symptoms (Roger, Nov 5, 2026).
    if p.get("hub") != "Gut health" and DIGESTIVE_SYMPTOMS.search(re.sub(r"<[^>]+>", " ", p.get("body", ""))):
        pool = [x for x in pool if x[0].get("hub") != "Gut health"]
    hub = p.get("hub")
    order = [hub] + NEIGHBOURS.get(hub, []) if hub else []
    picks = []
    for h in order:
        picks += sorted([x for x in pool if x[0].get("hub") == h and x not in picks], key=lambda x: LOAD.get(x[0]["handle"], 0))
    picks += sorted([x for x in pool if x not in picks], key=lambda x: LOAD.get(x[0]["handle"], 0))
    picks = picks[:3]
    for x in picks:
        LOAD[x[0]["handle"]] = LOAD.get(x[0]["handle"], 0) + 1
    return picks


def more_block(others):
    picks = list(others)[:3]
    if not picks:
        return '<section class="wrap more"><h2>More from Learn.</h2><p><a href="/blogs/learn">Browse all Learn articles</a></p></section>\n'
    cards = "\n".join(f"""<li class="card"><a href="/blogs/learn/{p["handle"]}">
<img src="{e(card_img(p))}"{card_srcset(p)} alt="{e(p["alt"])}" width="800" height="533" loading="lazy">
<span class="card-title">{e(p["title"])}</span></a></li>""" for p, _ in picks)
    return f'<section class="wrap wide more"><h2>More from Learn.</h2><ul class="cards">\n{cards}\n</ul><p><a href="/blogs/learn">Browse all Learn articles</a></p></section>\n'


def card(p, d):
    return f"""<li class="card"><a href="/blogs/learn/{p["handle"]}">
<img src="{e(card_img(p))}"{card_srcset(p)} alt="{e(p["alt"])}" width="800" height="533" loading="lazy">
<span class="card-meta">{fmt_date(d)} · {p["mins"]} min read</span>
<span class="card-title">{e(p["title"])}</span>
<span class="card-sf">{e(p["standfirst"])}</span></a></li>"""


def slug(h):
    return re.sub(r"[^a-z0-9]+", "-", h.lower()).strip("-")


def render_index(posts):
    url = SITE + "/blogs/learn"
    title = "Dog health and care guides | pawIQ Learn"
    desc = "Plain answers to the questions dog owners ask about digestion, skin and coat, nutrition and daily care, with every fact linked to its source."
    ld = {"@context": "https://schema.org", "@type": "Blog", "name": "pawIQ Learn", "url": url, "description": desc,
          "publisher": {"@type": "Organization", "@id": ORG_ID, "name": "pawIQ", "url": SITE + "/"},
          "blogPost": [{"@type": "BlogPosting", "headline": p["title"], "url": p["url"], "datePublished": stamp(d)} for p, d in posts]}
    # Audit round 2 #2, #32: the product topics (Gut health, Labels and ingredients) always get their own section, first,
    # with stable #anchors; other hubs get one once they have 3+ posts; the rest go under "More guides".
    always = ["Gut health", "Labels and ingredients", "Skin and coat"]
    big = [h for h in always if any(p.get("hub") == h for p, _ in posts)] + [h for h in HUBS if h not in always and sum(1 for p, _ in posts if p.get("hub") == h) >= 3]
    groups = [(h, [(p, d) for p, d in posts if p.get("hub") == h]) for h in big]
    rest = [(p, d) for p, d in posts if p.get("hub") not in big]
    if rest:
        groups.append(("More guides", rest))
    if big:
        nav = '<nav class="topic-nav" aria-label="Topics">' + "".join(f'<a href="#{slug(h)}">{e(h)}</a>' for h, _ in groups) + "</nav>"
        sections = nav + "\n".join(f"""<section class="hub" id="{slug(h)}"><h2>{e(h)}.</h2><ul class="cards">
{chr(10).join(card(p, d) for p, d in items)}
</ul></section>""" for h, items in groups)
    else:
        sections = '<ul class="cards">\n' + "\n".join(card(p, d) for p, d in posts) + "\n</ul>"
    empty = '<p class="standfirst">New posts are on the way.</p>' if not posts else ""
    return head(title, desc, url, "website", posts[0][0]["hero_img"] if posts else SITE + "/assets/og-image.png",
                '<script type="application/ld+json">%s</script>\n' % json.dumps(ld, ensure_ascii=False)) + f"""<main class="wrap wide">
<h1>Learn.</h1>
<p class="standfirst">Plain answers to the questions dog owners ask, with every fact linked to its source.</p>
{empty}{sections}
<p class="edit-note">Educational information, not veterinary advice. Spot an error? Email <a href="mailto:info@pawiqpets.com">info@pawiqpets.com</a>.<br><a href="/pages/editorial-policy">How we write Learn</a></p>
</main>
""" + FOOT


# Main guide of a hub: other posts in the hub are meant to link to it (system audit Dec 2026, report 3, finding T6).
HUB_GUIDES = ("dog-gut-health",)
HUB_GUIDE_MIN_LINKS = 6


def link_report(posts):
    """Warn about posts with fewer than 2 in-body links from other posts, and evergreen posts linking to seasonal ones."""
    hub = {p["handle"]: p.get("hub") for p, _ in posts}
    inbound = {h: 0 for h in hub}
    for p, _ in posts:
        targets = set(re.findall(r'href="(?:https://www\.pawiqpets\.com)?/blogs/learn/([a-z0-9-]+)"', p["body"]))
        for t in targets - {p["handle"]}:
            if t in inbound:
                inbound[t] += 1
            if hub.get(p["handle"]) != "Seasonal care" and hub.get(t) == "Seasonal care":
                print("WARN evergreen links to seasonal:", p["handle"], "->", t)
    for h, n in inbound.items():
        if n < 2 and len(posts) > 2:
            print("WARN fewer than 2 inbound links:", h, "(%d)" % n)
        elif h in HUB_GUIDES and n < HUB_GUIDE_MIN_LINKS:
            print("WARN hub guide has fewer than %d inbound links:" % HUB_GUIDE_MIN_LINKS, h, "(%d)" % n)
    for h, v in hub.items():
        if not v:
            print("WARN no hub set:", h)


PAGES = [
    # (source file, output path, url path, title, description, h1, article class)
    ("privacy-policy.html", "policies/privacy-policy.html", "/policies/privacy-policy", "Privacy policy | pawIQ",
     "How pawIQ (Pawz Best Group Inc.) collects, uses and protects your personal information.", "Privacy policy.", ""),
    ("editorial-policy.html", "pages/editorial-policy.html", "/pages/editorial-policy", "How we write Learn | pawIQ",
     "Who approves pawIQ Learn articles, where the facts come from, how we use AI and how to report a correction.", "How we write Learn.", "quiet"),
    ("dog-age-calculator.html", "pages/dog-age-calculator.html", "/pages/dog-age-calculator", "Dog age calculator: dog years to human years | pawIQ",
     "Free dog years to human years calculator with a chart by age. Convert either way using the common chart or a 2020 DNA study.", "Dog age calculator.", "tool"),
    ("dog-supplement-cost-calculator.html", "pages/dog-supplement-cost-calculator.html", "/pages/dog-supplement-cost-calculator", "Dog supplement cost calculator, per day and month | pawIQ",
     "Enter the package price, quantity and servings to calculate daily and monthly cost. Free, with no signup.", "Dog supplement cost calculator.", "tool"),
    ("tools-index.html", "pages/tools.html", "/pages/tools", "Free dog calculators and checklists | pawIQ",
     "Free dog age and supplement cost calculators plus printable checklists for dog boarding and winter dog walks.", "Tools and checklists.", "tool"),
    ("dog-boarding-checklist.html", "pages/dog-boarding-checklist.html", "/pages/dog-boarding-checklist", "Dog boarding checklist: first stay, printable | pawIQ",
     "Printable dog boarding checklist: choosing a facility, vaccines, what to pack, emergency contacts and pickup day, from vet school and AVMA guidance.", "Dog boarding checklist.", "tool"),
    ("cold-weather-dog-walk-checklist.html", "pages/cold-weather-dog-walk-checklist.html", "/pages/cold-weather-dog-walk-checklist", "Cold weather dog walk checklist, printable | pawIQ",
     "Printable winter dog walk checklist: what to check before, during and after a cold walk, from veterinary school and AVMA guidance.", "Cold weather dog walk checklist.", "tool"),
]


TOOL_DATE = "2026-11-06"
CALCS = ("dog-age-calculator", "dog-supplement-cost-calculator")


def tool_ld(src, url_path, title, desc, h1, body):
    """JSON-LD for tool pages: WebApplication (calculators) or ItemList (checklists), FAQPage from question headings, breadcrumbs."""
    url = SITE + url_path
    clean = lambda t: html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<sup>.*?</sup>", "", t, flags=re.S))).strip()
    graph = []
    slug = url_path.rsplit("/", 1)[-1]
    if slug in CALCS:
        graph.append({"@type": "WebApplication", "name": h1.rstrip("."), "url": url, "description": desc, "applicationCategory": "UtilitiesApplication",
                      "operatingSystem": "Any", "browserRequirements": "Requires JavaScript", "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
                      "dateModified": TOOL_DATE, "publisher": {"@type": "Organization", "name": "pawIQ", "url": SITE + "/"}})
    elif url_path == "/pages/tools":
        tl = re.findall(r'<li><a href="(/pages/[^"]+)">(.*?)</a>', body)
        graph.append({"@type": "CollectionPage", "name": h1.rstrip("."), "url": url, "dateModified": TOOL_DATE, "mainEntity": {"@type": "ItemList",
                      "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": clean(n), "url": SITE + u} for i, (u, n) in enumerate(tl)]}})
    else:
        graph.append({"@type": "WebPage", "name": h1.rstrip("."), "url": url, "description": desc, "dateModified": TOOL_DATE,
                      "publisher": {"@type": "Organization", "name": "pawIQ", "url": SITE + "/"}})
        items = [clean(x) for x in re.findall(r'<li><label><input type="checkbox"> <span>(.*?)</span></label></li>', body, re.S)]
        if items:
            graph.append({"@type": "ItemList", "name": h1.rstrip("."), "numberOfItems": len(items),
                          "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": t} for i, t in enumerate(items)]})
    faqs = [(clean(q), clean(a)) for q, a in re.findall(r"<h2>([^<]*\?)</h2>\s*<p>(.*?)</p>", body, re.S)]
    if faqs:
        graph.append({"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faqs]})
    crumbs = [("Home", SITE + "/"), ("Tools", SITE + "/pages/tools")] + ([(h1.rstrip("."), url)] if url_path != "/pages/tools" else [])
    graph.append({"@type": "BreadcrumbList", "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": n, "item": u} for i, (n, u) in enumerate(crumbs)]})
    return '<script type="application/ld+json">%s</script>\n' % json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False)


def render_page(src, url_path, title, desc, h1, cls=""):
    body = open(os.path.join(ROOT, "_learn", "pages", src), encoding="utf-8").read()
    extra = tool_ld(src, url_path, title, desc, h1, body) if cls == "tool" else ""
    if url_path == "/pages/editorial-policy":
        extra = '<script type="application/ld+json">%s</script>\n' % json.dumps({"@context": "https://schema.org", "@graph": [
            {"@type": "AboutPage", "name": "Editorial policy", "url": SITE + url_path, "description": desc, "dateModified": TOOL_DATE,
             "publisher": {"@type": "Organization", "name": "pawIQ", "url": SITE + "/"}},
            {"@type": "BreadcrumbList", "itemListElement": [{"@type": "ListItem", "position": 1, "name": "Home", "item": SITE + "/"},
                                                            {"@type": "ListItem", "position": 2, "name": "Editorial policy", "item": SITE + url_path}]}]}, ensure_ascii=False)
    crumb = ""
    if cls == "tool":
        crumb = '<p class="crumb"><a href="/">Home</a> / ' + ('Tools' if url_path == "/pages/tools" else '<a href="/pages/tools">Tools</a> / ' + e(h1.rstrip("."))) + '</p>\n'
    stamp = '<p class="meta">Last updated <time datetime="%s">%s</time> · Built from the sources listed on this page. See our <a href="/pages/editorial-policy">editorial policy</a>.</p>\n' % (TOOL_DATE, fmt_date(TOOL_DATE)) if cls == "tool" and url_path != "/pages/tools" else ("" if cls != "tool" else '<p class="meta">Last updated <time datetime="%s">%s</time></p>\n' % (TOOL_DATE, fmt_date(TOOL_DATE)))
    return head(title, desc, SITE + url_path, "website", SITE + "/assets/og-image.png", extra) + f"""<main>
<article class="wrap post{(" " + cls) if cls else ""}">
{crumb}<h1>{e(h1)}</h1>
{stamp}{body}
</article>
</main>
""" + FOOT


def update_sitemap(posts):
    path = os.path.join(ROOT, "sitemap.xml")
    s = open(path, encoding="utf-8").read()
    s = re.sub(r"\s*<!-- LEARN START -->.*?<!-- LEARN END -->\s*", "\n", s, flags=re.S)
    s = re.sub(r"\n{3,}", "\n\n", s)
    latest = max([d for _, d in posts], default=None)
    entries = [f"  <url>\n    <loc>{SITE}/blogs/learn</loc>\n" + (f"    <lastmod>{stamp(latest)}</lastmod>\n" if latest else "") + "  </url>",
               f"  <url>\n    <loc>{SITE}/pages/editorial-policy</loc>\n    <lastmod>{stamp(TOOL_DATE)}</lastmod>\n  </url>",
               f"  <url>\n    <loc>{SITE}/pages/dog-age-calculator</loc>\n    <lastmod>{stamp(TOOL_DATE)}</lastmod>\n  </url>",
               f"  <url>\n    <loc>{SITE}/pages/dog-supplement-cost-calculator</loc>\n    <lastmod>{stamp(TOOL_DATE)}</lastmod>\n  </url>"]
    entries += [f"  <url>\n    <loc>{SITE}/pages/tools</loc>\n    <lastmod>{stamp(TOOL_DATE)}</lastmod>\n  </url>"] + [f"  <url>\n    <loc>{SITE}/pages/{h}</loc>\n    <lastmod>{stamp(TOOL_DATE)}</lastmod>\n  </url>" for h in ("dog-boarding-checklist", "cold-weather-dog-walk-checklist")]
    entries += [f"  <url>\n    <loc>{p['url']}</loc>\n    <lastmod>{stamp(p.get('updated') or d)}</lastmod>\n  </url>" for p, d in posts]
    block = "\n  <!-- LEARN START -->\n" + "\n\n".join(entries) + "\n  <!-- LEARN END -->\n"
    s = s.rstrip().replace("</urlset>", "").rstrip() + "\n" + block + "\n</urlset>\n"
    open(path, "w", encoding="utf-8").write(s)


def update_feed(posts):
    """Atom feed of Learn guides. Submitted in Search Console as a sitemap and pinged to the WebSub hub on deploy."""
    hub = "https://pubsubhubbub.appspot.com/"
    furl = SITE + "/blogs/learn/feed.xml"
    latest = max([(p.get("updated") or d) for p, d in posts], default=datetime.date.today().isoformat())
    out = ['<?xml version="1.0" encoding="utf-8"?>', '<feed xmlns="http://www.w3.org/2005/Atom">',
           "  <title>pawIQ Learn</title>", "  <subtitle>Dog health and care guides from pawIQ.</subtitle>",
           f'  <link rel="self" type="application/atom+xml" href="{furl}"/>', f'  <link rel="hub" href="{hub}"/>',
           f'  <link rel="alternate" type="text/html" href="{SITE}/blogs/learn"/>', f"  <id>{furl}</id>",
           f"  <updated>{latest}T00:00:00Z</updated>", "  <author><name>pawIQ</name></author>"]
    for p, d in posts:
        out += ["  <entry>", f"    <title>{e(p['title'])}</title>", f'    <link rel="alternate" type="text/html" href="{p["url"]}"/>',
                f"    <id>{p['url']}</id>", f"    <published>{d}T00:00:00Z</published>",
                f"    <updated>{p.get('updated') or d}T00:00:00Z</updated>", f"    <summary>{e(p['mdesc'])}</summary>", "  </entry>"]
    out.append("</feed>")
    open(os.path.join(ROOT, "blogs", "learn", "feed.xml"), "w", encoding="utf-8").write("\n".join(out) + "\n")


def seo_lint(posts):
    """Build-time SEO checks (warnings only): title and meta length, duplicates, hero alt text, H1/title match, canonical host."""
    seen_t, seen_d = {}, {}
    for p, _ in posts:
        h = p["handle"]
        t, d = p["mtitle"], p["mdesc"]
        if len(t) > 62: print("WARN title over 62 chars (%d): %s" % (len(t), h))
        if not 120 <= len(d) <= 165: print("WARN meta description %d chars (aim 120 to 165): %s" % (len(d), h))
        if t in seen_t: print("WARN duplicate title:", h, "=", seen_t[t])
        if d in seen_d: print("WARN duplicate meta description:", h, "=", seen_d[d])
        seen_t[t], seen_d[d] = h, h
        if len(p["alt"].split()) < 4: print("WARN hero alt text too short:", h)
        if not p["url"].startswith("https://www.pawiqpets.com/"): print("WARN non-canonical host:", h)
        if re.search(r"<h1", p["body"]): print("WARN body contains an H1 (template adds one):", h)
        if "learn-sources" not in p["body"]: print("WARN no sources block:", h)


def update_llms(posts):
    """llms.txt Learn list, rebuilt from the registry so titles never go stale (outside audit #22, Dec 15, 2026)."""
    path = os.path.join(ROOT, "llms.txt")
    s = open(path, encoding="utf-8").read()
    head_line = "- [Learn index](%s/blogs/learn)\n" % SITE
    i = s.index(head_line) + len(head_line)
    j = s.index("\n## ", i)
    lines = ["- [%s](%s): %s" % (p["title"], p["url"], re.sub(r"\s+", " ", p["standfirst"]).strip()) for p, d in sorted(posts, key=lambda x: x[1])]
    open(path, "w", encoding="utf-8").write(s[:i] + "\n".join(lines) + "\n" + s[j:])


def update_home(posts):
    """Homepage: the 3 newest Learn guides as plain links between the LATEST markers (internal links for crawling)."""
    path = os.path.join(ROOT, "index.html")
    s = open(path, encoding="utf-8").read()
    top = sorted(posts, key=lambda x: (x[1], x[0].get("updated") or ""), reverse=True)[:3]
    lis = "".join('<li><a href="/blogs/learn/%s">%s</a></li>' % (p["handle"], e(p["title"])) for p, _ in top)
    s = re.sub(r"(<!-- LATEST START -->.*?<ul>).*?(</ul></nav>)", lambda m: m.group(1) + lis + m.group(2), s, flags=re.S)
    open(path, "w", encoding="utf-8").write(s)


def main():
    reg = json.load(open(os.path.join(ROOT, "_learn", "posts.json"), encoding="utf-8"))
    reg = sorted(reg, key=lambda r: r["date"], reverse=True)
    posts = []
    for r in reg:
        p = load(r["handle"])
        if r.get("updated"):
            p["updated"] = r["updated"]
        if r.get("hub"):
            p["hub"] = r["hub"]
        make_sizes(r["handle"])
        make_pin(p)
        posts.append((p, r["date"]))
    os.makedirs(os.path.join(ROOT, "blogs", "learn"), exist_ok=True)
    for p, d in posts:
        open(os.path.join(ROOT, "blogs", "learn", p["handle"] + ".html"), "w", encoding="utf-8").write(render_post(p, d, others=[x for x in posts if x[0]["handle"] != p["handle"]]))
    open(os.path.join(ROOT, "blogs", "learn.html"), "w", encoding="utf-8").write(render_index(posts))
    update_sitemap(posts)
    update_feed(posts)
    update_pin_feed(posts)
    update_home(posts)
    update_llms(posts)
    link_report(posts)
    seo_lint(posts)
    for src, out, url_path, title, desc, h1, cls in PAGES:
        path = os.path.join(ROOT, out)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "w", encoding="utf-8").write(render_page(src, url_path, title, desc, h1, cls))
    print("built", len(posts), "posts and", len(PAGES), "pages")


if __name__ == "__main__":
    main()
