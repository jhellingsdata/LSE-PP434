# Using Git every day (from Week 4)

[Setting up Git](02-git-setup.md) connected VSCode to GitHub. This guide covers what you do with it every day: save your work, share it, get other people's changes, and fix the usual mistakes.

By the end you should be able to:

- [ ] Save a snapshot of your work (**commit**) and send it to GitHub (**push**)
- [ ] Bring other people's changes onto your computer (**pull**)
- [ ] See what you have changed, and undo it
- [ ] Keep large files and secrets out of your repository
- [ ] Work with a group in one repository without overwriting each other

---

## 1. The idea in four words

| Word | Meaning |
|---|---|
| **Commit** | Save a snapshot of your files, with a short note saying what changed. It stays on your computer. |
| **Push** | Send your commits to GitHub. |
| **Pull** | Fetch other people's commits from GitHub. |
| **Sync** | VSCode's button that does a pull, then a push. |

Saving a file (`Cmd + S` / `Ctrl + S`) is not a commit. A commit is a decision: *this is a good place to stop, and I want to remember it.*

---

## 2. The everyday loop

1. **Pull first.** Open the **Source Control** tab (the branch icon in the left sidebar, or `Ctrl + Shift + G`) and click **⋯ → Pull**. If you work alone, this finds nothing. In a group, it brings in what the others did.
2. **Do your work.** Edit files, run notebooks, preview with Live Server.
3. **Look at what changed.** Changed files appear under **Changes**. Click one to see the old and new versions side by side.
4. **Commit.** Type a message in the box above the list and click **Commit**. If VSCode asks whether to stage all changes, click **Yes**.
5. **Sync.** Click **Sync Changes**. Your work is now on GitHub.

Do this at the end of every work session, and more often if you can. Small, frequent commits are easier to understand and easier to undo.

> **Edit in VSCode, publish from Source Control, and never edit files directly on GitHub.** If you do, your computer and GitHub disagree, and the next sync fails.

---

## 3. Write a useful commit message

A message says **what you changed**, in a few plain words. Someone should be able to read the list of messages and follow your work.

| Weak | Better |
|---|---|
| `update` | `Add unemployment chart to portfolio page` |
| `fix` | `Fix broken link to chart2.json` |
| `stuff` | `Download six FRED series and save as CSV` |

One commit, one purpose. If you changed two unrelated things, make two commits.

---

## 4. Look back and undo

**Changed a file by mistake, and haven't committed?** In the Source Control tab, hover over the file and click the **Discard Changes** arrow. The file returns to its last commit. **This cannot be undone**, so check the file name first.

**Committed too soon, and haven't pushed?** Open the Command Palette (**View → Command Palette**) and run `Git: Undo Last Commit`. Your changes come back, ready to edit.

**Want an old version of a file?** On GitHub, open the file and click **History**. You can see every version, copy from it, or compare two.

> Once you have **pushed**, treat the commit as permanent. Fix a mistake by making a new commit that corrects it. Avoid commands that rewrite history, such as `git push --force`: they can wipe out other people's work.

---

## 5. What not to commit

Git remembers everything you commit, **even after you delete the file**. Keep out:

- **Secrets:** API keys, passwords and your `.env` file. See [Keeping API keys secret](06-api-keys.md).
- **Your environment:** the `.venv/` folder.
- **Large files:** GitHub refuses any file over 100 MB, and warns at 50 MB. Raw data downloads and model files belong in a folder that your `.gitignore` lists. Commit the small, cleaned file your notebook needs.
- **Clutter:** `.DS_Store`, `__pycache__/`.

Add a line to `.gitignore` for each, then check that Source Control no longer lists them.

**Pushed a secret by mistake?** Treat the key as stolen. Cancel it and make a new one *first*. Deleting it from the repository is not enough ([what to do](06-api-keys.md#5-if-a-key-leaks)).

---

## 6. Working in a group

A shared repository gives everyone the same folder of files. Git's job is to combine your changes. It does this well, unless two people change **the same lines** of the same file.

### Set up (once, by one person)

1. The repository owner opens **Settings → Collaborators → Add people** on GitHub and adds each group member by username.
2. Each member accepts the emailed invitation.
3. Each member **clones** the repository into their `code` folder: **View → Command Palette → `Git: Clone`**, then paste the repository address.

### Rules that prevent most problems

1. **Pull before you start, commit before you stop.**
2. **Agree who owns which file.** Two people editing one chart file or one notebook at the same time is the main cause of conflicts. Notebooks are the worst case: they store outputs as well as code, so a conflict is hard to read.
3. **Commit small, push often.** A change that sits on your laptop for a week will clash with everyone else's.
4. **Say so in the group chat** before you rename, move or delete a file that others use.

### Branches: work on your own copy, then join it up

A **branch** is your own line of work. The main one is called `main`. When your work is ready, you merge it into `main`.

1. Click the branch name at the bottom left of VSCode → **Create new branch…**, and give it a short name (`add-unemployment-chart`).
2. Commit as usual, then click **Publish Branch** (after the first time, **Sync Changes**). Nothing changes on `main` yet.
3. On GitHub, click **Compare & pull request**, write a sentence about the change, and ask a teammate to look at it.
4. When they approve, click **Merge pull request**. Then, in VSCode, switch back to `main` and **Sync Changes**.

A **pull request** is a request to merge your branch into `main`. The reviewer reads your changes before they go live. Branches are not essential for small groups, but they are the habit to learn, because they are how real teams work.

### Fixing a merge conflict

A **conflict** happens when you and a teammate changed the same lines. Git cannot guess which to keep, so it stops and asks. It is not an error, and nothing is lost.

1. VSCode lists the file under **Merge Changes**. Open it.
2. You see the two versions, one above the other. Above them, choose **Accept Current Change** (yours), **Accept Incoming Change** (theirs) or **Accept Both Changes**. Or click **Resolve in Merge Editor** for a three-pane view.
3. Check that the file still works. Delete any leftover `<<<<<<<`, `=======` or `>>>>>>>` lines.
4. Save, commit (the message is usually filled in for you), and **Sync Changes**.

If you are unsure, **stop and ask the teammate who made the other change.** Two minutes of talking is quicker than a wrong guess.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| **Sync Changes** is greyed out, or says there is nothing to sync | You have nothing to commit or push. Check that you saved the file and that it is inside the repository folder |
| `Please tell me who you are` | Git doesn't know your name and email. See [step 3 of Setting up Git](02-git-setup.md#3-tell-git-who-you-are) |
| Push rejected: *the remote contains work that you do not have locally* | Someone pushed first. Click **Sync Changes** (pull, then push) |
| *Need to specify how to reconcile divergent branches* | You and a teammate both committed. Run `git config --global pull.rebase false` once in the terminal, then **Sync Changes** again |
| Source Control lists hundreds of files | Something large or generated isn't ignored (often `.venv/`). Add it to `.gitignore` |
| Push rejected: *file exceeds GitHub's file size limit of 100 MB* | Remove the file, add it to `.gitignore` and commit. If it was already committed, ask at office hours before doing anything else |
| You edited on GitHub and now your computer is out of step | Click **Sync Changes** to pull the edit. Then go back to editing in VSCode only |
| Strange errors about files in use or missing | Is your folder inside OneDrive, iCloud or Dropbox? Move it to your `code` folder (see [Setting up Git](02-git-setup.md#5-choose-where-your-code-will-live)) |
| You are not sure what state things are in | In the terminal, run `git status`. It says which branch you are on and what has changed |
