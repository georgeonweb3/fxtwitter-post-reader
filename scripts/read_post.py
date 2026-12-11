#!/usr/bin/env python3
"""Read one X/Twitter post via the fxtwitter/vxtwitter APIs. Read-only, stdlib only.

Usage:
    python3 read_post.py <post-url-or-id>
    python3 read_post.py --layer vx <post-url-or-id>
Tries FxTwitter first, then vxTwitter (unless --layer forces one).
Prints which layer was used, author, posted time, full text, engagement,
media URLs, and any quote. Exit code 0 on success, 1 on fetch/parse failure.
"""
import json
import re
import sys
import urllib.request

APIS = {
    "fx": "https://api.fxtwitter.com/status/{}",
    "vx": "https://api.vxtwitter.com/status/{}",
}


def post_id(arg):
    m = re.search(r"/status/(\d+)", arg)
    if m:
        return m.group(1)
    if re.fullmatch(r"\d+", arg.strip()):
        return arg.strip()
    return None


def fetch(layer, pid):
    req = urllib.request.Request(APIS[layer].format(pid),
                                 headers={"User-Agent": "fxtwitter_post_reader/2.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
    if len(raw) < 100:
        raise ValueError("%s returned only %d bytes" % (layer, len(raw)))
    return json.loads(raw)


def print_fx(tweet):
    author = tweet.get("author", {})
    print("author: {} (@{})".format(author.get("name"),
                                     author.get("screen_name")))
    print("posted: {}".format(tweet.get("created_at")))
    print("likes: {}  reposts: {}  replies: {}  views: {}".format(
        tweet.get("likes"), tweet.get("retweets"),
        tweet.get("replies"), tweet.get("views")))
    print("text: {}".format(tweet.get("text")))
    media = tweet.get("media") or {}
    for p in media.get("photos") or []:
        print("photo: {}".format(p.get("url")))
    for v in media.get("videos") or []:
        print("video: {}".format(v.get("url")))
    quote = tweet.get("quote")
    if quote:
        print("quote of @{}: {}".format(
            quote.get("author", {}).get("screen_name"),
            (quote.get("text") or "")[:400]))


def print_vx(data):
    # vx has no views/bookmarks, no follower counts, and quote text is
    # ID+URL only — report those as n/a / absent, never as 0.
    print("author: {} (@{})".format(data.get("user_name"),
                                     data.get("user_screen_name")))
    print("posted: {}".format(data.get("date")))
    print("likes: {}  reposts: {}  replies: {}  views: n/a".format(
        data.get("likes"), data.get("retweets"), data.get("replies")))
    print("text: {}".format(data.get("text")))
    for u in data.get("mediaURLs") or []:
        print("media: {}".format(u))
    if data.get("qrtURL"):
        print("quote: {} (text not returned by vx)".format(data.get("qrtURL")))


def main():
    args = sys.argv[1:]
    layer = None
    if len(args) == 3 and args[0] == "--layer" and args[1] in APIS:
        layer = args[1]
        args = args[2:]
    if len(args) != 1:
        print("usage: read_post.py [--layer fx|vx] <post-url-or-id>",
              file=sys.stderr)
        return 1
    pid = post_id(args[0])
    if not pid:
        print("could not extract a numeric post id from: " + args[0],
              file=sys.stderr)
        return 1
    layers = [layer] if layer else ["fx", "vx"]
    last_err = None
    for lyr in layers:
        try:
            data = fetch(lyr, pid)
        except Exception as e:
            last_err = str(e)
            print("layer %s failed: %s" % (lyr, last_err), file=sys.stderr)
            continue
        if lyr == "fx":
            tweet = data.get("tweet")
            if not tweet:
                last_err = "no tweet in response: " + \
                    str(data.get("message", data))[:200]
                print("layer fx failed: " + last_err, file=sys.stderr)
                continue
            print("layer: fx (fxtwitter)")
            print_fx(tweet)
            return 0
        if not data.get("text"):
            last_err = "no text in vx response"
            print("layer vx failed: " + last_err, file=sys.stderr)
            continue
        print("layer: vx (vxtwitter)")
        print_vx(data)
        return 0
    print("fetch failed: " + (last_err or "all layers failed"),
          file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
