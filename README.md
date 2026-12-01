# Inkbunny Find and Replace

**A small tool to change text in all your Inkbunny submissions at once: swap an old link for a new one, or add a fixed text at the top or bottom of every description.**

It was made for people who never used a terminal: you fill in a few text files, double-click a `.bat` file, and look at a preview in your browser before anything changes. It runs with [uv](https://docs.astral.sh/uv/), so you don't have to install Python or any library by hand. This is an unofficial tool and it is not affiliated with Inkbunny. It talks to the site through its official API.

## ⚠️ Use at your own risk

**This tool really edits your submissions on Inkbunny, and Inkbunny itself has no "undo".**

The tool does a lot to keep you safe: it shows a preview first, it waits for you to type `YES`, and it saves a backup of every submission on your computer before changing it. Even so, it is provided **as is, with no warranty of any kind**. The author is **not responsible** for any lost or broken text, problems with your Inkbunny account, or any other harm that comes from using it. By using it, you accept that.

Always read the preview, try it on one or two submissions first, and keep your own backups (for example with [IB-Backup](https://github.com/dainendog/inkbunny-backup)).

## ✨ What it does

- **Find and replace** any text in your submissions: a link that moved to a new address (like SubscribeStar going from `subscribestar.adult` to `subscribestar.art`), an old username, a sentence you want to update. The text can have several lines, links and BBCode like `[b]` or `[url=...]`.
- **Add to top** and **Add to bottom**: place a fixed text at the start or end of every description (with one empty line in between), even without any find and replace. It is never added twice.
- Works on the **description**, the **story text** of writing submissions, and optionally the **title**.
- **Preview first**: a page opens in your browser with every submission that would change, removed lines in red and new lines in green. Nothing is changed on Inkbunny.
- **Backup before every change**: one folder per submission, one plain text file per date. Nothing is ever deleted or overwritten, so every older version stays available.
- **Restore** from a simple menu: undo the last change, undo a change from an earlier date, or restore a single submission to any saved version. Restoring makes a backup too, so it can be undone as well.
- **Catches common mistakes** before you apply: text that was found nowhere, a search text that is very short, a `[url]` opened but never closed, and a replacement that would change again every time you run it.
- **Checks the result**: after editing, it reads the submissions again to confirm Inkbunny saved exactly what was sent.

## 📁 What each file does

- **`0 - START HERE.txt`**: a short step by step guide, for whoever is using the tool.
- **`1 - Preview changes (safe).bat`**: shows what would change. Never changes anything.
- **`2 - Apply changes.bat`**: shows the same preview, waits for `YES`, saves the backups, and changes the submissions.
- **`3 - Restore from backup.bat`**: the restore menu.
- **`Find and replace.txt`**: the old and new texts, in pairs.
- **`Add to top.txt`** and **`Add to bottom.txt`**: the texts to add at the start and end of every description.
- **`Options.txt`**: where the tool looks, upper/lower case, and the list of submissions to work on (leave it empty for all of them).
- **`Login.txt`**: your Inkbunny username and password. Created on the first run.
- **`app/`**: the program itself (`IB-Replace.py`) and the launcher used by the `.bat` files. You don't need to open it.
- **`backups/`**: the backups and `History.txt`, a list of every change made. Created the first time something changes.
- **`Preview.html`**: the latest preview. Created on every run.

Each `.txt` file explains itself at the top, so you don't need this page to fill them in.

## 🚀 Installation

1. Get the files: [download the ZIP](https://github.com/dainendog/inkbunny-replace/archive/refs/heads/main.zip). Right-click the downloaded file, choose **Extract All**, and open the extracted `inkbunny-replace-main` folder. Put it anywhere you like, for example in your Documents.

   **If you use Git:** `git clone https://github.com/dainendog/inkbunny-replace.git`, then open the `inkbunny-replace` folder. Later, `git pull` inside it gets the newest version.
2. Double-click **`1 - Preview changes (safe).bat`**. If **uv** is not installed yet, it offers to install it for you (type `Y`). The first run also downloads what the tool needs (it can take a minute) and creates `Login.txt`.

**Prefer to install uv yourself?** On Windows, open PowerShell and run:

```
winget install --id=astral-sh.uv -e
```

or, if you don't have `winget`:

```
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

**Tip:** you don't need to install Python. `uv` takes care of it.

## 🔑 Setting up your login

1. On Inkbunny, open your [Account Settings](https://inkbunny.net/account.php#misc) and turn on **Enable API Access**. Without it the login is refused.
2. Open **`Login.txt`** and write your login right after the `=` signs. This file is not in the download: it is created the first time you double-click **`1 - Preview changes (safe).bat`** (see Installation), so your password never ends up in a shared copy of the tool.

   ```
   username=YourLogin
   password=Your pass&word!with#symbols
   ```

   Everything after the first `=` is your password, exactly as typed. Symbols are fine, and you don't need quotes. Just don't leave a space at the end of the line.
3. Save the file. Your password is only sent to Inkbunny's login.

**Tip:** the tool only sees what your account can see. If you hide the **Mature** or **Adult** ratings in your account settings, those submissions are not checked. Turn them on in **Account Settings → Ratings** first. The tool warns you when this happens.

## 📋 How to use it

### 1. Say what you want to change

Fill in one, two or all three of these files. Your text goes **under** the line that says `WRITE YOUR TEXT BELOW THIS LINE`. Everything above it is just the explanation.

**`Find and replace.txt`**, in pairs:

```
===== FIND =====
[url=https://subscribestar.adult/dainendog]Support me on SubscribeStar[/url]

===== REPLACE WITH =====
[url=https://subscribestar.art/dainendog]Support me on SubscribeStar[/url]
```

- Copy the old text from the submission's **Edit** page on Inkbunny, not from the normal page. The normal page hides the codes like `[url=...]`, and the text must match the real one exactly, spaces and line breaks included.
- Leave **REPLACE WITH** empty to just delete the old text.
- Need more swaps? Add more pairs below. They are done in order, from top to bottom.

**`Add to top.txt`** and **`Add to bottom.txt`**: write the text, or leave them empty. To change one of them later, put the old text in `Find and replace.txt` with an empty **REPLACE WITH** (that removes it) and write the new one. Both can be done in the same run.

### 2. Preview

Double-click **`1 - Preview changes (safe).bat`**. The window shows how many times each text was found, plus any warnings, and the full list opens in your browser. Nothing is changed on Inkbunny. Wrong? Fix the `.txt` files and preview again.

### 3. Apply

Double-click **`2 - Apply changes.bat`**. It shows the same preview and waits for you to type `YES`. Then it saves a backup of each submission, changes them one by one with a short pause in between, to be gentle with the site, and checks the result. It takes about a second per submission: around 2 minutes for 100, or 15 to 20 minutes for 1,000. You can leave it running.

**Tip:** the first time, write the numbers of one or two submissions in `Options.txt` (`only_these`), apply, check them on Inkbunny, then empty `only_these` and do the rest.

### 4. Made a mistake? Restore

Double-click **`3 - Restore from backup.bat`** and choose:

```
1) Undo the last change
2) Undo an earlier change    (choose from a list of dates)
3) Restore one submission    (choose the submission and the date)
```

It shows a preview of what will go back and waits for `YES`. If a submission was edited by hand on Inkbunny after the tool changed it, it tells you and asks before replacing those edits.

## 💾 The backups

```
backups/
  History.txt                       (every change made, with date and result)
  1234567 - Title of the submission/
    2026-12-01 14-30-00.txt         (how it looked before the change of that date)
    2026-12-15 09-10-22.txt
  .restore-data/                    (exact copies used by the restore menu)
```

The backup files are plain text with the link, the title, the description and the story, so you can open them in Notepad and copy the text back on the Edit page by hand, even without the tool. The restore menu still works if `.restore-data` is lost, by reading these files. **Don't delete the `backups` folder.**

## ⚙️ Options

All in **`Options.txt`**:

- **`only_these`**: submission numbers or links, separated by commas. Empty means all your submissions.
- **`find_in`**: where **Find and replace** looks: `description`, `story`, `title` (default `description, story`).
- **`add_to`**: where **Add to top** and **Add to bottom** go: `description`, `story` (default `description`). A submission without story text never gets one added.
- **`match_case`**: `yes` (default) means `SubscribeStar` and `subscribestar` are different. `no` means they count as the same.

## ⚠️ Known limitations and troubleshooting

- **Login failed**: check `Login.txt` and that **Enable API Access** is on. The message printed by the site tells you which one it is.
- **"Found nowhere"**: the text doesn't match exactly. Copy it again from the submission's **Edit** page. If you already applied that change before, this is expected.
- **Some submissions are missing**: your ratings are limited in your account settings. The tool can only see what your account can see.
- **Inkbunny refuses changes**: after 5 refusals in a row the tool stops on its own, and the rest is left untouched. Try again later.
- **Interrupted in the middle**: the submissions changed so far stay changed and have backups. Just run it again: what is already done is skipped.
- **Changing the top or bottom text**: the tool can't know you changed it, so it would add the new one next to the old one. Remove the old one with **Find and replace** first (see above).

**Please be kind to the site.** Don't run several copies at the same time.

## 🙏 Credits

- [Inkbunny API](https://wiki.inkbunny.net/wiki/API): the official documentation this tool is built on.
- [uv](https://docs.astral.sh/uv/) by Astral: runs the tool and installs what it needs.
- [httpx](https://www.python-httpx.org/): the HTTP library used to talk to the API.

## 📜 License

Licensed under the [PolyForm Noncommercial License 1.0.0](LICENSE). You are free to use, copy and change this code for personal use, hobby projects, study and other noncommercial purposes. You may **not** use it to make money. The code is open to read, but it is not "open source" in the strict sense because of that restriction. The license also says the software comes with no warranty and that the author is not liable for any damages. The licenses of the libraries it uses (uv, httpx) are their own.
