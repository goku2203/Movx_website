import os
import re
import sys
import glob
import json
from html.parser import HTMLParser

# ==============================================================================
# CUSTOMIZABLE CLEANUP LIST (Add any new usernames/tags here anytime!)
# ==============================================================================
KNOWN_USERNAMES_OR_PREFIXES = [
    r"@?goku[\s._-]*stark",
    r"@?gokustark",
    r"@?goku(?=[\s._\-:]|$)",
    r"@?grouplinkstamil",
    r"@?skmain1",
    r"@?skmobx",
    r"@?wmr",
    r"@?fbm(?:_all|_tamil)?",
    r"@?mm(?:_new|_linkz|xe|ottmovie)?",
    r"@?cc(?:_all)?",
    r"@?team_(?:hdt|tmh)",
    r"@?movies_tamizhaa+s?",
    r"@?omkv_movies",
    r"@?rmb_linkz",
    r"@?bm_links",
    r"@?mc_4u",
    r"@?c_v",
    r"@?cw",
    r"@?ck_moviez",
    r"@?dvdwoall",
    r"@?yogi_anime",
    r"@?filmbox_studios",
    r"@?dubbedlinkz",
    r"@?hevc_?movie[sz]+",
    r"@?massmovies0",
    r"@?rickychannel",
    r"@?cinema_company",
    r"@?cinema_villa",
    r"@?tamilcinematoday",
    r"@?albcinemasall",
    r"@?ava(?:_cine)?",
    r"@?moviiwrld",
    r"@?fredieschannel",
    r"@?celluloidcineclub",
    r"@?kickass_torrents",
    r"@?mmoviezmedia",
    r"@?cinimaworld",
    r"@?rarefilms",
    r"@?indianmovies",
    r"@?tamilmoviez",
    r"@?star_movies_tamil",
    r"@?moviestop10",
    r"@?ucparadiso",
    r"@?cf_archive",
    r"@?tamilmovieslink",
    r"@?patrick_botz",
    r"@?vegamovies_orignal",
    r"@?starflixtamil",
]

SKIP_PATTERNS = [
    r"backup\s*-\s*tamil\s*movies",
    r"channel\s+connected\s+successfully",
    r"settings\s+key\s+generated",
    r"current\s+channel\s+settings",
    r"bot\s+connected\s+successfully",
    r"prefix\s+set\s+to",
    r"direct\s+link",
    r"^/set_prefix",
    r"^/get_settings",
    r"^/show_details",
    r"^video\s+file$",
    r"^photo$",
    r"^sticker$",
]

TECH_CUTOFF_REGEX = re.compile(
    r"(?:^|[\s\(\[\{\-_:|])("
    r"4k|2160p|1440p|1152p|10800p|1080p|720p|720(?=\s+hq)|576p|540p|480p|360p|"
    r"s\d{1,2}\s*e\s*\d{1,2}|s\d{1,2}\s*ep\s*\(?\d+|season\s*\d+|"
    r"hq[\s\-]*hdrip|hq[\s\-]*hdtv\w*|hq[\s\-]*hd|hq[\s\-]*bdrip|hq[\s\-]*dvdrip|hq[\s\-]*hevc\w*|hq[\s\-]*real|hq[\s\-]*hdts|hq[\s\-]*hrip|"
    r"true[\s\-]*web[\s\-]*dl|proper[\s\-]*web[\s\-]*dl|proper[\s\-]*hdrip|proper[\s\-]*hq|proper[\s\-]*tamil|"
    r"web[\s\-]*dl|web[\s\-]*rip|webdl|webrip|bd[\s\-]*rip|br[\s\-]*rip|bluray|blu[\s\-]*ray|brip|"
    r"hd[\s\-]*rip|hd[\s\-]*tv\w*|dvd[\s\-]*rip|ytb[\s\-]*rip|pre[\s\-]*dvd\w*|pre[\s\-]*hd|hdts|hdtc|camrip|pred|qhdrip|"
    r"remastered|uncensored|unrated|uncut|untouched|imax|ds4k|amzn|sonyliv|snxt|jiohs|nf|"
    r"x264|x265|h[\s.]?264|h[\s.]?265|hevc|avc|10bit|aac|ddp?[\s+]?5\.?1|ddp?[\s+]?2\.?0|dts|ac3|mp3|xvid|"
    r"dual[\s\-]*audio|multi[\s\-]*audio|org[\s\-]*vers|esubs?|msubs?|hc[\s\-]*esub|"
    r"tamil|telugu|hindi|malayalam|kannada|english|tam(?=\s*[\+\-\]])|hin(?=\s*[\+\-\]])|tel(?=\s*[\+\-\]])|"
    r"full\s+movie|silent|"
    r"\d+(?:\.\d+)?\s*(?:mb|gb)\b"
    r")(?:[\s\(\[\]\)\-_:|]|$)",
    flags=re.IGNORECASE,
)


def normalize_title_key(title: str) -> str:
    """Produces a normalized key for reliable duplicate detection."""
    t = re.sub(r"[^a-z0-9]+", " ", (title or "").lower()).strip()
    return re.sub(r"\s+", " ", t)


def is_valid_movie_entry(filename: str = "", caption: str = "") -> bool:
    combined = f"{filename or ''} {caption or ''}".strip()
    if not combined:
        return False
    low = combined.lower()
    for pat in SKIP_PATTERNS:
        if re.search(pat, low, flags=re.IGNORECASE):
            if filename and filename.lower() not in ("video file", "photo", "sticker") and re.search(r"\.(mkv|mp4|avi|mov|webm)", filename.lower()):
                if not re.search(pat, filename.lower(), flags=re.IGNORECASE):
                    continue
            return False
    return True


def _extract_best_caption_line(caption: str) -> str:
    if not caption:
        return ""
    text = caption.replace("\u00a0", " ")
    structured = re.search(r"(?:name|title|file|filename)\s*[:»\-]+\s*([^\n]+)", text, flags=re.IGNORECASE)
    if structured:
        return structured.group(1).strip()

    skip_line_re = re.compile(
        r"(join\s*now|main\s*channel|powered\s*by|audio\s*track|subtitles|watch\s*:|download\s*:|^size\s*[»:\-]|^file\s*size|^-+)",
        flags=re.IGNORECASE,
    )
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or skip_line_re.search(line):
            continue
        if re.fullmatch(r"@[A-Za-z0-9_]+", line):
            continue
        if re.fullmatch(r"\d+(?:\.\d+)?\s*(?:MB|GB)", line, flags=re.IGNORECASE):
            continue
        return line
    return ""


def _strip_usernames_and_junk(raw: str) -> str:
    if not raw:
        return ""
    s = raw.replace("\u00a0", " ").strip()
    s = re.sub(r"(?:\.part\d+)?(?:\.(?:mkv|mp4|avi|mov|webm|zip|rar|\d{3}))+\s*$", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\s+(?:mkv|mp4|avi|mov|webm)\s*$", "", s, flags=re.IGNORECASE)
    s = re.sub(r"https?://\S+", " ", s, flags=re.IGNORECASE)
    s = re.sub(r"t\.me/\S+", " ", s, flags=re.IGNORECASE)
    s = re.sub(
        r"\bwww[\s._-]*1?(?:tamilmv|tamilrockers|tamilblasters)[\s._-]*(?:pw|cafe|to|loan|autos|org|com|net|in|xyz|lol|win|farm|bond|club|vip|cc|me|io|live|pro|site)?[\s._\-]*",
        " ", s, flags=re.IGNORECASE,
    )

    for pat in KNOWN_USERNAMES_OR_PREFIXES:
        s = re.sub(rf"^[\s._\-•\[\(]*{pat}[\s._\-:\|\)\]]*", " ", s, flags=re.IGNORECASE)
        s = re.sub(rf"(?:^|[\s._\-\[\(])@{pat.lstrip('@?')}\b", " ", s, flags=re.IGNORECASE)

    s = re.sub(r"^[\s._\-•]*@[A-Za-z0-9_]+[\s._\-:]*", " ", s)
    s = re.sub(r"@[A-Za-z0-9_]+", " ", s)
    s = re.sub(r"^\s*stark\s+(?=[A-Z0-9])", "", s, flags=re.IGNORECASE)
    # Strip leading collection index numbers like "01 Hulk", "02 Iron Man", "21.Avengers"
    s = re.sub(r"^\s*0*\d{1,3}(?:\s*[.\-_)\]]\s*|\s+)(?=[A-Za-z])", "", s)

    while True:
        new_s = re.sub(
            r"^\s*(?:[\[\(]\s*(?:CF|MM|CV|CC|MH|MCU|KD_ASH|A2MOVIES|MC_Moviecentral|Movie\s*Bazar|Toonworld4all|\d+(?:\.\d+)?\s*(?:MB|GB))\s*[\]\)]|"
            r"(?:MLM|CG|KC|MaxStudio|Movie_Fanatics|DHARAVI\s*Media™?)[\s._\-]+|"
            r"[•\-:|_]+\s*)",
            "", s, flags=re.IGNORECASE,
        ).strip()
        if new_s == s:
            break
        s = new_s

    # Strip numbered collection prefixes (e.g. "01 Hulk", "02 Iron Man", "21.Avengers", "22. Spider-Man")
    s = re.sub(r"^\s*(?:0\d\s*[.\-\):]?\s+|\d{1,2}\s*[.\-\):]\s*)(?=[A-Za-z])", "", s)
    # Strip plain 2-digit index prefix when a 4-digit release year is also present (e.g. "10 Captain America ... (2014)")
    if re.search(r"\b(?:19[4-9]\d|20[0-2]\d)\b", s):
        s = re.sub(r"^\s*(?:[1-4]\d)\s+(?=[A-Z][a-z]{2,})", "", s)

    dup_match = re.match(r"^\(([^()]{2,50})\)\s*-\s*(.+)$", s)
    if dup_match:
        prefix_name = dup_match.group(1).strip().lower()
        rest = dup_match.group(2).strip()
        if rest.lower().startswith(prefix_name):
            s = rest

    if " " not in s[:25] and re.search(r"[a-z][A-Z]", s):
        s = re.sub(r"([a-z])([A-Z])", r"\1 \2", s)
    s = re.sub(r"([A-Za-z])((?:19|20)\d{2})\b", r"\1 \2", s)
    s = re.sub(r"\b((?:19|20)\d{2})([A-Za-z])", r"\1 \2", s)
    s = s.replace("_", " ")
    if s.count(".") >= 2:
        s = re.sub(r"(?<!\b[A-Z])(?<!\bMr)(?<!\bMs)(?<!\bDr)\.(?![A-Z]\.)", " ", s)
    return re.sub(r"\s{2,}", " ", s).strip()


def clean_movie_title(raw_text: str):
    s = _strip_usernames_and_junk(raw_text)
    if not s:
        return "Unknown Movie", None

    year_matches = list(re.finditer(r"[\(\[\s]?((?:19[4-9]\d|20[0-2]\d))[\)\]\s]?", s))
    chosen_year_match = None
    if year_matches:
        bracketed = [m for m in year_matches if "(" in m.group(0) or "[" in m.group(0)]
        chosen_year_match = bracketed[-1] if bracketed else ([m for m in year_matches if m.start() > 0] or year_matches)[-1]

    year = None
    title_part = s
    if chosen_year_match:
        tech_match = TECH_CUTOFF_REGEX.search(s)
        year = chosen_year_match.group(1)
        if tech_match and 1 < tech_match.start() < chosen_year_match.start() and len(s[:tech_match.start()].strip()) >= 2:
            title_part = s[:tech_match.start()].strip()
        else:
            title_part = s[:chosen_year_match.start()].strip()
    else:
        tech_match = TECH_CUTOFF_REGEX.search(s)
        if tech_match and tech_match.start() > 1:
            title_part = s[:tech_match.start()].strip()

    inner_tech = TECH_CUTOFF_REGEX.search(title_part)
    if inner_tech and inner_tech.start() > 1:
        title_part = title_part[:inner_tech.start()].strip()

    title_part = re.sub(r"[\s\(\[\{\}\]\)\-:|,•]+$", "", title_part)
    title_part = re.sub(r"^[\s\(\[\{\}\]\)\-:|,•]+", "", title_part)
    title_part = re.sub(r"\(\s*\)|\[\s*\]", "", title_part)
    title_part = re.sub(r"\.(?:mkv|mp4|avi)\b", "", title_part, flags=re.IGNORECASE)
    title_part = re.sub(r"\s{2,}", " ", title_part).strip()
    return title_part or "Unknown Movie", year


def clean_movie_info(filename: str = "", caption: str = ""):
    cap_line = _extract_best_caption_line(caption or "")
    fn_valid = bool(filename) and filename.strip().lower() not in ("video file", "photo", "sticker")
    cap_title, cap_year = clean_movie_title(cap_line) if cap_line else ("Unknown Movie", None)
    fn_title, fn_year = clean_movie_title(filename) if fn_valid else ("Unknown Movie", None)

    if cap_title != "Unknown Movie" and fn_title == "Unknown Movie":
        return cap_title, cap_year or fn_year
    if fn_title != "Unknown Movie" and cap_title == "Unknown Movie":
        return fn_title, fn_year or cap_year
    if cap_year and not fn_year:
        return cap_title, cap_year
    if fn_year and not cap_year:
        return fn_title, fn_year
    return (cap_title, cap_year or fn_year) if len(cap_title) >= len(fn_title) else (fn_title, fn_year or cap_year)


def detect_quality(filename: str = "", caption: str = "", size_bytes: int = 0) -> str:
    combined = f"{filename or ''} {caption or ''}".lower()
    if "2160p" in combined or "4k" in combined:
        return "4K Ultra HD"
    if "1440p" in combined:
        return "2K QHD"
    if "1080p" in combined or "10800p" in combined:
        return "1080p HEVC" if ("x265" in combined or "hevc" in combined) else "1080p Full HD"
    if "720p" in combined:
        return "720p HEVC" if ("x265" in combined or "hevc" in combined) else "720p HD"
    if "576p" in combined or "540p" in combined:
        return "540p HQ"
    if "480p" in combined:
        return "480p SD"
    if "360p" in combined:
        return "360p Low"

    mb = size_bytes / (1024 * 1024) if size_bytes else 0
    if mb >= 2200:
        return "1080p Full HD"
    if mb >= 1000:
        return "720p HD"
    if mb >= 550:
        return "700MB HDRip"
    if mb >= 300:
        return "400MB HDRip"
    if mb > 0:
        return "250MB Compact"
    return "HD Rip"


def detect_languages(filename: str = "", caption: str = "") -> str:
    combined = f"{filename or ''} {caption or ''}".lower()
    langs = []
    checks = [
        ("Tamil", r"\b(?:tamil|tam)\b"),
        ("Telugu", r"\b(?:telugu|tel)\b"),
        ("Hindi", r"\b(?:hindi|hin)\b"),
        ("Malayalam", r"\b(?:malayalam|mal)\b"),
        ("Kannada", r"\b(?:kannada|kan)\b"),
        ("English", r"\b(?:english|eng)\b"),
    ]
    for label, pat in checks:
        if re.search(pat, combined):
            langs.append(label)
    return " + ".join(langs) if langs else "Tamil"


def format_size(size_bytes: int) -> str:
    val = float(size_bytes or 0)
    for unit in ["B", "KB", "MB", "GB"]:
        if val < 1024:
            return f"{val:.1f} {unit}"
        val /= 1024
    return f"{val:.1f} TB"


def dedupe_files_list(files: list) -> list:
    """Removes duplicate file entries by message_id or identical (quality, size, language)."""
    seen_ids = set()
    seen_sig = set()
    out = []
    for f in files or []:
        mid = f.get("message_id")
        sig = (
            (f.get("quality") or "").strip().lower(),
            (f.get("size") or "").strip().lower(),
            (f.get("language") or "").strip().lower(),
        )
        if mid and mid in seen_ids:
            continue
        if sig in seen_sig:
            continue
        if mid:
            seen_ids.add(mid)
        seen_sig.add(sig)
        out.append(f)
    return out


def dedupe_movies_list(movies: list):
    """Merges duplicate movie records by normalized title and returns (clean_list, removed_movies, removed_files)."""
    grouped = {}
    removed_movies = 0
    removed_files = 0
    for m in movies:
        key = normalize_title_key(m.get("title", ""))
        if not key:
            continue
        if key not in grouped:
            copy = dict(m)
            before = len(copy.get("files", []))
            copy["files"] = dedupe_files_list(copy.get("files", []))
            removed_files += before - len(copy["files"])
            grouped[key] = copy
        else:
            removed_movies += 1
            base = grouped[key]
            base["id"] = max(base.get("id", 0), m.get("id", 0))
            base["views"] = int(base.get("views", 0) or 0) + int(m.get("views", 0) or 0)
            base["downloadCount"] = int(base.get("downloadCount", 0) or 0) + int(m.get("downloadCount", 0) or 0)
            if (not base.get("director") or base.get("director") == "Goku Stark") and m.get("director") and m.get("director") != "Goku Stark":
                base["director"] = m["director"]
            if "unsplash.com" in (base.get("poster") or "") and m.get("poster") and "unsplash.com" not in m["poster"]:
                base["poster"] = m["poster"]
            combined_files = (base.get("files") or []) + (m.get("files") or [])
            deduped = dedupe_files_list(combined_files)
            removed_files += len(combined_files) - len(deduped)
            base["files"] = deduped
            merged_genres = list(dict.fromkeys((base.get("genres") or []) + (m.get("genres") or [])))
            if merged_genres:
                base["genres"] = merged_genres
                base["genre"] = merged_genres[0]
    result = sorted(grouped.values(), key=lambda x: x.get("id", 0), reverse=True)
    return result, removed_movies, removed_files


class TelegramExportParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.messages = []
        self._cur = None
        self._capture = None
        self._buf = []

    def handle_starttag(self, tag, attrs):
        attr_map = dict(attrs)
        cls = attr_map.get("class", "")
        msg_id = attr_map.get("id", "")
        if tag == "div" and "message default" in cls and msg_id.startswith("message"):
            if self._cur:
                self.messages.append(self._cur)
            try:
                num_id = int(msg_id.replace("message", ""))
            except ValueError:
                num_id = 0
            self._cur = {"id": num_id, "title": "", "status": "", "text": ""}
        elif self._cur is not None:
            if tag == "div" and "title bold" in cls:
                self._capture, self._buf = "title", []
            elif tag == "div" and "status details" in cls:
                self._capture, self._buf = "status", []
            elif tag == "div" and cls.strip() == "text":
                self._capture, self._buf = "text", []
            elif tag == "br" and self._capture == "text":
                self._buf.append("\n")

    def handle_endtag(self, tag):
        if tag == "div" and self._capture and self._cur is not None:
            self._cur[self._capture] = "".join(self._buf).strip()
            self._capture, self._buf = None, []

    def handle_data(self, data):
        if self._capture:
            self._buf.append(data)

    def close(self):
        super().close()
        if self._cur:
            self.messages.append(self._cur)
            self._cur = None


def parse_size_to_bytes(status_text: str) -> int:
    m = re.search(r"(\d+(?:\.\d+)?)\s*(KB|MB|GB)", status_text or "", flags=re.IGNORECASE)
    if not m:
        return 0
    val = float(m.group(1))
    mult = {"KB": 1024, "MB": 1024**2, "GB": 1024**3}[m.group(2).upper()]
    return int(val * mult)


def clean_exported_html_files(html_files, public_domain="https://movx-website.onrender.com"):
    catalog = {}
    total_files = 0
    skipped = 0
    for filepath in sorted(html_files):
        if not os.path.exists(filepath):
            continue
        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
            content = f.read()
        parser = TelegramExportParser()
        parser.feed(content)
        parser.close()
        for msg in parser.messages:
            if not msg["title"] and not msg["text"]:
                continue
            size_bytes = parse_size_to_bytes(msg["status"])
            if size_bytes < 10 * 1024 * 1024 or not is_valid_movie_entry(msg["title"], msg["text"]):
                skipped += 1
                continue
            clean_title, year = clean_movie_info(msg["title"], msg["text"])
            if not clean_title or clean_title == "Unknown Movie":
                skipped += 1
                continue
            total_files += 1
            quality = detect_quality(msg["title"], msg["text"], size_bytes)
            languages = detect_languages(msg["title"], msg["text"])
            size_str = format_size(size_bytes)
            key = f"{normalize_title_key(clean_title)}_{year or 'na'}"
            file_obj = {
                "quality": quality,
                "size": size_str,
                "language": languages,
                "url": f"{public_domain.rstrip('/')}/download/{msg['id']}",
                "message_id": msg["id"],
            }
            if key not in catalog:
                catalog[key] = {
                    "id": msg["id"],
                    "title": clean_title,
                    "title_lower": clean_title.lower(),
                    "title_key": normalize_title_key(clean_title),
                    "year": int(year) if year and year.isdigit() else 2026,
                    "genre": "Action",
                    "genres": ["Action"],
                    "rating": 8.2,
                    "duration": "",
                    "languages": languages,
                    "views": 0,
                    "downloadCount": 0,
                    "trendingRank": 1,
                    "poster": "https://placehold.co/400x600/161c2c/ffffff?text=" + re.sub(r"\s+", "+", clean_title),
                    "backdrop": "https://images.unsplash.com/photo-1534447677768-be436bb09401?auto=format&fit=crop&w=1400&q=80",
                    "director": "",
                    "cast": "",
                    "synopsis": f"Stream or download {clean_title} ({year or 2026}) in HD.",
                    "files": [file_obj],
                }
            else:
                catalog[key]["files"] = dedupe_files_list(catalog[key]["files"] + [file_obj])
                catalog[key]["id"] = max(catalog[key]["id"], msg["id"])
    return sorted(catalog.values(), key=lambda m: m["id"], reverse=True), total_files, skipped


if __name__ == "__main__":
    patterns = sys.argv[1:] if len(sys.argv) > 1 else ["messages*.html"]
    matched_files = []
    for p in patterns:
        matched_files.extend(glob.glob(p))
    if not matched_files:
        print("Place messages*.html in this folder and run: python name_cleaner.py messages*.html")
        sys.exit(0)
    movies, file_count, skip_count = clean_exported_html_files(matched_files)
    with open("cleaned_movies_catalog.json", "w", encoding="utf-8") as f:
        json.dump(movies, f, indent=2, ensure_ascii=False)
    print(f"Unique Clean Movies: {len(movies)} | Files: {file_count} | Skipped: {skip_count}")
