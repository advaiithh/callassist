# localmodels: privacy mode

A small FastAPI service that runs AI4Bharat's open models on CPU. In privacy mode, citizens' recordings stay on a server you control. People's names are also found and masked before any text reaches a cloud LLM.

| Endpoint | Model | Used when |
|---|---|---|
| `POST /asr` (multipart `audio` WAV, `language`) | [`ai4bharat/indic-conformer-600m-multilingual`](https://huggingface.co/ai4bharat/indic-conformer-600m-multilingual) (22 languages, CTC) | `SPEECH_PROVIDER=local` |
| `POST /translate` (`text`, `source`, `target`) | [`indictrans2-indic-en-dist-200M`](https://huggingface.co/ai4bharat/indictrans2-indic-en-dist-200M), [`indictrans2-en-indic-dist-200M`](https://huggingface.co/ai4bharat/indictrans2-en-indic-dist-200M) | the English of a local transcript |
| `POST /ner` (`text`) | [`ai4bharat/IndicNER`](https://huggingface.co/ai4bharat/IndicNER) | `NER_PROVIDER=local` |
| `GET /health` | which models loaded | always (no key needed) |

**Model calls:** when `LOCAL_MODELS_KEY` is set, every model call needs the header `X-Local-Models-Key`. Requests are processed in memory, and nothing is stored. Logs hold timings only.

## Run it

### Without the weights (instant fake engines)

```bash
cd localmodels
py -3.12 -m venv .venv                       # python3.12 on Linux/macOS
.venv/Scripts/python -m pip install -r requirements.txt -r requirements-dev.txt
LOCALMODELS_FAKE=1 .venv/Scripts/python -m uvicorn app.main:create_app --factory --port 9000
.venv/Scripts/python -m pytest -q            # unit tests (fake engines)
```

### With the real models (Docker, CPU, x86-64 or ARM64)

1. **Accept the terms:** sign in to Hugging Face and accept the terms of all four model repositories above (they are gated). The build downloads the exact commits pinned in `scripts/download_models.py`.
2. **Create a token:** make a *read* token and save it to a file outside the repository, for example `~/.hf_token`.
3. **Build:** the weights download at build time, about 3 GB in all.

   ```bash
   docker build --secret id=hf_token,src=$HOME/.hf_token -t callassist-localmodels localmodels
   ```

   Use `--build-arg MODELS=asr,ner` to build without the translation models.
4. **Run:**

   ```bash
   docker run -d --name localmodels -p 9000:9000 -e LOCAL_MODELS_KEY=change-me --restart unless-stopped callassist-localmodels
   ```
5. **Point the backend at it** (`.env` or Render):

   ```
   SPEECH_PROVIDER=local
   NER_PROVIDER=local
   LOCAL_MODELS_URL=https://models.example.org
   LOCAL_MODELS_KEY=change-me
   ```

The first start takes a minute or two while the models load (the health check allows 3 minutes).

## Deploying on an Oracle Cloud Always Free Arm VM

Oracle's Always Free tier includes Ampere A1 (ARM64) capacity: about 2 OCPUs and 12 GB RAM for a free VM since June 2026. That is enough for all three models on CPU at Rs 0.

1. **Create the VM:** Ubuntu 24.04 (aarch64), shape `VM.Standard.A1.Flex`, 2 OCPUs and 12 GB, boot volume 50 GB.
2. **Install Docker:**

   ```bash
   sudo apt-get update && sudo apt-get install -y docker.io docker-buildx
   sudo usermod -aG docker $USER
   ```

   Log out and back in.
3. **Build on the VM** (step 3 above): it is natively ARM64, so no emulation is needed. Then run it (step 4) bound to localhost: `-p 127.0.0.1:9000:9000`.
4. **Put HTTPS in front:** for example Caddy (`sudo apt-get install caddy`) with a two-line Caddyfile: `models.example.org` and `reverse_proxy 127.0.0.1:9000`. Caddy obtains the certificate itself. In the VCN security list, open only ports 80 and 443.
5. **Set the backend's variables** (step 5 above). The key, HTTPS and the security list together keep the service private to your backend.

**Latency and memory:**
- **Latency:** not yet measured on this hardware. Measure it with `tests/test_integration.py` (below) and record it in `docs/PROGRESS.md`.
- **Memory:** check the container's resident memory after start-up (`docker stats`) before adding other services to the VM.

## Measuring latency

Put five short 16 kHz mono WAV clips in `localmodels/recordings/`, named `<lang>_<n>.wav` (for example `hi_1.wav`, `ta_1.wav`). Then, inside the image or a venv with `requirements-models.txt`, run:

```bash
MODELS_DIR=/models python -m pytest -m slow -s tests/test_integration.py
```

The test prints the seconds per clip and per 30 seconds of audio.

## Licences

Each AI4Bharat model has its own licence and terms on its model card, and all four repositories are gated. Read and accept them before building. This service downloads the weights at build time and does not redistribute them.
