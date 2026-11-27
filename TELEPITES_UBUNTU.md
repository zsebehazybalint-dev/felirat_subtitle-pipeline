# Telepites es hasznalat WSL2 / Ubuntu alatt

Ez a leiras a **WSL2 + Ubuntu** kornyezetet irja le. A Windows-os (PowerShell)
valtozat a `TELEPITES.md`-ben van - az a Smart App Control miatt **mar nem
mukodik** ezen a gepen, lasd lentebb.

## Miert Ubuntu?

A Windows **Smart App Control (SAC)** / alkalmazasvezerlesi hazirend letiltja a
"reputacio nelkuli" natv DLL-eket. Emiatt a PyTorch nem tudott betoltodni:

```
[WinError 4551] Egy alkalmazasvezerlesi hazirend letiltotta ezt a fajlt.
Error loading ".venv\Lib\site-packages\torch\lib\shm.dll" or one of its dependencies.
```

Linux alatt nincs ilyen hazirend, az NVIDIA GPU viszont a WSL-en at teljesen
hasznalhato, igy a pipeline valtozatlan funkcionalitassal fut.

---

## 1. Attekintes: mi hol van

| Mi | Hol |
|---|---|
| Kod + virtualis kornyezet | `~/felirat-subtitle-pipeline` (Ubuntu, ext4 - gyors) |
| Bemeneti media (`0_hang`) | symlink -> `/mnt/c/felirat_subtitle-pipeline/0_hang` |
| Kimenet (`output`) | symlink -> `/mnt/c/felirat_subtitle-pipeline/output` |
| Naplok (`logs`) | `~/felirat-subtitle-pipeline/logs` |
| Ollama | a **Windows-on** fut, `localhost:11434` (tukrozott WSL-halo) |
| `HF_TOKEN` | `~/.felirat_env` (`chmod 600`, a `.bashrc` tolti be) |
| WSL beallitasok | `C:\Users\Zsebe\.wslconfig` |

A `0_hang` es az `output` azert mutat a Windows-os mappakra, hogy **Explorerbol
is be tudj dobni felvetelt** es meg tudd nyitni a kesz SRT/HTML fajlokat.

A projektmappa Windowsbol is elerheto:
`\\wsl$\Ubuntu\home\zsebe\felirat-subtitle-pipeline`
(VS Code-bol: *WSL* kiterjesztes, majd `code ~/felirat-subtitle-pipeline`.)

---

## 2. Hasznalat (a napi menet)

Nyiss egy **Ubuntu** terminalt (Start menu -> Ubuntu, vagy `wsl -d Ubuntu`):

```bash
cd ~/felirat-subtitle-pipeline

# A 0_hang mappa teljes tartalma:
./leiratoz.sh --mode all

# Egy konkret fajl:
./leiratoz.sh 0_hang/21_hang.mp4 --mode all

# Windows-os utvonalrol, csak magyar kimenet:
./leiratoz.sh "/mnt/c/videok/ep1.mp4" --mode all --lang hu

# Mas mappa teljes tartalma:
./leiratoz.sh --input-dir /mnt/d/felvetelek --mode all
```

A Windows-os `leiratoz.cmd` / `leiratoz.ps1` helyett tehat a **`leiratoz.sh`**
az indito. Elvegzi, amit kezzel kellene:

- a projekt `.venv`-jet hasznalja (nem kell `activate`),
- betolti a `HF_TOKEN`-t a `~/.felirat_env`-bol (akkor is, ha nem interaktiv
  shellbol indul),
- beallitja a `LD_LIBRARY_PATH`-t a pip-es cuDNN/CUDA konyvtarakra (enelkul a
  `ctranslate2` `libcudnn_ops.so.9` hibat adhat).

**Fontos:** az Ollamanak futnia kell a **Windows**-on (talca ikon vagy
`ollama serve`). Ellenorzes Ubuntubol:

```bash
curl -s http://localhost:11434/api/tags | head -c 200
```

---

## 3. Mi lett beallitva (es miert)

### 3.1 `.wslconfig` - tukrozott halozat es eroforrasok

`C:\Users\Zsebe\.wslconfig`:

```ini
[wsl2]
networkingMode=mirrored   # a WSL-bol a localhost a Windows-t is eleri -> Ollama
firewall=true
dnsTunneling=true
memory=11GB               # host: 15.7 GB; marad ~4.7 GB a Windowsnak
processors=10             # host: 12 logikai mag
swap=8GB

[experimental]
autoMemoryReclaim=gradual
hostAddressLoopback=true
```

A `networkingMode=mirrored` miatt **nem kell az Ollamat ujra letolteni**
Linuxra, es a `config.json`-ban a `"ollama_host": "http://localhost:11434"`
valtozatlan maradhatott.

> Figyelem: az `autoMemoryReclaim` a `[experimental]` szekcioba tartozik. Ha a
> `[wsl2]` ala kerul, a WSL ezt irja ki indulaskor:
> `Ismeretlen wsl2.autoMemoryReclaim kulcs`.

Modositas utan a WSL-t ujra kell inditani (**ez a Docker Desktopot is
leallitja**):

```bash
wsl --shutdown
```

### 3.2 Python 3.12 (nem a rendszer Python!)

Az Ubuntu 26.04 **Python 3.14**-et hoz, amihez a `torch` cu128, a `ctranslate2`
es a `faster-whisper` wheelek **meg nem leteznek**. Ezert `uv`-val kerult be egy
kulon 3.12-es Python, es abbol keszult a `.venv`:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
uv python install 3.12
uv venv --python 3.12 .venv
```

### 3.3 Csomagok - Linuxon NEM kell kulon cu128-as torch

```bash
cd ~/felirat-subtitle-pipeline
uv pip install -r requirements.txt
```

**Ennyi.** A `requirements.txt` (es a `TELEPITES.md`) azt irja, hogy a `whisperx`
telepitese utan felul kell irni a torchot a `download.pytorch.org/whl/cu128`
indexrol. Ez a lepes **Windowson** kell - Linuxon nem: itt a PyPI-s `torch`
wheel **mar eleve a CUDA 12.8-as build**. A telepitett allapot:

```
torch        : 2.8.0+cu128
cuda build   : 12.8
cuda elerheto: True
GPU          : NVIDIA GeForce RTX 5060
compute cap  : (12, 0)
arch list    : sm_70 sm_75 sm_80 sm_86 sm_90 sm_100 sm_120
```

Az `sm_120` benne van, tehat az RTX 5060 (Blackwell) tamogatott. A cu128-as
indexrol valo ujratelepites itt csak egy felesleges ~1,5 GB-os letoltes.

> A `requirements.txt`-ben a `scipy==1.16.2` / `scikit-learn==1.6.1` rogzites
> csak a Windows Smart App Control miatt kellett. Linux alatt nem szukseges,
> de nem is zavar - ezert maradt.

### 3.4 A `torchcodec` figyelmeztetes - artalmatlan, nem kell vele semmit tenni

Minden futasnal megjelenik ez, es **nyugodtan hagyhato**:

```
Could not load libtorchcodec. ...
FFmpeg version 7: libavutil.so.59: cannot open shared object file
```

Oka: az Ubuntu 26.04 **FFmpeg 8**-at hoz (`libavutil.so.60`), a `torchcodec`
0.7.0 viszont csak FFmpeg 4-7-et tamogat. A pipeline-nak viszont nincs ra
szuksege:

- a `whisperx.load_audio` az **ffmpeg CLI-t** hivja alfolyamatkent
  (`whisperx/audio.py`),
- a diarizaciohoz a `whisperx/diarize.py` **memoriaban** adja at a hangot a
  pyannote-nak (`waveform` tensor + `sample_rate`) - es a pyannote
  dokumentacioja pont ezt jeloli meg a torchcodec-mentes utkent.

A `torchcodec` csak a `torchaudio` fuggosegekent kerult be; a pipeline egyik
lepese sem hivja.

### 3.5 HF_TOKEN

A Hugging Face Read token (pyannote diarizacio) a `~/.felirat_env` fajlban van
`chmod 600` jogokkal, es a `~/.bashrc` tolti be:

```bash
[ -f "$HOME/.felirat_env" ] && . "$HOME/.felirat_env"
```

Uj token beallitasa (a `%q` miatt a specialis karakterek is biztonsagosak):

```bash
printf 'export HF_TOKEN=%q\n' 'ide_jon_a_token' > ~/.felirat_env
chmod 600 ~/.felirat_env
```

Ugyanitt lehet felhos LLM backend kulcsot is tartani (pl. `GEMINI_API_KEY`).

---

## 4. Ellenorzes / hibakereses

```bash
cd ~/felirat-subtitle-pipeline

# GPU lathato-e a WSL-bol?
nvidia-smi

# PyTorch latja-e a CUDA-t?
.venv/bin/python -c "import torch; print(torch.__version__, torch.cuda.is_available())"

# ffmpeg
ffmpeg -version | head -1

# Ollama a Windowsrol
curl -s http://localhost:11434/api/tags | head -c 200

# GPU memoria eppen most
nvidia-smi --query-gpu=memory.used,memory.total --format=csv
```

### Gyakori hibak

| Hiba | Megoldas |
|---|---|
| `Could not load libtorchcodec` | Artalmatlan figyelmeztetes, lasd 3.4. Nem kell vele semmit tenni. |
| `Could not load libcudnn_ops.so.9` | A `leiratoz.sh`-val indits, az allitja a `LD_LIBRARY_PATH`-t. |
| `Nem sikerult csatlakozni az Ollamahoz` | Indits Ollamat a Windowson. Ha a `curl -s http://localhost:11434/api/tags` ures: `wsl --shutdown`, es ellenorizd a `.wslconfig`-ban a `networkingMode=mirrored` sort. |
| `torch.cuda.is_available() == False` | Frissitsd a **Windows-os** NVIDIA drivert. A WSL-ben **nem kell** (es nem is szabad) drivert telepiteni; az `nvidia-smi` Ubuntuban is mukodjon. |
| `CUDA out of memory` | Lasd a kovetkezo szakaszt (VRAM). |
| Lassu futas, sok lemezmuvelet | Ne `/mnt/c`-rol futtasd a **kodot** - a `~/felirat-subtitle-pipeline` ext4-en van, az a gyors. A bemeneti media `/mnt/c`-rol is rendben van. |

### VRAM: 8 GB-os kartya, ket nagy fogyaszto

Az RTX 5060-nak **8 GB** VRAM-ja van, es a Windows desktop is elvisz belole
~1,5-2 GB-ot. A pipeline-ban ket nagy fogyaszto van:

- **WhisperX** `large-v3` float16: kb. 3-4 GB,
- **Ollama** `qwen3:8b`: kb. 5,5 GB.

Egy fajlon ez rendben van, mert a pipeline a WhisperX utan felszabaditja a
VRAM-ot, es csak azutan hivja az LLM-et. **Viszont az Ollama a futas vegen is
betoltve tartja a modellt** (alapbol 5 percig), ezert tobb fajl egymas utani
feldolgozasakor (`./leiratoz.sh --mode all` a `0_hang`-ra) a **masodik** fajl
WhisperX-lepese `CUDA out of memory`-ba futhat.

Ha ez bejon, uritsd ki az Ollama modelljet a VRAM-bol, majd indits ujra:

```bash
curl -s http://localhost:11434/api/generate -d '{"model":"qwen3:8b","keep_alive":0}'
nvidia-smi --query-gpu=memory.used,memory.total --format=csv
```

Tovabbi lehetosegek a `config.json`-ban:

- `"whisper_batch_size": 4` (8 helyett),
- `"compute_type": "int8"` - kevesebb VRAM, kicsit rosszabb minoseg,
- `"whisper_model": "large-v2"` vagy `"medium"`.

---

## 5. Ket peldany a kodbol - melyik az "igazi"?

Az atallas utan **a `~/felirat-subtitle-pipeline` az aktiv peldany.** A regi
`C:\felirat_subtitle-pipeline` megmaradt (benne a `0_hang` es az `output`,
amelyekre a symlinkek mutatnak), de a Python kod ott mar nem fut a SAC miatt.

Kodot ezert Ubuntu alatt modosits - vagy Windowsbol, VS Code + WSL
kiterjesztessel, ami ugyanazt a peldanyt szerkeszti. Ha megis a Windows-os
peldanyban modositottal valamit, igy hozhatod at:

```bash
rsync -a --exclude '.venv/' --exclude '__pycache__/' --exclude 'output/' \
  --exclude 'logs/' --exclude '0_hang/' --exclude '*.cmd' --exclude '*.ps1' \
  /mnt/c/felirat_subtitle-pipeline/ ~/felirat-subtitle-pipeline/
```

---

## 6. A Windows-os ut helyreallitasa (nem javasolt)

A tenyleges kivalto ok a Smart App Control. Kikapcsolni csak te tudod, es
**csak Windows-ujratelepitessel kapcsolhato vissza be** - tehat egyirányu
valtas:

*Gepbeallitasok -> Adatvedelem es biztonsag -> Windows biztonsag ->
Alkalmazas- es bongeszovezerles -> Smart App Control beallitasai -> Ki*

Ezzel egy biztonsagi vedelmi szintet kapcsolnal ki a gepen. A WSL-es megoldas
ennel biztonsagosabb, ezert azt javaslom.
