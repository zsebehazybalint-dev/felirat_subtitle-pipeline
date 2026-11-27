# Telepítési és üzembe helyezési útmutató (Windows 11)

Ez a leírás lépésről lépésre, kezdőknek is követhetően végigvezet a helyi
magyar → angol felirat- és leirat-pipeline telepítésén és futtatásán Windows 11
alatt. A cél: OBS-felvételből egyetlen parancssori indítással kapj időzített
magyar és angol SRT-t, valamint beszélőcímkés, olvasható HTML leiratot – **külső
fizetős fordító API nélkül**, teljesen helyben.

Az útmutató nem tartalmaz Subtitle Edit-telepítést és nem kér semmilyen GUI-s
kézi jóváhagyást: a teljes folyamat automatikus.

Igazolt hardver, amelyre a leírás készült:

| Komponens | Konfiguráció |
|---|---|
| OS | Windows 11 Home 64-bit |
| CPU | Intel Core i5-12400F |
| RAM | 16 GB DDR5-5600 |
| GPU | NVIDIA GeForce RTX 5060, 8 GB VRAM |
| Tár | 1 TB NVMe SSD |

> **Fontos az RTX 5060-ról:** ez Blackwell architektúra (compute capability
> `sm_120`). Ehhez **friss, CUDA 12.8+ építésű PyTorch** kell; régebbi PyTorch
> nem ismeri fel a kártyát. Erről a 3. pontnál részletesen.

---

## Tartalom

1. [Projektmappa és fájlszerkezet](#1-projektmappa-és-fájlszerkezet)
2. [Python és virtuális környezet (PowerShell)](#2-python-és-virtuális-környezet-powershell)
3. [PyTorch / CUDA telepítés és ellenőrzés](#3-pytorch--cuda-telepítés-és-ellenőrzés)
4. [FFmpeg gyors ellenőrzés](#4-ffmpeg-gyors-ellenőrzés)
5. [WhisperX telepítése](#5-whisperx-telepítése)
6. [pyannote diarizáció és a Hugging Face token](#6-pyannote-diarizáció-és-a-hugging-face-token)
7. [Ollama telepítése](#7-ollama-telepítése)
8. [Tesztmodellek letöltése](#8-tesztmodellek-letöltése)
9. [config.json létrehozása](#9-configjson-létrehozása)
10. [Szószedet (opcionális)](#10-szószedet-opcionális)
11. [Futtatás – a három mód](#11-futtatás--a-három-mód)
12. [Újraexportálás WhisperX/LLM nélkül](#12-újraexportálás-whisperxllm-nélkül)
13. [Hibaelhárítás](#13-hibaelhárítás)
14. [A/B teszt: qwen3:8b vs llama3.1:8b](#14-ab-teszt-qwen38b-vs-llama318b)
15. [Biztonság és adatvédelem](#15-biztonság-és-adatvédelem)

---

## 1. Projektmappa és fájlszerkezet

Javasolt hely: rövid, ékezet és szóköz nélküli útvonal, pl. `C:\felirat_subtitle-pipeline`.

A projekt már tartalmazza ezeket a fájlokat:

```
C:\felirat_subtitle-pipeline\
├── subtitle_pipeline.py
├── src\
│   ├── __init__.py
│   ├── config.py
│   ├── checks.py
│   ├── logging_setup.py
│   ├── transcribe.py
│   ├── segments.py
│   ├── llm.py
│   ├── prompts.py
│   ├── glossary.py
│   ├── export_srt.py
│   └── export_html.py
├── requirements.txt
├── config.example.json
├── glossary.example.txt
├── README.md
├── TELEPITES.md   (ez a fájl)
└── .gitignore
```

Futás közben létrejön még:

- `output\` – az összes JSON, SRT és HTML kimenet ide kerül,
- `logs\` – a naplófájlok (`logs\<bemeneti_név>_pipeline.log`).

Nyisd meg a PowerShellt ebben a mappában: a Fájlkezelőben lépj be a mappába,
majd a címsorba írd be: `powershell`, és nyomj Entert. Vagy:

```powershell
cd C:\felirat_subtitle-pipeline
```

---

## 2. Python és virtuális környezet (PowerShell)

**Python verzió:** ajánlott a **Python 3.11 vagy 3.12** (64-bit). A pipeline
Python 3.12-n készült és tesztelt.

Ellenőrzés:

```powershell
python --version
```

Ha nincs Python, töltsd le a [python.org](https://www.python.org/downloads/windows/)
oldalról (a telepítőnél pipáld be az „Add python.exe to PATH” opciót).

### Virtuális környezet létrehozása és aktiválása

```powershell
cd C:\felirat_subtitle-pipeline
python -m venv .venv
```

Aktiválás PowerShellben:

```powershell
.\.venv\Scripts\Activate.ps1
```

Ha az aktiválást a rendszer letiltja („running scripts is disabled”), engedd
meg a felhasználói szintű szkriptfuttatást (egyszeri lépés), majd aktiválj újra:

```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
.\.venv\Scripts\Activate.ps1
```

Aktív környezetben a prompt elején megjelenik a `(.venv)` jelzés. A `pip`-et
frissítsd:

```powershell
python -m pip install --upgrade pip
```

> A **telepítési** `pip` parancsokat aktivált `.venv`-ben futtasd.
>
> **Futtatáskor viszont a venv-et már NEM kötelező aktiválni:** a
> `subtitle_pipeline.py` induláskor magától átvált a projekt `.venv`
> Python-jára (a `leiratoz.cmd`/`leiratoz.ps1` eleve azt használja). Így a
> `python subtitle_pipeline.py ...` aktiválás nélkül is működik; ilyenkor egy
> `[venv] Atvaltas ...` sort ír ki tájékoztatásul.

---

## 3. PyTorch / CUDA telepítés és ellenőrzés

> **FONTOS – a sorrend számít!** A `whisperx` egy **konkrét** torch verziót
> rögzít (jelenleg `torch~=2.8.0`), és a `pip install -r requirements.txt`
> **alapból a CPU-s buildet** telepíti. Ezért **ne** telepítsd a CUDA torch-ot
> elsőként külön: a whisperx utána visszaváltaná CPU-ra. A helyes sorrend:
>
> 1. előbb `pip install -r requirements.txt` (5. pont) → behúzza a whisperx-et
>    és a hozzá tartozó (CPU-s) torch verziót,
> 2. **utána** ugyanazt a torch verziót írod felül a CUDA-s buildre.

A CUDA-s felülírás (ezt a `requirements.txt` telepítése **után** futtasd):

```powershell
# 1) Nézd meg, milyen torch verziót rögzített a whisperx:
pip show torch          # pl. Version: 2.8.0+cpu  ->  a "2.8.0" a lényeg

# 2) Ugyanazt a verziót telepítsd a CUDA (cu128) indexről, kényszerítve.
#    A torchvision/torchaudio verziót a torch-hoz illesztsd (whisperx ezeket
#    is rögzíti; jelenleg torchvision 0.23.0, torchaudio 2.8.0).
pip install torch==2.8.0 torchvision==0.23.0 torchaudio==2.8.0 `
    --index-url https://download.pytorch.org/whl/cu128 --force-reinstall --no-deps
```

> A `--force-reinstall` **kötelező**: nélküle a pip a `2.8.0+cpu`-t elfogadja a
> `torch==2.8.0` feltételre, és **nem** tölti le a CUDA-s buildet. A `--no-deps`
> csak a három csomagot cseréli, a többit békén hagyja.
>
> **A pontos verziókat/parancsot mindig ellenőrizd:** a whisperx pinjét a
> `pip show torch` mutatja, a hivatalos PyTorch parancsot pedig a
> <https://pytorch.org/get-started/locally/> (Stable · Windows · Pip · CUDA).
> Az RTX 5060 (Blackwell) miatt **CUDA 12.8+ (cu128)** build kell.

### Ellenőrzés

```powershell
python -c "import torch; print('torch', torch.__version__); print('CUDA elérhető:', torch.cuda.is_available()); print('eszköz:', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'nincs GPU')"
```

Elvárt kimenet nagyjából:

```
torch 2.8.0+cu128
CUDA elérhető: True
eszköz: NVIDIA GeForce RTX 5060
```

- Ha `torch ...+cpu` és `CUDA elérhető: False`, akkor a CPU-build van fent.
  Futtasd újra a fenti CUDA-s parancsot `--force-reinstall`-lal.
- Ha `CUDA elérhető: False` a cu128 build ellenére, frissítsd az NVIDIA drivert.
- Ha `sm_120 ... not compatible` figyelmeztetést látsz, a PyTorch túl régi a
  Blackwell kártyához → újabb cu128 build kell.

CPU-ra visszaesni lehet (lásd 13. pont), de a `large` modell CPU-n nagyon lassú.

---

## 4. FFmpeg gyors ellenőrzés

Az FFmpeg **már telepítve van és elérhető a PATH-ból**, ezért csak ellenőrizzük:

```powershell
ffmpeg -version
```

Ha kiír egy verziósort (pl. `ffmpeg version ...`), minden rendben. Ha
„nem ismert parancs” hibát kapsz, tedd az `ffmpeg.exe`-t tartalmazó mappát a
PATH-ba, majd nyiss új PowerShell ablakot.

---

## 5. WhisperX telepítése

Aktivált `.venv`-ben ez az **első** csomagtelepítés (a CUDA torch felülírása
– 3. pont – ezt **követi**):

```powershell
pip install -r requirements.txt
```

Ez telepíti a `whisperx`-et (és függőségeit: faster-whisper, pyannote.audio,
ctranslate2, transformers, torch/torchvision/torchaudio a **CPU** buildben),
valamint a `requests`-et.

> **Ezt követően menj vissza a 3. ponthoz**, és írd felül a torch-ot a CUDA-s
> (cu128) buildre `--force-reinstall`-lal, majd ellenőrizd a GPU-t. Ha ezt
> kihagyod, a pipeline CPU-n fut, ami a `large` modellel nagyon lassú.

Ellenőrzés:

```powershell
python -c "import whisperx; print('whisperx OK')"
```

A pipeline a WhisperX-et **magyar nyelvvel** (`language: hu`) és a `large-v2`
modellel futtatja (a `config.json`-ban állítható). A `large` modell első
használatkor letöltődik (több GB), ez egyszeri.

> Megjegyzés a modellnévről: a `config.json` `whisper_model` mezője `large-v2`
> alapértelmezett. Használhatsz `large-v3`-at is; ha valamelyik változat gondot
> okoz, próbáld a másikat.

---

## 6. pyannote diarizáció és a Hugging Face token

A beszélő-szétválasztáshoz (több beszélő ugyanazon a sávon → `SPEAKER_00`,
`SPEAKER_01` …) a pyannote.audio modell kell. Ennek **első letöltéséhez**
ingyenes Hugging Face fiók és egy **Read token** szükséges.

### Mi az a Hugging Face token?

A token egy hosszú, **jelszóhoz hasonló titkos hozzáférési kulcs**, például:

```
hf_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
```

Arra szolgál, hogy a Hugging Face ellenőrizze: jogosult vagy a modellfájlok
letöltésére. **Ez nem fizetős API-kulcs** – a feldolgozás a letöltés után
helyben fut. De aki megszerzi a tokened, a nevedben férhet hozzá a Hugging Face
fiókodhoz, ezért titokban kell tartani.

### Lépések

1. Regisztrálj / jelentkezz be: <https://huggingface.co>
2. Fogadd el a modellek hozzáférési feltételeit (nyisd meg a modellek oldalát,
   és kattints az „Agree / Accept” gombra mindegyiknél). A WhisperX 3.8.x
   alapból a `community-1` modellt tölti, ezért **azt mindenképp** fogadd el:
   - `pyannote/speaker-diarization-community-1`  ← ezt használja a WhisperX 3.8.x
   - `pyannote/speaker-diarization-3.1`  (régebbi WhisperX-hez)
   - `pyannote/segmentation-3.0`
3. Hozz létre egy **Read** típusú tokent:
   Settings → **Access Tokens** → *New token* → Role: **Read** → *Generate*.
   Másold ki a `hf_...` értéket (később nem jelenik meg újra).

### A token biztonságos tárolása környezeti változóban

**Ne** írd a tokent forráskódba, `config.json`-ba, README-be, és ne töltsd fel
Gitbe. A pipeline a tokent a `HF_TOKEN` környezeti változóból olvassa
(`os.getenv("HF_TOKEN")`).

**Ideiglenes** (csak az aktuális PowerShell ablakban érvényes):

```powershell
$env:HF_TOKEN = "hf_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
```

**Tartós** (minden új ablakban érvényes lesz):

```powershell
setx HF_TOKEN "hf_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
```

> A `setx` után **új** PowerShell ablakot kell nyitni, hogy érvénybe lépjen. A
> `setx` nem hat a már megnyitott ablakra.

Ellenőrzés (új ablakban):

```powershell
if ($env:HF_TOKEN) { "HF_TOKEN be van állítva (hossz: $($env:HF_TOKEN.Length))" } else { "HF_TOKEN NINCS beállítva" }
```

Ez szándékosan **nem** írja ki magát a tokent, csak azt, hogy be van-e állítva.

### Ha a token kiszivároghatott

Vond vissza (Revoke) a Hugging Face **Access Tokens** oldalán, majd hozz létre
újat, és állítsd be újra a `HF_TOKEN`-t.

> Ha nem akarsz diarizációt, a `config.json`-ban állítsd `enable_diarization`-t
> `false`-ra; ekkor nem kell token, de a leiratban minden szegmens `SPEAKER_00`
> címkét kap.

---

## 7. Ollama telepítése

Az Ollama futtatja a helyi LLM-eket a javításhoz és fordításhoz.

1. Töltsd le és telepítsd: <https://ollama.com/download> (Windows telepítő).
2. Telepítés után az Ollama a háttérben szolgáltatásként fut, és a
   `http://localhost:11434` címen elérhető.

Ellenőrzés:

```powershell
ollama --version
ollama list
```

Ha a `curl` vagy böngésző a `http://localhost:11434` címen „Ollama is running”
választ ad, a szolgáltatás fut.

---

## 8. Tesztmodellek letöltése

Mindkét összehasonlítandó modellt töltsd le (egyszeri, több GB):

```powershell
ollama pull qwen3:8b
ollama pull llama3.1:8b
ollama list
```

Az `ollama list` mutassa mindkét modellt. A `config.json`-ban választod ki,
melyiket használja a javítás (`clean_model`) és a fordítás (`translate_model`) –
lehet a kettő azonos vagy eltérő is.

> A `qwen3:8b` „gondolkodó” modell; a pipeline alapból kikapcsolja a gondolkodó
> módot (`disable_thinking: true`), és a válaszból levágja az esetleges
> `<think>...</think>` blokkot, hogy a `[n]` formátum tiszta maradjon.

---

## 9. config.json létrehozása

Másold a mintát, majd szerkeszd tetszés szerint:

```powershell
copy config.example.json config.json
```

A `config.json` mezői:

| Kulcs | Jelentés | Alapérték |
|---|---|---|
| `whisper_model` | WhisperX modell (`large-v2` / `large-v3`) | `large-v3` |
| `language` | bemeneti nyelv | `hu` |
| `initial_prompt` | téma-szótár a WhisperX-nek (kulcsszavak/nevek helyes alakja) | `""` |
| `device` | `auto` / `cuda` / `cpu` | `auto` |
| `compute_type` | `auto` / `float16` / `int8` / `float32` | `auto` |
| `whisper_batch_size` | WhisperX belső batch (VRAM-függő) | `8` |
| `enable_diarization` | beszélő-szétválasztás be/ki | `true` |
| `min_speakers` / `max_speakers` | opcionális diarizációs hint | `null` |
| `clean_model` | magyar javító modell (Ollama) | `qwen3:8b` |
| `translate_model` | HU→EN fordító modell (Ollama) | `qwen3:8b` |
| `ollama_host` | Ollama cím | `http://localhost:11434` |
| `llm_batch_size` | feliratblokk / batch (12–16 ajánlott) | `14` |
| `num_ctx` | LLM kontextusméret | `8192` |
| `temperature` | LLM hőmérséklet (0 = determinisztikus) | `0` |
| `disable_thinking` | gondolkodó mód kikapcsolása | `true` |
| `llm_timeout` | egy Ollama hívás időkorlátja (mp) | `600` |
| `output_dir` | kimeneti mappa | `output` |
| `logs_dir` | naplómappa | `logs` |

> A `device: auto` GPU-t használ, ha elérhető, egyébként CPU-t. 8 GB VRAM-nál,
> ha memóriahiányt tapasztalsz, csökkentsd a `whisper_batch_size`-t (pl. 4).

> **`initial_prompt` (téma-szótár):** ha megadsz néhány kulcsszót és tulajdonnevet
> a *helyes* alakjukban, a WhisperX eleve pontosabban írja át őket — így kevesebb
> félrehallás keletkezik (pl. `Tajvan`, `Formosa`, `Peking`, nevek). Rövid,
> a témához illő mondat/felsorolás a jó. Változtatás után **újra kell futtatni a
> WhisperX-et** (nem elég a `--from-json`, mert az a régi átiratot használná).
> A `large-v3` első használatkor egyszeri ~3 GB letöltés.

### 9/b. Felhős LLM (Gemini) a javításhoz/fordításhoz — opcionális, de ajánlott

A helyi Ollama helyett a javítás és a fordítás futhat egy gyors, okos felhős
modellen (pl. Gemini). A **hang nem** megy sehova — a WhisperX helyben marad —,
csak a **szöveg** megy a szolgáltatóhoz. Cserébe sokkal gyorsabb és pontosabb a
magyar javítás, mint bármelyik helyi 8–14B modell.

**1. API-kulcs (ingyenes).** A Google **AI Studio**-ban hozd létre:
<https://aistudio.google.com/apikey> → *Create API key*. (Figyelem: ez az
**API-kulcs**, nem a Gemini app-előfizetés — az API-nak külön, bőkezű ingyenes
kerete van.)

**2. A kulcs biztonságos tárolása** (mint a `HF_TOKEN`, környezeti változóban;
soha ne írd config.json-ba/kódba):

```powershell
setx GEMINI_API_KEY "AIza_ide_a_valodi_kulcsod"
```
Utána **új** PowerShell ablak kell. Ellenőrzés:
```powershell
if ($env:GEMINI_API_KEY) { "GEMINI_API_KEY OK ($($env:GEMINI_API_KEY.Length))" } else { "nincs" }
```

**3. `config.json` beállítása** (a projekt `config.json`-ja már erre van állítva):

```json
"llm_provider": "openai",
"openai_base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
"api_key_env": "GEMINI_API_KEY",
"clean_model": "gemini-3.6-flash",
"translate_model": "gemini-3.6-flash"
```

- A modellnevet szükség esetén igazítsd az elérhetőhöz (a Gemini modellek
  időnként frissülnek/nyugdíjba mennek); az elérhető modelleket az AI Studio
  mutatja. Ha 404 „no longer available" / „model not found" hibát kapsz, a
  hibaüzenet gyakran megírja az új nevet — azt írd a `clean_model`/
  `translate_model` mezőbe (pl. a `gemini-2.5-flash` utódja a `gemini-3.6-flash`).
- Ez az `openai` backend **bármely OpenAI-kompatibilis** szolgáltatóval megy:
  Groq (`https://api.groq.com/openai/v1`), OpenRouter stb. — csak a
  `openai_base_url`, a modellnév és az `api_key_env` változik.

**Vissza helyi Ollamára:** állítsd `"llm_provider": "ollama"`-ra, és a
`clean_model`/`translate_model` legyen pl. `qwen3:8b` vagy `qwen2.5:14b`.

> **Adatvédelem:** felhős backendnél a feliratszöveg kimegy a szolgáltatóhoz, és
> van napi rate limit. A hang és a diarizáció végig helyben marad. Ha a tartalom
> érzékeny, maradj a helyi (Ollama) backendnél.

---

## 10. Szószedet (opcionális)

A szószedet ismétlődő szakterminológiánál hasznos (pl. űripari, védelmi,
közigazgatási, jogi tartalom). Használata **nem kötelező**; ha nincs megadva, a
pipeline hibamentesen fut nélküle.

```powershell
copy glossary.example.txt glossary.txt
notepad glossary.txt
```

Formátum: UTF-8 `.txt`, soronként `magyar kifejezés = angol megfelelő`. A `#`
kezdetű és üres sorok megjegyzések. Példa:

```
hordozórakéta = launch vehicle
hasznos teher = payload
pályára állítás = orbital insertion
```

A szószedet **kizárólag a fordítási promptba** kerül (a magyar javító lépésbe
soha), és elsőbbséget élvez, kivéve ha a kifejezés az adott mondatban
nyilvánvalóan más jelentésű.

---

## 11. Futtatás – a három mód

A kimeneti fájlnevek mindig a **bemeneti fájl kiterjesztés nélküli nevéből**
képződnek (`Path(input).stem`). Példa: `13epizod.mp4` → előtag `13epizod`. A
fájlok a felvétel nevét viselő **almappába** kerülnek: `output\13epizod\`
(minden felvétel külön mappát kap).

**Nyelv szűrése (`--lang`):** `both` (alap, magyar+angol), `hu` (csak magyar –
a fordítás nem fut), `en` (csak angol).

```powershell
# Csak magyar kész fájlok (SRT + HTML), fordítás nélkül:
python subtitle_pipeline.py 13epizod.mp4 --mode all --lang hu
```

**Több fájl egyszerre** (sorban, mindegyik külön almappába):

```powershell
python subtitle_pipeline.py ep1.mp4 ep2.mp4 ep3.mp4 --mode all
```

**`0_hang` gyűjtőmappa:** tedd ide a felvételeket, és indítsd bemenet nélkül —
a mappa összes média-fájlját feldolgozza:

```powershell
python subtitle_pipeline.py --mode all
```

Egy tetszőleges mappa feldolgozása: `--input-dir "D:\felvetelek"`.

**Futtatás bárhonnan + egyéni kimeneti mappa** — a `leiratoz.cmd` indítóval nem
kell a projektmappába állni, sem a venv-et aktiválni:

```powershell
C:\felirat_subtitle-pipeline\leiratoz.cmd "D:\videok\ep.mp4" --output-dir "D:\kesz_leiratok"
C:\felirat_subtitle-pipeline\leiratoz.cmd            # a 0_hang mappa feldolgozása
```

- `--output-dir <mappa>`: ide kerül minden felvétel saját almappája (abszolút út ajánlott).
- Ha a `C:\felirat_subtitle-pipeline`-t felveszed a PATH-ba, elég: `leiratoz ...`.
- Batch közben egy fájl hibája nem állítja le a többit; a végén összegzést kapsz.
- PowerShell-kedvelőknek `leiratoz.ps1` is van, ugyanezekkel a paraméterekkel.

```powershell
# Feliratok (SRT):
python subtitle_pipeline.py 13epizod.mp4 --mode subtitle

# Olvasható leiratok (HTML):
python subtitle_pipeline.py 13epizod.mp4 --mode transcript

# Minden (SRT + HTML + validált mesteradat):
python subtitle_pipeline.py 13epizod.mp4 --mode all

# Szószedettel:
python subtitle_pipeline.py 13epizod.mp4 --mode all --glossary glossary.txt

# Saját config-fájllal (ha nem config.json a neve):
python subtitle_pipeline.py 13epizod.mp4 --mode all --config config.json
```

### Milyen fájlok jönnek létre?

**`--mode subtitle`** (5 fájl az `output\`-ban):

```
13epizod_whisperx_raw.json
13epizod_hu_llm_cleaned.json
13epizod_en_llm_translated.json
13epizod_hu.srt
13epizod_en.srt
```

**`--mode transcript`** (5 fájl):

```
13epizod_whisperx_raw.json
13epizod_hu_llm_cleaned.json
13epizod_en_llm_translated.json
13epizod_hu_transcript.html
13epizod_en_transcript.html
```

**`--mode all`** (9 fájl):

```
13epizod_whisperx_raw.json
13epizod_hu_llm_cleaned.json
13epizod_en_llm_translated.json
13epizod_hu_final.json
13epizod_en_final.json
13epizod_hu.srt
13epizod_en.srt
13epizod_hu_transcript.html
13epizod_en_transcript.html
```

- A **SRT** időbélyeges, UTF-8, és **nem** tartalmaz `SPEAKER_XX` címkét
  (nézőknek szánt felirat).
- A **HTML** beszélőnként tagolt, az egymást követő azonos beszélő szövegeit egy
  bekezdésbe vonja össze, időbélyeg nélkül, a `SPEAKER_XX` címkével.
- A **`*_final.json`** a validált mesteradat (`start`, `end`, `speaker`,
  `hu_raw`, `hu_cleaned`, `en`).

A futás a konzolra és a `logs\13epizod_pipeline.log` fájlba is naplóz.

---

## 12. Újraexportálás WhisperX/LLM nélkül

Ha a WhisperX és/vagy az LLM már lefutott, nem kell újra végigfuttatni.

**Meglévő WhisperX JSON-ból** (WhisperX nem fut újra, de a javítás és a fordítás
igen):

```powershell
python subtitle_pipeline.py 13epizod.mp4 --mode all --from-json output\13epizod_whisperx_raw.json
```

**Csak export** a már elkészült javított és fordított JSON-okból (sem WhisperX,
sem LLM nem fut – csak az SRT/HTML/`*_final.json` készül újra):

```powershell
python subtitle_pipeline.py 13epizod.mp4 --mode all --export-only
```

Ehhez léteznie kell az `output\13epizod_hu_llm_cleaned.json` és
`output\13epizod_en_llm_translated.json` fájloknak.

**Folytatás a kész magyar javításból** (ha a fordítás szállt el, de a javítás
már megvan – nem fut újra a WhisperX és a magyar javítás, csak a fordítás +
export):

```powershell
python subtitle_pipeline.py 13epizod.mp4 --mode all --reuse-cleaned
```

Ehhez az `output\13epizod_hu_llm_cleaned.json` léte szükséges.

---

## 13. Hibaelhárítás

**CUDA nem elérhető / `torch.cuda.is_available()` = False**
CPU-verziójú PyTorch települt, vagy régi a driver. Frissítsd az NVIDIA drivert,
és telepítsd újra a cu128+ PyTorch-ot a hivatalos indexről (3. pont).

**`sm_120 is not compatible` / Blackwell figyelmeztetés**
A PyTorch túl régi az RTX 5060-hoz. Kell friss, CUDA 12.8+ build.

**CUDA out of memory / VRAM hiba (8 GB)**
- Csökkentsd a `whisper_batch_size`-t a `config.json`-ban (pl. `8` → `4` → `2`).
- Zárd be a VRAM-ot foglaló alkalmazásokat (böngésző, játék).
- Állítsd `compute_type`-ot `int8`-ra (kisebb memória, kissé gyengébb minőség).
- Végső esetben `device: cpu` (lassú).

**CPU fallback (nincs GPU vagy szándékosan CPU)**
`config.json`: `"device": "cpu"`, `"compute_type": "int8"`. A `large` modell
CPU-n nagyon lassú; hosszú anyagnál számíts sok percre/óra nagyságrendre.

**Túl lassú feldolgozás**
Ellenőrizd, hogy tényleg GPU-n fut (`CUDA elérhető: True`). Ha kell, próbálj
kisebb Whisper modellt teszteléshez, de a végleges minőséghez `large` ajánlott.

**`DLL load failed ... alkalmazásvezérlési házirend letiltotta` (Smart App Control)**
A Windows 11 **Smart App Control (SAC)** letiltja a legfrissebb, még
„reputáció nélküli” natív DLL-eket. Tünet: a futás a WhisperX indításánál
elszáll, pl. `scipy ... _batched_linalg` vagy `sklearn ... _isfinite`
hibával. Két megoldás:

- **Ajánlott (SAC bekapcsolva marad):** telepíts valamivel régebbi, már
  megbízhatónak jelölt verziókat (ezt a `requirements.txt` már rögzíti):
  ```powershell
  pip install "scipy==1.16.2" "scikit-learn==1.6.1" --no-deps
  ```
  Ha másik csomag DLL-jét tiltja, azt is fokozd vissza egy korábbi verzióra.
- **Alternatíva:** kapcsold ki a Smart App Controlt (Windows biztonság →
  Alkalmazás- és böngészővezérlés → Smart App Control → Ki). **Figyelem:**
  ez visszafordíthatatlan (csak Windows-visszaállítással kapcsolható újra be),
  és gyengíti a védelmet – csak tudatos döntésként. Utána a legújabb
  csomagverziók is működnek.

SAC állapotának ellenőrzése (0=Ki, 1=Be, 2=Kiértékelés):
```powershell
(Get-ItemProperty "HKLM:\SYSTEM\CurrentControlSet\Control\CI\Policy" -Name VerifiedAndReputablePolicyState).VerifiedAndReputablePolicyState
```

**`torchcodec ... libtorchcodec_core4.dll` figyelmeztetés**
A torchcodec FFmpeg 4–7-et vár, de a rendszeren FFmpeg 9 van. A WhisperX az
FFmpeg parancssori eszközzel dekódol, ezért ez általában **csak
figyelmeztetés**, nem hiba. Ha mégis audio-betöltési hibát okoz, telepíthető
egy FFmpeg 7-es build a torchcodec mellé.

**WhisperX alignment hiba magyar nyelvnél**
A pipeline ilyenkor figyelmeztet és folytatja igazítás nélküli időbélyegekkel –
a felirat használható marad, csak a szószintű pontosság csökken. Ha rendszeres,
frissítsd a `whisperx`-et.

**pyannote token / gated-model hiba**
- Ellenőrizd: `HF_TOKEN` be van-e állítva (új ablak `setx` után!).
- Fogadd el a modellek feltételeit a Hugging Face-en (6. pont).
- Ha nem kell beszélő-szétválasztás: `enable_diarization: false`.

**Ollama kapcsolati hiba (`Nem sikerult csatlakozni az Ollamahoz`)**
Fut az Ollama? Indítsd el az Ollama alkalmazást, és ellenőrizd: `ollama list`.
A `config.json` `ollama_host` egyezzen (`http://localhost:11434`).

**Hiányzó Ollama modell**
`ollama pull qwen3:8b` és/vagy `ollama pull llama3.1:8b` (8. pont).

**Hibás `[1]...[N]` formátumú LLM-válasz**
A pipeline szigorúan validál. Hibás/hiányos/rossz sorszámú válasznál egyszer
újrapróbál kisebb batch-mérettel; ha az sem sikerül, **leáll**, naplózza a hibát
és **nem ír hibás végterméket**. Ilyenkor:
- csökkentsd a `llm_batch_size`-t (pl. `14` → `8`),
- növeld a `num_ctx`-et (pl. `8192` → `12288`), ha hosszúak a szegmensek,
- ellenőrizd, hogy `disable_thinking: true` (qwen3-nál segít).

**Túl nagy batch / kevés memória az LLM-nél**
Csökkentsd a `llm_batch_size`-t és/vagy a `num_ctx`-et. Kisebb batch stabilabb,
de lassabb.

**A naplófájl**
Minden futás részletes naplót ír: `logs\<bemeneti_név>_pipeline.log`. Hibánál ezt
nézd meg először.

---

## 14. A/B teszt: qwen3:8b vs llama3.1:8b

Cél: eldönteni, melyik modell adja a jobb magyar javítást és/vagy HU→EN
fordítást ugyanazon a mintán. Reprodukálható, rövid eljárás:

1. **Válassz egy reprezentatív mintát** (kb. 50–100 feliratblokk). A
   legegyszerűbb: futtass egy rövidebb epizódot `--mode subtitle`-lel egyszer,
   hogy legyen `output\<név>_whisperx_raw.json`.

2. **Futtasd qwen3-mal.** `config.json`:
   ```json
   "clean_model": "qwen3:8b",
   "translate_model": "qwen3:8b"
   ```
   ```powershell
   python subtitle_pipeline.py minta.mp4 --mode all --from-json output\minta_whisperx_raw.json
   ```
   Mentsd el az eredményt máshova, hogy ne írja felül:
   ```powershell
   Rename-Item output output_qwen3
   ```

3. **Futtasd llama3.1-gyel.** `config.json`:
   ```json
   "clean_model": "llama3.1:8b",
   "translate_model": "llama3.1:8b"
   ```
   Ugyanarról a WhisperX JSON-ról (másold vissza a raw JSON-t egy friss
   `output\` mappába, vagy add meg a `--from-json` útvonalat), majd:
   ```powershell
   python subtitle_pipeline.py minta.mp4 --mode all --from-json output_qwen3\minta_whisperx_raw.json
   Rename-Item output output_llama31
   ```

4. **Hasonlítsd össze** az `_hu.srt` és `_en.srt` (vagy a HTML) fájlokat a két
   mappából. Nézd:
   - a magyar javítás **konzervatív**-e (nem talál ki új tartalmat, neveket,
     számokat nem ront el),
   - az angol fordítás **természetes és tömör**-e, feliratként olvasható-e,
   - a szakkifejezések (szószedettel) helyesek-e.

5. **Vegyes beállítás is lehet:** pl. javításra az egyik, fordításra a másik
   modell – állítsd külön a `clean_model` és `translate_model` értékét.

Mivel `temperature: 0`, az összehasonlítás determinisztikus és megismételhető.

---

## 15. Biztonság és adatvédelem

- A **Hugging Face token titok** (jelszóhoz hasonló hozzáférési kulcs). Csak a
  `HF_TOKEN` környezeti változóban tárold. Soha ne írd forráskódba,
  `config.json`-ba, README-be; ne töltsd fel Gitbe/GitHubra; ne küldd el chaten
  vagy képernyőképen. Ha kiszivároghatott: **Revoke** a Hugging Face-en, majd
  új token és új `HF_TOKEN`.
- A `.gitignore` eleve kizárja a `config.json`, `glossary.txt`, `output\`,
  `logs\`, media- és titokfájlokat a verziókövetésből.
- **Helyi feldolgozás:** a modellek egyszeri letöltése után a teljes átirat,
  javítás és fordítás a saját géped GPU-ján/CPU-ján fut. A hang és a szöveg
  **nem** megy fizetős felhős fordítószolgáltatáshoz, nincs karakterkvóta és
  nincs folyamatos hálózati függőség a feldolgozáshoz.

---

**Kész.** Ha végigmentél a lépéseken, egyetlen paranccsal előállíthatod a
magyar és angol feliratokat, valamint a beszélőcímkés leiratokat – helyben,
automatikusan, GUI-s kézi jóváhagyás nélkül.
