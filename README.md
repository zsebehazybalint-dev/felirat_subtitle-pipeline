# Helyi magyar → angol felirat- és leirat-pipeline

Teljesen helyben futó, parancssori pipeline OBS-felvételekhez: magyar hang →
időzített magyar és angol SRT + beszélőcímkés, olvasható HTML leirat. Nincs
fizetős felhős fordító API, nincs karakterkvóta. Fordítás és javítás helyi
LLM-mel (Ollama), átirat és beszélő-szétválasztás WhisperX + pyannote.

> **Ezen a gépen a pipeline WSL2 / Ubuntu alatt fut** (a Windows Smart App
> Control letiltja a PyTorch natív DLL-jeit). Telepítés és napi használat:
> **[TELEPITES_UBUNTU.md](TELEPITES_UBUNTU.md)** — indító: `./leiratoz.sh`
>
> Részletes, kezdőknek is követhető telepítési útmutató (Windows, jelenleg nem
> működik ezen a gépen): **[TELEPITES.md](TELEPITES.md)**

## Mit csinál

```
Videó/hang (OBS)
  → WhisperX large + pyannote diarizáció      → nyers, beszélőcímkés JSON
  → helyi LLM: konzervatív magyar javítás     (csak nyilvánvaló hibák)
  → helyi LLM: magyar → angol fordítás        (felirathoz illő, tömör)
  → Python: validálás, normalizálás, export   → SRT + HTML
```

A Python szigorúan validál: az LLM **csak a feliratszöveget** kapja, az
időkódokat, sorszámokat és `SPEAKER_XX` címkéket nem módosíthatja. Hibás vagy
hiányos LLM-válasznál a pipeline egyszer újrapróbál kisebb batch-mérettel, majd
ha az sem sikerül, **leáll és nem ír hibás végterméket**.

## Fájlszerkezet

```
subtitle-pipeline/
├── subtitle_pipeline.py     # CLI belépési pont (argparse, batch, 0_hang)
├── leiratoz.cmd             # indító bárhonnan (venv-et használ) – Windows
├── leiratoz.ps1             # ugyanaz PowerShell-hez
├── 0_hang/                  # ide dobott fájlokat bemenet nélkül feldolgozza
├── src/
│   ├── config.py            # config.json + alapértékek
│   ├── checks.py            # előfeltétel-ellenőrzések (ffmpeg, whisperx, Ollama)
│   ├── logging_setup.py     # naplózás konzolra + logs/<stem>_pipeline.log
│   ├── transcribe.py        # WhisperX + pyannote diarizáció
│   ├── segments.py          # szegmens-modell, WhisperX JSON beolvasás, JSON I/O
│   ├── llm.py               # Ollama hívások, szigorú [n] parszolás + validálás
│   ├── prompts.py           # magyar javító + HU→EN fordító system promptok
│   ├── glossary.py          # opcionális szószedet betöltés
│   ├── export_srt.py        # SRT export (nincs speaker címke)
│   └── export_html.py       # HTML export (speaker címkével, összevont bekezdések)
├── requirements.txt
├── config.example.json
├── glossary.example.txt
├── README.md
├── TELEPITES.md             # részletes telepítési/üzemeltetési útmutató
└── .gitignore
```

## Gyors indítás

```powershell
# 1) venv + függőségek – FONTOS SORREND (lásd TELEPITES.md 3. és 5. pont)
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
# majd a whisperx által rögzített torch verziót írd felül a CUDA (cu128) buildre:
pip install torch==2.8.0 torchvision==0.23.0 torchaudio==2.8.0 --index-url https://download.pytorch.org/whl/cu128 --force-reinstall --no-deps

# 2) Hugging Face Read token (diarizációhoz) – tartós környezeti változóban
setx HF_TOKEN "hf_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
# ÚJ PowerShell ablak kell, hogy érvénybe lépjen!

# 3) Ollama modellek
ollama pull qwen3:8b
ollama pull llama3.1:8b

# 4) config
copy config.example.json config.json

# 5) futtatás – a venv-et NEM kötelező aktiválni, a script magától átvált rá
python subtitle_pipeline.py 13epizod.mp4 --mode all
```

## Futtatási módok

| Mód | Parancs | Kimenet |
|---|---|---|
| `subtitle` | `python subtitle_pipeline.py 13epizod.mp4 --mode subtitle` | 3 JSON + magyar/angol SRT (5 fájl) |
| `transcript` | `python subtitle_pipeline.py 13epizod.mp4 --mode transcript` | 3 JSON + magyar/angol HTML (5 fájl) |
| `all` | `python subtitle_pipeline.py 13epizod.mp4 --mode all` | mindkét SRT + mindkét HTML + 2 validált `*_final.json` (9 fájl) |

A `13epizod.mp4` → minden kimenet előtagja `13epizod` (`Path(input).stem`), és
a fájlok a felvétel nevét viselő **almappába** kerülnek: `output\13epizod\`.

### Nyelv szűrése (`--lang`)

| Kapcsoló | Eredmény |
|---|---|
| `--lang both` (alap) | magyar + angol kimenet |
| `--lang hu` | **csak magyar** kész fájlok (a fordítás nem is fut) |
| `--lang en` | csak angol kész fájlok |

```powershell
# Csak a magyar felirat + leirat, fordítás nélkül:
python subtitle_pipeline.py 13epizod.mp4 --mode all --lang hu
```

### Több fájl, gyűjtőmappa, futtatás bárhonnan

**Több fájl egyszerre** (sorban dolgozza fel mindet, mindegyik külön almappába):
```powershell
python subtitle_pipeline.py ep1.mp4 ep2.mp4 ep3.mp4 --mode all
```

**`0_hang` gyűjtőmappa** — tedd ide a fájlokat, és indítsd bemenet nélkül:
```powershell
python subtitle_pipeline.py --mode all
```

**Csak az újakat** (a már kész kimenetű fájlok kihagyása) — így a `0_hang` újra
futtatható anélkül, hogy a korábban feldolgozottakat újracsinálná:
```powershell
python subtitle_pipeline.py --mode all --lang hu --no-clean --skip-existing
```

**Egy tetszőleges mappa** összes média-fájlja:
```powershell
python subtitle_pipeline.py --input-dir "D:\felvetelek" --mode all
```

**Futtatás bárhonnan** a `leiratoz.cmd` indítóval (nem kell a projektmappába
állni, sem a venv-et aktiválni), **egyéni kimeneti mappával**:
```powershell
C:\felirat_subtitle-pipeline\leiratoz.cmd "D:\videok\ep.mp4" --output-dir "D:\kesz_leiratok"
C:\felirat_subtitle-pipeline\leiratoz.cmd            # a 0_hang mappa feldolgozása
```

- `--output-dir <mappa>`: ide kerül minden felvétel saját almappája (abszolút út ajánlott).
- Ha a `C:\felirat_subtitle-pipeline` mappát felveszed a PATH-ba, elég annyi: `leiratoz ...`.
- Batch közben egy fájl hibája nem állítja le a többit; a végén összegzést kapsz.

**Helyi vs. Gemini — két külön indító** (nem kell a `config.json`-t szerkeszteni):

```powershell
# HELYI (Ollama, nincs internet/kulcs) – config.local.json
C:\felirat_subtitle-pipeline\leiratoz-helyi.cmd --mode all --lang hu

# GEMINI (felhős, GEMINI_API_KEY kell) – config.gemini.json
C:\felirat_subtitle-pipeline\leiratoz-gemini.cmd --mode all --lang hu
```

Mindkettő továbbad minden extra paramétert (`--from-json`, `--output-dir`, fájlnevek, `--input-dir`).

### Újrafuttatás WhisperX/LLM nélkül

```powershell
# Meglévő WhisperX JSON-ból (WhisperX nem fut újra, LLM igen):
python subtitle_pipeline.py 13epizod.mp4 --mode all --from-json output/13epizod_whisperx_raw.json

# Csak export a meglévő cleaned/translated JSON-okból (sem WhisperX, sem LLM):
python subtitle_pipeline.py 13epizod.mp4 --mode all --export-only

# Folytatás a kész magyar javításból (csak fordítás + export, ha a fordítás elszállt):
python subtitle_pipeline.py 13epizod.mp4 --mode all --reuse-cleaned

# Elég a nyers WhisperX-leirat, nem kell LLM-javítás (--lang hu-val: LLM egyáltalán nem fut):
python subtitle_pipeline.py 13epizod.mp4 --mode all --lang hu --no-clean
```

### Szószedet (opcionális)

```powershell
copy glossary.example.txt glossary.txt
python subtitle_pipeline.py 13epizod.mp4 --mode all --glossary glossary.txt
```

A szószedet soronként `magyar kifejezés = angol megfelelő`, és **kizárólag** a
fordítási promptba kerül. Ha nincs megadva, a pipeline hibamentesen fut nélküle.

## Felhős LLM (Gemini/Groq) – opcionális

A javítás és fordítás futhat helyi Ollama helyett gyors felhős API-n (a hang
helyben marad, csak a szöveg megy ki). A [config.json](config.json)-ban:

```json
"llm_provider": "openai",
"openai_base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
"api_key_env": "GEMINI_API_KEY",
"clean_model": "gemini-3.6-flash",
"translate_model": "gemini-3.6-flash"
```

Az API-kulcs (ingyenes) a Google AI Studio-ból jön, és **környezeti változóban**
tárold (mint a `HF_TOKEN`): `setx GEMINI_API_KEY "..."`. Bármely
OpenAI-kompatibilis szolgáltató megy (Groq, OpenRouter…) a `openai_base_url`
cseréjével. Vissza helyire: `"llm_provider": "ollama"`. Részletek:
[TELEPITES.md 9/b](TELEPITES.md).

## Biztonság

- A Hugging Face token **titok** (jelszóhoz hasonló). Csak `HF_TOKEN` környezeti
  változóban tárold; soha ne írd forráskódba, `config.json`-ba vagy README-be, és
  ne töltsd fel Gitbe. Ha kiszivárgott, vond vissza a Hugging Face felületén.
- A feldolgozás a modellek letöltése után teljesen helyben fut; a hang/szöveg nem
  megy felhős fordítószolgáltatáshoz.

Részletek és hibaelhárítás: **[TELEPITES.md](TELEPITES.md)**.
