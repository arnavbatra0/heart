"""Reads the essays of brieflyarnav.in aloud, in one voice ("Heart", from Kokoro), for the blog's Listen button.

python record.py            record every essay that is new or whose text has changed
python record.py --check    only say what would be recorded
"""
import hashlib, html, json, pathlib, re, subprocess, sys, urllib.error, urllib.request

SITE = "https://brieflyarnav.in"
VOICE = "af_heart"
HERE = pathlib.Path(__file__).resolve().parent
AUDIO, INDEX, MODELS = HERE / "audio", HERE / "index.json", HERE / "models"

# Hindi written in English letters, and the same words in Hindi script so they are pronounced properly.
HINDI = {
    "OYE! LADKE! Tujhe pta nhi h iss kutte ko market mein leke nhi ghum skta tu?": "ओए! लड़के! तुझे पता नहीं है, इस कुत्ते को मार्केट में लेके नहीं घूम सकता तू?",
    "Tujhe Supreme Court ki guidelines ka nhi pta?!": "तुझे सुप्रीम कोर्ट की गाइडलाइन्स का नहीं पता?",
    "Vapis bulao uss batameez ko, Mai dikhati hun isse guidelines saari.": "वापस बुलाओ उस बदतमीज़ को, मैं दिखाती हूँ इसे गाइडलाइन्स सारी।",
}

# Indian names the voice gets wrong: how it says them by itself (the stress moves about), and how they should sound.
SOUNDS = {
    "Activa": (r"[ˈˌ]?ækt[ˈˌ]?[ɪᵻ]v[əɐɚ]", "ɐktˈiːvə"),  # ak-TEE-va
    "Chetak": (r"tʃ[ˈˌ]?ɛ[ɾt][ˈˌ]?æk", "tʃˈeɪtək"),  # CHAY-tuk
}


def fingerprint(texts):
    """Changes when the words, the voice or a pronunciation used in this essay changes."""
    used = [f"{word}={right}" for word, (_, right) in SOUNDS.items() if word in " ".join(texts)]
    return hashlib.sha256("\n".join([VOICE, *HINDI.values(), *used, *texts]).encode()).hexdigest()[:16]


def say(kokoro, part):
    """Read one piece of text, in Hindi or with corrected names where needed."""
    if part in HINDI:
        return kokoro.create(HINDI[part], voice=VOICE, speed=0.95, lang="hi")
    names = [name for name in SOUNDS if name in part]
    if not names:
        return kokoro.create(part, voice=VOICE, speed=0.95, lang="en-us")
    sounds = kokoro.tokenizer.phonemize(part, "en-us")
    for name in names:
        wrong, right = SOUNDS[name]
        sounds, fixed = re.subn(wrong, right, sounds)
        if fixed != part.count(name):
            raise SystemExit(f"could not correct how {name} is said in: {part[:60]}")
    return kokoro.create(sounds, voice=VOICE, speed=0.95, is_phonemes=True)


def get(url):
    request = urllib.request.Request(url, headers={"User-Agent": "essay-recorder"})
    with urllib.request.urlopen(request, timeout=30) as reply:
        return reply.read().decode("utf-8")


def paragraphs(item):
    """The words to read: the title, then each paragraph, heading and list item."""
    blocks = re.findall(r"<(p|h[2-6]|li|blockquote)\b[^>]*>(.*?)</\1>", item["content_html"], re.S)
    # Some essays are one long block with empty lines in it, so an empty line starts a new paragraph too.
    pieces = [piece for _, text in blocks for piece in re.split(r"(?:<br\s*/?>\s*(?:&nbsp;\s*)*){2,}", text)]
    texts = [item["title"].strip()] + [
        re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>", " ", piece)))).strip()
        for piece in pieces
    ]
    if texts[0][-1:] not in ".?!":
        texts[0] += "."
    return [text for text in texts if re.search(r"\w", text)]


def record(slug, texts):
    import numpy as np
    from kokoro_onnx import Kokoro

    kokoro = Kokoro(str(MODELS / "kokoro-v1.0.int8.onnx"), str(MODELS / "voices-v1.0.bin"))
    split = "(" + "|".join(map(re.escape, HINDI)) + ")"
    sound, rate = [], 24000
    for text in texts:
        for part in re.split(split, text):
            part = part.strip()
            if not re.search(r"\w", part):
                continue
            samples, rate = say(kokoro, part)
            sound += [samples, np.zeros(int(rate * 0.15), "float32")]
        sound.append(np.zeros(int(rate * 0.45), "float32"))
    sound = np.concatenate(sound)

    # Never save an empty or cut-off recording: people read aloud at roughly 2 to 4 words a second.
    seconds, words = len(sound) / rate, len(" ".join(texts).split())
    if not words / 5 < seconds < words or float(abs(sound).max()) < 0.1:
        raise SystemExit(f"{slug}: the recording looks wrong ({seconds:.0f} seconds for {words} words), so it was not saved")
    part_file = AUDIO / f"{slug}.part.mp3"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(rate), "-ac", "1", "-i", "-",
         "-af", "loudnorm=I=-18:TP=-2", "-ar", "24000", "-b:a", "48k", str(part_file)],
        input=sound.astype("<f4").tobytes(), check=True)
    part_file.replace(AUDIO / f"{slug}.mp3")
    return round(seconds)


def gone(slug):
    try:
        get(f"{SITE}/{slug}/")
        return False
    except urllib.error.HTTPError as error:
        return error.code in (404, 410)


def main():
    check = "--check" in sys.argv
    index = json.loads(INDEX.read_text(encoding="utf-8")) if INDEX.exists() else {}
    items = json.loads(get(f"{SITE}/feed.json"))["items"]
    seen = set()
    for item in items:
        slug = item["url"].rstrip("/").rsplit("/", 1)[-1]
        if not re.fullmatch(r"[a-z0-9-]+", slug):
            print("skipped an unusual address:", item["url"])
            continue
        seen.add(slug)
        texts = paragraphs(item)
        mark = fingerprint(texts)
        if index.get(slug, {}).get("text") == mark and (AUDIO / f"{slug}.mp3").exists():
            print("up to date:", slug)
        elif check:
            print("would record:", slug, mark)
        else:
            index[slug] = {"text": mark, "seconds": record(slug, texts)}
            INDEX.write_text(json.dumps(index, indent=1, sort_keys=True) + "\n", encoding="utf-8")
            print("recorded:", slug, index[slug]["seconds"], "seconds")
    # An essay taken off the blog loses its recording too. (The feed lists only the newest ten, so ask the blog itself.)
    for slug in sorted(set(index) - seen):
        if gone(slug) and not check:
            (AUDIO / f"{slug}.mp3").unlink(missing_ok=True)
            del index[slug]
            INDEX.write_text(json.dumps(index, indent=1, sort_keys=True) + "\n", encoding="utf-8")
            print("removed:", slug)


main()
