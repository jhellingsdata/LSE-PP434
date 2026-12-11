# PP434 LLM gateway (staff only)

Students call LLMs with the OpenAI Python library, using their **GitHub username** as the key. The gateway (one AWS Lambda function) checks the username and the student's budget in the RDS database, forwards the request to **OpenRouter** with the course key, and records what it cost.

```python
from openai import OpenAI

client = OpenAI(base_url="https://<function-url>/v1", api_key="<your GitHub username>")
response = client.chat.completions.create(
    model="openai/gpt-4o-mini",
    messages=[{"role": "user", "content": "Write a haiku about the LSE Centre Building."}],
)
print(response.choices[0].message.content)

embeddings = client.embeddings.create(model="openai/text-embedding-3-small", input=["levelling up", "left behind"])
```

Model names are OpenRouter's (`anthropic/claude-haiku-4.5`, `google/gemini-3.8-flash`). A student who later uses their own OpenRouter key changes only two things: `base_url="https://openrouter.ai/api/v1"` and their key.

**2025 code still works.** OpenAI's own names (`gpt-4o-mini`, `gpt-5-mini`) stay in the `models` table with OpenAI's prices (`provider = 'openai'`), and the old address without `/v1` is still accepted. By default the gateway sends these to OpenRouter as `openai/gpt-4o-mini`, at the same price. Set the Lambda variable `OPENAI_DIRECT=true` (and `OPENAI_API_KEY`) to send them to OpenAI itself instead; the cost is then worked out from the OpenAI prices in the table, including cached input.

| Route | What it does |
|---|---|
| `POST /v1/chat/completions` | Chat, images in, tool calls, structured output (no streaming) |
| `POST /v1/embeddings` | Embeddings |
| `GET /v1/models` | The models students may use, with prices per million tokens and what each can read (text, images, files) |
| `GET /v1/usage` | The student's spend and remaining budget |
| `GET /v1/menu-photos/<id>.jpg` | One of DS11_9's class photos (`m001` to `m300`), for registered students only. See [Class photos](#class-photos-ds11_9) |

Errors come back in OpenAI's format, so students see a readable message. The codes are chosen so the OpenAI library doesn't retry them: an unregistered username gives 401, a model not on the list 400, an exhausted budget 402.

## Files

| File | What it is |
|---|---|
| `lambda_function.py` | The gateway. No secrets in the code: they are Lambda environment variables |
| `admin.py` | Run on your own computer: check the database, set the model list from OpenRouter's prices, add students, see usage |
| `openai_prices.csv` | OpenAI's own list prices (standard tier), loaded by `admin.py openai-prices` |
| `test_local.py` | Runs the gateway on your own computer against the real database and OpenRouter, before deploying |
| `test_remote.py` | Tests the deployed gateway with the OpenAI library, as a student would |
| `test_vision.py` | Sends one house photo to every model that reads images: compares answers, tokens and cost per image |
| `build.sh` | Builds `lambda.zip` (the gateway plus `pymysql`) to upload to AWS |

`admin.py` and `test_local.py` read the course `.env` (`AWS_RDS_*` and `OPENROUTER_API_KEY`). They need `pip install pymysql python-dotenv`.

## Setting up for a new term

Run from the repo folder.

1. **Check the database:** `python weeks/week11/gateway/admin.py schema` prints the tables, the models and the students.
2. **Update the tables:** `admin.py migrate` adds the `provider` columns (marking OpenAI-named models and 2025's requests as OpenAI's) and the image columns (`input_modalities`, `image_input_cost_per_million`, `image_cost_per_image`), and types 2025's image and audio models correctly. Safe to re-run. (The gateway also works before this step.)
3. **Update OpenAI's prices:** `admin.py openai-prices` loads `openai_prices.csv` (OpenAI's standard-tier, short-context list prices, copied from [OpenAI's pricing page](https://developers.openai.com/api/docs/pricing?latest-pricing-expanded=true) on 4 December 2026) into the `models` table as OpenAI-named models. It adds new models switched off and switches nothing on. To refresh it next year, edit the CSV and run it again.
4. **Choose the models:** `admin.py models --suggest` lists the newest models from each main company, and `models --search luna` finds models by name. Edit `ALLOWLIST` in `admin.py`, check it with `models` (OpenAI-named models show OpenAI's price next to OpenRouter's), then switch them on with `models --apply`. Everything else is switched off, not deleted, so past requests keep their history. `models --sync` copies every OpenRouter model and price into the table (switched off), so any can be turned on later.
5. **Add the students:** export the course sheet as a CSV (keep it out of the repo: it has names and emails) and preview with `admin.py students students-2026.csv --dry-run`. It reads `Name1`, `Name2` and `GitHub account` (profile links, repo links, `github.io` addresses and bare names all give the account name), skips empty rows, and lists any it can't use. Then run it without `--dry-run`. Each student gets a **cohort**: by default `PP434 2026-27` (this academic year). Give others their own, such as `admin.py student <github> --name "..." --max 10 --cohort "Capstone 2026-27"`. `migrate` adds the cohort column and labels earlier students with the academic year they first used the gateway. Staff get a cohort starting with `Staff` (e.g. `--cohort "Staff 2026-27"`): they can also use the models in `STAFF_ONLY` (pricey flagships, for tests such as `compare_models.py`), which students don't see.
6. **Test locally:** `python weeks/week11/gateway/test_local.py` sends four real requests (last year's style, an OpenRouter-named model from another company, and embeddings; well under a cent), then checks that bad keys, models and routes are refused.
7. **Deploy** (AWS console, Lambda, the existing gateway function, so it keeps its database access):
   - Code: run `bash weeks/week11/gateway/build.sh`, then **Upload from .zip file** with `lambda.zip`. Runtime Python 3.12 or later; handler `lambda_function.lambda_handler`.
   - Configuration, General: timeout **2 minutes**, memory 256 MB.
   - Configuration, Environment variables: `OPENROUTER_API_KEY`, `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`. Optional: `OPENAI_DIRECT=true` with `OPENAI_API_KEY`.
   - Configuration, **Function URL**: Create, auth type **NONE** (the gateway checks usernames itself). Give students this URL plus `/v1`. Because it's the same function, last year's API Gateway address keeps working too. API Gateway, used before, stops requests after about 30 seconds, which agents and reasoning models can exceed; a Function URL allows the full Lambda timeout.
   - Check it: `python weeks/week11/gateway/test_remote.py <function-url> --old <last year's address>` sends six small requests the way a student would, including one in 2025's style through the old address.
8. **Watch spending:** `admin.py usage [--cohort "PP434 2026-27"]` lists spend per student. OpenRouter's Activity page shows the same, by student, because the gateway passes the username as OpenRouter's `user` field. `admin.py balance` shows the credit left on the OpenRouter account and on the key's own limit, and warns if either is less than this year's students could still spend. OpenRouter sends no low-balance emails, so run it every week or two during term.

## Images

Students send images to any chat model that reads them, in OpenAI's format. The gateway passes them on unchanged:

```python
import base64
image = base64.b64encode(open("listing_photo.jpg", "rb").read()).decode()
response = client.chat.completions.create(
    model="gpt-6-luna",
    messages=[{"role": "user", "content": [
        {"type": "text", "text": "Is this house detached, semi-detached or terraced? Reply with one word."},
        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image}"}},
    ]}],
)
```

- **Which models read images:** `GET /v1/models` lists `input_modalities` for each model (filled from OpenRouter by `admin.py models --apply`). Sending an image to a model that can't read one gets a clear 400 with the models that can.
- **Cost:** an image becomes input tokens, so a photo costs what that many tokens cost on that model; a few providers also charge a flat fee per image (`image_cost_per_image`). The gateway logs OpenRouter's own cost for each request, so both are included. `test_vision.py` measures the cost per image for every model; run it before choosing models for an example.
- **Size:** a Lambda request can be at most 6 MB, so resize photos to about 1,000 pixels on the long side (a few hundred KB as JPEG). OpenAI models also take `"detail": "low"` in `image_url`, which uses fewer tokens.
- **Image generation** (OpenAI's `gpt-image` models) is priced in `openai_prices.csv` (text in $5, image in $8, image out $30 per million tokens) but not served: the gateway handles reading images, not making them.

## Class photos (DS11_9)

DS11_9 uses 300 photos that Google Maps users posted of UK cafes, pubs and restaurants. They can't go in the public repository (Google's terms; they are people's photos), so the gateway serves them to registered students only: a request with an unregistered key gets 401, like any other route. Ids are checked (`m` and three digits), so nothing else in the bucket can be reached. Photos with faces were taken out before the 300 were chosen.

**Switched on 10 December 2026:** the photos are in a private prefix, the role has the inline policy `ds11-9-menu-photos-read` (`s3:GetObject` on that prefix only), and `test_remote.py` now checks the route. To set it up again (the route is off until `MENU_PHOTOS_S3` is set):

1. Upload the photos to a private S3 prefix, e.g. `aws s3 sync weeks/week11/data_raw/menu_photos/class_photos/ s3://<private bucket>/teaching/menu-photos/`.
2. Give the Lambda's execution role read access to that prefix only: an inline policy allowing `s3:GetObject` on `arn:aws:s3:::<private bucket>/teaching/menu-photos/*`.
3. Add the environment variable `MENU_PHOTOS_S3=s3://<private bucket>/teaching/menu-photos/`, and deploy the new `lambda_function.py` (step 7 above).
4. Check it: `curl -s -o /tmp/m001.jpg -w "%{http_code} %{content_type}\n" -H "Authorization: Bearer <your GitHub username>" <function-url>/v1/menu-photos/m001.jpg` should print `200 image/jpeg`.

## Notes

- The budget is the sum of a student's logged requests against `students.max_cost`. To give someone more, raise their `max_cost`.
- If the OpenRouter account itself runs out, students get a clear message (424, "the course API key has a problem, often out of credit") rather than a budget error, and the Lambda logs a line starting `COURSE KEY PROBLEM`. For an email when that happens: in CloudWatch, add a metric filter on that text for the function's log group, and an alarm on the metric that notifies an SNS email topic.
- The cost logged is OpenRouter's own figure for each request (`usage.cost`). If OpenRouter doesn't send one, the gateway uses the prices in the `models` table.
- OpenRouter can bill some models to our AWS account instead of OpenRouter credit (BYOK with Amazon Bedrock). If we switch that on, check that `usage.cost` still reflects the full price before relying on it.
- The old version (`weeks/week11/aws/`) had the database password and an OpenAI key in the code. That folder is git-ignored; once the new gateway is live, change the database password and revoke that OpenAI key.
