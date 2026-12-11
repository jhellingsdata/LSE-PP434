# Keeping API keys secret (before you use a paid service)

An **API key** is a password that tells a service who is asking. Whoever holds your key can act as you, and if the service charges, you pay the bill. This guide shows how to use keys in your notebooks without ever writing them where others can read them.

Use it for any key of your own: a free FRED key in Week 5, or a paid key for AI models, such as an OpenRouter or OpenAI key. The Week 11 notebooks don't need it: there, your key for the course gateway is your GitHub username, which isn't secret.

- [ ] You know which keys need protecting
- [ ] You can store a key in Colab (**Secrets**)
- [ ] You can store a key on your own computer (a `.env` file)
- [ ] You know what to do if a key leaks

---

## 1. Which keys need protecting?

| Kind of key | Examples | Risk | Rule |
|---|---|---|---|
| **Free**, open to anyone | FRED, many open-data APIs | Low. At worst, someone uses up your request limit and you make a new key | Fine in a public chart, as in Week 5. Still better kept out |
| **Paid or private** | AI models, cloud services, commercial data | High. Anyone who copies it can spend your money or read private data | **Never** in a public repository, website, chart, screenshot or chat message |

When unsure, treat it as paid.

---

## 2. Four rules

1. **Never type a key into a notebook cell that you save or share.** A notebook keeps everything you type, and a shared copy shows it.
2. **Never put a key on your website.** Anything on `USERNAME.github.io` can be read by anyone who views the page. A key that a web page needs must be kept on a server, not in the page. Ask us before you try this.
3. **Set a spending limit before you create a paid key.** Most providers let you set a monthly limit or buy a fixed amount of credit. Do this first, and start small.
4. **One key for each project.** If one leaks, you cancel it without breaking your other work.

---

## 3. In Colab: Secrets

1. Click the 🔑 **Secrets** icon in Colab's left sidebar.
2. Click **Add new secret**. Give it a name (for example `FRED_API_KEY` or `OPENROUTER_API_KEY`), paste the key as the value, and switch on **Notebook access**.
3. In your notebook, read it:

```python
from google.colab import userdata
api_key = userdata.get("FRED_API_KEY")
```

The key is used but never written in the notebook, so you can share the notebook safely. Secrets belong to your Google account, not to the notebook, so you must add them again if you use a different account.

> **Don't print the key** to check it, because the output is saved in the notebook. Check it exists instead: `print("Key found" if api_key else "No key found")`.

---

## 4. On your own computer: a `.env` file

A **`.env`** file is a small text file that holds your keys. Git doesn't upload it: the Python `.gitignore` you added in [Setting up Git](02-git-setup.md#4-add-a-gitignore-to-your-repository) lists it.

1. In VSCode, make a new file (**File → New File…**) and save it in your website folder as **`.env`** (the dot at the start matters). [`.env.example`](../.env.example) shows the layout.
2. Type each key on its own line, as a name, `=` and the key. No quote marks, no spaces around the `=`:
   ```
   FRED_API_KEY=abc123yourkeyhere
   ```
3. Install the package that reads it (once, in the VSCode terminal):
   ```
   uv pip install python-dotenv
   ```
4. In your notebook:

```python
from dotenv import load_dotenv
import os

load_dotenv()                              # finds .env in the notebook's folder or a folder above it
api_key = os.getenv("FRED_API_KEY")        # the name must match the one in .env
print("Key found" if api_key else "No key found")
```

### Check that Git ignores it

Before your first commit after creating `.env`, open the **Source Control** tab. `.env` must **not** be listed under Changes. If it is, add a line `.env` to `.gitignore`, then check again. The list of files Git ignores is explained in [Using Git every day](04-using-git.md#5-what-not-to-commit).

---

## 5. If a key leaks

You pasted it into a notebook that you shared, or pushed `.env` to GitHub. Act in this order:

1. **Cancel the key now** on the provider's website. Do this first. Anyone could be using it at this moment.
2. **Make a new key** and store it properly.
3. **Check your usage and bill** on the provider's site for anything you don't recognise.
4. **Then** remove the key from your files. Deleting it from the repository does not help on its own: Git keeps old versions, and automated tools scan GitHub for keys within minutes.

Tell us if you are unsure. A leaked key is a common mistake, not a disgrace, and it is cheap to fix if you are quick.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `SecretNotFoundError` in Colab | The name doesn't match exactly (names are case-sensitive), or the secret was added in another account |
| `NotebookAccessError` in Colab | Switch on **Notebook access** next to the secret, then run the cell again |
| `userdata` or `google.colab` not found on your computer | That code only works in Colab. Use the `.env` version here |
| `No key found` on your computer | The file is called `.env.txt` (Windows hides extensions; make it in VSCode instead), is in a different folder, or the name inside doesn't match the one in your code |
| You changed the key in `.env`, but the old one is still used | `load_dotenv()` doesn't replace a key it has already loaded. Click **Restart** at the top of the notebook, then run it again |
| `ModuleNotFoundError: No module named 'dotenv'` | Run `uv pip install python-dotenv` in the VSCode terminal, and check the kernel is `.venv` (see [Python on your own computer](03-local-python.md)) |
| `401` or `403` error from the service | The key is wrong, has expired, or was cancelled. Make a new one |
| `429` error from the service | You have made too many requests. Wait a few minutes, and loop more slowly |
