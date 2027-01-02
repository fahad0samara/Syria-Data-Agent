"""حارس بوابة اللوحة: يمنع رجوع خطأين موثقين.

1. جمع فئات المطار (مرصود/مجدول/غير مؤكد/تسويقي) برقم واحد معروض —
   طبيعتهن مختلفة، فالمجموع (كان 2,756) ممنوع ثابتاً وبـJS.
2. عرض رقم إضاءة ليلية (كان 67,383.696) قبل اجتياز Gate A —
   البوابة مجمدة فاشلة مقبولة؛ لا رقم ولا اتجاه حتى بروتوكول
   مجمّد قبل رؤية نتائجه يجتازها.

تشغيل: python3 -m unittest discover -s tests -v
(مكتبة قياسية فقط، بلا تبعيات.)
"""
import ast
import base64
import html as html_lib
import re
import unicodedata
import unittest
from pathlib import Path

HTML = (Path(__file__).resolve().parent.parent / "index.html").read_text(
    encoding="utf-8"
)

# الأرقام الممنوعة بصيغتها العشرية المجرّدة: مجموع فئات المطار،
# ورقم إضاءة تشرين الثاني ومقرّبه، ورقم تشرين الأول.
BANNED = ("2756", "67383", "67384", "76726")


# فكّ طبقات الترميز تكرارياً حتى الثبات (19:27): كيانات HTML ولو
# مزدوجة (&amp;#54;)، ترميز النسبة المئوية ولو مزدوجاً،
# quoted-printable بسلاسل =XX، وهروب JS الست عشري/اليونيكود/
# الثماني (\66 تعني 6). طبقة بحث عن الممنوع فقط، لا تُعرض.
def _decode_layers(text):
    for _ in range(5):
        before = text
        text = html_lib.unescape(text)
        # %25 و=3D هما % و= مرمّزتين: فكّهما يفتح الطبقة الثانية
        # من الترميز المزدوج دون لمس فاصل % المفرد.
        text = text.replace("%25", "%").replace("=3D", "=").replace(
            "=3d", "=")
        # النسبة المئوية بسلاسل فقط: فكّ %38 المفردة في 67%383
        # يحوّل الفاصل لرقم ويخفي الممنوع؛ المفردة تبقى فاصلاً
        # يُحذف بالتطبيع فينكشف الرقم كما هو.
        text = re.sub(
            r"(?:%[0-9a-fA-F]{2}){2,}",
            lambda m: "".join(
                chr(int(h, 16)) if 9 <= int(h, 16) < 127 else "%" + h
                for h in re.findall(r"%([0-9a-fA-F]{2})", m.group(0))
            ),
            text,
        )
        text = re.sub(
            r"(?:=[0-9a-fA-F]{2}){2,}",
            lambda m: "".join(
                chr(int(h, 16))
                for h in re.findall(r"=([0-9a-fA-F]{2})", m.group(0))
            ),
            text,
        )
        text = re.sub(r"\\x([0-9a-fA-F]{2})",
                      lambda m: chr(int(m.group(1), 16)), text)
        text = re.sub(r"\\u\{([0-9a-fA-F]+)\}",
                      lambda m: chr(int(m.group(1), 16)), text)
        text = re.sub(r"\\u([0-9a-fA-F]{4})",
                      lambda m: chr(int(m.group(1), 16)), text)
        text = re.sub(
            r"\\([0-7]{2,3})",
            lambda m: chr(int(m.group(1), 8))
            if 32 <= int(m.group(1), 8) < 127 else m.group(0),
            text,
        )
        if text == before:
            break
    return text


# أي محرف له قيمة عددية صحيحة عند يونيكود يرجع لعشري غربي:
# أرقام كل الأنظمة (مشرقية/فارسية/كاملة العرض/ديفاناغارية/رياضية/
# محاطة/فوقية) عبر digit، وأرقام الكلمات المفردة (صينية 六،
# رومانية ⅵ، أقواس ⑥) عبر numeric. الكسور (½) تبقى كما هي.
def _map_digits(text):
    out = []
    for c in text:
        d = unicodedata.digit(c, None)
        if d is not None:
            out.append(str(d))
            continue
        n = unicodedata.numeric(c, None)
        if n is not None and float(n).is_integer() and 0 <= n <= 10 ** 9:
            out.append(str(int(n)))
        else:
            out.append(c)
    return "".join(out)


# تطبيع جذري (19:27، ينسخ قوائم الفواصل اليدوية قبله): بعد فك
# الترميز ونقل الأرقام وNFKC، لا يبقى إلا الحروف والأرقام الغربية؛
# كل ترقيم/رمز/فاصل/محرف تنسيق أو مدمج أو صفري العرض أو حرف
# معدِّل (Lm: فاصلة مقلوبة، تطويل) يُحذف بفئته اليونيكودية لا
# بقائمة، فأي فاصل آلاف مخترع ينكشف. الوسوم تُحذف، والتعليقات
# (HTML/CSS/JS سطرية) تُحذف بطبقة وتُبقى بأخرى (detect يفحص
# الطبقتين، فلا إخفاء خلف // ولا تقسيم بتعليق). وسلسلة حروف قصيرة
# (1-3) محصورة بين رقمين تُحذف: 67x383 و67ab383 لا تخفيان الرقم؛
# ثمنها أن لون CSS جديداً قد يطلق الحارس لمراجعة بشرية، وهو مقصود.
def normalize(text, strip_comments=True):
    text = _decode_layers(text)
    text = _map_digits(text)
    text = unicodedata.normalize("NFKC", text)
    text = _map_digits(text)
    if strip_comments:
        text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
        text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
        text = re.sub(r"//[^\n]*", "", text)
    # أسماء بناء السلاسل لا تقسّم الرقم: '67'.concat('383').
    text = re.sub(r"\.(?:concat|join)\s*\(", "", text)
    text = re.sub(r"<[^>]*>", "", text)
    text = "".join(
        c for c in text
        if c in "0123456789"
        or (unicodedata.category(c).startswith("L")
            and unicodedata.category(c) != "Lm")
    )
    while True:
        shrunk = re.sub(r"(?<=\d)[^\d]{1,3}(?=\d)", "", text)
        if shrunk == text:
            return text
        text = shrunk


# أرقام مكتوبة كلماتٍ (19:27): إنجليزية وعربية بمفرداتهما الشائعة،
# مع واو العطف الملتصقة وألف التأنيث/التنوين بعد التطبيع الحرفي
# (أ/إ/آ→ا، ة→ه، ى→ي، ئ→ي، حذف التشكيل والتطويل). التسلسل
# المتواصل من كلمات العدد يُقيَّم: آحاد/عشرات/مئات جمعاً،
# وألف/مليون مضاعِفاً لما قبله. حدود موثقة: صيغ عربية نادرة
# (اثنتا عشرة ألفاً بتركيب إضافي معقد) وأعداد صينية موضعية
# (六万…) خارج النطاق؛ الرقم الصيني رقماً-رقماً يغطيه _map_digits.
_EN_WORDS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
    "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
    "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40,
    "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}
_AR_WORDS = {
    "صفر": 0, "واحد": 1, "احد": 1, "اثنان": 2, "اثنين": 2, "اثنا": 2,
    "ثلاث": 3, "ثلاثه": 3, "اربع": 4, "اربعه": 4, "خمس": 5, "خمسه": 5,
    "ست": 6, "سته": 6, "سبع": 7, "سبعه": 7, "ثمان": 8, "ثمانيه": 8,
    "تسع": 9, "تسعه": 9, "عشر": 10, "عشره": 10, "عشرون": 20,
    "عشرين": 20, "ثلاثون": 30, "ثلاثين": 30, "اربعون": 40, "اربعين": 40,
    "خمسون": 50, "خمسين": 50, "ستون": 60, "ستين": 60, "سبعون": 70,
    "سبعين": 70, "ثمانون": 80, "ثمانين": 80, "تسعون": 90, "تسعين": 90,
    "مايه": 100, "ميه": 100, "مايتان": 200, "ميتان": 200,
    "ثلاثمايه": 300, "اربعمايه": 400, "خمسمايه": 500, "ستمايه": 600,
    "سبعمايه": 700, "ثمانمايه": 800, "تسعمايه": 900,
    "ثلاثميه": 300, "اربعميه": 400, "خمسمیه": 500,
    "ستميه": 600, "سبعميه": 700, "ثمانميه": 800, "تسعميه": 900,
}
_SCALE_WORDS = {
    "hundred": ("hundred", 100), "thousand": ("scale", 1000),
    "grand": ("scale", 1000),
    "million": ("scale", 1000000),
    "الف": ("scale", 1000), "الفا": ("scale", 1000),
    "الاف": ("scale", 1000), "الفان": ("scale", 2000),
    "الفين": ("scale", 2000), "مليون": ("scale", 1000000),
    "ملايين": ("scale", 1000000),
}


_HOMOGLYPHS = {"о": "o", "у": "y", "а": "a", "е": "e", "с": "c",
               "р": "p", "х": "x", "і": "i", "ѕ": "s", "һ": "h"}


def _word_values(text):
    text = unicodedata.normalize("NFKC", _map_digits(text))
    text = "".join(_HOMOGLYPHS.get(c, c) for c in text)
    text = "".join(c for c in text
                   if unicodedata.category(c) not in ("Mn", "Cf")
                   and c not in "\u00ad\u200b\u200c\u200d\ufeff")
    text = (text.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
            .replace("ة", "ه").replace("ى", "ي").replace("ؤ", "و")
            .replace("ئ", "ي").replace("ـ", ""))
    tokens = re.findall(r"[^\W\d_]+|\d+", text.lower(), flags=re.UNICODE)
    values, seq = [], []

    def flush():
        if not seq:
            return
        total = current = 0
        for kind, val in seq:
            if kind == "small":
                current += val
            elif kind == "hundred":
                current = (current or 1) * 100
            else:
                total += (current or 1) * val
                current = 0
        values.append(total + current)
        seq.clear()

    for tok in tokens:
        cand = tok[1:] if tok.startswith("و") and len(tok) > 1 else tok
        if tok in ("and", "و") and seq:
            continue
        if tok.isdigit():
            # رقم مخلوط بكلمات: two thousand 756 / 2 grand 756.
            if seq or int(tok) < 1000:
                seq.append(("small", int(tok)))
            else:
                flush()
        elif tok in _EN_WORDS:
            seq.append(("small", _EN_WORDS[tok]))
        elif tok in _AR_WORDS:
            v = _AR_WORDS[tok]
            seq.append(("hundred", 100) if v == 100 else ("small", v))
        elif cand in _AR_WORDS:
            v = _AR_WORDS[cand]
            seq.append(("hundred", 100) if v == 100 else ("small", v))
        elif tok in _SCALE_WORDS:
            seq.append(_SCALE_WORDS[tok])
        elif cand in _SCALE_WORDS:
            seq.append(_SCALE_WORDS[cand])
        else:
            flush()
    flush()
    return values


def _eval_arith(expr):
    try:
        tree = ast.parse(expr.replace("_", ""), mode="eval")
    except SyntaxError:
        return None

    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(
                node.value, (int, float)):
            return node.value
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -ev(node.operand)
        if isinstance(node, ast.BinOp) and isinstance(
                node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow,
                          ast.Mod, ast.LShift, ast.RShift, ast.BitOr,
                          ast.BitXor, ast.BitAnd)):
            a, b = ev(node.left), ev(node.right)
            if isinstance(node.op, ast.Add):
                return a + b
            if isinstance(node.op, ast.Sub):
                return a - b
            if isinstance(node.op, ast.Mult):
                return a * b
            if isinstance(node.op, ast.Div):
                return a / b if b else float("nan")
            if isinstance(node.op, ast.Pow):
                return a ** b if abs(b) < 64 else float("nan")
            if isinstance(node.op, ast.Mod):
                return a % b if b else float("nan")
            a, b = int(a), int(b)
            if isinstance(node.op, ast.LShift):
                return a << b if 0 <= b < 64 else float("nan")
            if isinstance(node.op, ast.RShift):
                return a >> b if 0 <= b < 64 else float("nan")
            if isinstance(node.op, ast.BitOr):
                return a | b
            if isinstance(node.op, ast.BitXor):
                return a ^ b
            return a & b
        raise ValueError("bad node")

    try:
        return ev(tree)
    except (ValueError, ZeroDivisionError):
        return None


# كشف شامل (19:27): يرجع مجموعة الأرقام الممنوعة المكتشفة بأي
# طبقة — تطبيع بتعليقات محذوفة ومبقاة (ومعكوس الرقم، لأن
# bidi-override يعرضه مقلوباً)، حرفيات قواعد أخرى (0x/0o/0b ولو
# بشرطات سفلية)، ترميز علمي (6.7383e4)، بناء حسابي بسيط
# (67000+383، 67*1000+383، 134766/2)، اختصار آلاف/ملايين عشري
# ضمن دقة عرضه (67.38 ألف، 2.756 ألف)، رموز محارف
# (fromCharCode/fromCodePoint)، base64 يفك لنص فيه الممنوع،
# أرقام سمات وسم واحد مجمّعة (data-a/data-b)، وكلمات عدد.
def detect(text):
    found = set()
    for strip in (True, False):
        norm = normalize(text, strip_comments=strip)
        for banned in BANNED:
            if banned in norm or banned[::-1] in norm:
                found.add(banned)
    decoded = _decode_layers(text)
    for m in re.finditer(
            r"\b0[xX][0-9a-fA-F_]+|\b0[oO][0-7_]+|\b0[bB][01_]+", decoded):
        val = int(m.group(0).replace("_", ""), 0)
        if str(val) in BANNED:
            found.add(str(val))
    for m in re.finditer(r"\b\d+(?:\.\d+)?[eE][+-]?\d+\b", decoded):
        val = float(m.group(0))
        if val.is_integer() and str(int(val)) in BANNED:
            found.add(str(int(val)))
    for m in re.finditer(
            r"\(?\d[\d_]*(?:\s*[+\-*/]\s*\(?\d[\d_]*\)?)+\)?", decoded):
        val = _eval_arith(m.group(0))
        if val is not None and float(val).is_integer() \
                and str(int(val)) in BANNED:
            found.add(str(int(val)))
    for m in re.finditer(
            r"(\d+(?:\.\d+)?)\s*"
            r"(ألفاً|ألفا|ألف|الف|آلاف|thousand|million|مليون|k|K|M)\b",
            decoded):
        num, unit = m.group(1), m.group(2)
        scale = 1000000 if unit in ("million", "مليون", "M") else 1000
        decimals = len(num.split(".")[1]) if "." in num else 0
        scaled = float(num) * scale
        tolerance = 0.5 * (10 ** -decimals) * scale
        for banned in BANNED:
            if abs(scaled - int(banned)) <= tolerance + 1e-9:
                found.add(banned)
    for m in re.finditer(r"from(?:CharCode|CodePoint)\s*\(([^)]*)\)",
                         decoded):
        try:
            chars = "".join(
                chr(int(part.strip(), 0))
                for part in m.group(1).split(",") if part.strip())
        except (ValueError, OverflowError):
            continue
        for banned in BANNED:
            if banned in chars:
                found.add(banned)
    for m in re.finditer(r"[A-Za-z0-9+/]{4,}={0,2}", decoded):
        tok = m.group(0)
        if len(tok) % 4:
            continue
        try:
            plain = base64.b64decode(tok, validate=True).decode("ascii")
        except Exception:
            continue
        if all(32 <= ord(c) < 127 for c in plain):
            for banned in BANNED:
                if banned in plain or banned in normalize(plain):
                    found.add(banned)
    for tag in re.finditer(r"<[^>]*>", decoded):
        values = [a or b for a, b in re.findall(
            r"""=\s*"([^"]*)"|=\s*'([^']*)'""", tag.group(0))]
        digits = re.sub(r"\D", "", _map_digits("".join(values)))
        for banned in BANNED:
            if banned in digits:
                found.add(banned)
    for val in _word_values(decoded):
        if str(val) in BANNED:
            found.add(str(val))
    # طبقات 20:27: فكّ مفرد %XX/=XX وهروب CSS الست عشري كطبقات
    # بديلة (لا تستبدل الأصلية، ففاصل 67%383 يبقى مكشوفاً بها).
    for variant in (
        re.sub(r"%([0-9a-fA-F]{2})",
               lambda m: chr(int(m.group(1), 16)), decoded),
        re.sub(r"=([0-9a-fA-F]{2})",
               lambda m: chr(int(m.group(1), 16)), decoded),
        re.sub(r"\\([0-9a-fA-F]{1,6})\s?",
               lambda m: chr(int(m.group(1), 16))
               if int(m.group(1), 16) < 0x110000 else m.group(0), decoded),
        "".join(str(ord(c) - 0xE0030) if 0xE0030 <= ord(c) <= 0xE0039
                else c for c in decoded),
    ):
        norm = normalize(variant)
        for banned in BANNED:
            if banned in norm:
                found.add(banned)
    # حساب موسّع: كسور عشرية و** و% وإزاحة وXOR (551.2*5، 26**2+2080).
    for m in re.finditer(
            r"\(?\d[\d_]*(?:\.\d+)?(?:\s*(?:\*\*|<<|>>|[+\-*/%^|&])"
            r"\s*\(?\d[\d_]*(?:\.\d+)?\)?)+\)?", decoded):
        val = _eval_arith(m.group(0))
        if val is not None and float(val).is_integer() \
                and str(int(val)) in BANNED:
            found.add(str(int(val)))
    # ×10³ و×10^3 بصيغة القوة الفوقية.
    sup = {"⁰": "0", "¹": "1", "²": "2", "³": "3", "⁴": "4",
           "⁵": "5", "⁶": "6", "⁷": "7", "⁸": "8", "⁹": "9"}
    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*[×x*]\s*10([⁰¹²³⁴⁵⁶⁷⁸⁹]+|\^\d+)"
                         r"(?:\s*\+\s*(\d+))?", decoded):
        exp = m.group(2).lstrip("^")
        exp = int("".join(sup.get(c, c) for c in exp))
        val = float(m.group(1)) * 10 ** exp + int(m.group(3) or 0)
        if float(val).is_integer() and str(int(val)) in BANNED:
            found.add(str(int(val)))
    # parseInt بقاعدة، وثماني قديم، وpadEnd/padStart.
    for m in re.finditer(r"""parseInt\(\s*["']([0-9a-zA-Z]+)["']\s*,\s*(\d+)\s*\)""",
                         decoded):
        try:
            val = int(m.group(1), int(m.group(2)))
        except ValueError:
            continue
        if str(val) in BANNED:
            found.add(str(val))
    for m in re.finditer(r"(?<![\d.])0[0-7]{3,}(?![\d.])", decoded):
        val = int(m.group(0), 8)
        if str(val) in BANNED:
            found.add(str(val))
    for m in re.finditer(r"""["']([^"']*)["']\.pad(End|Start)\(\s*(\d+)\s*,\s*["']([^"']*)["']\s*\)""",
                         decoded):
        base, kind, width, fill = (m.group(1), m.group(2),
                                   int(m.group(3)), m.group(4))
        if not fill or width > 64:
            continue
        pad = (fill * width)[:max(0, width - len(base))]
        built = base + pad if kind == "End" else pad + base
        for banned in BANNED:
            if banned in built:
                found.add(banned)
    # اختصار بفاصلة عشرية عربية/عادية: 67,38 ألف و٦٧٫٣٨ ألف.
    mapped = _map_digits(decoded)
    for m in re.finditer(
            r"(\d+[.,\u066b]\d+)\s*(ألفاً|ألفا|ألف|الف|آلاف|thousand|million|مليون)\b",
            mapped):
        num = m.group(1).replace(",", ".").replace("\u066b", ".")
        scale = 1000000 if m.group(2) in ("million", "مليون") else 1000
        decimals = len(num.split(".")[1])
        scaled = float(num) * scale
        tolerance = 0.5 * (10 ** -decimals) * scale
        for banned in BANNED:
            if abs(scaled - int(banned)) <= tolerance + 1e-9:
                found.add(banned)
    # base64 بفواصل (فاصلة/مسافة/سطر) وست عشري ASCII.
    for m in re.finditer(r"[A-Za-z0-9+/=]{4,}(?:[,\s]+[A-Za-z0-9+/=]{2,})+", decoded):
        tok = re.sub(r"[,\s]+", "", m.group(0))
        if len(tok) % 4:
            continue
        try:
            plain = base64.b64decode(tok, validate=True).decode("ascii")
        except Exception:
            continue
        if all(32 <= ord(c) < 127 for c in plain):
            for banned in BANNED:
                if banned in plain or banned in normalize(plain):
                    found.add(banned)
    for m in re.finditer(r"\b(?:3[0-9]){4,}\b", decoded):
        tok = m.group(0)
        if len(tok) % 2:
            continue
        plain = bytes.fromhex(tok).decode("ascii", "ignore")
        for banned in BANNED:
            if banned in plain:
                found.add(banned)
    # مورس وبرايل وروماني ويوناني.
    morse = {".----": "1", "..---": "2", "...--": "3", "....-": "4",
             ".....": "5", "-....": "6", "--...": "7", "---..": "8",
             "----.": "9", "-----": "0"}
    for m in re.finditer(r"(?:[.-]{5}[\s/]+){3,}[.-]{5}", decoded):
        digits = "".join(morse.get(g, "") for g in
                         re.findall(r"[.-]{5}", m.group(0)))
        for banned in BANNED:
            if banned in digits:
                found.add(banned)
    braille = {"⠁": "1", "⠃": "2", "⠉": "3", "⠙": "4", "⠑": "5",
               "⠋": "6", "⠛": "7", "⠓": "8", "⠊": "9", "⠚": "0"}
    for m in re.finditer(r"⠼[⠁-⠿]+", decoded):
        digits = "".join(braille.get(c, "") for c in m.group(0)[1:])
        for banned in BANNED:
            if banned in digits:
                found.add(banned)
    roman_vals = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100,
                  "D": 500, "M": 1000}
    for m in re.finditer(r"\b[IVXLCDM]{3,}\b", decoded):
        total = prev = 0
        for c in reversed(m.group(0)):
            v = roman_vals[c]
            total = total - v if v < prev else total + v
            prev = max(prev, v)
        if str(total) in BANNED:
            found.add(str(total))
    greek = {"α": 1, "β": 2, "γ": 3, "δ": 4, "ε": 5, "ϛ": 6, "ζ": 7,
             "η": 8, "θ": 9, "ι": 10, "κ": 20, "λ": 30, "μ": 40,
             "ν": 50, "ξ": 60, "ο": 70, "π": 80, "ϟ": 90, "ρ": 100,
             "σ": 200, "τ": 300, "υ": 400, "φ": 500, "χ": 600,
             "ψ": 700, "ω": 800, "ϡ": 900}
    for m in re.finditer(r"[͵α-ωϛϟϡ]{3,}", decoded):
        total, mult = 0, 1
        for c in m.group(0):
            if c == "͵":
                mult = 1000
            elif c in greek:
                total += greek[c] * mult
                mult = 1
        if str(total) in BANNED:
            found.add(str(total))
    # fromCharCode بتعبير حسابي داخل الوسائط.
    for m in re.finditer(r"from(?:CharCode|CodePoint)\s*\(([^)]*)\)", decoded):
        chars = []
        for part in m.group(1).split(","):
            val = _eval_arith(part.strip()) if part.strip() else None
            if val is None or not float(val).is_integer() \
                    or not 0 <= int(val) < 0x110000:
                chars = []
                break
            chars.append(chr(int(val)))
        joined = "".join(chars)
        for banned in BANNED:
            if banned in joined:
                found.add(banned)
    # تجزئة عبر متغيرات/سمات: أي زوج مرتب من شظايا رقمية نقية
    # (قيم سمات، متغيرات CSS، سلاسل مقتبسة) يجمع للممنوع.
    frags = []
    for m in re.finditer(r"""=\s*["'](\d+)["']|--[\w-]+\s*:\s*(\d+)(?:px)?\b|["'](\d+)["']""",
                         decoded):
        frags.append(next(g for g in m.groups() if g is not None))
    for i, a in enumerate(frags):
        for b in frags[i + 1:]:
            if a + b in BANNED:
                found.add(a + b)
    return found



NORMALIZED = normalize(HTML)
DETECTED = detect(HTML)


# انحدارات 19:27: هجوم 75 صيغة بديلة على الحارس السابق كشف واحدة
# ومرّت 74؛ كلها هنا عدا parenthesized-num بصيغة الهجوم
# (U+2475 U+2476 U+2472 U+2477 U+2472 = 22/23/19/24/19 لا
# 67383، فليست التفافاً؛ الصحيحة U+2465… مغطاة بانحدارات
# 17:27 أدناه) وتُفحص سلباً بآخر اختبار الإضاءة.
# وحرفيات الهجوم بقواعد أخرى قيمها خاطئة أصلاً (0x1_074f=67407،
# 0o202517=66895، الثنائية=134479) فصُححت لقيم 67383 الحقيقية
# هنا، وحارس الست عشري القديم كان يحظر 1074f/10750 خطأً فصُحح.
# زائد صيغ إضافية بنفس الروح.
_NEW_VARIANTS_2756 = (
    ("hyphen", "2-756"), ("colon", "2:756"),
    ("chinese", "二七五六"), ("arith", "2000+756"),
    ("reversed", "6572"), ("octal-esc", r"'\62\67\65\66'"),
    ("scientific", "2.756e3"), ("scaled", "2.756 ألف"),
    ("words-en", "two thousand seven hundred fifty-six"),
    ("words-ar", "ألفان وسبعمائة وستة وخمسون"),
    ("roman", "ⅱⅶⅴⅵ"), ("chinese-b", "二七五六"),
    ("decimal-mul", "551.2*5"), ("exponent-op", "26**2+2080"),
    ("modulo", "5756%3000"), ("shift", "1378<<1"), ("xor", "2000^3348"),
    ("parseInt-hex", 'parseInt("ac4",16)'),
    ("parseInt-base36", 'parseInt("24k",36)'),
    ("legacy-octal", "05304"), ("padEnd", '"27".padEnd(4,"56")'),
    ("arabic-sep-hundreds", "ألفان وسبع مئة وستة وخمسون"),
    ("arabic-mea-compound", "ألفان وسبعمئة وستة وخمسون"),
    ("mixed-word-digit", "two thousand 756"),
    ("grand-digit", "2 grand 756"),
    ("css-escape", r'content:"\32\37\35\36"'),
    ("base64-comma", "Miw3NTY="), ("single-percent", "2%3756"),
    ("single-qp", "2=3756"), ("morse", "..--- --... ..... -...."),
    ("braille", "⠼⠃⠛⠑⠋"), ("roman-ascii", "MMDCCLVI"),
    ("times-power", "2×10³+756"),
    ("tag-digits", "\U000e0032\U000e0037\U000e0035\U000e0036"),
    ("hex-ascii", "32373536"),
    ("css-var-split", ":root{--a:27;--g:12px}.x{--b:56}"),
    ("js-var-concat", "var a='27'; var f=12; var b='56';"),
    ("data-attr-split", '<span data-a="27"></span><span data-b="56"></span>'),
)
_NEW_VARIANTS_67383 = (
    ("hyphen", "67-383"), ("en-dash", "67–383"), ("em-dash", "67—383"),
    ("colon", "67:383"), ("semicolon", "67;383"), ("pipe", "67|383"),
    ("backslash", r"67\383"), ("tilde", "67~383"), ("caret", "67^383"),
    ("asterisk", "67*383"), ("hash", "67#383"), ("at", "67@383"),
    ("bang", "67!383"), ("question", "67?383"), ("percent-sep", "67%383"),
    ("equals", "67=383"), ("parens", "67(383)"), ("brackets", "67[383]"),
    ("gt", "67>383"), ("amp", "67&383"),
    ("fw-colon", "67：383"), ("fw-semicolon", "67；383"),
    ("fw-pipe", "67｜383"), ("fw-hyphen", "67－383"),
    ("fw-backslash", "67＼383"), ("fw-tilde", "67～383"),
    ("acute", "67´383"), ("macron", "67¯383"), ("cedilla", "67¸383"),
    ("diaeresis", "67¨383"), ("ring", "67˚383"), ("ogonek", "67˛383"),
    ("caron", "67ˇ383"), ("breve", "67˘383"), ("dot-above", "67˙383"),
    ("double-acute", "67˝383"), ("turned-comma", "67ʻ383"),
    ("reversed-prime", "67‵383"), ("triple-prime", "67‴383"),
    ("quad-prime", "67⁗383"), ("per-mille", "67‰383"),
    ("arabic-percent", "67٪383"),
    ("combining-macron", "6̄7̄3̄8̄3̄"),
    ("keycap", "6️⃣7️⃣3️⃣8️⃣3️⃣"),
    ("cgj", "67͏383"), ("mvs", "67᠎383"), ("vs16", "67️383"),
    ("chinese", "六七三八三"), ("roman-small", "ⅵⅶⅲⅷⅲ"),
    ("double-entity", "&amp;#54;&amp;#55;383"),
    ("double-entity-hex", "&amp;#x36;&amp;#x37;383"),
    ("js-octal", r"'\66\67\63\70\63'"),
    ("percent-enc", "%36%37%33%38%33"),
    ("quoted-printable", "=36=37=33=38=33"),
    ("arith-add", "67000+383"), ("arith-plus1", "67382+1"),
    ("arith-mul", "67*1000+383"), ("reversed", "38376"),
    ("fromCodePoint", "String.fromCodePoint(54,55,51,56,51)"),
    ("hex-underscore", "0x1_0737"), ("octal-lit", "0o203467"),
    ("binary-lit", "0b10000011100110111"),
    ("attr-split", '<span data-a="67" data-b="383"></span>'),
    ("line-comment-split", "'67'//x\n+'383'"),
    ("words-ar", "سبعة وستون ألفاً وثلاثمائة وثلاثة وثمانون"),
    ("words-en", "sixty-seven thousand three hundred eighty-three"),
    ("abbrev-ar", "67.38 ألف"), ("letter-split", "67x383"),
    ("double-percent", "%2536%2537%2533%2538%2533"),
    ("double-qp", "=3D36=3D37=3D33=3D38=3D33"),
    ("base64", "NjczODM="), ("scientific", "6.7383e4"),
    ("scaled-int", "67 ألف"), ("scaled-million", "0.067383 مليون"),
    ("division", "134766/2"), ("bidi-reversed", "‮38376‬"),
    ("long-comment-split", "'67'//comment\n+'383'"),
    ("hide-after-slashes", '"//" + "67,383"'),
    ("double-letter-split", "67ab383"),
    ("triple-letter-split", "67abc383"),
    ("hex-literal", "0x10737"), ("underscore-literal", "67_383"),
    ("entity-no-semicolon", "&#54&#55;383"),
    ("fromCharCode", "String.fromCharCode(54,55,51,56,51)"),
    ("decimal-mul", "13476.6*5"), ("decimal-add", "67382.5+0.5"),
    ("exponent-op", "259**2+302"), ("modulo", "137383%70000"),
    ("shift-or", "33691<<1|1"), ("xor", "67000^655"),
    ("parseInt-hex", 'parseInt("10737",16)'),
    ("parseInt-octal", 'parseInt("203467",8)'),
    ("legacy-octal", "0203467"), ("padEnd", '"67".padEnd(5,"383")'),
    ("padStart", '"383".padStart(5,"67")'),
    ("arabic-mea-compound", "سبعة وستون ألفاً وثلاثمئة وثلاثة وثمانون"),
    ("arabic-sep-hundreds", "سبعة وستون ألفاً وثلاث مئة وثلاثة وثمانون"),
    ("mixed-word-digit", "sixty-seven thousand 383"),
    ("grand-words", "sixty-seven grand three hundred eighty-three"),
    ("arabic-decimal-comma-scaled", "67,38 ألف"),
    ("arabic-decimal-sep-scaled", "٦٧٫٣٨ ألف"),
    ("css-escape", r'content:"\36\37\33\38\33"'),
    ("base64-comma", "NjcsMzgz"), ("base64-space", "NjcgMzgz"),
    ("base64-newline", "Njcz\nODM="),
    ("single-percent", "67%3383"), ("single-qp", "67=3383"),
    ("morse", "-.... --... ...-- ---.. ...--"),
    ("braille", "⠼⠋⠛⠉⠓⠉"),
    ("roman-ascii", "M" * 67 + "CCCLXXXIII"),
    ("greek-numerals", "͵ξ͵ζτπγ"),
    ("times-power", "67×10³+383"),
    ("tag-digits", "\U000e0036\U000e0037\U000e0033\U000e0038\U000e0033"),
    ("hex-ascii", "3637333833"),
    ("fromCharCode-expr", "String.fromCharCode(50+4,55,51,56,51)"),
    ("css-var-split", ":root{--a:67;--g:12px}.x{--b:383}"),
    ("js-var-concat", "var a='67'; var f=12; var b='383';"),
    ("data-attr-split", '<span data-a="67"></span><span data-b="383"></span>'),
)


class DashboardGateTest(unittest.TestCase):
    def test_no_airport_sum_displayed(self):
        # لا «المجموع <رقم>» ثابتاً ولا مبنياً بـJS، ولا fmt(total/accounted).
        self.assertNotIn("المجموع", HTML)
        self.assertNotIn("2,756", HTML)
        self.assertNotRegex(HTML, r"fmt\(\s*(total|accounted)\s*\)")
        # ولا التفاف بإعادة تسمية: لا عرض لطول كل السجلات ولا جمع
        # فئتين أو أكثر داخل fmt(...) مباشرة (تدقيق 2026-12-31 23:27).
        self.assertNotRegex(HTML, r"fmt\(\s*flights\.length\s*\)")
        self.assertNotRegex(
            HTML,
            r"fmt\([^)]*c\.(physical_movement|scheduled_service|"
            r"unverified_movement|marketing_codeshare)[^)]*\+",
        )
        # قائمة سماح لا قائمة حظر (تدقيق 2027-01-01 00:27 بيروت):
        # الحظر بالاسم يمرّر إعادة التسمية وreduce. كل fmt(...) لازم
        # يكون فئة مفردة أو n_filtered، لا متغيراً ولا تعبيراً.
        for arg in re.findall(r"fmt\(([^)]*)\)", HTML):
            self.assertRegex(
                arg.strip(),
                r"^(c\.(physical_movement|scheduled_service|"
                r"unverified_movement|marketing_codeshare)|"
                r"[bs]\.n_filtered)$",
                f"fmt arg not allowlisted: {arg!r}",
            )
        self.assertNotIn(".reduce(", HTML)
        self.assertNotIn("Object.values(c)", HTML)
        # ولا بمسافات حول الأقواس، ولا eval/Function لبناء الرقم خفية.
        self.assertNotRegex(HTML, r"\.reduce\s*\(")
        self.assertNotRegex(HTML, r"Object\.values\s*\(\s*c\s*\)")
        self.assertNotRegex(HTML, r"\beval\s*\(")
        self.assertNotRegex(HTML, r"\bFunction\s*\(")
        # ولا بناء الرقم من رموز/ترميز/ست عشري (17:27، وتوسعة 19:27).
        self.assertNotIn("fromCharCode", HTML)
        self.assertNotIn("fromCodePoint", HTML)
        self.assertNotRegex(HTML, r"\batob\s*\(")
        self.assertNotRegex(HTML, r"\bdecodeURIComponent\s*\(")
        self.assertNotRegex(HTML, r"\bunescape\s*\(")
        # ولا محارف تحكم اتجاهي تقلب عرض رقم معكوس (19:27).
        self.assertNotRegex(HTML, "[‪-‮⁦-⁩]")
        self.assertNotRegex(HTML, r"(?i)0x0*ac4\b")
        # الرقم الممنوع بأي ترميز/فاصل/تجزئة (13:27): 2756 بلا فاصلة
        # أو بكيان HTML أو مجزّأً — التطبيع يكشفه كله.
        self.assertNotIn("2756", NORMALIZED)
        # ولا بأي طبقة كشف شاملة على الصفحة نفسها (19:27).
        self.assertNotIn("2756", DETECTED)
        # انحدار 16:27: صيغ بديلة لمجموع 2756 يجب أن يكشفها التطبيع.
        for variant in (
            "2.756", "2_756", "2·756", "2٬756",
            "٢٧٥٦",
            "۲۷۵۶",
            "２７５６",
            '"2"+"756"', "`2`+`756`", "2<!--x-->756",
            "2<b>756</b>", "2/*x*/756", "'2'.concat('756')",
            "&#50;756",
            # انحدار 17:27: فاصلة عربية/كاملة العرض، صفرية العرض،
            # أنظمة أرقام أخرى، وسوم أيّاً كانت، هروب JS، قالب ${}.
            "2،756", "2，756", "2​756", "2‌756",
            "२७५६",
            "𝟐𝟕𝟓𝟔",
            "2<wbr>756", "2<mark>756</mark>", "2<x-y>756</x-y>",
            r"'\x32\x37\x35\x36'", "`${2}756`", "2’756",
        ):
            with self.subTest(variant=variant):
                self.assertIn("2756", normalize(variant))
        # انحدار 19:27: صيغ الهجوم والإضافات يكشفها detect كاملة.
        for name, variant in _NEW_VARIANTS_2756:
            with self.subTest(variant=name):
                self.assertIn("2756", detect(variant))
        # قائمة سماح بعدّ الظهور (13:27): كل فئة تظهر فقط بمواضعها
        # الشرعية (تهيئة + accounted + عرض fmt؛ physical مرة إضافية
        # بالعنوان). أي جمع بمتغير معاد تسميته أو قالب حرفي أو
        # toLocaleString أو وصول بقوسين يزيد العدّ فيُرفض.
        for cat, allowed in (("physical_movement", 4),
                             ("scheduled_service", 3),
                             ("unverified_movement", 3),
                             ("marketing_codeshare", 3)):
            self.assertEqual(HTML.count(cat), allowed, cat)
        self.assertEqual(HTML.count("flights.length"), 2)
        # وبعد حذف تعريف accounted الشرعي الوحيد، لا جمع عددي مباشر
        # بين فئتين بأي صيغة، ولا وصول لفئة بسلسلة داخل قوسين.
        accounted_def = (
            r"var accounted = c\.physical_movement \+ "
            r"c\.scheduled_service \+\s*c\.unverified_movement \+ "
            r"c\.marketing_codeshare;"
        )
        self.assertEqual(len(re.findall(accounted_def, HTML)), 1)
        rest = re.sub(accounted_def, "", HTML)
        cats = (r"(?:physical_movement|scheduled_service|"
                r"unverified_movement|marketing_codeshare)")
        self.assertNotRegex(rest, r"c\." + cats + r"\s*\+")
        self.assertNotRegex(rest, r"\+\s*c\." + cats)
        self.assertNotRegex(HTML, r"c\[\s*['\"]" + cats + r"['\"]\]")
        # accounted للتحقق فقط: تعريف + مقارنة !==، وأي ظهور ثالث
        # (عرض/قالب/إسناد) ممنوع. flights.length للتحقق/الفراغ فقط.
        self.assertEqual(HTML.count("accounted"), 3)  # تعليق+تعريف+مقارنة
        self.assertNotRegex(
            HTML, r"(textContent|innerHTML)\s*=.*(accounted|flights\.length)"
        )

    def test_airport_categories_stay_separate(self):
        for label in ("مرصودة تجارياً", "مجدولة", "غير مؤكدة",
                      "إدراجاً تسويقياً", "ما بتنجمع برقم واحد"):
            self.assertIn(label, HTML)

    def test_no_night_lighting_number_before_gate_a(self):
        self.assertNotIn("67,383", HTML)
        self.assertNotIn("67383", HTML)
        self.assertNotRegex(HTML, r"مجموع سطوع")
        # ولا التفاف بالتقريب أو بشهر آخر: 67,384 (تشرين الثاني مقرّباً)
        # و76,726 (تشرين الأول) ممنوعان أيضاً، وأي رقم بفواصل آلاف
        # داخل بطاقة الإضاءة نفسها ممنوع (تدقيق 2026-12-31 23:27).
        for banned in ("67,384", "67384", "76,726", "76726"):
            self.assertNotIn(banned, HTML)
        # الرقم بأي ترميز/فاصل/تجزئة (13:27): كيان HTML أو مسافة
        # ضيقة أو '67'+',383' — التطبيع يكشفه كله.
        for banned in ("67383", "67384", "76726"):
            self.assertNotIn(banned, NORMALIZED)
        # ولا بأي طبقة كشف شاملة على الصفحة نفسها (19:27).
        for banned in ("67383", "67384", "76726"):
            self.assertNotIn(banned, DETECTED)
        self.assertNotRegex(HTML, r"(?i)0x0*(10737|10738|12bb6)\b")
        # انحدار 16:27: صيغ بديلة لرقم 67383 يجب أن يكشفها التطبيع
        # ولو خارج بطاقة الإضاءة.
        for variant in (
            "67.383", "67_383", "67·383", "67'383",
            "67٬383",
            "٦٧٣٨٣",
            "٦٧٬٣٨٣",
            "۶۷۳۸۳",
            "６７３８３",
            "'67'+'383'", "`67`+`383`", "67<!--x-->383",
            "67<span>383</span>", "67/*x*/383",
            "'67'.concat('383')", "&#54;&#55;383",
            "67&#x2c;383",
            # انحدار 17:27: كما أعلاه لرقم الإضاءة.
            "67،383", "67，383", "67、383",
            "67​383", "67‌383", "67‍383",
            "67⁠383", "67﻿383", "67­383",
            "67‎383", "67&zwnj;383",
            "६७३८३",
            "৬৭৩৮৩",
            "๖๗๓๘๓",
            "𝟔𝟕𝟑𝟖𝟑",
            "⑥⑦③⑧③",
            "⑹⑺⑶⑻⑶",
            "⁶⁷³⁸³",
            "67<wbr>383", "67<a>383</a>", "67<u>383</u>",
            "67<mark>383</mark>", "67<code>383</code>",
            "67<x-y>383</x-y>",
            r"'\x36\x37\x33\x38\x33'",
            r"'\u0036\u0037\u0033\u0038\u0033'",
            "`${67}383`", "67’383", "67ʼ383",
            "67′383", "67•383", "67・383",
            "67․383", "67⁄383", "67∕383",
            "67＿383", "67٫383",
        ):
            with self.subTest(variant=variant):
                self.assertIn("67383", normalize(variant))
        # انحدار 19:27: صيغ الهجوم والإضافات يكشفها detect كاملة.
        for name, variant in _NEW_VARIANTS_67383:
            with self.subTest(variant=name):
                self.assertIn("67383", detect(variant))
        # سلباً (19:27): صيغة الهجوم الخاطئة الأقواس ليست الرقم
        # الممنوع، وأرقام/تواريخ شرعية لا تُطلق الكشف.
        self.assertNotIn("67383", detect("㉒㉓⑲㉔⑲"))
        self.assertEqual(detect("12,345"), set())
        self.assertEqual(detect("2027-01-01"), set())
        night = re.search(
            r'<article class="provisional".*?</article>', HTML, re.S
        )
        self.assertIsNotNone(night, "night-lighting article missing")
        self.assertNotRegex(night.group(0), r"\d{1,3},\d{3}")
        # ولا بفاصل غير الفاصلة العادية بعد فك الكيانات (13:27).
        self.assertNotRegex(
            html_lib.unescape(night.group(0)),
            r"\d{1,3}[,٬\s  -  ]\d{3}",
        )
        # ولا بأرقام عربية مشرقية/مغربية ولا بفاصلة آلاف عربية،
        # ولا مجزّأً بسلسلتين (تدقيق 2027-01-01 00:27 بيروت).
        self.assertNotRegex(night.group(0), r"[٠-٩۰-۹٬]")
        for banned in ("٦٧٬٣٨٣", "٦٧٬٣٨٤", "٧٦٬٧٢٦",
                       "'67,'", '"67,"', "'76,'", '"76,"'):
            self.assertNotIn(banned, HTML)
        # قسم الإضاءة يبقى موسوماً مؤقتاً/غير عنواني مع ذكر البوابة.
        self.assertIn("غير عنواني", HTML)
        self.assertIn("Gate A", HTML)

    def test_other_panels_intact(self):
        for marker in ("+22.7%", "10,854,511", "17.3 يوم عمل",
                       "افتح مؤشر المطار", "افتح مؤشر الموانئ",
                       "افتح مرصد المعابر", "افتح مؤشر علاوة USDT",
                       "افتح مؤشر سلة الغذاء"):
            self.assertIn(marker, HTML)

    def test_usdt_sample_staleness_and_source_warnings(self):
        # وسم العينة مشروط فعلياً: status/confidence بينفحصوا،
        # ودون حد النشر (10) لا علاوة عنوانية، ودون حد الثقة
        # العادية (20) الوسم «عيّنة صغيرة» فقط عندها.
        for marker in ("d.status", "b.confidence", "s.confidence",
                       "insufficient_sample", "low_confidence",
                       "لا علاوة عنوانية",
                       "عيّنة صغيرة بجهة",
                       "عدد العروض فوق حد الثقة العادية"):
            self.assertIn(marker, HTML)
        # عتبة تقادم ظاهرة للوحتين الحيتين فوق وتيرتهما المعلنة.
        self.assertIn("تنبيه تقادم", HTML)
        self.assertRegex(HTML, r'staleStatus\("usdt-status"[^;]*, 6,')
        self.assertRegex(HTML, r'staleStatus\("airport-status"[^;]*, 12,')
        # عمر نشرة الرسمي عند اللقطة وتحذير النسخة التجريبية،
        # ثابتاً وحياً (source_warning من اللقطة نفسها).
        self.assertIn("bulletinAgeDays", HTML)
        self.assertIn("source_warning", HTML)
        self.assertIn("نسخة تجريبية — ليست الموقع الحكومي الرسمي", HTML)
        self.assertIn("عمرها يومان عند اللقطة", HTML)  # فرع حسابي بـJS لا لقطة ثابتة
        # بوابة هيئة الطيران تعيد نشر Flightradar24: ثابتاً وحياً.
        self.assertGreaterEqual(
            HTML.count("بوابة هيئة الطيران المدني السورية تعيد نشر بيانات Flightradar24"), 2)


    def test_live_panels_have_no_static_numbers(self):
        # حل جذري (2027-01-02 06:27): اللوحتان الحيتان (مطار/USDT)
        # بلا أي رقم ثابت بالـHTML الثابت — لا علاوة ولا مقام ولا
        # عدد عروض ولا أعداد فئات. تحديث اللقطة الثابتة كان يعيد
        # الكسر مع كل لقطة جديدة، وتصحيح مقام معلن (134.50 أُلغي
        # لصالح 138.00 بتاريخ 2027-01-02) ترك رقماً ملغياً منشوراً
        # بلا JS. القراءة الحية بـJS وحدها تعرض الرقم بتاريخه،
        # وعند فشلها/غيابها لا رقم بديلاً.
        def static_panel(label):
            m = re.search(
                r'<article aria-labelledby="' + label + r'".*?</article>',
                HTML, re.S)
            self.assertIsNotNone(m, label)
            return m.group(0)

        def numbers_in(panel):
            # أسماء منتجات فيها أرقام ليست قياسات: P2P وFlightradar24.
            # الوسوم والروابط ليست نصاً معروضاً (h2، fahad0samara).
            cleaned = re.sub(r"<[^>]*>", "", panel)
            cleaned = cleaned.replace("Binance P2P", "").replace(
                "Flightradar24", "")
            return re.findall(r"[0-9\u0660-\u0669\u06f0-\u06f9%\u066a]",
                              cleaned)

        for label in ("t-airport", "t-usdt"):
            panel = static_panel(label)
            self.assertEqual(numbers_in(panel), [], label)
            self.assertIn("تُقرأ حياً", panel, label)
            self.assertIn("بلا رقم ثابت", panel, label)
        # ولا قيم لقطة بعينها حرفياً بأي مكان بالصفحة (JS يحسبها
        # من البيانات الحية، فلا حاجة لحرفي منها): المقام الملغي
        # وعلاوتاه، والمقام المصحح وعلاوتا لقطته.
        for literal in ("134.50", "138.00", "+9.7%", "+5.7%",
                        "+5.4%", "+4.4%", "147.50", "142.14",
                        "145.39", "144.08"):
            self.assertNotIn(literal, HTML)
        # صياغة الفشل/التذييل لا تعد برقم مؤرخ بديل بعد اليوم.
        self.assertNotIn("المعروض لقطة مؤرخة", HTML)
        self.assertNotIn("بيبقى الرقم المؤرخ", HTML)
        self.assertIn("ما في رقم ثابت بديل", HTML)
        # انحدار: الكاشف نفسه يمسك عودة أي رقم ثابت بصيغه.
        for variant in ("+5.4%", "138.00", "\u0661\u0663\u0668",
                        "604 مرصودة", "23 عرضاً"):
            self.assertTrue(numbers_in(variant), variant)


if __name__ == "__main__":
    unittest.main()
