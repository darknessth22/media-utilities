"""Tutorial / How to Use section — scrollable guide for all app features."""
from __future__ import annotations

from core.i18n import I18n, tr

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QScrollArea, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QFrame, QDialog, QPushButton,
)

_TUTORIAL_DATA_EN = [
    {
        "emoji": "⬇",
        "title": "Media Download",
        "description": (
            "Download videos, audio, or playlist items from YouTube, TikTok, Instagram, "
            "Facebook, Twitter, LinkedIn, Pinterest, Spotify, and more."
        ),
        "steps": [
            "Paste a URL into the source field. Ctrl+V works anywhere on the window.",
            "Pick Video or Audio.",
            "Choose format and quality.",
            "For a playlist: click Load Playlist, then check the videos you want.",
            "Click Download. Files save to the output folder.",
        ],
        "tips": [
            "Spotify links auto-match to YouTube — no API key needed.",
            "Instagram and TikTok need a cookies file. Set it up in Settings → Cookies.",
            "A Pinterest pin downloads its video; a pin that is only a picture is saved as the full-size image.",
            "Settings → Downloads sets the file name ({title}, {channel}, {date}, {id}) and can skip YouTube sponsor segments.",
            "Save your settings as a Preset to reuse them in one click.",
        ],
    },
    {
        "emoji": "⇄",
        "title": "Convert Media",
        "description": (
            "Convert images, videos, and audio between formats. One file or a whole batch."
        ),
        "steps": [
            "Open the Convert or Batch Convert tab.",
            "Click Browse and pick your file(s).",
            "Choose the target format.",
            "Click Convert.",
        ],
        "tips": [
            "Drag files onto the window to load them instantly.",
            "Batch Convert is faster than converting files one at a time.",
            "Customize output filenames in Settings → Output Naming.",
            "Every batch list has List and Grid views: Grid shows a small preview of each file. Drag files to set the order, and use Replace to swap one file for another in the same place.",
        ],
    },
    {
        "emoji": "✂",
        "title": "Trim Media",
        "description": (
            "Cut, delete, or insert segments in videos and audio."
        ),
        "steps": [
            "Click Browse to load a file. The preview loads automatically.",
            "Use the preview to find timestamps. Click ⛶ for fullscreen.",
            "Trim — keep one segment between Start and End.",
            "Ripple Delete — remove segments and join the rest. Add as many as you need.",
            "Insert Clip — place another video at any point inside the source.",
            "Click the action button to render.",
        ],
        "tips": [
            "Ripple Delete finishes in seconds — no re-encoding.",
            "Insert Clip only re-encodes the inserted clip, not the whole video.",
            "In fullscreen, the Set buttons write straight into the active row.",
        ],
    },
    {
        "emoji": "📄",
        "title": "Document Convert",
        "description": (
            "Convert between PDF, DOCX, PPTX and Markdown, view and edit Markdown live, build PDFs from images, or extract PDF pages as images."
        ),
        "steps": [
            "Pick the target format: PDF, DOCX, PPTX, or MD.",
            "Click Browse and select your file(s).",
            "Click Convert.",
        ],
        "tips": [
            "DOCX → PDF on Linux needs LibreOffice installed.",
            "Images → PDF accepts JPG, PNG, WEBP, and BMP.",
            "MD (Markdown) works from both PDF and DOCX. DOCX → MD is exact because "
            "Word records headings, lists and tables itself; PDF → MD has to infer "
            "them from layout, so check heading levels and lists afterwards.",
            "Pictures are kept: Markdown writes them to a folder beside the .md and "
            "links them, PowerPoint gives each one its own slide, and a caption right "
            "after a figure stays with it. Charts drawn as vector art are captured as "
            "a single picture. A scanned PDF page is reported as a warning.",
            "PowerPoint (PPTX) is text-only: each slide title becomes a heading, body "
            "text becomes bullets that keep their indent level, and tables are kept. "
            "Pictures, charts and SmartArt are skipped. PPTX converts to MD or DOCX.",
            "Converting TO PowerPoint rebuilds real slides rather than pasting pages "
            "as images: each heading starts a slide and becomes its title, long "
            "sections continue on a \"(cont.)\" slide instead of running off the "
            "bottom, and a long table is split across slides with its header repeated.",
            "A designed deck (wide pages with a full-page background and text over "
            "it) is converted page-for-slide instead, keeping the original layout "
            "exactly — and the text is still editable: it is lifted off the "
            "background and placed as real text boxes at the same spots, so you "
            "can retype a headline without losing the design.",
            "The Markdown Viewer sub-tab shows the source on the left and a live "
            "preview on the right, updating as you type. Open an existing .md, edit it, "
            "and Save — while that tab is open the Convert button saves instead.",
            "The source pane has syntax highlighting, line numbers and a current-line "
            "highlight. Both panes scroll together so the preview follows what you are "
            "editing — untick Sync scroll to move them independently, or tick Wrap lines "
            "for long paragraphs.",
        ],
    },
    {
        "emoji": "🎞",
        "title": "GIF Creator",
        "description": (
            "Turn any video segment into a high-quality animated GIF."
        ),
        "steps": [
            "Click Browse and pick a video.",
            "Set Start Time and Duration in seconds.",
            "Set Width — height auto-calculates.",
            "Set FPS (10–15 is standard, 24+ for smoother motion).",
            "Click Create GIF.",
        ],
        "tips": [
            "Keep duration under 10 seconds for a manageable file size.",
            "Lower FPS and smaller width = smaller file.",
        ],
    },
    {
        "emoji": "🗜",
        "title": "Compress Media",
        "description": (
            "Shrink images and videos. The app detects the file type automatically."
        ),
        "steps": [
            "Click Browse and pick a file.",
            "Image — set Quality (1–100). Optional: Max Dimension to downscale.",
            "Video — set CRF (lower = better quality, larger file). Pick a Preset.",
            "Click Compress.",
        ],
        "tips": [
            "Image quality 80–90 looks identical to the original.",
            "Video CRF 28 is a balanced default; use 23 for higher quality.",
        ],
    },
    {
        "emoji": "✂",
        "title": "Transform Media",
        "description": (
            "Resize, crop, rotate, or flip videos and images. Live preview before rendering."
        ),
        "steps": [
            "Click Browse and pick a video or image.",
            "Pick a sub-tab: Resize, Crop, or Rotate / Flip.",
            "Resize — choose a preset (4K, 1080p, TikTok…) or type Width × Height.",
            "Crop — pick an aspect ratio preset, or type Width, Height, X, Y manually.",
            "Rotate / Flip — click any button to add to the chain. Reset clears it.",
            "Click Apply.",
        ],
        "tips": [
            "Crop coordinates are in source pixels. Out-of-range values clamp automatically.",
            "Lock AR only constrains manual edits — presets override both fields.",
            "Output suffix shows the operation: _resized, _cropped, _transformed.",
        ],
    },
    {
        "emoji": "♫",
        "title": "Audio Mux",
        "description": (
            "Three audio operations on video files. Video stream stays untouched."
        ),
        "steps": [
            "Pick a sub-tab: Mute Video, Replace Audio, or Add Audio.",
            "Mute Video — strips the audio track entirely.",
            "Replace Audio — swaps the audio with a new file (MP3, WAV, AAC, FLAC, OGG, M4A, OPUS).",
            "Add Audio — mixes a new track on top of the original. Slider sets volume (0–200%).",
            "Click Apply.",
        ],
        "tips": [
            "Video stream is copied losslessly — fast.",
            "Final audio encodes to AAC 192 kbps.",
            "Audio longer than the video is trimmed to match.",
        ],
    },
    {
        "emoji": "⊞",
        "title": "Merge Videos",
        "description": (
            "Join multiple videos into one in the order you set."
        ),
        "steps": [
            "Click Add Files… and pick two or more videos.",
            "Reorder files by drag (in the list or the grid) or the ▲ / ▼ buttons. Replace swaps the selected file for another.",
            "Set the output filename (defaults to merged.mp4).",
            "Click Merge.",
        ],
        "tips": [
            "Same codec + resolution = near-instant merge with no quality loss.",
            "Mismatched videos auto-re-encode to match the first file.",
            "Every batch list has List and Grid views: Grid shows a small preview of each file. Drag files to set the order, and use Replace to swap one file for another in the same place.",
        ],
    },
    {
        "emoji": "▦",
        "title": "Collage",
        "description": (
            "Put photos and videos together on one canvas, for Reels, posts or YouTube."
        ),
        "steps": [
            "Click Add photos or videos, or drop them on the canvas.",
            "Pick a canvas shape (Instagram post, portrait, Reels, YouTube) and a background colour.",
            "Click a layout to fill its cells in order, or place items yourself.",
            "Double-click an item to choose which part of it shows: drag the picture, scroll to zoom.",
            "Drag to move, pull a corner to resize or a side to change the shape, and set the angle of the selected item.",
            "Choose the length and the sound, then click Export.",
        ],
        "tips": [
            "Only photos? The collage is saved as a PNG or JPG image.",
            "Anything outside the canvas is cut off in the export.",
            "Loop shorter videos so every cell keeps moving until the end.",
            "Set Videos to One after another to play them in turn, each with its own sound, instead of all at once.",
            "Press Play under the canvas to watch the videos move in place before you export.",
            "Select an item and click Replace to put another photo or video in the same box.",
        ],
    },
    {
        "emoji": "🔏",
        "title": "Watermark",
        "description": (
            "Stamp a logo or text onto videos and images. Single file or whole folder."
        ),
        "steps": [
            "Click Add Files… or Add Folder… to queue items.",
            "Pick watermark type: Logo or Text.",
            "Logo — browse a PNG. Set Position, Scale, and Opacity.",
            "Text — type your text. Set Position, Font Size, Color, and Opacity.",
            "For video output: set Quality (CRF), Preset, and Hardware Acceleration.",
            "Click Apply Watermark (or Ctrl+Enter).",
        ],
        "tips": [
            "PNG logos with transparent background give the cleanest result.",
            "GPU acceleration (NVIDIA / AMD / Intel) is 5–10× faster than CPU.",
            "Encode settings only apply to video — images stamp without re-encoding.",
            "Every batch list has List and Grid views: Grid shows a small preview of each file. Drag files to set the order, and use Replace to swap one file for another in the same place.",
        ],
    },
    {
        "emoji": "📸",
        "title": "Frame Grabber",
        "description": (
            "Export one video frame as a high-resolution PNG or 16-bit TIFF."
        ),
        "steps": [
            "Click Browse and pick a video.",
            "Scrub the preview to the moment you want, then click Use this frame.",
            "Or type the timestamp directly (HH:MM:SS or HH:MM:SS.mmm).",
            "Pick output format: PNG or 16-bit TIFF.",
            "Click Grab Frame (or Ctrl+Enter).",
        ],
        "tips": [
            "Use TIFF when you need higher bit depth than PNG.",
            "Frame timing accuracy depends on the source codec.",
        ],
    },
    {
        "emoji": "🎨",
        "title": "Hex Palette",
        "description": (
            "Extract a colour palette from any image or video, or pick colours from a wheel."
        ),
        "steps": [
            "Switch sub-tabs: Extract Palette or Color Wheel.",
            "Extract Palette — browse an image or video.",
            "For video: scrub and pick Use this frame, or sample the Whole video.",
            "Set how many colours (2–128), then click Extract.",
            "Click any swatch to copy its hex. Copy all = whole palette to clipboard.",
            "Color Wheel — drag on the wheel or type a #RRGGBB code, then Copy hex.",
        ],
        "tips": [
            "Analysis uses FFmpeg — best for dominant colours.",
            "If swatches stay empty, install Pillow (see the on-screen note).",
        ],
    },
    {
        "emoji": "🎤",
        "title": "Vocal Isolator",
        "description": (
            "Split any song or video into Vocals + Accompaniment using AI. Offline after first install."
        ),
        "steps": [
            "First time: click Install Model in the banner. Confirm the size and target folder.",
            "Wait for install — pip output streams in the log. Feature unlocks when done.",
            "Click Browse and pick an audio or video file.",
            "Check the Processing Device badge: GPU runs in seconds, CPU takes minutes.",
            "Click Isolate Vocals (or Ctrl+Enter).",
            "Result card shows vocals.wav and no_vocals.wav.",
        ],
        "tips": [
            "First run downloads the AI model (~300 MB). Later runs are offline.",
            "Outputs are always 44.1 kHz WAV regardless of input format.",
            "On NVIDIA GPUs, the CUDA build is selected automatically.",
            "Supported NVIDIA GPUs (CUDA build): RTX 20/30/40/50 series, V100, A100, H100, and any card with compute capability 7.0 or higher (Volta, Turing, Ampere, Ada, Hopper, Blackwell).",
            "Unsupported NVIDIA GPUs (will use CPU): Maxwell GTX 750 / 9xx series and Pascal GTX 10xx series. The CUDA option is disabled for these cards because the bundled CUDA 12.8 build does not include kernels for them.",
            "Non-NVIDIA GPUs (AMD, Intel) always use CPU — CUDA is NVIDIA-only.",
        ],
    },
    {
        "emoji": "✨",
        "title": "BG Eraser",
        "description": (
            "Remove the background from a photo using AI. Offline after first install."
        ),
        "steps": [
            "First time: click Install Model in the banner. Confirm size and target folder.",
            "Wait for install. Feature unlocks when done.",
            "Click Browse and pick an image.",
            "Remove Background tab: pick a model, then click Apply.",
            "Erase Object tab: pick brush, lasso, or rectangle and paint over the object "
            "or person you want gone. Let go and paint again to cover more — strokes add "
            "up. Then click Apply.",
            "Zoom with the scroll wheel, pan with middle-drag or Space, rotate with "
            "Ctrl+scroll, and turn on the Magnifier to brush precisely along an edge.",
            "Or tick Smart select, then draw a rough circle or box over an object or "
            "person — its real outline appears in green on the canvas, so you can check "
            "the detection before applying (Undo and mark again if it grabbed the wrong "
            "thing).",
            "If Smart select grabs too much — all three people instead of one — set "
            "Detection sensitivity to Tight. Set it to Loose when it grabs too little, "
            "like a sleeve instead of the whole person.",
            "Tick Erase from selection to switch the brush to negative: the highlight is "
            "removed as you brush instead of added, so you watch the selection shrink "
            "live and can trim an edge by hand. Untick it to go back to adding.",
            "Tick Invert selection to flip which side goes: select the one person you "
            "want to keep, tick Invert, and everything else is removed instead.",
        ],
        "tips": [
            "Balanced (BiRefNet Lite) is the default and keeps hair and thin detail that "
            "the Fast model loses. Each model downloads once on first use.",
            "Strokes accumulate, so build the selection in as many passes as you like. "
            "Undo stroke (or right-click) removes the last one; Clear removes all.",
            "Brush size is remembered per stroke, so changing it does not affect strokes "
            "you already painted.",
            "Erase Object works on any object or person, not just the background. "
            "Everything outside your strokes is left exactly as it was.",
            "Heal method matters: Reconstruct texture (LaMa) rebuilds detail so the fill "
            "blends in even on patterned backgrounds — it downloads once, then works "
            "offline. Fast fill is instant but leaves a visible blur.",
            "Zooming and rotating only change the view; strokes stay exactly where you "
            "painted them.",
            "Smart select saves tracing: a rough mark anywhere on the object is enough, "
            "and each stroke remembers whether it was smart, so you can mix a detected "
            "object with hand-painted touch-ups in one go.",
            "Detection sensitivity changes the selection immediately — no need to redraw "
            "the mark. Tight uses only the exact object you pointed at, which is what "
            "isolates one person from a group that touches or overlaps.",
            "The negative brush is finer than Undo: Undo drops a whole stroke, while "
            "Erase from selection shaves the selection down wherever you paint — and it "
            "updates on the canvas as you drag, so you can see the result before applying.",
            "Healing is best on plain or softly textured areas; over strong detail such as "
            "cables it can smear and may need touch-up.",
            "Output is always PNG with transparency.",
        ],
    },
    {
        "emoji": "🔍",
        "title": "AI Upscaler",
        "description": (
            "Upscale photos 2× or 4× with Real-ESRGAN. Rebuilds edge structure and micro-contrast — far cleaner than bicubic."
        ),
        "steps": [
            "First time: click Install Model in the banner. Pick CPU (~400 MB) or CUDA (~3.7 GB).",
            "Wait for install. Feature unlocks when done.",
            "Click Browse and pick an image.",
            "Pick scale (2× or 4×) and tile size.",
            "Set output path or leave blank for <name>_upscaled_x4.<ext> next to the source.",
            "Click Upscale Image (or Ctrl+Enter).",
        ],
        "tips": [
            "First run downloads the x4plus weights (~64 MB). Later runs are offline.",
            "Tile size controls VRAM use: 256 for 4–8 GB GPUs, 512 for 12 GB+. Smaller = slower but safer.",
            "Use Off only for small images — large images at Off will crash on most GPUs.",
            "On CPU, expect minutes per image. Use GPU for production work.",
            "x2 mode internally runs the x4 model and downscales — quality is the same as x4 then resized.",
        ],
    },
    {
        "emoji": "🧹",
        "title": "Metadata Scrubber",
        "description": (
            "Strip GPS, camera info, timestamps, and other metadata from videos and audio."
        ),
        "steps": [
            "Add files via the button or drag-and-drop.",
            "Click Scrub Metadata (or Ctrl+Enter).",
            "Output saves as <name>_clean.<ext>.",
        ],
        "tips": [
            "No quality loss — files are remuxed without re-encoding.",
            "Useful before sharing files publicly.",
            "Supports MP4, MKV, AVI, MOV, WEBM, FLV, MP3, WAV, AAC, FLAC, OGG, M4A.",
            "Every batch list has List and Grid views: Grid shows a small preview of each file. Drag files to set the order, and use Replace to swap one file for another in the same place.",
        ],
    },
    {
        "emoji": "✂",
        "title": "Auto-Chunker",
        "description": (
            "Split a video or audio into equal parts by duration or target file size."
        ),
        "steps": [
            "Click Browse and pick a file.",
            "Pick split mode: By Duration (minutes) or By Size (MB).",
            "Enter the value.",
            "Click Split (or Ctrl+Enter).",
            "Parts are named <name>_part000.<ext>, _part001, …",
        ],
        "tips": [
            "Stream copy — large files split in seconds with no quality loss.",
            "Size-based splits are approximate — cuts snap to keyframes.",
            "Handy for upload limits (Discord 25 MB, WhatsApp 16 MB).",
        ],
    },
    {
        "emoji": "🕒",
        "title": "History",
        "description": (
            "See all past operations with status, file, and time."
        ),
        "steps": [
            "Click History in the sidebar.",
            "Rows are sorted newest first.",
            "Click a row to see the full file path in the status bar.",
        ],
        "tips": [
            "History persists between app restarts.",
        ],
    },
    {
        "emoji": "⚙",
        "title": "Settings",
        "description": "Theme, output folder, naming, encoding, and more.",
        "steps": [
            "Theme — Auto, Light, or Dark.",
            "Output Folder — default save location for downloads and conversions.",
            "Default Codec — used when no codec is picked during conversion.",
            "Quit on Close — off = window hides to the system tray on close.",
            "Output Naming — pattern for converted files. Use {name}, {ext}, {date}, {datetime}.",
            "Hardware Acceleration — GPU encoder for video. Pick None if encoding fails.",
        ],
        "tips": [
            "Right-click the tray icon to restore or quit from the taskbar.",
            "The ⋯ menu in the title bar switches themes without opening Settings.",
            "Hardware acceleration only helps video — images and audio always run on CPU.",
            "What's new, in Settings or the ⋯ menu, lists every Videl version and what it added.",
        ],
    },
    {
        "emoji": "★",
        "title": "Tips & Power Features",
        "description": "Shortcuts, presets, and other time-savers.",
        "steps": [
            "Drag files onto the window — routed to the right tab automatically.",
            "Notification bell tracks completed and failed operations.",
            "Download queue icon shows active downloads.",
            "Double-click the title bar to maximize.",
            "Right-click the status bar to copy a long error message.",
            "Developer Console — open it any time from the ⋯ title-bar menu, or "
            "when a task fails right-click the status bar / a failed notification "
            "entry → Show Raw Logs. It shows the last 50 lines of the "
            "FFmpeg/Whisper output with a \"Copy Crash Log to Clipboard\" button "
            "for bug reports.",
            "Save Presets in Download / Convert tabs to reuse settings in one click.",
            "Customize output filenames in Settings → Output Naming.",
        ],
        "tips": [],
    },
    {
        "emoji": "⌨",
        "title": "Keyboard Shortcuts",
        "description": "Every shortcut below is a default — change any of them in Settings → Shortcuts.",
        "steps": [
            "Ctrl + Enter — run the current section's action.",
            "Esc — cancel an in-progress operation.",
            "Ctrl + V — paste a URL into Download (when no text field is focused).",
            "Ctrl + K — search Videl's tools.",
            "Ctrl + H — Home dashboard.  Ctrl + T — Tools page.",
            "Ctrl + 1–9 — jump to a tool: 1 Download, 2 Convert, 3 Trim, 4 Document, 5 GIF, 6 Compress, 7 Merge, 8 Transform, 9 History.",
            "Ctrl + Shift + R — Folder Rules.  Ctrl + , — Settings.  F1 — this guide.  Ctrl + Q — quit.",
            "From anywhere, even minimised: Ctrl+Shift+F find files, Ctrl+Shift+T pin window, Ctrl+Shift+X copy screen text, Ctrl+Alt+Z zoom & draw, Ctrl+Shift+B pick a colour.",
        ],
        "tips": [
            "To rebind: Settings → Shortcuts, click a shortcut, press the new keys. Esc cancels, Backspace restores the default.",
            "Two actions can't share a key — Videl warns you instead of letting one silently stop working.",
            "The \"from anywhere\" shortcuts are reserved system-wide while Videl runs. If one clashes with another app, rebind it.",
            "Ctrl+V only intercepts when no text field has focus.",
        ],
    },
    {
        "emoji": "📄",
        "title": "PDF Toolkit",
        "description": (
            "Compress, merge (PDFs and images), split, and extract images from PDFs."
        ),
        "steps": [
            "Pick an operation: Compress, Merge, Split, Extract Images, or OCR.",
            "Compress — pick a level (Strong / Recommended / Light). Click Apply. The result shows the size before and after.",
            "Merge — add 2+ PDFs or images (JPG, PNG, WebP, BMP, TIFF, GIF, HEIC) in any mix. Drag files to reorder, in the list or the grid. Set output path. Click Apply.",
            "Split — All Pages, or Custom Range (e.g. 1-3, 5, 7-9).",
            "Extract Images — Embedded Images, or Pages as JPEG (set DPI).",
            "OCR — pick an engine (RapidOCR or EasyOCR), language, and output mode (Searchable PDF or Text File). First run prompts to install the engine; weights are stored offline.",
        ],
        "tips": [
            "Compress keeps text and drawings sharp and only shrinks the photos inside, like iLovePDF. A PDF that is already compact is kept as it is, never made bigger.",
            "In Merge, each image becomes one page the size of the image.",
            "Every batch list has List and Grid views: Grid shows a small preview of each file. Drag files to set the order, and use Replace to swap one file for another in the same place.",
            "Custom Range accepts comma-separated pages and ranges: '1, 3-5, 8'.",
            "Pages as JPEG at 150 dpi balances quality and size.",
            "OCR — RapidOCR (~120 MB) is the fast pick for English and CJK scripts. For Arabic and 80+ other languages use EasyOCR (~350 MB CPU; uses GPU when available).",
            "Searchable PDF preserves the original page image and adds an invisible text layer — Ctrl+F just works in any reader.",
        ],
    },
    {
        "emoji": "✂️",
        "title": "Jump-Cutter (Auto-Silence Removal)",
        "description": (
            "Detect silent gaps in audio or video and re-encode the file keeping only the loud parts."
        ),
        "steps": [
            "Pick an audio or video file in Jump-Cutter.",
            "Set Silence sensitivity (-20 dB = strict, -40 dB = aggressive).",
            "Set Minimum silence duration — gaps shorter than this are kept.",
            "Optional: Edge padding leaves a margin of silence around each cut so speech does not clip.",
            "Optional: Protected Ranges — preview the file in the inline player, scrub to the moment you want to keep, then click Mark In / Mark Out (or the Set buttons on a row) to capture timestamps. Silence inside any protected range is preserved.",
            "Click Cut Silences. Output is saved as <name>_jumpcut.<ext>.",
        ],
        "tips": [
            "-30 dB and 0.5 s are sane defaults for a podcast or talking-head video.",
            "Increase padding (e.g. 100 ms) if cuts feel abrupt or chop syllables.",
            "Use the player's Mark In / Mark Out buttons while watching to grab protected ranges in seconds.",
            "Add multiple protected ranges with the Add Range button — green bands on the mini-timeline show what will be kept.",
            "Re-encodes with H.264 / AAC for video, native codec for audio.",
        ],
    },
    {
        "emoji": "💬",
        "title": "Subtitles (Burn-In)",
        "description": (
            "Hardcode an SRT/VTT/ASS subtitle file into a video so captions "
            "render on every player. Also: download subtitles directly with the video in the Downloader tab."
        ),
        "steps": [
            "Open the Subtitles tab.",
            "Drag a video into the tab — or pick it via Browse. Sibling .srt files auto-fill.",
            "If the video has embedded sub tracks, pick one and click Use this track.",
            "Set font, size, primary/outline/box colors via the swatch pickers; toggle Bold/Italic.",
            "Adjust the bottom margin to lift captions off the frame edge.",
            "If captions look like ??? boxes, change Encoding (Windows-1256 for Arabic).",
            "Use Time offset to nudge out-of-sync subs (±seconds).",
            "Pick a Preset (Fast / Balanced / High Quality) or fine-tune CRF + Hardware encoder.",
            "Optional: edit Filename template ({name}_subbed by default) and Output folder.",
            "Click Burn Subtitles (Ctrl+Enter). Cancel anytime; progress shows % and ETA.",
            "When done, use Open folder / Play to verify the result.",
        ],
        "tips": [
            "Drag & drop a video or subtitle anywhere on the tab to populate the field.",
            "Background box (BorderStyle=3) works better than thick outline on busy footage.",
            "GPU encoding (NVENC/AMF/QSV) is 5–10× faster than CPU at the same CRF.",
            "Auto-generated YouTube subs require ticking Include auto-generated in the Downloader.",
        ],
    },
    {
        "emoji": "🎙",
        "title": "AI Transcript",
        "description": (
            "Offline speech-to-text via whisper.cpp. Supports English and Arabic, "
            "auto-detect, and an optional translate-to-English mode. Outputs an SRT "
            "subtitle file alongside the source media. Fully local — no cloud."
        ),
        "steps": [
            "Open the Transcript tab.",
            "On first run, click Install Model to fetch the pywhispercpp engine (~80 MB).",
            "Pick a source audio or video file (mp3, wav, mp4, mkv, …).",
            "Choose language: Auto-detect, English, or Arabic.",
            "Click Transcribe (or Ctrl+Enter). First transcribe also downloads the ~500 MB Whisper model.",
            "Output is saved as <input>.<lang>.srt next to the source by default.",
        ],
        "tips": [
            "The Whisper model lives in %LOCALAPPDATA%\\Videl\\whisper_models — delete to free space.",
            "Auto-detect is reliable for clean speech; for noisy clips, pick the language explicitly.",
            "Translate only outputs English — Whisper does not translate between arbitrary pairs.",
            "Generated SRT can be fed straight into the Subtitles tab to burn captions into the video.",
        ],
    },
    {
        "emoji": "🐞",
        "title": "Bug Reporter",
        "description": (
            "Send a detailed bug report to the developer. You control what's included."
        ),
        "steps": [
            "Open Report a Bug from the sidebar.",
            "Pick a Bug Type.",
            "Enter a short Title and detailed Description.",
            "Optional: add a screenshot. Choose Image picks a file; Paste (or Ctrl+V) uses one you just copied with Print Screen or Win+Shift+S.",
            "Optional: enter your email so the developer can reply.",
            "Click Send Report. It goes straight to the Videl team, screenshot included.",
        ],
        "tips": [
            "More detail = faster fix.",
            "Screenshots are usually the most useful piece of info. A very large pasted screenshot is saved as JPEG so it stays under the 5 MB limit.",
            "Email is optional but lets the developer ask follow-up questions.",
        ],
    },
    {
        "emoji": "🌐",
        "title": "Browser Extension",
        "description": (
            "One-click downloads from any website. The Videl browser extension overlays "
            "a small button on every video on the web — click it and Videl pops up with "
            "the URL already filled in."
        ),
        "steps": [
            "Make sure Videl is running.",
            "Open Settings → Browser extension → 'Open extension folder'. Videl reveals the folder in File Explorer.",
            "In Chrome/Edge: open chrome://extensions, toggle Developer mode ON, click 'Load unpacked', and select the folder.",
            "Visit any page with a video. A 'Videl' button appears on the player.",
            "Click it. Videl jumps to the front with the URL pre-loaded in the Downloader tab.",
            "Pick quality, hit Download.",
        ],
        "tips": [
            "Videl listens on 127.0.0.1:17654 — local only, never exposed to the network.",
            "The extension prefers the page URL over the raw <video> source so yt-dlp's site extractors handle YouTube/TikTok/Twitter properly.",
            "Tiny videos (avatars, ad pixels under 160×90) are skipped on purpose.",
            "No extension needed on the Videl website: paste a link on app.videl.app's Downloader page and press Open in Videl.",
        ],
    },
    {
        "emoji": "⬆",
        "title": "Smart Updater",
        "description": (
            "Videl silently checks GitHub for newer releases on launch and "
            "prompts you when one is available."
        ),
        "steps": [
            "On startup a background thread pings the GitHub Releases API (3 s timeout).",
            "If a newer version exists, a dark-mode dialog appears.",
            "Click 'Download Update' to open the storefront in your browser, or 'Skip for Now'.",
        ],
        "tips": [
            "No internet → check fails silently; the app still launches normally.",
            "Because builds are PyInstaller --onefile, updates are full re-downloads (no binary patching).",
        ],
    },
    {
        "emoji": "⌘",
        "title": "Quick Open (Ctrl+K)",
        "description": (
            "Press Ctrl+K anywhere in the app to open the command palette and "
            "fuzzy-search every Videl tool by name."
        ),
        "steps": [
            "Press Ctrl+K — or click the search button at the top of the sidebar.",
            "Type a few letters of any tool: 'comp' finds Compress, 'pdf' finds PDF Toolkit.",
            "Use ↑/↓ to highlight, Enter to open, Esc to close.",
        ],
        "tips": [
            "Tool names + descriptions are both searched, so 'shrink' finds Compress.",
            "Faster than navigating through Home → Tools for tools you already know.",
        ],
    },
    {
        "emoji": "⤓",
        "title": "Drag & Drop on Home",
        "description": (
            "Drop files anywhere on Home and Videl shows every tool that can use them. "
            "Click one and it opens with your files already loaded."
        ),
        "steps": [
            "Open Home (or the Tools page).",
            "Drag one or more files from File Explorer onto the window.",
            "Pick a tool from the list: a video shows the video tools, an image the image tools, a PDF the PDF tools, an .srt file Subtitles, and so on.",
        ],
        "tips": [
            "The banner glows when it accepts the drop.",
            "With several files, only tools that take several files at once are shown.",
            "Inside a tool, a drop still goes straight to that tool.",
        ],
    },
    {
        "emoji": "⊞",
        "title": "Filter Tools by Category",
        "description": (
            "On the Tools page, narrow the grid to the tools you care about with the chip bar."
        ),
        "steps": [
            "Open the Tools page.",
            "Click All / Video / Audio / Image / Document above the grid.",
            "The grid updates instantly; click All to clear the filter.",
        ],
        "tips": [
            "Pair with Ctrl+K — chips reduce the list, palette jumps you in.",
        ],
    },
    {
        "emoji": "🐧",
        "title": "Linux & Cross-Platform",
        "description": (
            "Videl ships for Windows 10+ and Linux x86_64 (Ubuntu 22.04+ / glibc 2.35+). "
            "The Linux build is a single AppImage; settings and AI packages follow XDG."
        ),
        "steps": [
            "Download Videl-x86_64.AppImage from the Releases page.",
            "Install libfuse2 once: sudo apt-get install libfuse2",
            "chmod +x Videl-x86_64.AppImage and double-click to run.",
            "Settings persist under ~/.config/Videl/, AI packages under ~/.local/share/Videl/ai_packages/.",
            "To build from source: bash build_appimage.sh (see specs/001-linux-build/quickstart.md).",
        ],
        "tips": [
            "The updater replaces the AppImage in place and re-launches — keep it in a writable folder.",
            "Supported: Windows 10+ · Linux x86_64 (Ubuntu 22.04+ / glibc 2.35+).",
        ],
    },
    {
        "emoji": "🎨",
        "title": "Image Editor",
        "description": (
            "Fit, flip, filter and color-grade images. Save your favourite recipe as a reusable preset "
            "and apply it to a whole folder in batch mode."
        ),
        "steps": [
            "Pick a single image, or tick 'Batch mode' to queue many.",
            "Set target Width × Height, choose Cover / Fill / Center / Stretch, and pick a background colour for letterboxed modes.",
            "Toggle Flip horizontal / vertical if needed.",
            "Choose a filter preset (Vibrant Contrast, Moon Light, Golden Hour, …) and dial in Strength.",
            "Tick 'Enable color adjustments' to drive brightness / contrast / saturation / hue / shadows / highlights directly.",
            "Use the Enhance card for Photoshop-style fixes: tick 'Auto enhance' for a one-click correction, or set exposure, dehaze, vibrance, clarity, noise reduction and unsharp-mask sharpening.",
            "For local edits, open Local Adjustments (Masks): click 'Add mask' and pick a type — Radial (a rotatable ellipse), Linear gradient, Color range (eyedropper), Luminance range (select by brightness), or Brush (paint freehand on the preview). Place it, then adjust only that area — including clarity, dehaze, sharpen and blur. Use Combine (Subtract / Intersect) to build precise selections from several masks, and tick 'Show mask overlay' to see exactly what each mask selects.",
            "Hit 'Save current as preset…' to keep your recipe; presets live in your user config folder and load instantly.",
            "Click Apply Edits — single mode writes <name>_edited.<ext>; batch mode processes the whole list.",
        ],
        "tips": [
            "The editor is organized into sub-tabs — Transform, Color, Enhance, Masks, Presets, Wallpaper — switch them from the bar at the top. Input, preview and output stay visible on every tab.",
            "The Color tab has a Tone Curve — drag points to reshape highlights/midtones/shadows, click empty space to add a point, double-click to remove one. Every edit is undoable with Ctrl+Z (Ctrl+Y to redo).",
            "Strength slider blends the filter over your manual adjustments — set it to 0% to compare wet/dry.",
            "Center mode does not scale the source — useful for keeping pixel-perfect originals on a padded canvas.",
            "Enhance tips: Vibrance protects skin tones better than Saturation; Clarity adds local-contrast punch; Dehaze rescues flat, hazy shots.",
            "Masks are non-destructive and stack in order — Invert flips a mask, Opacity dials its whole effect up or down, and raising Feather gives a soft, seamless blend.",
            "Saved presets capture every control: fit, flip, enhance, filter, strength, masks, and all adjustment values.",
            "Every batch list has List and Grid views: Grid shows a small preview of each file. Drag files to set the order, and use Replace to swap one file for another in the same place.",
        ],
    },
    {
        "emoji": "🎬",
        "title": "AI Video Upscaler",
        "description": (
            "Upscale video 2× or 4× with Real-ESRGAN. The AI runs on every frame, "
            "so the job is long but fully resumable — stop any time and pick up where you left off."
        ),
        "steps": [
            "First time: click Install Model in the banner (shares the AI Upscaler's model — installing one installs both).",
            "Click Browse and pick a video. A line shows its resolution, frame count and length.",
            "Pick scale — 2× is recommended for video.",
            "Pick a model — Fast (light, best for most video), Quality (heavier, sharper) or High quality (FlashVSR, the most natural detail; needs a 16 GB NVIDIA card).",
            "High quality, first time: click Download under the model list (about 7 GB, one time). If the option is greyed out, the line under it says why.",
            "Set output path or leave blank for <name>_upscaled_x2.mp4 next to the source.",
            "Click Upscale Video (or Ctrl+Enter). Watch the per-frame progress and ETA.",
        ],
        "tips": [
            "Best for short clips. A 1-minute clip is many minutes of GPU work; full movies can take hours.",
            "Progress is saved frame-by-frame. If the app closes or the PC sleeps, run again with the same settings to resume.",
            "A CUDA GPU is essential — CPU upscaling is hours per minute of video.",
            "The pipeline checks free disk space first: extracted frames need temporary room and it will abort early if the drive is too full.",
            "It is a per-frame model, so noisy live-action footage may shimmer slightly. Clean digital video and animation look best.",
            "The final video is encoded with your GPU's hardware encoder (NVENC) when available, and the original audio is kept.",
            "High quality runs entirely on the graphics card and outputs up to about 1080p. It asks before starting, with a time estimate; close games and other GPU-heavy apps first. It can't resume.",
        ],
    },
    {
        "emoji": "🪄",
        "title": "AI Photo Restore",
        "description": (
            "Two-stage restoration for old / damaged photos: colorize black & white, "
            "then rebuild faces with RestoreFormer++. Strict per-stage VRAM cleanup. "
            "For resolution upscaling, send the result through the AI Upscaler tab."
        ),
        "steps": [
            "First time: click Install Model. The installer chains torch_runtime → AI Upscaler → Photo Restore automatically.",
            "Browse a damaged or black-and-white photo.",
            "Tick the stages you want — Colorize, Restore Faces. Either or both.",
            "If colorize is on, dial the saturation slider (Zhang 2016 is muted by default — 130–150% looks natural, 180%+ vivid).",
            "Leave Keep original face at 0 % for a full restore; raise it to blend the original face back in if the result looks too different.",
            "Hit Restore Photo. Send the output to the AI Upscaler tab if you want a higher-resolution version.",
        ],
        "tips": [
            "Stages run Colorize → Faces; models are loaded, run, then unloaded between stages so an 8 GB GPU survives.",
            "Colorize uses OpenCV's cv2.dnn Caffe model (Zhang 2016) — no extra pip dep, ~123 MB weights auto-download on first run. DDColor and DeOldify aren't shipped (DDColor isn't on PyPI; DeOldify needs fastai<2).",
            "The saturation slider is purely cosmetic — it scales HSV S in the output. The underlying ab field is the same; this just makes muted greens/skin look like real photo colour.",
            "Face restore uses RestoreFormer++ with RetinaFace detection — works on multiple faces per image.",
            "Upscale is intentionally NOT here — the dedicated AI Upscaler tab handles it (Real-ESRGAN x2/x4 with tiling).",
            "CPU mode works but is minutes per stage. NVIDIA GPU with the CUDA variant is strongly recommended.",
        ],
    },
    {
        "emoji": "🗂️",
        "title": "Folder Rules",
        "description": (
            "If-this-then-that rules that tidy folders for you: move invoices out of "
            "Downloads, recycle old temp files, strip EXIF from photos saved to the "
            "Desktop. Nothing runs until you switch it on."
        ),
        "steps": [
            "Open Folder Rules (Ctrl+Shift+R) and click Add rule.",
            "Pick the folder to watch, then tick the file types — Images, Videos, Documents and so on. No need to type extensions.",
            "Optionally add a name pattern like invoice*, a size range, or an age such as older than 30 days.",
            "Choose what happens: move, copy, delete to the Recycle Bin, or strip EXIF metadata.",
            "Click Preview what would happen. This is a dry run — it lists every file the rule would touch and changes nothing.",
            "Happy with it? Tick the rule, then turn on Run rules automatically in the background.",
        ],
        "tips": [
            "Two switches, both off by default: the master toggle and each rule's own checkbox. A rule never runs by accident.",
            "Deletes go to the Recycle Bin, never straight off the disk.",
            "Undo last 10 puts moved files back where they came from and removes copies.",
            "Files still downloading (.crdownload, .part) are skipped, and rules wait a few seconds after a folder goes quiet.",
            "A move never overwrites — a name clash becomes \"name (1).pdf\".",
            "Hover a rule in the list to see its full description when the paths are long.",
        ],
    },
    {
        "emoji": "🔎",
        "title": "Find Files",
        "description": (
            "Search every file and folder on your machine from anywhere — press "
            "Ctrl+Shift+F even while Videl is minimised."
        ),
        "steps": [
            "Press Ctrl+Shift+F and start typing a name.",
            "Exact matches come first, then names that start with what you typed, then everything else — grouped by drive.",
            "Enter opens the selected result; Esc closes the finder.",
            "First time only: go to Settings → File Search and click Index for each drive other than C:.",
        ],
        "tips": [
            "C: is covered by Windows Search. Other drives are indexed by Videl itself — about 30 seconds per drive, once.",
            "After that first index the list keeps itself up to date as files are added and removed. No re-indexing needed.",
            "Re-index is there if you ever want a guaranteed-clean rebuild.",
            "This searches your files. Ctrl+K searches Videl's own tools.",
        ],
    },
    {
        "emoji": "🖥️",
        "title": "Screen Tools",
        "description": (
            "Four tools that work over any window, even with Videl minimised: pin a "
            "window on top, copy text off the screen, zoom and draw for a "
            "presentation, and pick a colour."
        ),
        "steps": [
            "Always On Top — Ctrl+Shift+T pins the window you are looking at above everything else. Press again to unpin. Works on Videl too.",
            "Text Extractor — Ctrl+Shift+X, then drag a box around any text. It is copied to the clipboard.",
            "Zoom & Draw — Ctrl+Alt+Z freezes the screen and zooms in, with a toolbar at the top for pen, pan, eraser, colours and brush size.",
            "Scroll to zoom toward the pointer — the view then stays put. To move around, use the pan tool, the middle mouse button, or hold Space and drag.",
            "Colour Picker — Ctrl+Shift+B, then click any pixel. The hex code is copied and sent to Hex Palette.",
        ],
        "tips": [
            "Pinned windows are released when Videl quits, so nothing is left stuck on top.",
            "Drawings stay attached to what you circled as you zoom and pan. Hover any toolbar button to see its keyboard shortcut.",
            "Text Extractor needs the OCR component; Videl will say so if it is missing.",
            "Every shortcut here can be changed in Settings → Shortcuts.",
        ],
    },
    {
        "emoji": "👾",
        "title": "Pixel Art",
        "description": (
            "Turn a photo, GIF or video into retro pixel art. The preview "
            "updates as you move each slider."
        ),
        "steps": [
            "Drop a photo, GIF or video onto the tool, or click Browse.",
            "Set the pixel size — bigger blocks look more retro.",
            "Pick a palette: Automatic builds one from your image, or choose Game Boy, PICO-8, Commodore 64 and others.",
            "With Automatic, set how many colours to keep. Fewer colours look more like real pixel art.",
            "Optionally add dithering: Ordered gives the classic crosshatch, Floyd-Steinberg smooth gradients.",
            "Click Make Pixel Art. The result is saved next to the original as name_pixel.",
        ],
        "tips": [
            "The palette matters more than the pixel size: try 8–16 colours first.",
            "Game Boy and Grayscale map by brightness, like the real screens, so any photo stays readable.",
            "GIFs and videos use one palette for the whole clip, so colours never flicker between frames. Video keeps its sound.",
            "Transparent images keep hard-edged transparency, ready to use as sprites.",
            "Untick Keep the original size to save the tiny version — one pixel per block.",
        ],
    },
    {
        "emoji": "🔑",
        "title": "Videl Pro and your license",
        "description": (
            "Every free tool is unlimited one file at a time. The Pro tools (Transcript, Vocal "
            "Isolator, the AI Upscalers, Photo Restore and Jump-Cutter) and batches of many files "
            "share 3 free runs a day; Pro removes the limits. Manage it in Settings → License."
        ),
        "steps": [
            "Open Settings → License, or press Get Pro when a Pro tool stops.",
            "Press Start 7-day trial to unlock every Pro tool for a week, once per computer.",
            "To buy, press Buy Pro, pick Monthly or Yearly and how you will pay, and enter your name and an email or phone.",
            "Send the amount shown to the number shown, and write the order code in the transfer note.",
            "Type the transaction reference into Videl and press Send reference. Pro turns on by itself once the payment is confirmed.",
            "On a second computer, press I have a license key and paste the key from the first computer's License page.",
        ],
        "tips": [
            "A license works on 2 computers. Release one on the License page to move it, up to 3 times a year.",
            "Pro needs the internet once every 14 days to stay on. Your files and settings are never touched if it pauses.",
            "No internet at all? Send us the device code from the License page; we send back a file you import there.",
            "Renewing early adds the new time on top of what is left.",
            "A free batch in Convert, Image Editor, Batch Watermark or Metadata Scrubber takes up to 10 files and counts as one run. The chip at the top shows the runs left today.",
            "Folder Rules, 16-bit TIFF frames and the Best and Portrait background models are Pro only.",
            "Collage is free at 720p with up to 4 photos and videos and a small Videl mark. Pro adds 1080p, any number of items and the 3 × 3 layout, without the mark.",
        ],
    },
    {
        "emoji": "🔳",
        "title": "QR Generator",
        "description": (
            "Make a QR code for text, a link, a Wi-Fi login, a contact, an email, an SMS "
            "or an image, in your own colours, or read the codes in a picture."
        ),
        "steps": [
            "Under Create, choose Text, Link, Wi-Fi, Contact, Email, SMS or Image.",
            "Fill in the fields. The preview updates as you type.",
            "For an image, click Browse, read the notice, then click Upload image. The code opens the image on any phone.",
            "Under Look, pick the code colour (one colour, or a Linear or Radial gradient with a Start and End colour), the background, the logo and square or rounded dots. The preview changes while you drag in the colour picker.",
            "Pick a size and click Save PNG, Save SVG for print work, or Copy image to paste it somewhere.",
            "To read a code, switch to Read and open, drop or paste a picture (Ctrl+V), or click Pick from Screen and drag a box around a code.",
        ],
        "tips": [
            "Codes are made and read on your computer. Only an image you upload is sent, to Videl's server, with its location and camera details removed first.",
            "Uploaded images are deleted after 30 days. Delete from server removes one sooner; Copy delete link keeps a link that deletes it even after you close Videl.",
            "A Wi-Fi code lets guests join your network by scanning, without typing the password.",
            "Square dots scan most reliably. Use rounded dots for looks, and test the code with a phone.",
            "Keep a dark code colour on a light background. Videl warns you when a colour pair may not scan.",
            "A link without https:// gets it added, so phones open it as a web page.",
            "Some phone cameras open only the address of an Email code. Scanner apps and Google Lens usually fill the subject and message too.",
        ],
    },
]

_TUTORIAL_DATA_AR = [
    {
        "emoji": "⬇",
        "title": "تحميل الوسائط",
        "description": (
            "تحميل الفيديو والصوت وعناصر قوائم التشغيل من يوتيوب وتيك توك وإنستغرام "
            "وفيسبوك وتويتر ولينكد إن وبنترست وسبوتيفاي وغيرها."
        ),
        "steps": [
            "الصق رابطاً في حقل المصدر. Ctrl+V يعمل في أي مكان بالنافذة.",
            "اختر فيديو أو صوت.",
            "حدد التنسيق والجودة.",
            "لقائمة تشغيل: انقر 'تحميل قائمة التشغيل' ثم حدد الفيديوهات.",
            "انقر 'تنزيل'. تُحفظ الملفات في مجلد الإخراج.",
        ],
        "tips": [
            "روابط سبوتيفاي تُطابَق تلقائياً مع يوتيوب — بدون مفاتيح API.",
            "إنستغرام وتيك توك يحتاجان ملف cookies. اضبطه من الإعدادات ← Cookies.",
            "دبوس بنترست يُنزَّل منه الفيديو؛ والدبوس الذي هو صورة فقط تُحفظ صورته بالحجم الكامل.",
            "من الإعدادات ← التنزيلات تختار اسم الملف ({title} و{channel} و{date} و{id}) ويمكنك تخطّي مقاطع الرعاة في يوتيوب.",
            "احفظ إعداداتك كقالب لاستخدامها بنقرة واحدة.",
        ],
    },
    {
        "emoji": "⇄",
        "title": "تحويل الوسائط",
        "description": (
            "تحويل الصور والفيديو والصوت بين الصيغ. ملف واحد أو دفعة كاملة."
        ),
        "steps": [
            "افتح تبويب 'تحويل' أو 'تحويل جماعي'.",
            "انقر 'تصفح' واختر الملفات.",
            "اختر الصيغة المستهدفة.",
            "انقر 'تحويل'.",
        ],
        "tips": [
            "اسحب الملفات على النافذة لتحميلها فوراً.",
            "التحويل الجماعي أسرع من تحويل الملفات واحداً تلو الآخر.",
            "خصّص اسم الإخراج من الإعدادات ← تسمية الإخراج.",
            "كل قائمة ملفات متعددة لها عرضان: «قائمة» و«شبكة»، والشبكة تعرض معاينة صغيرة لكل ملف. اسحب الملفات لتحديد الترتيب، واستخدم «استبدال» لتبديل ملف بآخر في المكان نفسه.",
        ],
    },
    {
        "emoji": "✂",
        "title": "قص الوسائط",
        "description": (
            "قص أو حذف أو إدراج مقاطع في الفيديو والصوت."
        ),
        "steps": [
            "انقر 'تصفح' لتحميل ملف. تُحمَّل المعاينة تلقائياً.",
            "استخدم المعاينة لإيجاد الطوابع الزمنية. انقر ⛶ لملء الشاشة.",
            "قص — احتفظ بمقطع بين البداية والنهاية.",
            "حذف متتابع — احذف مقاطع ودمج الباقي. أضف ما تشاء من المقاطع.",
            "إدراج مقطع — ضع فيديو آخر في أي نقطة من المصدر.",
            "انقر زر التنفيذ.",
        ],
        "tips": [
            "الحذف المتتابع يكتمل في ثوانٍ — بلا إعادة ترميز.",
            "إدراج مقطع يعيد ترميز المُدرج فقط، لا الفيديو كله.",
            "في ملء الشاشة، أزرار 'تعيين' تكتب في الصف النشط مباشرةً.",
        ],
    },
    {
        "emoji": "📄",
        "title": "تحويل المستندات",
        "description": (
            "حوّل بين PDF وDOCX وPPTX وMarkdown، واعرض ماركداون وحرّره مباشرةً، أنشئ PDF من صور، أو استخرج صفحات PDF كصور."
        ),
        "steps": [
            "اختر صيغة الهدف: PDF أو DOCX أو PPTX أو MD.",
            "انقر 'تصفح' واختر الملفات.",
            "انقر 'تحويل'.",
        ],
        "tips": [
            "DOCX→PDF على لينكس يحتاج تثبيت LibreOffice.",
            "صور→PDF يقبل JPG وPNG وWEBP وBMP.",
            "MD (ماركداون) يعمل من PDF وDOCX معاً. DOCX→MD دقيق لأن Word يسجّل "
            "العناوين والقوائم والجداول بنفسه، أما PDF→MD فيستنتجها من التنسيق، "
            "لذا راجع مستويات العناوين والقوائم بعد التحويل.",
            "الصور محفوظة: ماركداون يكتبها في مجلد بجانب ملف .md ويربطها، وباوربوينت "
            "يمنح كل صورة شريحة خاصة، والتعليق الذي يلي الشكل يبقى معه. والمخططات "
            "المرسومة كأشكال متجهة تُحفَظ كصورة واحدة. صفحة PDF الممسوحة يُنبَّه عليها.",
            "باوربوينت (PPTX) نصٌّ فقط: عنوان كل شريحة يصبح عنواناً، ونصّ المحتوى "
            "يصبح نقاطاً تحافظ على مستوى التداخل، وتُحفظ الجداول. تُتجاهل الصور "
            "والمخططات. يُحوّل PPTX إلى MD أو DOCX.",
            "التحويل إلى باوربوينت يبني شرائح حقيقية لا صور صفحات: كل عنوان يبدأ "
            "شريحة ويصبح عنوانها، والأقسام الطويلة تُكمَل في شريحة \"(تابع)\" بدل "
            "أن تفيض خارج الشريحة، والجدول الطويل يُقسَّم مع تكرار صف العناوين.",
            "أما العرض المُصمَّم (صفحات عريضة بخلفية تغطّي الصفحة ونصّ فوقها) فيُحوَّل "
            "صفحةً لكل شريحة مع الحفاظ على التصميم كما هو تماماً — والنصّ يبقى قابلاً "
            "للتحرير: يُرفَع عن الخلفية ويُوضَع في مربّعات نصّ حقيقية بالمواضع نفسها، "
            "فتستطيع تعديل العنوان دون فقدان التصميم.",
            "تبويب 'عارض ماركداون' يعرض المصدر على اليسار والمعاينة الحيّة على "
            "اليمين، وتتحدّث أثناء الكتابة. افتح ملف .md وحرّره ثم احفظه — وأثناء "
            "فتح هذا التبويب يقوم زر التحويل بالحفظ بدلاً من التحويل.",
            "لوحة المصدر فيها تلوين للصيغة وأرقام أسطر وإبراز للسطر الحالي. تتحرّك "
            "اللوحتان معاً فتتابع المعاينة ما تحرّره — أوقف 'مزامنة التمرير' "
            "لتحريكهما بشكل مستقل، أو فعّل 'التفاف الأسطر' للفقرات الطويلة.",
        ],
    },
    {
        "emoji": "🎞",
        "title": "إنشاء GIF",
        "description": (
            "حوّل أي مقطع فيديو إلى GIF متحرك عالي الجودة."
        ),
        "steps": [
            "انقر 'تصفح' واختر ملف فيديو.",
            "حدد وقت البداية والمدة بالثواني.",
            "اضبط العرض — يُحسب الارتفاع تلقائياً.",
            "اضبط FPS (10-15 معياري، 24+ لحركة أنعم).",
            "انقر 'إنشاء GIF'.",
        ],
        "tips": [
            "احتفظ بالمدة أقل من 10 ثوانٍ للحصول على حجم ملف معقول.",
            "FPS أقل وعرض أصغر = ملف أصغر.",
        ],
    },
    {
        "emoji": "🗜",
        "title": "ضغط الوسائط",
        "description": (
            "قلّص حجم الصور والفيديوهات. التطبيق يكتشف نوع الملف تلقائياً."
        ),
        "steps": [
            "انقر 'تصفح' واختر ملفاً.",
            "صورة — اضبط الجودة (1-100). اختياري: الحد الأقصى للأبعاد للتصغير.",
            "فيديو — اضبط CRF (أقل = جودة أعلى، حجم أكبر). اختر إعداداً مسبقاً.",
            "انقر 'ضغط'.",
        ],
        "tips": [
            "جودة الصورة 80-90 لا تُميَّز عن الأصل.",
            "CRF 28 افتراضي متوازن للفيديو؛ استخدم 23 لجودة أعلى.",
        ],
    },
    {
        "emoji": "✂",
        "title": "تحويل مكاني",
        "description": (
            "تغيير حجم أو اقتصاص أو دوران أو قلب الفيديو والصور. معاينة حية قبل التنفيذ."
        ),
        "steps": [
            "انقر 'تصفح' واختر فيديو أو صورة.",
            "اختر تبويباً فرعياً: تغيير الحجم، اقتصاص، أو دوران/قلب.",
            "تغيير الحجم — اختر إعداداً مسبقاً (4K، 1080p، تيك توك...) أو اكتب عرضاً×ارتفاعاً.",
            "اقتصاص — اختر نسبة مسبقة، أو أدخل العرض والارتفاع وX وY يدوياً.",
            "دوران/قلب — انقر أي زر لإضافته للسلسلة. 'إعادة تعيين' يمسحها.",
            "انقر 'تطبيق'.",
        ],
        "tips": [
            "إحداثيات الاقتصاص بفضاء بكسل المصدر. القيم خارج النطاق تُقصّ تلقائياً.",
            "قفل النسبة يقيّد التعديل اليدوي فقط — الإعدادات المسبقة تتجاوز الحقلين.",
            "لاحقة الإخراج توضح العملية: _resized، _cropped، _transformed.",
        ],
    },
    {
        "emoji": "♫",
        "title": "مزج الصوت",
        "description": (
            "ثلاث عمليات صوتية على الفيديو. مسار الفيديو يبقى كما هو."
        ),
        "steps": [
            "اختر تبويباً: كتم الفيديو، استبدال الصوت، أو إضافة صوت.",
            "كتم الفيديو — يحذف مسار الصوت كلياً.",
            "استبدال الصوت — يستبدله بملف جديد (MP3، WAV، AAC، FLAC، OGG، M4A، OPUS).",
            "إضافة صوت — يمزج مساراً جديداً فوق الأصلي. شريط الصوت يضبط المستوى (0-200%).",
            "انقر 'تطبيق'.",
        ],
        "tips": [
            "مسار الفيديو يُنسخ بلا فقدان — سريع.",
            "الصوت النهائي يُرمَّز بـ AAC 192 kbps.",
            "الصوت الأطول من الفيديو يُقصّ ليطابق.",
        ],
    },
    {
        "emoji": "⊞",
        "title": "دمج الفيديوهات",
        "description": (
            "ادمج عدة فيديوهات في ملف واحد بالترتيب الذي تختاره."
        ),
        "steps": [
            "انقر 'إضافة ملفات...' واختر فيديوهين أو أكثر.",
            "أعد ترتيب الملفات بالسحب (في القائمة أو الشبكة) أو بزرَّي ▲/▼. «استبدال» يبدّل الملف المحدد بآخر.",
            "حدد اسم ملف الإخراج (الافتراضي merged.mp4).",
            "انقر 'دمج'.",
        ],
        "tips": [
            "نفس الترميز والدقة = دمج فوري بدون فقدان.",
            "الفيديوهات المختلفة تُرمَّز تلقائياً لمطابقة أول ملف.",
            "كل قائمة ملفات متعددة لها عرضان: «قائمة» و«شبكة»، والشبكة تعرض معاينة صغيرة لكل ملف. اسحب الملفات لتحديد الترتيب، واستخدم «استبدال» لتبديل ملف بآخر في المكان نفسه.",
        ],
    },
    {
        "emoji": "▦",
        "title": "مجمّع الصور",
        "description": (
            "اجمع صوراً وفيديوهات على لوحة واحدة، للريلز أو المنشورات أو يوتيوب."
        ),
        "steps": [
            "انقر 'إضافة صور أو فيديوهات' أو اسحبها إلى اللوحة.",
            "اختر شكل اللوحة (منشور إنستغرام، طولي، ريلز، يوتيوب) ولون الخلفية.",
            "انقر تخطيطاً لملء خاناته بالترتيب، أو ضع العناصر بنفسك.",
            "انقر نقراً مزدوجاً على عنصر لتختار الجزء الظاهر منه: اسحب الصورة، واستخدم العجلة للتكبير.",
            "اسحب للتحريك، واسحب أحد الأركان لتغيير الحجم أو أحد الجوانب لتغيير الشكل، واضبط زاوية العنصر المحدد.",
            "اختر المدة والصوت، ثم انقر 'تصدير'.",
        ],
        "tips": [
            "صور فقط؟ يُحفظ المجمّع كصورة PNG أو JPG.",
            "أي جزء خارج اللوحة يُقصّ عند التصدير.",
            "فعّل تكرار الفيديوهات الأقصر لتبقى كل خانة متحركة حتى النهاية.",
            "اختر في الفيديوهات «واحدًا تلو الآخر» لتعمل بالتناوب، كلٌّ بصوته، بدل أن تعمل كلها معًا.",
            "اضغط 'تشغيل' أسفل اللوحة لترى الفيديوهات تتحرك في أماكنها قبل التصدير.",
            "حدّد عنصراً وانقر 'استبدال' لتضع صورة أو فيديو آخر في الإطار نفسه.",
        ],
    },
    {
        "emoji": "🔏",
        "title": "علامة مائية",
        "description": (
            "اطبع شعاراً أو نصاً على الفيديو والصور. ملف واحد أو مجلد كامل."
        ),
        "steps": [
            "انقر 'إضافة ملفات...' أو 'إضافة مجلد...' لإضافة العناصر.",
            "اختر النوع: شعار أو نص.",
            "شعار — استعرض ملف PNG. اضبط الموضع والحجم والشفافية.",
            "نص — اكتب النص. اضبط الموضع وحجم الخط واللون والشفافية.",
            "للفيديو: اضبط الجودة (CRF) والسرعة وتسريع العتاد.",
            "انقر 'علامة مائية' (أو Ctrl+Enter).",
        ],
        "tips": [
            "PNG بخلفية شفافة يعطي أنظف نتيجة.",
            "تسريع GPU (NVIDIA/AMD/Intel) أسرع 5-10 أضعاف من المعالج.",
            "إعدادات الترميز للفيديو فقط — الصور تُطبع بلا إعادة ترميز.",
            "كل قائمة ملفات متعددة لها عرضان: «قائمة» و«شبكة»، والشبكة تعرض معاينة صغيرة لكل ملف. اسحب الملفات لتحديد الترتيب، واستخدم «استبدال» لتبديل ملف بآخر في المكان نفسه.",
        ],
    },
    {
        "emoji": "📸",
        "title": "مستخرج الإطار",
        "description": (
            "صدّر إطاراً واحداً من الفيديو كـ PNG أو TIFF بـ16 بت."
        ),
        "steps": [
            "انقر 'تصفح' واختر فيديو.",
            "مرّر المعاينة للحظة المطلوبة، ثم انقر 'استخدم هذا الإطار'.",
            "أو اكتب الطابع الزمني مباشرةً (HH:MM:SS أو HH:MM:SS.mmm).",
            "اختر صيغة الإخراج: PNG أو TIFF بـ16 بت.",
            "انقر 'التقاط إطار' (أو Ctrl+Enter).",
        ],
        "tips": [
            "استخدم TIFF عند الحاجة لعمق بت أعلى من PNG.",
            "دقة توقيت الإطار تعتمد على ترميز المصدر.",
        ],
    },
    {
        "emoji": "🎨",
        "title": "لوحة الألوان السداسية",
        "description": (
            "استخرج لوحة ألوان من أي صورة أو فيديو، أو انتقِ ألواناً من العجلة."
        ),
        "steps": [
            "بدّل بين التبويبات: استخراج اللوحة أو عجلة الألوان.",
            "استخراج اللوحة — استعرض صورة أو فيديو.",
            "للفيديو: مرّر واختر 'استخدم هذا الإطار'، أو 'الفيديو كاملاً'.",
            "حدد عدد الألوان (2-128) وانقر 'استخراج'.",
            "انقر أي عينة لنسخ hex. 'نسخ الكل' = اللوحة كاملة للحافظة.",
            "عجلة الألوان — اسحب على العجلة أو اكتب #RRGGBB، ثم 'نسخ hex'.",
        ],
        "tips": [
            "التحليل يستخدم FFmpeg — مناسب للألوان السائدة.",
            "إذا بقيت العينات فارغة، ثبّت Pillow (انظر التنبيه على الشاشة).",
        ],
    },
    {
        "emoji": "🎤",
        "title": "عازل الصوت",
        "description": (
            "افصل أي أغنية أو فيديو إلى الصوت البشري + الموسيقى باستخدام الذكاء الاصطناعي. يعمل دون اتصال بعد التثبيت الأول."
        ),
        "steps": [
            "أول مرة: انقر 'تثبيت النموذج' في الشريط. أكّد الحجم ومجلد التثبيت.",
            "انتظر اكتمال التثبيت — مخرجات pip تظهر في السجل. الميزة تُفعَّل عند الانتهاء.",
            "انقر 'تصفح' واختر ملف صوت أو فيديو.",
            "تحقق من شارة جهاز المعالجة: GPU ينتهي في ثوانٍ، CPU يستغرق دقائق.",
            "انقر 'عزل الصوت' (أو Ctrl+Enter).",
            "بطاقة النتيجة تعرض vocals.wav و no_vocals.wav.",
        ],
        "tips": [
            "أول تشغيل يُنزّل النموذج (~300 ميجابايت). التشغيلات التالية بدون إنترنت.",
            "المخرجات دائماً WAV بتردد 44.1 kHz بصرف النظر عن المدخل.",
            "على بطاقات NVIDIA يُختار إصدار CUDA تلقائياً.",
            "بطاقات NVIDIA المدعومة (إصدار CUDA): سلاسل RTX 20/30/40/50 و V100 و A100 و H100 وأي بطاقة بقدرة حوسبة 7.0 أو أعلى (Volta و Turing و Ampere و Ada و Hopper و Blackwell).",
            "بطاقات NVIDIA غير المدعومة (ستستخدم CPU): سلسلة Maxwell GTX 750 / 9xx و Pascal GTX 10xx. خيار CUDA مُعطَّل لهذه البطاقات لأن إصدار CUDA 12.8 المُضمَّن لا يحوي نواة لها.",
            "بطاقات غير NVIDIA (AMD و Intel) تستخدم CPU دائماً — CUDA حصرياً لـ NVIDIA.",
        ],
    },
    {
        "emoji": "✨",
        "title": "ممحاة الخلفية",
        "description": (
            "أزل خلفية الصورة باستخدام الذكاء الاصطناعي. يعمل دون اتصال بعد التثبيت الأول."
        ),
        "steps": [
            "أول مرة: انقر 'تثبيت النموذج' في الشريط. أكّد الحجم ومجلد التثبيت.",
            "انتظر التثبيت. الميزة تُفعَّل عند الانتهاء.",
            "انقر 'تصفح' واختر صورة.",
            "تبويب 'إزالة الخلفية': اختر الموديل ثم انقر 'تطبيق'.",
            "تبويب 'محو عنصر': اختر الفرشاة أو اللاسو أو المستطيل وارسم فوق العنصر أو "
            "الشخص الذي تريد إزالته. ارفع الفأرة وارسم مرة أخرى لتغطية المزيد — الرسمات "
            "تتجمّع. ثم انقر 'تطبيق'.",
            "كبّر بعجلة الفأرة، وحرّك بالزر الأوسط أو Space، ودوّر بـ Ctrl+التمرير، "
            "وفعّل 'المكبّر' للرسم بدقة على الحواف.",
            "أو فعّل 'التحديد الذكي' ثم ارسم دائرة أو مستطيلاً تقريبياً على عنصر أو "
            "شخص — تظهر حدوده الحقيقية بالأخضر على اللوحة، فتتحقق من الاكتشاف قبل "
            "التطبيق (تراجع وحدّده مرة أخرى إن اختار الشيء الخطأ).",
            "إذا اختار 'التحديد الذكي' أكثر من اللازم — ثلاثة أشخاص بدل واحد — اضبط "
            "'حساسية الكشف' على 'دقيق'. واضبطها على 'واسع' إذا اختار أقل من اللازم، "
            "مثل كُمّ بدلاً من الشخص كاملاً.",
            "فعّل 'المسح من التحديد' لتحويل الفرشاة إلى سالبة: يُزال التظليل أثناء "
            "الرسم بدلاً من إضافته، فترى التحديد يتقلّص مباشرةً وتشذّب الحواف يدوياً. "
            "أوقفها للعودة إلى الإضافة.",
            "فعّل 'عكس التحديد' لقلب الجهة التي تُزال: حدّد الشخص الذي تريد الإبقاء "
            "عليه، فعّل العكس، فيُزال كل ما عداه.",
        ],
        "tips": [
            "الوضع المتوازن (BiRefNet Lite) هو الافتراضي ويحفظ الشعر والتفاصيل الرقيقة "
            "التي يفقدها الوضع السريع. يُنزّل كل موديل مرة واحدة عند أول استخدام.",
            "الرسمات تتجمّع، فابنِ التحديد على أي عدد من المراحل. 'تراجع عن الرسمة' "
            "(أو الزر الأيمن) يحذف الأخيرة، و'مسح التحديد' يحذف الكل.",
            "حجم الفرشاة محفوظ لكل رسمة، فتغييره لا يؤثر على ما رسمته سابقاً.",
            "'محو عنصر' يعمل على أي عنصر أو شخص وليس الخلفية فقط، وكل ما هو خارج "
            "رسماتك يبقى كما هو تماماً.",
            "طريقة الترميم مهمة: 'إعادة بناء الملمس' (LaMa) تُعيد بناء التفاصيل لتندمج "
            "التعبئة حتى في الخلفيات المزخرفة — تُنزّل مرة واحدة ثم تعمل دون اتصال. "
            "'التعبئة السريعة' فورية لكنها تترك تشويشاً واضحاً.",
            "التكبير والتدوير يغيّران العرض فقط؛ الرسمات تبقى في مكانها بالضبط.",
            "'التحديد الذكي' يوفّر عليك التتبّع: علامة تقريبية في أي مكان على العنصر "
            "تكفي، وكل رسمة تتذكّر إن كانت ذكية، فيمكنك الدمج بين عنصر مُكتشَف "
            "ولمسات يدوية في عملية واحدة.",
            "'حساسية الكشف' تغيّر التحديد فوراً دون إعادة رسم العلامة. 'دقيق' يستخدم "
            "العنصر الذي أشرت إليه بالضبط، وهو ما يعزل شخصاً واحداً عن مجموعة متلاصقة "
            "أو متداخلة.",
            "الفرشاة السالبة أدقّ من التراجع: التراجع يحذف رسمة كاملة، أما 'المسح من "
            "التحديد' فيقلّص التحديد في المكان الذي ترسم فيه فقط — ويتحدّث على اللوحة "
            "أثناء السحب، فترى النتيجة قبل التطبيق.",
            "الترميم أفضل في المناطق البسيطة أو ذات الملمس الناعم؛ فوق التفاصيل القوية "
            "مثل الأسلاك قد يحدث تلطيخ ويحتاج تعديلاً يدوياً.",
            "الإخراج دائماً PNG بشفافية.",
        ],
    },
    {
        "emoji": "🔍",
        "title": "مُحسِّن الصور بالذكاء الاصطناعي",
        "description": (
            "كبّر الصور 2× أو 4× باستخدام Real-ESRGAN. يُعيد بناء الحواف والتباين الدقيق — أنظف بكثير من bicubic."
        ),
        "steps": [
            "أول مرة: انقر 'تثبيت النموذج'. اختر CPU (~400 ميغابايت) أو CUDA (~3.7 جيجابايت).",
            "انتظر التثبيت. الميزة تُفعَّل عند الانتهاء.",
            "انقر 'تصفح' واختر صورة.",
            "اختر معامل التكبير (2× أو 4×) وحجم البلاطة.",
            "حدد مسار الإخراج أو اتركه فارغاً لـ <الاسم>_upscaled_x4.<الامتداد>.",
            "انقر 'تكبير الصورة' (أو Ctrl+Enter).",
        ],
        "tips": [
            "أول تشغيل يُنزّل أوزان x4plus (~64 ميغابايت). التشغيل اللاحق دون اتصال.",
            "حجم البلاطة يتحكم في استهلاك ذاكرة الرسومات: 256 لبطاقات 4–8 جيجابايت، 512 لبطاقات 12+.",
            "استخدم 'إيقاف' للصور الصغيرة فقط — الصور الكبيرة بدون تبليط ستُسبب انهياراً على معظم البطاقات.",
            "على CPU توقّع دقائق لكل صورة. استخدم GPU للعمل الفعلي.",
            "وضع 2× يُشغّل نموذج 4× داخلياً ثم يُصغّر — نفس جودة 4× معاد تحجيمها.",
        ],
    },
    {
        "emoji": "🧹",
        "title": "إزالة البيانات الوصفية",
        "description": (
            "أزل بيانات GPS ومعلومات الكاميرا والطوابع الزمنية وغيرها من الفيديو والصوت."
        ),
        "steps": [
            "أضف الملفات بالزر أو بالسحب والإفلات.",
            "انقر 'تنظيف' (أو Ctrl+Enter).",
            "يُحفظ الإخراج بلاحقة _clean.<الامتداد>.",
        ],
        "tips": [
            "بلا فقدان في الجودة — إعادة تغليف بدون إعادة ترميز.",
            "مفيد قبل مشاركة الملفات علنياً.",
            "يدعم MP4، MKV، AVI، MOV، WEBM، FLV، MP3، WAV، AAC، FLAC، OGG، M4A.",
            "كل قائمة ملفات متعددة لها عرضان: «قائمة» و«شبكة»، والشبكة تعرض معاينة صغيرة لكل ملف. اسحب الملفات لتحديد الترتيب، واستخدم «استبدال» لتبديل ملف بآخر في المكان نفسه.",
        ],
    },
    {
        "emoji": "✂",
        "title": "التقطيع التلقائي",
        "description": (
            "قسّم ملف فيديو أو صوت إلى أجزاء متساوية حسب المدة أو الحجم."
        ),
        "steps": [
            "انقر 'تصفح' واختر ملفاً.",
            "اختر الوضع: حسب المدة (دقائق) أو حسب الحجم (ميجابايت).",
            "أدخل القيمة.",
            "انقر 'تقسيم' (أو Ctrl+Enter).",
            "الأجزاء تُسمَّى <الاسم>_part000.<الامتداد>، _part001، ...",
        ],
        "tips": [
            "نسخ المجرى — تقسيم الملفات الكبيرة في ثوانٍ بدون فقدان.",
            "التقسيم بالحجم تقريبي — القطع يلتقط على إطارات رئيسية.",
            "مفيد لحدود الرفع (ديسكورد 25MB، واتساب 16MB).",
        ],
    },
    {
        "emoji": "🕒",
        "title": "السجل",
        "description": (
            "اطّلع على كل العمليات السابقة مع الحالة والملف والوقت."
        ),
        "steps": [
            "انقر 'السجل' في الشريط الجانبي.",
            "الصفوف مرتبة من الأحدث.",
            "انقر صفاً لرؤية المسار الكامل في شريط الحالة.",
        ],
        "tips": [
            "السجل يستمر بين إعادات تشغيل التطبيق.",
        ],
    },
    {
        "emoji": "⚙",
        "title": "الإعدادات",
        "description": "السمة ومجلد الإخراج والتسمية والترميز والمزيد.",
        "steps": [
            "السمة — تلقائي أو فاتح أو داكن.",
            "مجلد الإخراج — الموقع الافتراضي للحفظ.",
            "الترميز الافتراضي — يُستخدم عندما لا يُحدد ترميز أثناء التحويل.",
            "الإغلاق — عند إيقافه، الإغلاق يُخفي النافذة إلى شريط المهام.",
            "تسمية الإخراج — نمط للملفات المحوّلة. استخدم {name} و{ext} و{date} و{datetime}.",
            "تسريع العتاد — مرمّز GPU للفيديو. اختر 'بدون' إذا فشل الترميز.",
        ],
        "tips": [
            "انقر بزر الفأرة الأيمن على أيقونة شريط المهام للاستعادة أو الإغلاق.",
            "قائمة ⋯ في شريط العنوان تبدّل السمات دون فتح الإعدادات.",
            "تسريع العتاد للفيديو فقط — الصور والصوت دائماً على المعالج.",
            "صفحة «الجديد» في الإعدادات أو في قائمة ⋯ تعرض كل إصدارات فيدل وما أضافه كل منها.",
        ],
    },
    {
        "emoji": "★",
        "title": "نصائح وميزات متقدمة",
        "description": "اختصارات وقوالب وموفّرات وقت أخرى.",
        "steps": [
            "اسحب الملفات على النافذة — تذهب تلقائياً للتبويب المناسب.",
            "جرس الإشعارات يتتبع العمليات المكتملة والفاشلة.",
            "أيقونة الطابور تعرض التنزيلات النشطة.",
            "انقر نقراً مزدوجاً على شريط العنوان للتكبير.",
            "انقر بزر الفأرة الأيمن على شريط الحالة لنسخ رسالة خطأ طويلة.",
            "وحدة تحكّم المطوّر — افتحها في أي وقت من قائمة ⋯ في شريط العنوان، أو "
            "عند فشل مهمة انقر بزر الفأرة الأيمن على شريط الحالة / إشعار فاشل ← "
            "عرض السجلّات الأولية. تعرض آخر 50 سطراً من مخرجات FFmpeg/Whisper مع "
            "زر «نسخ سجلّ العطل إلى الحافظة» لتقارير الأخطاء.",
            "احفظ قوالب في تبويبَي التحميل والتحويل لإعادة استخدامها بنقرة.",
            "خصّص أسماء الإخراج من الإعدادات ← تسمية الإخراج.",
        ],
        "tips": [],
    },
    {
        "emoji": "⌨",
        "title": "اختصارات لوحة المفاتيح",
        "description": "كل اختصار أدناه افتراضي — يمكنك تغيير أي منها من الإعدادات ← الاختصارات.",
        "steps": [
            "Ctrl + Enter — تشغيل إجراء القسم الحالي.",
            "Esc — إلغاء عملية جارية.",
            "Ctrl + V — لصق رابط في التنزيل (عندما لا يكون هناك حقل نص محدد).",
            "Ctrl + K — البحث في أدوات Videl.",
            "Ctrl + H — الصفحة الرئيسية.  Ctrl + T — صفحة الأدوات.",
            "Ctrl + 1–9 — الانتقال إلى أداة: 1 تنزيل، 2 تحويل، 3 قص، 4 مستند، 5 GIF، 6 ضغط، 7 دمج، 8 تحويل الوسائط، 9 السجل.",
            "Ctrl + Shift + R — قواعد المجلدات.  Ctrl + , — الإعدادات.  F1 — هذا الدليل.  Ctrl + Q — خروج.",
            "من أي مكان حتى أثناء التصغير: Ctrl+Shift+F بحث الملفات، Ctrl+Shift+T تثبيت النافذة، Ctrl+Shift+X نسخ نص الشاشة، Ctrl+Alt+Z تكبير ورسم، Ctrl+Shift+B اختيار لون.",
        ],
        "tips": [
            "لتغيير اختصار: الإعدادات ← الاختصارات، انقر الاختصار ثم اضغط المفاتيح الجديدة. Esc للإلغاء وBackspace لاستعادة الافتراضي.",
            "لا يمكن لإجراءين مشاركة نفس المفتاح — ينبّهك Videl بدل أن يتوقف أحدهما بصمت.",
            "اختصارات «من أي مكان» محجوزة على مستوى النظام أثناء تشغيل Videl. إن تعارض أحدها مع تطبيق آخر فغيّره.",
            "Ctrl+V لا يعترض إلا عندما لا يكون هناك حقل نص محدد.",
        ],
    },
    {
        "emoji": "📄",
        "title": "أدوات PDF",
        "description": (
            "اضغط ودمّج (ملفات PDF وصوراً) وقسّم واستخرج الصور من ملفات PDF."
        ),
        "steps": [
            "اختر العملية: ضغط، دمج، تقسيم، استخراج صور، أو تعرّف ضوئي (OCR).",
            "ضغط — اختر المستوى (قوي / موصى به / خفيف). انقر 'تطبيق'. تظهر النتيجة الحجم قبل الضغط وبعده.",
            "دمج — أضف ملفَّين أو أكثر من PDF أو الصور (JPG وPNG وWebP وBMP وTIFF وGIF وHEIC) بأي مزيج. أعد ترتيبها بالسحب في القائمة أو الشبكة. حدد مسار الإخراج. انقر 'تطبيق'.",
            "تقسيم — جميع الصفحات أو نطاق مخصص (مثل 1-3، 5، 7-9).",
            "استخراج صور — صور مضمّنة، أو صفحات بصيغة JPEG (حدد الدقة).",
            "تعرّف ضوئي (OCR) — اختر المحرّك (RapidOCR أو EasyOCR) واللغة ونوع الإخراج (PDF قابل للبحث أو ملف نصّي). سيُطلب منك تثبيت المحرّك في أوّل تشغيل وتُحفظ الأوزان للعمل دون إنترنت.",
        ],
        "tips": [
            "الضغط يُبقي النص والرسومات واضحة ويصغّر الصور داخل الملف فقط، مثل iLovePDF. الملف المضغوط أصلاً يبقى كما هو ولا يكبر أبداً.",
            "في الدمج تصبح كل صورة صفحة واحدة بحجم الصورة.",
            "كل قائمة ملفات متعددة لها عرضان: «قائمة» و«شبكة»، والشبكة تعرض معاينة صغيرة لكل ملف. اسحب الملفات لتحديد الترتيب، واستخدم «استبدال» لتبديل ملف بآخر في المكان نفسه.",
            "النطاق المخصص يقبل صفحات وفترات مفصولة بفواصل: '1، 3-5، 8'.",
            "150 نقطة لـ JPEG توازن جيد بين الجودة والحجم.",
            "OCR — RapidOCR (نحو 120 ميغابايت) خيار سريع للإنجليزية ولغات شرق آسيا. للعربية وأكثر من 80 لغة أخرى استخدم EasyOCR (نحو 350 ميغابايت CPU، يستخدم GPU عند توفّره).",
            "PDF قابل للبحث يحتفظ بصورة الصفحة الأصلية ويضيف طبقة نصّ غير مرئية — يعمل البحث Ctrl+F في أيّ قارئ.",
        ],
    },
    {
        "emoji": "✂️",
        "title": "قاطع الصمت (إزالة تلقائية)",
        "description": (
            "اكتشف الفجوات الصامتة في الصوت أو الفيديو وأعد ترميز الملف مع الإبقاء على الأجزاء المسموعة فقط."
        ),
        "steps": [
            "اختر ملف صوت أو فيديو في 'قاطع الصمت'.",
            "حدّد حساسية الصمت (-20 ديسيبل = صارم، -40 ديسيبل = قوي).",
            "حدّد أدنى مدة للصمت — الفجوات الأقصر يتم الإبقاء عليها.",
            "اختياري: هامش الحواف يترك مسافة قبل وبعد كل قص حتى لا يُقطع الكلام.",
            "اختياري: نطاقات محمية — شاهد/استمع إلى الملف في المشغّل المدمج، تنقّل إلى اللحظة التي تريد الإبقاء عليها، ثم اضغط 'بداية' / 'نهاية' (أو أزرار التعيين على كل سطر) لالتقاط التوقيت. يُحفظ الصمت داخل أي نطاق محمي.",
            "انقر 'قص الصمت'. سيُحفظ الناتج باسم <name>_jumpcut.<ext>.",
        ],
        "tips": [
            "-30 ديسيبل و0.5 ثانية إعدادات افتراضية جيدة للبودكاست أو فيديو الحديث المباشر.",
            "زد الهامش (مثلاً 100 م.ث) إن بدت القصات قاسية أو تقطع المقاطع الصوتية.",
            "استخدم أزرار 'بداية / نهاية' في المشغّل أثناء المشاهدة لالتقاط النطاقات المحمية بدقة.",
            "أضف نطاقات متعددة عبر زر 'إضافة نطاق' — الأشرطة الخضراء على الخط الزمني المصغّر تعرض ما سيُحفظ.",
            "تتم إعادة الترميز بـ H.264 / AAC للفيديو، وبالكوديك الأصلي للصوت.",
        ],
    },
    {
        "emoji": "💬",
        "title": "الترجمات (دمج داخل الفيديو)",
        "description": (
            "ادمج ملف ترجمة SRT/VTT/ASS داخل الفيديو لتظهر الترجمة في كل مشغّل. "
            "كذلك يمكن تنزيل الترجمات مباشرة مع الفيديو من تبويب التحميل."
        ),
        "steps": [
            "افتح تبويب 'الترجمات'.",
            "اسحب الفيديو إلى التبويب أو اختره عبر 'استعراض'. ملفات .srt المجاورة تُملأ تلقائياً.",
            "إن كان الفيديو يحوي ترجمات مدمجة، اختر واحدة وانقر 'استخدم هذا المسار'.",
            "حدّد الخط والحجم وألوان النص/الحدود/الصندوق من أدوات الألوان؛ فعّل 'عريض' أو 'مائل'.",
            "اضبط الهامش السفلي لرفع الترجمة عن حافة الفيديو.",
            "إذا ظهرت الحروف كصناديق ؟؟؟، غيّر الترميز (Windows-1256 للعربية).",
            "استخدم 'إزاحة الوقت' لمزامنة الترجمات (±ثواني).",
            "اختر إعداداً مسبقاً (سريع / متوازن / جودة عالية) أو اضبط CRF والعتاد يدوياً.",
            "اختياري: عدّل قالب اسم الملف ({name}_subbed افتراضياً) ومجلد الإخراج.",
            "انقر 'دمج الترجمة' (Ctrl+Enter). يمكن الإلغاء أثناء التقدم، ويظهر النسبة والوقت المتبقي.",
            "بعد الانتهاء، استخدم 'فتح المجلد' / 'تشغيل' للتحقق من النتيجة.",
        ],
        "tips": [
            "السحب والإفلات يعمل في أي مكان داخل التبويب لتعبئة الحقول.",
            "صندوق الخلفية أفضل من الحدود السميكة على الخلفيات المزدحمة.",
            "ترميز GPU (NVENC/AMF/QSV) أسرع 5–10 أضعاف من المعالج بنفس CRF.",
            "الترجمات التلقائية من يوتيوب تتطلب تفعيل 'تضمين الترجمات التلقائية' في تبويب التحميل.",
        ],
    },
    {
        "emoji": "🎙",
        "title": "تفريغ صوتي بالذكاء الاصطناعي",
        "description": (
            "تحويل الكلام إلى نص محلياً عبر whisper.cpp. يدعم الإنجليزية والعربية مع "
            "كشف اللغة تلقائياً. يُخرج ملف SRT بجوار المصدر. بدون إنترنت بالكامل."
        ),
        "steps": [
            "افتح تبويب التفريغ.",
            "في أول استخدام، انقر 'تثبيت النموذج' لجلب محرك pywhispercpp (~80 ميجابايت).",
            "اختر ملف صوت أو فيديو (mp3, wav, mp4, mkv …).",
            "اختر اللغة: كشف تلقائي، إنجليزي، أو عربي.",
            "انقر 'تفريغ' (أو Ctrl+Enter). أول تفريغ يُنزّل نموذج Whisper (~500 ميجابايت).",
            "الإخراج يُحفظ افتراضياً بصيغة <input>.<lang>.srt بجوار المصدر.",
        ],
        "tips": [
            "نموذج Whisper يُخزَّن في %LOCALAPPDATA%\\Videl\\whisper_models — احذفه لتوفير المساحة.",
            "الكشف التلقائي موثوق للكلام النظيف؛ للملفات الصاخبة اختر اللغة يدوياً.",
            "الترجمة تُنتج الإنجليزية فقط — Whisper لا يترجم بين أي زوج لغات.",
            "ملف SRT الناتج يمكن تمريره مباشرة إلى تبويب الترجمات لدمجه في الفيديو.",
        ],
    },
    {
        "emoji": "🐞",
        "title": "مُبلِّغ الأخطاء",
        "description": (
            "أرسل تقرير خطأ تفصيلياً إلى المطوّر. أنت تتحكم بمحتواه."
        ),
        "steps": [
            "افتح 'الإبلاغ عن خطأ' من الشريط الجانبي.",
            "اختر نوع الخطأ.",
            "أدخل عنواناً قصيراً ووصفاً تفصيلياً.",
            "اختياري: أضف لقطة شاشة. 'اختر صورة' لاختيار ملف، و'لصق' (أو Ctrl+V) لاستخدام لقطة نسختها للتو بـ Print Screen أو Win+Shift+S.",
            "اختياري: أدخل بريدك الإلكتروني للرد.",
            "انقر 'إرسال التقرير'. يصل مباشرة إلى فريق Videl مع لقطة الشاشة.",
        ],
        "tips": [
            "تفاصيل أكثر = حل أسرع.",
            "لقطة الشاشة غالباً المعلومة الأكثر فائدة. اللقطة الملصقة الكبيرة جداً تُحفظ بصيغة JPEG لتبقى تحت حد 5 ميغابايت.",
            "البريد اختياري لكن يتيح للمطوّر طرح أسئلة متابعة.",
        ],
    },
    {
        "emoji": "🌐",
        "title": "إضافة المتصفح",
        "description": (
            "تحميل بنقرة واحدة من أي موقع. تضع إضافة Videl للمتصفح زراً صغيراً فوق كل "
            "فيديو على الويب — اضغطه فيظهر Videl وقد تم ملء الرابط تلقائياً."
        ),
        "steps": [
            "تأكد من تشغيل Videl.",
            "افتح الإعدادات ← إضافة المتصفح ← 'فتح مجلد الإضافة'. سيظهر المجلد في مستكشف الملفات.",
            "في Chrome/Edge: افتح chrome://extensions، فعّل وضع المطوّر، اضغط 'تحميل غير محزّم'، واختر المجلد.",
            "افتح أي صفحة فيها فيديو. سيظهر زر 'Videl' فوق المشغّل.",
            "اضغطه. سيقفز Videl إلى الواجهة والرابط جاهز في تبويب التحميل.",
            "اختر الجودة واضغط تحميل.",
        ],
        "tips": [
            "يستمع Videl على 127.0.0.1:17654 — محلي فقط، لا يُعرض على الشبكة.",
            "تفضّل الإضافة رابط الصفحة على المصدر الخام لأن مستخرجات yt-dlp تتعامل مع يوتيوب وتيك توك وتويتر بشكل أفضل بهذه الطريقة.",
            "يتم تجاهل مقاطع الفيديو الصغيرة (الصور الرمزية، إعلانات أصغر من 160×90) عمداً.",
            "لا حاجة للإضافة في موقع Videl: الصق رابطًا في صفحة التحميل على app.videl.app واضغط Open in Videl.",
        ],
    },
    {
        "emoji": "⬆",
        "title": "المحدِّث الذكي",
        "description": (
            "يتحقق Videl بصمت من GitHub عند كل تشغيل بحثاً عن إصدار أحدث "
            "ويُنبّهك عند توفّره."
        ),
        "steps": [
            "عند الإقلاع يفحص خيط في الخلفية واجهة GitHub Releases (مهلة 3 ثوانٍ).",
            "عند توفّر إصدار أحدث يظهر مربّع حوار بنمط داكن.",
            "اضغط 'تنزيل التحديث' لفتح المتجر في المتصفح، أو 'تخطٍّ الآن'.",
        ],
        "tips": [
            "بدون اتصال بالإنترنت يفشل الفحص بصمت ويستمر التطبيق طبيعياً.",
            "بما أن البناء --onefile عبر PyInstaller، التحديث تنزيل كامل (لا توجد رقع ثنائية).",
        ],
    },
    {
        "emoji": "⌘",
        "title": "الفتح السريع (Ctrl+K)",
        "description": (
            "اضغط Ctrl+K في أي مكان داخل التطبيق لفتح لوحة الأوامر والبحث الضبابي "
            "عن أي أداة في Videl بالاسم."
        ),
        "steps": [
            "اضغط Ctrl+K — أو انقر زر البحث أعلى الشريط الجانبي.",
            "اكتب بضعة أحرف من أي أداة: 'comp' يجد الضغط، 'pdf' يجد عدة أدوات PDF.",
            "استخدم ↑/↓ للتحديد، Enter للفتح، Esc للإغلاق.",
        ],
        "tips": [
            "يُبحَث في أسماء الأدوات وأوصافها معاً، لذا 'shrink' يجد الضغط.",
            "أسرع من التنقل عبر الرئيسية ← الأدوات للأدوات التي تعرفها.",
        ],
    },
    {
        "emoji": "⤓",
        "title": "السحب والإفلات في الرئيسية",
        "description": (
            "أفلِت ملفات في أي مكان من الصفحة الرئيسية ليعرض Videl كل الأدوات التي يمكنها استخدامها. "
            "اضغط أداة لتفتح وملفاتك محمّلة فيها."
        ),
        "steps": [
            "افتح الصفحة الرئيسية (أو صفحة الأدوات).",
            "اسحب ملفاً أو أكثر من مستكشف الملفات إلى النافذة.",
            "اختر أداة من القائمة: الفيديو يعرض أدوات الفيديو، والصورة أدوات الصور، وملف PDF أدوات PDF، وملف .srt أداة الترجمة، وهكذا.",
        ],
        "tips": [
            "تتوهّج اللافتة عندما تقبل الإفلات.",
            "مع عدة ملفات، تظهر فقط الأدوات التي تقبل عدة ملفات معاً.",
            "داخل أي أداة، يذهب الملف المُفلَت مباشرة إلى تلك الأداة.",
        ],
    },
    {
        "emoji": "⊞",
        "title": "تصفية الأدوات حسب الفئة",
        "description": (
            "في صفحة الأدوات، ضيّق الشبكة إلى الأدوات التي تهمّك عبر شريط الرقاقات."
        ),
        "steps": [
            "افتح صفحة الأدوات.",
            "انقر الكل / فيديو / صوت / صورة / مستند فوق الشبكة.",
            "تتحدّث الشبكة فوراً؛ انقر 'الكل' لمسح التصفية.",
        ],
        "tips": [
            "اقرنها مع Ctrl+K — الرقاقات تقلّص القائمة، واللوحة تنقلك مباشرة.",
        ],
    },
    {
        "emoji": "🐧",
        "title": "لينكس ودعم الأنظمة المتعددة",
        "description": (
            "يتوفر Videl لويندوز 10+ ولينكس x86_64 (أوبونتو 22.04+ / glibc 2.35+). "
            "بناء لينكس عبارة عن ملف AppImage واحد، والإعدادات وحزم الذكاء الاصطناعي تتبع معيار XDG."
        ),
        "steps": [
            "نزّل Videl-x86_64.AppImage من صفحة الإصدارات.",
            "ثبّت libfuse2 مرة واحدة: sudo apt-get install libfuse2",
            "نفّذ chmod +x Videl-x86_64.AppImage ثم انقر مرتين للتشغيل.",
            "تُحفظ الإعدادات في ~/.config/Videl/ وحزم الذكاء الاصطناعي في ~/.local/share/Videl/ai_packages/.",
            "للبناء من المصدر: bash build_appimage.sh (انظر specs/001-linux-build/quickstart.md).",
        ],
        "tips": [
            "يستبدل المحدّث ملف AppImage في مكانه ثم يعيد التشغيل — احتفظ به في مجلد قابل للكتابة.",
            "المنصّات المدعومة: ويندوز 10+ · لينكس x86_64 (أوبونتو 22.04+ / glibc 2.35+).",
        ],
    },
    {
        "emoji": "🎨",
        "title": "محرر الصور",
        "description": (
            "احتواء وقلب وتلوين الصور. احفظ ضبطك المفضل كإعداد مسبق قابل لإعادة الاستخدام، "
            "وطبّقه على مجلد كامل في وضع الدُفعات."
        ),
        "steps": [
            "اختر صورة واحدة، أو فعّل 'وضع الدُفعات' لإضافة عدة صور.",
            "حدّد العرض × الارتفاع، واختر تغطية / ملء / توسيط / تمديد، وحدّد لون الخلفية لأنماط الإطار.",
            "فعّل القلب الأفقي أو الرأسي عند الحاجة.",
            "اختر فلتراً (تباين نابض، ضوء القمر، الساعة الذهبية…) واضبط الشدّة.",
            "فعّل 'تعديلات اللون' للتحكم في السطوع والتباين والتشبع والصبغة والظلال والإبرازات.",
            "استخدم بطاقة 'التحسين' لإصلاحات بأسلوب فوتوشوب: فعّل 'تحسين تلقائي' لإصلاح بنقرة واحدة، أو اضبط التعريض وإزالة الضباب والحيوية والوضوح وتقليل التشويش وحدّة قناع عدم الحدّة.",
            "للتعديلات الموضعية افتح 'تعديلات موضعية (أقنعة)': انقر 'إضافة قناع' واختر نوعاً — دائري (إهليلج قابل للتدوير)، تدرّج خطّي، نطاق لوني (قطّارة)، نطاق إضاءة (تحديد حسب السطوع)، أو فرشاة (ارسم بحرّية على المعاينة). ضعه ثم عدّل تلك المنطقة فقط — بما فيها الوضوح وإزالة الضباب والحدّة والضبابية. استخدم 'الدمج' (طرح / تقاطع) لبناء تحديدات دقيقة من عدة أقنعة، وفعّل 'إظهار طبقة القناع' لترى ما يحدّده كل قناع بالضبط.",
            "انقر 'حفظ الحالي كإعداد مسبق…' لحفظ الضبط؛ تُخزَّن الإعدادات في مجلد المستخدم وتُحمَّل فوراً.",
            "انقر 'تطبيق التعديلات' — يولّد الملف <name>_edited.<ext> في الوضع الفردي، ويعالج كامل القائمة في الدُفعات.",
        ],
        "tips": [
            "المحرر منظَّم في تبويبات فرعية — تحويل، ألوان، تحسين، أقنعة، إعدادات مسبقة، خلفية — بدّل بينها من الشريط في الأعلى. الإدخال والمعاينة والإخراج تبقى ظاهرة في كل تبويب.",
            "تبويب الألوان فيه منحنى تدرّج — اسحب النقاط لإعادة تشكيل الإبرازات والدرجات الوسطى والظلال، انقر مكاناً فارغاً لإضافة نقطة، وانقر مزدوجاً لحذفها. كل تعديل قابل للتراجع بـ Ctrl+Z (والإعادة بـ Ctrl+Y).",
            "شريط الشدّة يمزج الفلتر مع تعديلاتك اليدوية — ضعه على 0٪ لمقارنة قبل/بعد.",
            "نمط التوسيط لا يغيّر مقاس الصورة الأصلية — مفيد للحفاظ على دقة البكسل داخل لوحة بلون خلفية.",
            "نصائح التحسين: 'الحيوية' تحمي ألوان البشرة أفضل من 'التشبع'؛ 'الوضوح' يضيف قوة التباين المحلي؛ 'إزالة الضباب' تنقذ الصور الباهتة والضبابية.",
            "الأقنعة غير إتلافية وتتراكم بالترتيب — 'عكس' يقلب القناع، و'العتامة' ترفع أثره كاملاً أو تخفضه، ورفع 'تنعيم الحواف' يعطي مزجاً ناعماً وسلساً.",
            "تحفظ الإعدادات المسبقة كل عناصر التحكم: الاحتواء والقلب والتحسين والفلتر والشدّة والأقنعة وقيم التعديل.",
            "كل قائمة ملفات متعددة لها عرضان: «قائمة» و«شبكة»، والشبكة تعرض معاينة صغيرة لكل ملف. اسحب الملفات لتحديد الترتيب، واستخدم «استبدال» لتبديل ملف بآخر في المكان نفسه.",
        ],
    },
    {
        "emoji": "🎬",
        "title": "مُحسِّن الفيديو بالذكاء الاصطناعي",
        "description": (
            "كبّر الفيديو 2× أو 4× باستخدام Real-ESRGAN. يعمل الذكاء الاصطناعي على كل إطار، "
            "لذا المهمة طويلة لكنها قابلة للاستئناف بالكامل — أوقفها متى شئت وتابع من حيث توقفت."
        ),
        "steps": [
            "أول مرة: انقر 'تثبيت النموذج' في الشريط (يشارك نموذج مُحسِّن الصور — تثبيت أحدهما يثبّت كليهما).",
            "انقر 'استعراض' واختر فيديو. سيظهر سطر بدقته وعدد إطاراته ومدته.",
            "اختر معامل التكبير — يُنصح بـ 2× للفيديو.",
            "اختر النموذج — سريع (خفيف، الأفضل لمعظم الفيديوهات) أو جودة (أثقل، أوضح) أو جودة عالية (FlashVSR، أكثر التفاصيل طبيعية؛ يحتاج كرت NVIDIA بذاكرة 16 جيجابايت).",
            "الجودة العالية، أول مرة: انقر 'تنزيل' تحت قائمة النماذج (حوالي 7 جيجابايت لمرة واحدة). إذا كان الخيار باهتاً، فالسطر تحته يوضح السبب.",
            "حدد مسار الإخراج أو اتركه فارغاً لـ <الاسم>_upscaled_x2.mp4 بجوار المصدر.",
            "انقر 'تكبير الفيديو' (أو Ctrl+Enter). راقب تقدّم الإطارات والوقت المتبقي المقدّر.",
        ],
        "tips": [
            "الأفضل للمقاطع القصيرة. مقطع مدته دقيقة واحدة يعني عدة دقائق من عمل كرت الشاشة؛ والأفلام الكاملة قد تستغرق ساعات.",
            "يُحفظ التقدم إطاراً بإطار. إذا أُغلق التطبيق أو نام الجهاز، شغّله مرة أخرى بنفس الإعدادات للاستئناف.",
            "كرت شاشة CUDA ضروري — التكبير على المعالج يستغرق ساعات لكل دقيقة فيديو.",
            "يتحقق المسار من المساحة الحرة على القرص أولاً: تحتاج الإطارات المستخرَجة مساحة مؤقتة، وسيتوقف مبكراً إذا كان القرص ممتلئاً.",
            "هو نموذج يعمل لكل إطار، لذا قد تظهر اهتزازات طفيفة في اللقطات الحية المليئة بالضوضاء. الفيديو الرقمي النظيف والرسوم المتحركة تبدو أفضل.",
            "يُرمَّز الفيديو النهائي بمُرمِّز كرت الشاشة (NVENC) عند توفّره، ويُحتفَظ بالصوت الأصلي.",
            "الجودة العالية تعمل بالكامل على كرت الشاشة وتُخرج حتى 1080p تقريباً. تسألك قبل البدء مع تقدير للوقت؛ أغلق الألعاب والبرامج الثقيلة على كرت الشاشة أولاً. لا يمكن استئنافها.",
        ],
    },
    {
        "emoji": "🪄",
        "title": "ترميم الصور بالذكاء الاصطناعي",
        "description": (
            "ترميم من مرحلتين للصور القديمة/التالفة: تلوين الأبيض والأسود، "
            "ثم إعادة بناء الوجوه بـ RestoreFormer++. تفريغ صارم لذاكرة الـ VRAM بين المرحلتين. "
            "لتكبير الدقة، مرّر النتيجة عبر تبويب 'مكبّر الذكاء الاصطناعي'."
        ),
        "steps": [
            "أول مرة: انقر 'تثبيت النموذج'. يُثبِّت المثبِّت تلقائيًا torch_runtime → مكبّر الذكاء الاصطناعي → ترميم الصور.",
            "استعرض صورة تالفة أو بالأبيض والأسود.",
            "ضع علامة على المراحل المطلوبة — تلوين، إصلاح الوجوه. أو كلاهما.",
            "إذا فعّلت التلوين، اضبط شريط الإشباع (Zhang 2016 باهت افتراضيًا — 130–150٪ طبيعي، 180٪+ زاهٍ).",
            "اترك شريط الحفاظ على الوجه الأصلي على 0٪ لترميم كامل؛ ارفعه لمزج الوجه الأصلي إذا بدت النتيجة مختلفة كثيرًا.",
            "انقر 'ترميم الصورة'. مرّر النتيجة عبر تبويب 'مكبّر الذكاء الاصطناعي' إذا أردت دقة أعلى.",
        ],
        "tips": [
            "تعمل المراحل بالترتيب تلوين → وجوه؛ تُحمَّل النماذج وتُشغَّل ثم تُفرَّغ بين كل مرحلة لتنجو بطاقة 8 GB.",
            "يستخدم التلوين نموذج cv2.dnn Caffe من OpenCV (Zhang 2016) — بدون حزم pip إضافية، أوزان ~123 ميجابايت تُنزَّل تلقائيًا عند أول تشغيل.",
            "شريط الإشباع تجميلي بحت — يضرب قناة S في HSV. حقل ab الأصلي لا يتغير، لكن الألوان الباهتة (مثل البشرة والخضرة) تبدو أكثر طبيعية.",
            "يستخدم إصلاح الوجوه RestoreFormer++ مع كشف RetinaFace — يعمل مع عدة وجوه في الصورة.",
            "التكبير مقصود ألا يكون هنا — تبويب 'مكبّر الذكاء الاصطناعي' المخصّص يتولّاه (Real-ESRGAN x2/x4 مع التقطيع).",
            "وضع المعالج يعمل لكنه يستغرق دقائق لكل مرحلة. يُنصح بشدّة بكرت NVIDIA مع نسخة CUDA.",
        ],
    },
    {
        "emoji": "🗂️",
        "title": "قواعد المجلدات",
        "description": (
            "قواعد «إذا حدث هذا فافعل ذلك» تنظّم مجلداتك عنك: نقل الفواتير من "
            "التنزيلات، إعادة تدوير الملفات المؤقتة القديمة، إزالة بيانات EXIF من الصور "
            "المحفوظة على سطح المكتب. لا شيء يعمل حتى تفعّله."
        ),
        "steps": [
            "افتح قواعد المجلدات (Ctrl+Shift+R) وانقر «إضافة قاعدة».",
            "اختر المجلد المراد مراقبته، ثم حدّد أنواع الملفات — الصور، الفيديو، المستندات وغيرها. لا حاجة لكتابة الامتدادات.",
            "يمكنك إضافة نمط اسم مثل invoice* أو نطاق حجم أو عمر مثل «أقدم من 30 يومًا».",
            "اختر الإجراء: نقل، نسخ، حذف إلى سلة المحذوفات، أو إزالة بيانات EXIF.",
            "انقر «معاينة ما سيحدث». هذا تشغيل تجريبي — يعرض كل ملف ستلمسه القاعدة دون تغيير أي شيء.",
            "راضٍ عن النتيجة؟ فعّل القاعدة، ثم شغّل «تشغيل القواعد تلقائيًا في الخلفية».",
        ],
        "tips": [
            "مفتاحان معطّلان افتراضيًا: المفتاح الرئيسي ومربع كل قاعدة. لا تعمل أي قاعدة بالخطأ.",
            "الحذف يذهب إلى سلة المحذوفات، ولا يُمحى من القرص مباشرة.",
            "«تراجع عن آخر ١٠» يعيد الملفات المنقولة إلى مكانها ويزيل النسخ.",
            "الملفات التي ما زالت تُنزَّل (.crdownload و.part) تُتخطّى، وتنتظر القواعد بضع ثوانٍ بعد هدوء المجلد.",
            "النقل لا يستبدل أي ملف — تعارض الأسماء يصبح «name (1).pdf».",
            "مرّر المؤشر فوق قاعدة في القائمة لرؤية وصفها الكامل عندما تكون المسارات طويلة.",
        ],
    },
    {
        "emoji": "🔎",
        "title": "البحث عن الملفات",
        "description": (
            "ابحث في كل الملفات والمجلدات على جهازك من أي مكان — اضغط "
            "Ctrl+Shift+F حتى وVidel مصغّر."
        ),
        "steps": [
            "اضغط Ctrl+Shift+F وابدأ بكتابة الاسم.",
            "المطابقات التامة أولًا، ثم الأسماء التي تبدأ بما كتبت، ثم الباقي — مجمّعة حسب القرص.",
            "Enter يفتح النتيجة المحددة؛ Esc يغلق نافذة البحث.",
            "أول مرة فقط: اذهب إلى الإعدادات ← بحث الملفات وانقر «فهرسة» لكل قرص غير C:.",
        ],
        "tips": [
            "القرص C: يغطيه بحث Windows. الأقراص الأخرى يفهرسها Videl بنفسه — حوالي 30 ثانية لكل قرص، مرة واحدة.",
            "بعد الفهرسة الأولى يبقى الفهرس محدّثًا تلقائيًا مع إضافة الملفات وحذفها. لا حاجة لإعادة الفهرسة.",
            "زر «إعادة فهرسة» موجود إن أردت إعادة بناء نظيفة مضمونة.",
            "هذا يبحث في ملفاتك. أما Ctrl+K فيبحث في أدوات Videl.",
        ],
    },
    {
        "emoji": "🖥️",
        "title": "أدوات الشاشة",
        "description": (
            "أربع أدوات تعمل فوق أي نافذة حتى وVidel مصغّر: تثبيت نافذة في المقدمة، "
            "نسخ نص من الشاشة، التكبير والرسم أثناء العرض، واختيار لون."
        ),
        "steps": [
            "التثبيت في المقدمة — Ctrl+Shift+T يثبّت النافذة التي تنظر إليها فوق كل شيء. اضغط مرة أخرى لإلغاء التثبيت. يعمل على Videl أيضًا.",
            "استخراج النص — Ctrl+Shift+X ثم اسحب مربعًا حول أي نص. يُنسخ إلى الحافظة.",
            "التكبير والرسم — Ctrl+Alt+Z يجمّد الشاشة ويكبّرها، مع شريط أدوات في الأعلى للقلم والتحريك والممحاة والألوان وحجم القلم.",
            "استخدم العجلة للتكبير نحو المؤشر — ثم يبقى العرض ثابتًا. للتنقل استخدم أداة التحريك أو زر الفأرة الأوسط، أو اضغط مطولًا على المسافة واسحب.",
            "منتقي الألوان — Ctrl+Shift+B ثم انقر أي بكسل. يُنسخ رمز اللون ويُرسل إلى لوحة الألوان.",
        ],
        "tips": [
            "النوافذ المثبّتة تُحرَّر عند إغلاق Videl، فلا يبقى شيء عالقًا في المقدمة.",
            "تبقى الرسومات ملتصقة بما أحطته أثناء التكبير والتنقل. مرّر المؤشر فوق أي زر في الشريط لرؤية اختصاره.",
            "استخراج النص يحتاج مكوّن OCR؛ سيخبرك Videl إن كان غير مثبّت.",
            "يمكن تغيير كل اختصار هنا من الإعدادات ← الاختصارات.",
        ],
    },
    {
        "emoji": "👾",
        "title": "فن البكسل",
        "description": (
            "حوّل صورة أو GIF أو فيديو إلى فن بكسل كلاسيكي. تتحدّث المعاينة "
            "مع تحريك كل شريط."
        ),
        "steps": [
            "اسحب صورة أو GIF أو فيديو إلى الأداة، أو انقر استعراض.",
            "اضبط حجم البكسل — الكتل الأكبر تبدو أكثر كلاسيكية.",
            "اختر لوحة ألوان: التلقائي يبنيها من صورتك، أو اختر Game Boy وPICO-8 وCommodore 64 وغيرها.",
            "مع التلقائي، حدّد عدد الألوان. الألوان الأقل تبدو أقرب لفن البكسل الحقيقي.",
            "يمكنك إضافة تنقيط: المنتظم يعطي النقش المتقاطع الكلاسيكي، وFloyd-Steinberg تدرّجات ناعمة.",
            "انقر إنشاء فن البكسل. تُحفظ النتيجة بجانب الأصل باسم name_pixel.",
        ],
        "tips": [
            "لوحة الألوان أهم من حجم البكسل: جرّب ٨–١٦ لونًا أولًا.",
            "Game Boy والتدرّج الرمادي يعتمدان على السطوع مثل الشاشات الحقيقية، فتبقى أي صورة واضحة.",
            "ملفات GIF والفيديو تستخدم لوحة واحدة للمقطع كله، فلا تومض الألوان بين الإطارات. ويحتفظ الفيديو بصوته.",
            "الصور الشفافة تحتفظ بشفافية حادة الحواف، جاهزة للاستخدام كشخصيات ألعاب.",
            "ألغِ «الحفاظ على الحجم الأصلي» لحفظ النسخة الصغيرة — بكسل واحد لكل كتلة.",
        ],
    },
    {
        "emoji": "🔑",
        "title": "Videl Pro وترخيصك",
        "description": (
            "كل الأدوات المجانية بلا حدود لملف واحد في كل مرة. أدوات Pro (النسخ النصي، وعزل الصوت، "
            "والتكبير بالذكاء الاصطناعي، واستعادة الصور، وقاطع الصمت) ودفعات الملفات الكثيرة تتشارك "
            "3 تشغيلات مجانية يوميًا؛ ويزيل Pro الحدود. تديره من الإعدادات ← الترخيص."
        ),
        "steps": [
            "افتح الإعدادات ← الترخيص، أو اضغط احصل على Pro عندما تتوقف أداة Pro.",
            "اضغط ابدأ تجربة 7 أيام لفتح كل أدوات Pro لمدة أسبوع، مرة واحدة لكل جهاز.",
            "للشراء، اضغط اشترِ Pro، واختر شهري أو سنوي وطريقة الدفع، واكتب اسمك وبريدك أو هاتفك.",
            "أرسل المبلغ الظاهر إلى الرقم الظاهر، واكتب رمز الطلب في ملاحظة التحويل.",
            "اكتب رقم العملية في Videl واضغط أرسل الرقم. يعمل Pro تلقائيًا بعد تأكيد الدفع.",
            "على جهاز ثانٍ، اضغط لدي مفتاح ترخيص والصق المفتاح من صفحة الترخيص على الجهاز الأول.",
        ],
        "tips": [
            "يعمل الترخيص على جهازين. حرّر أحدهما من صفحة الترخيص لنقله، حتى 3 مرات في السنة.",
            "يحتاج Pro إلى الإنترنت مرة كل 14 يومًا ليبقى مفعّلًا. لا تُمسّ ملفاتك وإعداداتك إذا توقف.",
            "لا يوجد إنترنت إطلاقًا؟ أرسل لنا رمز الجهاز من صفحة الترخيص؛ نرسل لك ملفًا تستورده هناك.",
            "التجديد المبكر يضيف المدة الجديدة فوق المتبقي.",
            "الدفعة المجانية في تحويل الوسائط أو محرر الصور أو العلامة المائية الجماعية أو إزالة البيانات الوصفية تصل إلى 10 ملفات وتُحسب تشغيلًا واحدًا. تعرض الشارة في الأعلى التشغيلات المتبقية اليوم.",
            "قواعد المجلدات وإطارات TIFF بعمق 16 بت ونموذجا الخلفية «الأفضل» و«بورتريه» متاحة في Pro فقط.",
            "مجمّع الصور مجاني بدقة 720p وحتى 4 صور وفيديوهات مع علامة Videl صغيرة. يضيف Pro دقة 1080p وأي عدد من العناصر وتخطيط 3 × 3، بلا علامة.",
        ],
    },
    {
        "emoji": "🔳",
        "title": "مولّد رموز QR",
        "description": (
            "أنشئ رمز QR لنص أو رابط أو شبكة Wi-Fi أو جهة اتصال أو بريد أو رسالة SMS "
            "أو صورة، بألوانك، أو اقرأ الرموز في صورة."
        ),
        "steps": [
            "من إنشاء، اختر نص أو رابط أو Wi-Fi أو جهة اتصال أو بريد أو رسالة SMS أو صورة.",
            "املأ الحقول. تتحدّث المعاينة أثناء الكتابة.",
            "للصورة، انقر تصفح واقرأ التنبيه ثم انقر رفع الصورة. يفتح الرمز الصورة على أي هاتف.",
            "من المظهر، اختر لون الرمز (لون واحد، أو تدرّج خطي أو شعاعي بلون بداية ولون نهاية) والخلفية والشعار والنقاط المربعة أو الدائرية. تتغيّر المعاينة أثناء السحب في منتقي الألوان.",
            "اختر الحجم وانقر حفظ PNG، أو حفظ SVG للطباعة، أو نسخ الصورة للصقها في مكان آخر.",
            "لقراءة رمز، انتقل إلى قراءة وافتح صورة أو أفلتها أو الصقها (Ctrl+V)، أو انقر «التقاط من الشاشة» واسحب مربعاً حول الرمز.",
        ],
        "tips": [
            "تُنشأ الرموز وتُقرأ على جهازك. فقط الصورة التي ترفعها تُرسل إلى خادم Videl، بعد إزالة الموقع وبيانات الكاميرا منها.",
            "تُحذف الصور المرفوعة بعد 30 يومًا. يحذفها زر حذف من الخادم قبل ذلك، ويحفظ زر نسخ رابط الحذف رابطاً يحذفها حتى بعد إغلاق Videl.",
            "رمز Wi-Fi يتيح للضيوف الاتصال بشبكتك بالمسح، دون كتابة كلمة المرور.",
            "النقاط المربعة هي الأسهل قراءة. استخدم الدائرية للمظهر، وجرّب الرمز بهاتف.",
            "استخدم لونًا داكنًا للرمز على خلفية فاتحة. ينبّهك Videl إذا كان زوج الألوان قد لا يُقرأ.",
            "الرابط بدون https:// تُضاف إليه، لتفتحه الهواتف كصفحة ويب.",
            "بعض كاميرات الهواتف تفتح العنوان فقط من رمز البريد. تطبيقات المسح وعدسة Google تملأ عادةً الموضوع والرسالة أيضاً.",
        ],
    },
]


# Map each tutorial entry index → MainWindow section id.
# None = entry is general (no per-tool section), e.g. tips, shortcuts.
_TUTORIAL_SECTION_IDS: list[str | None] = [
    "download",        # 0  Media Download
    "convert",         # 1  Convert Media
    "trim",            # 2  Trim Media
    "document",        # 3  Document Convert
    "gif",             # 4  GIF Creator
    "compress",        # 5  Compress Media
    "spatial",         # 6  Transform Media
    "mux",             # 7  Audio Mux
    "merge",           # 8  Merge Videos
    "collage",         # 9  Collage
    "watermark",       # 10 Watermark
    "frame_grabber",   # 11 Frame Grabber
    "palette",         # 12 Hex Palette
    "vocal_isolator",  # 13 Vocal Isolator
    "bg_eraser",       # 14 BG Eraser
    "upscaler",        # 15 AI Upscaler
    "scrub",           # 16 Metadata Scrubber
    "chunk",           # 17 Auto-Chunker
    "history",         # 18 History
    "settings",        # 19 Settings
    None,              # 20 Tips & Power Features
    None,              # 21 Keyboard Shortcuts
    "pdf_toolkit",     # 22 PDF Toolkit
    "jumpcut",         # 23 Jump-Cutter
    "subtitles",       # 24 Subtitles (burn-in)
    "transcript",      # 25 AI Transcript
    "bug_reporter",    # 26 Bug Reporter
    None,              # 27 Browser Extension (cross-cutting, no own section)
    None,              # 28 Smart Updater (cross-cutting, no own section)
    None,              # 29 Quick Open (Ctrl+K) — cross-cutting
    None,              # 30 Drag & Drop on Home — cross-cutting
    None,              # 31 Filter Tools by Category — cross-cutting
    None,              # 32 Linux & Cross-Platform — cross-cutting
    "image_editor",    # 33 Image Editor
    "video_upscaler",  # 34 AI Video Upscaler
    "photo_restore",   # 35 AI Photo Restore
    "folder_rules",    # 36 Folder Rules
    None,              # 37 Find Files (global overlay, no section)
    None,              # 38 Screen Tools (global overlays, no section)
    "pixel_art",       # 39 Pixel Art
    None,              # 40 Videl Pro and your license (Settings → License)
    "qr",              # 41 QR Generator
]


def _get_tutorial_data() -> list:
    return _TUTORIAL_DATA_AR if I18n.instance().is_rtl else _TUTORIAL_DATA_EN


def get_tutorial_entry(section_id: str) -> dict | None:
    """Return the localized tutorial entry for a given section id, or None if no match."""
    data = _get_tutorial_data()
    for idx, sid in enumerate(_TUTORIAL_SECTION_IDS):
        if sid == section_id and idx < len(data):
            return data[idx]
    return None


def _build_entry_body(data: dict, parent: QWidget | None = None) -> QWidget:
    """Render description + steps + tips for a single tutorial entry into a QWidget."""
    container = QWidget(parent)
    v = QVBoxLayout(container)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(10)

    desc = QLabel(data["description"])
    desc.setWordWrap(True)
    desc.setObjectName("TextSecondary")
    v.addWidget(desc)

    steps = data.get("steps", [])
    if steps:
        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setObjectName("Separator")
        sep.setFixedHeight(1)
        v.addWidget(sep)

        hdr_lbl = QLabel(tr("tut_how_to_use_hdr"))
        hdr_lbl.setStyleSheet(
            "font-size: 10px; font-weight: bold; letter-spacing: 1px; color: #8B949E;"
        )
        v.addWidget(hdr_lbl)

        is_rtl = I18n.instance().is_rtl
        for i, step in enumerate(steps, 1):
            row = QHBoxLayout()
            row.setSpacing(10)
            row.setContentsMargins(0, 0, 0, 0)
            num = QLabel(f"{i}.")
            num.setFixedWidth(18)
            num.setStyleSheet("color: #3B82F6; font-weight: bold;")
            num.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
            row.addWidget(num)
            lbl = QLabel(step)
            lbl.setWordWrap(True)
            lbl.setObjectName("TextSecondary")
            if is_rtl:
                lbl.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
                if step and not ('؀' <= step[0] <= 'ۿ'):
                    lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop)
            row.addWidget(lbl, 1)
            v.addLayout(row)

    tips = data.get("tips", [])
    if tips:
        tip_frame = QFrame()
        tip_frame.setObjectName("TipBox")
        tip_frame.setStyleSheet(
            "QFrame#TipBox {"
            "  background-color: rgba(59,130,246,0.07);"
            "  border-left: 3px solid #3B82F6;"
            "  border-radius: 4px;"
            "}"
        )
        tip_v = QVBoxLayout(tip_frame)
        tip_v.setContentsMargins(12, 8, 12, 8)
        tip_v.setSpacing(4)
        prefix = tr("tut_tip_prefix")
        for tip in tips:
            t = QLabel(f"{prefix}{tip}")
            t.setWordWrap(True)
            t.setObjectName("TextSecondary")
            tip_v.addWidget(t)
        v.addWidget(tip_frame)

    return container


class HelpDialog(QDialog):
    """Modal popup showing one tutorial entry — used by per-tab help buttons."""

    def __init__(self, entry: dict, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{entry['emoji']}  {entry['title']}")
        self.resize(640, 600)
        self.setModal(True)
        # Drop native title bar so the only header is the custom "Card" row
        # below — previously users saw two stacked headers + two ✕ buttons.
        self.setWindowFlags(
            Qt.WindowType.Dialog
            | Qt.WindowType.FramelessWindowHint
        )

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Title bar inside the dialog
        title_row = QFrame()
        title_row.setObjectName("Card")
        tr_lay = QHBoxLayout(title_row)
        tr_lay.setContentsMargins(20, 14, 20, 14)
        tr_lay.setSpacing(10)
        emoji = QLabel(entry["emoji"])
        emoji.setStyleSheet("font-size: 22px;")
        emoji.setFixedWidth(32)
        tr_lay.addWidget(emoji)
        title = QLabel(entry["title"])
        title.setStyleSheet("font-size: 16px; font-weight: bold;")
        tr_lay.addWidget(title)
        tr_lay.addStretch()
        close_btn = QPushButton("✕")
        close_btn.setFlat(True)
        close_btn.setFixedSize(28, 28)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.accept)
        tr_lay.addWidget(close_btn)
        outer.addWidget(title_row)
        # Allow click-drag on the custom title bar since the OS title bar is gone.
        self._drag_offset = None
        title_row.mousePressEvent = self._title_press  # type: ignore[assignment]
        title_row.mouseMoveEvent = self._title_move    # type: ignore[assignment]
        title_row.mouseReleaseEvent = self._title_release  # type: ignore[assignment]

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        body = _build_entry_body(data=entry)
        body_wrap = QWidget()
        wrap_v = QVBoxLayout(body_wrap)
        wrap_v.setContentsMargins(20, 12, 20, 20)
        wrap_v.addWidget(body)
        wrap_v.addStretch(1)
        scroll.setWidget(body_wrap)
        outer.addWidget(scroll, 1)

        if I18n.instance().is_rtl:
            self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)

    def _title_press(self, ev) -> None:
        if ev.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = ev.globalPosition().toPoint() - self.frameGeometry().topLeft()
            ev.accept()

    def _title_move(self, ev) -> None:
        if self._drag_offset is not None and ev.buttons() & Qt.MouseButton.LeftButton:
            self.move(ev.globalPosition().toPoint() - self._drag_offset)
            ev.accept()

    def _title_release(self, ev) -> None:
        self._drag_offset = None
        ev.accept()


def open_help_for_section(section_id: str, parent: QWidget | None = None) -> bool:
    """Open the HelpDialog for a section id. Returns True if a matching entry exists."""
    entry = get_tutorial_entry(section_id)
    if entry is None:
        return False
    dlg = HelpDialog(entry, parent=parent)
    dlg.exec()
    return True


class TutorialSection(QScrollArea):
    """Scrollable how-to guide covering all app features."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self._content_widget: QWidget | None = None
        self._rebuild()

    def _rebuild(self) -> None:
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(18)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        layout.addWidget(self._build_welcome())
        for entry in _get_tutorial_data():
            layout.addWidget(self._build_card(entry))

        self.setWidget(content)
        self._content_widget = content

    def retranslate_ui(self) -> None:
        self._rebuild()

    @staticmethod
    def _card() -> QFrame:
        f = QFrame()
        f.setObjectName("Card")
        return f

    def _build_welcome(self) -> QFrame:
        card = self._card()
        v = QVBoxLayout(card)
        v.setContentsMargins(24, 20, 24, 20)
        v.setSpacing(8)

        title = QLabel(tr("tut_welcome_title"))
        title.setStyleSheet("font-size: 18px; font-weight: bold; color: #3B82F6;")
        v.addWidget(title)

        body = QLabel(tr("tut_welcome_body"))
        body.setWordWrap(True)
        body.setObjectName("TextSecondary")
        v.addWidget(body)

        return card

    def _build_card(self, data: dict) -> QFrame:
        card = self._card()
        v = QVBoxLayout(card)
        v.setContentsMargins(24, 18, 24, 18)
        v.setSpacing(10)

        steps = data.get("steps", [])
        tips = data.get("tips", [])
        has_body = bool(steps or tips)

        # Clickable header (emoji + title + chevron)
        header_frame = QFrame()
        header_frame.setObjectName("TutHeader")
        hdr = QHBoxLayout(header_frame)
        hdr.setContentsMargins(0, 0, 0, 0)
        hdr.setSpacing(10)
        emoji = QLabel(data["emoji"])
        emoji.setStyleSheet("font-size: 20px;")
        emoji.setFixedWidth(32)
        hdr.addWidget(emoji)
        title = QLabel(data["title"])
        title.setStyleSheet("font-size: 14px; font-weight: bold;")
        hdr.addWidget(title)
        hdr.addStretch()
        chevron = QLabel("▸") if has_body else QLabel("")
        chevron.setStyleSheet("color: #8B949E; font-size: 12px;")
        hdr.addWidget(chevron)
        v.addWidget(header_frame)

        # Description (always visible)
        desc = QLabel(data["description"])
        desc.setWordWrap(True)
        desc.setObjectName("TextSecondary")
        v.addWidget(desc)

        if not has_body:
            return card

        # Collapsible body container
        body = QWidget()
        body_v = QVBoxLayout(body)
        body_v.setContentsMargins(0, 0, 0, 0)
        body_v.setSpacing(10)

        # Steps
        if steps:
            sep = QFrame()
            sep.setFrameShape(QFrame.Shape.HLine)
            sep.setObjectName("Separator")
            sep.setFixedHeight(1)
            body_v.addWidget(sep)

            hdr_lbl = QLabel(tr("tut_how_to_use_hdr"))
            hdr_lbl.setStyleSheet(
                "font-size: 10px; font-weight: bold; letter-spacing: 1px; color: #8B949E;"
            )
            body_v.addWidget(hdr_lbl)

            is_rtl = I18n.instance().is_rtl
            for i, step in enumerate(steps, 1):
                row = QHBoxLayout()
                row.setSpacing(10)
                row.setContentsMargins(0, 0, 0, 0)
                num = QLabel(f"{i}.")
                num.setFixedWidth(18)
                num.setStyleSheet("color: #3B82F6; font-weight: bold;")
                num.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
                row.addWidget(num)
                lbl = QLabel(step)
                lbl.setWordWrap(True)
                lbl.setObjectName("TextSecondary")
                if is_rtl:
                    lbl.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
                    if step and not ('؀' <= step[0] <= 'ۿ'):
                        lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop)
                row.addWidget(lbl, 1)
                body_v.addLayout(row)

        # Tips
        if tips:
            tip_frame = QFrame()
            tip_frame.setObjectName("TipBox")
            tip_frame.setStyleSheet(
                "QFrame#TipBox {"
                "  background-color: rgba(59,130,246,0.07);"
                "  border-left: 3px solid #3B82F6;"
                "  border-radius: 4px;"
                "}"
            )
            tip_v = QVBoxLayout(tip_frame)
            tip_v.setContentsMargins(12, 8, 12, 8)
            tip_v.setSpacing(4)
            prefix = tr("tut_tip_prefix")
            for tip in tips:
                t = QLabel(f"{prefix}{tip}")
                t.setWordWrap(True)
                t.setObjectName("TextSecondary")
                tip_v.addWidget(t)
            body_v.addWidget(tip_frame)

        body.setVisible(False)
        v.addWidget(body)

        # Wire click toggle on header + description
        header_frame.setCursor(Qt.CursorShape.PointingHandCursor)
        desc.setCursor(Qt.CursorShape.PointingHandCursor)

        def _toggle(_event=None):
            vis = not body.isVisible()
            body.setVisible(vis)
            chevron.setText("▾" if vis else "▸")

        header_frame.mousePressEvent = _toggle
        desc.mousePressEvent = _toggle

        return card

        return card
