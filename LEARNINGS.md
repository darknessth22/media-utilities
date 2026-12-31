# Videl — Learnings & Decisions

Hard-won facts that are **not obvious from the code**. Read the section for the area you are touching before changing it.
Related documents: [ARCHITECTURE.md](ARCHITECTURE.md) covers how Videl works, and [WORKFLOW.md](WORKFLOW.md) covers how changes ship.

**Keeping it current:** when a bug teaches something a future change could trip over, or a decision is made with a reason, add one bullet in the right section, in the same commit. Overwrite a bullet when it stops being true, rather than appending a contradiction.

---

## Decisions (and why)

- **All features free, no licence or trial.** Removed 2026-05-10 (`core/license.py`, pro gate, keygen tools). Don't reintroduce gating unless asked.
- **Bug reports go through a Cloudflare Worker relay** (`tools/bug_relay/`, 2026-11-16). The SendGrid key used to be baked into every installer and APK, where anyone could extract it. The relay holds all delivery keys as Worker secrets, only reaches the support inbox (the reporter goes in Reply-To, because sending them a copy would make it an open relay), and rate-limits by IP. Never put a mail-service or any other third-party key back into the app or the build.
- **Delivery is Resend email, not SendGrid.** SendGrid ended its free plan: the account shows type `free` with a daily allowance of 0 (`/v3/user/credits` total 0 since 2026-06-01), so every send fails with 401 "Maximum credits exceeded". The bug reporter had been silently broken for all users since about June 2026. Resend's free tier sends only to the account owner's address when there's no domain, which suits a support inbox. Cloudflare's own email sending needs a domain on the account, and there isn't one.
- **Installer and update signing kept** (Ed25519). Public key in `core/_signing.py`, private key in CI secret `VIDEL_PRIV_KEY_PEM`. Protects against a compromised release pipeline.
- **Delta updates** use content-addressed blobs sharded across 16 rolling releases `files-store-0..f` (GitHub caps a release at 1000 assets; a build has ~2400 blobs). The shard releases are `--prerelease --latest=false`. 0-byte files get no blob (GitHub rejects empty assets). The apply step uses robocopy merge, **never `/MIR`**, and relaunches via `explorer.exe` to drop elevation. Linux stays a full AppImage download.
- **yt-dlp updates independently of Videl.** It's installed to `%LOCALAPPDATA%/Videl/ytdlp` from the **GitHub master tarball** with `--force-reinstall` (PyPI stable lags extractor fixes by weeks), plus `curl_cffi`. `activate_user_ytdlp()` must run before any `import yt_dlp`.
- **Transcript = upstream whisper.cpp prebuilt binaries** from `ggml-org/whisper.cpp` releases. Rejected: `pywhispercpp` (CPU-only wheels) and `faster-whisper` (the user's call). Asset names change between releases, so verify them through the GitHub API when bumping `_WHISPER_VERSION`.
- **Photo Restore heal = Microsoft BOPB via `zeroscratches`.** Five heuristic OpenCV attempts hit the same ceiling. Colorize = DDColor ONNX (Natural/Vivid). Faces = CodeFormer. Upscaling is deliberately left to the Upscaler tab.
- **Markdown is write-only** (an output format plus a live viewer through Qt `setMarkdown`). MD→DOCX/PDF/PPTX was built and rejected.
- **Browser bridge accepts unauthenticated loopback POSTs.** A token was added once and reverted by the user, because the extension expects plain POST. Don't re-add one without asking.
- **Settings folder on Windows/macOS stays `media-utilities`** (`core/settings.py`). Renaming it breaks existing installs. Linux uses `Videl`.

## Removed or rejected — don't rebuild from old notes

- 2D-to-3D Deconstructor
- Lively video wallpaper
- Cutout tool (the selection belongs inside BG Eraser)
- Markdown as an input format
- OCR text layer in PDF to PPTX
- Licence / trial system
- DeOldify (needs torch < 1.4)

The user preference behind several of these: **enrich the feature that was named; don't spawn a sibling tool.**

## Build & packaging

- Bundled asset paths always go through `core.paths.resource_path(...)`. Never `os.path.dirname(__file__)` + `..`: Windows collapses `..` lexically, but Linux walks real directories, so icons vanish in the AppImage.
- Anything imported at startup must be in **both** `requirements.txt` and `requirements-build.txt`. AI libraries go in `manifests/`, never the app requirements.
- AI components install with `--no-deps`, so **every** transitive dependency must be listed in the manifest (e.g. `codeformer-pip` also needs `lpips` and `gdown`).
- torch lives in `ai_packages/torch_runtime/`. Child scripts must put it on `sys.path` after the component's own directory.
- The gyan.dev FFmpeg zip pinned in `build_config.json` periodically returns 404 (they keep a rolling window). Update all four fields from the `.sha256` sidecar. Don't switch to the floating URL.
- `core/restore.py` ships its child script as a string. A test `ast.parse`s it, because syntax errors there pass every import check.
- `markdown` (PyPI) is only installed transitively. Fine for tests (`importorskip`), never for runtime code.

## Qt / GUI

- **A `QShortcut` never fires while minimised**, in any context. Anything that must work from the tray needs an OS hotkey (`core/hotkey.py`, `RegisterHotKey`).
- `RegisterHotKey` claims a combination **exclusively** across the whole OS. Global = Ctrl+Shift+B, in-app = Ctrl+B. A global hotkey must **not** restore the window.
- **Never `grabMouse()`/`grabKeyboard()` on an overlay.** The grab is system-wide; a missed release froze the whole desktop.
- `showFullScreen()` covers **one** screen. Desktop-wide overlays need `show()` + `setGeometry(union of all screens)`.
- `QKeySequence("NotAKey")` is non-empty. Validate with `Key_unknown` and an empty `toString()`.
- `SettingsSection` emits the **same** `UserSettings` object it holds, so compare derived values, not `old.x == new.x`.
- Create QTimers and state **before** widgets whose constructors emit signals (`setPlainText` emits `textChanged`).
- Wire worker cleanup to `finished`, not `result`/`error`, or an "already running" guard can stick.
- RapidOCR must be **constructed on the GUI thread** (it hangs inside a QThread). Inference from a worker is fine.
- A widget that paints its own colours must also own its background. Sections can implement `apply_theme(dark)`.
- `ColorWheelWidget.set_color()` is deliberately quiet (no signal). Callers trigger `_on_wheel_color_changed()` themselves.
- `QTextDocument.setMarkdown()` silently truncates at an unclosed void HTML tag. Pass the text through `_close_void_html()` first.
- Paint canvases store strokes in **image** coordinates, commit each stroke on release, and keep the width per stroke. Subtractive edits are painted from a **fold** of all strokes, never stroke by stroke.
- `set_image` must be idempotent: sections call it on refresh, and reloading would wipe the selection.

## Tests

- Run `python -m pytest tests`. A bare `pytest` collects the bundled `runtime/`.
- Tests that build a `MainWindow` must **close** it in teardown, or pytest hangs at exit.
- `QT_QPA_PLATFORM=offscreen` doesn't rasterise fonts and returns fake HWNDs. Rendered-text and real-window tests must skip there.
- Scrollbar and range assertions after a single `processEvents()` are racy. Drain the queue, or wait for the async retry (IndexWatcher `_unwatch` retries on a timer).
- Verify generated Markdown by **rendering** it, and generated PPTX by opening it in PowerPoint over COM (the only check that proves there's no repair prompt).

## Media, GPU & AI

- `h264_nvenc` hard-caps at **4096×4096**; use `hevc_nvenc` above that. Pick the encoder from **output** dimensions.
- Real-ESRGAN `tile=0` above ~720p spills into shared memory: 22× slower. Use `auto_tile_size()`. ×2 costs the same GPU time as ×4 (both models are native ×4).
- `detect_hw_encoders()` returns **labels** (`nvidia`/`amd`/`intel`), not encoder names.
- Drain long-running subprocess output with a reader thread + `queue.Queue`, so Cancel responds within 100 ms.
- rembg: always pass an explicit session. The default u2net is the worst. `isnet-general-use` ≈ `birefnet-general-lite` quality at ~6× the speed; `birefnet-dis` fails on people.
- SAM in rembg uses a **fixed 684×1024** preprocessing canvas. Prompt with **interior points** (a shape's centre), never rectangle corners.
- LaMa ONNX (fixed 512×512) for object removal: crop a padded square around the hole, infer, and composite only inside the mask.
- huggingface_hub `WinError 1314` is a **symlink-probe race**, not a permissions problem. Pre-fetch with `max_workers=1`.
- DDColor needs the float-Lab pipeline end to end; mixing in uint8 L gives a cyan cast. Don't `.half()` CodeFormer, because its vendored code forces fp32.

## Documents (PDF → DOCX / MD / PPTX)

- One reader per input format and one builder per output format, with `DocumentBlock` in between. Add formats as serialisers.
- PyMuPDF `get_image_bbox()` needs an entry from `get_images(full=True)`.
- python-pptx: `slide_width` is EMU (`/12700` gives points). Shape proxies are fresh objects, so compare `shape_id`, never `is`.
- Design decks (aspect ≥ 1.4 + full-bleed background) are rendered page-for-slide with text redacted and re-laid as editable boxes, one per **line**. Use `apply_redactions(graphics=0)` and remove outlined glyphs individually, because `graphics=2` eats vector art. Cap renders at the source images' native resolution and use JPEG.
- Arabic text from a PDF comes reversed and in presentation forms: NFKC, then reverse, then set `rtl=1`. Pin overlay text to Calibri.
- Before calling something "unremovable / baked in", **render it and look at it** at high zoom. Twice it turned out to be our own leftovers or a drop shadow.

## Web app

- **Browsers other than Safari can't decode HEIC**, so `createImageBitmap` fails on iPhone photos. `loadBitmap` falls back to libheif-js (`web/vendor/libheif/libheif-1.23.7.mjs`, the 2 MB single-file bundle with the wasm inlined, LGPL-3.0, loaded only when a HEIC arrives). Windows often gives HEIC files an empty `file.type`, so inputs accept `.heic,.heif` by name and the check matches the extension too.
- A `url()` inside a CSS custom property resolves against the **stylesheet that uses it**, not the page. Icons set as `--src: url(assets/...)` from JS loaded `css/assets/...` and 404'd. Build an absolute URL with `new URL(path, document.baseURI)`.
- ffmpeg.wasm's wrapper starts its worker with `new Worker(new URL("./worker.js", import.meta.url))`, so the wrapper must be served from your own origin (`web/vendor/ffmpeg/`). The core (`ffmpeg-core.js` and `.wasm`) can come from a CDN through blob URLs. The 31 MB wasm is also over the 25 MiB per-file asset limit, so it can't be self-hosted on Cloudflare anyway.
- Hash navigation goes through `document.startViewTransition`, which applies the DOM update a moment later. A test that changes the hash and waits for `.ws` can grab the **previous** tool's page. Load each test case fresh.
- The user wants the layout to **use the window**, not a fixed centred column: fluid width (max 2400px) and `auto-fill` grids. Animations must replay every time a page is shown, not only on a full reload.
- Use the **real logo image** (`web/assets/videl-logo.png`) for the brand mark. The user rejected a hand-drawn SVG approximation of the ribbon. Progress is shown by clipping the logo (`clip-path` driven by `--p`), not by redrawing it.
- Never put `filter: drop-shadow` on an element that also has a `clip-path`: the glow is clipped at the element's box and shows as a dark rectangle. Put the filter on a wrapper.
- The web app's background follows the desktop site (gh-pages): drifting blue and violet glows plus a masked grid. The glows are radial gradients moved with `transform`, not `filter: blur`, to keep paint cost low.
- Phones: nothing may scroll sideways or be cut off. The category tabs and the step pills **wrap** below 640px (no hidden horizontal scroll), so the sliding tab highlight moves on both axes (`offsetLeft` and `offsetTop`). On touch screens (`pointer: coarse`) every tap target is at least 44px.
- With `wrangler.jsonc` at the repo root, `npx wrangler deploy` run from `tools/bug_relay/` still deployed the **website**, not the relay. Always deploy the relay with `-c tools/bug_relay/wrangler.toml`.
- The Resend API key is **send-only**: it can't list templates or read sent emails, so a template send can only be verified through the relay's log (`wrangler tail videl-bug-relay`) or the inbox. Resend's triple-brace variables look unescaped, so the relay escapes reporter text itself. If the inbox ever shows `&lt;` literally, Resend escapes too; drop `escapeHtml` in `worker.js`.
- A Gmail **Reply** never carries the original's attachments (only Forward does), so a screenshot sent only as an attachment never reached the reporter. The relay embeds it in the email body instead (`content_id` attachment, `<img src="cid:screenshot">` inside the `SCREENSHOT` variable). BMP stays a plain attachment because mail clients don't show it inline.
- **WhatsApp Desktop/Web sends a GIF file from the computer as a still image.** Not a Videl bug: the site's GIF was checked (72 frames, infinite loop, NETSCAPE2.0 block present) and plays as a GIF when sent from the phone. WhatsApp itself flattens GIFs uploaded from a computer. Workarounds: send from the phone, or attach it as a Document.
- `wrangler pages project create` now deploys to **Workers static assets** and writes a `wrangler.jsonc` named after the folder. Rename it to the real project (`videl-web`), or the next `wrangler deploy` creates a second site.

- **An SVG icon file needs `xmlns="http://www.w3.org/2000/svg"`** to show on the site (the icons are CSS masks loaded by URL). Qt on the desktop draws it without, so icons copied from `assets/icons/` may need it added.
- **Collage (web)**: `runFFmpeg` takes `args` as a function of FFmpeg's reading of the inputs (it runs `-i` on every input first), because the browser can't tell whether a video has sound and mapping a missing audio stream fails. Photos go to FFmpeg as upright PNGs drawn from `createImageBitmap`, which applies the EXIF turn that FFmpeg ignores. The editor (`js/tools/collage.js`) lives for the whole page, so files keep their place and crop when more are added. Its Pro-only settings (1080p, more than 4 items, 3x3) are checked by `tool.proCheck`, which the workspace runs before `allowJob`, so a refused export never uses a free job; free exports get `assets/collage-mark.png`.
- **QR (web)**: `qrcode-generator` turns each character into one byte (Latin-1) by default, which breaks Arabic. `qr.js` replaces `qrcode.stringToBytes` with `TextEncoder` (UTF-8); phone scanners and OpenCV read it. Module edges are `Math.round(i * size / total)`, so every export has exactly two colours without a logo, at any size. OpenCV's `QRCodeDetector` can miss a valid 2048 px code; test-decode a downscaled copy.
- **Drag to reorder (web grid)**: listen for `pointermove`/`pointerup` on the document, not the tile. Moving the dragged tile in the DOM (`before`/`after`) drops its pointer capture, so tile listeners stop getting events and the drag hangs. The HTML5 drag API is not used because it does not fire for touch on phones. Touch drags start after a 200 ms hold, and a non-passive `touchmove` listener calls `preventDefault` only while dragging, so the page still scrolls on a quick swipe.
- A grid item with `aspect-ratio` has no definite height, so an `<img>` inside at `height: 100%` keeps its own shape and gets cropped. Position the image absolutely (`inset: 0`) with `object-fit: contain`.
- `el.replaceChildren(...)` does not flatten nested arrays (it prints them as `[object HTMLParagraphElement]`); only `h()` flattens its children, and only one level deep: build pairs with `flatMap`, not `map` returning arrays.
- **zxing-wasm** fetches its .wasm from jsDelivr unless `prepareZXingModule({ overrides: { locateFile } })` points it elsewhere. Its ES reader build is two files (`reader/index.js` imports `../share.js`), so the vendored copy renames that import. Pass it `ImageData` from a canvas rather than the file: its built-in image decoder doesn't read WebP or HEIC, while `loadBitmap` does. Cloudflare static assets and Python's `http.server` both send `.wasm` as `application/wasm`, so streaming compile works.
- **QR rounded dots**: circles of exactly one module still decode with zxing-cpp at error level Q (and H with the logo), including a 600-character payload. Keep the finder patterns square.
- **QR logo without a square (spec v3)**: the modules under the logo come from its alpha channel, drawn on a canvas at 8 px a module (`logoMask`, cached per logo and module count). One pixel a module misses thin parts of the ribbon. A module is left out when its cell, grown by half a module, holds a pixel with alpha > 32; that half module keeps a clear gap around the outline. Codes still decode at H with square or rounded dots and gradients, 512 to 2048 px.
- **QR gradients**: a canvas gradient as `fillStyle` on whole-pixel `fillRect`s keeps the square modules pixel-exact; only the colour varies (about 370 colours at 2048 px, no visible banding). The SVG uses `gradientUnits="userSpaceOnUse"` in module units, so its geometry matches the PNG exactly. A colour input's `input` event fires while the picker is dragged; `change` fires only when it closes.

## Background remover (web)

- ISNet int8 (46 MB) matches the desktop fp32 model at IoU 0.995-1.0, and fp16 (88 MB) at 1.0. int8 is the default: half the download for no visible difference. The browser pipeline matched the Python reference at IoU 0.9994.
- Run it on **multi-threaded WASM, not WebGPU**. The dynamic-int8 ops aren't supported on WebGPU, which measured no faster. Threads need cross-origin isolation: single-threaded was 7.5 s per image, 4 threads 2.0 s.
- Use COEP `credentialless`, not `require-corp`. It keeps Google Fonts and the jsDelivr FFmpeg core loading without CORP headers. Safari ignores it and simply runs single-threaded.
- Cloudflare static assets are capped at 25 MiB per file, so the model ships as `isnet-q8.part0` + `part1` and is joined in the browser. R2 wasn't needed (it isn't enabled on the account yet).
- ONNX Runtime prints "Removing initializer" warnings for this model. Silence them with session option `logSeverityLevel: 3`; `env.logLevel` alone doesn't cover session creation.

## Platform & integrations

- Windows Search over ADO (`Search.CollatorDSO`) has no parameter binding (escape terms inline) and no `COUNT(*)`. It covers only indexed drives, usually just C:.
- Deleted folders still being watched sit in a "delete pending" state: `isdir()` returns True while listing them fails. IndexWatcher probes with `scandir`.
- Folder Rules deletes go through `SHFileOperationW` to the Recycle Bin. EXIF stripping writes to a temp file and swaps, so a failed save never truncates the original.
- The Workers rate-limit binding is approximate: per data centre and eventually consistent. A 20-request burst against a 5-per-minute limit got about 1 in 4 blocked after roughly 10 requests. Treat it as a damper, not a hard cap. Resend's free tier (100 emails a day) is the real ceiling.
- The Resend key is send-only on purpose, so delivery status can't be read back through the API. Check the inbox.
- Spotify: scrape the public embed page's `__NEXT_DATA__`, then search YouTube. No API key is used.
- Writing non-ASCII into locale JSON through a shell heredoc corrupts it (the console is cp1252). Use `\u` escapes, and verify by codepoint.
