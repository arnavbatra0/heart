# heart

Recordings of the essays on [Briefly, Arnav](https://brieflyarnav.in), for the blog's Listen button.

About twice an hour, `record.py` looks at the blog's feed. If an essay is new or has been edited, it is read aloud and saved in `audio/`. If an essay is taken off the blog, its recording is removed.

- **Voice:** "Heart" from [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) (Apache 2.0), run with [kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx). It is a computer voice, not a person.
- **Record now:** Actions, "Record new essays", "Run workflow".
- **Names said wrongly:** add them to `SOUNDS` in `record.py`.
- **Hindi in English letters:** add the line and its Hindi spelling to `HINDI` in `record.py`, so it is pronounced properly.

The essays and their recordings are © Arnav Batra.
