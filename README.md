<div align="center">

<img src="assets/banner.png" alt="MoveON: every profile can feel like home" width="100%">

<br>

**Your school or work browser profile has everything: passwords, bookmarks, the address bar that finishes your sentences, the tabs you live in.<br>Open a different profile and it's an empty apartment. MoveON moves you in.**

<br>

[![Release](https://img.shields.io/github/v/release/iUtsa/moveON?color=5b5bf7&label=release)](https://github.com/iUtsa/moveON/releases/latest)
[![License: MIT](https://img.shields.io/badge/license-MIT-ff7a59)](LICENSE)
![Browsers](https://img.shields.io/badge/works%20with-Chrome%20·%20Edge%20·%20Brave%20·%20Chromium-16161d)
![No dependencies](https://img.shields.io/badge/dependencies-zero-13a46f)

[**Download**](https://github.com/iUtsa/moveON/releases/latest) · [How it works](#-how-it-works) · [What moves](#-what-moves) · [Privacy](#-privacy--safety) · [FAQ](#-faq)

</div>

<br>

## ✨ Two ways to move

<table>
<tr>
<td width="50%" valign="top">

### 🖥️ Desktop app
**Same computer → one click, everything.**

Double-click, pick *from* and *to*, done. Chrome closes for a moment and reopens in your new profile, already feeling like home, **passwords included**.

Best for: *"my school profile has everything, my personal one is empty."*

</td>
<td width="50%" valign="top">

### 🧩 Browser extension
**Any computer, any Chromium browser.**

Pack up a profile into a file locked with a one-time code. Move in anywhere: another profile, a new laptop, Chrome → Edge or Brave.

Best for: *new computer, different browser, or no terminal.*

</td>
</tr>
</table>

| | 🖥️ Desktop app | 🧩 Extension |
|---|:---:|:---:|
| Bookmarks | ✅ | ✅ |
| Saved passwords | ✅ automatic | ✅ guided, 2 clicks |
| History & address-bar suggestions | ✅ full (visits, typed searches, learned shortcuts) | ✅ pages |
| Open tabs, windows & tab groups | ✅ | ✅ |
| Website logins (stay signed in) | ✅ | ✅ |
| Autofill, addresses, cards, search engines | ✅ | — |
| Theme & New Tab shortcuts | ✅ | — |
| Reading list | — | ✅ |
| Extensions | 🔗 one-click Add list | 🔗 one-click Add list |
| Works across computers / browsers | — | ✅ |
| Undo | ✅ exact, byte-for-byte | merges only, never deletes |

<br>

## 📦 Install

### Desktop app

<details open>
<summary><b>macOS</b>: no install needed</summary>

1. Download **[MoveON-desktop.zip](https://github.com/iUtsa/moveON/releases/latest/download/MoveON-desktop.zip)** and unzip it.
2. Double-click **`MoveON.command`**.
3. Answer four questions. That's it.

> **"Cannot be opened because it is from an unidentified developer"?** That's macOS being careful with anything downloaded that isn't signed with a paid Apple certificate. Allow it once:
> - **macOS 14 Sonoma and earlier:** right-click `MoveON.command` → **Open** → **Open**.
> - **macOS 15 Sequoia and later:** double-click it once, then go to **System Settings → Privacy & Security**, scroll down and click **Open Anyway**.
> - **Or from Terminal** (any version): `xattr -dr com.apple.quarantine ~/Downloads/MoveON`, then double-click again.
>
> If macOS asks whether Terminal may control Google Chrome, click **OK**. That's how MoveON closes and reopens Chrome for you.

</details>

<details>
<summary><b>Windows · Linux · power users</b>: one command</summary>

```bash
pipx install git+https://github.com/iUtsa/moveON     # or: pip install git+https://github.com/iUtsa/moveON
moveon                                                # guided flow in the terminal
```

Needs Python 3.9+. No other dependencies.

</details>

### Browser extension

1. Download **[MoveON-extension.zip](https://github.com/iUtsa/moveON/releases/latest/download/MoveON-extension.zip)** and unzip it.
2. Open `chrome://extensions` (or `edge://extensions`, `brave://extensions`) and switch on **Developer mode**.
3. Click **Load unpacked** and choose the unzipped folder. Pin MoveON to your toolbar.
4. Do the same in the profile you're moving into.

> A one-click Chrome Web Store listing is on the way. Watch this repo to hear when it lands.

<br>

## 🪄 How it works

### Desktop app

```
 Double-click MoveON  →  Which profile has everything?  →  Move it into which profile?
                      →  What should come along?        →  Move everything ✓
```

MoveON closes your browser for a moment (your tabs are kept), copies everything into the new profile, and reopens it there with all your windows back and a welcome page showing what moved.

### Extension

<table>
<tr>
<td width="33%" align="center"><img src="assets/screen-home.png" alt="Home screen"><br><b>1 · Pack up</b><br><sub>in the profile that has everything</sub></td>
<td width="33%" align="center"><img src="assets/screen-packed.png" alt="Your one-time code"><br><b>2 · Get your code</b><br><sub>a file + a 16-character code</sub></td>
<td width="33%" align="center"><img src="assets/screen-welcome.png" alt="Welcome home"><br><b>3 · Move in</b><br><sub>pick the file, type the code, welcome home</sub></td>
</tr>
</table>

<details>
<summary>More screenshots (choosing items, dark mode)</summary>
<br>
<img src="assets/screen-choose.png" alt="Choose what comes along" width="49%"> <img src="assets/screen-inside-dark.png" alt="What's inside, dark mode" width="49%">
</details>

<br>

## 🧳 What moves

| | Desktop app does | Extension does |
|---|---|---|
| **Bookmarks** | Copies them exactly. The new profile's old bookmarks are backed up (and come back through sync if it's on). | Merges every folder into the matching place; nothing duplicated. |
| **Passwords** | Adds them to the new profile's own, with notes. Never decrypted. | Opens the browser's Password Manager for a 2-click export → import. |
| **History** | Merges every visit, typed search, learned address-bar shortcut and most-visited tile. | Adds every page, oldest first, so recent ones rank highest. |
| **Tabs** | Reopens all windows exactly as they were. | Reopens windows, pinned tabs and named, coloured tab groups. Background tabs wait until you click them. |
| **Website logins** | Copies site cookies so you stay signed in. | Same. |
| **Google sign-in** | 🔒 Left alone in both, so the new profile stays signed in to *its own* Google account. | |
| **Autofill, cards, addresses** | Merged. Addresses from the old Google account become local ones. | — |
| **Extensions** | Browsers only let *you* install extensions, so both show a list with an **Add** button for each. | |

<br>

## 🔐 Privacy & safety

**Nothing leaves your computer.** No servers, no accounts, no analytics, no network requests. Both tools are short, readable and dependency-free, so you can check.

**Desktop app**
- 🔒 **Never decrypts anything.** Every profile of one browser on one computer shares the same encryption key, so passwords, cookies and cards are copied *still encrypted* and keep working. MoveON never sees a single password.
- 👀 **The source profile is read-only.** It's read from temporary copies; not one byte of it changes.
- ↩️ **Exact undo.** Every file in the new profile is backed up to `~/MoveON-Backups/` before it's touched. *Undo my last move* restores it byte-for-byte.
- 🔁 **Safe to run twice.** Merges skip anything already there.
- 🧬 **Version-aware.** If the two profiles are at different browser versions, MoveON opens both briefly so the browser upgrades them, and never forces a mismatched write.

**Extension**
- 🔑 **Asks only for what you choose.** No permissions at install time. Each item asks for its permission when you pick it, and you can see exactly why.
- 🧱 **Locked pack.** The `.moveon` file is compressed and encrypted with **AES-256-GCM**. The key comes from a random 16-character code (~78 bits) through **600,000 rounds of PBKDF2-SHA256**. The code is shown once and never stored.
- ⚠️ A pack with website logins is as sensitive as being signed in. Keep the file and the code apart, and delete the file when you've moved in. The app reminds you.

<br>

## 💬 FAQ

<details>
<summary><b>Will this mess up the profile I'm moving from?</b></summary>
<br>
No. Both tools only read it. The desktop app even reads from temporary copies.
</details>

<details>
<summary><b>I moved into the wrong profile. Can I undo?</b></summary>
<br>
Desktop app: open MoveON → <b>Undo my last move</b>, or run <code>moveon undo</code>. The profile goes back exactly as it was. Extension: it only ever adds, so remove what you don't want as usual.
</details>

<details>
<summary><b>Why can't the extension move passwords by itself?</b></summary>
<br>
Browsers deliberately keep saved passwords away from every extension, and that's a good thing. MoveON opens the Password Manager so the export → import takes two clicks. The desktop app moves them automatically and without ever decrypting them.
</details>

<details>
<summary><b>My school or work manages my profile. Does that matter?</b></summary>
<br>
MoveON copies <i>your</i> browsing data: bookmarks, history, tabs, logins. Bookmarks and extensions your organization pushes are skipped. Your school's rules still apply to how you use its accounts, and data that lives in the account itself (Drive, Gmail and so on) isn't part of a browser profile.
</details>

<details>
<summary><b>Which browsers?</b></summary>
<br>
Google Chrome, Microsoft Edge, Brave and Chromium (and other Chromium-based browsers through the extension). Desktop app: <code>moveon --browser edge</code>. The guided app on macOS defaults to Chrome.
</details>

<details>
<summary><b>The new profile syncs to a Google account. What happens?</b></summary>
<br>
Chrome uploads the moved bookmarks, passwords and history to that account, so they follow you everywhere. That's usually exactly what you want.
</details>

<br>

## ⌨️ Command line

```bash
moveon                                          # guided flow (native dialogs on macOS)
moveon list                                     # profiles + what can move
moveon move "school@uni.edu" "me@gmail.com" --dry-run    # preview; changes nothing
moveon move Default "Profile 1"                 # move everything
moveon move Default "Profile 1" --only passwords,bookmarks,tabs
moveon move Default "Profile 1" --skip cookies
moveon undo                                     # restore the destination from its backup
moveon --browser brave list                     # brave | edge | chromium | chrome
```

Profiles can be named by folder (`Default`, `Profile 1`), email or display name. Without `pipx`, use `python3 -m moveon …` from the project folder.

<br>

## 🛠️ Development

```
moveon/          desktop app: pure Python standard library
  browsers.py    find browsers & profiles, quit / relaunch
  migrate.py     one step per kind of data (merge logic lives here)
  db.py          SQLite merge helpers
  backup.py      backups & byte-exact undo
  snss.py        reads open tabs from session files
  app.py · cli.py · dialogs.py · welcome.py      the one-click flow
extension/       Manifest V3 extension: no build step, no dependencies
  app.html · app.js · app.css                    the whole UI
  lib/pack.js · lib/unpack.js · lib/crypto.js    collect, apply, seal
tests/           desktop tests on synthetic profiles built from real Chrome schemas
```

```bash
python3 -m unittest discover -s tests -v     # desktop
npm test                                     # extension (Node 18+)
scripts/build-release.sh                     # → dist/MoveON-desktop.zip, dist/MoveON-extension.zip
```

Open `extension/app.html?screen=home` from any local web server to click through the extension UI in demo mode, with no extension APIs and sample data.

**Ideas welcome:** Web Store listing · signed macOS app · Firefox support · native-messaging bridge so the extension can trigger the full desktop move. Open an issue or PR.

<br>

<div align="center">
<img src="assets/logo.svg" width="56" alt="">

**MoveON**, because a new profile shouldn't feel like a new apartment.

MIT licensed · made by [@iUtsa](https://github.com/iUtsa)
</div>
