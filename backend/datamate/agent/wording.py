"""What the user's own words say about earlier filters, in English, Hindi and Bengali.

Is it a follow-up ("and in 2016?")? Does it remove a filter ("for all years", "ignore the region")?
Everything works on normalise(): lower-case words with single spaces, without nukta.
"""

from __future__ import annotations

import re

from .filters import Filter
from .labels import normalise
from .numbers import DIGITS


def _words(*phrases: str) -> str:
    return "|".join(re.escape(normalise(p).strip()) for p in sorted(phrases, key=len, reverse=True))


def _rx(*phrases: str) -> re.Pattern:
    """One of these phrases as whole words."""
    return re.compile(rf"(?<= )(?:{_words(*phrases)})(?= )")


# --- is it a follow-up? ----------------------------------------------------------------------------

_START = _rx("and", "now", "only", "just", "same", "but", "then", "also", "instead", "overall", "what about",
             "how about", "और", "अब", "सिर्फ़", "केवल", "मात्र", "तो", "फिर", "लेकिन", "मगर", "इनमें", "उनमें", "इसमें",
             "उसमें", "আর", "এবার", "এখন", "শুধু", "শুধুমাত্র", "কেবল", "তাহলে", "এবং", "কিন্তু", "এর মধ্যে",
             "aur", "ab", "sirf", "kewal", "keval", "phir")
_ANYWHERE = _rx("instead", "same", "those", "these", "them", "they", "their", "that year", "that month", "that region",
                "that period", "वही", "उसी", "इसी", "उन", "इन", "उनमें", "इनमें", "उनका", "उनकी", "इनका", "इनकी", "बजाय",
                "की जगह", "সেই", "ওই", "একই", "তাদের", "এদের", "এগুলো", "সেগুলো", "এগুলোর", "সেগুলোর", "বদলে", "পরিবর্তে")
_COMPLETE = _rx("what", "which", "who", "whom", "whose", "where", "when", "why", "how", "show", "list", "give", "find",
                "calculate", "compare", "count", "tell", "is", "are", "was", "were", "do", "does", "did", "plot", "draw",
                "क्या", "कौन", "किस", "किन", "कितना", "कितनी", "कितने", "कब", "कहाँ", "कैसे", "क्यों", "बताइए", "बताओ", "दिखाइए",
                "दिखाओ", "কী", "কি", "কোন", "কত", "কতগুলো", "কতজন", "কে", "কার", "কবে", "কোথায়", "কীভাবে", "কেন", "দেখাও",
                "দেখান", "বলুন", "বলো", "kya", "kaun", "kitna", "kitni", "kitne", "kis", "batao", "dikhao")


def is_follow_up(question: str, full_question: str, earlier: list[Filter]) -> bool:
    text = normalise(question)
    if (m := _START.search(text)) and m.start() == 1:
        return True
    if _ANYWHERE.search(text):
        return True
    if len(text.split()) <= 6 and not _COMPLETE.search(text):
        return True
    full = normalise(full_question)
    if any(f" {normalise(v).strip()} " in full and f" {normalise(v).strip()} " not in text
           for f in earlier for v in f.values_shown):
        return True               # the model itself took a filter over
    asked, extra = set(text.split()), set(full.split()) - set(text.split())
    return len(extra) >= 2 and len(asked & set(full.split())) >= 0.7 * len(asked)     # it completed the question


# --- which filters does it remove? -------------------------------------------------------------------

_YEARS = _words("all years", "all the years", "every year", "each year", "any year", "across years", "across the years",
                "over the years", "per year", "by year", "year by year", "yearly", "ignore the year", "ignoring the year",
                "regardless of year", "regardless of the year", "without the year", "remove the year", "drop the year",
                "सभी साल", "सभी सालों", "सभी वर्ष", "सभी वर्षों", "सारे साल", "सारे सालों", "सब साल", "सब सालों", "हर साल",
                "हर वर्ष", "प्रति वर्ष", "साल हटा", "साल को छोड़कर", "sabhi saal", "saare saal", "har saal",
                "সব বছর", "সমস্ত বছর", "সকল বছর", "প্রতি বছর", "প্রতিটি বছর", "বছর বাদ", "যেকোনো বছর")
_MONTHS = _words("all months", "all the months", "every month", "each month", "whole year", "full year", "entire year",
                 "all of the year", "ignore the months",
                 "ignore the month", "monthly", "by month", "per month", "ignore the quarter", "all quarters",
                 "every quarter", "by quarter",
                 "सभी महीने", "सभी महीनों", "सारे महीने", "हर महीने", "पूरे साल", "पूरा साल", "पूरे वर्ष", "हर महीना",
                 "সব মাস", "সমস্ত মাস", "প্রতি মাস", "পুরো বছর", "সারা বছর")
_TIME = _words("all time", "whole period", "entire period", "full period", "all dates", "any date", "ignore the date",
               "ignore the dates", "ignore the period", "whole time", "entire time",
               "पूरी अवधि", "पूरे समय", "सारे समय", "अब तक", "শুরু থেকে", "পুরো সময়", "সব সময়", "সম্পূর্ণ সময়", "এখন পর্যন্ত")
_ALL = _rx("overall", "over all", "whole dataset", "entire dataset", "whole data", "entire data", "all data", "all the data",
           "whole file", "entire file", "no filter", "no filters", "without filters", "without any filter",
           "without any filters", "without the filter", "without the filters", "remove the filter", "remove the filters",
           "remove all filters", "all filters", "ignore the filters", "ignore the filter",
           "कुल मिलाकर", "ओवरऑल", "पूरे डेटा", "पूरा डेटा", "सारा डेटा", "सारे डेटा", "पूरी फ़ाइल", "बिना फ़िल्टर",
           "सभी फ़िल्टर", "फ़िल्टर हटा", "फ़िल्टर हटाकर", "फ़िल्टर हटाओ", "kul milakar",
           "সব মিলিয়ে", "সামগ্রিক", "সামগ্রিকভাবে", "সার্বিকভাবে", "পুরো ডেটা", "সম্পূর্ণ ডেটা", "পুরো ফাইল", "ফিল্টার ছাড়া",
           "সব ফিল্টার", "ওভারঅল")

# other names for common kinds of columns
_ALSO = {"region": ("क्षेत्र", "क्षेत्रों", "इलाक़े", "रीजन", "অঞ্চল"), "category": ("श्रेणी", "श्रेणियों", "श्रेणियाँ", "कैटेगरी", "বিভাগ",
         "শ্রেণি", "ক্যাটাগরি"), "segment": ("सेगमेंट", "সেগমেন্ট"), "city": ("शहर", "शहरों", "শহর"),
         "town": ("शहर", "शहरों", "শহর"), "state": ("राज्य", "राज्यों", "রাজ্য"), "country": ("देश", "देशों", "দেশ"),
         "station": ("स्टेशन", "स्टेशनों", "স্টেশন"), "product": ("उत्पाद", "उत्पादों", "प्रोडक्ट", "পণ্য"),
         "customer": ("ग्राहक", "ग्राहकों", "গ্রাহক"), "member": ("सदस्य", "सदस्यों", "সদস্য"),
         "type": ("प्रकार", "ধরন", "ধরনের"), "store": ("दुकान", "दुकानों", "দোকান"), "discount": ("छूट", "ছাড়")}
_EVERY = _words("all", "all the", "every", "each", "any", "across", "across all", "सभी", "सारे", "सारी", "सब", "हर",
                "किसी भी", "तमाम", "sabhi", "saare", "har", "সব", "সমস্ত", "সকল", "প্রতি", "প্রতিটি", "যেকোনো", "সবগুলো")
_IGNORE = _words("ignore", "ignoring", "ignore the", "ignoring the", "regardless of", "regardless of the",
                 "irrespective of", "irrespective of the", "disregard the", "forget the", "forget about the", "forget",
                 "remove the", "remove", "drop the", "drop", "without the")
_NOT_ONLY = re.compile(rf"(?<= )(?:not|and not) (?:just|only) (?:(?:in|for|from|at|on|to|with|the|that|this|those|these|one) )*")
_UNIT = {"year": "years?", "month": "months?|quarters?", "day": "days?|dates?"}
_AFTER = _words("हटा", "हटाकर", "हटाओ", "हटाएँ", "हटा दो", "हटा दें", "को हटाकर", "को हटा", "को हटा दें", "को हटा दो", "को हटाओ",
                "को छोड़कर", "को नज़रअंदाज़", "नज़रअंदाज़", "को अनदेखा", "को भूल", "को इग्नोर", "का फ़िल्टर हटा", "फ़िल्टर हटा",
                "ही नहीं", "hatao", "hata do", "ko chhodkar",
                "বাদ", "বাদ দিয়ে", "বাদ দাও", "বাদ দিন", "উপেক্ষা", "উপেক্ষা করে", "ছাড়া", "ভুলে", "ফিল্টার বাদ", "নয়")
_ENDING = r"[\u0900-\u0963\u0980-\u09e3]*"        # Bengali and Hindi endings: অঞ্চলের, সব বছরের
_MONTH_NAMES = re.compile(
    r"(?<= )(?:january|february|march|april|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|"
    r"jul|aug|sep|sept|oct|nov|dec|q[1-4]|quarter|half|"
    + _words("जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "सितम्बर", "अक्टूबर", "अक्तूबर", "नवंबर",
             "नवम्बर", "दिसंबर", "दिसम्बर", "तिमाही", "জানুয়ারি", "ফেব্রুয়ারি", "মার্চ", "এপ্রিল", "মে", "জুন", "জুলাই", "আগস্ট",
             "সেপ্টেম্বর", "অক্টোবর", "নভেম্বর", "ডিসেম্বর", "ত্রৈমাসিক")
    + rf"){_ENDING}(?= )")
_COMBINE = re.compile(
    r"(?<= )(?:both|compar\w*|versus|vs|also|too|together|along|add|plus|between|chang\w*|differ\w*|than|against|or|and also|"
    + _words("दोनों", "तुलना", "मुक़ाबले", "मुकाबले", "साथ", "भी", "मिलाकर", "अंतर", "बदलाव", "या", "দুটো", "উভয়", "তুলনা", "তুলনায়",
             "সঙ্গে", "সাথে", "ও", "পার্থক্য", "পরিবর্তন", "চেয়ে", "মিলিয়ে", "অথবা", "বা") + r")(?= )")


def _plural(word: str) -> set[str]:
    return {word, word + "s", word[:-1] + "ies" if word.endswith("y") else word + "es"}


def _names(column: str, others: list[str]) -> str:
    """How people may write a column: "Sub-Category" -> sub category, sub categories, ..."""
    parts = normalise(re.sub(r"(?<=[a-z])(?=[A-Z])", " ", column).replace("_", " ")).split()
    taken = {w for o in others if o != column for w in [normalise(o.replace("_", " ")).strip()]}
    names = {" ".join([*parts[:-1], p]) for p in _plural(parts[-1])} if parts else set()
    for w in parts:
        if len(w) > 3 and w not in taken and w not in ("name", "code", "number", "date"):
            names |= _plural(w)
        names |= {normalise(a).strip() for a in _ALSO.get(w, ()) if w not in taken}
    return "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))


def removes(question: str, f: Filter, columns: list[str], is_date: bool) -> bool:
    """Does the user name this filter and ask to drop it?"""
    text = normalise(question)
    if is_date:
        phrases = _TIME + "|" + {"year": _YEARS, "month": _MONTHS}.get(f.part, f"{_YEARS}|{_MONTHS}")
        if re.search(rf"(?<= )(?:{phrases}){_ENDING}(?= )", text):
            return True
    names = _names(f.column, columns)
    if names and re.search(rf"(?<= )(?:{_EVERY}|{_IGNORE}) (?:{names}){_ENDING}(?= )", text):
        return True
    values = "|".join(re.escape(normalise(v).strip()) for v in f.values_shown if normalise(v).strip())
    target = "|".join(x for x in (names, values, _UNIT.get(f.part, "") if is_date else "") if x)
    if not target:
        return False
    if any(re.match(rf"(?:{target}){_ENDING} ", text[m.end():]) for m in _NOT_ONLY.finditer(text)):
        return True
    if values and re.search(rf"(?<= )(?:{_IGNORE}) (?:{values})(?= )", text):
        return True
    return bool(re.search(rf"(?<= )(?:{target}){_ENDING} (?:{_AFTER}){_ENDING}(?= )", text))


def removes_all(question: str) -> bool:
    """"overall", "the whole dataset", "without the filters"."""
    return bool(_ALL.search(normalise(question)))


def removes_limit(question: str) -> bool:
    return bool(re.search(rf"(?<= )(?:full list|complete list|{_words('all of them', 'everything', 'पूरी सूची', 'সম্পূর্ণ তালিকা')}|"
                          rf"(?:{_EVERY}) [^ ]+)(?= )", normalise(question)))


def years_in(text: str) -> set[str]:
    return set(re.findall(r"(?<!\d)(?:19|20)\d\d(?!\d)", text.translate(DIGITS)))


def names_month(question: str) -> bool:
    return bool(_MONTH_NAMES.search(normalise(question)) or re.search(r"\b(?:in|from|to|until) May\b", question))


def combines(question: str) -> bool:
    """"compare with 2016", "both": the old value is still wanted next to the new one."""
    return bool(_COMBINE.search(normalise(question)))
