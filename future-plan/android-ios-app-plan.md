# Convenient Compressor on Android and iOS: plan

Status: draft for discussion. Nothing here is built yet. Items marked **(unverified)** are things I believe but have not tested.

## 1. Goal

Compress the photos and videos that live on the phone itself, so they take less space and back up to Google Photos faster. Same purple "Squeeze" look as the Windows app.

## 2. What cannot be reused from the Windows app

| Windows app piece | Why it does not work on a phone |
|---|---|
| Python backend + localhost server | No Python runtime on a stock phone |
| FFmpeg process | Phones use their own hardware encoders instead |
| Folder paths (`D:\...`) | Phones expose media through the system library, not paths |
| Windows Recycle Bin | Android and iOS have their own delete flows with system prompts |
| SQLite resume DB (Python) | Needs a native or JS replacement |

## 3. What can be reused

- The whole React UI (Select, Report, Options, Compress, Done), with the theme, stepper, charts and duplicate screen.
- The ideas: the report, the duplicate rules (group by size, then hash), the skip rules (already compressed, protected files).
- The test-data approach, adapted to phone media.

## 4. Options

### A. Phone as a remote control (cheapest)
Open the existing web UI from the phone, while the PC does the work.
- Needs: the server listening on the LAN, a token or pairing code, and a responsive layout.
- Limit: only compresses files that are on the PC. Does nothing for files on the phone.
- Effort: small.

### B. PWA (installable web page)
- Cannot compress video: a browser has no FFmpeg and weak access to the gallery.
- Not recommended on its own.

### C. Real app with Capacitor (recommended if the goal is "files on my phone")
Capacitor wraps the React app in a native shell for both Android and iOS. Anything touching media is a native plugin we write.
- One UI codebase for both platforms.
- Android plugin in Kotlin, iOS plugin in Swift.
- Effort: large. It is a second product that shares the UI.

### D. Fully native apps (Kotlin and Swift)
Best polish, but two UIs to build. Not recommended for a solo project.

## 5. Native pieces needed for option C

| Feature | Android | iOS |
|---|---|---|
| List photos and videos | MediaStore query | Photos framework (PHAsset) |
| Read size, date, type | MediaStore columns | PHAssetResource |
| Compress video | Jetpack Media3 Transformer (hardware encoder, HEVC or H.264) | AVAssetExportSession or AVAssetWriter |
| Compress photos | Bitmap re-encode, copy EXIF back | ImageIO / UIImage re-encode |
| Save result | Write new item to MediaStore | PHAssetChangeRequest (new asset) |
| Delete original | MediaStore delete request (the system asks the user) | PHAssetChangeRequest delete (the system asks the user) |
| Duplicates | Hash files read from MediaStore URIs | Hash PHAssetResource data |
| Background work | Foreground service with a notification | Limited. Long jobs must run with the app open **(unverified limits)** |

## 6. Risks to check before committing

1. **HDR, Ultra HDR and Motion Photo.** The Windows app protects these. Check whether Media3 and AVFoundation keep them or flatten them. **(unverified)**
2. **Google Photos behaviour.** A new compressed copy gets uploaded as a separate item. Deleting the original is the user's call and must go through the system prompt.
3. **Battery and heat.** Long video batches on a phone get hot. Plan "only while charging" and pause/resume.
4. **iOS builds need a Mac, Xcode and a paid Apple Developer account** to install on a real device for more than a short test period. **(unverified current prices and limits)**
5. **Play Store and App Store review.** Apps that delete media need clear wording and permissions.
6. **Quality and size.** Hardware encoders are fast but usually give larger files than FFmpeg's x265 at the same quality. Test on real clips.

## 7. Suggested order

1. Finish and release the Windows `.exe` first.
2. Make the UI responsive (works on a narrow screen). Needed for every option.
3. Option A (remote from the phone), if wanted as a quick win.
4. Android spike: a Capacitor app that lists media from MediaStore and compresses one video with Media3. Check size, quality and HDR handling.
5. If the spike looks good: photos, report, duplicates, delete flow, background service.
6. iOS only after Android works, and only if a Mac is available.

## 8. Decisions needed from you

- Is the target the phone's own media, or media on the PC?
- Android only first, or both?
- Do you have, or can you borrow, a Mac for iOS?
- Is a Play Store release a goal, or is a personal install enough?
