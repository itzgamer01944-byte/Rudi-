# RUDI - LOCAL HYBRID AI ASSISTANT V11 FINAL
# Pydroid 3 | Offline-first | Voice + Text | Banglish/Messenger | Calculator | Time/Date
# Memory/Learning | Optional online fallback | Permission-based phone actions

import ast, json, math, operator, os, re, urllib.parse, urllib.request, webbrowser, time
from datetime import datetime

MEMORY_FILE = "rudi_memory.json"
DEFAULT = {
    "user_name": "",
    "ai_name": "Rudi",
    "facts": {},
    "learned": {},
    "settings": {"online_fallback": True, "confirm_phone_actions": True, "voice_mode": False, "speak_answers": True}
}

def load_memory():
    try:
        with open(MEMORY_FILE, "r", encoding="utf-8") as f:
            d = json.load(f)
        x = json.loads(json.dumps(DEFAULT))
        for k, v in d.items():
            if isinstance(v, dict) and isinstance(x.get(k), dict):
                x[k].update(v)
            else:
                x[k] = v
        return x
    except Exception:
        return json.loads(json.dumps(DEFAULT))

memory = load_memory()

def save_memory():
    try:
        with open(MEMORY_FILE, "w", encoding="utf-8") as f:
            json.dump(memory, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

# ---------------- Messenger/Banglish normalization ----------------

ALIASES = {
    # Common Messenger/Banglish shortcuts
    "hl":"hello","hlo":"hello","helo":"hello","hy":"hi","hii":"hi","he":"hello",
    "tmi":"tumi","tm":"tumi","tmr":"tomar","tmra":"tomra","amr":"amar","amra":"amra",
    "kmn":"kemon","kmon":"kemon","kmne":"kivabe","kivbe":"kivabe",
    "aso":"acho","a6o":"acho","accho":"acho","asi":"achi","achi":"achi",
    "valo":"bhalo","vallo":"bhalo","bhl":"bhalo","bl":"bhalo",
    "ekhn":"ekhon","ekh":"ekhon","akhon":"ekhon","akh":"ekhon","ekhon":"ekhon",
    "nam":"naam","namm":"naam","nme":"naam",
    "koi":"kothay","kothai":"kothay","ko":"koro","kr":"koro","kor":"koro",
    "krteso":"korcho","korteso":"korcho","krtes":"korcho","krcho":"korcho",
    "korso":"korcho","kors":"korcho","kortese":"korcho","korcho":"korcho",
    "krte":"korte","krbo":"korbo","krba":"korbe","korte":"korte",
    "par":"paro","pr":"paro","parba":"parbe","bol":"bolo","bll":"bolo",
    "buzso":"bujho","bujso":"bujho","bujhso":"bujho","bujlam":"bujhlam",
    "jan":"jano","jano":"jano","khbr":"khobor","kbr":"khobor",
    "obstha":"obostha","obosta":"obostha","assa":"acha","accha":"acha",
    "tnx":"dhonnobad","thnx":"dhonnobad","thanks":"dhonnobad","pls":"please",
    "calc":"calculator","cal":"calculator","hisab":"hisab","hishab":"hisab",
    "somoy":"shomoy","time":"time","tarikh":"date","aj":"aj","aaj":"aj",
    "kalk":"kal","kalke":"kal","quit":"exit","close":"exit","bondho":"bondho",
    # Calculator speech variants
    "gun":"gun","gune":"gun","gunn":"gun","multiply":"gun",
    "jog":"jog","joga":"jog","plus":"plus","biyog":"biyog","minus":"minus",
    "vag":"vag","vagfol":"vagfol","divide":"divide","theke":"theke",
    "soto":"choto","boro":"boro","percent":"percent","shotangsho":"percent",
    # Voice controls
    "voice":"voice","mike":"voice","mic":"voice","speak":"speak",
    "shuno":"voice","shun":"voice","kotha":"kotha",
    "u":"you","ur":"your","r":"are","thx":"thanks","ty":"thanks",
    "wat":"what","wht":"what","hw":"how","pls":"please","plz":"please"
}

def normalize(s):
    # Keep Bengali characters so Android speech recognition can return
    # Bengali text without losing the command completely.
    s = str(s).lower().strip()
    s = s.replace("’", "'").replace("×", "*").replace("÷", "/")
    s = s.replace("—", "-").replace("–", "-")
    # Remove symbols, but preserve Latin, Bengali, digits and calculator chars.
    s = re.sub(r"[^a-z0-9\u0980-\u09ff+\-*/%^().=!?':,\s]", " ", s)
    s = re.sub(r"\s+", " ", s)
    out = []
    for w in s.split():
        # Compress exaggerated repeated letters (e.g. heyyy -> heyy),
        # but NEVER modify numeric tokens: 2000 must stay 2000.
        if re.search(r"[0-9+\-*/%^().]", w):
            # Calculator tokens such as 2000+20/45 are sacred: never
            # collapse repeated digits inside them.
            r = w
        else:
            r = re.sub(r"(.)\1{2,}", r"\1\1", w)
        out.append(ALIASES.get(r, ALIASES.get(w, r)))
    return " ".join(out)

def compact(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())

# ----------------------------- Calculator --------------------------

BIN = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod, ast.Pow: operator.pow
}
UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg}
FUNCS = {
    "sqrt": math.sqrt, "abs": abs, "round": round, "floor": math.floor,
    "ceil": math.ceil, "sin": math.sin, "cos": math.cos, "tan": math.tan,
    "asin": math.asin, "acos": math.acos, "atan": math.atan,
    "log": math.log10, "ln": math.log, "exp": math.exp,
    "factorial": math.factorial, "pow": pow,
    "pi": math.pi, "e": math.e
}

def safe_eval(expr):
    expr = expr.strip().replace("^", "**").replace(",", "")
    expr = re.sub(r"(\d+(?:\.\d+)?)%", r"(\1/100)", expr)
    if len(expr) > 2000:
        raise ValueError("Expression too long")
    tree = ast.parse(expr, mode="eval")

    def ev(n, depth=0):
        if depth > 100: raise ValueError("Too deeply nested")
        if isinstance(n, ast.Expression): return ev(n.body, depth+1)
        if isinstance(n, ast.Constant):
            if isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
                if abs(n.value) > 10**100: raise ValueError("Number too large")
                return n.value
            raise ValueError("Invalid constant")
        if isinstance(n, ast.BinOp):
            if type(n.op) not in BIN: raise ValueError("Operator not allowed")
            a, b = ev(n.left, depth+1), ev(n.right, depth+1)
            if isinstance(n.op, ast.Pow) and abs(b) > 10000:
                raise ValueError("Power too large")
            r = BIN[type(n.op)](a, b)
            if isinstance(r, float) and not math.isfinite(r): raise ValueError("Non-finite")
            return r
        if isinstance(n, ast.UnaryOp):
            if type(n.op) not in UNARY: raise ValueError("Unary not allowed")
            return UNARY[type(n.op)](ev(n.operand, depth+1))
        if isinstance(n, ast.Name):
            if n.id in FUNCS and not callable(FUNCS[n.id]): return FUNCS[n.id]
            raise ValueError("Unknown name")
        if isinstance(n, ast.Call):
            if not isinstance(n.func, ast.Name) or n.func.id not in FUNCS:
                raise ValueError("Function not allowed")
            f = FUNCS[n.func.id]
            if not callable(f): raise ValueError("Not a function")
            if n.keywords: raise ValueError("Keywords not allowed")
            return f(*[ev(a, depth+1) for a in n.args])
        raise ValueError("Unsupported expression")
    return ev(tree)

def fmt(x):
    if isinstance(x, int): return str(x)
    if isinstance(x, float):
        if x == 0: return "0"
        if abs(x-round(x)) < 1e-12 and abs(x) < 10**15: return str(int(round(x)))
        return f"{x:.12g}"
    return str(x)

def math_expr(text):
    s = normalize(text)
    if re.fullmatch(r"[0-9eEpiPIxX+\-*/%^().\s]+", s):
        return s.replace("x", "*").replace("X", "*")
    m = re.search(r"(?:koto|hisab|solve|calculate|math)\s+(.+)", s)
    if m:
        e = m.group(1)
        for word, op in [
            ("gun","*"),("jog","+"),("plus","+"),("biyog","-"),("minus","-"),
            ("vag","/"),("divide","/"),("theke","-"),("power","**")
        ]:
            e = re.sub(r"\b"+word+r"\b", op, e)
        if re.fullmatch(r"[0-9eEpiPIxX+\-*/%^().\s]+", e):
            return e.replace("x","*").replace("X","*")
    return None

def calc(text):
    # First use the strict expression parser, then natural-language math.
    e = math_expr(text) or english_spoken_math_expression(text) or bangla_script_math_expression(text)
    if not e:
        return spoken_math_answer(text)
    try:
        return f"🧮 Math Solution: {e} = {fmt(safe_eval(e))}"
    except ZeroDivisionError:
        return "🧮 0 diye vag kora jay na."
    except Exception:
        return spoken_math_answer(text)


# ---------------- Natural-language math extensions -----------------

NUMBER_WORDS = {
    "zero":0,"one":1,"two":2,"three":3,"four":4,"five":5,"six":6,
    "seven":7,"eight":8,"nine":9,"ten":10,"eleven":11,"twelve":12,
    "thirteen":13,"fourteen":14,"fifteen":15,"sixteen":16,"seventeen":17,
    "eighteen":18,"nineteen":19,"twenty":20,
    "zero":0
}

BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")

def replace_bengali_digits(s):
    return str(s).translate(BN_DIGITS)

def normalize_math_words(s):
    s = replace_bengali_digits(s.lower())
    replacements = [
        (r"\bmultiplied by\b", "*"), (r"\btimes\b", "*"),
        (r"\binto\b", "*"), (r"\bx\b", "*"),
        (r"\bgun koro\b", "*"), (r"\bgun\b", "*"),
        (r"\bplus\b", "+"), (r"\bjog koro\b", "+"), (r"\bjog\b", "+"),
        (r"\bminus\b", "-"), (r"\bbiyog koro\b", "-"), (r"\bbiyog\b", "-"),
        (r"\bdivided by\b", "/"), (r"\bdivide by\b", "/"),
        (r"\bvag koro\b", "/"), (r"\bvag\b", "/"),
        (r"\bpower of\b", "**"), (r"\bpower\b", "**"),
    ]
    for pat, op in replacements:
        s = re.sub(pat, op, s)
    # Bengali operator words
    for pat, op in [
        ("গুণ", "*"), ("গুন", "*"), ("গুন করে", "*"),
        ("যোগ", "+"), ("বিয়োগ", "-"), ("বিয়োগ", "-"),
        ("ভাগ", "/"), ("দিয়ে", " "),
    ]:
        s = s.replace(pat, op)
    return s

def bangla_script_math_expression(text):
    """Handle simple Bengali-script spoken math phrases."""
    raw = replace_bengali_digits(str(text).lower().strip())
    raw = re.sub(r"\s+", " ", raw)
    num = r"(\d+(?:\.\d+)?)"
    patterns = [
        (rf"^{num}\s*(?:গুণ|গুন)\s*{num}$", "*"),
        (rf"^{num}\s*(?:যোগ)\s*{num}$", "+"),
        (rf"^{num}\s*(?:বিয়োগ|বিয়োগ)\s*{num}$", "-"),
        (rf"^{num}\s*(?:ভাগ)\s*{num}$", "/"),
    ]
    for pat, op in patterns:
        m=re.fullmatch(pat,raw)
        if m: return f"{m.group(1)}{op}{m.group(2)}"
    m=re.fullmatch(rf"{num}\s*দিয়ে\s*{num}\s*(?:গুণ|গুন)\s*কর(?:ো)?",raw)
    if m: return f"{m.group(1)}*{m.group(2)}"
    return None

def english_spoken_math_expression(text):
    """Handle common English speech/calculator phrases."""
    raw = replace_bengali_digits(str(text).lower().strip())
    raw = re.sub(r"\s+", " ", raw)
    raw = re.sub(r"^(?:what is|what's|calculate|solve|compute|please calculate|please solve)\s+", "", raw)
    num = r"(\d+(?:\.\d+)?)"
    patterns = [
        (rf"^{num}\s+(?:times|multiplied by|multiply)\s+{num}$", "*"),
        (rf"^{num}\s+(?:plus|add)\s+{num}$", "+"),
        (rf"^{num}\s+(?:minus|subtract)\s+{num}$", "-"),
        (rf"^{num}\s+(?:divided by|divide by|over)\s+{num}$", "/"),
    ]
    for pat, op in patterns:
        m = re.fullmatch(pat, raw)
        if m:
            return f"{m.group(1)}{op}{m.group(2)}"
    m = re.fullmatch(rf"subtract\s+{num}\s+from\s+{num}", raw)
    if m: return f"{m.group(2)}-{m.group(1)}"
    m = re.fullmatch(rf"divide\s+{num}\s+by\s+{num}", raw)
    if m: return f"{m.group(1)}/{m.group(2)}"
    m = re.fullmatch(rf"add\s+{num}\s+and\s+{num}", raw)
    if m: return f"{m.group(1)}+{m.group(2)}"
    m = re.fullmatch(rf"{num}\s*(?:percent|%)\s+of\s+{num}", raw)
    if m: return f"({m.group(1)}/100)*{m.group(2)}"
    return None

def natural_math_expression(text):
    """
    Convert common spoken/Messenger-style math into a real expression.
    Important: do this BEFORE the generic word normalizer so phrases such as
    '5725 diye 30 gun koro' and '1000 theke 250 biyog koro' keep their meaning.
    """
    raw = replace_bengali_digits(str(text).lower().strip())
    raw = re.sub(r"\s+", " ", raw)

    num = r"(\d+(?:\.\d+)?)"

    # Natural Banglish multiplication:
    # 5725 diye 30 gun koro
    # 520 ke 700 diye gun koro
    # A ke B diye gun koro
    m = re.search(
        rf"^{num}\s+ke\s+{num}\s+diye\s+(?:gun|gune|multiply)(?:\s+koro|\s+kor)?\s*$",
        raw,
    )
    if m:
        return f"{m.group(1)}*{m.group(2)}"

    # A diye B gun koro / A B gun koro
    m = re.search(
        rf"^{num}\s*(?:diye\s+)?{num}\s*(?:gun|gune|multiply)(?:\s+koro|\s+kor)?\s*$",
        raw,
    )
    if m:
        return f"{m.group(1)}*{m.group(2)}"

    # Natural Banglish subtraction:
    # 1000 theke 250 biyog koro
    m = re.search(
        rf"^{num}\s+theke\s+{num}\s*(?:biyog|minus)(?:\s+koro|\s+kor)?\s*$",
        raw,
    )
    if m:
        return f"{m.group(1)}-{m.group(2)}"

    # Simple spoken operator forms.
    patterns = [
        (r"gun|gune|multiply|times|into", "*"),
        (r"jog|plus", "+"),
        (r"biyog|minus", "-"),
        (r"vag|divide", "/"),
    ]
    for words, op in patterns:
        m = re.search(
            rf"^{num}\s+(?:{words})\s+{num}(?:\s+koro|\s+kor)?\s*$",
            raw,
        )
        if m:
            return f"{m.group(1)}{op}{m.group(2)}"

    # Percentage: 50 percent of 200
    m = re.search(
        rf"^{num}\s*(?:percent|%)\s*(?:of|er)?\s*{num}\s*$",
        raw,
    )
    if m:
        return f"({m.group(1)}/100)*{m.group(2)}"

    # Finally handle ordinary mathematical expressions and the older
    # word-normalization path.
    s = normalize_math_words(normalize(text))

    m = re.search(rf"^{num}\s+theke\s+{num}", s)
    if m and ("biyog" in s or "-" in s):
        return f"{m.group(1)}-{m.group(2)}"

    # Keep only the calculator function names that safe_eval explicitly allows.
    function_expr = re.sub(
        r"\b(sqrt|abs|round|floor|ceil|sin|cos|tan|asin|acos|atan|log|ln|exp|factorial|pow|pi|e)\b",
        lambda m: m.group(1),
        s,
    )
    if re.fullmatch(r"[0-9A-Za-z_+\-*/%^().,\s]+", function_expr):
        if re.search(r"\b(?:sqrt|abs|round|floor|ceil|sin|cos|tan|asin|acos|atan|log|ln|exp|factorial|pow)\s*\(", function_expr):
            return function_expr.replace("x", "*").replace("X", "*")

    cleaned = re.sub(r"[^0-9eEpiPI+\-*/%^().\s]", " ", s)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if re.search(r"[+\-*/%^]", cleaned) and re.fullmatch(
        r"[0-9eEpiPI+\-*/%^().\s]+", cleaned
    ):
        return cleaned.replace("x", "*").replace("X", "*")
    return None

def spoken_math_answer(text):
    e = natural_math_expression(text)
    if not e:
        return None
    try:
        return f"🧮 Math Solution: {e} = {fmt(safe_eval(e))}"
    except ZeroDivisionError:
        return "🧮 0 diye vag kora jay na."
    except Exception:
        return None

# ----------------------------- Time/Date ---------------------------

DAYS = ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"]
MONTHS = ["January","February","March","April","May","June","July","August",
          "September","October","November","December"]

def time_answer():
    return "🕐 Ekhon shomoy: " + datetime.now().strftime("%I:%M:%S %p")

def date_answer():
    n = datetime.now()
    return f"📅 Aj {DAYS[n.weekday()]}, {n.day} {MONTHS[n.month-1]} {n.year}."

def wants_time(s):
    c = compact(s)
    phrases = (
        "what time is it", "what is the time", "what's the time",
        "current time", "tell me the time", "time now", "time please",
        "time koto", "ekhon koto baje", "ekhon somoy koto", "ekhon time koto",
        "koyta baje", "ekhon koyta baje", "somoy koto"
    )
    return any(p in s for p in phrases) or any(x in c for x in (
        "timekoto","ekhnkoto","ekhonkoto","kotobaje","ekhonsomoy",
        "ekhonshomoy","somoykoto","ekhonsomoykoto","ekhonkoyta",
        "koytabaje","koytabajeekhon","whattimeisit","whatisthetime",
        "whatsthetime","currenttime","tellmethetime","timenow"
    ))

def wants_date(s):
    c = compact(s)
    phrases = (
        "what is the date", "what's the date", "what date is it",
        "today's date", "todays date", "current date", "tell me the date",
        "what day is it", "date koto", "ajker date", "ajker tarikh", "aj ki bar"
    )
    return any(p in s for p in phrases) or any(x in c for x in (
        "date","tarikh","ajkerdate","ajkekoto","ajkertarikh","ajkotarikh",
        "ajkerdin","kalkedate","whatisthedate","whatsthedate","whatdateisit",
        "currentdate","tellmethedate","whatdayisit","todaysdate"
    ))

# ----------------------------- Units -------------------------------

UNITS = {
 "mm":("length",.001),"cm":("length",.01),"m":("length",1),"meter":("length",1),
 "km":("length",1000),"inch":("length",.0254),"ft":("length",.3048),
 "mile":("length",1609.344),
 "mg":("mass",.001),"g":("mass",1),"gram":("mass",1),
 "kg":("mass",1000),"kilogram":("mass",1000),"lb":("mass",453.59237),
 "sec":("time",1),"second":("time",1),"min":("time",60),
 "minute":("time",60),"hour":("time",3600),"day":("time",86400)
}

def units(text):
    s = normalize(text)
    m = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)\s*([a-z]+)\s+(?:to|in|e|theke)\s+([a-z]+)", s)
    if not m: return None
    v, a, b = float(m.group(1)), m.group(2), m.group(3)
    if a not in UNITS or b not in UNITS or UNITS[a][0] != UNITS[b][0]: return None
    r = v * UNITS[a][1] / UNITS[b][1]
    return f"🔄 {fmt(v)} {a} = {fmt(r)} {b}"

# ----------------------------- Memory ------------------------------

def name_memory(text):
    s = normalize(text)
    m = re.fullmatch(r"(?:amar naam|amar nam|my name)\s*(?:is|=)?\s*(.+)", s)
    if m:
        n = m.group(1).strip(" .!?")
        if n:
            memory["user_name"] = n.title(); save_memory()
            return f"😊 Thik ache, tomake ami {memory['user_name']} bole dakbo."
    return None

def ai_name_change(text):
    s = normalize(text)
    m = re.fullmatch(r"(?:set ai name|change ai name|change my ai name|ai name)\s*(?:to|=)?\s*(.+)", s)
    if m:
        n = m.group(1).strip(" .!?")
        if n:
            memory["ai_name"] = n.title(); save_memory()
            return f"🤖 Thik ache! Ekhon amar naam {memory['ai_name']}."
    return None

def learning(text):
    raw = text.strip()
    m = re.match(r"(?i)^teach\s*:\s*(.+?)\s*=\s*(.+)$", raw)
    if not m:
        m = re.match(r"(?i)^teach\s+(.+?)\s*=>\s*(.+)$", raw)
    if m:
        q, a = normalize(m.group(1)), m.group(2).strip()
        memory["learned"][q] = a; save_memory()
        return f"🧠 Shikhlam: '{q}' → '{a}'"
    m = re.match(r"(?i)^forget\s*:\s*(.+)$", raw)
    if m:
        q = normalize(m.group(1))
        if q in memory["learned"]:
            del memory["learned"][q]; save_memory()
            return "🧠 Learned answer remove kore dilam."
        return "🧠 Oi item-ta learned memory-te nei."
    if compact(normalize(raw)) == "kimoneache":
        return (f"🧠 User: {memory['user_name'] or 'unknown'} | "
                f"AI: {memory['ai_name']} | "
                f"Facts: {len(memory['facts'])} | Learned: {len(memory['learned'])}")
    return None

def fact_memory(text):
    s = normalize(text)
    m = re.fullmatch(r"amar\s+(.+?)\s+(?:holo|is|=)\s+(.+)", s)
    if m and m.group(1) not in ("naam","nam"):
        k, v = m.group(1).strip(), m.group(2).strip()
        memory["facts"][k] = v; save_memory()
        return f"🧠 Mone rakhলাম: {k} = {v}"
    return None

def learned_answer(text):
    q = normalize(text)
    for k, v in memory["learned"].items():
        if q == k or compact(q) == compact(k):
            return "🧠 " + v
    return None


# ----------------------- Android Voice I/O --------------------------
# Voice input/output is optional. The assistant always keeps text input
# available, so users who cannot speak can still operate Rudi.
VOICE_AVAILABLE = False
VOICE_METHOD = "none"
ANDROID_HELPER = None

try:
    import androidhelper
    ANDROID_HELPER = androidhelper.Android()
    VOICE_AVAILABLE = True
    VOICE_METHOD = "androidhelper"
except Exception:
    ANDROID_HELPER = None

def speak(text):
    """Speak Rudi's answer through Android TTS when available."""
    if not VOICE_AVAILABLE or ANDROID_HELPER is None:
        return False
    try:
        # Keep TTS readable: remove a few UI-only emoji/symbols.
        clean = re.sub(r"[🤖🧮🕐📅🔄🧠📱🌐📴🧪💡🚪👋❤️😊🙂😄😡🔵]", "", str(text))
        clean = re.sub(r"\s+", " ", clean).strip()
        if clean:
            ANDROID_HELPER.ttsSpeak(clean)
        return True
    except Exception:
        return False

def listen_voice():
    """Open Android speech recognition and return recognized text."""
    if not VOICE_AVAILABLE or ANDROID_HELPER is None:
        return None, "Voice engine unavailable"
    try:
        result = ANDROID_HELPER.recognizeSpeech(
            "Bolo, Rudi shunche...",
            None,
            None
        )
        # SL4A/androidhelper normally returns {'result': ['text', ...]}
        if isinstance(result, dict):
            vals = result.get("result")
            if isinstance(vals, (list, tuple)) and vals:
                return str(vals[0]).strip(), None
            if isinstance(vals, str):
                return vals.strip(), None
        # Some bridges expose a direct string.
        if isinstance(result, str):
            return result.strip(), None
        return None, "Speech result paoa jayni"
    except Exception as e:
        return None, str(e)

def voice_status():
    if VOICE_AVAILABLE:
        return f"🎙️ Voice input/TTS: AVAILABLE ({VOICE_METHOD})"
    return ("🎙️ Voice input/TTS: NOT AVAILABLE.\n"
            "Pydroid-e Android voice bridge (androidhelper/SL4A) "
            "available nei. Text mode still works.")

def voice_help():
    return """🎙️ VOICE MODE
  voice            = ekbar voice command shono
  voice on         = prottek loop-e voice input
  voice off        = abar text input
  speak on         = Rudi-r answer voice-e bolbe
  speak off        = sudhu text output
  voice status     = voice system check

Voice input, text input—duita-i same AI router-e jay.
Tai voice-e bolo:
  "520 gun 700"
  "ekhon time koto"
  "tumi ki ki korte paro"
  "amar naam Sujoy"

⚠️ Android speech-recognition engine/device language support-er upor
voice recognition depend kore. Voice bridge na thakle text mode thakbei."""

# ------------------------- Android actions -------------------------

ANDROID = False
try:
    from jnius import autoclass
    Activity = autoclass("org.kivy.android.PythonActivity")
    Intent = autoclass("android.content.Intent")
    Uri = autoclass("android.net.Uri")
    ANDROID = True
except Exception:
    pass

def android_action(action, uri=None):
    if not ANDROID:
        return "📱 Android bridge/pyjnius available nei. Pydroid-e eta optional."
    try:
        a = Activity.mActivity
        i = Intent(action, Uri.parse(uri)) if uri else Intent(action)
        a.startActivity(i)
        return "📱 Done."
    except Exception as e:
        return "📱 Android action open kora gelo na: " + str(e)

def phone(text):
    c = compact(normalize(text))
    if c in ("phonehelp","mobilehelp"):
        return """📱 Phone actions:
  open settings
  open app settings
  open wifi settings
  open bluetooth settings
  open browser
  open camera
  open dialer
  open youtube

Permission/confirmation chara hidden access kora hoy na."""
    table = {
        "opensettings":("android.settings.SETTINGS",None),
        "openappsettings":("android.settings.APPLICATION_DETAILS_SETTINGS","package:org.pydroid3"),
        "openwifisettings":("android.settings.WIFI_SETTINGS",None),
        "openbluetoothsettings":("android.settings.BLUETOOTH_SETTINGS",None),
        "openbrowser":("android.intent.action.VIEW","https://www.google.com"),
        "opencamera":("android.media.action.IMAGE_CAPTURE",None),
        "opendialer":("android.intent.action.DIAL",None),
        "openyoutube":("android.intent.action.VIEW","https://www.youtube.com")
    }
    if c not in table: return None
    if memory["settings"].get("confirm_phone_actions", True):
        ans = input("📱 Confirm phone action? (yes/no): ").strip().lower()
        if ans not in ("yes","y","ha","ji"): return "📱 Cancel kore dilam."
    return android_action(*table[c])


# ----------------------- Device information ------------------------

def device_info(text):
    s = normalize(text)
    c = compact(s)
    battery_phrases = (
        "battery", "battery percentage", "battery percent", "battery level",
        "phone battery", "phone charge", "mobile charge", "how much battery",
        "how much charge", "what percent battery", "what percentage battery",
        "what is my battery", "whats my battery", "how much battery is left",
        "how much charge is left"
    )
    if c in ("battery","charge","batterypercent","phonecharge","mobilecharge") or \
       any(x in c for x in ("chargekoto","phonechargekoto","mobilechargekoto")) or \
       any(p in s for p in battery_phrases):
        if ANDROID_HELPER is None:
            return "🔋 Android battery info bridge available nei."
        try:
            d = ANDROID_HELPER.batteryGetLevel().result
            return f"🔋 Phone battery: {d}%"
        except Exception:
            try:
                r = ANDROID_HELPER.batteryGetStatus().result
                return f"🔋 Battery status: {r}"
            except Exception:
                return "🔋 Battery information paoa jayni."
    if c in ("deviceinfo","phoneinfo","mobileinfo"):
        return (
            f"📱 Device bridge: {'AVAILABLE' if ANDROID else 'NOT AVAILABLE'}\n"
            f"🎙️ Voice bridge: {'AVAILABLE' if VOICE_AVAILABLE else 'NOT AVAILABLE'}\n"
            f"🌐 Online fallback: {'ON' if memory['settings'].get('online_fallback') else 'OFF'}"
        )
    return None

# --------------------------- Online fallback -----------------------

def wiki(topic):
    try:
        u = "https://en.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(topic.replace(" ","_"))
        req = urllib.request.Request(u, headers={"User-Agent":"RudiLocalAssistant/2.0"})
        with urllib.request.urlopen(req, timeout=6) as r:
            d = json.loads(r.read().decode("utf-8","ignore"))
        x = d.get("extract")
        if x:
            return "🌐 " + d.get("title",topic) + "\n" + (x[:900] + ("..." if len(x)>900 else ""))
    except Exception:
        return None

def online(text):
    if not memory["settings"].get("online_fallback", True): return None
    s = normalize(text)
    m = re.match(r"^(?:wiki|wikipedia)\s+(.+)$", s)
    if m: return wiki(m.group(1))
    m = re.match(r"^(?:search|google)\s+(.+)$", s)
    if m:
        try:
            webbrowser.open("https://www.google.com/search?q="+urllib.parse.quote(m.group(1)))
            return "🌐 Browser-e search open kore dilam."
        except Exception: return None
    if any(w in s.split() for w in ("who","what","where","when","why","how","ki","ke","kothay","kobe")):
        return wiki(s)
    return None

# ----------------------------- Help --------------------------------

def help_text():
    return f"""================ {memory['ai_name'].upper()} HELP ================

💬 CHAT / MESSENGER:
  hello | hi | kmn aso | tmi kmn | ekhn ki koro
  tumi ki ki paro | tumi ki korte paro
  what can you do | what is your name | how are you
  can you speak English | can you speak Bangla
  thik ache | thanks | kemon cholche

🕐 TIME / DATE — OFFLINE:
  time | time koto | ekhon koto baje
  what time is it | what is the time | current time
  date | ajker date | ajker tarikh
  what is the date | what day is it | today

🧮 BIG OFFLINE CALCULATOR:
  520*700 | 700x708 | 220/3 | 2^100
  (5000+250)*18 | sqrt(144) | factorial(20)
  520 times 700 | 100 plus 50 | 100 minus 25 | 100 divided by 4
  subtract 250 from 1000 | 50 percent of 200
  50 jog 25 | 100 gun 50 | 100 vag 4
  1000 theke 250 biyog koro
  520 diye 700 gun koro
  50 percent of 200

🔄 UNIT:
  10 km to m | 5 kg to g | 2 hour to min

🧠 MEMORY / LEARNING:
  amar naam Sujoy
  set ai name Rudi
  ki mone ache
  teach: question = answer
  forget: question

🎙️ VOICE + SPEECH:
  voice            = ekbar voice command shono
  voice on         = continuous voice mode
  voice off        = text mode
  speak on         = answer voice-e bolbe
  speak off        = sudhu text
  voice status     = voice bridge check
  voice help       = voice instructions

📱 DEVICE / PHONE:
  battery | phone charge koto | what is my battery | how much battery is left
  device info
  phone help
  open settings | open wifi settings
  open bluetooth settings | open browser
  open camera | open dialer | open youtube

🌐 ONLINE:
  online on | online off
  wiki <topic> | search <topic>

🛠️ SYSTEM:
  self test | status | help | exit

Rudi-r known offline command age handle hoy.
Unknown question hole online fallback enabled thakle online route use hote pare.
============================================================"""


# ----------------------------- Tests -------------------------------

def self_test():
    tests = [
        ("520*700","364000"),
        ("700*520","364000"),
        ("220/3","73.3333333333"),
        ("50 jog 25","75"),
        ("100 gun 50","5000"),
        ("100 vag 4","25"),
        ("1000 theke 250 biyog koro","750"),
        ("520 ke 700 diye gun koro","364000"),
        ("2^10","1024"),
        ("(100+50)*20","3000"),
        ("sqrt(144)","12"),
        ("factorial(10)","3628800"),
        ("5725 gun 30","171750"),
        ("520 diye 700 gun koro","364000"),
        ("5725 diye 30 gun koro","171750"),
        ("50 percent of 200","100"),
        ("520 times 700","364000"),
        ("what is 520 times 700","364000"),
        ("100 plus 50","150"),
        ("100 minus 25","75"),
        ("100 divided by 4","25"),
        ("subtract 250 from 1000","750"),
        ("what is 50 percent of 200","100"),
        ("520 times 700","364000"),
        ("i'm fine","CONV"),
        ("im fine","CONV"),
        ("what are you doing","CONV"),
        ("ki koro","CONV"),
        ("ki korcho","CONV"),
        ("ki korteso tumi","CONV"),
        ("tumi ki korteso","CONV"),
        ("can you understand english","CONV"),
        ("can you understand bangla","CONV"),
        ("2000+20/45","2000.44444444"),
        ("2000+20÷45","2000.44444444"),
    ]
    passed = 0
    lines = ["🧪 Rudi offline self-test:"]
    for expr, expected in tests:
        try:
            if expected == "CONV":
                got = route(expr)
                ok = bool(got) and "Bujhte parlam na" not in got
            else:
                e = math_expr(expr) or english_spoken_math_expression(expr) or bangla_script_math_expression(expr) or natural_math_expression(expr)
                got = fmt(safe_eval(e))
                ok = got == expected or (
                    expected == "73.3333333333" and abs(float(got) - 220/3) < 1e-10
                )
        except Exception as ex:
            got, ok = "ERROR", False
        lines.append(("✅ " if ok else "❌ ") + f"{expr} = {got}")
        passed += int(ok)

    # Time/date should always work locally.
    for label, fn in [("offline time", time_answer), ("offline date", date_answer)]:
        try:
            value = fn()
            ok = bool(value)
        except Exception:
            ok = False
        lines.append(("✅ " if ok else "❌ ") + label)
        passed += int(ok)

    # Memory structure integrity.
    mem_ok = all(k in memory for k in ("user_name","ai_name","facts","learned","settings"))
    lines.append(("✅ " if mem_ok else "❌ ") + "memory structure")
    passed += int(mem_ok)

    # Voice bridge is informational, not a failure if Android bridge is absent.
    lines.append("ℹ️ Voice bridge: " + ("AVAILABLE" if VOICE_AVAILABLE else "NOT AVAILABLE"))
    total = len(tests) + 3
    lines.append(f"Result: {passed}/{total} required tests passed.")
    return "\n".join(lines)


def status():
    return (f"📊 {memory['ai_name']} V11 FINAL status\n"
            f"User: {memory['user_name'] or 'friend'}\n"
            f"Online fallback: {'ON' if memory['settings']['online_fallback'] else 'OFF'}\n"
            f"Android bridge: {'AVAILABLE' if ANDROID else 'NOT AVAILABLE'}\n"
            f"Voice bridge: {'AVAILABLE' if VOICE_AVAILABLE else 'NOT AVAILABLE'}\n"
            f"Voice mode: {'ON' if memory['settings'].get('voice_mode') else 'OFF'}\n"
            f"Speak answers: {'ON' if memory['settings'].get('speak_answers', True) else 'OFF'}\n"
            f"Learned: {len(memory['learned'])} | Facts: {len(memory['facts'])}")

# ----------------------------- Router ------------------------------

def route(raw):
    if not raw.strip(): return ""
    s = normalize(raw); c = compact(s)

    if c in ("exit","bye","goodbye","bondho"): return "__EXIT__"
    if c in ("help","commands"): return help_text()
    if c in ("selftest","test","offlineselftest"): return self_test()
    if c == "status": return status()
    if c in ("voicehelp","voicecommands"):
        return voice_help()
    if c in ("voicestatus","voicecheck"):
        return voice_status()
    if c in ("voiceon","startvoice"):
        memory["settings"]["voice_mode"] = True
        save_memory()
        return "🎙️ Voice mode ON. Ekhon tumi kotha bole command dite parbe."
    if c in ("voiceoff","stopvoice"):
        memory["settings"]["voice_mode"] = False
        save_memory()
        return "⌨️ Voice mode OFF. Ekhon text input use hobe."
    if c in ("speakon","ttson"):
        memory["settings"]["speak_answers"] = True
        save_memory()
        return "🔊 Answer voice-eo bolbo."
    if c in ("speakoff","ttsoff"):
        memory["settings"]["speak_answers"] = False
        save_memory()
        return "🔇 Answer sudhu text-e dekhabo."

    if c in ("onlineon","interneton"):
        memory["settings"]["online_fallback"]=True; save_memory()
        return "🌐 Online fallback ON."
    if c in ("onlineoff","internetoff"):
        memory["settings"]["online_fallback"]=False; save_memory()
        return "📴 Online fallback OFF."

    for fn in (ai_name_change, name_memory, learning, fact_memory):
        r = fn(raw)
        if r: return r

    r = learned_answer(raw)
    if r: return r

    r = device_info(raw)
    if r: return r

    r = phone(raw)
    if r: return r

    if wants_time(s): return time_answer()
    if wants_date(s): return date_answer()

    # ---------------- Conversation understanding (offline) ----------------
    # These short Messenger/Banglish and English phrases must stay local.
    # Previously they fell through to the online fallback / unknown handler.
    if (c in (
        "imfine", "iamfine", "imgood", "iamgood", "imokay", "iamokay",
        "imok", "iamok", "ifeelgood", "doinggood", "imgreat", "iamgreat"
    ) or re.search(r"\b(?:i am|im|i'm)\s+(?:fine|good|okay|ok|great|well)\b", s)):
        return "😊 Shune bhalo laglo! Ami-o bhalo achi. Bolo ki korte pari?"

    if (c in (
        "kikoro", "kikorcho", "kikorteso", "kikortese", "kikorso",
        "tumikoro", "tumikorcho", "tumikorteso", "tumikortese", "tumikorso",
        "whatdoing", "whatareyoudoing"
    ) or any(x in s for x in (
        "ki koro", "ki korcho", "ki korteso", "ki kortese", "ki korso",
        "tumi ki koro", "tumi ki korcho", "tumi ki korteso", "tumi ki kortese",
        "what are you doing"
    ))):
        return "😊 Ami tomar sathe kotha bolchi ebong tomar command-er jonno ready."

    if c in ("imglad", "iamglad", "thatsgood", "thatisgood", "nice", "awesome"):
        return "😊 Haan, bhalo! Bolo, ki korte hobe?"

    if re.search(r"\b(?:can|do)\s+you\s+(?:understand|speak)\s+(?:english|bangla)\b", s):
        return "🌐 Haan. Bangla, Banglish/Messenger style ebong English command bujhte pari."

    r = calc(raw)
    if r: return r

    r = units(raw)
    if r: return r

    if c in ("hello","hi","hey","h"):
        return f"🤖 Hello, {memory['user_name'] or 'friend'}! 😊 Kemon acho?"
    if c in ("tumikemonacho","tmikmnaso","kemonacho"):
        return "❤️ Ami bhalo achi! Tumi kemon acho?"
    if any(x in s for x in ("ami valo asi", "ami o valo asi", "ami o bhalo achi", "ami bhalo asi", "ami bhalo achi")):
        return "😊 Shune bhalo laglo!"
    if c in ("tuminamki","tuminaamki","tomarnamki","tomarnaamki","namki"):
        return f"🤖 Amar naam {memory['ai_name']}. Ami tomar local hybrid AI assistant."
    if "tumi ki ki korte paro" in s or "tumi ki korte paro" in s:
        return ("🤖 Ami voice + text command, Messenger/Banglish kotha, offline boro calculator, "
                "time/date, unit conversion, memory, learning, self-test, device information, "
                "permission-based phone actions ebong optional online fallback handle korte pari.")

    # Common Bengali-script intents (offline/local, no translation service needed).
    if any(x in s for x in ("কেমন আছো", "কেমন আছ", "কেমন আছো?")):
        return "❤️ আমি ভালো আছি! তুমি কেমন আছো?"
    if any(x in s for x in ("তোমার নাম কি", "তোমার নাম কী", "তুমি কে")):
        return f"🤖 আমার নাম {memory['ai_name']}। আমি তোমার local hybrid AI assistant।"
    if any(x in s for x in ("তুমি কি করতে পারো", "তুমি কী করতে পারো", "কি কি করতে পারো", "কী কী করতে পারো")):
        return ("🤖 আমি বাংলা/ইংরেজি voice + text command, offline বড় calculator, time/date, "
                "unit conversion, memory, learning, self-test, device information এবং permission-based phone actions handle করতে পারি।")
    if any(x in s for x in ("এখন কয়টা বাজে", "এখন কত বাজে", "সময় কত", "সময় কত")):
        return time_answer()
    if any(x in s for x in ("আজকের তারিখ", "আজ কি বার", "আজ কী বার", "তারিখ কত")):
        return date_answer()

    # Extra short Messenger-style replies/acknowledgements.
    # These are deliberately local so they never trigger online fallback.
    if c in ("thikase", "thik", "tikase", "tik", "thikache", "tikache"):
        return "👍 Thik ache. Bolo, ki korte pari?"
    if c in ("kisuna", "kicuna", "kichuna", "kichunai", "kicunai", "kisu nai"):
        return "😊 Thik ache. Ami ekhanei achi."
    if c in ("na", "no", "nah", "nope"):
        return "👍 Thik ache."
    if c in ("yes", "yeah", "yep", "ha", "haan", "ji"):
        return "👍 Thik ache. Bolo."

    # Natural English intents are handled locally before online fallback.
    if c in ("howareyou", "howareyoudoing", "areyouokay", "areyougood") or re.search(r"\bhow\s+(?:are|r)\s+you\b", s):
        return "❤️ Ami bhalo achi! Tumi kemon acho?"
    if c in ("whatisyourname", "whatsyourname", "yourname", "whoareyou") or re.search(r"\b(?:what|whats)\s+(?:is|'s)\s+your\s+name\b", s):
        return f"🤖 Amar naam {memory['ai_name']}. Ami tomar local hybrid AI assistant."
    if c in ("whatcanyoudo", "whatareyoucapableof", "whatcanidowithyou") or re.search(r"\bwhat\s+can\s+you\s+do\b", s):
        return ("🤖 Ami voice + text command, Bangla/English Messenger-style kotha, offline boro calculator, "
                "time/date, unit conversion, memory, learning, self-test, device information, "
                "permission-based phone actions ebong optional online fallback handle korte pari.")
    if re.search(r"\b(?:can|do)\s+you\s+(?:speak|understand)\s+(?:english|bangla)\b", s):
        return "🌐 Haan. Bangla, Banglish/Messenger style ebong English command handle korte parbo."

    # Common short Messenger questions
    if c in ("kiobostha","obosthaki","kemoncholche","kmncholche"):
        return "😊 Ami ready achi. Tumi bolo ki korte hobe?"
    if c in ("dhonnobad","thanks","thankyou","tnx"):
        return "😊 Welcome! Abar bolo, ki korte pari?"
    if c in ("thikache","okay","ok","oke","accha"):
        return "👍 Thik ache. Bolo."
    if "bujhte parso" in s or "bujhso" in s:
        return "😊 Haan, bujhte parchi. Bolo."
    if "tumi ki amar kotha shunte paro" in s or "amar kotha shunte paro" in s:
        return "🎙️ Voice bridge available thakle ami tomar bola command shunte pari. Text-o always available."

    if c in ("ekhonkikoro","tumikikoro","tumikorcho"):
        return "😊 Ami tomar sathe kotha bolchi ebong tomar command-er jonno ready."
    if c in ("kiobostha","khoborki"):
        return "😊 Ami bhalo achi. Tumi bolo, ki obostha?"
    if c in ("kothayaso","tumikothay"):
        return "🤖 Ami ekhanei achi—ei app-er moddhei tomar sathe kotha bolchi."
    if c in ("dhonnobad","thanks","thankyou"):
        return "😊 Welcome!"
    if "tumi math korte paro" in s:
        return "🧮 Haan. Offline-e onek boro calculation korte pari."
    if "phone access" in s or "phone operate" in s:
        return phone("phone help")

    r = online(raw)
    if r: return r

    return ("🤖 Bujhte parlam na. Ektu onno vabe bolo.\n"
            "💡 'help' likhle command list pabe.\n"
            "🧠 শেখাতে: teach: question = answer")

def main():
    print("="*68)
    print(f"🤖 {memory['ai_name']} - LOCAL HYBRID AI ASSISTANT V11 FINAL")
    print("="*68)
    print(f"👤 Hello {memory['user_name'] or 'friend'}! 😊")
    print(f"🤖 Amar naam {memory['ai_name']}.")
    print("⌨️ Text command dite paro.")
    print("🎙️ 'voice' likhle ekbar voice command shunbo.")
    print("🎙️ 'voice on' korle continuous voice mode.")
    print("📝 'help' = commands | 'self test' = offline test")
    print("🚪 Bondho korte 'exit' bolo/likho.")
    print(f"🌐 Internet fallback: {'ON' if memory['settings']['online_fallback'] else 'OFF'}")
    print(voice_status())
    print("="*68)

    while True:
        try:
            if memory["settings"].get("voice_mode", False):
                print("\n🎙️ You (voice): ", end="", flush=True)
                raw, err = listen_voice()
                if err:
                    print(f"\n⚠️ {err}")
                    print("⌨️ Text mode-e continue korchi.")
                    memory["settings"]["voice_mode"] = False
                    save_memory()
                    continue
                if not raw:
                    print("\n⚠️ Kono kotha shona jayni.")
                    continue
                print(raw)
            else:
                raw = input("\nYou: ").strip()

                # "voice" is a control command, not a normal AI question.
                c = compact(normalize(raw))
                if c in ("voice", "speak"):
                    spoken, err = listen_voice()
                    if err:
                        print("AI: 🎙️ Voice input cholate parlam na:", err)
                        print("AI:", voice_status())
                        continue
                    if not spoken:
                        print("AI: 🎙️ Kono command shona jayni.")
                        continue
                    print("🎙️ Voice:", spoken)
                    raw = spoken

            r = route(raw)

            if r == "__EXIT__":
                bye = f"👋 Thik ache {memory['user_name'] or 'friend'}! Bye!"
                print("AI:", bye)
                if memory["settings"].get("speak_answers", True):
                    speak(bye)
                break

            if r:
                print("AI:", r)
                if memory["settings"].get("speak_answers", True):
                    speak(r)

        except (EOFError, KeyboardInterrupt):
            print("\nAI: 👋 Bye!")
            break
        except Exception as e:
            # Never kill the whole assistant because one command failed.
            print("AI: ⚠️ Ei command-ta handle korte problem holo:", e)
            print("AI: 💡 'help' likhe abar try koro.")


def regex_self_check():
    """Compile the regex patterns that protect the command router."""
    critical = [
        r"[^a-z0-9\u0980-\u09ff+\-*/%^().=!?':,\s]",
        r"[0-9eEpiPIxX+\-*/%^().\s]+",
        r"[0-9eEpiPI+\-*/%^().,\s]+",
        r"[+\-*/%^]",
    ]
    for pattern in critical:
        re.compile(pattern)
    return len(critical)


if __name__ == "__main__":
    try:
        regex_self_check()
    except re.error as exc:
        print("Rudi startup regex check failed:", exc)
        raise SystemExit(1)
    main()
