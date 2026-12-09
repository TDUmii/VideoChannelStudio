# VideoChannel Studio interface

The product is a native Windows task workspace. User delegated implementation and presentation choices; no web or mobile brand is imposed on the desktop flow.

## Direction

Operate mode: a familiar media workbench with a persistent left navigation rail, a large data/work area, a selected-file preview and a serial job queue. White tables and muted blue-gray surfaces keep the actual media and measured results primary. The initial viewport exposes import, selection and preview, followed by one primary **Tự động dựng** action and a secondary **Chỉnh sửa video** action. Diagnostic and bulk tools remain in the secondary **Công cụ khác** menu. The signature interaction is selecting sources once, reviewing picture and audio choices, then exporting to a channel.

## Native conventions

- Segoe UI, native text selection, keyboard focus and Windows file dialogs.
- 1280×840 initial size; minimum 1050×700. Splitter separates library and preview. Render controls scroll at reduced heights.
- Navigation uses a dark blue rail (#172a3b); content background #f3f5f8; primary action #215d87; body ink #213344.
- One primary action per task. Progress, errors and empty states explain the next step. No animated decoration.
- Status distinguishes local processing from user-entered account events. A changed file hash is never labelled as a new original or guaranteed accepted upload.
- Authored Qt line icons identify navigation and actions; 18-21 px icons keep text labels. Primary actions use white strokes on blue. The application has a matching multi-resolution Windows ICO, with no emoji or remote icon dependency.

## Verification scope

Native Qt tests cover seven pages, control callbacks, minimum-size layout, real source media and job completion. Captures are in `tests_output/gui`. Shipped EXE receives a separate runtime and native UI check before delivery. Web CSS detectors do not apply to this native Qt interface.

## Version 1.1 workflow extension

The library adds one batch-export entry point beside source actions. A native dialog shows channel selection, planned output count, restricted title placeholders and common trim bounds. Each source remains independent. Queue retry and history import are inline actions. Settings expose automatic import/comparison with factual descriptions. Existing tables, spacing, colors and navigation remain the visual authority.

## Version 1.2 direct downloaded-video flow

The source-to-export entry point introduced in 1.2 now uses the 1.3.0 flow below. Results keep a modification manifest and optional automatic source/output comparison. No platform acceptance score is shown.

## Version 1.3.0 picture, audio and export flow

The native dialog opens at 860x760 with a 700x650 minimum. Selected-source count and channel selection stay above three labelled tabs: **Hình ảnh**, **Âm thanh**, **Xuất**. Back, Next, step count, Cancel and the primary export action stay in a fixed footer; each tab can scroll at smaller heights. Direct tab selection supports revisiting settings without a rigid wizard.

- Hình ảnh defaults to the complete source image on a blurred background and high-quality encoding. Only the background fill is blurred. Plain and caption-frame layouts remain choices. Optional title/caption fields are revealed on request. The app does not reorder scenes automatically or promise lossless reencoding.
- Âm thanh offers editable transcription, voice selection, AI generation and explicit listening. Missing speech resources have a factual availability message. Transcription and voice creation are queued local jobs; the dialog remains open. The user reviews recognized words before pressing Create voice. The first selected source provides transcription; the same audio recipe applies to all selected outputs.
- Voice replacement sets the gain of the entire source audio to zero by default and explains that original music/effects are muted too. Users may increase source gain. This is not source separation. A table holds up to eight additional audio files with gain, start time, loop and fade values, validated before queuing.
- Xuất keeps source dimensions/FPS by default, exposes deliberate trim bounds and retains optional subtitle/replacement-file and output-check controls. The high-quality preset prioritizes detail while still reencoding.

The shipped standard voice is **Tiếng Việt - VAIS1000 (offline)** via Piper 1.9.0 on CPU. Recognition uses FFmpeg whisper.cpp and Silero VAD; version 1.5 adds large-v3-turbo Q5_0 for accurate mode and keeps base multilingual for fast mode. Neither recognition correctness nor original speaker identity is implied. The 1.3 offline flow did not upload scripts/media or download speech resources during use; version 1.6 adds explicit text-only online Google translation and Filipino narration.

## Version 1.3.0 UI verification

`test_ui_speech.py` uses an explicitly labelled synthetic controller fixture to exercise the three tabs, icon rendering, source gain defaults, transcription/voice callbacks, audio recipe validation and queued export options. It also checks that late results cannot replace another dialog's content, that user edits survive pending speech jobs, that outdated generated voices are not attached, and that history imports only existing clean/render video outputs. Captures at a 1050x700 main window and 700x650 dialog were visually reviewed. These checks verify the interface contract; actual ASR, synthesis and packaged EXE behavior require their separate runtime checks. Evidence is in `tests_output/v1_3_ui/ui_verification.json` and adjacent PNGs.

## Version 1.4.0 automatic preview workbench

The library primary **Tự động dựng** button consumes the existing multi-selection directly and opens the durable **Dựng tự động** page. Previous navigation indexes and the manual three-tab editor remain intact. The sidebar uses a shortened label to fit the existing 207 px rail; the content heading reads **Tự động & xem trước**.

A source table sits above a vertical splitter. It exposes processing state, AI/source audio, content review and warning summaries. Ctrl/Shift multi-selection survives draft refreshes. Below it, a native media player and source/result toggle sit beside the selected video's editable transcript, regeneration action and per-version content-review checkbox. A paused frame is shown as a native image, making the reviewed image visible in resize/capture states. Playback is user initiated and pauses when navigating away. Channels and selected/all-ready export stay in the footer at both 1280x840 and 1050x700.

Each row owns its script and review state. Any dirty transcript blocks export of that row; regenerated media invalidates the prior review. Newer edits survive a late regeneration result. AI rows require explicit content review. Source-audio fallback rows show the reason and do not imply that recognition succeeded. A primary selected export and secondary all-ready export use exact reviewed IDs; pending/failed rows cannot be exported.

`test_auto_ui.py` uses a labelled synthetic controller and generated test media, receives decoded video frames from Qt, and checks single-click multi-source submission, independent text, source/result targeting, dirty/revision review guards, selected/all-ready export and fallback explanations. It also checks multi-selection preservation and editing during regeneration. A batched screenshot review at 1280x840 and 1050x700 corrected the sidebar label and introduced a paused-frame poster; one confirmation round found controls visible and usable. Evidence: `tests_output/v1_4_ui/ui_verification.json` and adjacent PNGs. The UI fixture does not prove actual ASR/TTS; integration and packaged checks supply that evidence separately.

## Version 1.5.0 production controls

The library adds one compact recognition row with accurate/fast profile, preprocessing and language, synchronized with the automatic page's recognition dropdown. Accurate is the default; profile names describe a model choice, not a correctness certificate. The automatic page preserves its split table/player/script layout, adding search, status filtering and a compact batch menu above the table. The summary counts actual active, ready, unreviewed, failed/cancelled and exported drafts. Hidden rows are excluded from export and batch actions.

Batch controls use selected eligible rows, or visible eligible rows if none are selected. Reprocessing uses current recognition settings while retaining manual per-video scripts; dirty local text blocks that action. Previous/Next and keyboard navigation move across visible rows without approving them. Actual preprocessing metadata exposes RMS before/after and a processed WAV listening action; unavailable metadata does not invent numbers. Source/result playback, revision-bound review and exact preview export remain unchanged.

`test_auto_ui.py` verifies synchronized options, one-click multiple-source submission, processing metadata/listening, filtered operation scope, retry/cancel/reprocess, dirty guards, per-version approval, navigation and native decoded preview. Captures at 1280x840 and 1050x700 are in `tests_output/v1_5_ui`. The UI fixture is labelled synthetic and does not certify speech recognition.

## Version 1.6.0 Philippines market audio

New runs default to Philippines / Google Filipino, while existing Vietnamese drafts retain their own market. Source language is a separate choice (auto, Vietnamese, Filipino/Tagalog, English). Market and duration policy are synchronized between Library and the automatic settings menu. The PH default permits a bounded final-frame hold to read the translated script fully; keep-duration remains explicit. The visible note explains that Google receives text for translation/TTS while video and source audio remain local.

The automatic editor names the Filipino target script and offers a collapsible read-only source transcript for comparison. A scrollable script pane keeps both texts reachable at the native minimum size. Editing the target regenerates narration from that target; it does not silently retranslate it. Every PH row, including source-audio fallbacks, requires a revision-bound translation/content check. Fallback rows explicitly say that Filipino narration is not present.

Manual audio editing supports the Google Filipino voice with separate source and target text. Users can correct the source, request translation, review the target and synthesize. Translation callbacks are bound to the correct job and current source/target revisions; late responses cannot overwrite changed text or another dialog. Selecting a Google voice does not silently reinterpret an old Vietnamese script as Filipino.

`test_auto_ui.py` and `test_ui_speech.py` use labelled synthetic controllers and native test media to verify market/language defaults, separate source/target text, target-only regeneration, PH review/fallback rules, duration policy, manual translation jobs and stale-result protection. Native captures are in `tests_output/v1_6_ui`; online service/translation/audio fidelity is checked separately by runtime integration tests.
