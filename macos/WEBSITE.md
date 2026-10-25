# Adding the Mac download to the website (crator.eleway.in)

The website source is `website/` in this repository (the `site` branch is merged into `launch`); nothing there was
changed. These are the exact edits for the Mac launch, after the signed Mac release is uploaded
(`PACKAGING.md` section 5). Line numbers are from the `site` branch on 13 October 2026.

> Sections 2 to 4 have been live since 17 October 2026 (`b0cef83`, the Download page in a redesigned form), and the
> owner kept the Terms line of section 5 unchanged. For each new Mac release only the two values of section 1 change
> (below: Mac 2.1.0, published 26 October 2026); then build and deploy the website.

## 1. `website/config.json`: the two Mac values

```json
"MAC_DOWNLOAD_URL": "https://github.com/SiddiumCore/CRATOR-releases/releases/download/v2.1.0/CRATOR-2.1.0-mac-arm64.zip",
"MAC_DOWNLOAD_SHA256": "08bf647ae882bc75c4806b806259fb09e0a7cfe2c2e43e9f4e69d3db6d51cb49"
```

In `build.mjs`, add both names to the list of placeholders (line 32) and validate them like
`DOWNLOAD_URL` / `DOWNLOAD_SHA256` (lines 58–62).

## 2. `build.mjs`, the Download page (lines 159–180)

- Next to "Download CRATOR for Windows", add a second button:
  `<a data-sales-cta class="button" href="${escape(values.MAC_DOWNLOAD_URL)}">Download CRATOR for Mac</a>`
  with the line "Mac: Apple silicon (M1 or newer), macOS 14 Sonoma or newer." under it.
- Under "Installer SHA-256", add "Mac ZIP SHA-256: `${ph('MAC_DOWNLOAD_SHA256')}`".
- Step 1 of "Start your free demo": "Download and install CRATOR (on a Mac: open the ZIP and move
  **OMR CRATOR** to Applications)."
- System requirements, first bullet: "A 64-bit Windows 10 or 11 PC, or a Mac with Apple silicon (M1 or
  newer) and macOS 14 Sonoma or newer."
- New section after "Windows download warnings":

  > **Opening CRATOR on a Mac the first time.** macOS checks new apps. The first time you open
  > OMR CRATOR it says it cannot verify the app: choose **Done**, then open **System Settings →
  > Privacy & Security**, scroll to "OMR CRATOR was blocked" and choose **Open Anyway**, then confirm.
  > You only do this once. (This step disappears once the Mac app is notarized by Apple.)

## 3. `src/home.mjs` line 31, the FAQ

```js
['Does it run on Mac?', 'Yes. CRATOR runs on Windows 10 and 11 and on Macs with Apple silicon (M1 or newer) and macOS 14 Sonoma or newer. One licence is for one computer, Windows or Mac.'],
```

## 4. `src/pages.mjs` line 73, "What you need"

```js
<li>${icon('Desktop')}<strong>A Windows PC or a Mac</strong><span>Windows 10 or 11, 64-bit, or a Mac with Apple silicon and macOS 14 or newer.</span></li>
```

## 5. Legal texts (your decision)

Everything is platform-neutral ("PC" is defined as the computer on which you activate CRATOR), except
`legal/terms.md` line 33: "Reinstalling Windows or CRATOR on the same PC never uses a move." Suggested:
"Reinstalling Windows or macOS, or CRATOR, on the same computer never uses a move." (True on a Mac: the
licence recognises the same Mac after a reinstall.) Legal edits go through `website/config.json` /
`node tools/sync_legal.mjs` as usual and need a new app build to appear inside the app.

## 6. After deploying

Open the live Download page in a private window, download the Mac ZIP, compare its SHA-256 with the
page, open it on a Mac as a customer would (including the Open Anyway step), start a free demo.
