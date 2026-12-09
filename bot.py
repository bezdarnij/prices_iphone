import os, re, io, sys, json, time, asyncio, sqlite3, threading, requests
from datetime import datetime, timezone, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from bs4 import BeautifulSoup

TOKEN = os.environ["BOT_TOKEN"]
CH = os.environ.get("CHANNEL", "new_store77").replace("@", "")
OWNERS = []
os0 = os.environ.get("OWNER_ID", "").split(",")
for i in range(len(os0)):
    if os0[i].strip().isdigit():
        OWNERS.append(int(os0[i].strip()))
DB = os.environ.get("DB_PATH", "prices.db")
KEYS = []
ks0 = os.environ.get("KEYS", "17 pro max,airpods pro 3").split(",")
for i in range(len(ks0)):
    if ks0[i].strip():
        KEYS.append(ks0[i].strip().lower())
EVERY = int(os.environ.get("EVERY", "600"))
PAGES = int(os.environ.get("PAGES", "10"))
LO = int(os.environ.get("MIN_PRICE", "1000"))
HI = int(os.environ.get("MAX_PRICE", "10000000"))
MEMS = []
ms0 = os.environ.get("MEMS", "256,512").split(",")
for i in range(len(ms0)):
    if ms0[i].strip():
        MEMS.append(ms0[i].strip().lower())
SIMS = []
ss0 = os.environ.get("SIMS", "1sim").split(",")
for i in range(len(ss0)):
    if ss0[i].strip():
        SIMS.append(ss0[i].strip().lower())
BASE = "https://t.me/s/" + CH
EMB = "https://t.me/" + CH + "/%d?embed=1&mode=tme"
API = "https://api.telegram.org/bot" + TOKEN + "/"
NUM = re.compile(r"\d[\d\s.,]{2,}\d")
SM = re.compile(r"^\s*[—–-]\s*(.+)$")
LN = re.compile(r"^\s*(\S+)\s+(.+?)\s*\(([^)]*)\)\s*[—–-]\s*(.+)$")
KB = [["/chart 256", "/chart 512"], ["/analyze 256", "/analyze 512"], ["/now 256", "/now 512"], ["/now", "/last"], ["/now airpods", "/analyze airpods"]]
MK = json.dumps({"keyboard": KB, "resize_keyboard": True})
CMDS = json.dumps([{"command": "now", "description": "Актуальный прайс"}, {"command": "last", "description": "Последние изменения"}, {"command": "stats", "description": "Сейчас/мин/макс"}, {"command": "chart", "description": "График (нужен фильтр)"}, {"command": "analyze", "description": "Аналитика цен"}, {"command": "export", "description": "Выгрузка в CSV"}])
HELP = "/now [фильтр] - актуальный прайс, от дешёвых к дорогим, с изменением\n/last [фильтр] - последние 10 изменений\n/stats [фильтр] - сейчас/мин/макс по каждому варианту\n/chart фильтр - график, по линии на вариант\n/analyze [фильтр] - мин/макс/среднее, тренд, когда меняют цену\n/export [фильтр] - выгрузка CSV\n\nФильтр - слова через пробел: 256, 512, silver, deep blue, cosmic orange.\nНапример: /chart 256 silver esim\nAirPods Pro 3: /now airpods, /chart airpods"


def db():
    c = sqlite3.connect(DB)
    c.execute("create table if not exists ph(mid integer, ts text, v text, p integer, primary key(mid, ts, v))")
    c.execute("create table if not exists meta(k text primary key, v text)")
    return c


def meta_get(k, d):
    c = db()
    r = c.execute("select v from meta where k=?", (k,)).fetchone()
    c.close()
    if r is None:
        return d
    return r[0]


def meta_set(k, v):
    c = db()
    c.execute("insert or replace into meta values(?,?)", (k, v))
    c.commit()
    c.close()


def allowed(v):
    if not v.endswith("sim"):
        return True
    w = v.split()
    return w[0] in MEMS and w[-1] in SIMS


def now_ts():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def parse(text, keys=None):
    if keys is None:
        keys = KEYS
    out = []
    ls = text.split("\n")
    for i in range(len(ls)):
        l = ls[i]
        low = l.lower()
        for q in range(len(keys)):
            key = keys[q]
            if key not in low:
                continue
            rest = l[low.index(key) + len(key):]
            m = LN.match(rest)
            if m:
                tail = m.group(4)
                mem = m.group(1).lower()
                if mem[-1] in "тt":
                    mem = mem[:-1] + "tb"
                sim = "esim" if m.group(3).strip().lower() == "esim" else "1sim"
                if mem not in MEMS or sim not in SIMS:
                    continue
                v = mem + " " + m.group(2).strip().lower() + " " + sim
            else:
                m = SM.match(rest)
                if not m:
                    continue
                tail = m.group(1)
                v = key
            ns = NUM.findall(tail)
            if not ns:
                continue
            p = int(re.sub(r"\D", "", ns[-1]))
            if p < LO or p > HI:
                continue
            out.append((v, p))
    return out


def grab(u, mid=None):
    r = requests.get(u, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
    s = BeautifulSoup(r.text, "html.parser")
    ms = s.select("div.tgme_widget_message")
    res = []
    for i in range(len(ms)):
        m = ms[i]
        t = m.select_one("div.tgme_widget_message_text")
        if not t:
            continue
        post = m.get("data-post")
        if post:
            k = int(post.split("/")[1])
        elif mid:
            k = mid
        else:
            continue
        brs = t.select("br")
        for j in range(len(brs)):
            brs[j].replace_with("\n")
        res.append((k, t.get_text()))
    return res


def save(rows):
    c = db()
    t = now_ts()
    ch = []
    for i in range(len(rows)):
        mid, txt = rows[i]
        ps = parse(txt)
        for j in range(len(ps)):
            v, p = ps[j]
            r = c.execute("select p from ph where mid=? and v=? order by ts desc limit 1", (mid, v)).fetchone()
            if r is None or r[0] != p:
                cur = c.execute("insert or ignore into ph values(?,?,?,?)", (mid, t, v, p))
                if cur.rowcount > 0:
                    old = None
                    if r is not None:
                        old = r[0]
                    ch.append((v, old, p))
    c.commit()
    c.close()
    return ch


def tracked():
    c = db()
    r = c.execute("select distinct mid from ph").fetchall()
    c.close()
    out = []
    for i in range(len(r)):
        out.append(r[i][0])
    return out


def find(key, rows):
    for k in range(PAGES):
        best = None
        for i in range(len(rows)):
            if parse(rows[i][1], [key]) and (best is None or rows[i][0] > best[0]):
                best = rows[i]
        if best:
            return best
        if not rows:
            return None
        old = rows[0][0]
        for i in range(len(rows)):
            if rows[i][0] < old:
                old = rows[i][0]
        rows = grab(BASE + "?before=" + str(old))
    return None


def check():
    tr = tracked()
    rows = grab(BASE)
    d = {}
    for i in range(len(rows)):
        d[rows[i][0]] = rows[i][1]
    out = []
    fk = []
    for q in range(len(KEYS)):
        if meta_get("found:" + KEYS[q], "") == "":
            b = find(KEYS[q], rows)
            if b:
                out.append(b)
                fk.append(KEYS[q])
    if tr:
        top = max(tr)
        for k in d:
            if k > top and parse(d[k]):
                out.append((k, d[k]))
        for i in range(len(tr)):
            m = tr[i]
            if m in d:
                out.append((m, d[m]))
            else:
                try:
                    got = grab(EMB % m, m)
                except Exception:
                    got = []
                for j in range(len(got)):
                    out.append(got[j])
    ch = save(out)
    for q in range(len(fk)):
        meta_set("found:" + fk[q], "1")
    return ch


def allp():
    c = db()
    r = c.execute("select ts, v, p from ph order by ts").fetchall()
    c.close()
    out = []
    for i in range(len(r)):
        if allowed(r[i][1]):
            out.append(r[i])
    return out


def get(args):
    r = allp()
    ks = []
    for i in range(len(args)):
        ks.append(args[i].lower())
    out = []
    for i in range(len(r)):
        good = True
        for j in range(len(ks)):
            if ks[j] not in r[i][1]:
                good = False
        if good:
            out.append(r[i])
    return out


def fmt(x):
    return "{:,}".format(x).replace(",", " ")


def dt(ts):
    return ts[:16].replace("T", " ")


def sg(d):
    if d > 0:
        return "+" + fmt(d)
    return fmt(d)


def note(ch):
    t = ""
    new = 0
    for i in range(len(ch)):
        v, o, n = ch[i]
        if o is None:
            new += 1
        else:
            t += v + ": " + fmt(o) + " → " + fmt(n) + " (" + sg(n - o) + ")\n"
    if new:
        t += "Новых позиций: " + str(new)
    return t.strip()


def c_now(args):
    r = get(args)
    if not r:
        return "Данных нет"
    cur = {}
    prev = {}
    for i in range(len(r)):
        v = r[i][1]
        if v in cur:
            prev[v] = cur[v]
        cur[v] = r[i][2]
    ks = list(cur.keys())
    ks.sort(key=lambda k: cur[k])
    t = ""
    for i in range(len(ks)):
        k = ks[i]
        t += k + ": " + fmt(cur[k])
        if k in prev:
            t += " (" + sg(cur[k] - prev[k]) + ")"
        t += "\n"
    return t


def c_last(args):
    r = get(args)[-10:]
    if not r:
        return "Данных нет"
    t = ""
    for i in range(len(r)):
        t += dt(r[i][0]) + "  " + r[i][1] + "  " + fmt(r[i][2]) + "\n"
    return t


COL = {"silver": "#9aa0a6", "deep blue": "#1a4fd6", "cosmic orange": "#f28c28"}


def groups(r):
    g = {}
    ks = []
    for i in range(len(r)):
        v = r[i][1]
        if v not in g:
            g[v] = []
            ks.append(v)
        g[v].append((r[i][0], r[i][2]))
    return ks, g


def c_stats(args):
    r = get(args)
    if not r:
        return "Данных нет"
    ks, g = groups(r)
    t = ""
    for i in range(len(ks)):
        q = g[ks[i]]
        lo = q[0][1]
        hi = q[0][1]
        for j in range(len(q)):
            if q[j][1] < lo:
                lo = q[j][1]
            if q[j][1] > hi:
                hi = q[j][1]
        t += ks[i] + ": сейчас " + fmt(q[-1][1]) + ", мин " + fmt(lo) + ", макс " + fmt(hi) + ", правок " + str(len(q)) + "\n"
    return t


def c_chart(args):
    if not args:
        return "Нужен фильтр, например: /chart 256"
    r = get(args)
    if not r:
        return "Данных нет"
    ks, g = groups(r)
    more = False
    for i in range(len(ks)):
        if len(g[ks[i]]) > 1:
            more = True
    if not more:
        return "Цены пока не менялись, график появится после первой правки.\n\n" + c_now(args)
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter
    end = datetime.now(timezone.utc)
    plt.figure(figsize=(9, 5))
    for i in range(len(ks)):
        v = ks[i]
        xs = []
        ys = []
        for j in range(len(g[v])):
            xs.append(datetime.fromisoformat(g[v][j][0]))
            ys.append(g[v][j][1])
        xs.append(end)
        ys.append(ys[-1])
        kw = {}
        for k in COL:
            if k in v:
                kw["color"] = COL[k]
        if v.endswith("esim") and not v.endswith("1sim"):
            kw["linestyle"] = "--"
        plt.step(xs, ys, where="post", label=v, marker="o", markersize=3, **kw)
    plt.grid(True, alpha=0.3)
    plt.title(" ".join(args))
    plt.legend(fontsize=8, loc="upper left", bbox_to_anchor=(1.01, 1))
    plt.gca().yaxis.set_major_formatter(FuncFormatter(lambda x, p: fmt(int(x))))
    plt.gcf().autofmt_xdate()
    b = io.BytesIO()
    plt.savefig(b, format="png", dpi=110, bbox_inches="tight")
    plt.close()
    return b.getvalue()


DAYS = ["пн", "вт", "ср", "чт", "пт", "сб", "вс"]


def pct(a, b):
    return "{:+.1f}%".format((a - b) * 100 / b)


def c_analyze(args):
    r = get(args)
    if not r:
        return "Данных нет"
    ks, g = groups(r)
    end = datetime.now(timezone.utc)
    msk = timezone(timedelta(hours=3))
    t = ""
    ev = []
    ups = 0
    downs = 0
    upsum = 0
    dnsum = 0
    first = None
    for i in range(len(ks)):
        q = g[ks[i]]
        ts = []
        ps = []
        for j in range(len(q)):
            ts.append(datetime.fromisoformat(q[j][0]))
            ps.append(q[j][1])
        if first is None or ts[0] < first:
            first = ts[0]
        lo = 0
        hi = 0
        for j in range(len(ps)):
            if ps[j] < ps[lo]:
                lo = j
            if ps[j] > ps[hi]:
                hi = j
        num = 0
        tot = 0
        for j in range(len(ps)):
            nxt = end
            if j + 1 < len(ps):
                nxt = ts[j + 1]
            sec = (nxt - ts[j]).total_seconds()
            num += ps[j] * sec
            tot += sec
        avg = ps[-1]
        if tot > 0:
            avg = int(num / tot)
        for j in range(1, len(ps)):
            d = ps[j] - ps[j - 1]
            ev.append(ts[j].astimezone(msk))
            if d > 0:
                ups += 1
                upsum += d
            if d < 0:
                downs += 1
                dnsum += d
        cur = ps[-1]
        t += ks[i] + "\n"
        t += "  сейчас " + fmt(cur) + ", ср " + fmt(avg) + " (" + pct(cur, avg) + ")\n"
        t += "  мин " + fmt(ps[lo]) + " (" + ts[lo].astimezone(msk).strftime("%d.%m") + "), макс " + fmt(ps[hi]) + " (" + ts[hi].astimezone(msk).strftime("%d.%m") + ")\n"
        wk = end - timedelta(days=7)
        if ts[0] <= wk:
            old = ps[0]
            for j in range(len(ps)):
                if ts[j] <= wk:
                    old = ps[j]
            t += "  за 7 дн: " + sg(cur - old) + " (" + pct(cur, old) + ")\n"
    n = ups + downs
    days = (end - first).days
    t += "\nНаблюдаю " + str(days) + " дн., правок цены: " + str(n)
    if n:
        t += " (вверх " + str(ups) + ", вниз " + str(downs) + ")"
    t += "\n"
    if ups:
        t += "Средний рост за правку: " + fmt(upsum // ups) + "\n"
    if downs:
        t += "Среднее снижение за правку: " + fmt(dnsum // downs) + "\n"
    if n < 8 or days < 7:
        t += "\nДанных пока мало, закономерности ненадёжны. Нужно хотя бы пара недель."
    else:
        wd = [0, 0, 0, 0, 0, 0, 0]
        hr = {}
        for i in range(len(ev)):
            wd[ev[i].weekday()] += 1
            h = ev[i].hour
            hr[h] = hr.get(h, 0) + 1
        idx = [0, 1, 2, 3, 4, 5, 6]
        idx.sort(key=lambda k: -wd[k])
        t += "\nЧаще всего цены меняют: " + DAYS[idx[0]] + " (" + str(wd[idx[0]]) + "), " + DAYS[idx[1]] + " (" + str(wd[idx[1]]) + ")"
        hs = list(hr.keys())
        hs.sort(key=lambda k: -hr[k])
        t += "\nЧаще всего около " + str(hs[0]) + ":00 МСК"
        t += "\nВремя по моменту обнаружения, возможна погрешность в 10-20 минут."
    t += "\nЭто статистика собранных данных, а не прогноз."
    return t[:4000]


def c_export(args):
    r = get(args)
    if not r:
        return "Данных нет"
    t = "time_utc,variant,price\n"
    for i in range(len(r)):
        t += r[i][0] + "," + r[i][1] + "," + str(r[i][2]) + "\n"
    return ("prices.csv", t.encode("utf-8"))


def run_cmd(cmd, args):
    if cmd == "/now":
        return c_now(args)
    if cmd == "/last":
        return c_last(args)
    if cmd == "/stats":
        return c_stats(args)
    if cmd == "/analyze":
        return c_analyze(args)
    if cmd == "/export":
        return c_export(args)
    if cmd == "/chart":
        return c_chart(args)
    return HELP


def api(m, **kw):
    for i in range(3):
        try:
            r = requests.post(API + m, data=kw, timeout=20).json()
            if isinstance(r, dict) and not r.get("ok"):
                print("api error:", m, r.get("description"))
            return r
        except Exception as e:
            print("api fail:", m, type(e).__name__)
            time.sleep(5 * (i + 1))
    return {}


def send(chat, out):
    if isinstance(out, tuple):
        for i in range(3):
            try:
                r = requests.post(API + "sendDocument", data={"chat_id": chat}, files={"document": out}, timeout=60).json()
                if not r.get("ok"):
                    print("doc error:", r.get("description"))
                return
            except Exception as e:
                print("doc fail:", type(e).__name__)
                time.sleep(5 * (i + 1))
    elif isinstance(out, bytes):
        for i in range(3):
            try:
                r = requests.post(API + "sendPhoto", data={"chat_id": chat, "reply_markup": MK}, files={"photo": ("c.png", out)}, timeout=60).json()
                if not r.get("ok"):
                    print("photo error:", r.get("description"))
                return
            except Exception as e:
                print("photo fail:", type(e).__name__)
                time.sleep(5 * (i + 1))
    else:
        api("sendMessage", chat_id=chat, text=out, reply_markup=MK)


def once():
    if meta_get("cmds", "") != "1":
        if api("setMyCommands", commands=CMDS).get("ok"):
            meta_set("cmds", "1")
    try:
        ch = check()
    except Exception as e:
        print("check failed:", type(e).__name__)
        ch = []
    t = note(ch)
    if t:
        for i in range(len(OWNERS)):
            send(OWNERS[i], t)
    off = int(meta_get("off", "0"))
    ups = api("getUpdates", offset=off, timeout=0).get("result", [])
    ign = 0
    ans = 0
    for i in range(len(ups)):
        up = ups[i]
        off = up["update_id"] + 1
        m = up.get("message")
        if not m or "text" not in m:
            continue
        if OWNERS and m["from"]["id"] not in OWNERS:
            ign += 1
            continue
        parts = m["text"].split()
        if not parts:
            continue
        try:
            out = run_cmd(parts[0].split("@")[0].lower(), parts[1:])
        except Exception as e:
            print("command failed:", parts[0], type(e).__name__, str(e)[:120])
            out = "Ошибка при выполнении команды"
        print("command:", parts[0], "->", "file" if isinstance(out, (bytes, tuple)) else "text")
        send(m["chat"]["id"], out)
        ans += 1
    meta_set("off", str(off))
    print("changes:", len(ch), "updates:", len(ups), "answered:", ans, "ignored:", ign)


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, *a):
        pass


def srv():
    HTTPServer(("0.0.0.0", int(os.environ["PORT"])), H).serve_forever()


def run_bot():
    from telegram import ReplyKeyboardMarkup
    from telegram.ext import Application, MessageHandler, filters
    rk = ReplyKeyboardMarkup(KB, resize_keyboard=True)

    async def hnd(u, ctx):
        if OWNERS and u.effective_user.id not in OWNERS:
            return
        parts = u.message.text.split()
        out = await asyncio.to_thread(run_cmd, parts[0].split("@")[0].lower(), parts[1:])
        if isinstance(out, tuple):
            await u.message.reply_document(io.BytesIO(out[1]), filename=out[0], reply_markup=rk)
        elif isinstance(out, bytes):
            await u.message.reply_photo(io.BytesIO(out), reply_markup=rk)
        else:
            await u.message.reply_text(out, reply_markup=rk)

    async def imp(u, ctx):
        if not OWNERS or u.effective_user.id != OWNERS[0]:
            return
        d = u.message.document
        if not d.file_name.endswith(".db"):
            return
        f = await d.get_file()
        await f.download_to_drive(DB)
        await u.message.reply_text("База загружена")

    async def poll(ctx):
        try:
            ch = await asyncio.to_thread(check)
        except Exception:
            return
        if ch and OWNERS:
            for i in range(len(OWNERS)):
                await ctx.bot.send_message(OWNERS[i], note(ch))
            with open(DB, "rb") as f:
                await ctx.bot.send_document(OWNERS[0], f, filename="prices.db", disable_notification=True)

    db().close()
    if os.environ.get("PORT"):
        threading.Thread(target=srv, daemon=True).start()
    app = Application.builder().token(TOKEN).build()
    app.add_handler(MessageHandler(filters.COMMAND, hnd))
    app.add_handler(MessageHandler(filters.Document.ALL, imp))
    app.job_queue.run_repeating(poll, interval=EVERY, first=5)
    app.run_polling()


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "once":
        once()
    else:
        run_bot()
